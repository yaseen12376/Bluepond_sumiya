"""rooms-v1 photo reads, kept apart by source (plan A3 part 1, 2 Dec 2026).

Each estimate photo and each adjuster-report photo is read on its own (vision/tasks/room_photo.py: the image only,
never the documents' words) and stored as one `room_photo` ai_outputs row, with its source (the photo's box on its
parent page) and the room the documents give it, in this order: its caption, a damage-inventory row or report sentence
citing its number, the estimate heading above it, else none. The model's own room guess only raises a conflict, and a
conflicting photo is left out of the checks. Copies of a photo (the same file, or evidence.same_picture) reuse the
first read.

ROOM_PHOTO=shadow: the reads show on their room's card as notes ("the photo seems to show ..."), never as a flag. The
photo paths' decisions (count_verdict, condition_of) are pure functions that the evaluation scores (eval/rooms_photo.py);
they hold back or raise flags only once their held-out gate passes and the user says so (ROOM_PHOTO=on, plan part 8).
"""
from __future__ import annotations

import logging
import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id
from app.models import INACTIVE, AIOutput, Claim, Document, Job
from app.services import jobs
from app.services.rooms import align
from app.vision import providers
from app.vision.tasks import room_photo as rp

log = logging.getLogger("rooms.photos")
OUTPUT = JOB = "room_photo"
MODES = ("off", "shadow", "on")
PARENT_TYPE = {"estimate": "estimate", "report": "adjuster_report"}
PHOTO_NO = re.compile(r"^\s*(?:photo(?:graph)?|pic(?:ture)?|image|img|fig(?:ure)?)\.?\s*(?:#|no\.?)?\s*(\d{1,3})\b", re.I)
CITES = re.compile(r"\bphotos?\s*(?:#|no\.?)?\s*(\d{1,3})(?:\s*(?:,|and|&|-|to)\s*(\d{1,3}))*", re.I)
# the kind of room a name's words say, in the photo reader's terms (room_photo.ROOM_TYPES)
TYPE_WORDS = {
    "kitchen": {"kitchen", "kitchenette", "pantry"},
    "bathroom": {"bathroom", "restroom", "powder", "lavatory", "washroom", "ensuite", "toilet"},
    "bedroom": {"bedroom", "nursery", "guest"},
    "living_area": {"living", "family", "great", "den", "sitting", "tv", "media", "rec", "recreation", "bonus", "game",
                    "play", "lounge"},
    "dining": {"dining", "breakfast", "nook"},
    "laundry_utility": {"laundry", "utility", "mechanical", "furnace", "boiler", "mud", "mudroom"},
    "hallway_entry": {"hallway", "corridor", "foyer", "entry", "entrance", "vestibule", "landing", "stair", "stairway"},
    "basement": {"basement", "cellar"},
    "garage": {"garage"},
    "office": {"office", "study", "library"},
    "closet": {"closet", "wic", "wardrobe"},
}
# room kinds a photo shows unmistakably: only two of these that differ make a conflict (a "Kitchen" caption on a photo
# of a bathroom); the open-plan and in-between kinds never do
DISTINCT = frozenset({"kitchen", "bathroom", "bedroom", "laundry_utility", "garage", "exterior"})
COMPATIBLE = {frozenset({"garage", "laundry_utility"})}  # water heaters and washers stand in both
# a check's item -> the surface the photo reader grades
SURFACE_OF = {"carpet": "carpet", "wall": "wall", "ceiling": "ceiling", "floor": "hard_floor", "wood_floor": "hard_floor",
              "vinyl_floor": "hard_floor", "laminate_floor": "hard_floor", "floor_tile": "hard_floor",
              "hard_floor": "hard_floor"}
ITEM_WORDS = {"light": ("light fixture", "light fixtures"), "recessed_light": ("recessed light", "recessed lights"),
              "fan": ("ceiling fan", "ceiling fans"), "water_heater": ("water heater", "water heaters"),
              "toilet": ("toilet", "toilets")}
