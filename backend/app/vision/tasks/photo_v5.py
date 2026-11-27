"""photo-v5 (26 Nov 2026): photos that show no damage stop showing damage.

On CLM-90009 an elevator-door photo was shown as "Electrical · Water Staining · Minor 90%": the box sat on a "7"
sticker, the caption was the page heading "Fire Report", and the 90% was the model rating itself. photo-v3's prompt
calls every image a damage photograph and never offers "no damage" as an answer, its water_staining means any
discoloration, the model's own is_damage_photo is ignored, an empty answer goes to review, and nothing looks twice.
Small VLMs lean towards "yes" when asked about damage (POPE), and asking again about a close-up crop catches much of
what they invent (crop-and-re-ask). Claim files hold many photos that show no damage (FEMA photographs undamaged
property too): building fronts, hallways, elevators, signs, panels, labels, documents.

Steps; the code decides, never the model:
1. Free checks (services/photos.py, figures.running_rows): a row repeated at the same place on 3 or more pages is a
   page heading, not a caption; a copy of a photo already read (pHash distance <= 6, same claim) reuses its result; the
   photo's own printed text (OCR) goes into the context as printed text visible in the photo.
2. Quick look (quick_look): the image only, at 768 px, no caption, with a neutral question. subject, scene and
   damage_visible (yes, no or unclear). Its "no" skips every later step, so it answers no only when every surface it
   can see looks intact (a list of what counts as damage, and of what does not).
3. Full read (full_read), only when the quick look says yes or unclear, or the caption or the rows printed just above
   the photo name damage. An empty list is the normal answer for a photo without damage; what is not damage is listed;
   water_staining means marks left by water, not any discoloration; the confidence words are defined.
3b. Second look (full_read with second=True), only when the quick look said yes and the full read marked no area: a
   closer read at 1280 px that marks faint damage too (SECOND_LEAD). Its areas go through steps 4 and 5 like the
   first read's; when it marks none, the photo goes to a look.
4. Close-up check (check_boxes): each box cropped from the original (20% margin, at least 256 px), every crop in one
   call, each asked a neutral question (what condition does the <part> show?) and its opposite (is it clean and
   undamaged?). keep = a damage type seen and "clean" answered no; drop = none seen and "clean" answered yes;
   anything else is unsure.
5. Second opinion, for unsure boxes only (PHOTO_SECOND_MODEL): the same questions to another model.
6. Settle (settle): damage = at least one kept box; look = an unsure box, steps that disagree (the quick look saw
   damage that the full read or the close-up check did not confirm), or a caption that does not match a damage photo (the full read says no, or says partly while none of the damage the caption names is of
   a family a kept box shows: caption_mismatch); context = no damage. Dropped boxes go to `withheld` with the reason:
   kept for audit, never shown or used downstream.
The confidence shown comes from the steps agreeing ("seen in the full read, confirmed close up"), never from the
model's rating of itself. Photo text describes visible damage only: never cause, coverage or safety."""
from __future__ import annotations

import io
import re
import time
from pathlib import Path

from PIL import Image

from app.config import settings
from app.vision import photo_claims as pc
from app.vision.document import image_for_model, open_image
from app.vision.grounding import MODEL_CONF
from app.vision.providers.ollama import CALL_KEYS, provider
from app.vision.schemas import (COMPONENTS_V5, DAMAGE_TYPES, PHOTO_QUICK_SCHEMA, PHOTO_V5_SCHEMA, SCENES,
                                photo_check_schema)
from app.vision.tasks.photo import (CAMERA_NAME, FORMAT_TEXT, MATCHES, POSTPROCESS_VERSION, _clean, _dedupe, _once,
                                    _scrub, _to_norm, box_format, has_caption)

