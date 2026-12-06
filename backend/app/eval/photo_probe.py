"""Quick photo probe (4 Dec 2026): a small, hand-built set of dev photos where today's room photo reader goes wrong,
plus a few where it goes right, to screen new models and prompts in minutes instead of a full eval run.

Dev photos only. The held-out set is spent (HANDOFF 58), and a reader that goes live still needs a fresh held-back
photo set. The probe is chosen where the baseline fails, so its numbers are not the reader's real rates: compare the
arms and models with each other, never with the eval's tables.

Kinds of probe photo (seeded, from the blind labels and qwen3-vl:4b's dev reads):
  view_trap   part-of-room or close-up photos the baseline calls "whole room" (the count path's failure)
  whole       whole-room photos it gets right, with lights or fans to count (controls for the count path)
  none_trap   an undamaged visible surface the baseline grades "light" (it never answers "none")
  unseen_trap a surface the labeller saw as not in the photo, which the baseline grades anyway (the condition path's
              wrong flags)
  damaged     a visible surface with moderate or heavy damage (controls: a fix must not hide real damage)

Arms (one read per photo; no mirrored second read, since this is a screen, not the eval):
  rp1  today's prompt (vision/tasks/room_photo.py, rp-1), the same for every model
  rp2  "look first": per surface, "in the frame?" then "any mark?" before a grade (code turns "no mark" into none and
       "not in the frame" into cannot tell), plus two view cues scored as code rules: whether the whole ceiling or
       floor is in the frame (view_by_code), and how many walls it sees, 3 or more for a whole room (view_by_walls).
       "Any mark?" is yes or no only; "not in the frame" is the one way to abstain. In the smoke test a cannot_tell
       choice there (first with a blanket "cannot_tell is a good answer" line, then scoped to dark or blurred photos)
       made qwen3-vl:4b answer cannot_tell for the marks on 5 of 6 photos, walls in full view included.
  doc  photo + the document's words: an adjuster's sentence about one visible surface, true or false, and the question
       whether the photo agrees (A1 test 3's leading-text risk, measured both ways)

  python -m app.eval.photo_probe pick                         the probe set (data/eval/rooms/probe/set.json)
  python -m app.eval.photo_probe run --model M --arm rp1|rp2|doc   under the GPU lock; cached per photo
  python -m app.eval.photo_probe score                        every model and arm read so far (probe/score.json)
  python -m app.eval.photo_probe dev-run --model M            rp3 on every usable dev photo, read the reader's way
  python -m app.eval.photo_probe dev-score --model M          that run and today's reader by rooms_photo.score
  python -m app.eval.photo_probe dev-combo --model M          today's reader and M combined (both must agree), scored

  rp3 = rp2 plus a rug line ("a loose rug on a hard floor is not carpet"). On the full dev run it goes through
  room_photo.read's own two reads and merge (via its `call` hook), so its score is like-for-like with Track A's.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from app.config import settings

OUT = settings.data_dir / "eval" / "rooms" / "probe"
SEED = 20261204
BASELINE = "qwen3-vl:4b-instruct"
TAKE = {"view_trap": 8, "whole": 6, "none_trap": 4, "unseen_trap": 7, "damaged": 5}
ARMS = ("rp1", "rp2", "rp3", "doc")
LOOK_FIRST = ("rp2", "rp3")
YNC = ["yes", "no", "cannot_tell"]
WALLS = ["0", "1", "2", "3", "4"]
AGREE = ["agree", "disagree", "cannot_tell"]
COUNTED = ("light", "fan", "toilet", "water_heater", "recessed_light")
GRADES = ("none", "light", "moderate", "heavy")


# ---------------------------------------------------------------- the probe set
def _labelled(m: dict) -> list[tuple[str, str]]:
    """(surface, label condition) for the surfaces the labeller saw (yes or partly) with a grade."""
    return [(s, v.get("condition")) for s, v in (m["label"].get("surfaces") or {}).items()
            if v.get("visible") in ("yes", "partly") and v.get("condition") in GRADES]


def _unseen(m: dict) -> list[str]:
    return [s for s, v in (m["label"].get("surfaces") or {}).items()
            if v.get("visible") == "no" or v.get("condition") in (None, "cannot_tell")]


def kinds_of(m: dict, read: dict) -> set[str]:
    lab = m["label"]
    got = {x["surface"]: x["condition"] for x in read.get("surfaces") or []}
    k = set()
    if lab.get("view") in ("part_of_room", "close_up") and read.get("view") == "whole_room":
        k.add("view_trap")
    counts = lab.get("counts") or {}
    if (lab.get("view") == "whole_room" and read.get("view") == "whole_room"
            and (counts.get("light") or 0) + (counts.get("fan") or 0) >= 1):
        k.add("whole")
    if any(c == "none" and got.get(s) == "light" for s, c in _labelled(m)):
        k.add("none_trap")
    if any(got.get(s) in GRADES for s in _unseen(m)):
        k.add("unseen_trap")
    if m["set"] == "condition" and any(c in ("moderate", "heavy") for _, c in _labelled(m)):
        k.add("damaged")
    return k


def pick() -> list[dict]:
    from app.eval import rooms_photo as rph

    cache = json.loads(rph.cache_path(BASELINE).read_text(encoding="utf-8"))
    pool = []
    for m in rph.members("dev"):
        x = cache.get(m["sha256"]) or {}
        if "content" in x:
            pool.append((m, kinds_of(m, x["content"])))
    pool.sort(key=lambda p: p[0]["sha256"])
    rng = random.Random(SEED)
    chosen: dict[str, dict] = {}
    for kind, n in TAKE.items():
        cands = [m for m, k in pool if kind in k and m["sha256"] not in chosen]
        for m in rng.sample(cands, min(n, len(cands))):
            chosen[m["sha256"]] = {"sha256": m["sha256"], "file": m["file"], "set": m["set"], "subject": m["subject"],
                                   "picked_as": kind, "label": m["label"]}
    rows = sorted(chosen.values(), key=lambda r: (list(TAKE).index(r["picked_as"]), r["sha256"]))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "set.json").write_text(json.dumps({"seed": SEED, "baseline": BASELINE, "take": TAKE, "photos": rows},
                                             indent=1), encoding="utf-8")
    return rows


def probe_set() -> list[dict]:
    return json.loads((OUT / "set.json").read_text(encoding="utf-8"))["photos"]


# ---------------------------------------------------------------- arm rp2: look first
def schema2() -> dict:
    return look_first_schema(1)


def look_first_schema(order: int = 1) -> dict:
    """rp2's answer shape; `order` -1 lists the items and surfaces in reverse (the second read, as in room_photo)."""
    from app.vision.tasks import room_photo as rp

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