SURFACE_WORDS = {"carpet": "Carpet", "hard_floor": "Floor", "wall": "Walls", "ceiling": "Ceiling"}
CONDITION_WORDS = {"none": "no visible damage", "light": "light marks", "moderate": "clear damage on part of it",
                   "heavy": "heavy damage"}
VIEW_WORDS = {"whole_room": "most of the room", "part_of_room": "part of the room", "close_up": "a close-up",
              "other": "not a room view", "cannot_tell": "an unclear view"}


def mode() -> str:
    m = (settings.room_photo or "off").strip().lower()
    return m if settings.rooms and m in MODES else "off"


# ---------------------------------------------------------------- the photos and their rooms
def photo_number(caption: str | None) -> int | None:
    m = PHOTO_NO.match(caption or "")
    return int(m.group(1)) if m else None


def _cited(text: str | None) -> set[int]:
    out: set[int] = set()
    for m in CITES.finditer(text or ""):
        out |= {int(n) for n in re.findall(r"\d{1,3}", m.group(0))}
    return out


def room_type(name: align.RoomName | None) -> str | None:
    """The kind of room a printed name says, or None when its words say none (or two kinds)."""
    if name is None:
        return None
    words = align.family(name)
    kinds = {k for k, ws in TYPE_WORDS.items() if words & ws}
    return kinds.pop() if len(kinds) == 1 else None


def conflict(doc_type: str | None, seen: str | None) -> bool:
    """The documents' room and the photo's look are two distinct kinds of room."""
    return bool(doc_type in DISTINCT and seen in DISTINCT and doc_type != seen
                and frozenset({doc_type, seen}) not in COMPATIBLE)


def _caption_room(caption: str | None) -> align.RoomName | None:
    named = align.rooms_named(caption)
    return named[0][2] if len({n.id for _, _, n in named}) == 1 else None


def _report_link(n: int | None, statements: list[dict]) -> tuple[align.RoomName | None, str]:
    """The room of a damage-inventory row (or photo-log row) citing photo n, else of a report sentence citing it."""
    if n is None:
        return None, "none"
    for kind, how in ((("damage_item", "table_row"), "damage_item"), (("sentence",), "report_sentence")):
        rooms = set()
        hit = None
        for s in statements:
            if s.get("kind") not in kind or s.get("room") is None:
                continue
            ph = s.get("photo") or {}
            nums = _cited(s.get("text")) if kind == ("sentence",) else (
                {int(x) for x in re.findall(r"\d{1,3}", str(ph.get("number") or ""))} | _cited(s.get("photo_refs"))
                | {int(x) for x in re.findall(r"\d{1,3}", str(s.get("photo_refs") or ""))})
            if n in nums:
                rooms.add(s["room"].id)
                hit = s["room"]
        if len(rooms) == 1:
            return hit, how
    return None, "none"


def _heading(page: int | None, bbox: list | None, lines: list[dict]) -> align.RoomName | None:
    """The estimate room whose lines stand nearest above the photo on its page."""
    if not page or not bbox:
        return None
    best, best_y = None, -1.0
    for l in lines:
        if l.get("room") is None or l.get("excluded"):
            continue
        for r in l.get("refs") or []:
            b = r.get("bbox")
            if r.get("page") == page and b and len(b) == 4 and b[3] <= bbox[1] + 0.01 and b[3] > best_y:
                best, best_y = l["room"], b[3]
    return best


def photo_list(db: Session, led: dict) -> list[dict]:
    """Every estimate and adjuster-report photo, with its source and the room the documents give it."""
    out = []
    statements = led.get("statements") or []
    for side in ("report", "estimate"):
        for p in (led.get("photos") or {}).get(side) or []:
            doc = db.get(Document, p["document_id"])
            if doc is None or doc.status in INACTIVE:
                continue
            src = doc.source or {}
            caption = p.get("caption") or src.get("caption") or None
            room, how = _caption_room(caption), "caption"
            if room is None and side == "report":
                room, how = _report_link(photo_number(caption), statements)
            if room is None and side == "estimate":
                room, how = _heading(p.get("page"), src.get("bbox"), led.get("lines") or []), "heading"
            if room is None:
                how = "none"
            out.append({"document_id": doc.id, "sha256": doc.sha256, "doc": doc, "side": side,
                        "source": {"document_id": doc.id, "parent_id": p.get("parent_id"),
                                   "parent_type": PARENT_TYPE[side], "page": p.get("page"), "bbox": src.get("bbox"),
                                   "caption": caption},
                        "room": room, "how": how})
    return out


