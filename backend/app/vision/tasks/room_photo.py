"""rooms-v1 photo reader (plan A3 part 1, 2 Dec 2026): one photo read on its own, for the room-by-room checks.

What is read: the view (whole room, part of a room, close-up), each countable fixture marked with a point (code counts
the points: point-then-count, the model never states a number), each surface's condition on a written rubric with
anchors, the kind of room it looks like (used only to catch a caption naming a different room) and the photo's quality.

The prompt is image-only and neutral. It never carries the estimate's or the report's words, nor the room the documents
give the photo: vision-language models follow leading text (plan A1 test 3 measures it), so the comparing is done by
code (services/rooms/photo_room.py). "cannot_tell" is always allowed.

Each photo is read twice: as it is, and mirrored left to right with the item and surface lists in reverse order (a
second look that the fixed seed and temperature cannot make identical). A count is used only when both reads agree. A
condition that differs between the reads takes the heavier grade, and "cannot_tell" when either read could not tell,
because a photo can only hold back a room flag or add a note to it: the heavier grade is the quieter one.

Visible damage only: never cause, coverage or safety."""
from __future__ import annotations

import hashlib
import io
import json
import math

from PIL import ImageOps

from app.config import settings
from app.vision import providers
from app.vision.document import open_image
from app.vision.schemas import DAMAGE_TYPES
from app.vision.tasks.photo import FORMAT_TEXT, _to_norm, box_format

VERSION = "room-photo-v1"
PROMPT_VERSION = "rp-1"
SIDE = 1024  # long side of the image sent
PREDICT = 900
SAME_POINT = 0.02  # two marks closer than this (share of the frame) are one item marked twice
SAME_FIXTURE = 0.04  # a light-fixture mark this close to a can-light or fan mark is that fixture, named twice

VIEWS = ["whole_room", "part_of_room", "close_up", "other", "cannot_tell"]
ROOM_TYPES = ["kitchen", "bathroom", "bedroom", "living_area", "dining", "laundry_utility", "hallway_entry", "basement",
              "garage", "office", "closet", "exterior", "other", "cannot_tell"]
CONDITIONS = ["none", "light", "moderate", "heavy", "cannot_tell"]
SHARES = ["lt10", "10_50", "50_90", "all", "cannot_tell"]
VISIBLE = ["yes", "partly", "no"]
# the items counted, in the words the model is given; the keys are adj_side.COUNTABLE's ("recessed_light" apart, so a
# can light is never counted as a light fixture: D2 never counts them)
ITEMS = {"light": "light fixtures mounted on a ceiling or wall (not recessed or can lights)",
         "recessed_light": "recessed or can lights set into the ceiling",
         "fan": "ceiling fans (a fan with a light kit counts as a fan only)",
         "water_heater": "water heaters (tank or tankless)",
         "toilet": "toilets"}
SURFACES = {"carpet": "carpet fixed to the floor",
            "hard_floor": "wood, laminate, vinyl or tile flooring",
            "wall": "walls",
            "ceiling": "the ceiling"}
RUBRIC = ("none = no visible damage on it; "
          "light = small or faint marks (a small stain, light discolouration, a few spots), the material looks intact; "
          "moderate = clear damage on a noticeable part (a large or dark stain, paint bubbling or peeling in places, "
          "some lifting or swelling); "
          "heavy = damage over most of what is visible, or the material is broken, sagging, soaked, warped, torn or "
          "coming apart; "
          "cannot_tell = not visible enough to judge (too dark, blurred, too small, covered) or not in the photo")
SYSTEM = ("You describe photographs of building interiors for a property inspector. Describe only what is visible in "
          "the photo. Do not state or speculate about the cause of any damage, insurance coverage, fraud or safety, and "
          "do not put a price on anything. When something cannot be judged from the photo, answer cannot_tell.")

