"""Vision CLI for fast prompt/model iteration.

  python -m app.vision.cli <file> [--task auto|lines|classify|extract|photo] [--model M] [--type fnol] [--images auto|always|never]
Writes JSON + an evidence/box overlay image to data/cli_out/.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
import time
from pathlib import Path

from PIL import Image, ImageDraw

from app.config import settings
from app.vision import document, imagecheck
from app.vision.tasks.classify import classify
from app.vision.tasks.extract import extract, second_opinion
from app.vision.tasks.photo import analyze_photo

OUT = settings.data_dir / "cli_out"
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".bmp", ".tif", ".tiff"}


def draw_boxes(img_bytes: bytes, boxes: list[tuple[list[float], str]], path: Path) -> None:
    im = Image.open(io.BytesIO(img_bytes)).convert("RGB")
    d = ImageDraw.Draw(im)
    for (x0, y0, x1, y1), label in boxes:
        r = [x0 * im.width, y0 * im.height, x1 * im.width, y1 * im.height]
        d.rectangle(r, outline=(230, 40, 40), width=3)
        d.text((r[0] + 3, max(0, r[1] - 12)), label[:40], fill=(230, 40, 40))
    im.save(path)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--task", default="auto", choices=["auto", "lines", "classify", "extract", "photo"])
    ap.add_argument("--model")
    ap.add_argument("--type", dest="doc_type")
    ap.add_argument("--images", default="auto", choices=["auto", "always", "never"])
    ap.add_argument("--second", action="store_true", help="run the second-opinion model on critical fields")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    path = Path(a.file)
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    is_img = path.suffix.lower() in IMG_EXT
    result: dict = {"file": path.name}

    if a.task == "photo" or (a.task == "auto" and is_img and a.doc_type in (None, "photo")):
        data = path.read_bytes()
        meta, qual = imagecheck.metadata(data), imagecheck.quality(data)
        result.update(analyze_photo(data, a.model))
        result["image_meta"], result["quality"] = meta, qual
        result["signals"] = imagecheck.signals(meta, qual, ph=imagecheck.phash(data))
        sent = document.image_for_model(data, 1024)[0]
        draw_boxes(sent, [(o["bbox"], f"{o['damage_type']} ({o['severity']})") for o in result["observations"] if o["bbox"]],
                   OUT / f"{path.stem}_boxes.jpg")
    else:
        doc = document.load(path, ocr=True) if not is_img else document.load_image(path, ocr=True)
        result["pages"] = [{"n": p.number, "source": p.source, "lines": len(p.lines)} for p in doc.pages]
        result["load_s"] = round(time.time() - t0, 1)
        if a.task == "lines":
            result["lines"] = [l.to_dict() for l in doc.lines]
        else:
            dt = a.doc_type
            if a.task in ("auto", "classify") and not dt:
                result["classification"] = classify(doc, None if a.task == "auto" else a.model)
                dt = result["classification"]["doc_type"]
            if a.task in ("auto", "extract"):
                ex = extract(doc, dt or "other", a.model, a.images)
                if a.second:
                    second_opinion(doc, dt or "other", ex)
                result["extraction"] = {k: v for k, v in ex.items() if k != "rows_result"}
                by_page: dict[int, list] = {}
                for name, f in ex["fields"].items():
                    for ref in f["check"].get("refs") or []:
                        by_page.setdefault(ref["page"], []).append((ref["bbox"], name))
                for t in ex["tables"].values():
                    for r in t:
                        for ref in r["refs"]:
                            by_page.setdefault(ref["page"], []).append((ref["bbox"], f"row {r['row']}"))
                for p in doc.pages:
                    if p.number in by_page:
                        draw_boxes(p.image, by_page[p.number], OUT / f"{path.stem}_p{p.number}_evidence.png")
    result["total_s"] = round(time.time() - t0, 1)
    (OUT / f"{path.stem}.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    if a.quiet:
        ex = result.get("extraction")
        print(json.dumps({"file": path.name, "class": result.get("classification", {}).get("doc_type"),
                          "summary": ex and ex["summary"], "total_s": result["total_s"]}))
        if ex:
            for n, f in ex["fields"].items():
                print(f"  {n:22s} {str(f['value'])[:45]:45s} {f['check']['status']:10s} {f['confidence']}  {','.join(f['check'].get('lines') or [])}")
            for tn, rows in ex["tables"].items():
                for r in rows:
                    print(f"  {tn}[{r['row']}] " + " | ".join(str(c['value']) for c in r["cells"].values())[:110]
                          + f"  {'REVIEW' if r['review'] else 'ok'}")
    else:
        print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