V5 = "photo-v5"
QUICK_SIDE = 768
QUICK_PREDICT = 80
READ_PREDICT = 1100
CHECK_SIDE = 448  # long side of each close-up sent (small crops are enlarged to it: the model looks closer)
CROP_MARGIN = 0.2
CROP_MIN = 256  # px of the original: a crop is never smaller than this on a side (unless the photo is)
CHECK_TOKENS = 36  # one crop's two answers, roughly
MAX_CROPS = 6
PRINTED_CONF = 0.75  # OCR rows read at least this sure count as text printed in the photo
PRINTED_MAX = 240
SEVERITY = {"minor": 1, "moderate": 2, "severe": 3}
SHOWN_CONF = {"close_up": 0.9, "second": 0.8, "second_look": 0.8, "unsure": 0.5}  # shown confidence = how the steps agree
SECOND_SIDE = 1280  # the second look's long side: faint stains show at 1280 px that the full read missed at 1024
PART_LABEL = {**pc.COMPONENT_LABEL, "elevator": "elevator", "appliance": "appliance", "furniture": "furniture"}

SYSTEM = """You look at photos from an insurance claim file for a claim examiner. Many of these photos show no damage
at all: building fronts, hallways, elevators, lobbies, signs, panels, labels, documents and rooms in good condition.
Describe only what is visible. Do not state or speculate about the cause of anything, insurance coverage, fraud, or
structural or electrical safety, and do not estimate costs."""
NOT_DAMAGE = ("These are not damage: stickers, labels, tags, numbers, signs, printed or handwritten text, logos, "
              "reflections, glare, shadows, light spots, normal dirt, dust or wear, scuffs, seams, joints and grout lines, "
              "vents, grilles and light fittings, the pattern, texture or colour of a material, leaves or twigs, and photo "
              "artifacts (blur, noise, compression).")
TYPE_GUIDE = ("Damage types: water_staining = rings, tide marks or brown blotches left by water on a ceiling, wall or "
              "floor (not shadows, dirt, wear or a material's own colour); standing_water = pooled water on a floor or "
              "other flat surface; wet_saturated_material = material that looks wet or darkened by moisture; "
              "swelling_warping = boards or panels visibly swollen, bowed or buckled; delamination_peeling = paint, "
              "plaster or laminate lifting away; possible_microbial_growth = spotting or fuzzy growth that may be mould "
              "(a photo cannot confirm it); cracking = a crack or fracture line; sagging_collapse = a part hanging down "
              "or fallen; rust_corrosion = rust or corrosion; burn_char = charred or burnt material; "
              "soot_smoke_staining = a dark film of soot or smoke; broken_shattered = broken glass or a shattered part; "
              "missing_material = a section that is gone, exposing what is behind it; debris = fallen pieces of "
              "building material.")
CONFIDENCE_WORDS = ("confidence: high = the damage is plainly visible and cannot be something else; medium = visible, "
                    "but it could be something else; low = hard to see.")
# The quick look's "no" skips every later step, so it says no only when nothing looks damaged; the full read and the
# close-up check then hold precision. 26 Nov 2026: "Many claim photos show no damage; answer no unless damage is
# clearly visible" answered no on 2 of 19 damage photos (a water stain on a textured ceiling, hairline cracks in
# concrete panels: both missed); this wording answered yes on all 19 and still sent only 1 of 30 clean photos on
# (docs/photo_v5.md, Numbers).
QUICK_PROMPT = ("Look at this photo. In a few words, what does it show (subject)? What kind of scene is it: close_up (one "
                "surface or part, seen closely), room (an inside space), exterior (a building or roof from outside), "
                "document_sign (a document, sign, label or plate), equipment (machinery, panels, appliances) or other? "
                "Is any damage visible: yes, no or unclear? Damage includes stains or water marks, cracks (even thin "
                "ones), holes, peeling paint or plaster, mould, rust, burn or soot marks, broken glass, sagging, and "
                "missing or fallen pieces. Answer yes if you see any of it, even small; unclear if you are not sure; no "
                "only when every surface you can see looks intact. " + NOT_DAMAGE)
TYPES_TEXT = "Damage types: " + ", ".join(DAMAGE_TYPES) + "."
PARTS_TEXT = "Part names: " + ", ".join(COMPONENTS_V5) + "."
DAMAGE_RX = re.compile(r"\b(?:" + "|".join(p for p, _ in pc.DAMAGE_WORDS) + r")\b", re.I)
# damage type -> family: a caption and a photo agree on the damage when they share a family (also app.eval.triage's
# wrong-type score)
FAMILY = {"water_staining": "water", "standing_water": "water", "wet_saturated_material": "water",
          "swelling_warping": "water", "delamination_peeling": "water", "possible_microbial_growth": "mould",
          "burn_char": "fire", "soot_smoke_staining": "fire", "cracking": "structure", "sagging_collapse": "structure",
          "missing_material": "structure", "broken_shattered": "structure", "debris": "other", "rust_corrosion": "other",
          "other": "other"}


