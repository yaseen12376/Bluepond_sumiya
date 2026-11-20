"""Extraction / classification eval against the synthetic ground truth (PRD 2.3 quality measure).

  python -m app.eval --model qwen3.5:9b [--docs fnol.pdf,policy.pdf] [--images auto] [--no-classify]
  python -m app.eval --set tables     (python -m seed.generate_docs --set tables: Xactimate-style estimates in both
                                       column layouts, a multi-page invoice ledger and a scanned estimate)
Classification runs first for all docs (fast model), then extraction, so each model loads once. The summary also says
where each call ran (`gpu`: forced layers and the model's share in VRAM, from the per-call metadata) and how table rows
were read (`rows_rules` / `rows_model`, and `table_calls_digital`: calls that asked the model for rows of a document
with a text layer). `verified_precision` is the grounding check's; with app/vision/confidence_v1.json fitted,
`calibrated` gives the app's own Verified (vision/confidence.assess, re-reads included): precision, coverage, and
the values sent to review. The weights were fitted on these documents among others, so this is an in-sample check;
the held-out numbers are in data/eval/calib_<tag>_fit.json."""
from __future__ import annotations

import argparse
import json
import sys
import time
from difflib import SequenceMatcher

from app import gpu_lock
from app.config import settings
from app.vision import document, ocr_reread
from app.vision import grounding as g
from app.vision.providers.ollama import compact
from app.vision.tasks.classify import classify
from app.vision.tasks.extract import extract

