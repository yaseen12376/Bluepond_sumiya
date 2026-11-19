"""Scan-figure eval: photos printed on scanned sheets (seed/generate_scanned_figures.py), found by the layout model and
captioned from the sheet's OCR text (vision/scan_figures.py). CPU only: OCR, the layout model and rules, no LLM.

  python -m app.eval.scans [--dir seed/out/SCANS]

Scores: photo recall and precision (a match is IoU >= 0.5 on the right page), mean IoU, the sheets kept as documents,
captions (OCR text, so a match is a similarity of 0.85 or more after case and spacing), the side each caption came
from, the pages the layout model ran on and its seconds. Results: data/eval/scans/results.json.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time
from pathlib import Path

from app.config import settings
from app.vision import document as vdoc
from app.vision import figures as vfig
from app.vision import scan_figures as sf

DEFAULT_DIR = Path(__file__).resolve().parents[2] / "seed" / "out" / "SCANS"
MATCH_IOU = 0.5
CAPTION_SIM = 0.85


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\s*([:,.])\s*", r"\1 ", (t or "").lower())).strip()


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def _match(want: list[dict], found: list[dict]) -> list[tuple[dict, dict, float]]:
    used, pairs = set(), []
    for t in want:
        best, bi = None, 0.0
        for i, f in enumerate(found):
            if i in used or f["file"] != t["file"] or f["page"] != t["page"]:
                continue
            iou = vfig._iou(f["bbox"], t["bbox"])
            if iou > bi:
                best, bi = i, iou
        if best is not None and bi >= MATCH_IOU:
            used.add(best)
            pairs.append((t, found[best], bi))
    return pairs


def run(folder: Path, truth: dict) -> dict:
    t0 = time.time()
    found, sheets = [], []
    for name in truth["files"]:
        for p in vdoc.load_pdf(folder / name).pages:
            found += [{"file": name, "page": p.number, **f} for f in (p.meta or {}).get("figures") or []]
            sheets += ((p.meta or {}).get("scan_figures") or {}).get("sheets") or []
    secs = time.time() - t0
    want = [t for t in truth["figures"] if t["kind"] == "photo"]
    got = [f for f in found if f["kind"] == "photo"]
    pairs = _match(want, got)
    docs = _match([t for t in truth["figures"] if t["kind"] == "document"], [f for f in found if f["kind"] == "document"])
    caps = [(t, f, similarity(t["caption"], f.get("caption") or "")) for t, f, _ in pairs]
    by_side: dict[str, list[int]] = {}
    for t in want:
        by_side.setdefault(t.get("caption_side") or "-", [0, 0])[1] += 1
    for t, _, _ in pairs:
        by_side[t.get("caption_side") or "-"][0] += 1
    ran = [s for s in sheets if s.get("ran")]
    pages = sum(v["pages"] for v in truth["files"].values())
    return {
        "photos": len(want), "found": len(got), "matched": len(pairs),
        "recall": round(len(pairs) / len(want), 3) if want else None,
        "precision": round(len(pairs) / len(got), 3) if got else None,
        "mean_iou": round(sum(p[2] for p in pairs) / len(pairs), 3) if pairs else None,
        "sheets_as_documents": f"{len(docs)}/{pages}",
        "captions_ok": f"{sum(s >= CAPTION_SIM for _, _, s in caps)}/{len(caps)}",
        "caption_side_ok": f"{sum((f.get('caption_side') or 'below') == t['caption_side'] for t, f, _ in pairs)}/{len(pairs)}",
        "recall_by_caption_side": {k: f"{v[0]}/{v[1]}" for k, v in by_side.items()},
        "model_ran_on": f"{len(ran)}/{len(sheets)} sheets looked at",
        "model_seconds": round(sum(s.get("seconds") or 0 for s in ran), 1),
        "seconds": round(secs, 1), "s_per_page": round(secs / pages, 2) if pages else None,
        "misses": [{"file": t["file"], "page": t["page"], "caption": t["caption"][:60]} for t in want
                   if not any(t is p[0] for p in pairs)],
        "caption_misses": [{"file": t["file"], "page": t["page"], "want": t["caption"][:80],
                            "got": (f.get("caption") or "")[:80], "sim": round(s, 2)} for t, f, s in caps if s < CAPTION_SIM],
        "false_photos": [{"file": f["file"], "page": f["page"], "bbox": f["bbox"], "score": f.get("score")}
                         for f in got if not any(f is p[1] for p in pairs)],
    }


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dir", default=str(DEFAULT_DIR))
    a = ap.parse_args(argv)
    folder = Path(a.dir)
    if not (folder / "truth.json").exists():
        sys.exit("No truth.json: run python -m seed.generate_scanned_figures first.")
    if not sf.available():
        sys.exit("The layout model is missing: run python scripts/fetch_layout_model.py first.")
    res = run(folder, json.loads((folder / "truth.json").read_text(encoding="utf-8")))
    out = settings.data_dir / "eval" / "scans"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    for k in ("photos", "found", "matched", "recall", "precision", "mean_iou", "sheets_as_documents", "captions_ok",
              "caption_side_ok", "recall_by_caption_side", "model_ran_on", "model_seconds", "seconds", "s_per_page"):
        print(f"{k:24} {res[k]}")
    for k in ("misses", "caption_misses", "false_photos"):
        for row in res[k]:
            print(f"{k[:-2] if k.endswith('es') else k[:-1]:14} {row}")
    print("SUMMARY", json.dumps({k: res[k] for k in ("recall", "precision", "mean_iou", "captions_ok", "s_per_page")}))


if __name__ == "__main__":
    main()
