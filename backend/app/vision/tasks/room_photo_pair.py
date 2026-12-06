"""Photo check A (5 Dec 2026, HANDOFF 63-65): a room photo read by two models and a "is the surface there?" double-check.

What passed its never-seen test (data/eval/rooms_fresh2, 113 photos, scored once on 5 Dec at 06:04): today's reader
(MODEL_ROOM_PHOTO, room_photo.read's rp-1) and a second model (MODEL_ROOM_PHOTO_SECOND, gemma4:e4b, with the "look
first" prompt rp3 and its rug line) read each photo the same way (two reads, the second mirrored, merged), the two
reads are combined (a surface is light-at-most only when both models say so), and a light-at-most grade counts only when
both models answer yes, at least ROOM_PHOTO_THERE sure (0.9), to "is any <surface> inside this photo?". 96 of 100
flags right; 1 right replacement flagged; 3 flags on surfaces not in the photo.

The prompts, schemas and combining rules here are the tested ones, word for word: tests/test_room_photo_pair.py holds
them equal to app/eval/photo_probe.py (rp3, combine_reads) and app/eval/photo_round2.py (the existence question). The
image only, never the documents' words. A grade describes visible damage only: never cause, coverage or safety.
"""
from __future__ import annotations

import hashlib
import json

from app.config import settings
from app.vision.tasks import room_photo as rp

VERSION = "room-photo-pair-v1"
SECOND_PROMPT_VERSION = "rp3"
LIGHT_AT_MOST = ("none", "light")
WALLS = ["0", "1", "2", "3", "4"]
YNC = ["yes", "no", "cannot_tell"]
# rp3's rug line (photo_probe.RUG): every model called an area rug on a wood floor "carpet" (4 Dec screen)
RUG = (" A loose rug or mat lying on a wood, tile or vinyl floor is not carpet: answer carpet in_frame no, and judge "
       "the floor around it as hard_floor.")
# the existence question's own rug line (photo_round2.RUG)
RUG_THERE = " A loose rug or mat lying on a wood, tile or vinyl floor is not carpet fixed to the floor."


# ---------------------------------------------------------------- the second model's read (rp3)
def look_first_schema(order: int = 1) -> dict:
    """rp3's answer shape; `order` -1 lists the items and surfaces in reverse (the second, mirrored read)."""
    surf = {"type": "object", "properties": {"in_frame": {"type": "string", "enum": rp.VISIBLE},
                                             "any_mark": {"type": "string", "enum": ["yes", "no"]},
                                             "condition": {"type": "string", "enum": rp.CONDITIONS}},
            "required": ["in_frame", "any_mark", "condition"]}
    point = {"type": "array", "items": {"type": "number"}, "minItems": 2, "maxItems": 2}
    items, surfaces = list(rp.ITEMS)[::order], list(rp.SURFACES)[::order]
    return {"type": "object", "properties": {
        "walls_in_view": {"type": "string", "enum": WALLS},
        "view": {"type": "string", "enum": rp.VIEWS},
        "whole_ceiling_in_frame": {"type": "string", "enum": YNC},
        "whole_floor_in_frame": {"type": "string", "enum": YNC},
        "items": {"type": "object", "properties": {k: {"type": "array", "items": point, "maxItems": 16} for k in items},
                  "required": items},
        "surfaces": {"type": "object", "properties": {s: surf for s in surfaces}, "required": surfaces}},
        "required": ["walls_in_view", "view", "whole_ceiling_in_frame", "whole_floor_in_frame", "items", "surfaces"]}


def look_first_prompt(fmt: dict, order: int = 1) -> str:
    scale = "in pixels" if fmt["scale"] == "pixels" else "normalised to 0-1000"
    point = f"{'[x, y]' if fmt['order'] == 'xyxy' else '[y, x]'} {scale}"
    items = "; ".join(f"{k}: {v}" for k, v in list(rp.ITEMS.items())[::order])
    surfaces = "; ".join(f"{k}: {v}" for k, v in list(rp.SURFACES.items())[::order])
    return ("Look at this photo of a building interior and answer from what is visible only. Use cannot_tell only "
            "where the photo does not show the answer (out of the frame, too dark, blurred or too small); when you can "
            "see a thing clearly, decide.\n"
            "walls_in_view: how many different walls of the room can you see, even partly (0, 1, 2, 3, or 4)?\n"
            "view: whole_room = most of one room is in view (its walls meet the floor or the ceiling on at least two "
            "sides); part_of_room = one wall, a corner or part of a floor; close_up = one item or a small area fills the "
            "photo; other = not a room (outside, a document, a drawing); or cannot_tell.\n"
            "whole_ceiling_in_frame: is the room's entire ceiling inside the photo, edge to edge (yes, no, or "
            "cannot_tell)? whole_floor_in_frame: the same for the room's floor. Answer no when any part of it runs out "
            "of the frame.\n"
            f"items: for each kind of item, one point on each one you can see, as {point}; an empty list when there is "
            f"none. Never mark one twice. {items}.\n"
            "surfaces: take one surface at a time and answer in this order. in_frame: is any of this surface inside "
            "the photo (yes, partly, or no)? any_mark: is there a stain, discolouration, water mark, mould, bubbling "
            "or peeling paint, warping, swelling, sagging, a hole or missing material on the part in the photo? yes = you "
            "can see at least one; no = you see none (answer no when in_frame is no). condition: "
            f"{rp.RUBRIC}; none when any_mark is no; cannot_tell when in_frame is no. {surfaces}.{RUG}\n"
            "Describe nothing else.")