# ---------------------------------------------------------------- reads: stored, missing, queued, made
def _current(o: AIOutput, model: str, sha: str) -> bool:
    c = o.content or {}
    m = c.get("model") or {}
    return c.get("version") == rp.VERSION and m.get("name") == model and m.get("prompt_sha") == sha


def stored(db: Session, claim_id: str, model: str | None = None) -> dict[str, AIOutput]:
    """{photo document id: its current read} (this version, prompt and model)."""
    model = model or settings.model_room_photo
    sha = rp.prompt_sha(model)
    rows = db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == OUTPUT,
                                             AIOutput.review_status != "superseded").order_by(AIOutput.created_at))
    return {o.document_id: o for o in rows if _current(o, model, sha)}


def _ledger(db: Session, claim: Claim) -> dict:
    from app.services.rooms import ledger as lg

    return lg.build(db, claim)


def missing(db: Session, claim: Claim, led: dict | None = None) -> list[dict]:
    if mode() == "off":
        return []
    have = stored(db, claim.id)
    return [p for p in photo_list(db, led if led is not None else _ledger(db, claim)) if p["document_id"] not in have]


def queue_reads(db: Session, claim_id: str) -> bool:
    """After a rule pass (pipeline.crosscheck_job): one room_photo job when a photo still needs its read and none is
    queued or running. The job queues a rule pass only when it stored a row, so a failing read cannot loop."""
    claim = db.get(Claim, claim_id)
    if claim is None or mode() == "off" or not missing(db, claim):
        return False
    if db.scalar(select(Job.id).where(Job.claim_id == claim_id, Job.kind == JOB, Job.status.in_(("queued", "running")))):
        return False
    jobs.enqueue(db, JOB, claim_id, model=settings.model_room_photo, payload={"setup": "vision"},
                 priority=jobs.priority_for("photo"), message="Waiting to read the photos room by room")
    return True


def _copy_of(p: dict, done: list[dict]) -> dict | None:
    """An earlier photo of this claim that is the same picture (the same file, or evidence.same_picture)."""
    from app.services import evidence as ev

    for q in done:
        if q["sha256"] and q["sha256"] == p["sha256"]:
            return q
    for q in done:
        try:
            if ev.same_picture(p["doc"], q["doc"]) == "same":
                return q
        except Exception:  # noqa: BLE001 - an unreadable hash only means no copy is found
            continue
    return None


def _room_view(p: dict, seen: str | None) -> dict:
    name: align.RoomName | None = p["room"]
    doc_type = room_type(name)
    return {"key": name.key if name else None, "id": name.id if name else None, "label": name.label if name else None,
            "how": p["how"], "doc_type": doc_type, "seen": seen, "conflict": conflict(doc_type, seen)}


def _store(db: Session, claim_id: str, p: dict, content: dict, meta: dict, *, copy_of: str | None = None) -> AIOutput:
    for old in db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == OUTPUT,
                                                 AIOutput.document_id == p["document_id"],
                                                 AIOutput.review_status != "superseded")):
        old.review_status = "superseded"
    model = {"name": meta.get("model"), "server": meta.get("server"), "seed": meta.get("seed"),
             "prompt_sha": meta.get("prompt_sha")}
    body = {**{k: v for k, v in content.items() if k not in ("source", "room", "copy_of", "also_in", "model")},
            "source": p["source"], "room": _room_view(p, content.get("room_type")), "copy_of": copy_of, "also_in": [],
            "model": model}
    boxes = [{"document_id": p["document_id"], "page": 1, "bbox": b["bbox"]} for s in body["surfaces"] for b in s["boxes"]]
    parent = p["source"]
    refs = boxes + ([{"document_id": parent["parent_id"], "page": parent["page"], "bbox": parent["bbox"]}]
                    if parent.get("parent_id") else [])
    o = AIOutput(id=new_id("AIO"), claim_id=claim_id, stage_key="estimate", document_id=p["document_id"],
                 output_type=OUTPUT, key=f"{OUTPUT}:{rp.VERSION}", content=body, source_refs=refs,
                 model_metadata={"provider": meta.get("server"), **meta}, needs_review=False)
    db.add(o)
    return o