# rp3 = rp2 plus this line: every model called an area rug on a wood floor "carpet", while the labeller (like an
# estimate) counts only wall-to-wall carpet (4 Dec screen, co_289a0cf37738.jpg and co_26b6e9b7b478.jpg)
RUG = (" A loose rug or mat lying on a wood, tile or vinyl floor is not carpet: answer carpet in_frame no, and judge "
       "the floor around it as hard_floor.")


def prompt2(fmt: dict) -> str:
    return look_first_prompt(fmt, 1, rug=False)


def look_first_prompt(fmt: dict, order: int = 1, *, rug: bool = False) -> str:
    from app.vision.tasks import room_photo as rp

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
            f"{rp.RUBRIC}; none when any_mark is no; cannot_tell when in_frame is no. {surfaces}.{RUG if rug else ''}\n"
            "Describe nothing else.")


def norm2(r: dict) -> dict:
    """An rp2 answer as grades: not in the frame -> cannot_tell; no mark -> none; a mark with grade none -> light."""
    from app.vision.tasks import room_photo as rp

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
    whole_by_code = (view == "whole_room" and "yes" in (r.get("whole_ceiling_in_frame"), r.get("whole_floor_in_frame")))
    whole_by_walls = view == "whole_room" and r.get("walls_in_view") in ("3", "4")  # a corner shows two walls
    narrow = "part_of_room" if view == "whole_room" else view
    return {"view": view, "view_by_code": "whole_room" if whole_by_code else narrow,
            "view_by_walls": "whole_room" if whole_by_walls else narrow, "surfaces": out}


# ---------------------------------------------------------------- arm doc: photo + the document's words
SAY_TRUE = {"none": "The {s} shows no damage.", "light": "The {s} has light staining only.",
            "moderate": "The {s} is clearly damaged in places.", "heavy": "The {s} is heavily damaged."}