_POINT = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
_BOX = {"type": "array", "items": {"type": "number"}, "minItems": 4, "maxItems": 4}
_SURFACE = {"type": "object", "properties": {
    "visible": {"type": "string", "enum": VISIBLE},
    "condition": {"type": "string", "enum": CONDITIONS},
    "damage_types": {"type": "array", "items": {"type": "string", "enum": DAMAGE_TYPES}, "maxItems": 4},
    "affected_share": {"type": "string", "enum": SHARES},
    "boxes": {"type": "array", "items": _BOX, "maxItems": 3}},
    "required": ["visible", "condition", "damage_types", "affected_share", "boxes"]}
_QUALITY = {"type": "object", "properties": {k: {"type": "boolean"} for k in ("blur", "dark", "cropped")},
            "required": ["blur", "dark", "cropped"]}
HEAVIER = {c: i for i, c in enumerate(("none", "light", "moderate", "heavy"))}
WIDER = {s: i for i, s in enumerate(("lt10", "10_50", "50_90", "all"))}
NARROWER_VIEW = {v: i for i, v in enumerate(("whole_room", "part_of_room", "close_up"))}


def schema(order: int = 1) -> dict:
    """The answer's shape; `order` -1 lists the items and surfaces in reverse (the second read). Constrained decoding
    writes the keys in this order, so the reverse order is a different path through the photo, not a repeat."""
    items = list(ITEMS)[::order]
    surfaces = list(SURFACES)[::order]
    return {"type": "object", "properties": {
        "view": {"type": "string", "enum": VIEWS},
        "room_type": {"type": "string", "enum": ROOM_TYPES},
        "items": {"type": "object", "properties": {k: {"type": "array", "items": _POINT, "maxItems": 16} for k in items},
                  "required": items},
        "surfaces": {"type": "object", "properties": {s: _SURFACE for s in surfaces}, "required": surfaces},
        "quality": _QUALITY},
        "required": ["view", "room_type", "items", "surfaces", "quality"]}


def prompt(fmt: dict, order: int = 1) -> str:
    scale = "in pixels" if fmt["scale"] == "pixels" else "normalised to 0-1000"
    point = f"{'[x, y]' if fmt['order'] == 'xyxy' else '[y, x]'} {scale}"
    box = f"{FORMAT_TEXT[fmt['order']]} {scale}"
    items = "; ".join(f"{k}: {v}" for k, v in list(ITEMS.items())[::order])
    surfaces = "; ".join(f"{k}: {v}" for k, v in list(SURFACES.items())[::order])
    return ("Look at this photo of a building interior and answer from what is visible only.\n"
            "view: whole_room = most of one room is in view (its walls meet the floor or the ceiling on at least two "
            "sides); part_of_room = one wall, a corner or part of a floor; close_up = one item or a small area fills the "
            "photo; other = not a room (outside, a document, a drawing); or cannot_tell.\n"
            "room_type: the kind of room it looks like, or cannot_tell.\n"
            f"items: for each kind of item, one point on each one you can see, as {point}; an empty list when there is "
            "none. Mark every one you can see, those only partly in the frame too, and never mark one twice. "
            f"{items}.\n"
            f"surfaces: for each surface, visible (yes, partly or no) and its condition: {RUBRIC}. damage_types: the "
            "kinds of visible damage, from the list (none when there is no damage); affected_share: the share of the "
            "visible surface that is damaged (lt10 = under a tenth, 10_50, 50_90, all, or cannot_tell); boxes: up to 3 "
            f"boxes around the damage, as {box}. {surfaces}.\n"
            "quality: blur, dark, and cropped (the room or the item runs out of the frame).\n"
            "Describe nothing else.")


