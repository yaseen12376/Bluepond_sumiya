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
5b. Water check (PHOTO_WATER_CHECK, off by default): a kept standing_water box gets a 4-option multiple-choice
   question about its close-up (a reflection on a dry glossy surface, a wet sheen, a puddle, cannot tell), asked in two
   option orders and averaged. CLM-90011 p.4: a lamp's reflection on a glossy floor was read as standing water, and the
   close-up check confirmed it. v2 (7 Dec 2026) never hides a box: on 30 Nov the close-up said "reflection" (>= 0.96)
   for every floor crop, the flooded storage room's real water too, and single-image research agrees that one photo
   cannot reliably tell water from a shine (ECCV 2018 water-hazard work: hand-made cues are ill-posed; the reliable cue
   is motion across frames). So a kept box the close-up reads as a reflection (WATER_DOUBT) becomes unsure: shown, with
   "may be a reflection", for a person to decide. An unsure box stays unsure; the check never keeps, upgrades or drops.
6. Settle (settle): damage = at least one kept box; look = an unsure box, steps that disagree (the quick look saw
   damage that the full read or the close-up check did not confirm), or a caption that does not match a damage photo (the full read says no, or says partly while none of the damage the caption names is of
   a family a kept box shows: caption_mismatch); context = no damage. Dropped boxes go to `withheld` with the reason:
   kept for audit, never shown or used downstream.
0. Panels (30 Nov 2026, PHOTO_PANELS, off by default): one image can hold several photos (CLM-90011 p.4: two photos
   side by side; the full read put both boxes in the left half, "burn char" on a blue unit while the charring was in
   the right photo). With the switch on, vision/panels.find_panels (code, no model) finds the photos; each is cut out of
   the original and goes through steps 2 to 6 as its own photo (its full read is told which panel of how many it is),
   then ONE result of the usual shape is stored: every box mapped back to the whole image (with "panel" and
   "panel_rect"), the group the worst of the panels' (look, then damage, then context). The step only splits a
   composite: a single photo (or any doubt: find_panels says []) takes today's path unchanged. Nothing it does creates
   or upgrades damage: each panel is judged by the same steps as a photo.
The confidence shown comes from the steps agreeing ("seen in the full read, confirmed close up"), never from the
model's rating of itself. Photo text describes visible damage only: never cause, coverage or safety."""
from __future__ import annotations

import copy
import io
import os
import re
import time
from pathlib import Path

from PIL import Image

from app.config import settings
from app.vision import panels as panel_finder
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
# Water check (step 5b): the damage types it looks at, and the two bars the code holds the averaged answers to
WATER_TYPES = ("standing_water",)
WATER_DOUBT = 0.4  # a kept box becomes unsure when p(reflection) is at least this
WATER_MEANINGS = {"reflection": "light reflected by a dry, glossy or polished surface (the surface itself is dry)",
                  "wet": "a wet sheen (the surface itself is wet)",
                  "puddle": "a puddle or standing water on the surface",
                  "cannot_tell": "cannot tell from this close-up"}
# the two option orders: every meaning but the last option changes place (the last stays "cannot tell")
WATER_ORDERS = (("reflection", "wet", "puddle", "cannot_tell"), ("puddle", "reflection", "wet", "cannot_tell"))
WATER_LETTERS = ("A", "B", "C", "D")
WATER_REASON = "the close-up looks like light reflected by a dry surface, not water"
WATER_DOUBT_TEXT = "seen in the full read; the close-up may show light reflected by a shiny floor, not water: you decide"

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

# ---------------------------------------------------------------- the outdoor read (photo-context v3, 8 Dec 2026)
# On three real public claims (7 Dec, app/eval/pcr_real.py) the read above, written for rooms, found 41 spots on 100
# photos, most of them outside: a torn soffit read as a sagging roof, a chimney cap as rust on "exterior", siding torn
# off as a missing wall. Research on training-free damage reads (arXiv 2509.01895: structured prompts tied to named
# damage indicators; INS-MMBench, arXiv 2406.09105: VLMs fail on property for want of domain words) says: name the
# outdoor parts and what damage to each looks like. With PHOTO_EXTERIOR=on, a photo the quick look sees outside gets
# this read instead; every indoor photo keeps the read above unchanged. The stored component stays one of
# COMPONENTS_V5 (claims-v2's COMPAT and every reader of it unchanged); part_detail carries the outdoor part.
OUT_PARTS = {"roof_covering": "roof", "roof_structure": "roof", "parapet_coping": "roof", "chimney": "roof",
             "gutter": "exterior", "siding": "exterior", "soffit_fascia": "exterior", "trim": "exterior",
             "fence": "exterior", "deck_porch": "exterior", "rooftop_unit": "hvac", "window": "window", "door": "door",
             "garage_door": "door", "other": None}
