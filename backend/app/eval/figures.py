"""Figure eval: photos printed inside PDFs (seed/generate_figures.py) found, captioned and analysed in context.

  python -m app.eval.figures [--model qwen3-vl:4b-instruct] [--rules-only] [--dir seed/out/FIGURES]
  python -m app.eval.figures --config v5-a [--read-side 1024]   (a photo pipeline config of app.eval.triage)

Rules (no model): figure detection precision and recall against truth.json (a match is IoU >= 0.5 on the right page),
kind and caption accuracy (exact text), photo pages.
Model (one photo call per photo figure, with the context the pipeline sends, photo-v3):
- caption check: captions that are wrong for their photo should come back no or partly. Recall = wrong captions
  flagged / wrong captions; precision = right flags / all flags; "unclear" is counted apart;
- subject: names at least one of the photo's keywords;
- JSON failures, guardrail flags, observations, time per photo.
With --config (26 Nov 2026) each photo goes through that config's pipeline, as app.eval.triage runs it (photo-v5:
quick look, full read when needed, close-up check), with the photo's own OCR text as the app sends it.
Results: data/eval/figures_<model or config>/results.json. Synthetic files and openly licensed photos only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import fitz

from app import gpu_lock
from app.config import settings
from app.vision import document as vdoc
from app.vision import figures as vfig

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "seed" / "out" / "FIGURES"
MATCH_IOU = 0.5
FLAGS = ("no", "partly")


def detect(folder: Path, truth: dict) -> tuple[dict, list[tuple[dict, dict]]]:
    """Rules only: the scores and the (truth, found) pairs."""
    t0 = time.time()
    found, photo_pages = [], {}
    for name in truth["files"]:
        c = vdoc.load_pdf(folder / name)
        photo_pages[name] = [p.number for p in c.pages if vfig.photo_page(p)]
        found += [{"file": name, "page": p.number, **f} for p in c.pages for f in (p.meta or {}).get("figures") or []]
    secs = time.time() - t0
    want, used, pairs = truth["figures"], set(), []
    for t in want:
        best, bi = None, 0.0
        for i, f in enumerate(found):
            if i not in used and f["file"] == t["file"] and f["page"] == t["page"] and vfig._iou(f["bbox"], t["bbox"]) > bi:
                best, bi = i, vfig._iou(f["bbox"], t["bbox"])
        if best is not None and bi >= MATCH_IOU:
            used.add(best)
            pairs.append((t, found[best], bi))
    tp = len(pairs)
    scores = {"truth": len(want), "found": len(found), "matched": tp,
              "precision": round(tp / len(found), 3) if found else None,
              "recall": round(tp / len(want), 3) if want else None,
              "mean_iou": round(sum(p[2] for p in pairs) / tp, 3) if tp else None,
              "kind_ok": f"{sum(t['kind'] == f['kind'] for t, f, _ in pairs)}/{tp}",
              "caption_ok": f"{sum(t['caption'] == f['caption'] for t, f, _ in pairs)}/{tp}",
              "photo_pages": photo_pages, "seconds": round(secs, 1)}
    return scores, [(t, f) for t, f, _ in pairs]


def analyse(folder: Path, truth: dict, pairs: list[tuple[dict, dict]], model: str, cfg: dict | None = None,
            read_side: int = 1024) -> tuple[dict, list[dict]]:
    """One photo call per matched photo, with the context the pipeline would send (pipeline.photo_context). `cfg`: a
    photo pipeline config of app.eval.triage, run as the app runs it."""
    from app.vision.tasks.photo import analyze_photo

    if cfg is not None:
        from app.eval import triage

        def analyze_photo(data, model, context=None):  # noqa: F811  (the config's pipeline in place of photo-v3)
            printed = (triage._printed(vdoc.load_image(data, ocr=True).pages[0].lines)
                       if cfg["pipeline"] == "v5" else None)
            return triage.run_photo(cfg, data, context, printed, read_side)

    per_page: dict[tuple[str, int], int] = {}
    for _, f in pairs:
        if f["kind"] == "photo":
            per_page[(f["file"], f["page"])] = per_page.get((f["file"], f["page"]), 0) + 1
    rows = []
    for t, f in pairs:
        if t["kind"] != "photo" or f["kind"] != "photo":
            continue
        with fitz.open(folder / f["file"]) as d:
            data = vfig.crop(d[f["page"] - 1], f["bbox"])
        doc_type = truth["files"][f["file"]].get("doc_type")
        ctx = {"where": "figure", "doc_type": None if doc_type == "photo" else doc_type, "filename": f["file"],
               "page": f["page"], "k": f["k"], "of": per_page[(f["file"], f["page"])], "caption": f["caption"],
               "nearby": f["nearby"]}
        row = {"file": f["file"], "page": f["page"], "k": f["k"], "photo": t["photo"], "caption": f["caption"],
               "caption_true": t["caption_true"], "keywords": t["keywords"]}
        try:
            r = analyze_photo(data, model, context=ctx)
        except Exception as e:  # noqa: BLE001  (a reply that is not valid JSON counts against the model)
            rows.append({**row, "error": f"{type(e).__name__}: {e}"[:300]})
            print(f"  {f['file']} p{f['page']}#{f['k']}: FAILED {type(e).__name__}", flush=True)
            continue
        subject = (r["subject"] or "").lower()
        # what the app tells the reviewer: photo-v3 sends a no or partly to review; photo-v5's code decides
        # (photo_v5.caption_mismatch) and sends the photo to a look
        flag = bool(r.get("caption_mismatch")) if r.get("pipeline") == "v5" else r["caption_match"] in FLAGS
        row.update(caption_match=r["caption_match"], caption_note=r["caption_note"], caption_flag=flag,
                   group=r.get("group"), subject=r["subject"],
                   image_kind=r["image_kind"], subject_hit=any(k in subject for k in t["keywords"]),
                   observations=len(r["observations"]), guardrail_flags=len(r["guardrail_flags"]),
                   latency_s=r["meta"].get("latency_s"), output_tokens=r["meta"].get("output_tokens"), review=r["review"],
                   done_reason=r["meta"].get("done_reason"), tok_s=r["meta"].get("tok_s"),
                   num_gpu=(r["meta"].get("options") or {}).get("num_gpu"))
        rows.append(row)
        print(f"  {f['file']} p{f['page']}#{f['k']}: caption_true={t['caption_true']} match={r['caption_match']:8s} "
              f"subject_hit={row['subject_hit']} obs={row['observations']} {row['latency_s']:.1f}s "
              f"{row['output_tokens']}tok gpu={row['num_gpu']} :: {r['subject'][:60]}", flush=True)
    ok = [r for r in rows if "error" not in r]
    captioned = [r for r in ok if r["caption"]]
    wrong = [r for r in captioned if r["caption_true"] is False]
    flagged = [r for r in captioned if r["caption_match"] in FLAGS]
    right_flags = [r for r in flagged if r["caption_true"] is False]
    app_flags = [r for r in captioned if r["caption_flag"]]
    lat = [r["latency_s"] for r in ok if r["latency_s"] is not None]
    scores = {"model": model, "photos": len(rows), "json_failures": len(rows) - len(ok),
              "caption_recall": f"{len(right_flags)}/{len(wrong)}",
              "caption_precision": f"{len(right_flags)}/{len(flagged)}",
              # the gate: wrong captions the app flags to the reviewer, and true captions it flags by mistake
              "app_caption_recall": f"{sum(1 for r in app_flags if r['caption_true'] is False)}/{len(wrong)}",
              "app_true_flagged": f"{sum(1 for r in app_flags if r['caption_true'])}/"
                                  f"{sum(1 for r in captioned if r['caption_true'])}",
              "caption_unclear": sum(r["caption_match"] == "unclear" for r in captioned),
              "true_captions_confirmed": f"{sum(r['caption_match'] == 'yes' for r in captioned if r['caption_true'])}/"
                                         f"{sum(1 for r in captioned if r['caption_true'])}",
              "no_caption_none": f"{sum(r['caption_match'] == 'none' for r in ok if not r['caption'])}/"
                                 f"{sum(1 for r in ok if not r['caption'])}",
              "subject_hits": f"{sum(r['subject_hit'] for r in ok)}/{len(ok)}",
              "guardrail_flags": sum(r["guardrail_flags"] for r in ok),
              "mean_latency_s": round(sum(lat) / len(lat), 1) if lat else None, "total_s": round(sum(lat), 1)}
    return scores, rows


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=settings.model_photo)
    ap.add_argument("--dir", default=str(DEFAULT_DIR))
    ap.add_argument("--rules-only", action="store_true", help="figure detection and captions only (no model calls)")
    ap.add_argument("--config", help="a photo pipeline config of app.eval.triage (v3, v5-a ... v5-d)")
    ap.add_argument("--read-side", type=int, default=1024, help="with --config: the full read's long side (px)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    folder = Path(a.dir)
    if not (folder / "truth.json").exists():
        from seed.generate_figures import build
        build(folder)
    truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
    det, pairs = detect(folder, truth)
    print("detection:", json.dumps(det), flush=True)
    res: dict = {"figures_version": vfig.VERSION, "detection": det}
    cfg = None
    if a.config:
        from app.eval.triage import CONFIGS

        cfg = CONFIGS[a.config]
        a.model = cfg["read"]
    if not a.rules_only:
        with gpu_lock.hold(f"eval figures ({a.config or a.model})"):
            res["model"], res["rows"] = analyse(folder, truth, pairs, a.model, cfg, a.read_side)
        res["model"]["config"] = a.config
        print("model:", json.dumps(res["model"]), flush=True)
    name = "rules" if a.rules_only else (a.config + ("" if a.read_side == 1024 else f"_{a.read_side}") if a.config else a.model)
    out = settings.data_dir / "eval" / f"figures_{name.replace(':', '_')}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print(f"-> {out}", flush=True)


if __name__ == "__main__":
    main()
