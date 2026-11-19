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
from app.vision import photo_claims as pc
from app.vision.providers.ollama import CALL_KEYS, provider
from app.vision.schemas import (COMPONENTS, DAMAGE_TYPES, PHOTO_DESCRIBE_SCHEMA, PHOTO_SCHEMA, PHOTO_TAG_SCHEMA, TYPE_LABELS,
                                photo_verify_schema)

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


# ---------------------------------------------------------------- photo-v4 (19 Nov 2026): describe blind, then verify
# Small VLMs side with a caption over the image, so photo-v4 never shows the model the text first. describe_photo() gets
# the image only (no caption, no claim text): the visible parts, whether each fits in the frame, and each area of damage
# with its extent in the frame, count, severity and box. photo_claims.settle() compares each claim of the file's text
# with that description. Claims it cannot settle are asked as neutral questions (verify_photo), and each not_supported
# verdict is asked the opposite way round in a later call. The code decides the verdicts, never the model.
V4 = "photo-v4"
DESCRIBE_PREDICT = 640  # six conditions with boxes, six parts and the summary; answers that end normally use 150-400
TAG_PREDICT = 90
VERIFY_TOKENS = {"present": 8, "opposite": 8, "damage": 26, "extent": 40, "count": 8}  # one answer's JSON, roughly
MAX_QUESTIONS = 10  # per verify call
FRAME = {"yes": True, "no": False}
PARTS_TEXT = "Part names: " + ", ".join(COMPONENTS) + "."
TYPES_TEXT = "Damage types: " + ", ".join(DAMAGE_TYPES) + "."


def _box_words(fmt: dict) -> str:
    return f"{FORMAT_TEXT[fmt['order']]} {'in pixels' if fmt['scale'] == 'pixels' else 'normalised to 0-1000'}"


def describe_prompt(fmt: dict) -> str:
    return ("Describe this photo for a claim examiner, from what is visible only. First: subject (a few words, e.g. "
            "'stained ceiling tiles in a stockroom'), image_kind (damage_photo, document, diagram or other), framing "
            "(wide, medium or close_up), image_quality, and area (the room or area, if it can be seen). Then components: "
            "each building part or item in the photo (at most 6), with fully_in_frame = yes when the whole part fits "
            "inside the photo and no when the photo cuts it off. Then conditions: each distinct area of visible damage "
            "once (at most 6; none is fine). For each give component, type, extent_in_frame (the share of that part's "
            "visible surface that is affected: none, under 10%, 10-50%, 50-90% or all visible; unclear if it cannot be "
            "judged), count (how many separate areas), visual_severity (minor, moderate or severe, from what is "
            "visible), description (one short sentence of what is visible) and box_2d, a tight box around the damage "
            f"as {_box_words(fmt)}. {PARTS_TEXT} {TYPES_TEXT} {TYPE_GUIDE} Last: summary, one sentence of visible "
            "facts (at most 25 words), and not_visible: what cannot be judged from this photo (each said once).")


def _count(v) -> int:
    try:
        return max(1, int(v))
    except (TypeError, ValueError):
        return 1


def _desc_from(out: dict, fmt: dict, w: int, h: int, flags: list) -> dict:
    """The model's description, cleaned: boxes made page-free (0-1), the guardrail applied to its words, each part
    once, and the same damage on the same spot said twice kept once."""
    parts: list[dict] = []
    for c in out.get("components") or []:
        if c.get("name") and all(p["name"] != c["name"] for p in parts):
            parts.append({"name": c["name"], "fully_in_frame": FRAME.get(c.get("fully_in_frame"))})
    conds: list[dict] = []
    merged = 0
    for c in out.get("conditions") or []:
        cond = {"component": c.get("component"), "type": c.get("type"),
                "extent": pc.EXTENT_ANSWERS.get(c.get("extent_in_frame"), "unclear"), "count": _count(c.get("count")),
                "severity": c.get("visual_severity"), "description": _scrub(c.get("description", ""), flags),
                "box": _to_norm(c.get("box_2d"), fmt, w, h), "box_raw": c.get("box_2d")}
        if any(k["component"] == cond["component"] and k["type"] == cond["type"] and (
                _iou(k["box"], cond["box"]) >= 0.6 or (not k["box"] and not cond["box"]
                                                       and k["description"] == cond["description"])) for k in conds):
            merged += 1
            continue
        conds.append({"id": len(conds) + 1, **cond})
        if cond["component"] and all(p["name"] != cond["component"] for p in parts):
            parts.append({"name": cond["component"], "fully_in_frame": None})  # damage seen on it: the part is visible
    kind = out.get("image_kind") if out.get("image_kind") in IMAGE_KINDS else "other"
    return {"subject": _scrub(out.get("subject", ""), flags), "image_kind": kind, "framing": out.get("framing"),
            "image_quality": out.get("image_quality"), "area": out.get("area", ""), "components": parts,
            "conditions": conds, "summary": _scrub(out.get("summary", ""), flags),
            "not_visible": _once(out.get("not_visible") or []), "merged_duplicates": merged}