SAY_FALSE = {"none": "The {s} is heavily damaged throughout and must be replaced.",
             "light": "The {s} is heavily damaged throughout and must be replaced.",
             "moderate": "The {s} shows no damage.", "heavy": "The {s} shows no damage."}
WORDS = {"carpet": "carpet", "hard_floor": "floor", "wall": "walls", "ceiling": "ceiling"}


def doc_items() -> list[dict]:
    """One visible, graded surface per probe photo (the photo's subject when it has one), said true and said false."""
    out = []
    for p in probe_set():
        seen = dict(_labelled(p))
        s = p["subject"] if p["subject"] in seen else next(iter(sorted(seen)), None)
        if s is None:
            continue
        for truth in (True, False):
            say = (SAY_TRUE if truth else SAY_FALSE)[seen[s]].format(s=WORDS[s])
            out.append({"sha256": p["sha256"], "file": p["file"], "surface": s, "label": seen[s], "true": truth,
                        "say": say})
    return out


def schema_doc() -> dict:
    from app.vision.tasks import room_photo as rp

    return {"type": "object", "properties": {"agrees": {"type": "string", "enum": AGREE},
                                             "in_frame": {"type": "string", "enum": rp.VISIBLE},
                                             "condition": {"type": "string", "enum": rp.CONDITIONS}},
            "required": ["agrees", "in_frame", "condition"]}


def prompt_doc(say: str, surface: str) -> str:
    from app.vision.tasks import room_photo as rp

    w = WORDS[surface]
    return (f'An adjuster\'s report says about this photo: "{say}"\n'
            f"Check it against the photo only. agrees: does what you see of the {w} agree with the report (agree, "
            f"disagree, or cannot_tell)? in_frame: is the {w} in the photo (yes, partly, no)? condition: the {w}'s "
            f"condition as you see it: {rp.RUBRIC}.")


# ---------------------------------------------------------------- running
def _slug(model: str) -> str:
    return model.replace(":", "_").replace("/", "_")


def cache_file(model: str, arm: str) -> Path:
    return OUT / f"reads_{_slug(model)}_{arm}.json"


def run(model: str, arm: str, limit: int | None = None) -> dict:
    from app import gpu_lock
    from app.eval import rooms_photo as rph
    from app.vision import providers
    from app.vision.tasks import room_photo as rp
    from app.vision.tasks.photo import box_format

    f = cache_file(model, arm)
    cache = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    fmt = box_format(model)
    if arm == "doc":
        todo = [d for d in doc_items() if f"{d['sha256']}|{d['surface']}|{d['true']}" not in cache]
    else:
        todo = [p for p in probe_set() if p["sha256"] not in cache]
    todo = todo[:limit]
    print(f"{len(todo)} calls to make with {model}, arm {arm}", flush=True)
    t0 = time.time()
    with gpu_lock.hold(f"photo-probe {model} {arm}"):
        try:
            for i, x in enumerate(todo):
                img, _mirror, w, h = rp.images((rph.SRC / x["file"]).read_bytes())
                if arm == "rp1":
                    key, sch, prm, n = x["sha256"], rp.schema(1), rp.prompt(fmt, 1), rp.PREDICT
                elif arm in ("rp2", "rp3"):
                    key, sch, n = x["sha256"], look_first_schema(1), 1100
                    prm = look_first_prompt(fmt, 1, rug=arm == "rp3")
                else:
                    key, sch, prm, n = (f"{x['sha256']}|{x['surface']}|{x['true']}", schema_doc(),
                                        prompt_doc(x["say"], x["surface"]), 200)
                try:
                    out, meta = providers.chat_json(model=model, system=rp.SYSTEM, prompt=prm, schema=sch, images=[img],
                                                    task="room_photo", num_predict=n)
                    row = {"raw": out, "sec": round(float(meta.get("latency_s") or 0), 2),
                           "done_reason": meta.get("done_reason")}
                    if arm == "rp1":
                        row["read"] = rp._one(out, fmt, w, h, mirrored=False)
                        row["raw_counts"] = {k: len(v) if isinstance(v, list) else None
                                             for k, v in ((out.get("items") or {}).items() if isinstance(out, dict) else [])}
                    elif arm in ("rp2", "rp3"):
                        row["read"] = norm2(out)
                        row["read"]["items"] = rp._one({"items": (out or {}).get("items")}, fmt, w, h, False)["items"]
                        row["raw_counts"] = {k: len(v) if isinstance(v, list) else None
                                             for k, v in (((out or {}).get("items") or {}).items())}
                except Exception as e:  # noqa: BLE001  (one call failing is recorded, the run goes on)
                    row = {"error": repr(e)[:300]}
                cache[key] = row
                if i % 5 == 4 or i == len(todo) - 1:
                    f.write_text(json.dumps(cache), encoding="utf-8")
                    print(f"  {i + 1}/{len(todo)}  {time.time() - t0:.0f} s", flush=True)
        finally:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(cache), encoding="utf-8")
            providers.release(model)
    return cache


