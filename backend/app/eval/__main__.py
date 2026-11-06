"""Extraction / classification eval against the synthetic ground truth (PRD 2.3 quality measure).

  python -m app.eval --model qwen3.5:9b [--docs fnol.pdf,policy.pdf] [--images auto] [--no-classify]
Classification runs first for all docs (fast model), then extraction, so each model loads once."""
from __future__ import annotations

import argparse
import json
import sys
import time
from difflib import SequenceMatcher

from app.config import settings
from app.vision import document
from app.vision import grounding as g
from app.vision.tasks.classify import classify
from app.vision.tasks.extract import extract

GT_DIR = settings.data_dir.parent / "seed" / "out" / "CLM-78452"
TEXT_COLS = {"description", "unit", "component", "location", "severity", "title", "measured", "damage_type"}


def match_rows(pred: list[dict], gt: list[dict]) -> dict:
    used, hits, cells, cells_ok, misses = set(), 0, 0, 0, []
    for gr in gt:
        best, bi = 0.0, None
        for i, pr in enumerate(pred):
            if i in used:
                continue
            pv = {k: (c["value"] or "") for k, c in pr["cells"].items()}
            s = SequenceMatcher(None, g.norm(pv.get("description", pv.get("component", ""))),
                                g.norm(gr.get("description", gr.get("component", "")))).ratio()
            if "total" in gr and g.same_value(pv.get("total"), gr["total"], "money"):
                s += 0.5
            if "id" in gr and g.same_value(pv.get("id"), gr["id"], "id"):
                s += 0.5
            if s > best:
                best, bi = s, i
        if bi is None or best < 0.6:
            misses.append(gr.get("description") or gr.get("id"))
            continue
        used.add(bi)
        hits += 1
        pv = {k: (c["value"] or "") for k, c in pred[bi]["cells"].items()}
        for k, v in gr.items():
            cells += 1
            kind = "text" if k in TEXT_COLS else g.kind_of(k)
            if g.same_value(pv.get(k), v, kind):
                cells_ok += 1
            else:
                misses.append(f"{k}: gt={v!r} pred={pv.get(k)!r}")
    return {"gt_rows": len(gt), "pred_rows": len(pred), "matched": hits, "cells": cells, "cells_ok": cells_ok,
            "misses": misses}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=settings.model_extract)
    ap.add_argument("--classify-model", default=settings.model_fast)
    ap.add_argument("--docs")
    ap.add_argument("--images", default="auto")
    ap.add_argument("--no-classify", action="store_true")
    ap.add_argument("--tag")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    gt = json.loads((GT_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    docs = [d for d in gt["documents"] if not a.docs or d["file"] in a.docs.split(",")]
    loaded = {d["file"]: document.load(GT_DIR / d["file"]) for d in docs}
    report = {"model": a.model, "images": a.images, "started": time.strftime("%Y-%m-%d %H:%M"), "docs": []}
    cls = {}
    if not a.no_classify:
        for d in docs:
            c = classify(loaded[d["file"]], a.classify_model)
            cls[d["file"]] = c
            print(f"classify {d['file']:42s} {c['doc_type']:16s} {'OK' if c['doc_type'] == d['doc_type'] else 'WRONG'} "
                  f"conf={c['confidence']} {c['meta']['latency_s']}s", flush=True)
    for d in docs:
        ex = extract(loaded[d["file"]], d["doc_type"], a.model, a.images)
        fr = []
        for k, v in d["fields"].items():
            f = ex["fields"].get(k)
            pv = f["value"] if f else None
            fr.append({"field": k, "gt": v, "pred": pv, "ok": g.same_value(pv, v, g.kind_of(k)),
                       "status": f and f["check"]["status"], "confidence": f and f["confidence"]})
        tbl = {t: match_rows(ex["tables"].get(t, []), d[t]) for t in ("line_items", "damage_items") if t in d}
        ver = [x for x in fr if x["status"] == "verified"]
        entry = {"file": d["file"], "doc_type": d["doc_type"], "scanned": d.get("scanned", False),
                 "classified": cls.get(d["file"], {}).get("doc_type"), "fields_ok": sum(x["ok"] for x in fr),
                 "fields": len(fr), "verified": len(ver), "verified_correct": sum(x["ok"] for x in ver), "tables": tbl,
                 "latency_s": ex["latency_s"], "tokens_out": sum(m.get("output_tokens") or 0 for m in ex["calls"]),
                 "field_detail": fr}
        report["docs"].append(entry)
        t = "; ".join(f"{k}: rows {v['matched']}/{v['gt_rows']} (pred {v['pred_rows']}) cells {v['cells_ok']}/{v['cells']}"
                      for k, v in tbl.items())
        print(f"extract  {d['file']:42s} fields {entry['fields_ok']}/{len(fr)}  verified-correct {entry['verified_correct']}/{len(ver)}"
              f"  {t}  {ex['latency_s']}s {entry['tokens_out']}tok", flush=True)
        for x in fr:
            if not x["ok"]:
                print(f"         x {x['field']}: gt={x['gt']!r} pred={x['pred']!r} ({x['status']})", flush=True)
        for v in tbl.values():
            for m in v["misses"][:8]:
                print(f"         x row {m}", flush=True)
    docs_r = report["docs"]
    cells = sum(t["cells"] for e in docs_r for t in e["tables"].values())
    report["summary"] = {
        "field_accuracy": round(sum(e["fields_ok"] for e in docs_r) / max(sum(e["fields"] for e in docs_r), 1), 4),
        "cell_accuracy": round(sum(t["cells_ok"] for e in docs_r for t in e["tables"].values()) / max(cells, 1), 4),
        "class_accuracy": round(sum(cls[d["file"]]["doc_type"] == d["doc_type"] for d in docs) / len(docs), 4) if cls else None,
        "verified_precision": round(sum(e["verified_correct"] for e in docs_r) / max(sum(e["verified"] for e in docs_r), 1), 4),
        "extract_seconds": round(sum(e["latency_s"] for e in docs_r), 1)}
    out = settings.data_dir / "eval"
    out.mkdir(parents=True, exist_ok=True)
    tag = a.tag or a.model.replace(":", "_").replace("/", "_") + f"_{a.images}"
    (out / f"{tag}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print("SUMMARY", json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()