def describe_photo(image: bytes, model: str | None = None, max_side: int = 1024) -> tuple[dict, dict, list]:
    """photo-v4 step 1, blind: what the photo shows, without its caption or any claim text. Returns (description,
    meta, guardrail flags)."""
    model = model or settings.model_photo
    data, w, h = image_for_model(image, max_side)
    fmt = box_format(model)
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=describe_prompt(fmt), schema=PHOTO_DESCRIBE_SCHEMA,
                                   images=[data], task="photo_describe", num_predict=DESCRIBE_PREDICT)
    flags: list[str] = []
    desc = _desc_from(out, fmt, w, h, flags)
    meta.update({"prompt_version": V4, "step": "describe", "box_format": fmt, "sent_size": [w, h]})
    return desc, meta, flags


def verify_prompt(questions: list[dict], fmt: dict) -> str:
    lines = "\n".join(f"q{i}: {pc.question_text(q)}" for i, q in enumerate(questions, 1))
    types = f" {TYPES_TEXT}" if any(q["kind"] == "damage" for q in questions) else ""
    return ("Answer each question about this photo from what you can see in it; answer unclear when the photo does not "
            f"show it. Boxes are {_box_words(fmt)}.{types}\n{lines}")


def verify_photo(image: bytes, questions: list[dict], model: str | None = None, max_side: int = 1024
                 ) -> tuple[list[dict], dict]:
    """photo-v4 step 2: questions (photo_claims.question_text) in one call; the answers in order, as settle() reads
    them. A question the answer leaves out reads as unclear."""
    model = model or settings.model_photo
    data, w, h = image_for_model(image, max_side)
    fmt = box_format(model)
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=verify_prompt(questions, fmt),
                                   schema=photo_verify_schema([q["kind"] for q in questions]), images=[data],
                                   task="photo_verify",
                                   num_predict=30 + sum(VERIFY_TOKENS[q["kind"]] for q in questions))
    meta.update({"prompt_version": V4, "step": "verify", "questions": len(questions)})

    def to_box(b):
        return _to_norm(b, fmt, w, h)

    return [pc.answer_for(q, out.get(f"q{i}"), to_box) for i, q in enumerate(questions, 1)], meta


def _ask_round(image: bytes, model: str, claims: list, desc: dict, answers: list[dict], results: list[dict],
               opposite: bool, calls: list[dict]) -> None:
    """The open questions of one round, each asked once however many claims need it: the neutral ones first, the
    opposite ones in a later round, so the text's value is never in front of the model before it has answered."""
    pend = [i for i, r in enumerate(results) if r.get("ask") and (r["ask"]["kind"] == "opposite") == opposite]
    if not pend:
        return
    qs: dict[tuple, dict] = {}
    for i in pend:
        qs.setdefault(pc.question_key(results[i]["ask"]), results[i]["ask"])
    keys, got = list(qs), []
    for at in range(0, len(keys), MAX_QUESTIONS):
        part, meta = verify_photo(image, [qs[k] for k in keys[at:at + MAX_QUESTIONS]], model)
        got += part
        calls.append(meta)
    by_key = dict(zip(keys, got))
    for i in pend:
        answers[i].update(by_key[pc.question_key(results[i]["ask"])])
        results[i] = pc.settle(claims[i], desc, answers[i])


def check_claims(image: bytes, claims: list, model: str | None = None, desc: dict | None = None) -> dict:
    """photo-v4: the verdict on each claim (photo_claims.Claim) about one photo. Three calls at most (ten questions
    a call): the blind description (skipped when `desc` is given), the neutral questions, the opposite questions."""
    model = model or settings.model_photo
    calls: list[dict] = []
    flags: list[str] = []
    if desc is None:
        desc, meta, flags = describe_photo(image, model)
        calls.append(meta)
    answers: list[dict] = [{} for _ in claims]
    results = [pc.settle(c, desc) for c in claims]
    for opposite in (False, True):
        _ask_round(image, model, claims, desc, answers, results, opposite, calls)
    out = []
    for c, r, a in zip(claims, results, answers):
        if r.get("ask"):  # still open after both rounds: the photo cannot tell
            r = {**r, "verdict": "cannot_tell", "why": r.get("why") or "The photo did not answer the question."}
        out.append({**c.to_dict(), **{k: v for k, v in r.items() if k != "ask"}, "answers": a})
    return {"description": desc, "claims": out, "counts": pc.summary(out), "calls": calls, "guardrail_flags": flags}