# ---------------------------------------------------------------- context (step 1)
def printed_text(lines) -> str:
    """The text printed in the photo itself, from its OCR rows (dicts or Line objects): confident rows only, each once,
    without sentences that state a cause or coverage."""
    out: list[str] = []
    for l in lines or []:
        text = l.get("text") if isinstance(l, dict) else getattr(l, "text", "")
        conf = l.get("conf") if isinstance(l, dict) else getattr(l, "conf", None)
        text = " ".join(str(text or "").split())
        if len(re.sub(r"\W", "", text)) < 2 or (conf is not None and conf < PRINTED_CONF) or text in out:
            continue
        out.append(text)
    return _clean(" / ".join(out), PRINTED_MAX)


def context_text(ctx: dict | None, printed=None) -> str:
    """photo-v5's context paragraph: where the photo sits, its caption and the rows printed just above it (the
    document's own unverified words), the text printed in the photo itself, and how far to trust any of it."""
    bits = []
    ctx = ctx or {}
    if ctx.get("where") == "figure":
        from app.vision.schemas import TYPE_LABELS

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
    text = printed_text(printed)
    if text:
        bits.append(f'Text printed in the photo itself (read by OCR): "{text}".')
    if not bits:
        return ""
    return ("Context from the claim file (its own words, not verified): " + " ".join(bits) + " A caption can be wrong, "
            "or can be a page heading rather than a description of this photo. Never report damage because a text names "
            "it: report only damage you can see in the photo.")


def names_damage(ctx: dict | None) -> bool:
    """The caption or the rows printed just above the photo name damage (a reason for the full read)."""
    ctx = ctx or {}
    if ctx.get("where") != "figure":
        return False
    words = " ".join([_clean(ctx.get("caption") or "")] + [_clean(x, 160) for x in ctx.get("nearby") or []])
    return bool(DAMAGE_RX.search(words))


def caption_families(ctx: dict | None) -> set[str]:
    """The damage families the caption itself names (photo_claims' damage words; a negated word does not count)."""
    cap = _clean((ctx or {}).get("caption") or "")
    return {FAMILY.get(t, "other") for a, _, types in pc._hits(pc._DMG, cap) if not pc._negated(cap, a) for t in types}


# ---------------------------------------------------------------- step 2: quick look
def quick_look(image: bytes, model: str | None = None, max_side: int = QUICK_SIDE) -> tuple[dict, dict]:
    model = model or settings.model_photo
    data, _, _ = image_for_model(image, max_side)
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=QUICK_PROMPT, schema=PHOTO_QUICK_SCHEMA,
                                   images=[data], task="photo_quick", num_predict=QUICK_PREDICT)
    flags: list[str] = []
    q = {"subject": _scrub(out.get("subject", ""), flags), "scene": out.get("scene") if out.get("scene") in SCENES
         else "other", "damage_visible": out.get("damage_visible") if out.get("damage_visible") in ("yes", "no")
         else "unclear", "guardrail_flags": flags}
    meta.update({"prompt_version": V5, "step": "quick_look"})
    return q, meta


# ---------------------------------------------------------------- step 3: full read
# The second look (step 3b) runs only when the quick look saw damage and the full read marked none. 26 Nov 2026: on 6
# of 7 such photos the damage was real (a water stain on a textured ceiling corner, thin cracks in concrete panels, a
# flooded storage room) and the full read's "clearly visible" wording passed over it. Its areas still go through the
# close-up check, which holds precision.
SECOND_LEAD = ("Read this photo again for the claim examiner. A first look at it saw damage, but the first read marked "
               "no area of it, so look closely at every surface. First, damage_visible: is any damage visible (yes, no "
               "or unclear)? Damage includes stains or water marks, cracks (even thin ones), holes, peeling paint or "
               "plaster, mould, rust, burn or soot marks, broken glass, sagging, water standing on a floor, and missing "
               "or fallen pieces. ")
