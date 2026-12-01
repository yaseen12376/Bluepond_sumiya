"""claims-v2 in the app (28 Nov 2026; vision/claim_reader.py, vision/claim_check.py, docs/claims_v2.md).

PHOTO_CHECK=v5 (with PHOTO_PIPELINE=v5): once photo-v5 has read a photo, every text that describes it (its caption, a
report sentence that cites it, a damage-item row) is read once in context, and every statement it makes about the
photo is checked against the photo by questions code builds. It runs on its own, in the background ("claims" job, one
per claim, a few photos a run): a photo whose texts, reading, photo result, reviewed boxes, reader model or the photos
its texts' numbers resolve to changed since its check is checked again. A described photo read before photo-v5 gets its
photo-v5 reading queued first; when a person decided on that older reading, only once someone checks the photo (a new
reading sets the decision aside). One picture holds one live check: its other copies' rows are superseded with it.

One run, batched by model so the 4 GB card loads each model once: (1) the text model reads the units not read yet,
(2) the photo model answers the questions for each photo, (3) the second model looks again at the statements that
could become a flag, (4) code settles each verdict and the outputs are stored.

Outputs (ai_outputs, PRD 6.1; the machine results are never edited, a new run supersedes the old):
- `text_claims`, one per text unit and claim (on the text's document): the statements the reader found, with the
  model's raw answers (`raw`, so today's code settles a stored reading again without a model call) and source refs to
  the text's lines. A unit that cites three photos is read once; a reading is never shared with another claim, and a
  new reader model reads the unit again.
- `photo_claim`, one per statement about a photo (on the photo): the verdict (the code's, from the answers'
  probabilities), what the photo shows in visual words, why, every answer, the models that answered, the thresholds'
  version, source refs to the text lines and to the photo. Only "Photo differs" asks for a review; "Partly" (an
  amount) is a note. A person's decision on a statement (Looks right, Not an issue) is carried to the re-check's row
  when the re-check gives the same verdict on the same statement (an audit row says so); otherwise it is asked again.
- `claims_check`, one per photo: the run (fingerprint of what it was checked against, counts, timing).
A statement about several photos is stored on each of them with its verdict there and a `set_key`; `set_findings`
gives the verdict on the set (claim_check.settle_set) once each photo of it has one.
"""
from __future__ import annotations

import hashlib
import json
import time

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id
from app.models import AIOutput, AuditEvent, Document, Job
from app.services import audit, storage
from app.services import evidence as ev
from app.services import photos as phs
from app.services.jobs import HELD, enqueue, handler
from app.vision import claim_check as cc
from app.vision import claim_reader as cr

VERSION = cr.VERSION
JOB = "claims"
PRIORITY = 7  # after the photo readings (6): a run finds every photo read so far
BATCH = 4  # photos per run (about six minutes of the GPU lane); the job queues itself again for the rest
MAX_UNITS = 12  # texts per photo: captions first, then damage rows, then report sentences
ORDER = {"caption": 0, "damage_item": 1, "report": 2}
REVIEWED = ("accepted", "rejected", "corrected")  # a person's decision on a statement (api/review.review_output)
# the audit rows of a person's decision on a photo reading (api/review.review_output, photos.dismiss)
DECISIONS = ("ai_output.accept", "ai_output.reject", "ai_output.correct", "ai_output.reset",
             "photo.observation_dismissed")


# The live thresholds (1 Dec 2026, HANDOFF 47): rung C4 of the claims-v2 ladder, pre-registered before the 1 Dec photos
# were downloaded (docs/scope_v1/prereg.md) and passed on them: 30 of 31 flags right on the 30 Nov and 1 Dec photos,
# Wilson low 0.838. It is the check's TH with C4's layers (the close look and the second model on; photo-v5's boxes not
# used as evidence) and C4's own dev fit (second_flag_v3 0.30). vision/claim_check.py stays exactly as tested;
# tests/test_claims_live_th.py holds this dict to the pre-registration record.
TH = {**cc.TH, "version": "t2-c4", "use_v5": False, "second_flag_v3": 0.3}


def enabled() -> bool:
    return settings.photo_check == "v5" and settings.photo_pipeline == "v5"


def queue(db: Session, claim_id: str) -> Job | None:
    if not enabled():
        return None
    return enqueue(db, JOB, claim_id, model=settings.model_claims, payload={"setup": "claims"}, priority=PRIORITY,
                   message="Waiting to check the file's statements against the photos")