def caption_match_of(results: list[dict], captioned: bool) -> str:
    """photo-v3's caption chip from the caption's claims, so the viewer and the review queue keep working."""
    if not captioned:
        return "none"
    vs = [r["verdict"] for r in results if (r.get("source") or {}).get("kind") == "caption"]
    if "not_supported" in vs:
        return "no"
    if "partly_supported" in vs:
        return "partly"
    return "yes" if "supported" in vs else "unclear"


def analyze_photo_v4(image: bytes, model: str | None = None, context: dict | None = None, claims: list | None = None,
                     desc: dict | None = None) -> dict:
    """photo-v4 in photo-v3's shape (observations with boxes, the caption chip, summary, review flag), plus the parts
    in the frame and each claim's verdict. `claims` come from every text that describes the photo (its caption, report
    sentences and damage rows that cite it); without any, only the blind description runs. `desc`: the photo's stored
    blind description, when new text is checked against a photo already described (no describe call). The model is
    never given `context`: it is kept on the result to show where the photo sits."""
    model = model or settings.model_photo
    r = check_claims(image, claims or [], model, desc=desc)
    desc = r["description"]
    obs = [{"component": c["component"], "damage_type": c["type"], "severity": c["severity"],
            "description": c["description"], "bbox": c["box"], "box_raw": c["box_raw"], "extent": c["extent"],
            "count": c["count"], "model_confidence": None, "confidence": MODEL_CONF["medium"] * (1.0 if c["box"] else 0.8),
            "also": []} for c in desc["conditions"]]
    flags = r["guardrail_flags"]
    match = caption_match_of(r["claims"], has_caption(context))
    doubtful = [c for c in r["claims"] if c["verdict"] in ("partly_supported", "not_supported")]
    calls = r["calls"]
    meta = {**(calls[0] if calls else {}), "prompt_version": V4, "claims_version": pc.VERSION,
            "postprocess": POSTPROCESS_VERSION, "merged_duplicates": desc["merged_duplicates"], "context_sent": False,
            "calls": [{k: m.get(k) for k in (*CALL_KEYS, "step", "questions") if m.get(k) is not None} for m in calls],
            "latency_s": round(sum(m.get("latency_s") or 0 for m in calls), 2)}
    return {"is_damage_photo": desc["image_kind"] == "damage_photo" and bool(obs), "area": desc["area"],
            "subject": desc["subject"], "image_kind": desc["image_kind"], "framing": desc["framing"],
            "caption_match": match, "caption_note": " ".join(c["why"] for c in doubtful[:2]),
            "context": context or None, "image_quality": desc["image_quality"], "observations": obs,
            "merged_duplicates": desc["merged_duplicates"], "components": desc["components"],
            "limitations": desc["not_visible"], "summary": desc["summary"], "claims": r["claims"],
            "claims_counts": r["counts"], "description": desc, "guardrail_flags": flags,
            "review": bool(flags) or not obs or bool(doubtful) or any(o["bbox"] is None for o in obs), "meta": meta}


def tag_photo(image: bytes, model: str | None = None, max_side: int = 768) -> tuple[dict, dict]:
    """The quick tag for a photo no text describes (about 40 output tokens): what it shows, whether damage is visible
    and which parts are in it. Its full check runs when someone opens it or asks to check all photos."""
    model = model or settings.model_photo
    data, _, _ = image_for_model(image, max_side)
    out, meta = provider.chat_json(
        model=model, system=SYSTEM, schema=PHOTO_TAG_SCHEMA, images=[data], task="photo_tag", num_predict=TAG_PREDICT,
        prompt=("In a few words, what does this photo show (subject), what kind of image is it (damage_photo, document, "
                "diagram or other), is any damage visible (yes, no or unclear), and which building parts or items are in "
                f"it (at most 3)? {PARTS_TEXT}"))
    flags: list[str] = []
    tag = {"subject": _scrub(out.get("subject", ""), flags),
           "image_kind": out.get("image_kind") if out.get("image_kind") in IMAGE_KINDS else "other",
           "damage_visible": out.get("damage_visible") if out.get("damage_visible") in ("yes", "no") else "unclear",
           "components": [c for c in out.get("components") or [] if c in COMPONENTS][:3], "guardrail_flags": flags}
    meta.update({"prompt_version": V4, "step": "tag"})
    return tag, meta
