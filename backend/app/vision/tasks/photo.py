"""Damage photo analysis: what a photo shows, visible components and damage with boxes, severity and limitations.

Guardrail (PRD 2.2 / 6): describe visible damage only. No cause, coverage, safety or fraud conclusions;
any such statement is stripped and flagged. The model never gets the claim's reported loss, cause or coverage,
so it cannot be primed to "see" the reported loss. A photo printed in a file is told only where it sits and what
its caption says (photo-v3), and it checks the caption against what it can see."""
from __future__ import annotations

import json
import re
from pathlib import Path

from app.config import settings
from app.vision.document import image_for_model
from app.vision.grounding import MODEL_CONF
from app.vision.providers.ollama import provider
from app.vision.schemas import PHOTO_SCHEMA, TYPE_LABELS

PROMPT_VERSION = "photo-v3"
# v2: definitions for the damage types models confused in the 8-photo bake-off (ceiling stains labelled
# "standing_water"), and an explicit no-repeat rule; repeats that still come back are merged by _dedupe.
# v3 (13 Nov 2026): context. A photo printed in a file is told its place (document type, file, page, photo k of n),
# its caption and the lines printed just above it, labelled as the document's own unverified words; caption
# sentences that state a cause or coverage are dropped before sending. The answer also says what the photo shows
# (subject, image_kind) and whether it visibly shows what its caption says (caption_match): a mismatch sends the
# photo to review. It is a signal for a person, not a finding. Before release (14 Nov) the schema put the summary
# before the limitations and capped them at 6, each kept once: Qwen3-VL repeated one until the output cap.
IMAGE_KINDS = ("damage_photo", "document", "diagram", "other")
MATCHES = ("yes", "partly", "no", "unclear", "none")
NUM_PREDICT = 1100  # six observations, the summary and the context answers fit well inside this
CAMERA_NAME = re.compile(r"^(img|dsc[nf]?|dcim|pxl|mvimg|photo|image|pic|screenshot|whatsapp image|signal-|\d)[\W_]*\d|^[\d\W_]+$",
                         re.I)
TYPE_GUIDE = ("Damage type meanings: water_staining = discoloration, rings or tide marks on a surface (ceilings and walls "
              "stain, they do not hold standing water); standing_water = pooled water on a floor or other horizontal surface; "
              "wet_saturated_material = material that looks wet or darkened by moisture; delamination_peeling = paint, plaster "
              "or laminate lifting away; missing_material = a section that is gone, exposing what is behind it; "
              "possible_microbial_growth = spotting or fuzzy growth that may be mold (a photo cannot confirm it).")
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


def _iou(a: list[float] | None, b: list[float] | None) -> float:
    if not a or not b:
        return 0.0
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


SAME_SPOT = 0.85  # boxes this alike mark one spot, whatever labels the model attached to it
POSTPROCESS_VERSION = "merge-v2"


def _dedupe(obs: list[dict]) -> tuple[list[dict], int]:
    """Merge what small VLMs repeat, deterministically and without losing anything:
    1. same component and damage type over nearly the same area -> keep the first;
    2. same component on (almost) the identical box with different damage types -> the model is hedging about one
       spot: keep its most confident label and attach the rest as `also`, so the viewer shows one box, not a stack."""
    kept: list[dict] = []
    for o in obs:
        same = next((k for k in kept if k["component"] == o["component"] and k["damage_type"] == o["damage_type"] and (
            _iou(k["bbox"], o["bbox"]) >= 0.6 or (not k["bbox"] and not o["bbox"] and k["description"] == o["description"]))), None)
        if same is None:
            kept.append(o)
    spots: list[tuple[int, dict]] = []
    for i, o in sorted(enumerate(kept), key=lambda t: -(t[1].get("confidence") or 0.0)):  # stable: ties keep model order
        spot = next((g for _, g in spots if g["component"] == o["component"] and _iou(g["bbox"], o["bbox"]) >= SAME_SPOT), None)
        if spot is None:
            spots.append((i, {**o, "also": []}))
        else:
            spot["also"].append({k: o[k] for k in ("damage_type", "severity", "description", "confidence")})
    out = [g for _, g in sorted(spots, key=lambda t: t[0])]
    return out, len(obs) - len(out)


def _once(items: list) -> list[str]:
    """Each limitation once (case and spacing ignored), in the model's order."""
    seen, out = set(), []
    for t in items:
        key = " ".join(str(t or "").lower().split())
        if key and key not in seen:
            seen.add(key)
            out.append(str(t).strip())
    return out


def _clean(text: str, limit: int = 240) -> str:
    """The document's own words without sentences that state a cause, coverage or safety (BANNED): they could prime."""
    keep = [s.strip() for s in re.split(r"(?<=[.!?;])\s+", text or "") if s.strip() and not BANNED.search(s)]
    return re.sub(r"\s+", " ", " ".join(keep)).strip().strip('"')[:limit]