FIRST_LEAD = ("Read this photo for the claim examiner. First, damage_visible: is damage clearly visible in this photo "
              "(yes, no or unclear)? Many claim photos show no damage, and then the list of observations is empty: an "
              "empty list is normal and correct. ")


def read_prompt(fmt: dict, ctx_text: str, captioned: bool, second: bool = False) -> str:
    box = f"{FORMAT_TEXT[fmt['order']]} {'in pixels' if fmt['scale'] == 'pixels' else 'normalised to 0-1000'}"
    areas = ("each distinct area of visible damage, even small or faint, once (at most 6). Every area you mark is "
             "checked close up afterwards; give an empty list only if every surface you can see looks intact"
             if second else "each distinct area of clearly visible damage once (at most 6; none is fine)")
    return ((ctx_text + "\n\n" if ctx_text else "") + (SECOND_LEAD if second else FIRST_LEAD) +
            "Then subject (a few words, e.g. 'elevator door in a lobby'), scene "
            "(close_up, room, exterior, document_sign, equipment or other), "
            + ("caption_match: does the photo show what its caption describes? yes = it does (details a photo cannot "
               "show, such as a unit or floor number, a date or what happened before, never count against it); partly "
               "= it shows some of it, but something the caption names is visibly different or absent; no = it shows "
               "something else; unclear = you cannot tell. And caption_note: one short sentence on what matches or "
               "differs; "
               if captioned else "caption_match none and caption_note empty (there is no caption); ") +
            f"area (the room or area, if it can be seen) and image_quality. Then observations: {areas}. Two entries "
            "must differ in location or in damage type. For each give component, damage_type, severity (minor, moderate or severe, from the visible extent "
            "only), description (one short sentence of what is visible), box_2d = a tight box around the damaged area "
            f"as {box}, and {CONFIDENCE_WORDS} {NOT_DAMAGE} {TYPE_GUIDE} {PARTS_TEXT} Last: summary, one or two "
            "sentences of visible facts, and limitations: what cannot be judged from this photo, each said once.")


def full_read(image: bytes, model: str | None = None, max_side: int = 1024, context: dict | None = None,
              printed=None, second: bool = False) -> tuple[dict, dict]:
    """Step 3 (or 3b, the second look, with `second`): the read that marks the areas of damage."""
    model = model or settings.model_photo
    data, w, h = image_for_model(image, max_side)
    fmt = box_format(model)
    ctx_text = context_text(context, printed)
    captioned = has_caption(context)
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=read_prompt(fmt, ctx_text, captioned, second),
                                   schema=PHOTO_V5_SCHEMA, images=[data], task="photo_read2" if second else "photo_read",
                                   num_predict=READ_PREDICT)
    flags: list[str] = []
    obs = []
    for o in out.get("observations") or []:
        if o.get("damage_type") not in DAMAGE_TYPES:
            continue
        obs.append({"component": o.get("component") if o.get("component") in COMPONENTS_V5 else "other",
                    "damage_type": o.get("damage_type"), "severity": o.get("severity"),
                    "description": _scrub(o.get("description", ""), flags), "bbox": _to_norm(o.get("box_2d"), fmt, w, h),
                    "box_raw": o.get("box_2d"), "model_confidence": o.get("confidence"),
                    "confidence": MODEL_CONF.get(o.get("confidence"), 0.6)})  # orders the merge only; replaced in settle
    obs, merged = _dedupe(obs)
    match = (out.get("caption_match") if out.get("caption_match") in MATCHES[:4] else "unclear") if captioned else "none"
    r = {"damage_visible": out.get("damage_visible") if out.get("damage_visible") in ("yes", "no") else "unclear",
         "subject": _scrub(out.get("subject", ""), flags), "scene": out.get("scene") if out.get("scene") in SCENES
         else "other", "caption_match": match, "caption_note": _scrub(out.get("caption_note", ""), flags) if captioned
         else "", "area": out.get("area", ""), "image_quality": out.get("image_quality"), "observations": obs,
         "merged_duplicates": merged, "summary": _scrub(out.get("summary", ""), flags),
         "limitations": _once(out.get("limitations") or []), "guardrail_flags": flags,
         "context_text": ctx_text}
    meta.update({"prompt_version": V5, "step": "second_look" if second else "full_read", "box_format": fmt,
                 "sent_size": [w, h], "context_sent": bool(ctx_text)})
    return r, meta