# ---------------------------------------------------------------- what a photo is checked against
def _target(t: ev.Text, g: ev.Group) -> str:
    cited = [k for k, _, _ in ev.refs_in(t.text) if k in g.keys]
    return cited[0] if cited else (sorted(g.keys)[0] if g.keys else "P0")


def units_of(g: ev.Group) -> tuple[list[dict], int]:
    """The text units about a photo: {text, kind, refs, target, here (this photo's keys), context, hash}, captions
    first; and how many were left out (MAX_UNITS). A damage row whose photo column lists several photos ("P3, P4") is
    one unit about all of them, like a report sentence: the same hash on each photo (read once), its photos a set."""
    texts = sorted(g.texts, key=lambda t: ORDER.get(t.kind, 3))
    out = []
    for t in texts:
        row_keys = list(dict.fromkeys(t.keys)) if t.kind == "damage_item" else []
        if len(row_keys) > 1:
            refs, target = row_keys, None
            here = [k for k in refs if k in g.keys]
            if not here:
                continue
        elif t.kind in ("caption", "damage_item"):
            key = row_keys[0] if row_keys and row_keys[0] in g.keys else _target(t, g)
            refs, target, here = [key], key, [key]
        else:
            refs = list(dict.fromkeys(k for k, _, _ in ev.refs_in(t.text)))
            target, here = None, [k for k in refs if k in g.keys]
            if not here:
                continue
        out.append({"t": t, "kind": t.kind, "text": t.text, "refs": refs, "target": target, "here": here,
                    "context": t.context or "", "hash": cr.unit_hash(t.text, t.kind, refs, t.context or "")})
    return out[:MAX_UNITS], max(0, len(out) - MAX_UNITS)


def fingerprint(g: ev.Group, obs: AIOutput, units: list[dict], gone, ix: ev.Index) -> str:
    """What a photo's check rests on: the code's versions, the reader model, the photo-v5 reading and its review, the
    boxes a reviewer dismissed (`gone`: a dismissal changes the evidence a verdict may rest on), the units, and the
    photos each unit's numbers resolve to (`ix`, _owners: a set's members and missing photos; when one of them is now
    checked on another copy, or a missing one is filed, the set's other photos are checked again with it)."""
    rows = sorted(json.dumps([u["kind"], u["text"], u["context"], u["refs"], u["target"], u["t"].document_id,
                              u["t"].page, _resolved(ix, u)], default=str) for u in units)
    head = [VERSION, cr.READER_PROMPT_VERSION, cr.AMEND_VERSION, cc.VERSION, TH["version"], cr.default_model(),
            obs.id, obs.review_status, sorted(gone)]
    return hashlib.sha1("\n".join([json.dumps(head)] + rows).encode()).hexdigest()[:16]


def latest(db: Session, doc_id: str, output_type: str) -> AIOutput | None:
    return ev.latest(db, doc_id, output_type)


def reading_of(db: Session, d: Document) -> AIOutput | None:
    """The photo-v5 reading a picture's statements are checked against. A copy's reading (photo-v5 reused another copy's
    reading: `copy_of`, whichever copy it read first, not always the copy checked here) resolves to that copy's, where
    a reviewer looks, so its review and its dismissed boxes count; the copy's own reading (the same observations) when
    that one is gone. None: no photo-v5 reading (not read yet, or read before photo-v5)."""
    obs = ev.latest(db, d.id)
    c = (obs.content or {}) if obs is not None else {}
    if obs is None or c.get("pipeline") != "v5":
        return None
    if c.get("copy_of"):
        first = ev.latest(db, c["copy_of"])
        fc = (first.content or {}) if first is not None else {}
        if first is not None and fc.get("pipeline") == "v5" and not fc.get("copy_of"):
            return first
    return obs


def dismissed_of(db: Session, obs: AIOutput, g: ev.Group | None = None) -> set[int]:
    """The boxes of a reading a reviewer dismissed (services/photos.dismissed). With the picture's group `g`, a box
    dismissed on another copy's reading that reused this one (`copy_of`, the same boxes in the same order) counts too:
    a reviewer sets a box aside on whichever copy they opened, often the copy checked, whose reading is the reused one."""
    ids = [obs.id]
    boxes = (obs.content or {}).get("observations")
    for doc_id in g.ids if g is not None else []:
        o = ev.latest(db, doc_id) if doc_id != obs.document_id else None
        c = (o.content or {}) if o is not None else {}
        if o is not None and c.get("copy_of") == obs.document_id and c.get("observations") == boxes:
            ids.append(o.id)
    return set().union(*phs.dismissed(db, ids).values())


