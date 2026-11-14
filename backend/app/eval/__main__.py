"""Extraction / classification eval against the synthetic ground truth (PRD 2.3 quality measure).

  python -m app.eval --model qwen3.5:9b [--docs fnol.pdf,policy.pdf] [--images auto] [--no-classify]
Classification runs first for all docs (fast model), then extraction, so each model loads once."""
from __future__ import annotations

import argparse
import json
import sys
import time
from difflib import SequenceMatcher

from app import gpu_lock
from app.config import settings
from app.vision import document
from app.vision import grounding as g
from app.vision.providers.ollama import compact
from app.vision.tasks.classify import classify
from app.vision.tasks.extract import extract

GT_DIR = settings.data_dir.parent / "seed" / "out" / "CLM-78452"
TEXT_COLS = {"description", "unit", "component", "location", "severity", "title", "measured", "damage_type", "room"}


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
    ap.add_argument("--model", help="one model for every extraction call (default: MODEL_TEXT / MODEL_VISION per call)")
    ap.add_argument("--text-model")
    ap.add_argument("--vision-model")
    ap.add_argument("--classify-model", help="one model for every classification call (default: as the pipeline)")
    ap.add_argument("--docs")
    ap.add_argument("--images", default="auto")
    ap.add_argument("--no-classify", action="store_true")
    ap.add_argument("--no-refine", action="store_true")
    ap.add_argument("--tag")
    ap.add_argument("--set", default="short", choices=["short", "long"], help="long: the long-document set (seed/generate_long)")
    ap.add_argument("--e2e", action="store_true", help="long set: classify -> split -> route -> extract, as the pipeline does")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    # one measurement at a time on the shared GPU (waits for other sessions and for the main app's queue)
    with gpu_lock.hold(f"eval {a.set} set" + (f" ({a.tag})" if a.tag else "")):
        return _run(a)


def _run(a) -> None:
    if a.set == "long":
        from app.eval.long import main as long_main

        return long_main(a)
    tm = a.text_model or a.model or settings.model_text
    vm = a.vision_model or a.model or settings.model_vision
    gt = json.loads((GT_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    docs = [d for d in gt["documents"] if not a.docs or d["file"] in a.docs.split(",")]
    loaded = {d["file"]: document.load(GT_DIR / d["file"]) for d in docs}
    report = {"model": tm if tm == vm else f"{tm} + {vm}", "text_model": tm, "vision_model": vm, "images": a.images,
              "temperature": settings.temperature, "gpu_layers": {k: v[0] for k, v in settings.gpu_layers.items()},
              "sparse": settings.extract_sparse, "refine": not a.no_refine,
              "started": time.strftime("%Y-%m-%d %H:%M"), "docs": []}
    cls = {}
    if not a.no_classify:
        for d in docs:
            c = (classify(loaded[d["file"]], a.classify_model) if a.classify_model
                 else classify(loaded[d["file"]], text_model=a.text_model or a.model, vision_model=a.vision_model))
            cls[d["file"]] = c
            print(f"classify {d['file']:42s} {c['doc_type']:16s} {'OK' if c['doc_type'] == d['doc_type'] else 'WRONG'} "
                  f"conf={c['confidence']} {c['meta']['latency_s']}s", flush=True)
    for d in docs:
        t0 = time.time()
        ex = extract(loaded[d["file"]], d["doc_type"], images=a.images, text_model=tm, vision_model=vm, refine=not a.no_refine)
        wall = round(time.time() - t0, 1)
        fr = []
        for k, v in d["fields"].items():
            f = ex["fields"].get(k)
            pv = f["value"] if f else None
            fr.append({"field": k, "gt": v, "pred": pv, "ok": g.same_value(pv, v, g.kind_of(k)),
                       "status": f and f["check"]["status"], "confidence": f and f["confidence"]})
        tbl = {t: match_rows(ex["tables"].get(t, []), d[t]) for t in ("line_items", "damage_items") if t in d}
        ver = [x for x in fr if x["status"] == "verified"]
        npages = len(loaded[d["file"]].pages)
        c = cls.get(d["file"])
        entry = {"file": d["file"], "doc_type": d["doc_type"], "scanned": d.get("scanned", False),
                 "classified": (c or {}).get("doc_type"), "fields_ok": sum(x["ok"] for x in fr),
                 "fields": len(fr), "verified": len(ver), "verified_correct": sum(x["ok"] for x in ver), "tables": tbl,
                 "latency_s": ex["latency_s"], "wall_s": wall, "pages": npages,
                 "s_per_page": round(ex["latency_s"] / max(npages, 1), 1),
                 "tokens_in": sum(m.get("prompt_tokens") or 0 for m in ex["calls"]),
                 "tokens_out": sum(m.get("output_tokens") or 0 for m in ex["calls"]),
                 "calls": [compact(m) for m in ex["calls"]],
                 "classify_call": compact(c["meta"]) if c else None,
                 "field_detail": fr}
        report["docs"].append(entry)
        t = "; ".join(f"{k}: rows {v['matched']}/{v['gt_rows']} (pred {v['pred_rows']}) cells {v['cells_ok']}/{v['cells']}"
                      for k, v in tbl.items())
        cut = sum(1 for m in ex["calls"] if m.get("done_reason") == "length")
        print(f"extract  {d['file']:42s} fields {entry['fields_ok']}/{len(fr)}  verified-correct {entry['verified_correct']}/{len(ver)}"
              f"  {t}  {ex['latency_s']}s {len(ex['calls'])} call(s) {entry['tokens_in']}+{entry['tokens_out']}tok"
              + (f" CUT-OFF x{cut}" if cut else ""), flush=True)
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
        "extract_seconds": round(sum(e["latency_s"] for e in docs_r), 1),
        "extract_wall_seconds": round(sum(e["wall_s"] for e in docs_r), 1),
        "pages": sum(e["pages"] for e in docs_r),
        "calls": sum(len(e["calls"]) for e in docs_r),
        "tokens_in": sum(e["tokens_in"] for e in docs_r), "tokens_out": sum(e["tokens_out"] for e in docs_r),
        "cut_off_calls": sum(1 for e in docs_r for m in e["calls"] if m.get("done_reason") == "length"),
        "classify_seconds": round(sum(c["meta"].get("latency_s") or 0 for c in cls.values()), 1) if cls else None}
    report["summary"]["s_per_page"] = round(report["summary"]["extract_seconds"] / max(report["summary"]["pages"], 1), 1)
    out = settings.data_dir / "eval"
    out.mkdir(parents=True, exist_ok=True)
    tag = a.tag or tm.replace(":", "_").replace("/", "_") + f"_{a.images}"
    (out / f"{tag}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print("SUMMARY", json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()