# ---------------------------------------------------------------- steps 4 and 5: close-up check, second opinion
def crop_box(img: Image.Image, bbox, margin: float = CROP_MARGIN, min_px: int = CROP_MIN, side: int = CHECK_SIDE) -> bytes:
    """The box with a margin of `margin` of its size on each side, at least `min_px` wide and high in the original's
    pixels (grown around its centre, kept inside the photo), scaled so its long side is `side` (JPEG). No box: the
    whole photo."""
    W, H = img.size
    if bbox:
        x0, y0, x1, y1 = bbox[0] * W, bbox[1] * H, bbox[2] * W, bbox[3] * H
        mx, my = margin * (x1 - x0), margin * (y1 - y0)
        x0, y0, x1, y1 = x0 - mx, y0 - my, x1 + mx, y1 + my

        def grow(a: float, b: float, limit: int) -> tuple[float, float]:
            need = min(float(min_px), float(limit)) - (b - a)
            if need > 0:
                a, b = a - need / 2, b + need / 2
            if a < 0:
                a, b = 0.0, b - a
            if b > limit:
                a, b = max(0.0, a - (b - limit)), float(limit)
            return a, b

        x0, x1 = grow(x0, x1, W)
        y0, y1 = grow(y0, y1, H)
        img = img.crop((round(x0), round(y0), round(x1), round(y1)))
    s = side / max(img.size)
    img = img.resize((max(1, round(img.width * s)), max(1, round(img.height * s))), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def check_prompt(parts: list[str]) -> str:
    n = len(parts)
    qs = "\n".join(f"c{i}_damage: What condition does the {p} in image {i} show? List up to 3 damage types from the "
                   f"allowed values, or none, or unclear.\nc{i}_clean: Is the {p} in image {i} clean and undamaged? "
                   "(yes / no / unclear)" for i, p in enumerate(parts, 1))
    return (f"You get {n} close-up {'crop' if n == 1 else 'crops'} cut from one photo, in order (image 1"
            + (f" to image {n}" if n > 1 else "") + "). Answer the questions about each from what you can see in it; "
            f"answer unclear when the close-up does not show it. {NOT_DAMAGE} {TYPES_TEXT}\n{qs}")


def check_boxes(image: bytes, boxes: list[dict], model: str | None = None) -> tuple[list[dict], dict]:
    """Each box's close-up, all in one call: [{"damage": [...types] | ["none"] | ["unclear"], "clean": yes|no|unclear}]."""
    model = model or settings.model_photo
    img = open_image(image)
    crops = [crop_box(img, b.get("bbox")) for b in boxes]
    parts = [PART_LABEL.get(b.get("component") or "", "surface") for b in boxes]
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=check_prompt(parts),
                                   schema=photo_check_schema(len(boxes)), images=crops, task="photo_check",
                                   num_predict=30 + CHECK_TOKENS * len(boxes))
    answers = []
    for i in range(1, len(boxes) + 1):
        seen = [t for t in out.get(f"c{i}_damage") or [] if t in (*DAMAGE_TYPES, "none", "unclear")]
        clean = out.get(f"c{i}_clean")
        answers.append({"damage": seen or ["unclear"], "clean": clean if clean in ("yes", "no", "unclear") else "unclear"})
    meta.update({"prompt_version": V5, "step": "close_up", "crops": len(boxes)})
    return answers, meta