def _stored_reading(db: Session, h: str, claim_id: str) -> AIOutput | None:
    """The live reading of a unit in this claim by today's reader model: a reading is never shared with another claim
    (its rows point at their own claim's output), and a new reader model reads the unit again."""
    model = cr.default_model()
    q = (select(AIOutput).where(AIOutput.output_type == "text_claims", AIOutput.key == h,
                                AIOutput.claim_id == claim_id, AIOutput.review_status != "superseded")
         .order_by(AIOutput.created_at.desc()))
    return next((o for o in db.scalars(q) if (o.model_metadata or {}).get("model") == model), None)


def _reading_pending(db: Session, d: Document) -> bool:
    """A job for the photo is queued, running or held: its photo job, or the ingest or classification a re-process
    started, which ends in its photo job (a reading queued next to it would read the photo twice)."""
    return db.scalars(select(Job.id).where(Job.document_id == d.id,
                                           Job.status.in_(("queued", "running", HELD)))).first() is not None


def _held_for_a_person(db: Session, d: Document, obs: AIOutput, files: list[str]) -> bool:
    """Is the photo-v5 reading of a photo read before photo-v5 held for a person? A person decided on its older
    reading (Looks right, No damage here, a correction, a box set aside), and a new reading supersedes that reading,
    decision and all, so it is read again only once someone asks to check the photo (its Check, on any of the
    picture's `files`, or Check all) after their last decision on it."""
    if obs.review_status not in REVIEWED and not phs.dismissed(db, [obs.id]).get(obs.id):
        return False
    last = db.scalar(select(func.max(AuditEvent.id)).where(AuditEvent.entity_id == obs.id,
                                                           AuditEvent.action.in_(DECISIONS)))
    asked = select(AuditEvent.id).where(AuditEvent.action == "photo.check_requested", AuditEvent.claim_id == d.claim_id,
                                        or_(AuditEvent.entity_id.in_(files),
                                            and_(AuditEvent.entity == "claim", AuditEvent.entity_id == d.claim_id)))
    if last is not None:
        asked = asked.where(AuditEvent.id > last)
    return db.scalars(asked).first() is None


def _due(db: Session, ix: ev.Index, waiting: list[Document] | None = None) -> list[dict]:
    """The photos to check: described by some text, with a photo-v5 reading (reading_of), and not checked against what
    is there now. `waiting` collects the described photos that have no photo-v5 reading yet."""
    out = []
    for g in ix.groups:
        if not g.texts:
            continue
        d = g.primary
        if d.status in ev.INACTIVE:
            continue
        units, capped = units_of(g)
        if not units:
            continue
        obs = reading_of(db, d)
        if obs is None:
            if waiting is not None:
                waiting.append(d)
            continue
        fp = fingerprint(g, obs, units, dismissed_of(db, obs, g), ix)
        last = latest(db, d.id, "claims_check")
        if last is not None and (last.content or {}).get("fingerprint") == fp:
            continue
        out.append({"g": g, "doc": d, "obs": obs, "units": units, "capped": capped, "fp": fp})
    return out


def _queue_readings(db: Session, waiting: list[Document], ix: ev.Index | None = None) -> tuple[int, int]:
    """photo-v5 readings for described photos read before photo-v5 (nothing else queues one; photos.photo_job queues
    this check when it is done). A photo not read yet waits for its own photo job, and one with a job pending waits
    for it. One whose older reading carries a person's decision waits for someone to check it (_held_for_a_person).
    Returns (queued, held for a person).
    A reading that keeps failing is not queued again: the runner tries its job MAX_ATTEMPTS times, then the
    photo:failed handler (pipeline._failed) marks the photo failed, and a failed photo leaves the index (ev.photos_of);
    failed_readings names it, for the photo viewer and this job's message."""
    n = held = 0
    for d in waiting:
        obs = ev.latest(db, d.id)
        if obs is None or _reading_pending(db, d):
            continue
        g = ix.group_of(d.id) if ix is not None else None
        if _held_for_a_person(db, d, obs, list(g.ids) if g is not None else [d.id]):
            held += 1
            continue
        ev.queue_check(db, d)
        n += 1
    return n, held