OUT_LABEL = {"roof_covering": "roof covering", "roof_structure": "roof decking or framing",
             "parapet_coping": "parapet or coping", "chimney": "chimney", "gutter": "gutter", "siding": "wall siding",
             "soffit_fascia": "soffit or fascia", "trim": "outside trim", "fence": "fence", "deck_porch": "deck or porch",
             "rooftop_unit": "outdoor unit", "window": "window", "door": "door", "garage_door": "garage door"}
OUT_PART_TEXT = ("part_detail, the outdoor part, with the component to give it in brackets: roof_covering = shingles, "
                 "tiles, metal roof panels or a roof membrane (roof); roof_structure = roof decking or sheathing, rafters "
                 "or trusses (roof); parapet_coping = a parapet wall along a flat roof's edge, or its coping stones or "
                 "metal cap (roof); chimney = a chimney, its chase, cap or flue cap (roof); gutter = gutters and "
                 "downspouts (exterior); siding = the outside face of a wall: siding boards, cladding, stucco, brick or "
                 "block (exterior); soffit_fascia = the underside of the eaves (soffit) or the board along the roof edge "
                 "(fascia) (exterior); trim = outside trim, corbels or shutters (exterior); fence = a fence or gate "
                 "(exterior); deck_porch = a deck, porch, balcony, railing or outside steps (exterior); rooftop_unit = "
                 "an air-conditioning or other unit on the roof or beside the building (hvac); window = a window, its "
                 "glass, frame or screen (window); door = an outside door or storm door (door); garage_door = a garage "
                 "door (door); other = any other part (give the closest component).")
OUT_TYPE_GUIDE = ("A part that is detached, lifted, peeled back, hanging or knocked out of place is damaged, even when it "
                  "still lies close by. Damage types outside: missing_material = shingles, tiles, siding boards, soffit "
                  "panels, flashing, metal roof edge or coping that are gone, torn, lifted or displaced from where they "
                  "were fixed, exposing what is under them; cracking = cracked tiles, stucco, masonry or glass; "
                  "broken_shattered = broken glass or a broken part; sagging_collapse = a roof, gutter, eave, fence or "
                  "porch that sags, hangs down or has fallen; swelling_warping = boards or panels bent, buckled or "
                  "pulled away from the wall; rust_corrosion = rust; burn_char = charred material; soot_smoke_staining = "
                  "soot on a wall or roof edge; water_staining = marks left by water running down a wall or soffit; "
                  "possible_microbial_growth = possible mould; debris = fallen building material (roofing, metal sheets, "
                  "coping, bricks, insulation) lying on the roof or on the ground by the building (mark the part it "
                  "came from when you can tell, else siding), or a fallen tree or limbs lying on the building (mark the "
                  "part they lie on); delamination_peeling = paint peeling from "
                  "wood, metal or stucco.")
OUT_NOT_DAMAGE = ("Outside, these are not damage either: a tarp (a temporary cover), moss, lichen or algae streaks, "
                  "normal weathering and faded paint, roof granule patterns, shadows of trees or wires, plants, snow, "
                  "ladders, tools, vehicles and people, and trees, limbs or yard waste lying on the ground away from "
                  "the building.")
OUT_VERSION = "out-2"  # out-1 (8 Dec dev): read a lifted coping as "a detached component, not damage"
OUT_SEVERITY = ("Grade severity by how much of the part is damaged, not by how much of the photo it fills: a few "
                "shingles torn off a roof seen from far away is moderate; a roof section with its decking exposed, or a "
                "hole, is severe; a small dent or a hairline crack is minor.")
OUT_SUBJECT = re.compile(r"\b(?:roofs?|rooftop|shingles?|fa[c\u00e7]ades?|siding|gutters?|downspouts?|chimneys?|soffits?|"
                         r"fascia|eaves?|parapets?|coping|exterior|outside|fences?|porch|deck|garage door)\b", re.I)
PHOTO_V5_OUT_SCHEMA = copy.deepcopy(PHOTO_V5_SCHEMA)
_items = PHOTO_V5_OUT_SCHEMA["properties"]["observations"]["items"]
_items["properties"]["part_detail"] = {"type": "string", "enum": list(OUT_PARTS)}
_items["required"] = ["component", "part_detail", *[k for k in _items["required"] if k != "component"]]