def read_missing(db: Session, claim_id: str, model: str | None = None, *, call=None) -> tuple[int, int]:
    """The room_photo job (gpu lane): read each photo still missing a current read, once; a copy of a photo already
    read (in this claim, or the same file in any claim) gets that answer. Returns (model reads, rows stored)."""
    from app.services import storage

    model = model or settings.model_room_photo
    claim = db.get(Claim, claim_id)
    if claim is None or mode() == "off":  # switched off after the job was queued
        return 0, 0
    have = stored(db, claim_id, model)
    every = photo_list(db, _ledger(db, claim))
    todo = [p for p in every if p["document_id"] not in have]
    done = [p for p in every if p["document_id"] in have]
    sha = rp.prompt_sha(model)
    db.commit()  # hold no write lock through a model call
    reads = n = 0
    try:
        for p in todo:
            twin = _copy_of(p, done)
            if twin is not None and twin["document_id"] in have:
                src = have[twin["document_id"]]
                o = _store(db, claim_id, p, src.content, {**(src.model_metadata or {}), "reused_from": src.id},
                           copy_of=twin["document_id"])
                src.content = {**src.content, "also_in": sorted({*(src.content.get("also_in") or []), p["document_id"]})}
            else:
                prior = db.scalars(select(AIOutput).join(Document, AIOutput.document_id == Document.id)
                                   .where(Document.sha256 == p["sha256"], AIOutput.output_type == OUTPUT)
                                   .order_by(AIOutput.created_at.desc())).all() if p["sha256"] else []
                reuse = next((o for o in prior if _current(o, model, sha)), None)
                if reuse is not None:
                    content, meta = dict(reuse.content), {**(reuse.model_metadata or {}), "reused_from": reuse.id}
                else:
                    try:
                        content, meta = rp.read(storage.abs_path(p["doc"].storage_path).read_bytes(), model, call=call)
                    except Exception as e:  # noqa: BLE001 - one unreadable photo never stops the others
                        log.warning("room photo read failed for %s: %s", p["document_id"], e)
                        continue
                    reads += 1
                o = _store(db, claim_id, p, content, meta)
            db.commit()  # each read is kept, like a photo read
            have[p["document_id"]] = o
            done.append(p)
            n += 1
    finally:
        providers.release(model)
    return reads, n


jobs.LANES.setdefault(JOB, "gpu")


@jobs.handler(JOB)
def room_photo_job(db: Session, job: Job) -> None:
    reads, n = read_missing(db, job.claim_id, job.model)
    job.message = f"Read {n} photo(s) room by room, {reads} new read(s)"
    if n:
        jobs.enqueue(db, "crosscheck", job.claim_id, message="Waiting for rule checks")


# ---------------------------------------------------------------- what a photo shows (notes; the photo paths)
def usable(r: dict) -> bool:
    """A read the photo paths may use: its room is the documents' and the photo does not look like another room."""
    room = r.get("room") or {}
    return bool(room.get("key")) and not room.get("conflict")


def count_verdict(est_ea: Decimal, reads: list[dict], item: str) -> tuple[str, dict | None]:
    """D2's photo path for one room and item: ("count_differs" | "consistent" | "cannot_tell", the photo it rests on).
    Only whole-room photos count, only counts both reads agree on, and only photos that show the item at least once (a
    whole-room photo showing none may not show where it is). Recessed lights are never counted (as in the words path)."""
    if item == "recessed_light":
        return "cannot_tell", None
    seen = [(c["count"], r) for r in reads if usable(r) and r.get("view") == "whole_room"
            for c in r.get("items") or [] if c["item"] == item and c.get("reads_agree") and (c.get("count") or 0) >= 1]
    if not seen:
        return "cannot_tell", None
    n, r = max(seen, key=lambda t: t[0])
    return ("count_differs" if Decimal(est_ea) > n else "consistent"), r