def failed_readings(db: Session, claim_id: str) -> list[tuple[Document, Job]]:
    """The claim's photos whose photo reading failed, with that job: the photo's last job is a failed photo job and
    the photo:failed handler marked the photo failed. It is out of the index, so no text is checked against it until
    a person re-processes it (a photo read before photo-v5 keeps its older reading)."""
    out = []
    for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image",
                                               Document.status == "failed").order_by(Document.uploaded_at, Document.id)):
        last = db.scalars(select(Job).where(Job.document_id == d.id).order_by(Job.id.desc())).first()
        if d.effective_type == "photo" and last is not None and last.kind == "photo" and last.status == "failed":
            out.append((d, last))
    return out


def failed_reason(job: Job) -> str:
    """What the photo viewer says about a photo whose photo reading failed (api/evidence.photo_evidence `failed`)."""
    n = max(1, job.attempts or 1)
    return (f"The photo reading failed after {'one try' if n == 1 else f'{n} tries'}, so no text is checked against "
            "this photo. Re-process it from the Documents tab to read it again.")


def _wants_second(claim: dict) -> bool:
    """Is the second model asked about this flag candidate? Whenever a flag rule may need it: require_second (a
    "Photo differs" on a present statement), abs_require_second (on a "no X" statement), and on every candidate while
    collect_second is on. Its answers only ever hold a flag back."""
    th = TH
    if th.get("collect_second") or th.get("require_second"):
        return True
    return claim.get("assertion") == "absent" and bool(th.get("abs_require_second", True))


# ---------------------------------------------------------------- the job
@handler(JOB)
def claims_job(db: Session, job: Job) -> None:
    if not enabled():
        job.message = "Skipped: the claim check is switched off (PHOTO_CHECK is not v5)"
        return
    ix = ev.index(db, job.claim_id, compute=True)
    waiting: list[Document] = []
    due = _due(db, ix, waiting)
    queued, held = _queue_readings(db, waiting, ix)
    wait_note = (f"{len(waiting)} described photo(s) wait for their photo reading"
                 + (f" ({queued} queued now)" if queued else "") + "; their texts are checked after it"
                 + (f"; {held} reviewed on an older reading are read again only when someone checks them" if held
                    else "")) if waiting else ""
    failed = failed_readings(db, job.claim_id)
    fail_note = (f"{len(failed)} photo(s) whose photo reading failed are left out until they are re-processed"
                 if failed else "")
    if not due:
        if wait_note:
            job.message = "; ".join(x for x in (wait_note, fail_note) if x)[:300]
        elif fail_note:
            job.message = f"Every photo read is checked against the texts that describe it; {fail_note}"[:300]
        else:
            job.message = "Every photo is checked against the texts that describe it"
        return
    batch, rest = due[:BATCH], len(due) - BATCH
    t0 = time.time()
    # 1. the text model: each unit read once. A stored reading of the same unit (this claim, today's reader model) is
    #    settled again by today's code from its raw answers, with no model call; None from reuse_read: read it again
    reads: dict[str, dict] = {}
    for item in batch:
        for u in item["units"]:
            if u["hash"] in reads:
                continue
            o = _stored_reading(db, u["hash"], job.claim_id)
            r = cr.reuse_read(o.content, u["text"], kind=u["kind"], refs=u["refs"], target=u["target"]) \
                if o is not None and (o.content or {}).get("version") == VERSION else None
            if r is not None:
                reads[u["hash"]] = {**r, "output_id": o.id, "reader_model": (o.model_metadata or {}).get("model")}
                continue
            db.commit()  # no transaction held open across a model call
            r = cr.read_unit(u["text"], kind=u["kind"], refs=u["refs"], target=u["target"], context=u["context"])
            reads[u["hash"]] = {**_store_reading(db, u, r, job.claim_id), "fresh": True,
                                "reader_model": (r.get("meta") or {}).get("model")}
            db.commit()
    # 2. the photo model: every question for each photo; 3. the second model on flag candidates
    asked: dict[str, dict] = {}
    for item in batch:
        item["claims"] = _claims_here(item, reads, ix)
        todo = [x["claim"] for x in item["claims"] if x["claim"].get("checkable")]
        if todo:
            db.commit()
            item["image"] = storage.abs_path(item["doc"].storage_path).read_bytes()
            asked[item["doc"].id] = cc.ask_photo(item["image"], todo)
    for item in batch:
        a = asked.get(item["doc"].id)
        if not a:
            continue
        todo = [x["claim"] for x in item["claims"] if x["claim"].get("checkable")]
        cand = [i for i, c in enumerate(todo)
                if _wants_second(c) and cc.candidate(c, a["claims"][i], a["subjects"][c["visual_subject"]])]
        if cand:
            db.commit()
            sec = cc.ask_second(item["image"], [todo[i] for i in cand])
            a["second"] = dict(zip(cand, sec))
    # 4. code: the verdicts, stored
    totals = cc.counts([])
    for item in batch:
        doc = db.get(Document, item["doc"].id)
        if doc is None or doc.status in ev.INACTIVE:
            continue
        n = _store_photo(db, item, asked.get(doc.id), time.time() - t0)
        for k, v in n.items():
            totals[k] += v
        db.commit()
    if rest > 0:
        queue(db, job.claim_id)
    enqueue(db, "crosscheck", job.claim_id, message="Waiting for rule checks")
    job.message = (f"{len(batch)} photo(s) checked against their texts: {totals['not_supported']} differ, "
                   f"{totals['partly_supported']} partly, {totals['supported'] + totals['consistent']} fit, "
                   f"{totals['cannot_tell']} can't tell, {totals['not_in_photo']} not in the photo, "
                   f"{totals['not_checked']} not checkable" + (f"; {rest} photo(s) still to check" if rest > 0 else "")
                   + (f"; {wait_note}" if wait_note else "") + (f"; {fail_note}" if fail_note else ""))[:300]