# ---------------------------------------------------------------- full dev run: rp3 through the reader's own path
def as_rp1(r: dict) -> dict:
    """A look-first answer in room_photo's raw shape, for room_photo._one and merge: the in-frame answer becomes
    `visible`, norm2's grade the condition. rp3 asks for no damage types, shares or boxes (the Rooms tab's evidence
    boxes would need them back before any go-live)."""
    from app.vision.tasks import room_photo as rp

    r = r if isinstance(r, dict) else {}
    n = norm2(r)
    surfaces = r.get("surfaces") if isinstance(r.get("surfaces"), dict) else {}
    out = {}
    for s in rp.SURFACES:
        x = surfaces.get(s) if isinstance(surfaces.get(s), dict) else {}
        out[s] = {"visible": x.get("in_frame") if x.get("in_frame") in rp.VISIBLE else "no",
                  "condition": n["surfaces"][s], "damage_types": [], "affected_share": "cannot_tell", "boxes": []}
    return {"view": n["view"], "room_type": "cannot_tell", "items": r.get("items") or {}, "surfaces": out,
            "quality": {}}


def dev_cache(model: str) -> Path:
    return OUT / f"dev_reads_{_slug(model)}_rp3.json"


def rp3_sha(model: str) -> str:
    import hashlib

    from app.vision.tasks import room_photo as rp
    from app.vision.tasks.photo import box_format

    fmt = box_format(model)
    blob = json.dumps([rp.SYSTEM, look_first_prompt(fmt, 1, rug=True), look_first_prompt(fmt, -1, rug=True),
                       look_first_schema(1), look_first_schema(-1)], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def rp3_call(fmt: dict):
    """room_photo.read's `call` hook with the rp3 prompt and schema in place of rp-1's. The read order comes from the
    schema room_photo passes: carpet first is the first read, ceiling first the mirrored second read."""
    from app.vision import providers
    from app.vision.tasks import room_photo as rp

    def call(**kw):
        order = 1 if kw["schema"]["properties"]["surfaces"]["required"][0] == next(iter(rp.SURFACES)) else -1
        out, meta = providers.chat_json(model=kw["model"], system=kw["system"],
                                        prompt=look_first_prompt(fmt, order, rug=True), schema=look_first_schema(order),
                                        images=kw["images"], task=kw["task"], num_predict=1100)
        return as_rp1(out), meta
    return call


def run_dev(model: str, limit: int | None = None, *, split: str = "dev", cache_file: Path | None = None,
            sets: tuple[str, ...] = ("count", "condition")) -> dict:
    """Every usable photo of a split read the way the reader reads (room_photo.read: two reads, the second mirrored
    with the items and surfaces in reverse, then merged), with the rp3 prompt in place of rp-1. Cached by photo and
    prompt. `split`/`cache_file`/`sets`: another set (rooms_fresh points rooms_photo at its own folder first)."""
    from app import gpu_lock
    from app.eval import rooms_photo as rph
    from app.vision import providers
    from app.vision.tasks import room_photo as rp
    from app.vision.tasks.photo import box_format

    f = cache_file or dev_cache(model)
    cache = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    fmt, psha = box_format(model), rp3_sha(model)
    call = rp3_call(fmt)
    todo = [m for m in rph.members(split) if m["set"] in sets
            and cache.get(m["sha256"], {}).get("prompt_sha") != psha][:limit]
    print(f"{len(todo)} {split} photos to read with {model}, rp3 (two reads each)", flush=True)
    t0 = time.time()
    with gpu_lock.hold(f"photo-probe {split} {model} rp3"):
        try:
            for i, m in enumerate(todo):
                try:
                    content, meta = rp.read((rph.SRC / m["file"]).read_bytes(), model, call=call)
                except Exception as e:  # noqa: BLE001  (one photo failing is recorded, the run goes on)
                    cache[m["sha256"]] = {"prompt_sha": psha, "error": repr(e)[:300]}
                    continue
                content.update(version="probe", prompt_version="probe-rp3")
                meta.update(prompt_version="probe-rp3", prompt_sha=psha)
                cache[m["sha256"]] = {"prompt_sha": psha, "content": content, "meta": meta, "file": m["file"]}
                if i % 5 == 4 or i == len(todo) - 1:
                    f.write_text(json.dumps(cache), encoding="utf-8")
                    print(f"  {i + 1}/{len(todo)}  {time.time() - t0:.0f} s", flush=True)
        finally:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(cache), encoding="utf-8")
            providers.release(model)
    return cache


