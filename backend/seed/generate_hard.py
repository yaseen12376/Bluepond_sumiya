"""Degraded scans of the synthetic documents, for calibrating the field confidence (A4, 14 Nov 2026).

The clean answer keys are too easy to calibrate a 0.99-precision threshold on: on 14 Nov the pipeline read 242 of
246 field values right, and all four misses were one kind (an adjuster's cause of loss copied with its whole
clause). Real claims are full of faxed and photographed pages, where OCR misreads digits and letters; those are the
errors the confidence signals (OCR word scores, page sharpness, the second reader, the checks) have to catch. Each
document of the 12-document set and the tables set is printed again as a low-resolution scan, two ways:

- "fax": 140 DPI, grey, a slight skew, hard contrast and speckle, heavy JPEG;
- "phone": 120 DPI, a photo of the page: stronger skew, uneven light, blur, sensor noise, heavy JPEG. Measured on
  14 Nov: OCR lost 27 of 316 printed amounts, dates and ids of an invoice and an estimate (at 105 DPI, 209).

The pages carry no text layer, so ingest reads them by OCR. The answer key of each copy is its source's.

  python -m seed.generate_hard        -> backend/seed/out/HARD/*.pdf and ground_truth.json
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import fitz
import numpy as np
from PIL import Image, ImageFilter

SEED_OUT = Path(__file__).parent / "out"
OUT = SEED_OUT / "HARD"
LEVELS = {
    "fax": {"dpi": 140, "angle": 0.6, "noise": 11, "blur": 0.6, "light": 0.03, "quality": 36, "speckle": 0.004,
            "contrast": 1.4},
    "phone": {"dpi": 120, "angle": -1.8, "noise": 14, "blur": 1.25, "light": 0.16, "quality": 32, "speckle": 0.0,
              "contrast": 0.9},
}


def degrade(src: Path, dst: Path, level: str, seed: int) -> int:
    cfg = LEVELS[level]
    rng = np.random.default_rng(seed)
    pdf = fitz.open(src)
    out = fitz.open()
    for page in pdf:
        pix = page.get_pixmap(dpi=cfg["dpi"], colorspace=fitz.csGRAY)
        img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        img = img.rotate(cfg["angle"] + rng.uniform(-0.25, 0.25), resample=Image.BICUBIC, expand=True, fillcolor=236)
        arr = np.asarray(img).astype(np.float32)
        h, w = arr.shape
        yy, xx = np.mgrid[0:h, 0:w]
        light = 1.0 - cfg["light"] * (((xx - w * 0.35) / w) ** 2 + ((yy - h * 0.3) / h) ** 2)
        arr = (arr - 128.0) * cfg["contrast"] + 128.0
        arr = arr * light + rng.normal(0, cfg["noise"], arr.shape)
        if cfg["speckle"]:
            mask = rng.random(arr.shape) < cfg["speckle"]
            arr[mask] = rng.choice([20.0, 235.0], size=int(mask.sum()))
        img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(cfg["blur"]))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=cfg["quality"])
        pg = out.new_page(width=page.rect.width * (w / pix.width), height=page.rect.height * (h / pix.height))
        pg.insert_image(pg.rect, stream=buf.getvalue())
    n = len(out)
    out.save(dst, deflate=True)
    return n


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    docs = []
    for set_dir in ("CLM-78452", "TABLES"):
        gt = json.loads((SEED_OUT / set_dir / "ground_truth.json").read_text(encoding="utf-8"))
        for i, d in enumerate(gt["documents"]):
            if d.get("scanned"):
                continue  # a scan of a scan adds nothing: the clean source is degraded instead
            for k, level in enumerate(LEVELS):
                name = f"{Path(d['file']).stem}__{level}.pdf"
                n = degrade(SEED_OUT / set_dir / d["file"], OUT / name, level, seed=1000 + 17 * i + k)
                docs.append({**d, "file": name, "scanned": True, "source": f"{set_dir}/{d['file']}", "degrade": level,
                             "claim": f"{gt.get('claim_id') or set_dir}/{level}"})  # one degraded claim per level
                print(f"{name:52s} {n} page(s) {(OUT / name).stat().st_size / 1024:8.1f} KB")
    (OUT / "ground_truth.json").write_text(json.dumps({"claim_id": "HARD", "documents": docs}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