def _owners(ix: ev.Index, t: ev.Text) -> dict[str, list[str]]:
    """{photo key: the photos (first copies) carrying it that the index linked this text to}. A number is resolved the
    way ev.index linked the unit (the one picture of the claim that carries it, else the one in the citing file), never
    claim-wide: two reports that each number their photos from 1 keep their own "Photo 3". None or several: missing or
    ambiguous. A text is the same text as ev.index.attach has it (kind, file, page, words); the lookup is built once
    per index."""
    by_text = getattr(ix, "_owners_by_text", None)
    if by_text is None:
        by_text = {}
        for g in ix.groups:
            for x in g.texts:
                own = by_text.setdefault((x.kind, x.document_id, x.page, x.text), {})
                for k in g.keys:
                    own.setdefault(k, []).append(g.primary.id)
        ix._owners_by_text = by_text
    return by_text.get((t.kind, t.document_id, t.page, t.text), {})


def _resolved(ix: ev.Index, u: dict) -> dict[str, list[str]]:
    """The photos each of a unit's photo numbers resolves to (_owners), as its rows' set members rest on them."""
    own = _owners(ix, u["t"])
    return {k: sorted(own.get(k) or []) for k in u["refs"]}


def _store_reading(db: Session, u: dict, r: dict, claim_id: str) -> dict:
    t: ev.Text = u["t"]
    content = {"version": VERSION, "reader_prompt": cr.READER_PROMPT_VERSION, "hash": u["hash"], "kind": u["kind"],
               "text": u["text"][:2000], "refs": u["refs"], "target": u["target"], "context": u["context"][:1000],
               "source": t.source(), **{k: v for k, v in r.items() if k not in ("meta", "hash")}}
    refs = [{"document_id": t.document_id, "page": t.page, "bbox": t.bbox, "lines": t.lines, "role": "text"}] \
        if t.document_id else []
    # one live reading per unit and claim: an older one (another reader model, or one today's code reads again) is
    # superseded, never edited
    db.execute(update(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "text_claims",
                                      AIOutput.key == u["hash"], AIOutput.review_status != "superseded")
               .values(review_status="superseded"))
    o = AIOutput(id=new_id("AIO"), claim_id=claim_id, stage_key="adjuster", document_id=t.document_id,
                 output_type="text_claims", key=u["hash"], content=content, source_refs=refs, confidence=None,
                 model_metadata={"provider": "ollama", **(r.get("meta") or {})}, needs_review=False)
    db.add(o)
    return {**content, "output_id": o.id}


