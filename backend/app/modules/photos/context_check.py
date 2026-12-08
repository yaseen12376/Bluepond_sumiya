"""photo-context-v2's question to the photo model (7 Dec 2026): which of the claim's rooms a photo shows, for each photo
no document gives a room.

Why: on the dev claims (app/eval/pc2_dev.py, 197 photo/statement pairs labelled blind), 190 pairs came from photos no
document gives a room, and where a room was given the label followed it every time (same room 6 of 6 right, another
room 1 of 1 wrong). Repair lines read the same in every room ("Paint the walls - two coats"), so without the photo's
room a match is a guess. The photo model's own check of the damage (claims-v2's "supported") was right 8 times in 31
on its own: it confirms the kind of damage, not that the text is about this place. A second question, "is {the thing
the text works on} visible?", added nothing on dev and was dropped.

The question is asked as one letter per room plus "cannot tell", and the answer is read from the first token's
probabilities (VQAScore, arXiv 2404.01291), averaged over two option orders so a letter's position does not decide (a
known multiple-choice bias). photo_context uses an answer only at p >= ROOM_SURE (0.9), only to tie a text of that room
to the photo, never to hide one. It is a review signal for the code's label; it never concludes cause, coverage or
safety.

Stored per photo as one `photo_context_check` ai_outputs row: {"version", "options", "rooms": {room: p}} with the model
and prompt in model_metadata. A page view of photo_context queues this GPU job when an answer is missing; the job then
queues the CPU photo_context job, which labels with it."""
from __future__ import annotations

import logging
import time
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AIOutput, Document, Job
from app.services.jobs import LANES, enqueue, handler

log = logging.getLogger("photo_context.check")

VERSION = "pcc-2"
OUTPUT = JOB = "photo_context_check"
LANES.setdefault(JOB, "gpu")
SIDE = 1024  # claims-v2's image side
MAX_ROOMS = 9
CANT = "cannot tell from this photo"
ROOM_Q = ("Which room or area of the building was this photo most likely taken in? Judge from what the photo shows "
          "(fixtures, furniture, use of the space).\n{lines}\nAnswer with the letter.")


def room_options(names: list[str]) -> list[str]:
    """The claim's rooms as the documents print them, one per place (photo_context.place_key), at most MAX_ROOMS."""
    from app.modules.photos import photo_context as pcx

    out, seen = [], set()
    for n in names:
        k = pcx.place_key(n) if n else ""
        if n and k and k not in seen:
            seen.add(k)
            out.append(n.strip()[:60])
    return out[:MAX_ROOMS]


# ---------------------------------------------------------------- asking
def ask_rooms(data: bytes, options: list[str], model: str | None = None) -> dict[str, float]:
    """p(room) over the options and CANT, averaged over the list as given and reversed (CANT stays last)."""
    from app.vision.providers.ollama import OllamaProvider

    prov, model = OllamaProvider(), model or settings.model_photo
    acc = {o: 0.0 for o in options + [CANT]}
    for order in (options + [CANT], list(reversed(options)) + [CANT]):
        lines = "\n".join(f"{chr(65 + i)}) {o}" for i, o in enumerate(order))
        a, _ = prov.probe(model=model, prompt=ROOM_Q.format(lines=lines),
                          options=[chr(65 + i) for i in range(len(order))], images=[data], task=JOB)
        for i, o in enumerate(order):
            acc[o] += float((a.get("p") or {}).get(chr(65 + i), 0.0)) / 2
    return {k: round(v, 4) for k, v in acc.items()}


def image_data(raw: bytes) -> bytes:
    from app.vision.document import image_for_model

    return image_for_model(raw, SIDE)[0]


# ---------------------------------------------------------------- stored answers
def stored(db: Session, claim_id: str) -> dict[str, dict]:
    """{photo document id: {"options", "rooms"}} of this version."""
    out = {}
    for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == OUTPUT,
                                               AIOutput.review_status != "superseded")):
        c = o.content or {}
        if c.get("version") == VERSION and o.document_id:
            out[o.document_id] = c
    return out