GT_DIR = settings.data_dir.parent / "seed" / "out" / "CLM-78452"
TABLES_DIR = settings.data_dir.parent / "seed" / "out" / "TABLES"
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
    ap.add_argument("--set", default="short", choices=["short", "long", "tables"],
                    help="long: the long-document set (seed/generate_long); tables: the table set (generate_docs --set tables)")
    ap.add_argument("--e2e", action="store_true", help="long set: classify -> split -> route -> extract, as the pipeline does")
    ap.add_argument("--no-calibrated", action="store_true",
                    help="skip the calibrated verdict (vision/confidence.assess, with its targeted re-reads)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    # one measurement at a time on the shared GPU (waits for other sessions and for the main app's queue)
    with gpu_lock.hold(f"eval {a.set} set" + (f" ({a.tag})" if a.tag else "")):
        return _run(a)


def gpu_summary(calls: list[dict]) -> dict:
    """Where the eval's model calls ran, from their metadata: forced GPU layers (`num_gpu`; None = Ollama's own
    placement) against each model's planned GPU_LAYERS step, and the model's share in VRAM (size_vram / size)."""
    live = [m for m in calls if not m.get("cached")]
    below = []
    for m in live:
        plan = (settings.gpu_layers.get(m.get("model") or "") or [(None, 0)])[0][0]
        if plan is not None and (m.get("num_gpu") is None or m["num_gpu"] < plan):
            below.append({k: m.get(k) for k in ("model", "pages", "num_gpu", "gpu_share", "latency_s")})
    shares = [m["gpu_share"] for m in live if m.get("gpu_share") is not None]
    layers = [m["num_gpu"] for m in live if m.get("num_gpu") is not None]
    return {"calls": len(live), "at_planned_layers": len(live) - len(below), "below_planned": below[:20],
            "min_layers": min(layers) if layers else None, "min_gpu_share": min(shares) if shares else None,
            "max_gpu_share": max(shares) if shares else None}


def calibrated(docs: list[dict], loaded: dict, exs: dict) -> dict | None:
    """The verdict the extract job gives each value (vision/confidence.assess: the fitted weights, the claim's other
    documents, the targeted re-read of disputed values). None without a weights file. The set's documents are one
    claim, so each sees the others' values."""
    from app.vision import confidence as cf

    model = cf.load_weights()
    if model is None:
        return None
    peers = cf.peers_from([(d["file"], exs[d["file"]]["fields"]) for d in docs])
    out, calls, t0 = {}, [], time.time()
    for d in docs:
        ex = exs[d["file"]]
        res = cf.assess(loaded[d["file"]], d["doc_type"], ex["fields"], peers=peers.get(d["file"]),
                        rows_result=ex.get("rows_result"), reread=settings.reread, model=model)
        out[d["file"]] = res
        calls += [v["reread"]["meta"] for v in res.values() if (v.get("reread") or {}).get("meta")]
    return {"threshold": model.threshold, "fitted": model.meta.get("fitted"), "docs": out, "calls": calls,
            "seconds": round(time.time() - t0, 1)}


def calibrated_summary(cal: dict, docs_r: list[dict]) -> dict:
    """Precision and coverage of the calibrated Verified over the values with a prediction (narrative fields have no
    verdict), by the eval's own metric and by the calibration's label (free text that starts with its key is right)."""
    from app.vision import confidence as cf

    rows = [x for e in docs_r for x in e["field_detail"] if x.get("p") is not None]
    ver = [x for x in rows if x["cal_verified"]]
    ok = sum(x["ok"] for x in ver)
    accepted = sum(cf.label_right(x["pred"], x["gt"], g.kind_of(x["field"])) for x in ver)
    rr = [v["reread"] for d in cal["docs"].values() for v in d.values() if v.get("reread")]
    return {"threshold": round(cal["threshold"], 4), "fitted": cal["fitted"], "values": len(rows), "verified": len(ver),
            "verified_correct": ok, "precision": round(ok / len(ver), 4) if ver else None,
            "precision_accepted": round(accepted / len(ver), 4) if ver else None,
            "coverage": round(len(ver) / len(rows), 4) if rows else None,
            "wrong_values": sum(1 for x in rows if not x["ok"]),
            "wrong_verified": [x["field"] for x in ver if not x["ok"]],
            "right_to_review": sum(1 for x in rows if x["ok"] and not x["cal_verified"]),
            "rereads": len(rr), "reread_disagree": sum(1 for x in rr if x.get("status") == "disagree"),
            "reread_seconds": round(sum(x.get("latency_s") or 0 for x in rr), 1), "seconds": cal["seconds"]}


def table_stats(ex: dict) -> dict:
    """How the document's table rows were read: by rules (vision/rows.py or the older text-layer parser) or by the
    model, and how many model calls asked for rows."""
    rows = [r for t in ex["tables"].values() for r in t]
    return {"rows_rules": sum(1 for r in rows if r.get("method") in ("rows", "layout")),
            "rows_model": sum(1 for r in rows if r.get("method") == "model"),
            "table_calls": sum(1 for m in ex["calls"] if m.get("table")), "table_method": ex.get("table_method")}


def models_of(a) -> tuple[str, str]:
    """A run's extraction models, for every set: --text-model / --vision-model, else --model, else MODEL_TEXT /
    MODEL_VISION. (Until 21 Nov the long set ignored the options, so a "--model" long run measured the default.)"""
    return a.text_model or a.model or settings.model_text, a.vision_model or a.model or settings.model_vision


def _run(a) -> None:
    if a.set == "long":
        from app.eval.long import main as long_main

        return long_main(a)
    tm, vm = models_of(a)
    gt_dir = TABLES_DIR if a.set == "tables" else GT_DIR
    gt = json.loads((gt_dir / "ground_truth.json").read_text(encoding="utf-8"))
    docs = [d for d in gt["documents"] if not a.docs or d["file"] in a.docs.split(",")]
    loaded = {d["file"]: document.load(gt_dir / d["file"]) for d in docs}
    for c in loaded.values():
        ocr_reread.reread_doc(c)  # as ingest does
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
    exs = {}
    for d in docs:
        t0 = time.time()
        ex = extract(loaded[d["file"]], d["doc_type"], images=a.images, text_model=tm, vision_model=vm, refine=not a.no_refine)
        exs[d["file"]] = ex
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
                 "calls": [{**compact(m), "table": bool(m.get("table"))} for m in ex["calls"]],
                 "classify_call": compact(c["meta"]) if c else None, **table_stats(ex), "rows_read": ex.get("rows_read"),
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
    cal = None if a.no_calibrated else calibrated(docs, loaded, exs)
    if cal:
        for e in report["docs"]:
            res = cal["docs"][e["file"]]
            for x in e["field_detail"]:
                c = (res.get(x["field"]) or {}).get("calibrated") if x["pred"] not in (None, "") else None
                x["p"], x["cal_verified"] = (c["p"], c["verified"]) if c else (None, None)
                if c and not c["verified"]:
                    x["failed"] = c["failed"]
                if (res.get(x["field"]) or {}).get("reread"):
                    rr = res[x["field"]]["reread"]
                    x["reread"] = {k: rr.get(k) for k in ("status", "value", "latency_s")}
            print(f"verdict  {e['file']:42s} calibrated "
                  f"{sum(1 for x in e['field_detail'] if x.get('cal_verified'))}/"
                  f"{sum(1 for x in e['field_detail'] if x.get('p') is not None)} Verified"
                  + "".join(f"; {x['field']} p={x['p']:.3f} ({(x.get('failed') or [''])[0]})"
                            for x in e["field_detail"] if x.get("p") is not None and not x["cal_verified"]), flush=True)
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
        "classify_seconds": round(sum(c["meta"].get("latency_s") or 0 for c in cls.values()), 1) if cls else None,
        "rows_rules": sum(e["rows_rules"] for e in docs_r), "rows_model": sum(e["rows_model"] for e in docs_r),
        "table_calls": sum(e["table_calls"] for e in docs_r),
        # line-item tables (estimates, invoices) of documents with a text layer: the rules read those rows
        "table_calls_digital": sum(e["table_calls"] for e in docs_r if e["doc_type"] in ("estimate", "invoice")
                                   and not e["scanned"] and "_photo" not in e["file"]),
        "gpu": gpu_summary([m for e in docs_r for m in e["calls"]] + [c["meta"] for c in cls.values()]
                           + (cal["calls"] if cal else []))}
    report["summary"]["s_per_page"] = round(report["summary"]["extract_seconds"] / max(report["summary"]["pages"], 1), 1)
    # verified_precision above is the grounding check's "verified"; this is the app's calibrated Verified
    report["summary"]["calibrated"] = calibrated_summary(cal, docs_r) if cal else None
    out = settings.data_dir / "eval"
    out.mkdir(parents=True, exist_ok=True)
    tag = a.tag or tm.replace(":", "_").replace("/", "_") + f"_{a.images}" + ("_tables" if a.set == "tables" else "")
    (out / f"{tag}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print("SUMMARY", json.dumps(report["summary"]), flush=True)


if __name__ == "__main__":
    main()
