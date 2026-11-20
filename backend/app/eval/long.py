"""Long-file eval (--set long): are the documents inside long files found, and then read correctly?

  python -m app.eval --set long [--e2e] [--tag T]        (files: python -m seed.generate_long)

Split mode: each file is read as ingest does (image-coverage OCR included), classified whole and split exactly as the
classify job does (pipeline._plan_split), then scored against the expected parts: cut positions, page ranges and
types, and repeated documents. --e2e: every found part whose pages and type match an expected part is extracted as the
pipeline would and scored against the seed claim's ground truth (fields, verified precision, table cells)."""
from __future__ import annotations

import json
import time

from app.config import settings
from app.eval.__main__ import GT_DIR, gpu_summary, match_rows, models_of, table_stats
from app.services import segments
from app.vision import document, ocr_reread
from app.vision import grounding as g
from app.vision.document import DocContent
from app.vision.providers.ollama import compact
from app.vision.tasks.classify import classify
from app.vision.tasks.extract import extract

LONG = settings.data_dir.parent / "seed" / "out" / "LONG"


def _sets(content: DocContent, a: int, b: int) -> list[frozenset]:
    out = []
    for p in content.pages:
        if a <= p.number <= b:
            s = segments._shingles(" ".join(l.text for l in p.lines))
            if len(s) >= segments.MIN_SHINGLES:
                out.append(s)
    return out


def _sub(content: DocContent, a: int, b: int) -> DocContent:
    """One part of a file, as a segment is read: its pages keep their numbers, and the PDF they come from."""
    return DocContent(content.kind, [p for p in content.pages if a <= p.number <= b], path=content.path)


def _score_fields(ex: dict, truth: dict) -> dict:
    fr = []
    for k, v in truth["fields"].items():
        f = ex["fields"].get(k)
        pv = f["value"] if f else None
        fr.append({"field": k, "gt": v, "pred": pv, "ok": g.same_value(pv, v, g.kind_of(k)), "status": f and f["check"]["status"]})
    tbl = {t: match_rows(ex["tables"].get(t, []), truth[t]) for t in ("line_items", "damage_items") if t in truth}
    ver = [x for x in fr if x["status"] == "verified"]
    return {"fields_ok": sum(x["ok"] for x in fr), "fields": len(fr), "verified": len(ver),
            "verified_correct": sum(x["ok"] for x in ver), "tables": tbl, "misses": [x for x in fr if not x["ok"]]}