def _claims_here(item: dict, reads: dict, ix: ev.Index) -> list[dict]:
    """Each statement of the photo's units about this photo: {claim, unit, read, set_key, members}."""
    out, seen = [], set()
    for u in item["units"]:
        r = reads.get(u["hash"])
        if not r:
            continue
        owner = _owners(ix, u["t"])
        for i, c in enumerate(r.get("claims") or []):
            keys = c.get("photos") or []
            if not set(keys) & set(u["here"]):
                continue
            owners: dict[str, str | None] = {}
            for k in keys:
                own = owner.get(k) or []
                owners[k] = own[0] if len(own) == 1 else None  # missing or ambiguous: not checkable here
            members = sorted({v for v in owners.values() if v})
            several = len(members) > 1 or (len(keys) > 1 and any(v is None for v in owners.values()))
            sk = f"{u['hash']}:{i}" if several else None
            dup = (c["quote"], c["assertion"], c["visual_subject"], json.dumps(c.get("conditions"), sort_keys=True))
            if dup in seen:
                continue
            seen.add(dup)
            out.append({"claim": c, "unit": u, "read": r, "set_key": sk, "members": members,
                        "missing": [k for k, v in owners.items() if v is None], "index": i})
    return out


def _box(a: dict | None, subj: dict | None, ev5: dict | None, claim: dict) -> list | None:
    """The box a verdict rests on: photo-v5's confirmed box of the same damage on the part, else where the subject
    was found (0-1)."""
    for b in (ev5 or {}).get("kept") or []:
        if b.get("box") and cc._compatible(claim["part"], b["part"]) and \
                b["type"] in {d for x in claim.get("conditions") or [] for d in x["damage"]}:
            return b["box"]
    box = (subj or {}).get("box")
    if box and len(box) == 4 and box[2] > box[0] and box[3] > box[1] and any(box):
        return [round(max(0, min(1000, v)) / 1000, 4) for v in box]
    return None


def _review_key(c: dict) -> str:
    """What a person's decision on a statement is about: the text (kind, document, page, words), the statement (quote,
    assertion, part, damage) and the verdict and flag the person saw. A re-check that gives the same keeps the decision
    (critique item 21); any change, or another statement, asks again."""
    s = c.get("source") or {}
    return json.dumps([s.get("kind"), s.get("document_id"), s.get("page"), s.get("text"), c.get("quote"),
                       c.get("assertion"), c.get("component"), sorted(c.get("damage") or []), c.get("verdict"),
                       bool(c.get("flag"))], default=str)