def norm(r: dict) -> dict:
    """An rp3 answer as grades: not in the frame -> cannot_tell; no mark -> none; a mark with grade none -> light."""
    r = r if isinstance(r, dict) else {}
    surfaces = r.get("surfaces") if isinstance(r.get("surfaces"), dict) else {}
    out = {}
    for s in rp.SURFACES:
        x = surfaces.get(s) if isinstance(surfaces.get(s), dict) else {}
        frame, mark = x.get("in_frame"), x.get("any_mark")
        cond = x.get("condition") if x.get("condition") in rp.CONDITIONS else "cannot_tell"
        if frame not in ("yes", "partly"):
            cond = "cannot_tell"
        elif mark == "no":
            cond = "none"
        elif mark == "cannot_tell":
            cond = "cannot_tell"
        elif cond == "none":
            cond = "light"  # a mark it can see is at least light
        out[s] = cond
    view = r.get("view") if r.get("view") in rp.VIEWS else "cannot_tell"
    return {"view": view, "surfaces": out}


def as_rp1(r: dict) -> dict:
    """An rp3 answer in room_photo's raw shape, for room_photo._one and merge (photo_probe.as_rp1)."""
    r = r if isinstance(r, dict) else {}
    n = norm(r)
    surfaces = r.get("surfaces") if isinstance(r.get("surfaces"), dict) else {}
    out = {}
    for s in rp.SURFACES:
        x = surfaces.get(s) if isinstance(surfaces.get(s), dict) else {}
        out[s] = {"visible": x.get("in_frame") if x.get("in_frame") in rp.VISIBLE else "no",
                  "condition": n["surfaces"][s], "damage_types": [], "affected_share": "cannot_tell", "boxes": []}
    return {"view": n["view"], "room_type": "cannot_tell", "items": r.get("items") or {}, "surfaces": out,
            "quality": {}}