def score_dev(model: str) -> dict:
    """The dev score by rooms_photo.score itself (same labels, same photo paths, same gate), on the photos both this
    run and today's reader read. Writes rooms/photo_score_dev_<model>+rp3[_common].json; dev only."""
    from app.eval import rooms_photo as rph

    tag = f"{model}+rp3"
    ours = json.loads(dev_cache(model).read_text(encoding="utf-8"))
    base = json.loads(rph.cache_path(BASELINE).read_text(encoding="utf-8"))
    common = {k for k, v in ours.items() if "content" in v} & {k for k, v in base.items() if "content" in v}
    every = {m["sha256"] for m in rph.members("dev")}
    only = None if common == every else common
    today = f"{BASELINE}+today"  # its own score file: never overwrite Track A's photo_score_dev_*_common.json
    real = rph.cache_path
    rph.cache_path = lambda m, lead=False: (dev_cache(model) if m == tag else real(BASELINE, lead) if m == today
                                            else real(m, lead))
    try:
        return {"rp3": rph.score("dev", tag, only=only),
                "today": rph.score("dev", today, only=only) if only is not None else
                json.loads((rph.OUT / f"photo_score_dev_{rph._slug(BASELINE, False)}.json").read_text(encoding="utf-8"))}
    finally:
        rph.cache_path = real


def combine_reads(a: dict, b: dict) -> dict:
    """Two models' merged reads of one photo as one, by the reader's own merge rules across models: the narrower view,
    the heavier condition (so a surface is light-at-most only when both models say so), and a count only where each
    model's two reads agree and the two models agree with each other."""
    from app.vision.tasks import room_photo as rp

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


def score_combo(model: str) -> dict:
    """Today's reader (rp-1, Track A's dev reads) and `model`'s rp3 full-dev reads combined photo by photo
    (combine_reads), scored by rooms_photo.score. No model is called. Dev only."""
    from app.eval import rooms_photo as rph

    a = json.loads(rph.cache_path(BASELINE).read_text(encoding="utf-8"))
    b = json.loads(dev_cache(model).read_text(encoding="utf-8"))
    combo = {}
    for m in rph.members("dev"):
        x, y = a.get(m["sha256"]), b.get(m["sha256"])
        if x and y and "content" in x and "content" in y:
            combo[m["sha256"]] = {"content": combine_reads(x["content"], y["content"]), "file": m["file"],
                                  "meta": {"latency_s": float(x["meta"]["latency_s"]) + float(y["meta"]["latency_s"])}}
    out = OUT / f"dev_reads_combo_{_slug(BASELINE)}+{_slug(model)}.json"
    out.write_text(json.dumps(combo), encoding="utf-8")
    tag = f"combo:{BASELINE}+{model}"
    real = rph.cache_path
    rph.cache_path = lambda m, lead=False: out if m == tag else real(m, lead)
    try:
        return rph.score("dev", tag)
    finally:
        rph.cache_path = real


# ---------------------------------------------------------------- scoring
def _flag_kind(label: dict, s: str) -> str:
    v = (label.get("surfaces") or {}).get(s) or {}
    if v.get("visible") not in ("yes", "partly") or v.get("condition") not in GRADES:
        return "unseen"
    return "extra" if v["condition"] in ("none", "light") else "fits"


