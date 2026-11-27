"""Calibrate the field confidence (vision/confidence.py) on the synthetic answer keys (A4, 14 Nov 2026).

  python -m app.eval.calibrate collect [--sets short,tables,long] [--tag calib]   # extraction, under the GPU lock
  python -m app.eval.calibrate reread  [--tag calib]                              # re-read disputed values (GPU)
  python -m app.eval.calibrate fit     [--tag calib] [--target 0.99] [--write]    # CPU only: signals, fit, report

collect: every document of the chosen sets is extracted as the pipeline does (its true type, refine on). Each field's
prediction, grounding check and cited lines are saved with the answer key and the call metadata to
data/eval/calib_<tag>.json, one document at a time, so a crash keeps what was done. Long-set parts are cut at their
true page ranges (splitting has its own eval); a repeated part is left out.

reread: for every field the second reader (vision/kv.py) disputes, the cited region is read again at 300 DPI
(vision/reread.py) and the answer is stored next to the document's record. These are the only re-reads the
pipeline would make, so the stage costs a few small calls.

fit: the documents are loaded again (deterministic: text layer and RapidOCR on the CPU), the signals of every field
with a value are computed (confidence.signals) and labelled by the answer key, and the logistic model is fitted with
leave-one-family-out cross-validation: a document, its scanned copy and its copies inside the long packets form one
family, so no field is scored by a model that saw the same printed values. The verified threshold is the lowest
whose held-out precision is >= --target; coverage, calibration error (ECE) and a Wilson lower bound on the precision
are reported. --write saves the weights fitted on every row as app/vision/confidence_v1.json.

Reviewer outcomes join the fit as rows of the same shape (confidence.Example): numbers and labels only, no text leaves
the database. Export them, then fit with them (each claim is one held-out group):

  python -m app.eval.calibrate corrections [--out data/eval/corrections.json]    # CPU: accepted / corrected / rejected
  python -m app.eval.calibrate fit --tag calib_v2 --corrections data/eval/corrections.json [--write]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.config import settings

SEED_OUT = settings.data_dir.parent / "seed" / "out"
SETS = {"short": SEED_OUT / "CLM-78452", "tables": SEED_OUT / "TABLES", "long": SEED_OUT / "LONG",
        "hard": SEED_OUT / "HARD"}  # hard: degraded scans of the other two (python -m seed.generate_hard)
EVAL_DIR = settings.data_dir / "eval"


def family(name: str) -> str:
    """The content family of a fixture: a document, its scanned or photographed copy and its copies inside the long
    packets print the same values, so they are held out together."""
    stem = Path(name).stem.split("__")[0]  # HARD copies: <source>__fax, <source>__phone
    for suf in ("_scanned", "_photo"):
        if stem.endswith(suf):
            stem = stem[: -len(suf)]
    if stem.startswith("xact_"):
        return "xact_estimate"  # the RCV and remove/replace layouts print one estimate
    return stem


def _records_path(tag: str) -> Path:
    return EVAL_DIR / f"calib_{tag}.json"


def load_records(tag: str) -> dict:
    p = _records_path(tag)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_records(tag: str, rec: dict) -> None:
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    p = _records_path(tag)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=1, default=str), encoding="utf-8")
    tmp.replace(p)


# ---------------------------------------------------------------- the fixtures
def fixtures(sets: list[str]) -> list[dict]:
    """Every document to extract: set, file, page range (long-set parts), type, answer-key fields, family, claim."""
    out = []
    for s in sets:
        d = SETS[s]
        if s in ("short", "tables", "hard"):
            gt = json.loads((d / "ground_truth.json").read_text(encoding="utf-8"))
            for doc in gt["documents"]:
                out.append({"key": f"{s}:{doc['file']}", "set": s, "file": doc["file"], "pages": None,
                            "doc_type": doc["doc_type"], "gt": doc["fields"], "family": family(doc["file"]),
                            "claim": doc.get("claim") or gt.get("claim_id") or s, "scanned": bool(doc.get("scanned")),
                            "degrade": doc.get("degrade")})
        else:
            gt = json.loads((d / "ground_truth_long.json").read_text(encoding="utf-8"))
            short = {x["file"]: x for x in json.loads((SETS["short"] / "ground_truth.json").read_text(encoding="utf-8"))["documents"]}
            for f in gt["files"]:
                for p in f["parts"]:
                    if not p.get("source") or p.get("duplicate_of") is not None:
                        continue
                    src = short[p["source"]]
                    a, b = p["pages"]
                    out.append({"key": f"long:{f['file']}:{a}-{b}", "set": "long", "file": f["file"], "pages": [a, b],
                                "doc_type": p["doc_type"], "gt": src["fields"], "family": family(p["source"]),
                                "claim": f"{gt.get('source_claim') or 'LONG'}/long", "scanned": bool(src.get("scanned"))})
    return out


_DOCS: dict[str, object] = {}


def load_doc(fx: dict):
    """The fixture's DocContent, as ingest reads it (a long-set part keeps the packet's page numbers and path)."""
    from app.vision import document
    from app.vision.document import DocContent

    path = SETS[fx["set"]] / fx["file"]
    whole = _DOCS.get(str(path))
    if whole is None:
        from app.vision import ocr_reread

        whole = document.load(path)
        ocr_reread.reread_doc(whole)  # as ingest does
        _DOCS[str(path)] = whole
    if not fx.get("pages"):
        return whole
    a, b = fx["pages"]
    return DocContent(whole.kind, [p for p in whole.pages if a <= p.number <= b], path=whole.path)


# ---------------------------------------------------------------- collect (GPU)
def collect(a) -> None:
    from app import gpu_lock
    from app.vision.providers.ollama import compact
    from app.vision.tasks.extract import extract

    rec = load_records(a.tag) if not a.fresh else {}
    rec.setdefault("version", 1)
    rec.setdefault("settings", {"text_model": settings.model_text, "vision_model": settings.model_vision,
                                "temperature": settings.temperature,
                                "gpu_layers": {k: v[0] for k, v in settings.gpu_layers.items()}})
    rec.setdefault("docs", {})
    todo = [fx for fx in fixtures(a.sets.split(",")) if fx["key"] not in rec["docs"] or a.redo]
    print(f"calibrate collect: {len(todo)} document(s) to extract, {len(rec['docs'])} already recorded", flush=True)
    with gpu_lock.hold(f"a4 calibrate collect ({a.tag})"):
        for fx in todo:
            doc = load_doc(fx)
            t0 = time.time()
            try:
                ex = extract(doc, fx["doc_type"], refine=True)
            except Exception as e:  # noqa: BLE001  (one failed document must not lose the others)
                print(f"  {fx['key']:58s} FAILED {type(e).__name__}: {e}", flush=True)
                continue
            wall = round(time.time() - t0, 1)
            rec["docs"][fx["key"]] = {**fx, "fields": ex["fields"], "tables": ex["tables"], "rows_read": ex.get("rows_read"),
                                      "table_method": ex.get("table_method"), "pages_read": ex.get("pages_read"),
                                      "calls": [compact(m) for m in ex["calls"]], "latency_s": ex["latency_s"], "wall_s": wall,
                                      "ocr_used": ex.get("ocr_used"), "collected": time.strftime("%Y-%m-%d %H:%M:%S")}
            save_records(a.tag, rec)
            st = ex["summary"]
            print(f"  {fx['key']:58s} {st['verified']}/{st['fields']} verified, {st['calls']} call(s), {ex['latency_s']}s",
                  flush=True)
    print(f"calibrate collect: done, {len(rec['docs'])} document(s) in {_records_path(a.tag)}", flush=True)


# ---------------------------------------------------------------- reread (GPU)
def reread_stage(a) -> None:
    from app import gpu_lock
    from app.vision import confidence as cf
    from app.vision import reread

    rec = load_records(a.tag)
    if not rec.get("docs"):
        sys.exit(f"no records for tag {a.tag}: run collect first")
    fx_by = {fx["key"]: fx for fx in fixtures(list(SETS))}
    peers = _peers(rec)
    jobs = []
    for key, d in rec["docs"].items():
        if a.sets and d["set"] not in a.sets.split(","):
            continue
        doc = load_doc(fx_by.get(key) or d)
        ctx = cf.context(doc, d["doc_type"], d["fields"], peers=peers.get(key))
        sigs = {name: cf.field_signals(name, f, doc, d["doc_type"], ctx) for name, f in d["fields"].items()
                if name in d["gt"] and f.get("value")}
        for name in reread.plan(sigs):
            if a.redo or name not in (d.get("reread") or {}):
                jobs.append((key, d, doc, name, d["fields"][name], sigs[name]))
    print(f"calibrate reread: {len(jobs)} disputed value(s)", flush=True)
    if not jobs:
        return
    with gpu_lock.hold(f"a4 calibrate reread ({a.tag})"):
        for key, d, doc, name, f, sig in jobs:
            try:
                r = reread.reread_field(doc, d["doc_type"], name, f, sig)
            except Exception as e:  # noqa: BLE001  (one failed call must not lose the others)
                print(f"  {key:58s} {name:22s} FAILED {type(e).__name__}: {e}", flush=True)
                continue
            d.setdefault("reread", {})[name] = r
            save_records(a.tag, rec)
            print(f"  {key:58s} {name:22s} {f.get('value')!r} -> {r.get('value')!r} ({r.get('status')}, "
                  f"{r.get('latency_s')}s)", flush=True)


def _peers(rec: dict) -> dict:
    from app.vision import confidence as cf

    by_claim: dict[str, list] = {}
    for key, d in rec["docs"].items():
        by_claim.setdefault(str(d.get("claim") or key), []).append((key, d["fields"]))
    out: dict = {}
    for members in by_claim.values():
        out.update(cf.peers_from(members))
    return out


# ---------------------------------------------------------------- fit (CPU)
def fit_stage(a) -> None:
    from app.vision import confidence as cf

    rec = load_records(a.tag)
    if not rec.get("docs"):
        sys.exit(f"no records for tag {a.tag}: run collect first")
    fx_by = {fx["key"]: fx for fx in fixtures(list(SETS))}
    t0 = time.time()
    docs = []
    for key, d in rec["docs"].items():
        docs.append((d, load_doc(fx_by.get(key) or d)))
    print(f"calibrate fit: {len(docs)} document(s) loaded in {time.time() - t0:.1f}s", flush=True)
    examples = cf.examples_from_records(docs)
    if a.corrections:
        examples += cf.examples_from_corrections(json.loads(Path(a.corrections).read_text(encoding="utf-8")))
    report = cf.calibrate(examples, target=a.target, l2=a.l2)
    report["records"] = str(_records_path(a.tag))
    report["settings"] = rec.get("settings")
    out = EVAL_DIR / f"calib_{a.tag}_fit.json"
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(cf.describe(report), flush=True)
    if a.write:
        path = cf.save_weights(report)
        print(f"weights written to {path}", flush=True)
    print(f"report: {out}", flush=True)


# ---------------------------------------------------------------- reviewer outcomes (CPU)
def corrections_rows(db) -> list[dict]:
    """What reviewers decided about scored values, as calibration rows: numbers and labels only, no document text.
    An accepted value was right; a rejected one wrong; a corrected one right only when the correction is the same value
    written another way (confidence.label_right). Only values scored under this code's signals count: their stored
    `x` means what the fit's numbers mean."""
    from sqlalchemy import select

    from app.models import AIOutput, Correction
    from app.vision import confidence as cf
    from app.vision import grounding as g

    last: dict[str, Correction] = {}
    for c in db.scalars(select(Correction).where(Correction.entity == "ai_output").order_by(Correction.id)):
        last[c.ai_output_id] = c
    rows = []
    for o in db.scalars(select(AIOutput).where(AIOutput.output_type == "extraction",
                                               AIOutput.review_status.in_(("accepted", "corrected", "rejected")))):
        c = o.content or {}
        cal = c.get("calibrated") or {}
        if cal.get("signals") != cf.SIGNALS_VERSION or c.get("value") in (None, ""):
            continue
        kind = c.get("kind") or g.kind_of(o.key)
        if o.review_status == "accepted":
            right = True
        elif o.review_status == "rejected":
            right = False
        else:
            fix = last.get(o.id)
            right = bool(fix) and cf.label_right(c.get("value"), fix.corrected_value, kind)
        rows.append({"x": cal.get("x") or {}, "correct": right, "group": o.claim_id, "field": o.key, "kind": kind,
                     "status": (c.get("check") or {}).get("status", ""), "key": o.id, "conflict": bool(cal.get("conflict"))})
    return rows


