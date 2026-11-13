"""Bounding-box convention calibration. Draws shapes at known positions, asks the model to box them with
the same wording the photo prompt uses, and picks the coordinate convention (axis order, 0-1000 vs pixels)
with the best IoU. Writes data/box_calibration.json keyed by model.

  python -m app.vision.calibrate --models qwen3.5:4b,qwen3.5:9b,gemma4:12b"""
from __future__ import annotations

import argparse
import io
import json
import sys

from PIL import Image, ImageDraw

from app.config import settings
from app.vision.providers.ollama import provider
from app.vision.tasks.photo import BOX_FORMATS, FORMAT_TEXT

W, H = 1024, 768
SHAPES = {"red rectangle": ((90, 130, 420, 360), (220, 30, 30)), "blue rectangle": ((610, 420, 930, 720), (30, 60, 220)),
          "green rectangle": ((480, 60, 560, 250), (30, 160, 60))}
SCHEMA = {"type": "object", "properties": {"objects": {"type": "array", "items": {"type": "object", "properties": {
    "label": {"type": "string", "enum": list(SHAPES)}, "box_2d": {"type": "array", "items": {"type": "integer"},
                                                                  "minItems": 4, "maxItems": 4}},
    "required": ["label", "box_2d"]}}}, "required": ["objects"]}


def image() -> bytes:
    im = Image.new("RGB", (W, H), (245, 245, 240))
    d = ImageDraw.Draw(im)
    for (x0, y0, x1, y1), col in SHAPES.values():
        d.rectangle((x0, y0, x1, y1), fill=col)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def iou(a, b) -> float:
    ix = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def interpret(box, order: str, scale) -> tuple[float, float, float, float]:
    a, b, c, d = box
    x0, y0, x1, y1 = (a, b, c, d) if order == "xyxy" else (b, a, d, c)
    sx, sy = (W, H) if scale == "pixels" else (scale, scale)
    x0, x1 = sorted((x0 / sx, x1 / sx))
    y0, y1 = sorted((y0 / sy, y1 / sy))
    return x0, y0, x1, y1


def calibrate(model: str) -> dict:
    fam = "gemma" if "gemma" in model else "qwen"
    asked = BOX_FORMATS[fam]
    prompt = (f"Find the red rectangle, the blue rectangle and the green rectangle. For each give its label and box_2d = tight "
              f"bounding box as {FORMAT_TEXT[asked['order']]} normalised to 0-1000.")
    out, meta = provider.chat_json(model=model, system="You locate objects in images precisely.", prompt=prompt, schema=SCHEMA,
                                   images=[image()], task="calibrate", num_predict=400)  # temperature: settings (0)
    truth = {k: (v[0][0] / W, v[0][1] / H, v[0][2] / W, v[0][3] / H) for k, v in SHAPES.items()}
    scores = {}
    for order in ("xyxy", "yxyx"):
        for scale in (1000, "pixels"):
            vals = [iou(interpret(o["box_2d"], order, scale), truth[o["label"]]) for o in out.get("objects", [])
                    if o.get("label") in truth and len(o.get("box_2d") or []) == 4]
            scores[f"{order}/{scale}"] = round(sum(vals) / len(SHAPES), 3) if vals else 0.0
    best = max(scores, key=scores.get)
    order, scale = best.split("/")
    return {"order": order, "scale": int(scale) if scale.isdigit() else scale, "iou": scores[best], "scores": scores,
            "raw": out.get("objects"), "latency_s": meta["latency_s"]}


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default=f"{settings.model_fast},{settings.model_extract}")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    path = settings.data_dir / "box_calibration.json"
    cal = json.loads(path.read_text()) if path.exists() else {}
    for m in a.models.split(","):
        r = calibrate(m.strip())
        print(f"{m:16s} best={r['order']}/{r['scale']} iou={r['iou']}  all={r['scores']}  {r['latency_s']}s", flush=True)
        cal[m.strip()] = {k: r[k] for k in ("order", "scale", "iou", "scores")}
    path.write_text(json.dumps(cal, indent=2))


if __name__ == "__main__":
    main()