def missing(want: dict[str, dict], have: dict[str, dict]) -> dict[str, dict]:
    """What `want` ({photo: {"options": [...]}}) asks that `have` does not answer for the same options."""
    return {did: {"options": w["options"]} for did, w in want.items()
            if len(w.get("options") or []) >= 2 and (have.get(did) or {}).get("options") != w["options"]}


def queue(db: Session, claim_id: str) -> Job | None:
    """The GPU job, unless one is waiting or running, or one failed in the last 10 minutes."""
    from app.db import now

    busy = db.scalars(select(Job).where(Job.claim_id == claim_id, Job.kind == JOB,
                                        Job.status.in_(("queued", "running")))).first()
    if busy is not None:
        return busy
    failed = db.scalars(select(Job).where(Job.claim_id == claim_id, Job.kind == JOB, Job.status == "failed")
                        .order_by(Job.id.desc())).first()
    if failed is not None and failed.finished_at is not None and failed.finished_at > now() - timedelta(minutes=10):
        return None
    return enqueue(db, JOB, claim_id, model=settings.model_photo, payload={"setup": "vision"}, priority=8,
                   message="Asking the photo model which room each photo shows")


def answer(db: Session, claim_id: str, todo: dict[str, dict], model: str | None = None) -> int:
    """Ask what `todo` names and store it, one row per photo (a photo's earlier row is superseded). Returns the
    number of model calls."""
    from app.db import new_id
    from app.services import audit, storage

    model = model or settings.model_photo
    asked = []
    for did, t in todo.items():
        doc = db.get(Document, did)
        if doc is None or not t.get("options"):
            continue
        t0 = time.time()
        data = image_data(storage.abs_path(doc.storage_path).read_bytes())
        asked.append((did, t, {"version": VERSION, "options": t["options"], "rooms": ask_rooms(data, t["options"], model)},
                      round(time.time() - t0, 1)))
    # Written only once every question is answered: a write holds SQLite's lock until the job commits, and each model
    # call's checkpoint is written from a session of its own meanwhile (7 Dec preview: every checkpoint waited out the
    # lock and failed).
    for did, t, rec, secs in asked:
        db.query(AIOutput).filter(AIOutput.claim_id == claim_id, AIOutput.output_type == OUTPUT,
                                  AIOutput.document_id == did, AIOutput.review_status != "superseded"
                                  ).update({"review_status": "superseded"})
        db.add(AIOutput(id=new_id("AIO"), claim_id=claim_id, stage_key="adjuster", document_id=did,
                        output_type=OUTPUT, key=f"{OUTPUT}:{VERSION}", content=rec,
                        source_refs=[{"document_id": did}], confidence=None, needs_review=False,
                        model_metadata={"provider": "ollama", "model": model, "version": VERSION,
                                        "room_prompt": ROOM_Q, "orders": 2, "seconds": secs}))
        top = max(rec["rooms"].items(), key=lambda kv: kv[1])
        audit.record(db, "photo.context_checked", claim_id=claim_id, entity="document", entity_id=did,
                     after={"version": VERSION, "options": len(t["options"]), "top": top[0], "p": top[1]},
                     actor=JOB, model=model)
    db.flush()
    return 2 * len(asked)


@handler(JOB)
def check_job(db: Session, job: Job) -> None:
    from app.modules.photos import photo_context as pcx

    if not pcx.on():
        job.message = "Photo context is switched off"
        return
    todo = missing(pcx.wanted_checks(db, job.claim_id), stored(db, job.claim_id))
    n = answer(db, job.claim_id, todo, job.model) if todo else 0
    job.message = f"{len(todo)} photos asked which room they show ({n} questions)"[:300]
    if todo:
        pcx.queue(db, job.claim_id)  # label again with the answers