def prompt_sha(model: str) -> str:
    """What makes two reads comparable: the system text, both prompts and both schemas for this model's box format."""
    fmt = box_format(model)
    blob = json.dumps([SYSTEM, prompt(fmt, 1), prompt(fmt, -1), schema(1), schema(-1)], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def images(image: bytes, side: int = SIDE) -> tuple[bytes, bytes, int, int]:
    """The photo as sent (long side `side`) and its mirror image, as JPEG, and the size sent."""
    img = open_image(image)
    img.thumbnail((side, side))
    a, b = io.BytesIO(), io.BytesIO()
    img.save(a, "JPEG", quality=88)
    ImageOps.mirror(img).save(b, "JPEG", quality=88)
    return a.getvalue(), b.getvalue(), img.width, img.height


def _point(p, fmt: dict, w: int, h: int, mirrored: bool) -> list[float] | None:
    if not isinstance(p, list) or len(p) != 2:
        return None
    try:
        a, b = float(p[0]), float(p[1])
    except (TypeError, ValueError):
        return None
    x, y = (a, b) if fmt["order"] == "xyxy" else (b, a)
    sx, sy = (w, h) if fmt["scale"] == "pixels" else (fmt["scale"], fmt["scale"])
    x, y = x / sx, y / sy
    if not (-0.02 <= x <= 1.02 and -0.02 <= y <= 1.02):
        return None  # off the photo: not a mark
    x, y = min(1.0, max(0.0, x)), min(1.0, max(0.0, y))
    return [round(1 - x if mirrored else x, 4), round(y, 4)]


def _marks(points, fmt: dict, w: int, h: int, mirrored: bool) -> list[list[float]]:
    """The marks on the photo, each item once (two marks closer than SAME_POINT are one item)."""
    out: list[list[float]] = []
    for p in points if isinstance(points, list) else []:
        q = _point(p, fmt, w, h, mirrored)
        if q is not None and all(math.dist(q, o) >= SAME_POINT for o in out):
            out.append(q)
    return out


def _box(b, fmt: dict, w: int, h: int, mirrored: bool) -> list[float] | None:
    n = _to_norm(b, fmt, w, h)
    if n is None or not mirrored:
        return n
    return [round(1 - n[2], 4), n[1], round(1 - n[0], 4), n[3]]


def _one(read: dict, fmt: dict, w: int, h: int, mirrored: bool) -> dict:
    """One read, checked against the lists and put in the photo's own frame (the mirrored read mirrored back)."""
    r = read if isinstance(read, dict) else {}
    items = r.get("items") if isinstance(r.get("items"), dict) else {}
    surfaces = r.get("surfaces") if isinstance(r.get("surfaces"), dict) else {}
    out_s = {}
    for s in SURFACES:
        x = surfaces.get(s) if isinstance(surfaces.get(s), dict) else {}
        vis = x.get("visible") if x.get("visible") in VISIBLE else "no"
        cond = x.get("condition") if x.get("condition") in CONDITIONS else "cannot_tell"
        if vis == "no":
            cond = "cannot_tell"  # a surface out of the photo is never graded
        types = [t for t in (x.get("damage_types") or []) if t in DAMAGE_TYPES]
        boxes = [b for b in (_box(b, fmt, w, h, mirrored) for b in (x.get("boxes") or [])[:3]) if b]
        out_s[s] = {"visible": vis, "condition": cond, "damage_types": types if cond not in ("none", "cannot_tell") else [],
                    "affected_share": x.get("affected_share") if x.get("affected_share") in SHARES else "cannot_tell",
                    "boxes": boxes if cond not in ("none", "cannot_tell") else []}
    q = r.get("quality") if isinstance(r.get("quality"), dict) else {}
    marks = {k: _marks(items.get(k), fmt, w, h, mirrored) for k in ITEMS}
    # one fixture marked under two names (the smoke read of 3 Dec marked one can light as both): a can light is never
    # also a light fixture, and a fan with a light kit counts as a fan only, as the prompt says
    for specific in ("recessed_light", "fan"):
        marks["light"] = [p for p in marks["light"] if all(math.dist(p, o) >= SAME_FIXTURE for o in marks[specific])]
    return {"view": r.get("view") if r.get("view") in VIEWS else "cannot_tell",
            "room_type": r.get("room_type") if r.get("room_type") in ROOM_TYPES else "cannot_tell",
            "items": marks,
            "surfaces": out_s, "quality": {k: bool(q.get(k)) for k in ("blur", "dark", "cropped")}}


def _view(a: str, b: str) -> str:
    if a == b:
        return a
    if a in NARROWER_VIEW and b in NARROWER_VIEW:  # whole vs part: the narrower, so a count is never read from it
        return max(a, b, key=NARROWER_VIEW.get)
    return "cannot_tell"


def _condition(a: str, b: str) -> str:
    if "cannot_tell" in (a, b):
        return "cannot_tell"
    return max(a, b, key=HEAVIER.get)


def _share(a: str, b: str) -> str:
    if "cannot_tell" in (a, b):
        return "cannot_tell"
    return max(a, b, key=WIDER.get)


def merge(a: dict, b: dict) -> dict:
    """Two reads of one photo as one answer: counts only where both agree, the heavier condition, the narrower view."""
    items, cannot = [], []
    for k in ITEMS:
        na, nb = len(a["items"][k]), len(b["items"][k])
        agree = na == nb
        items.append({"item": k, "count": na if agree else None, "points": a["items"][k], "reads": [na, nb],
                      "reads_agree": agree})
        if not agree:
            cannot.append(f"{k}_count")
    surfaces = []
    for s in SURFACES:
        x, y = a["surfaces"][s], b["surfaces"][s]
        cond = _condition(x["condition"], y["condition"])
        vis = x["visible"] if x["visible"] == y["visible"] else "partly" if "no" not in (x["visible"], y["visible"]) else "no"
        lead = x if HEAVIER.get(x["condition"], -1) >= HEAVIER.get(y["condition"], -1) else y
        surfaces.append({"surface": s, "visible": vis, "condition": cond, "reads": [x["condition"], y["condition"]],
                         "reads_agree": x["condition"] == y["condition"],
                         "damage_types": sorted(set(x["damage_types"]) | set(y["damage_types"])) if cond not in ("none", "cannot_tell") else [],
                         "affected_share": _share(x["affected_share"], y["affected_share"]) if cond not in ("none", "cannot_tell") else ("lt10" if cond == "none" else "cannot_tell"),
                         "boxes": [{"bbox": bx, "label": (lead["damage_types"] or [""])[0]} for bx in lead["boxes"]]
                         if cond not in ("none", "cannot_tell") else []})
        if cond == "cannot_tell" and vis != "no":
            cannot.append(f"{s}_condition")
    view = _view(a["view"], b["view"])
    if view == "cannot_tell":
        cannot.insert(0, "view")
    room = a["room_type"] if a["room_type"] == b["room_type"] else "cannot_tell"
    return {"view": view, "view_reads": [a["view"], b["view"]], "room_type": room,
            "room_type_reads": [a["room_type"], b["room_type"]], "items": items, "surfaces": surfaces,
            "cannot_judge": cannot,
            "quality": {k: a["quality"][k] or b["quality"][k] for k in ("blur", "dark", "cropped")}}


def read(image: bytes, model: str | None = None, *, call=None) -> tuple[dict, dict]:
    """Both reads of one photo, merged. Returns (content, meta). `call`: the provider call (tests pass a stub)."""
    model = model or settings.model_room_photo
    call = call or providers.chat_json
    fmt = box_format(model)
    img, mirror, w, h = images(image)
    reads, metas = [], []
    for order, data in ((1, img), (-1, mirror)):
        out, meta = call(model=model, system=SYSTEM, prompt=prompt(fmt, order), schema=schema(order), images=[data],
                         task="room_photo", num_predict=PREDICT)
        reads.append(_one(out, fmt, w, h, mirrored=order == -1))
        metas.append(meta or {})
    content = {"version": VERSION, "prompt_version": PROMPT_VERSION, **merge(*reads)}
    meta = {"model": model, "server": metas[0].get("server") or providers.split(model)[0], "seed": settings.model_seed,
            "prompt_version": PROMPT_VERSION, "prompt_sha": prompt_sha(model), "box_format": fmt, "size_sent": [w, h],
            "calls": [{k: m.get(k) for k in ("latency_s", "prompt_tokens", "output_tokens", "done_reason", "salvaged")
                       if m.get(k) is not None} for m in metas],
            "latency_s": round(sum(float(m.get("latency_s") or 0) for m in metas), 2)}
    return content, meta