def export_corrections(a) -> None:
    from app.db import SessionLocal

    with SessionLocal() as db:
        rows = corrections_rows(db)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"calibrate corrections: {len(rows)} reviewer outcome(s), {sum(not r['correct'] for r in rows)} wrong, "
          f"from {len({r['group'] for r in rows})} claim(s) -> {out}", flush=True)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(prog="python -m app.eval.calibrate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--sets", default="short,tables,long")
    c.add_argument("--tag", default="calib")
    c.add_argument("--redo", action="store_true", help="extract documents already recorded again")
    c.add_argument("--fresh", action="store_true", help="start a new record file")
    r = sub.add_parser("reread")
    r.add_argument("--tag", default="calib")
    r.add_argument("--sets", default="", help="only these sets (default: every recorded document)")
    r.add_argument("--redo", action="store_true")
    f = sub.add_parser("fit")
    f.add_argument("--tag", default="calib")
    f.add_argument("--target", type=float, default=0.99)
    f.add_argument("--l2", type=float, default=1.0)
    f.add_argument("--corrections", help="reviewer corrections as confidence examples (numbers only)")
    f.add_argument("--write", action="store_true", help="save the weights as app/vision/confidence_v1.json")
    x = sub.add_parser("corrections", help="export reviewer outcomes as calibration rows (numbers only)")
    x.add_argument("--out", default=str(EVAL_DIR / "corrections.json"))
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    {"collect": collect, "reread": reread_stage, "fit": fit_stage, "corrections": export_corrections}[a.cmd](a)


if __name__ == "__main__":
    main()