def context_text(ctx: dict | None) -> str:
    """The context paragraph of the prompt (empty when there is nothing worth saying). `ctx` comes from
    pipeline.photo_context: {"where": "figure", "doc_type", "filename", "page", "k", "of", "caption", "nearby"} for a
    photo printed in a file, {"where": "upload", "filename"} for a photo sent on its own."""
    if not ctx:
        return ""
    bits = []
    if ctx.get("where") == "figure":
        label = TYPE_LABELS.get(ctx.get("doc_type") or "", "")
        where = f"This photo is printed on page {ctx.get('page')}"
        if (ctx.get("of") or 1) > 1:
            where += f" (photo {ctx.get('k')} of {ctx.get('of')} on that page)"
        where += f" of a document filed as {label}" if label else " of a document"
        name = _clean(ctx.get("filename") or "", 120)
        bits.append(where + (f' (file "{name}").' if name else "."))
        cap = _clean(ctx.get("caption") or "")
        if cap:
            bits.append(f'Its caption in that document reads: "{cap}".')
        near = [t for t in (_clean(x, 160) for x in ctx.get("nearby") or []) if t]
        if near:
            bits.append("Printed just above it: " + " / ".join(f'"{t}"' for t in near) + ".")
    elif ctx.get("filename") and not CAMERA_NAME.match(Path(ctx["filename"]).stem):
        name = _clean(ctx["filename"], 120)
        if name:
            bits.append(f'The photo was sent as a file named "{name}".')
    if not bits:
        return ""
    return ("Context from the claim file (the document's own words, not verified): " + " ".join(bits) + " Use it only to "
            "understand where the photo was taken and what it is meant to show. Describe only what you can see.")


def has_caption(ctx: dict | None) -> bool:
    return bool(ctx and ctx.get("where") == "figure" and _clean(ctx.get("caption") or ""))


def analyze_photo(image: bytes, model: str | None = None, max_side: int = 1024, context: dict | None = None) -> dict:
    model = model or settings.model_photo
    data, w, h = image_for_model(image, max_side)
    fmt = box_format(model)
    ctx_text = context_text(context)
    captioned = has_caption(context)
    prompt = ((ctx_text + "\n\n" if ctx_text else "") +
              "Analyse this photo. First say what it shows: subject (a few words, e.g. 'stained ceiling tiles in a "
              "stockroom') and image_kind (damage_photo, document, diagram or other). "
              + ("Then caption_match: does the photo visibly show what its caption says (yes, partly, no or unclear), and "
                 "caption_note: one short sentence on what matches or differs. "
                 if captioned else "There is no caption: caption_match is none and caption_note is empty. ") +
              "List each distinct area of visible damage once (at most 6; fewer is fine). Two entries "
              "must differ in location or in damage type; never repeat one. For each give: component, damage_type, "
              "severity (minor / moderate / severe, from the visible extent only), description (one short sentence of what "
              f"is visible), box_2d = tight bounding box of the damaged area as {FORMAT_TEXT[fmt['order']]} "
              f"{'in pixels' if fmt['scale'] == 'pixels' else 'normalised to 0-1000'}, and confidence. {TYPE_GUIDE} "
              "Also give: is_damage_photo, area (room or area, e.g. 'retail sales floor', 'utility room'), image_quality, "
              "a one or two sentence summary of visible facts, and limitations (what cannot be determined from this photo, "
              "each said once).")
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=prompt, schema=PHOTO_SCHEMA, images=[data],
                                   task="photo", num_predict=NUM_PREDICT)
    flags: list[str] = []
    obs = []
    for o in out.get("observations") or []:
        desc = _scrub(o.get("description", ""), flags)
        obs.append({"component": o.get("component"), "damage_type": o.get("damage_type"), "severity": o.get("severity"),
                    "description": desc, "bbox": _to_norm(o.get("box_2d"), fmt, w, h), "box_raw": o.get("box_2d"),
                    "model_confidence": o.get("confidence"),
                    "confidence": MODEL_CONF.get(o.get("confidence"), 0.6) * (1.0 if o.get("box_2d") else 0.8)})
    obs, merged = _dedupe(obs)
    meta.update({"prompt_version": PROMPT_VERSION, "postprocess": POSTPROCESS_VERSION, "box_format": fmt, "sent_size": [w, h],
                 "merged_duplicates": merged, "context_sent": bool(ctx_text)})
    kind = out.get("image_kind") if out.get("image_kind") in IMAGE_KINDS else "other"
    match = (out.get("caption_match") if out.get("caption_match") in MATCHES[:4] else "unclear") if captioned else "none"
    note = _scrub(out.get("caption_note", ""), flags) if captioned else ""
    return {"is_damage_photo": bool(out.get("is_damage_photo")), "area": out.get("area", ""),
            "subject": _scrub(out.get("subject", ""), flags), "image_kind": kind,
            "caption_match": match, "caption_note": note,
            "context": {**(context or {}), "text": ctx_text} if ctx_text else None,
            "image_quality": out.get("image_quality"), "observations": obs, "merged_duplicates": merged,
            "limitations": _once(out.get("limitations") or []),
            "summary": _scrub(out.get("summary", ""), flags), "guardrail_flags": flags,
            "review": bool(flags) or not obs or any(o["bbox"] is None for o in obs) or match in ("no", "partly"),
            "meta": meta}