def second_sha(model: str) -> str:
    """The rp3 prompt's fingerprint (photo_probe.rp3_sha)."""
    from app.vision.tasks.photo import box_format

    fmt = box_format(model)
    blob = json.dumps([rp.SYSTEM, look_first_prompt(fmt, 1), look_first_prompt(fmt, -1), look_first_schema(1),
                       look_first_schema(-1)], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def second_call(fmt: dict):
    """room_photo.read's `call` hook with rp3's prompt and schema: carpet first is the first read, ceiling first the
    mirrored second read."""
    from app.vision import providers

    def call(**kw):
        order = 1 if kw["schema"]["properties"]["surfaces"]["required"][0] == next(iter(rp.SURFACES)) else -1
        out, meta = providers.chat_json(model=kw["model"], system=kw["system"], prompt=look_first_prompt(fmt, order),
                                        schema=look_first_schema(order), images=kw["images"], task=kw["task"],
                                        num_predict=1100)
        return as_rp1(out), meta
    return call


def read_second(image: bytes, model: str, *, call=None) -> tuple[dict, dict]:
    """The second model's two reads of one photo, merged by room_photo.read. Returns (content, meta)."""
    from app.vision.tasks.photo import box_format

    content, meta = rp.read(image, model, call=call or second_call(box_format(model)))
    content.update(prompt_version=SECOND_PROMPT_VERSION)
    meta.update(prompt_version=SECOND_PROMPT_VERSION, prompt_sha=second_sha(model))
    return content, meta


# ---------------------------------------------------------------- "is the surface there?"
def there_prompt(surface: str) -> str:
    return (f"Is any {rp.SURFACES[surface]} inside this photo, even a small part of it? Answer yes or no."
            + (RUG_THERE if surface == "carpet" else ""))


def there(image: bytes, model: str, surfaces=None, *, probe=None) -> dict[str, float | None]:
    """{surface: p(yes)} to the existence question, read from the answer token's probability (the provider's probe), on
    the image as the reader sends it. None where the call failed. `probe`: tests pass a stub."""
    if probe is None:
        from app.vision.providers.ollama import provider

        probe = provider.probe
    img = rp.images(image)[0]
    out: dict[str, float | None] = {}
    for s in surfaces or rp.SURFACES:
        try:
            raw, _ = probe(model=model, prompt=there_prompt(s), options=["yes", "no"], images=[img], system=rp.SYSTEM,
                           task="room_photo")
            out[s] = float((raw.get("p") or {}).get("yes", 0.0)) if isinstance(raw, dict) and raw.get("p") else None
        except Exception:  # noqa: BLE001 - an unanswered question only means the grade cannot count as sure
            out[s] = None
    return out


# ---------------------------------------------------------------- the two models as one
def combine(a: dict, b: dict) -> dict:
    """Two models' merged reads of one photo as one (photo_probe.combine_reads): the narrower view, the heavier
    condition (so a surface is light-at-most only when both models say so), and a count only where each model's two
    reads agree and the two models agree with each other."""
    bi = {c["item"]: c for c in b["items"]}
    items = []
    for c in a["items"]:
        d = bi[c["item"]]
        agree = bool(c.get("reads_agree") and d.get("reads_agree") and c.get("count") == d.get("count"))
        items.append({"item": c["item"], "count": c["count"] if agree else None,
                      "reads": [c.get("count"), d.get("count")], "reads_agree": agree})
    bs = {s["surface"]: s for s in b["surfaces"]}
    surfaces = []
    for s in a["surfaces"]:
        t = bs[s["surface"]]
        vis = (s["visible"] if s["visible"] == t["visible"] else
               "partly" if "no" not in (s["visible"], t["visible"]) else "no")
        surfaces.append({"surface": s["surface"], "visible": vis, "condition": rp._condition(s["condition"], t["condition"])})
    return {"view": rp._view(a["view"], b["view"]), "items": items, "surfaces": surfaces}


def sure(surface: dict, bar: float | None = None) -> bool:
    """A light-at-most grade that counts: the surface is in view and both models are at least `bar` sure it is in the
    photo (fresh2's strict check: both p(yes) >= 0.9 on the surfaces both models see)."""
    bar = settings.room_photo_there if bar is None else bar
    ps = (surface.get("there") or {}).get("p") or []
    return (surface.get("visible") in ("yes", "partly") and len(ps) == 2
            and all(p is not None and p >= bar for p in ps))


def pair_content(a: dict, b: dict, ta: dict, tb: dict, *, bar: float | None = None) -> dict:
    """The stored read: the combined view, items and surfaces (with the reader's boxes, and each surface's existence
    answers and whether a light-at-most grade counts), plus both models' own reads."""
    bar = settings.room_photo_there if bar is None else bar
    c = combine(a, b)
    boxes = {s["surface"]: s for s in a["surfaces"]}
    surfaces = []
    for s in c["surfaces"]:
        own = boxes.get(s["surface"]) or {}
        x = {**s, "damage_types": own.get("damage_types") or [], "affected_share": own.get("affected_share"),
             "boxes": own.get("boxes") or [], "there": {"p": [ta.get(s["surface"]), tb.get(s["surface"])], "bar": bar}}
        x["there"]["sure"] = sure(x, bar)
        surfaces.append(x)
    return {"version": VERSION, "prompt_version": f"{a.get('prompt_version')}+{SECOND_PROMPT_VERSION}",
            "view": c["view"], "view_reads": [a.get("view"), b.get("view")], "room_type": a.get("room_type"),
            "items": c["items"], "surfaces": surfaces, "cannot_judge": a.get("cannot_judge") or [],
            "quality": a.get("quality") or {}, "reads": {"reader": a, "second": b}}


def pair_sha(reader: str, second: str, bar: float | None = None) -> str:
    """One fingerprint for the pair: both prompts, the existence question and the bar."""
    bar = settings.room_photo_there if bar is None else bar
    blob = json.dumps([rp.prompt_sha(reader), second_sha(second), [there_prompt(s) for s in rp.SURFACES], bar, VERSION])
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def pair_name(reader: str, second: str) -> str:
    return f"{reader}+{second}"


def read(image: bytes, reader: str, second: str, *, call=None, probe=None) -> tuple[dict, dict]:
    """One photo end to end (tests; the job batches by model instead, photo_room.read_missing)."""
    a, ma = rp.read(image, reader, call=call)
    ta = there(image, reader, probe=probe)
    b, mb = read_second(image, second, call=call)
    tb = there(image, second, probe=probe)
    return pair_content(a, b, ta, tb), pair_meta(reader, second, ma, mb)


def pair_meta(reader: str, second: str, ma: dict, mb: dict) -> dict:
    return {"model": pair_name(reader, second), "server": ma.get("server"), "seed": ma.get("seed"),
            "prompt_version": f"{ma.get('prompt_version')}+{SECOND_PROMPT_VERSION}", "prompt_sha": pair_sha(reader, second),
            "models": {"reader": ma, "second": mb},
            "latency_s": round(float(ma.get("latency_s") or 0) + float(mb.get("latency_s") or 0), 2)}