def _store_photo(db: Session, item: dict, asked: dict | None, seconds: float) -> dict[str, int]:
    from app.services import pipeline as pl

    doc, obs = item["doc"], item["obs"]
    gone = dismissed_of(db, obs, item["g"])
    kept = [b for _, b in phs.kept(obs.content, obs.review_status, gone)]
    ev5 = cc.v5_evidence(obs.content, kept_boxes=kept)
    # the picture's files: the copy checked, and the other copies, whose rows are left from a check made while one of
    # them was the copy checked (a larger copy filed later becomes the one checked): superseded too, so one picture
    # never holds two live checks (two findings for one statement)
    files = item["g"].ids
    # a person's decisions on this picture's statements, copied out before the re-check supersedes their rows (the bulk
    # update also marks the loaded rows superseded)
    reviewed = [{"id": o.id, "review_status": o.review_status, "reviewer_metadata": dict(o.reviewer_metadata or {}),
                 "content": o.content or {}}
                for o in db.scalars(select(AIOutput).where(AIOutput.document_id.in_(files),
                                                           AIOutput.output_type == "photo_claim",
                                                           AIOutput.review_status.in_(REVIEWED))
                                    .order_by(AIOutput.created_at.desc()))]
    prev: dict[str, dict] = {}
    for p in reviewed:
        if p["content"].get("version") == VERSION:
            prev.setdefault(_review_key(p["content"]), p)
    for f in files:
        pl._supersede(db, f, ("photo_claim", "claims_check"))
    copies = [{"document_id": d.id, "how": h} for d, h in item["g"].copies]
    verdicts, readers, carried = [], set(), {}
    todo_i = 0
    for x in item["claims"]:
        c = x["claim"]
        a = s = sec = None
        if c.get("checkable") and asked:
            a = asked["claims"][todo_i]
            s = asked["subjects"][c["visual_subject"]]
            sec = (asked.get("second") or {}).get(todo_i)
            todo_i += 1
        res = cc.settle_claim(c, a, s, ev5, TH, sec)
        v = res["verdict"]
        verdicts.append(v)
        flag = v == "not_supported" and not (x["set_key"] and c.get("scope") != "each")
        box = _box(a, s, ev5, c) if a else None
        t: ev.Text = x["unit"]["t"]
        reader = x["read"].get("reader_model")
        readers.add(reader)
        models = {"reader": reader, "photo": ((asked or {}).get("meta") or {}).get("model") if a else None,
                  "second": (sec or {}).get("model") if sec else None}  # None: not asked about this statement
        content = {
            "version": VERSION, "check_version": cc.VERSION, "thresholds": TH["version"],
            "attribute": "statement", "asserted": c["quote"], "says": c["quote"], "quote": c["quote"],
            "assertion": c["assertion"], "component": c["part"], "subject": c["visual_subject"],
            "damage": sorted({d for k in c.get("conditions") or [] for d in k["damage"]}),
            "conditions": c.get("conditions") or [], "extent": c.get("extent"), "severity": c.get("severity"),
            "amount_words": c.get("amount_words"), "sound_state": bool(c.get("sound_state")),
            "hedged": bool(c.get("hedged")), "scope": c.get("scope"), "checkable": bool(c.get("checkable")),
            "why_not": c.get("why_not"), "source": t.source(), "unit_kind": x["unit"]["kind"],
            "text_claims_id": x["read"].get("output_id"), "reader_model": reader, "photo_model": models["photo"],
            "second_model": models["second"],
            "verdict": v, "label": cc.VERDICT_LABEL.get(v, v), "observed": cc.observed_text(c, res) if a else "",
            "why": res.get("why") or "", "signals": res.get("signals") or {}, "result_conditions": res.get("conditions"),
            "box": box, "answers": {"photo": a, "subject": _slim(s), "second": sec}, "observation_id": obs.id,
            "set_key": x["set_key"], "set_members": x["members"], "set_missing": x["missing"],
            "set_photos": c.get("photos") or [], "copies": copies, "flag": flag}
        oid = new_id("AIO")
        p = prev.get(_review_key(content))
        review: dict = {}
        if p is not None and p["id"] not in carried.values():
            # the same verdict on the same statement: the person's decision stands, on a new row (the old one is only
            # superseded) that says where it came from
            carried[oid] = p["id"]
            review = {"review_status": p["review_status"],
                      "reviewer_metadata": {**p["reviewer_metadata"], "carried_from": p["id"]}}
        db.add(AIOutput(id=oid, claim_id=doc.claim_id, stage_key="adjuster", document_id=doc.id,
                        output_type="photo_claim", key=f"statement:{x['unit']['hash']}:{x['index']}"[:80],
                        content=content, source_refs=ev._claim_refs(doc, {"source": t.source(), "box": box}),
                        confidence=None, model_metadata=_meta(asked if a else None, reader, models["second"]),
                        needs_review=flag, **review))
        if review:
            audit.record(db, "ai_output.review_carried", claim_id=doc.claim_id, entity="ai_output", entity_id=oid,
                         before={"from": p["id"], "review_status": p["review_status"]},
                         after={"review_status": p["review_status"], "verdict": v, "flag": flag},
                         reason="The check ran again and gave the same verdict on the same statement", actor="system")
    for p in reviewed:  # a decision the re-check could not keep: recorded, and the statement is asked again
        if p["id"] not in carried.values():
            audit.record(db, "ai_output.review_not_carried", claim_id=doc.claim_id, entity="ai_output",
                         entity_id=p["id"],
                         before={"review_status": p["review_status"], "verdict": p["content"].get("verdict"),
                                 "flag": p["content"].get("flag")},
                         after={"review_status": "superseded"},
                         reason="The check ran again and the statement or its verdict changed", actor="system")
    n = cc.counts(verdicts)
    second = next((x.get("model") for x in ((asked or {}).get("second") or {}).values() if x), None)
    reader_s = ", ".join(sorted(r for r in readers if r)) or None
    db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="adjuster", document_id=doc.id,
                    output_type="claims_check", key="claims", needs_review=False, confidence=None,
                    content={"version": VERSION, "check_version": cc.VERSION, "thresholds": TH,
                             "fingerprint": item["fp"], "counts": n, "units": len(item["units"]),
                             "units_left_out": item["capped"], "statements": len(item["claims"]),
                             "observation_id": obs.id, "observation_document": obs.document_id,
                             "reader_model": reader_s, "second_model": second,
                             "reviews_carried": len(carried), "seconds": round(seconds, 1)},
                    source_refs=[{"document_id": doc.id, "page": 1, "role": "photo"}],
                    model_metadata=_meta(asked, reader_s, second)))
    audit.record(db, "photo.claims_checked", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"version": VERSION, "counts": n, "units": len(item["units"]), "statements": len(item["claims"]),
                        "reviews_carried": len(carried)},
                 actor=(asked or {}).get("meta", {}).get("model") or "system")
    return n