def verify(image: bytes, boxes: list[dict], read_model: str, second_model: str | None, checks: list[dict],
           calls: list[dict]) -> None:
    """Steps 4 and 5 on a read's boxes, in place: each box's check (kept, dropped or unsure) with the answers that
    decided it; the second model only on the unsure ones."""
    t0 = time.time()
    answers, meta = check_boxes(image, boxes, read_model)
    calls.append(_call(meta))
    for o, a in zip(boxes, answers):
        o.update(check=box_verdict(a), close_up=a, checked_by="close_up")
    checks.append({"step": "close_up", "model": read_model, "answer": _count_text(boxes),
                   "seconds": round(time.time() - t0, 1)})
    unsure = [o for o in boxes if o["check"] == "unsure"]
    if unsure and second_model:
        t0 = time.time()
        answers, meta = check_boxes(image, unsure, second_model)
        calls.append({**_call(meta), "step": "second_opinion"})
        for o, a in zip(unsure, answers):
            v = box_verdict(a)
            o["second_opinion"] = a
            if v != "unsure":
                o.update(check=v, checked_by="second")
        checks.append({"step": "second_opinion", "model": second_model, "answer": _count_text(unsure),
                       "seconds": round(time.time() - t0, 1)})


def box_verdict(ans: dict) -> str:
    """kept: a damage type seen and "clean and undamaged?" answered no; dropped: nothing seen ("none") and "clean"
    answered yes; anything else (unclear, or the two answers disagree) is unsure."""
    seen = [t for t in ans.get("damage") or [] if t in DAMAGE_TYPES]
    if seen and ans.get("clean") == "no":
        return "kept"
    if not seen and "none" in (ans.get("damage") or []) and ans.get("clean") == "yes":
        return "dropped"
    return "unsure"


# ---------------------------------------------------------------- step 6: settle
def _part(o: dict) -> str:
    return PART_LABEL.get(o.get("component") or "", "surface")


def verdict_text(group: str, kept: list[dict], subject: str, reason: str) -> str:
    """One plain sentence for the reviewer (visible facts only)."""
    if group == "damage":
        seen = list(dict.fromkeys(f"{pc.DAMAGE_LABEL.get(o['damage_type'], 'damage')} on the {_part(o)}" for o in kept))
        return "Visible damage: " + "; ".join(seen[:3]) + ("; and more" if len(seen) > 3 else "") + "."
    if group == "look":
        return "Needs a look: " + reason + "."
    return "No damage visible" + (f" ({subject.rstrip('.')})" if subject else "") + "."


def caption_mismatch(match: str, captioned: bool, cap_fams, shown: list[dict]) -> str:
    """Why the caption of a photo that shows damage (kept or unsure boxes) does not fit it, or "" when it fits. The
    code decides: "no" from the full read is a mismatch; "partly" is one only when the caption names damage and none of
    it is of a family a shown box has. The model says "partly" for details no photo can show (a unit number, "below the
    fire", a part outside the frame), so on its own it is not a mismatch: on the report test set it said "partly" for
    all three true captions of close-up-confirmed damage photos (26 Nov 2026). A photo that shows no damage is never
    sent to a look because of its caption (a text naming damage is not damage)."""
    if not (captioned and shown):
        return ""
    if match == "no":
        return "the caption does not match what the photo shows"
    if match == "partly" and cap_fams and not set(cap_fams) & {FAMILY.get(o.get("damage_type"), "other") for o in shown}:
        return "the caption names damage the photo does not show"
    return ""