def main(a) -> None:
    from app.services.pipeline import _plan_split

    truth = json.loads((LONG / "ground_truth_long.json").read_text(encoding="utf-8"))
    short = {d["file"]: d for d in json.loads((GT_DIR / "ground_truth.json").read_text(encoding="utf-8"))["documents"]}
    files = [f for f in truth["files"] if not a.docs or f["file"] in a.docs.split(",")]
    tm, vm = models_of(a)  # --model and friends choose the extraction models here too (splitting stays the pipeline's)
    report = {"set": "long", "e2e": a.e2e, "segment": settings.segment, "text_model": tm,
              "vision_model": vm, "temperature": settings.temperature,
              "gpu_layers": {k: v[0] for k, v in settings.gpu_layers.items()}, "started": time.strftime("%Y-%m-%d %H:%M"),
              "files": []}
    for f in files:
        t0 = time.time()
        content = document.load_pdf(LONG / f["file"])
        ocr_reread.reread_doc(content)  # as ingest does
        t_read = round(time.time() - t0, 1)
        t1 = time.time()
        whole = classify(content)
        plan = _plan_split(content) if settings.segment else None
        t_split = round(time.time() - t1, 1)
        nums = [p.number for p in content.pages]
        if plan:
            pred = [{"pages": [p.start, p.end], "doc_type": p.doc_type, "confidence": p.confidence, "reason": p.reason,
                     "how": p.how} for p in plan["parts"]]
        else:
            pred = [{"pages": [nums[0], nums[-1]], "doc_type": whole["doc_type"], "confidence": whole["confidence"],
                     "reason": "whole file", "how": "classify"}]
        for i, p in enumerate(pred):  # repeats, as segments.duplicate_of does against the earlier parts
            mine = _sets(content, *p["pages"])
            p["duplicate_of"] = next((j for j in range(i) if segments.same_pages(mine, _sets(content, *pred[j]["pages"]))), None)
        exp = f["parts"]
        key = lambda p: (p["pages"][0], p["pages"][1])  # noqa: E731
        exp_by = {key(p): p for p in exp}
        cuts_p, cuts_e = {p["pages"][0] for p in pred[1:]}, {p["pages"][0] for p in exp[1:]}
        entry = {"file": f["file"], "pages": f["pages"], "expected": len(exp), "predicted": len(pred),
                 "ranges_ok": sum(key(p) in exp_by for p in pred),
                 "exact_ok": sum(key(p) in exp_by and exp_by[key(p)]["doc_type"] == p["doc_type"] for p in pred),
                 "cuts_tp": len(cuts_p & cuts_e), "cuts_pred": len(cuts_p), "cuts_exp": len(cuts_e),
                 "repeats_exp": sum(p["duplicate_of"] is not None for p in exp),
                 "repeats_ok": sum(p["duplicate_of"] is not None and key(p) in exp_by and exp_by[key(p)]["duplicate_of"] is not None
                                   for p in pred),
                 "repeats_pred": sum(p["duplicate_of"] is not None for p in pred),
                 "read_s": t_read, "split_s": t_split, "classifier_calls": 1 + (plan["calls"] if plan else 0),
                 "whole_type": whole["doc_type"], "parts": pred, "extract": []}
        print(f"split    {f['file']:22s} parts {entry['exact_ok']}/{len(exp)} exact (pred {len(pred)})  cuts "
              f"{entry['cuts_tp']}/{len(cuts_e)} (pred {len(cuts_p)})  repeats {entry['repeats_ok']}/{entry['repeats_exp']}  "
              f"{t_split}s {entry['classifier_calls']} call(s)", flush=True)
        for p in pred:
            e = exp_by.get(key(p))
            mark = "ok" if e and e["doc_type"] == p["doc_type"] else ("type" if e else "x")
            print(f"         {mark:4s} pp.{p['pages'][0]}-{p['pages'][1]} {p['doc_type']} ({p['confidence']}, {p['reason']}, {p['how']})"
                  + (f" repeat of part {p['duplicate_of'] + 1}" if p["duplicate_of"] is not None else ""), flush=True)
        if a.e2e:
            for p in pred:
                e = exp_by.get(key(p))
                if not e or e["doc_type"] != p["doc_type"] or not e["source"] or p["duplicate_of"] is not None:
                    continue
                t2 = time.time()
                ex = extract(_sub(content, *p["pages"]), p["doc_type"], text_model=tm, vision_model=vm,
                             refine=not a.no_refine)
                sc = _score_fields(ex, short[e["source"]])
                sc.update({"part": p["pages"], "source": e["source"], "latency_s": ex["latency_s"], "wall_s": round(time.time() - t2, 1),
                           "calls": [{**compact(m), "table": bool(m.get("table"))} for m in ex["calls"]], **table_stats(ex)})
                entry["extract"].append(sc)
                t = "; ".join(f"{k}: rows {v['matched']}/{v['gt_rows']} cells {v['cells_ok']}/{v['cells']}" for k, v in sc["tables"].items())
                print(f"extract  {f['file']:22s} pp.{p['pages'][0]}-{p['pages'][1]} {e['source']:36s} fields {sc['fields_ok']}/{sc['fields']} "
                      f"verified-correct {sc['verified_correct']}/{sc['verified']}  {t}  {ex['latency_s']}s", flush=True)
                for m in sc["misses"]:
                    print(f"         x {m['field']}: gt={m['gt']!r} pred={m['pred']!r} ({m['status']})", flush=True)
        report["files"].append(entry)
    fs = report["files"]
    exs = [x for e in fs for x in e["extract"]]
    cells = sum(t["cells"] for x in exs for t in x["tables"].values())
    s = {"files": len(fs), "files_exact": sum(e["exact_ok"] == e["expected"] == e["predicted"] for e in fs),
         "parts_expected": sum(e["expected"] for e in fs), "parts_predicted": sum(e["predicted"] for e in fs),
         "parts_exact": sum(e["exact_ok"] for e in fs), "parts_range_ok": sum(e["ranges_ok"] for e in fs),
         "cut_precision": round(sum(e["cuts_tp"] for e in fs) / max(sum(e["cuts_pred"] for e in fs), 1), 4),
         "cut_recall": round(sum(e["cuts_tp"] for e in fs) / max(sum(e["cuts_exp"] for e in fs), 1), 4),
         "repeats_found": sum(e["repeats_ok"] for e in fs), "repeats_expected": sum(e["repeats_exp"] for e in fs),
         "repeats_false": sum(e["repeats_pred"] - e["repeats_ok"] for e in fs),
         "pages": sum(e["pages"] for e in fs), "read_seconds": round(sum(e["read_s"] for e in fs), 1),
         "split_seconds": round(sum(e["split_s"] for e in fs), 1), "classifier_calls": sum(e["classifier_calls"] for e in fs)}
    if a.e2e:
        s.update({"e2e_parts": len(exs),
                  "field_accuracy": round(sum(x["fields_ok"] for x in exs) / max(sum(x["fields"] for x in exs), 1), 4),
                  "verified_precision": round(sum(x["verified_correct"] for x in exs) / max(sum(x["verified"] for x in exs), 1), 4),
                  "cell_accuracy": round(sum(t["cells_ok"] for x in exs for t in x["tables"].values()) / max(cells, 1), 4),
                  "extract_seconds": round(sum(x["latency_s"] for x in exs), 1),
                  "extract_calls": sum(len(x["calls"]) for x in exs),
                  "cut_off_calls": sum(1 for x in exs for m in x["calls"] if m.get("done_reason") == "length"),
                  "rows_rules": sum(x["rows_rules"] for x in exs), "rows_model": sum(x["rows_model"] for x in exs),
                  "table_calls": sum(x["table_calls"] for x in exs),
                  "gpu": gpu_summary([m for x in exs for m in x["calls"]])})
    report["summary"] = s
    out = settings.data_dir / "eval"
    out.mkdir(parents=True, exist_ok=True)
    tag = a.tag or f"long_{tm.replace(':', '_')}{'_e2e' if a.e2e else ''}"
    (out / f"{tag}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print("SUMMARY", json.dumps(s), flush=True)