def _slim(s: dict | None) -> dict | None:
    if not s:
        return s
    return {k: ({kk: vv for kk, vv in v.items() if kk != "top"} if isinstance(v, dict) else v) for k, v in s.items()}


def _meta(asked: dict | None, reader: str | None, second: str | None) -> dict:
    """The models that actually answered: `model` the photo model (None when no photo question was asked), `reader` the
    model of the reading used, `second` the second model (None when it was not asked)."""
    m = (asked or {}).get("meta") or {}
    return {"provider": "ollama", "model": m.get("model"), "reader": reader, "second": second,
            "claims_version": VERSION, "check_version": cc.VERSION, "thresholds": TH["version"],
            "calls": m.get("calls"), "latency_s": m.get("latency_s")}


# ---------------------------------------------------------------- sets of photos
def _cond_results(content: dict, n: int) -> list[str]:
    """A photo's result on each of the statement's n conditions, in order ("shown", "differs", "nothing_seen",
    "unclear"); "unclear" where it has none (not in view, not asked)."""
    rs = [(x or {}).get("result") or "unclear" for x in content.get("result_conditions") or []]
    return (rs + ["unclear"] * n)[:n]


def set_findings(db: Session, claim_id: str) -> list[dict]:
    """Statements about several photos together: the verdict on the set once each photo of it has one. The rows of a
    photo out of the check (ev.INACTIVE: its reading failed, say) do not count: they stay live, unedited, but that
    photo is left out of its sets as it is of the rest (rules/evidence drops its own findings), so the set waits for
    it, or can't tell without it once its other photos are checked again."""
    q = select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "photo_claim",
                               AIOutput.review_status != "superseded")
    by_set: dict[str, list[AIOutput]] = {}
    out_of_check: dict[str, bool] = {}
    for o in db.scalars(q):
        c = o.content or {}
        if c.get("version") != VERSION or not c.get("set_key"):
            continue
        if o.document_id not in out_of_check:
            d = db.get(Document, o.document_id)
            out_of_check[o.document_id] = d is None or d.status in ev.INACTIVE
        if not out_of_check[o.document_id]:
            by_set.setdefault(c["set_key"], []).append(o)
    out = []
    for sk, outs in by_set.items():
        c0 = outs[0].content
        n = len(c0.get("conditions") or [])
        per = {o.document_id: o.content["verdict"] for o in outs}
        members = c0.get("set_members") or []
        pending = [m for m in members if m not in per]
        per_k = dict(per)
        per_c = {o.document_id: _cond_results(o.content, n) for o in outs}
        for k in c0.get("set_missing") or []:
            per_k[f"missing:{k}"] = "cannot_tell"  # a photo the text cites that is not in the file, or not one picture
            per_c[f"missing:{k}"] = ["unclear"] * n
        v = "set_pending" if pending else cc.settle_set(
            {"scope": c0.get("scope"), "assertion": c0.get("assertion"), "conditions": c0.get("conditions") or []},
            per_k, per_c)
        out.append({"set_key": sk, "quote": c0.get("quote"), "says": c0.get("says"), "scope": c0.get("scope"),
                    "assertion": c0.get("assertion"), "source": c0.get("source"), "photos": c0.get("set_photos"),
                    "members": members, "missing": c0.get("set_missing") or [], "pending": pending, "per_photo": per,
                    "verdict": v, "label": cc.VERDICT_LABEL.get(v, "Waiting for every photo"),
                    "outputs": [o.id for o in outs],
                    "refs": [r for o in outs for r in (o.source_refs or []) if r.get("role") == "photo"][:6]
                    + [r for r in (outs[0].source_refs or []) if r.get("role") == "text"]})
    return out