def exterior_on() -> bool:
    """PHOTO_EXTERIOR (photo-context v3), read at call time: off until it passes its fresh test."""
    return os.environ.get("PHOTO_EXTERIOR", "off").strip().lower() in ("on", "1", "true", "yes")


def outdoor_scene(quick: dict | None) -> bool:
    """The quick look saw the photo outside: an exterior scene, or a close-up of an outdoor part ("torn shingles")."""
    q = quick or {}
    return q.get("scene") == "exterior" or (q.get("scene") == "close_up" and bool(OUT_SUBJECT.search(q.get("subject") or "")))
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
    note = _clean(ctx.get("panel_note") or "", 240)  # the panel step's own sentence (30 Nov 2026): not claim-file words
    if not bits:
        return note
    out = ("Context from the claim file (its own words, not verified): " + " ".join(bits) + " A caption can be wrong, "
           "or can be a page heading rather than a description of this photo. Never report damage because a text names "
           "it: report only damage you can see in the photo.")
    return out + " " + note if note else out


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


def read_prompt(fmt: dict, ctx_text: str, captioned: bool, second: bool = False, outdoor: bool = False) -> str:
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
            "must differ in location or in damage type. For each give component, "
            + ("part_detail, " if outdoor else "") +
            "damage_type, severity (minor, moderate or severe, from the visible extent "
            "only), description (one short sentence of what is visible), box_2d = a tight box around the damaged area "
            f"as {box}, and {CONFIDENCE_WORDS} {NOT_DAMAGE} "
            + (f"{OUT_NOT_DAMAGE} {OUT_TYPE_GUIDE} {OUT_SEVERITY} {OUT_PART_TEXT} {PARTS_TEXT}" if outdoor
               else f"{TYPE_GUIDE} {PARTS_TEXT}") +
            " Last: summary, one or two "
            "sentences of visible facts, and limitations: what cannot be judged from this photo, each said once.")


def full_read(image: bytes, model: str | None = None, max_side: int = 1024, context: dict | None = None,
              printed=None, second: bool = False, outdoor: bool = False) -> tuple[dict, dict]:
    """Step 3 (or 3b, the second look, with `second`): the read that marks the areas of damage. `outdoor`: the
    outdoor read (PHOTO_EXTERIOR), each area with its part_detail; its component follows the part_detail."""
    model = model or settings.model_photo
    data, w, h = image_for_model(image, max_side)
    fmt = box_format(model)
    ctx_text = context_text(context, printed)
    captioned = has_caption(context)
    out, meta = provider.chat_json(model=model, system=SYSTEM,
                                   prompt=read_prompt(fmt, ctx_text, captioned, second, outdoor),
                                   schema=PHOTO_V5_OUT_SCHEMA if outdoor else PHOTO_V5_SCHEMA, images=[data],
                                   task="photo_read2" if second else "photo_read", num_predict=READ_PREDICT)
    flags: list[str] = []
    obs = []
    for o in out.get("observations") or []:
        if o.get("damage_type") not in DAMAGE_TYPES:
            continue
        detail = o.get("part_detail") if outdoor and o.get("part_detail") in OUT_PARTS else None
        comp = OUT_PARTS.get(detail or "") or (o.get("component") if o.get("component") in COMPONENTS_V5 else "other")
        obs.append({"component": comp, **({"part_detail": detail} if outdoor else {}),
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
                 "sent_size": [w, h], "context_sent": bool(ctx_text), **({"outdoor": True} if outdoor else {})})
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


def check_prompt(parts: list[str], outdoor: bool = False) -> str:
    n = len(parts)
    qs = "\n".join(f"c{i}_damage: What condition does the {p} in image {i} show? List up to 3 damage types from the "
                   f"allowed values, or none, or unclear.\nc{i}_clean: Is the {p} in image {i} clean and undamaged? "
                   "(yes / no / unclear)" for i, p in enumerate(parts, 1))
    return (f"You get {n} close-up {'crop' if n == 1 else 'crops'} cut from one photo, in order (image 1"
            + (f" to image {n}" if n > 1 else "") + "). Answer the questions about each from what you can see in it; "
            f"answer unclear when the close-up does not show it. {NOT_DAMAGE} "
            + (f"{OUT_NOT_DAMAGE} " if outdoor else "") + f"{TYPES_TEXT}\n{qs}")


