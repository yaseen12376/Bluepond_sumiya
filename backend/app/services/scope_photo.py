"""scope-v1 (1 Dec 2026): the whole-item scope check behind EVD.scope_photo (PHOTO_SCOPE, off by default).

The user's example: "the text says change the whole door, the photo shows a small stain on the door". A text about an
item (a door, a window, a cabinet or counter, a fixture, an appliance, plumbing, shelving, a sign) either asks for a
lot (replace it, all or most of it, severe damage) or a little (repair, a small area, minor damage). Each photo the text
cites, or each photo of the same item in the same area, gets a blind read of the item's box (vision/tasks/item_box.py).
The damage boxes the photo reading kept (services/photos.kept) that sit on the item give:
  - share: the part of the item box they cover (their union, on a grid), as box geometry, not a model's answer;
  - worst: the worst severity among them (minor 1, moderate 2, severe 3);
  - whole: the item box is clear of the photo's edges, so the whole item is in frame.
The verdict (rules only, a review signal, never a conclusion about cause, coverage or fraud):
  - "smaller" (the scope looks larger than the damage shown): the text asks for a lot, no photo of the item (a close-up
    included) shows worse than minor, an unsure box or a box of unknown severity on it, and every photo that shows the
    whole item has damage on at most SCOPE_SMALL of it;
  - "larger" (the damage looks larger than the text says): the text asks for a little, and a photo that shows the whole
    item has damage on at least SCOPE_BIG of it, or severe damage, with no unsure box on it.
A photo whose item has no kept damage box is not used for "smaller" (NEEDS_A_BOX): a missed box would read as no
damage. The model reads run in the gpu lane (the item_box job, queued after a rule pass that needs one); the rule pass
itself only reads stored rows.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id
from app.models import INACTIVE, AIOutput, Document, Job
from app.services import descriptions as ds
from app.services import disc
from app.vision.tasks import item_box as ib

VERSION = "scope-v1"
OUTPUT = "item_box"
ITEMS = ("door", "window", "cabinet_counter", "fixture", "equipment", "appliance", "plumbing", "shelving", "signage")
ITEM_LABEL = {"door": "door", "window": "window", "cabinet_counter": "cabinet or counter", "fixture": "fixture",
              "equipment": "equipment", "appliance": "appliance", "plumbing": "plumbing fixture", "shelving": "shelving",
              "signage": "sign"}
ROLE = {"estimate_line": "Estimate", "damage_item": "Damage inventory", "report": "Report", "caption": "Photo caption"}
SEV = {"minor": 1, "moderate": 2, "severe": 3}
GRID = 48  # the share is counted on a GRID x GRID raster of the item box
NEEDS_A_BOX = True


# ---------------------------------------------------------------- what the text asks for
SMALL_EXTENTS = ({"lt10"}, {"lt10", "10_50"})  # "a small spot", "localized" (photo_claims.EXTENT_WORDS)


def says(m: ds.Mention) -> str | None:
    """"big": replace it, all or most of it, or severe damage; "small": repair it, a small spot, or minor damage. The
    text scale is photo_claims.SEVERITY_TEXT (1 minor, 3 severe, 4 destroyed). A text that says both is left out."""
    ext = set(m.extent or ())
    big = m.action == "replace" or bool(ext & {"all", "50_90"}) or (m.severity or 0) >= 3
    small = m.action == "repair" or ext in SMALL_EXTENTS or m.severity == 1
    return "big" if big and not small else "small" if small and not big else None


# ---------------------------------------------------------------- the photo's geometry
def center_in(b: list[float], box: list[float]) -> bool:
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return box[0] <= cx <= box[2] and box[1] <= cy <= box[3]


def share(item: list[float], boxes: list[list[float]]) -> float:
    """The part of the item box the damage boxes cover: their union, clipped to the item."""
    x0, y0, x1, y1 = item
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0 or not boxes:
        return 0.0
    hit = 0
    for i in range(GRID):
        y = y0 + (i + 0.5) * h / GRID
        for j in range(GRID):
            x = x0 + (j + 0.5) * w / GRID
            hit += any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in boxes)
    return round(hit / (GRID * GRID), 4)


@dataclass
class Reading:
    """One photo of the item."""
    photo: str
    filename: str
    box: list[float]
    whole: bool
    boxes: list[dict] = field(default_factory=list)  # the kept damage boxes on the item
    unsure: int = 0  # unsure boxes on the item
    share: float = 0.0
    worst: int | None = None
    unknown: bool = False  # a box on the item has no severity


def reading(photo: str, filename: str, item: dict | None, kept: list[dict], unsure: list[dict]) -> Reading | None:
    """`item`: the stored item_box answer; None when the item was not found in the photo."""
    if not item or item.get("present") != "yes" or not item.get("box"):
        return None
    box = item["box"]
    on = [b for b in kept if b.get("bbox") and center_in(b["bbox"], box)]
    sevs = [SEV.get(str(b.get("severity") or "")) for b in on]
    return Reading(photo, filename, box, bool(item.get("whole")), on,
                   sum(1 for b in unsure if b.get("bbox") and center_in(b["bbox"], box)),
                   share(box, [b["bbox"] for b in on]), max((s for s in sevs if s), default=None),
                   any(s is None for s in sevs))


def verdict(said: str, rs: list[Reading], small: float | None = None, big: float | None = None) -> tuple[str, Reading] | None:
    small = settings.scope_small if small is None else small
    big = settings.scope_big if big is None else big
    whole = [r for r in rs if r.whole]
    if not whole:
        return None
    if said == "big":
        # no photo of the item, a close-up included, shows worse than minor or a box in doubt; every whole-item photo
        # shows a small share (a close-up's share is of the part in frame, so it does not count)
        calm = all((r.worst or 0) <= 1 and not r.unknown and not r.unsure for r in rs)
        ok = calm and all(r.share <= small and (r.boxes or not NEEDS_A_BOX) for r in whole)
        return ("smaller", max(whole, key=lambda r: r.share)) if ok else None
    if said == "small":
        hit = [r for r in whole if not r.unsure and (r.share >= big or (r.worst or 0) >= 3)]
        return ("larger", max(hit, key=lambda r: r.share)) if hit else None
    return None


# ---------------------------------------------------------------- the claim's photos and texts
def photo_data(db: Session, claim_id: str) -> dict[str, dict]:
    """Per analysed photo: its file name, area, kept boxes (with their index) and unsure boxes."""
    from app.services import photos

    docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image"))}
    outs = [o for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation",
                                                           AIOutput.review_status.notin_(("superseded", "rejected"))))
            if o.document_id in docs and docs[o.document_id].status not in INACTIVE]
    gone = photos.dismissed(db, [o.id for o in outs])
    out: dict[str, dict] = {}
    for o in outs:
        c, d = o.content or {}, docs[o.document_id]
        g = gone.get(o.id, set())
        accepted = o.review_status in ("accepted", "corrected")
        out[d.id] = {"document_id": d.id, "filename": d.filename, "area": ds.area_of_location(str(c.get("area") or ""))[0],
                     "kept": [{**b, "index": i} for i, b in photos.kept(c, o.review_status, g)],
                     "unsure": [b for i, b in enumerate(c.get("observations") or [])
                                if b.get("check") == "unsure" and not accepted and i not in g]}
    return out


def candidates(db: Session, claim_id: str) -> tuple[list[tuple[ds.Mention, str, list[str]]], dict[str, dict]]:
    """(mention, what it asks for, its photos): texts about an item that ask for a lot or a little, with the photos they
    cite, else the photos of the same item in the same area."""
    mentions, _ = ds.collect(db, claim_id)
    pd = photo_data(db, claim_id)
    by_area: dict[tuple, set[str]] = {}
    for p in pd.values():
        for b in p["kept"]:
            if p["area"] and b.get("component") in ITEMS:
                by_area.setdefault((p["area"], b["component"]), set()).add(p["document_id"])
    out = []
    for m in mentions:
        if m.component not in ITEMS or not m.present or not (said := says(m)):
            continue
        ph = [x for x in (m.photos or sorted(by_area.get((m.area, m.component), set()))) if x in pd]
        if ph:
            out.append((m, said, ph))
    return out, pd


def stored(db: Session, claim_id: str) -> dict[tuple[str, str], dict]:
    rows = db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == OUTPUT,
                                             AIOutput.review_status != "superseded"))
    return {(o.document_id, o.content.get("item")): o.content for o in rows
            if (o.content or {}).get("version") == ib.PROMPT_VERSION}


def missing(db: Session, claim_id: str) -> list[tuple[str, str]]:
    cands, _ = candidates(db, claim_id)
    have = stored(db, claim_id)
    return sorted({(p, m.component) for m, _, ph in cands for p in ph} - set(have))


def queue_reads(db: Session, claim_id: str) -> bool:
    """After a rule pass (pipeline.crosscheck_job): one item_box job when a photo still needs its item found and none is
    queued or running. The job queues a rule pass only when it stored a row, so a failing read cannot loop."""
    from app.services.jobs import enqueue, priority_for

    if not settings.photo_scope or not missing(db, claim_id):
        return False
    waiting = db.scalar(select(Job.id).where(Job.claim_id == claim_id, Job.kind == OUTPUT, Job.status.in_(("queued", "running"))))
    if waiting:
        return False
    enqueue(db, OUTPUT, claim_id, model=settings.model_photo, payload={"setup": "vision"}, priority=priority_for("photo"),
            message="Waiting to find the items in the photos")
    return True


def read_missing(db: Session, claim_id: str, model: str | None = None) -> tuple[int, int]:
    """The item_box job (gpu lane): read each missing photo and item once, or copy the answer stored for the same photo
    file (by its hash) and prompt version. Returns (model reads, rows stored)."""
    from app.services import storage

    db.commit()  # hold no write lock through a model call (pipeline.photo_job does the same)
    reads = stored_n = 0
    for photo, item in missing(db, claim_id):
        doc = db.get(Document, photo)
        if doc is None or doc.status in INACTIVE:
            continue
        prior = db.scalars(select(AIOutput).join(Document, AIOutput.document_id == Document.id)
                           .where(Document.sha256 == doc.sha256, AIOutput.output_type == OUTPUT, AIOutput.key == item)).all()
        reuse = next((o for o in prior if (o.content or {}).get("version") == ib.PROMPT_VERSION), None)
        if reuse is not None:
            content, meta = dict(reuse.content), {**(reuse.model_metadata or {}), "reused_from": reuse.id}
        else:
            content, meta = ib.read(storage.abs_path(doc.storage_path).read_bytes(), item, model)
            reads += 1
        db.add(AIOutput(id=new_id("AIO"), claim_id=claim_id, stage_key="adjuster", document_id=photo, output_type=OUTPUT,
                        key=item, content=content,
                        source_refs=[{"document_id": photo, "page": 1, "bbox": content["box"]}] if content.get("box") else [],
                        model_metadata={"provider": "ollama", **meta}, needs_review=False))
        db.commit()  # each read is kept, like a photo read
        stored_n += 1
    return reads, stored_n


# ---------------------------------------------------------------- the findings
def _pct(s: float) -> str:
    return "under 1%" if s < 0.01 else f"about {round(s * 100)}%"


def results(db: Session, claim_id: str) -> list[dict]:
    """The EVD.scope_photo findings to raise, from stored rows only."""
    cands, pd = candidates(db, claim_id)
    have = stored(db, claim_id)
    out = []
    for m, said, ph in cands:
        rs = [r for p in ph if (r := reading(p, pd[p]["filename"], have.get((p, m.component)), pd[p]["kept"], pd[p]["unsure"]))]
        v = verdict(said, rs)
        if not v:
            continue
        kind, r = v
        item = ITEM_LABEL.get(m.component, m.component)
        worst = next((b for b in r.boxes if SEV.get(str(b.get("severity") or "")) == r.worst), r.boxes[0] if r.boxes else None)
        if kind == "smaller":
            title = f"The {item}: the text asks for more than the photo shows (damage on {_pct(r.share)} of it)"
            why = f"Every photo of the whole {item} shows minor damage on {_pct(r.share)} of it at most"
        else:
            title = f"The {item}: the photo shows more damage than the text says ({_pct(r.share)} of it)"
            why = f"A photo of the whole {item} shows damage on {_pct(r.share)} of it" + (", some of it severe" if (r.worst or 0) >= 3 else "")
        role = ROLE.get(m.kind, "The file")
        key = m.output_id or f"{m.document_id}:{m.page}:{m.lines[0] if m.lines else m.text[:60]}"
        out.append({
            "key": f"{m.component}:{key}", "title": title[:230], "kind": kind,
            "detail": f"{role} says \"{disc.clip(m.text, 160)}\". {why}. A review signal: a photo shows only what is in frame.",
            "refs": m.refs() + [{"document_id": x.photo, "page": 1, "bbox": x.box} for x in rs][:4],
            "data": {"version": VERSION, "item": m.component, "says": said, "photos": [x.photo for x in rs],
                     "measures": [{"photo": x.photo, "share": x.share, "worst": x.worst, "whole": x.whole, "unsure": x.unsure}
                                  for x in rs],
                     "small": settings.scope_small, "big": settings.scope_big,
                     **disc.payload("photo_text", f"{item[:1].upper()}{item[1:]} {'replacement' if m.action == 'replace' else 'damage'}",
                                    disc.side(role, m.label or None, text=m.text, refs=m.refs()),
                                    disc.photo_side({"document_id": r.photo, "filename": r.filename}, worst,
                                                    note=why, item_box=r.box, share=r.share, whole=r.whole, item=item),
                                    "The scope looks larger than the damage shown" if kind == "smaller"
                                    else "The damage looks larger than the text says")}})
    return out