ROOM_VIEWS = ("whole_room", "part_of_room", "close_up")  # views the two reads name alike (room_photo._view)


def condition_of(reads: list[dict], item: str) -> tuple[str | None, list[dict]]:
    """D1 / D4's photo path for one room and item: the heaviest grade any usable photo of the room gives the surface
    (photos that cannot tell left out), and those photos. (None, []) when no photo can tell. A photo whose two reads
    cannot name its view alike (cannot_tell or other) grades nothing: the reader could not say what it was looking at
    (dev split, 3 Dec: the one photo it dropped was of a ceiling cavity, graded for a floor and a wall it does not show)."""
    surface = SURFACE_OF.get(item)
    graded = [(s["condition"], r) for r in reads if usable(r) and r.get("view") in ROOM_VIEWS
              for s in r.get("surfaces") or [] if s["surface"] == surface and s["condition"] in rp.HEAVIER]
    if not graded:
        return None, []
    worst = max(rp.HEAVIER[g] for g, _ in graded)
    grade = next(g for g, i in rp.HEAVIER.items() if i == worst)
    return grade, [r for g, r in graded if g == grade]


def note_text(r: dict) -> str:
    """What one photo seems to show, in plain words: the counts both reads agree on, the counts they do not, and each
    graded surface. Never a verdict: the card says what the documents say beside it."""
    counted, unsure = [], []
    for c in r.get("items") or []:
        one, many = ITEM_WORDS.get(c["item"], (c["item"], c["item"]))
        if not c.get("reads_agree"):
            unsure.append(many)
        elif c.get("count"):
            counted.append(f"{c['count']} {one if c['count'] == 1 else many}")
    parts = [f"Seems to show {_join(counted)}."] if counted else []
    if unsure:
        parts.append(f"The number of {_join(unsure)} is unclear.")
    surf = [f"{SURFACE_WORDS[s['surface']]}: {CONDITION_WORDS[s['condition']]}" for s in r.get("surfaces") or []
            if s["condition"] in CONDITION_WORDS and s.get("visible") != "no"]
    if surf:
        parts.append(". ".join(surf) + ".")
    return " ".join(parts) or "No counted fixture or graded surface in view."


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def notes(db: Session, claim: Claim, res: dict) -> dict:
    """The photo reads for the Rooms tab: {"by_card": {card id: [note]}, "unplaced": [note], "read": n}. Each note says
    what the photo seems to show, the room it was placed in and how; never a verdict."""
    out: dict = {"by_card": {}, "unplaced": [], "read": 0}
    if mode() == "off":
        return out
    have = stored(db, claim.id)
    if not have:
        return out
    led = res["ledger"]
    by_report = {p["report"]: c["id"] for c in res["rooms"] for p in c.get("matched") or []}
    by_key = {}
    for c in res["rooms"]:
        by_key.setdefault(c["name"].key, []).append(c["id"])
    for p in photo_list(db, led):
        o = have.get(p["document_id"])
        if o is None:
            continue
        out["read"] += 1
        r = {**o.content, "room": _room_view(p, (o.content or {}).get("room_type"))}  # the documents may have changed
        room: align.RoomName | None = p["room"]
        card = None
        if room is not None:
            card = by_report.get(room.id) if p["side"] == "report" else None
            if card is None and len(by_key.get(room.key, [])) == 1:
                card = by_key[room.key][0]
            if card is None and p["side"] == "estimate" and room.id in {c["id"] for c in res["rooms"]}:
                card = room.id
        note = {"document_id": p["document_id"], "output_id": o.id, "side": p["side"], "source": p["source"],
                "room": r["room"], "view": r.get("view"), "view_label": VIEW_WORDS.get(r.get("view") or "", ""),
                "text": note_text(r), "conflict": bool(r["room"]["conflict"]), "copy_of": r.get("copy_of"),
                "quality": r.get("quality") or {}, "items": r.get("items") or [], "surfaces": r.get("surfaces") or []}
        (out["by_card"].setdefault(card, []) if card else out["unplaced"]).append(note)
    return out