def check_boxes(image: bytes, boxes: list[dict], model: str | None = None) -> tuple[list[dict], dict]:
    """Each box's close-up, all in one call: [{"damage": [...types] | ["none"] | ["unclear"], "clean": yes|no|unclear}]."""
    model = model or settings.model_photo
    img = open_image(image)
    crops = [crop_box(img, b.get("bbox")) for b in boxes]
    parts = [OUT_LABEL.get(b.get("part_detail") or "") or PART_LABEL.get(b.get("component") or "", "surface")
             for b in boxes]
    outdoor = any("part_detail" in b for b in boxes)  # the outdoor read's boxes (PHOTO_EXTERIOR)
    out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=check_prompt(parts, outdoor),
                                   schema=photo_check_schema(len(boxes)), images=crops, task="photo_check",
                                   num_predict=30 + CHECK_TOKENS * len(boxes))
    answers = []
    for i in range(1, len(boxes) + 1):
        seen = [t for t in out.get(f"c{i}_damage") or [] if t in (*DAMAGE_TYPES, "none", "unclear")]
        clean = out.get(f"c{i}_clean")
        answers.append({"damage": seen or ["unclear"], "clean": clean if clean in ("yes", "no", "unclear") else "unclear"})
    meta.update({"prompt_version": V5, "step": "close_up", "crops": len(boxes)})
    return answers, meta


def water_prompt(order: tuple[str, ...]) -> str:
    """The water check's question for one option order: about this crop only, neutral (it never says what the full
    read named), the options as letters."""
    lines = "\n".join(f"{WATER_LETTERS[i]}) {WATER_MEANINGS[m]}" for i, m in enumerate(order))
    return ("This image is a close-up of one small area cut from a photo. Look at the shiny, bright or wet-looking part "
            "of it, if there is one. Which option describes that part best, judging from this close-up only?\n"
            f"{lines}\nAnswer with the letter.")


def water_lookalike(image: bytes, boxes: list[dict], model: str | None = None, calls: list[dict] | None = None) -> list[dict]:
    """Step 5b: one result per box, {"p": {"reflection", "wet", "puddle", "cannot_tell"}, "orders": [one raw answer per
    option order]}. Each box is cropped from the original (crop_box) and asked a 4-option multiple-choice question about
    its close-up in two option orders (WATER_ORDERS, so a liking for one letter cancels); provider.probe returns the
    options' probabilities and they are averaged per meaning. An order whose probabilities could not be read counts as
    its answer alone (one-hot), or not at all when it gave none; no order read: cannot_tell 1.0. `calls`: the probe
    calls' meta is appended when given."""
    model = model or settings.model_photo
    img = open_image(image)
    out = []
    for b in boxes:
        crop = crop_box(img, b.get("bbox"))
        orders, mass = [], []
        for order in WATER_ORDERS:
            d, meta = provider.probe(model=model, prompt=water_prompt(order), options=list(WATER_LETTERS), images=[crop],
                                     system=SYSTEM, task="water_check")
            if calls is not None:
                calls.append({**_call(meta), "step": "water_check"})
            by_letter = {k: float(v) for k, v in (d.get("p") or {}).items() if k in WATER_LETTERS}
            if not any(by_letter.values()) and d.get("answer") in WATER_LETTERS:
                by_letter = {d["answer"]: 1.0}
            p = {m: round(by_letter.get(WATER_LETTERS[i], 0.0), 4) for i, m in enumerate(order)}
            ans = d.get("answer") if d.get("answer") in WATER_LETTERS else None
            orders.append({"order": list(order), "answer": ans, "meaning": order[WATER_LETTERS.index(ans)] if ans else None,
                           "p": p})
            if any(p.values()):
                mass.append(p)
        avg = ({m: round(sum(p[m] for p in mass) / len(mass), 4) for m in WATER_MEANINGS} if mass
               else {m: 1.0 if m == "cannot_tell" else 0.0 for m in WATER_MEANINGS})
        out.append({"p": avg, "orders": orders})
    return out


def water_verdict(check: str, p: dict) -> str | None:
    """What the water check does to a standing-water box (code, not a model): "unsure" when a kept box's close-up reads
    as a reflection (p(reflection) at least WATER_DOUBT); else None, the box unchanged. v2 (7 Dec 2026): never "dropped"
    (a reflection reading hid real water on 30 Nov); an unsure box stays unsure, never kept."""
    if check != "kept":
        return None
    return "unsure" if p.get("reflection", 0.0) >= WATER_DOUBT else None