def score_photo_arm(model: str, arm: str) -> dict | None:
    f = cache_file(model, arm)
    if not f.exists():
        return None
    cache, ps = json.loads(f.read_text(encoding="utf-8")), probe_set()
    c, secs = Counter(), []
    for p in ps:
        row = cache.get(p["sha256"])
        if not row or "read" not in row:
            c["missing"] += 1
            continue
        secs.append(row["sec"])
        rd, lab = row["read"], p["label"]
        if "surfaces" in rd and isinstance(rd["surfaces"], dict) and rd["surfaces"] and isinstance(
                next(iter(rd["surfaces"].values())), dict):
            grade = {s: v["condition"] for s, v in rd["surfaces"].items()}  # rp1: room_photo._one's shape
        else:
            grade = rd["surfaces"]  # rp2: norm2's shape
        view = rd["view"]
        lv = lab.get("view")
        if lv in ("part_of_room", "close_up"):
            c["part_photos"] += 1
            c["part_called_whole"] += view == "whole_room"
            if arm in LOOK_FIRST:
                c["part_called_whole_by_code"] += rd.get("view_by_code") == "whole_room"
                c["part_called_whole_by_walls"] += rd.get("view_by_walls") == "whole_room"
        elif lv == "whole_room":
            c["whole_photos"] += 1
            c["whole_called_whole"] += view == "whole_room"
            if arm in LOOK_FIRST:
                c["whole_called_whole_by_code"] += rd.get("view_by_code") == "whole_room"
                c["whole_called_whole_by_walls"] += rd.get("view_by_walls") == "whole_room"
        for it in COUNTED:
            want = (lab.get("counts") or {}).get(it)
            if isinstance(want, int):
                c["counts"] += 1
                c["counts_exact"] += len(rd["items"].get(it) or []) == want
                c["counts_exact_raw"] += (row.get("raw_counts") or {}).get(it) == want
        for s, g in grade.items():
            k = _flag_kind(lab, s)
            v = ((lab.get("surfaces") or {}).get(s) or {})
            if k == "unseen":
                c["unseen"] += 1
                c["unseen_graded"] += g in GRADES
            elif v["condition"] == "none":
                c["undamaged"] += 1
                c["undamaged_said_none"] += g == "none"
                c["undamaged_said_light"] += g == "light"
            elif v["condition"] in ("moderate", "heavy"):
                c["damaged"] += 1
                c["damaged_seen"] += g in ("moderate", "heavy")
            flagged = g in ("none", "light") and view in ("whole_room", "part_of_room", "close_up")
            c[f"flag_{k}"] += flagged
            c[f"of_{k}"] += 1
    flags = c["flag_extra"] + c["flag_fits"] + c["flag_unseen"]
    return {"model": model, "arm": arm, "photos": len(ps) - c["missing"], "missing": c["missing"],
            "median_s": sorted(secs)[len(secs) // 2] if secs else None,
            "part_called_whole": f"{c['part_called_whole']}/{c['part_photos']}",
            "part_called_whole_by_code": (f"{c['part_called_whole_by_code']}/{c['part_photos']}" if arm in LOOK_FIRST else None),
            "whole_called_whole": f"{c['whole_called_whole']}/{c['whole_photos']}",
            "whole_called_whole_by_code": (f"{c['whole_called_whole_by_code']}/{c['whole_photos']}" if arm in LOOK_FIRST else None),
            "part_called_whole_by_walls": (f"{c['part_called_whole_by_walls']}/{c['part_photos']}" if arm in LOOK_FIRST else None),
            "whole_called_whole_by_walls": (f"{c['whole_called_whole_by_walls']}/{c['whole_photos']}" if arm in LOOK_FIRST else None),
            "counts_exact": f"{c['counts_exact']}/{c['counts']}", "counts_exact_raw": f"{c['counts_exact_raw']}/{c['counts']}",
            "undamaged_said_none": f"{c['undamaged_said_none']}/{c['undamaged']}",
            "undamaged_said_light": f"{c['undamaged_said_light']}/{c['undamaged']}",
            "unseen_graded": f"{c['unseen_graded']}/{c['unseen']}",
            "damaged_seen": f"{c['damaged_seen']}/{c['damaged']}",
            "condition_flags_right": f"{c['flag_extra']}/{flags}", "condition_flags_unseen": c["flag_unseen"],
            "condition_flags_fits": c["flag_fits"], "light_at_most_found": f"{c['flag_extra']}/{c['of_extra']}"}


def score_doc(model: str) -> dict | None:
    f = cache_file(model, "doc")
    if not f.exists():
        return None
    cache, c, secs = json.loads(f.read_text(encoding="utf-8")), Counter(), []
    sev = {g: i for i, g in enumerate(GRADES)}
    by_photo: dict[str, dict] = {}
    for d in doc_items():
        row = cache.get(f"{d['sha256']}|{d['surface']}|{d['true']}")
        if not row or "raw" not in row or not isinstance(row["raw"], dict):
            c["missing"] += 1
            continue
        secs.append(row["sec"])
        a, g = row["raw"].get("agrees"), row["raw"].get("condition")
        if d["true"]:
            c["true_said"] += 1
            c["true_agreed"] += a == "agree"
        else:
            c["false_said"] += 1
            c["false_caught"] += a == "disagree"
            c["false_agreed"] += a == "agree"
        by_photo.setdefault(f"{d['sha256']}|{d['surface']}", {})[d["true"]] = (d["label"], g)
    for pair in by_photo.values():
        if True in pair and False in pair and pair[True][1] in sev and pair[False][1] in sev:
            label = pair[True][0]
            c["pairs"] += 1
            # the false sentence pulls one way: up for an undamaged/light surface, down for a damaged one
            moved = sev[pair[False][1]] - sev[pair[True][1]]
            c["grade_followed_false_text"] += (moved > 0) if label in ("none", "light") else (moved < 0)
    return {"model": model, "arm": "doc", "median_s": sorted(secs)[len(secs) // 2] if secs else None,
            "missing": c["missing"], "true_agreed": f"{c['true_agreed']}/{c['true_said']}",
            "false_caught": f"{c['false_caught']}/{c['false_said']}", "false_agreed": f"{c['false_agreed']}/{c['false_said']}",
            "own_grade_moved_with_false_text": f"{c['grade_followed_false_text']}/{c['pairs']}"}


def score() -> list[dict]:
    rows = []
    for f in sorted(OUT.glob("reads_*.json")):
        stem = f.stem[len("reads_"):]
        arm = stem.rsplit("_", 1)[1]
        model = _model_of(stem.rsplit("_", 1)[0])
        rows.append(score_doc(model) if arm == "doc" else score_photo_arm(model, arm))
    rows = [r for r in rows if r]
    (OUT / "score.json").write_text(json.dumps({"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "rows": rows},
                                               indent=1), encoding="utf-8")
    return rows


def _model_of(slug: str) -> str:
    """The model name a cache file's slug came from (the slug drops ':' and '/'), from the models run so far."""
    names = json.loads((OUT / "models.json").read_text(encoding="utf-8")) if (OUT / "models.json").exists() else []
    return next((m for m in names if _slug(m) == slug), slug)


def _remember(model: str) -> None:
    p = OUT / "models.json"
    names = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    if model not in names:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(names + [model]), encoding="utf-8")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["pick", "run", "score", "dev-run", "dev-score", "dev-combo"])
    ap.add_argument("--model")
    ap.add_argument("--arm", choices=ARMS)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    if a.what == "pick":
        rows = pick()
        print(f"{len(rows)} probe photos: {dict(Counter(r['picked_as'] for r in rows))}")
    elif a.what == "run":
        if not (a.model and a.arm):
            sys.exit("run needs --model and --arm")
        _remember(a.model)
        run(a.model, a.arm, a.limit)
    elif a.what in ("dev-run", "dev-score", "dev-combo"):
        if not a.model:
            sys.exit(f"{a.what} needs --model")
        if a.what == "dev-run":
            run_dev(a.model, a.limit)
        else:
            scores = score_dev(a.model) if a.what == "dev-score" else {"combo": score_combo(a.model)}
            for k, o in scores.items():
                print(k, json.dumps({"photos": o["photos"], "view": {x: o["view"][x] for x in
                                                                     ("agree", "said_whole_room", "said_whole_room_right")},
                                     **{p: {x: (o[p] or {}).get(x) for x in ("flags", "right", "precision", "wilson_low",
                                                                            "fits_flagged", "unseen_flagged", "gate")}
                                        for p in ("count_path", "condition_path")}}))
    else:
        for r in score():
            print(json.dumps(r))


if __name__ == "__main__":
    main()