def settle(quick: dict | None, read: dict | None, captioned: bool, cap_fams=frozenset()) -> dict:
    """The photo's group, its plain verdict and how the steps agreed, from the steps' answers (code, not a model).
    `cap_fams`: the damage families the caption names (caption_families)."""
    obs = (read or {}).get("observations") or []
    kept = [o for o in obs if o.get("check") == "kept"]
    unsure = [o for o in obs if o.get("check") == "unsure"]
    dropped = [o for o in obs if o.get("check") == "dropped"]
    qv = (quick or {}).get("damage_visible")
    rv = (read or {}).get("damage_visible")
    subject = (read or quick or {}).get("subject") or ""
    match = (read or {}).get("caption_match") or "none"
    mismatch = caption_mismatch(match, captioned, cap_fams, kept + unsure)
    reasons = []
    if unsure:
        reasons.append(f"{pc.DAMAGE_LABEL.get(unsure[0]['damage_type'], 'damage')} on the {_part(unsure[0])} that the "
                       "close-up check could not confirm")
    if mismatch:
        reasons.append(mismatch)
    reason = "; and ".join(reasons)
    if reasons:
        group = "look"
    elif kept:
        group = "damage"
    elif read is not None and qv == "yes":  # the steps disagree: a person looks (26 Nov 2026: hairline cracks in
        group = "look"                      # concrete panels, seen by the quick look, not by the full read at any size)
        if dropped:
            reason = ("the quick look and the full read saw damage that the close-up check did not confirm"
                      if not read.get("second_look") else
                      "the quick look and a second, closer read saw damage that the close-up check did not confirm")
        elif read.get("second_look") is False:
            reason = "the quick look saw damage that neither full read marked"
        elif rv == "yes":
            reason = "the quick look and the full read saw damage but marked no area of it"
        else:
            reason = "the quick look saw damage that the full read did not find"
    else:
        group = "context"
    if read is None:
        agreement = "The quick look found no damage; no full read was needed."
    elif group == "damage" and read.get("second_look"):
        agreement = "The first full read marked no area; a second, closer read did, and the close-up check confirmed it."
    elif group == "damage":
        second = any(o.get("checked_by") == "second" for o in kept)
        agreement = "Seen in the full read, confirmed close up" + (" (one area by a second model)" if second else "") + "."
    elif group == "look":
        agreement = reason[0].upper() + reason[1:] + "."
    elif dropped:
        agreement = (f"The full read marked {len(dropped)} area{'s' if len(dropped) > 1 else ''}; the close-up check "
                     "found no damage there.")
    else:
        agreement = f"The quick look said {qv or 'unclear'}; the full read found no damage."
    sev = max((o.get("severity") for o in kept if o.get("severity") in SEVERITY), key=SEVERITY.get, default=None)
    return {"group": group, "verdict": verdict_text(group, kept, subject, reason), "agreement": agreement,
            "severity": sev, "caption_mismatch": bool(mismatch)}


def _call(meta: dict) -> dict:
    return {k: meta.get(k) for k in (*CALL_KEYS, "step", "crops") if meta.get(k) is not None}