def verify(image: bytes, boxes: list[dict], read_model: str, second_model: str | None, checks: list[dict],
           calls: list[dict], water_check: bool = False) -> None:
    """Steps 4 and 5 on a read's boxes, in place: each box's check (kept, dropped or unsure) with the answers that
    decided it; the second model only on the unsure ones. Then, with `water_check`, step 5b on the kept or unsure
    standing-water boxes (it can only drop or downgrade)."""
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
    water = [o for o in boxes if water_check and o.get("damage_type") in WATER_TYPES and o.get("check") == "kept"]
    if water:
        t0 = time.time()
        for o, res in zip(water, water_lookalike(image, water, read_model, calls)):
            o["water_check"] = res
            v = water_verdict(o["check"], res["p"])
            res["verdict"] = v or "unchanged"
            if v:
                o.update(check=v, checked_by="water_check")
        n = {k: sum(1 for o in water if o["water_check"]["verdict"] == k) for k in ("unsure", "unchanged")}
        checks.append({"step": "water_check", "model": read_model,
                       "answer": f"{len(water)} water area{'' if len(water) == 1 else 's'} checked: " +
                                 ", ".join(f"{k} {v}" for k, v in n.items() if v),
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


def _analyze_one(image: bytes, context: dict | None, printed, quick_model: str | None, read_model: str | None,
                 second_model: str | None, read_side: int | None, water_check: bool | None,
                 keep: dict | None = None) -> dict:
    """photo-v5 for one photo (steps 2 to 6): the stored content (photo-v3's fields, plus group, verdict, agreement,
    severity, checks and withheld) and meta. `keep`: when a dict is given, the steps' answers settle() was run on
    (quick, read, captioned, cap_fams) are put in it, for the panel step to settle a panel again."""
    read_model = read_model or settings.model_photo
    water_check = settings.photo_water_check if water_check is None else water_check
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
    # PHOTO_EXTERIOR: a photo seen outside gets the outdoor read, even when the quick look said no (that "no" is
    # measured on dev before it may skip one: the quick look's answer is stored either way)
    outdoor = exterior_on() and outdoor_scene(quick)
    read = None
    if quick["damage_visible"] != "no" or named or outdoor:
        t0 = time.time()
        read, meta = full_read(image, read_model, read_side, context, printed, outdoor=outdoor)
        n = len(read["observations"])
        checks.append({"step": "full_read", "model": read_model,
                       "answer": f"damage visible: {read['damage_visible']}; {n} area{'' if n == 1 else 's'} marked",
                       "seconds": round(time.time() - t0, 1)})
        calls.append(_call(meta))
        flags += read["guardrail_flags"]
        boxes = read["observations"][:MAX_CROPS]
        read["observations"] = boxes
        if boxes:
            verify(image, boxes, read_model, second_model, checks, calls, water_check)
        elif quick["damage_visible"] == "yes":  # the steps disagree: step 3b, a second, closer read (SECOND_LEAD)
            t0 = time.time()
            again, meta = full_read(image, read_model, max(read_side, SECOND_SIDE), context, printed, second=True,
                                    outdoor=outdoor)
            n = len(again["observations"])
            checks.append({"step": "second_look", "model": read_model,
                           "answer": f"damage visible: {again['damage_visible']}; {n} area{'' if n == 1 else 's'} marked",
                           "seconds": round(time.time() - t0, 1)})
            calls.append(_call(meta))
            flags += again["guardrail_flags"]
            boxes = again["observations"][:MAX_CROPS]
            if boxes:
                again["observations"] = boxes
                verify(image, boxes, read_model, second_model, checks, calls, water_check)
                read = {**again, "second_look": True}  # its subject, caption answer and summary saw the damage too
            else:
                read["second_look"] = False
    captioned = has_caption(context)
    s = settle(quick, read, captioned, caption_families(context))
    if keep is not None:
        keep.update(quick=quick, read=read, captioned=captioned, cap_fams=caption_families(context))
    shown, withheld = [], []
    for o in (read or {}).get("observations") or []:
        if o["check"] == "dropped":
            why = ("the close-up check found no damage there" if o.get("checked_by") == "close_up"
                   else WATER_REASON if o.get("checked_by") == "water_check"
                   else "a second model found no damage there either")
            withheld.append({**{k: o.get(k) for k in ("component", "damage_type", "severity", "description", "bbox",
                                                       "box_raw", "model_confidence", "close_up", "second_opinion")},
                             **({"water_check": o["water_check"]} if "water_check" in o else {}), "reason": why})
            continue
        by_second = o.get("checked_by") == "second"
        looked_again = bool((read or {}).get("second_look"))
        where = "a second, closer read" if looked_again else "the full read"
        o["agreement"] = (f"seen in {where}, not confirmed close up" if o["check"] == "unsure"
                          else f"seen in {where}, confirmed close up" + (" by a second model" if by_second else ""))
        if o["check"] == "unsure" and o.get("checked_by") == "water_check":
            o["agreement"] = WATER_DOUBT_TEXT if not looked_again else WATER_DOUBT_TEXT.replace("the full read",
                                                                                                "a second, closer read")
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
    if any(c["step"] == "water_check" for c in checks):
        meta["water_check"] = True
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
            "copy_of": None, "review": group == "look", "meta": meta, **({"outdoor_read": True, "outdoor_prompt": OUT_VERSION} if outdoor else {})}


# ---------------------------------------------------------------- step 0: panels (one image, several photos)
_PANEL_COLS = {1: [""], 2: ["left", "right"], 3: ["left", "middle", "right"], 4: ["far left", "centre left", "centre right",
                                                                                    "far right"]}
_PANEL_ROWS = {1: [""], 2: ["top", "bottom"], 3: ["top", "middle", "bottom"], 4: ["top", "upper middle", "lower middle",
                                                                                   "bottom"]}
CAPTION_RANK = {"yes": 3, "partly": 2, "unclear": 1, "no": 0}  # the best caption answer across panels
PANEL_MIN_PX = 16  # a panel narrower than this (in the original's pixels) is a doubt: the photo is read whole


def _levels(values: list[float], gap: float = 0.12) -> tuple[list[int], int]:
    """The rank of each value among the clusters the values form (a value within `gap` of the previous one joins it)."""
    out, rank, last = [0] * len(values), -1, None
    for i in sorted(range(len(values)), key=lambda j: values[j]):
        if last is None or values[i] - last > gap:
            rank += 1
        out[i], last = rank, values[i]
    return out, rank + 1


def panel_names(rects: list) -> list[str]:
    """Where each panel sits, in words: "left photo", "right photo", "top photo", "middle photo", "top-left photo"... (by
    where the panel's centre lies among the others'); if two would share a name, every panel is "photo k"."""
    cols, nc = _levels([(r[0] + r[2]) / 2 for r in rects])
    rows, nr = _levels([(r[1] + r[3]) / 2 for r in rects])
    names = []
    for c, r in zip(cols, rows):
        h = _PANEL_COLS.get(nc, [""] * nc)[c]
        v = _PANEL_ROWS.get(nr, [""] * nr)[r]
        names.append((f"{v}-{h}" if v and h else v or h or "only") + " photo")
    return names if len(set(names)) == len(names) else [f"photo {k}" for k in range(1, len(rects) + 1)]


def panel_note(name: str, k: int, n: int) -> str:
    """The one sentence a panel's full read is given about where its picture comes from (neutral: nothing about damage)."""
    return f"This picture is the {name} (panel {k} of {n}) of one image that holds {n} photos printed together."


def _map_box(bbox, rect):
    """A panel's own 0-1 box in whole-image 0-1 coordinates: x = x0 + x_rel * (x1 - x0), the same for y."""
    if not bbox or len(bbox) != 4:
        return bbox
    x0, y0, x1, y1 = rect
    return [round(x0 + bbox[0] * (x1 - x0), 4), round(y0 + bbox[1] * (y1 - y0), 4),
            round(x0 + bbox[2] * (x1 - x0), 4), round(y0 + bbox[3] * (y1 - y0), 4)]


def _printed_in(printed, rect):
    """The OCR rows whose centre lies inside a panel (rows without a place go to every panel)."""
    if not printed:
        return printed
    out = []
    for l in printed:
        bb = l.get("bbox") if isinstance(l, dict) else getattr(l, "bbox", None)
        if bb and len(bb) == 4 and not (rect[0] <= (bb[0] + bb[2]) / 2 <= rect[2] and rect[1] <= (bb[1] + bb[3]) / 2 <= rect[3]):
            continue
        out.append(l)
    return out


def _crop_panel(img: Image.Image, rect) -> bytes | None:
    """The panel cut out of the original (JPEG), or None when it would be tiny."""
    W, H = img.size
    box = (max(0, round(rect[0] * W)), max(0, round(rect[1] * H)), min(W, round(rect[2] * W)), min(H, round(rect[3] * H)))
    if box[2] - box[0] < PANEL_MIN_PX or box[3] - box[1] < PANEL_MIN_PX:
        return None
    buf = io.BytesIO()
    img.crop(box).save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _look_reason(r: dict) -> str:
    v = r.get("verdict") or ""
    return (v[len("Needs a look: "):] if v.startswith("Needs a look: ") else v).rstrip(".")


def _worst(values, order: tuple[str, ...]) -> str:
    """The first of `order` that any value equals (yes before unclear before no, for instance)."""
    return next((o for o in order if o in values), order[-1])


def combine_panels(parts: list[dict], context: dict | None, printed) -> dict:
    """ONE stored result of the usual shape from the panels' own results (code, not a model). `parts`: one dict per
    panel, in reading order: k (1-based), rect (0-1, whole image), name, r (analyze's output for that panel) and the
    steps' answers (quick, read, captioned, cap_fams) it was settled on.
    - observations and withheld: every panel's boxes mapped to whole-image coordinates, each with its "panel" (1-based)
      and "panel_rect"; box_raw stays the panel's own;
    - group: look if any panel is a look (the reasons joined, each named by its panel), else damage if any panel shows
      damage, else context; severity the worst; damage_visible yes if any panel says yes;
    - caption_mismatch only when every panel that shows damage mismatches: a panel sent to a look only because the
      caption does not fit it, while the caption fits another panel's damage, is settled again without the caption;
    - checks and calls of every panel (each step's answer says its panel); "panels" (stored with the reading, for the
      photo viewer's divider and labels) and meta["panels"] list each panel's rect, group and name in reading order."""
    n = len(parts)
    shows = [p for p in parts if p["r"]["observations"]]
    all_mismatch = bool(shows) and all(p["r"]["caption_mismatch"] for p in shows)
    for p in parts:
        r = p["r"]
        if r["caption_mismatch"] and not all_mismatch:  # the caption fits another panel: not this panel's problem
            s = settle(p["quick"], p["read"], False)
            scene = r["scene"]
            r.update(group=s["group"], verdict=s["verdict"], agreement=s["agreement"], severity=s["severity"],
                     caption_mismatch=False, is_damage_photo=s["group"] == "damage", review=s["group"] == "look",
                     image_kind="document" if scene == "document_sign" else ("damage_photo" if s["group"] == "damage"
                                                                              else "other"))
    rs = [p["r"] for p in parts]
    group = "look" if any(r["group"] == "look" for r in rs) else "damage" if any(r["group"] == "damage" for r in rs) \
        else "context"
    lead = next(p for p in parts if p["r"]["group"] == group)["r"]
    subjects = [r.get("subject") or "no description" for r in rs]
    subject = f"{n} photos in one image: " + "; ".join(subjects)
    if group == "look":
        verdict = "Needs a look: " + "; and ".join(f"{p['name']}: {_look_reason(p['r'])}" for p in parts
                                                   if p["r"]["group"] == "look") + "."
    elif group == "damage":
        seen = list(dict.fromkeys(f"{pc.DAMAGE_LABEL.get(o['damage_type'], 'damage')} on the {_part(o)} ({p['name']})"
                                  for p in parts if p["r"]["group"] == "damage" for o in p["r"]["observations"]
                                  if o.get("check") == "kept"))
        verdict = "Visible damage: " + "; ".join(seen[:3]) + ("; and more" if len(seen) > 3 else "") + "."
    else:
        verdict = verdict_text("context", [], subject, "")
    sev = max((r.get("severity") for r in rs if r.get("severity") in SEVERITY), key=SEVERITY.get, default=None)
    observations, withheld, checks, calls = [], [], [], []
    for p in parts:
        r, rect = p["r"], p["rect"]
        for o in r["observations"]:
            observations.append({**o, "bbox": _map_box(o.get("bbox"), rect), "panel": p["k"], "panel_rect": rect})
        for w in r["withheld"]:
            withheld.append({**w, "bbox": _map_box(w.get("bbox"), rect), "panel": p["k"], "panel_rect": rect})
        checks += [{**c, "answer": f"{p['name']}: {c.get('answer')}"} for c in r["checks"]]
        calls += [{**c, "panel": p["k"]} for c in (r.get("meta") or {}).get("calls") or []]
    captioned = has_caption(context)
    matches = [r.get("caption_match") for r in rs if r.get("caption_match") in CAPTION_RANK]
    caption_match = max(matches, key=CAPTION_RANK.get) if matches else ("unclear" if captioned else "none")
    base_text = context_text(context, printed)
    read_any = any(p["read"] is not None for p in parts)
    flags = list(dict.fromkeys(f for r in rs for f in r.get("guardrail_flags") or []))
    quick_scene = next(p for p in parts if p["r"]["group"] == group)["r"]["quick_look"]["scene"]
    meta = {**(rs[0].get("meta") or {}), "calls": calls, "latency_s": round(sum(c.get("latency_s") or 0 for c in calls), 2),
            "context_sent": bool(read_any and base_text),
            "panels": [{"rect": p["rect"], "group": p["r"]["group"], "name": p["name"]} for p in parts]}
    if any((p["r"].get("meta") or {}).get("water_check") for p in parts):
        meta["water_check"] = True
    scene = lead["scene"]
    return {"pipeline": "v5", "group": group, "verdict": verdict,
            "agreement": " ".join(f"{_cap(p['name'])}: {p['r']['agreement']}" for p in parts), "severity": sev,
            "is_damage_photo": group == "damage",
            "damage_visible": _worst([r["damage_visible"] for r in rs], ("yes", "unclear", "no")), "subject": subject,
            "scene": scene, "image_kind": "document" if scene == "document_sign" else ("damage_photo" if group == "damage"
                                                                                      else "other"),
            "area": "; ".join(dict.fromkeys(r["area"] for r in rs if r.get("area"))), "caption_match": caption_match,
            "caption_note": " ".join(f"{_cap(p['name'])}: {p['r']['caption_note']}" for p in parts
                                     if p["r"].get("caption_note")),
            "caption_mismatch": all_mismatch,
            "context": {**(context or {}), "text": base_text} if read_any and base_text else None,
            "image_quality": next((r["image_quality"] for r in rs if r.get("image_quality")), None),
            "observations": observations, "withheld": withheld,
            "merged_duplicates": sum(r.get("merged_duplicates") or 0 for r in rs),
            "limitations": _once([x for r in rs for x in r.get("limitations") or []]),
            "summary": " ".join(f"{_cap(p['name'])}: {p['r']['summary']}" for p in parts if p["r"].get("summary")),
            "guardrail_flags": flags,
            "quick_look": {"subject": f"{n} photos in one image: " + "; ".join(r["quick_look"]["subject"] or "no description"
                                                                              for r in rs),
                           "scene": quick_scene,
                           "damage_visible": _worst([r["quick_look"]["damage_visible"] for r in rs],
                                                    ("yes", "unclear", "no"))},
            "checks": checks, "panels": meta["panels"], "copy_of": None, "review": group == "look", "meta": meta}


def _analyze_panels(image: bytes, rects: list, context: dict | None, printed, quick_model, read_model, second_model,
                    read_side, water_check) -> dict | None:
    """Steps 2 to 6 on each panel cut out of the original, then combine_panels. None: a panel would be tiny, so the
    caller reads the image whole."""
    img = open_image(image)
    crops = [_crop_panel(img, r) for r in rects]
    if any(c is None for c in crops):
        return None
    n, names, parts = len(rects), panel_names(rects), []
    for k, (rect, name, data) in enumerate(zip(rects, names, crops), 1):
        rect = [round(float(v), 4) for v in rect]
        keep: dict = {}
        r = _analyze_one(data, {**(context or {}), "panel_note": panel_note(name, k, n)}, _printed_in(printed, rect),
                         quick_model, read_model, second_model, read_side, water_check, keep)
        parts.append({"k": k, "rect": rect, "name": name, "r": r, **keep})
    return combine_panels(parts, context, printed)


def analyze_photo_v5(image: bytes, context: dict | None = None, printed=None, quick_model: str | None = None,
                     read_model: str | None = None, second_model: str | None = None, read_side: int | None = None,
                     water_check: bool | None = None, panels: bool | None = None) -> dict:
    """photo-v5 for one image: the stored content (photo-v3's fields, plus group, verdict, agreement, severity, checks
    and withheld) and meta. `printed`: the image's OCR rows; `context`: pipeline.photo_context. `water_check`: step 5b
    (None: settings.photo_water_check, off by default). `panels`: step 0 (None: settings.photo_panels, off by default):
    an image that holds 2 to 4 photos is read as separate photos and ONE result is stored (combine_panels); an image
    find_panels does not split is read exactly as it would be with the switch off."""
    panels = settings.photo_panels if panels is None else panels
    rects: list = []
    if panels:
        try:
            rects = list(panel_finder.find_panels(image) or [])
        except Exception:  # noqa: BLE001  (a failing detector never fails the photo: it is read whole)
            rects = []
    if 2 <= len(rects) <= 4:
        out = _analyze_panels(image, rects, context, printed, quick_model, read_model, second_model, read_side,
                              water_check)
        if out is not None:
            return out
    return _analyze_one(image, context, printed, quick_model, read_model, second_model, read_side, water_check)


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
