"""Photo evidence (plan step 3, 19 Nov 2026): each photo of a claim with the texts that describe it and the verdict on
each claim ("Text says ... · Photo shows ..."), the requests to check a photo in full (opened, or "Check all"), and the
damage descriptions compared across documents."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import get_claim, j
from app.config import settings
from app.db import get_db
from app.models import AIOutput, Document, Job, User
from app.services import audit
from app.services import descriptions as ds
from app.services import evidence as ev
from app.services.auth import current_user
from app.vision import photo_claims as pc

router = APIRouter(prefix="/api", tags=["evidence"])


def _where(db: Session, d: Document, names: dict[str, str]) -> dict | None:
    s = d.source or {}
    if s.get("channel") != "figure":
        return None
    pid = s.get("parent_id")
    if pid and pid not in names:
        p = db.get(Document, pid)
        names[pid] = p.filename if p else ""
    return {"document_id": pid, "filename": names.get(pid), "page": s.get("page"), "bbox": s.get("bbox"),
            "k": s.get("k"), "caption": s.get("caption") or ""}


def _name(db: Session, did: str | None, names: dict[str, str]) -> str | None:
    if not did:
        return None
    if did not in names:
        d = db.get(Document, did)
        names[did] = d.filename if d else ""
    return names[did]


def claim_view(o: AIOutput, names: dict[str, str], db: Session) -> dict:
    c = o.content or {}
    src = dict(c.get("source") or {})
    did = src.get("document_id")
    _name(db, did, names)
    return {"output_id": o.id, "attribute": c.get("attribute"), "asserted": c.get("asserted"),
            "asserted_text": pc.asserted_text(c.get("attribute") or "", str(c.get("asserted") or "")),
            "component": c.get("component"), "component_label": pc.COMPONENT_LABEL.get(c.get("component") or "", None),
            "quote": c.get("quote"), "source": {**src, "document_name": names.get(did)} if did else src,
            "verdict": c.get("verdict"), "observed": c.get("observed"), "why": c.get("why"), "box": c.get("box"),
            "needs_review": o.needs_review and o.review_status == "unreviewed", "review_status": o.review_status,
            "refs": o.source_refs or []}


VERDICT_ORDER = {"not_supported": 0, "partly_supported": 1, "cannot_tell": 2, "supported": 3}


@router.get("/claims/{claim_id}/photo-evidence")
def photo_evidence(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_claim(db, claim_id)
    ix = ev.index(db, claim_id)
    names: dict[str, str] = {}
    waiting = {jb.document_id: jb.status for jb in db.scalars(select(Job).where(
        Job.claim_id == claim_id, Job.kind == "photo", Job.status.in_(("queued", "running"))))}
    photos = []
    totals = {"photos": ix.stats["photos"], "distinct": ix.stats["distinct"], "checked": 0, "tagged": 0,
              "not_checked": 0, "claims": 0, **{v: 0 for v in pc.VERDICTS}}
    for g in ix.groups:
        obs = ev.latest(db, g.primary.id)
        c = (obs.content or {}) if obs is not None else {}
        check = c.get("check") or ("v3" if obs is not None else None)
        outs = db.scalars(select(AIOutput).where(AIOutput.document_id == g.primary.id,
                                                 AIOutput.output_type == "photo_claim",
                                                 AIOutput.review_status != "superseded")).all()
        claims = sorted((claim_view(o, names, db) for o in outs),
                        key=lambda x: (VERDICT_ORDER.get(x["verdict"], 4), x["attribute"] or ""))
        counts = pc.summary(claims)
        totals["checked" if check == "full" else "tagged" if check == "tag" else "not_checked"] += 1
        totals["claims"] += len(claims)
        for k, n in counts.items():
            totals[k] += n
        photos.append({
            "document_id": g.primary.id, "filename": g.primary.filename, "numbers": sorted(g.keys),
            "where": _where(db, g.primary, names),
            "copies": [{"document_id": d.id, "filename": d.filename, "how": h, "where": _where(db, d, names)}
                       for d, h in g.copies],
            "check": check, "subject": c.get("subject"), "summary": c.get("summary"),
            "image_quality": c.get("image_quality"), "framing": c.get("framing"),
            "components": c.get("components") or [], "observations": c.get("observations") or [],
            "texts": [{**t.source(), "document_name": _name(db, t.document_id, names)} for t in g.texts],
            "claims": claims, "counts": counts,
            "stale": check == "full" and c.get("claims_fingerprint") != g.fingerprint(g.primary.id),
            "job": waiting.get(g.primary.id)})
    photos.sort(key=lambda p: (-(p["counts"]["not_supported"] + p["counts"]["partly_supported"]), -len(p["texts"]),
                               p["filename"]))
    return j({"photos": photos, "totals": totals, "refs": {"unlinked": ix.stats["refs_unlinked"],
                                                           "ambiguous": ix.stats["refs_ambiguous"]},
              "texts": ix.stats["texts"], "version": ev.VERSION,
              "mode": "v4" if settings.photo_check == "v4" else "v3"})


OFF = ("Claim-by-claim photo checks are not switched on (PHOTO_CHECK is v3): a photo job would only repeat its "
       "photo-v3 analysis.")


def _queue(db: Session, d: Document, user: User, why: str, priority: int) -> Job:
    last = ev.latest(db, d.id)
    full = (last.content or {}).get("check") == "full" if last is not None else False
    jb = ev.queue_check(db, d, recheck=full, priority=priority)
    audit.record(db, "photo.check_requested", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id,
                 after={"why": why, "job_kind": "photo"})
    return jb


@router.post("/documents/{document_id}/photo-check")
def check_photo(document_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """A full check for a photo someone opened (the quick tag, or new text since its check)."""
    if settings.photo_check != "v4":
        raise HTTPException(409, OFF)
    d = db.get(Document, document_id)
    if d is None or d.kind != "image":
        raise HTTPException(404, "Photo not found")
    g = ev.index(db, d.claim_id).group_of(d.id)
    target = g.primary if g is not None and g.how(d.id) == "same" else d
    jb = _queue(db, target, user, "opened", ev.OPEN_PRIORITY)
    db.commit()
    return {"queued": True, "document_id": target.id, "job_id": jb.id}


@router.get("/claims/{claim_id}/descriptions")
def damage_descriptions(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """What each document says about each area and part (services/descriptions.py: rules only, no model) and where
    the documents, or a photo and its text, differ."""
    get_claim(db, claim_id)
    return j(ds.build(db, claim_id))


@router.post("/claims/{claim_id}/photo-check-all")
def check_all(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Check in full every photo that so far has only its quick tag (or an older photo-v3 analysis)."""
    if settings.photo_check != "v4":
        raise HTTPException(409, OFF)
    get_claim(db, claim_id)
    n = 0
    for g in ev.index(db, claim_id).groups:
        for d in [g.primary] + [c for c, h in g.copies if h == "crop"]:
            last = ev.latest(db, d.id)
            if last is None or (last.content or {}).get("check") != "full":
                _queue(db, d, user, "check all", ev.OPEN_PRIORITY + 4)
                n += 1
    db.commit()
    return {"queued": n}
