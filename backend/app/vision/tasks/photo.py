"""Damage photo analysis: visible components and damage with boxes, severity and limitations.

Guardrail (PRD 2.2 / 6): describe visible damage only. No cause, coverage, safety or fraud conclusions;
any such statement is stripped and flagged. The model gets no claim context, so it cannot be primed to
"see" the reported loss."""
from __future__ import annotations

import json
import re

from app.config import settings
from app.vision.document import image_for_model
from app.vision.grounding import MODEL_CONF
from app.vision.providers.ollama import provider
from app.vision.schemas import PHOTO_SCHEMA

PROMPT_VERSION = "photo-v1"
BOX_FORMATS = {  # per model family; overridden by data/box_calibration.json after calibration
    "qwen": {"order": "xyxy", "scale": 1000},
    "gemma": {"order": "yxyx", "scale": 1000},
}
FORMAT_TEXT = {"xyxy": "[x_min, y_min, x_max, y_max]", "yxyx": "[y_min, x_min, y_max, x_max]"}
SYSTEM = """You review property damage photographs for an insurance claim examiner.
Describe only what is visible in the photo. Do not state or speculate about the cause of the damage, insurance coverage,
fraud, or structural / electrical safety, and do not estimate costs. When something cannot be judged from the photo,
say so under limitations."""
BANNED = re.compile(r"\b(caused by|due to|result(ed|s)? (of|from)|because of|covered|coverage|not covered|exclu\w+|fraud\w*|"
                    r"staged|fake|unsafe|safe to|hazard\w*|structural(ly)? (unsound|failure|compromised)|pre-?existing|"
                    r"long-?term|old damage)\b", re.I)


def box_format(model: str) -> dict:
    fam = "gemma" if "gemma" in model.lower() else "qwen"
    fmt = dict(BOX_FORMATS[fam])
    cal = settings.data_dir / "box_calibration.json"
    if cal.exists():
        c = json.loads(cal.read_text())
        entry = c.get(model) or c.get(fam) or {}
        if entry.get("iou", 1) >= 0.5:  # only trust a calibration that actually located the shapes
            fmt.update({k: entry[k] for k in ("order", "scale") if k in entry})
    return fmt


def _to_norm(box, fmt: dict, w: int, h: int):
    if not isinstance(box, list) or len(box) != 4:
        return None
    a, b, c, d = (float(v) for v in box)
    x0, y0, x1, y1 = (a, b, c, d) if fmt["order"] == "xyxy" else (b, a, d, c)
    sx, sy = (w, h) if fmt["scale"] == "pixels" else (fmt["scale"], fmt["scale"])
    x0, x1 = sorted((x0 / sx, x1 / sx))
    y0, y1 = sorted((y0 / sy, y1 / sy))
    x0, y0, x1, y1 = (max(0.0, min(1.0, v)) for v in (x0, y0, x1, y1))
    if (x1 - x0) < 0.01 or (y1 - y0) < 0.01:
        return None
    return [round(x0, 4), round(y0, 4), round(x1, 4), round(y1, 4)]


def _scrub(text: str, flags: list) -> str:
    keep = []
    for sent in re.split(r"(?<=[.!?])\s+", text or ""):
        if BANNED.search(sent):
            flags.append(sent.strip())
        elif sent.strip():
            keep.append(sent.strip())
    return " ".join(keep)


def analyze_photo(image: bytes, model: str | None = None, max_side: int = 1024) -> dict:
    model = model or settings.model_photo
    data, w, h = image_for_model(image, max_side)
    fmt = box_format(model)
    prompt = ("Analyse this photo. For each distinct area of visible damage (at most 6) give: component, damage_type, "
              "severity (minor / moderate / severe, from the visible extent only), description (one short sentence of what "
              f"is visible), box_2d = tight bounding box of the damaged area as {FORMAT_TEXT[fmt['order']]} "
              f"{'in pixels' if fmt['scale'] == 'pixels' else 'normalised to 0-1000'}, and confidence. "
              "Also give: is_damage_photo, area (room or area, e.g. 'retail sales floor', 'utility room'), image_quality, "
              "limitations (what cannot be determined from this photo) and a one or two sentence summary of visible facts.")
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=prompt, schema=PHOTO_SCHEMA, images=[data])
    flags: list[str] = []
    obs = []
    for o in out.get("observations") or []:
        desc = _scrub(o.get("description", ""), flags)
        obs.append({"component": o.get("component"), "damage_type": o.get("damage_type"), "severity": o.get("severity"),
                    "description": desc, "bbox": _to_norm(o.get("box_2d"), fmt, w, h), "box_raw": o.get("box_2d"),
                    "model_confidence": o.get("confidence"),
                    "confidence": MODEL_CONF.get(o.get("confidence"), 0.6) * (1.0 if o.get("box_2d") else 0.8)})
    meta.update({"prompt_version": PROMPT_VERSION, "box_format": fmt, "sent_size": [w, h]})
    return {"is_damage_photo": bool(out.get("is_damage_photo")), "area": out.get("area", ""),
            "image_quality": out.get("image_quality"), "observations": obs,
            "limitations": [l for l in (out.get("limitations") or []) if l],
            "summary": _scrub(out.get("summary", ""), flags), "guardrail_flags": flags,
            "review": bool(flags) or not obs or any(o["bbox"] is None for o in obs), "meta": meta}