def analyze_photo_v5(image: bytes, context: dict | None = None, printed=None, quick_model: str | None = None,
                     read_model: str | None = None, second_model: str | None = None, read_side: int | None = None) -> dict:
    """photo-v5 for one photo: the stored content (photo-v3's fields, plus group, verdict, agreement, severity, checks
    and withheld) and meta. `printed`: the photo's OCR rows; `context`: pipeline.photo_context."""
    read_model = read_model or settings.model_photo
    quick_model = quick_model or settings.photo_quick_model or read_model
    second_model = second_model if second_model is not None else settings.photo_second_model
    read_side = read_side or settings.photo_read_side
    checks: list[dict] = []
    calls: list[dict] = []
    flags: list[str] = []

    t0 = time.time()
    quick, meta = quick_look(image, quick_model)
    checks.append({"step": "quick_look", "model": quick_model, "answer": f"damage visible: {quick['damage_visible']}",
                   "seconds": round(time.time() - t0, 1)})
    calls.append(_call(meta))
    flags += quick["guardrail_flags"]
    named = names_damage(context)
    read = None
    if quick["damage_visible"] != "no" or named:
        t0 = time.time()
        read, meta = full_read(image, read_model, read_side, context, printed)
        n = len(read["observations"])
        checks.append({"step": "full_read", "model": read_model,
                       "answer": f"damage visible: {read['damage_visible']}; {n} area{'' if n == 1 else 's'} marked",
                       "seconds": round(time.time() - t0, 1)})
        calls.append(_call(meta))
        flags += read["guardrail_flags"]
        boxes = read["observations"][:MAX_CROPS]
        read["observations"] = boxes
        if boxes:
            verify(image, boxes, read_model, second_model, checks, calls)
        elif quick["damage_visible"] == "yes":  # the steps disagree: step 3b, a second, closer read (SECOND_LEAD)
            t0 = time.time()
            again, meta = full_read(image, read_model, max(read_side, SECOND_SIDE), context, printed, second=True)
            n = len(again["observations"])
            checks.append({"step": "second_look", "model": read_model,
                           "answer": f"damage visible: {again['damage_visible']}; {n} area{'' if n == 1 else 's'} marked",
                           "seconds": round(time.time() - t0, 1)})
            calls.append(_call(meta))
            flags += again["guardrail_flags"]
            boxes = again["observations"][:MAX_CROPS]
            if boxes:
                again["observations"] = boxes
                verify(image, boxes, read_model, second_model, checks, calls)
                read = {**again, "second_look": True}  # its subject, caption answer and summary saw the damage too
            else:
                read["second_look"] = False
    captioned = has_caption(context)
    s = settle(quick, read, captioned, caption_families(context))
    shown, withheld = [], []
    for o in (read or {}).get("observations") or []:
        if o["check"] == "dropped":
            why = ("the close-up check found no damage there" if o.get("checked_by") == "close_up"
                   else "a second model found no damage there either")
            withheld.append({**{k: o.get(k) for k in ("component", "damage_type", "severity", "description", "bbox",
                                                       "box_raw", "model_confidence", "close_up", "second_opinion")},
                             "reason": why})
            continue
        by_second = o.get("checked_by") == "second"
        looked_again = bool((read or {}).get("second_look"))
        where = "a second, closer read" if looked_again else "the full read"
        o["agreement"] = (f"seen in {where}, not confirmed close up" if o["check"] == "unsure"
                          else f"seen in {where}, confirmed close up" + (" by a second model" if by_second else ""))
        o["confidence"] = SHOWN_CONF["unsure" if o["check"] == "unsure" else "second" if by_second else
                                     "second_look" if looked_again else "close_up"]
        o.setdefault("also", [])
        shown.append(o)
    group = s["group"]
    scene = (read or quick)["scene"]
    meta = {"prompt_version": V5, "postprocess": POSTPROCESS_VERSION, "model": read_model, "quick_model": quick_model,
            "second_model": second_model or None, "read_side": read_side, "calls": calls,
            "latency_s": round(sum(c.get("latency_s") or 0 for c in calls), 2),
            "box_format": box_format(read_model), "context_sent": bool(read and read["context_text"])}
    return {"pipeline": "v5", "group": group, "verdict": s["verdict"], "agreement": s["agreement"],
            "severity": s["severity"], "is_damage_photo": group == "damage",
            "damage_visible": (read or quick)["damage_visible"], "subject": (read or quick)["subject"], "scene": scene,
            "image_kind": "document" if scene == "document_sign" else ("damage_photo" if group == "damage" else "other"),
            "area": (read or {}).get("area", ""), "caption_match": (read or {}).get("caption_match") or
            ("unclear" if captioned else "none"), "caption_note": (read or {}).get("caption_note", ""),
            "caption_mismatch": s["caption_mismatch"],
            "context": {**(context or {}), "text": read["context_text"]} if read and read["context_text"] else None,
            "image_quality": (read or {}).get("image_quality"), "observations": shown, "withheld": withheld,
            "merged_duplicates": (read or {}).get("merged_duplicates", 0), "limitations": (read or {}).get("limitations", []),
            "summary": (read or {}).get("summary", "") or quick["subject"], "guardrail_flags": flags,
            "quick_look": {k: quick[k] for k in ("subject", "scene", "damage_visible")}, "checks": checks,
            "copy_of": None, "review": group == "look", "meta": meta}


def _count_text(boxes: list[dict]) -> str:
    n = {v: sum(1 for o in boxes if o.get("check") == v) for v in ("kept", "dropped", "unsure")}
    return ", ".join(f"{k} {v}" for k, v in n.items() if v) or "none"


def reuse(first: dict, context: dict | None = None, copy_of: str | None = None) -> dict:
    """A copy of a photo already read (same picture, same claim): its result, marked as reused. Never sent to review:
    the first copy is where a reviewer looks."""
    r = {k: v for k, v in first.items() if k != "meta"}
    r.update(copy_of=copy_of or first.get("document_id") or "an earlier copy", review=False,
             context={**(context or {}), "text": (first.get("context") or {}).get("text", "")} if context else None,
             checks=[{"step": "copy", "model": None, "answer": "the same picture as a photo already read; its result is "
                                                               "reused", "seconds": 0.0}])
    r["meta"] = {**(first.get("meta") or {}), "calls": [], "latency_s": 0.0, "copy_of": r["copy_of"]}
    return r
