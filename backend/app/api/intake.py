"""Claim Intake (PRD v2.1 §7): bulk upload by claim number, the mailbox poller status and the Ambiguous Intake queue."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import j
from app.api.documents import _latest_cls, doc_view
from app.db import get_db, now
from app.intake import claimno
from app.models import PACKET, Claim, Document, IntakeItem, User
from app.services import audit, intake, workflow
from app.modules.intake import mailbox, prefill
from app.services.auth import current_user, require

router = APIRouter(prefix="/api/intake", tags=["intake"])


# ---------- bulk upload (§7.2) ----------

@router.post("/bulk")
async def bulk(claim_number: str = Form(...), files: list[UploadFile] = File(...), db: Session = Depends(get_db),
               user: User = Depends(require("document.upload"))):
    """The claim number is the only manual input. Always answers 200 with an outcome per file."""
    batch = [(f.filename or "upload", await f.read(), f.content_type) for f in files]
    if not batch:
        raise HTTPException(400, "Add at least one file")
    return intake.bulk_upload(db, claim_number, batch, user)


# ---------- Create New Claim: the dropped documents are read before the claim exists (services/prefill.py) ----------

async def _staged(files: list[UploadFile]) -> list[tuple[str, bytes, tuple[str, str]]]:
    """The upload's checks (60 MB, a readable kind): one unsupported file stages none."""
    batch = []
    for f in files:
        data = await f.read()
        if not data:
            continue
        if len(data) > intake.MAX_BYTES:
            raise HTTPException(413, f"{f.filename} is larger than 60 MB")
        try:
            batch.append((f.filename or "upload", data, intake.sniff(data, f.filename or "", f.content_type)))
        except intake.Unsupported as e:
            raise HTTPException(415, f"{f.filename}: {e}") from None
    if not batch:
        raise HTTPException(400, "Add at least one file")
    return batch


def _session(token: str, user: User) -> dict:
    s = prefill.load(token)
    if s is None or s.get("user_id") != user.id:
        raise HTTPException(404, "This reading has expired: drop the files again")
    return s


def _taken(db: Session):
    return lambda cid: db.get(Claim, cid) is not None


@router.post("/prefill")
async def prefill_start(files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                        user: User = Depends(require("claim.create"))):
    """Stage and read the files dropped on Create New Claim. Nothing is created: no claim, document, job or audit row
    until Create Claim. Answers at once; the reading goes on in the background (poll GET /prefill/{token})."""
    batch = await _staged(files)
    try:
        s = prefill.create(user.id, batch)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return prefill.view(s, _taken(db))


@router.post("/prefill/{token}/files")
async def prefill_add(token: str, files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                      user: User = Depends(require("claim.create"))):
    _session(token, user)
    batch = await _staged(files)
    try:
        s = prefill.add(token, batch)
    except KeyError:
        raise HTTPException(404, "This reading has expired: drop the files again") from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return prefill.view(s, _taken(db))


@router.get("/prefill/{token}")
def prefill_get(token: str, db: Session = Depends(get_db), user: User = Depends(require("claim.create"))):
    return prefill.view(_session(token, user), _taken(db))


@router.delete("/prefill/{token}/files/{key}")
def prefill_remove(token: str, key: str, db: Session = Depends(get_db), user: User = Depends(require("claim.create"))):
    _session(token, user)
    s = prefill.remove_file(token, key)
    if s is None:
        raise HTTPException(404, "This reading has expired: drop the files again")
    return prefill.view(s, _taken(db))


@router.delete("/prefill/{token}")
def prefill_drop(token: str, db: Session = Depends(get_db), user: User = Depends(require("claim.create"))):
    """The form was cleared or left: the staged copies go and a waiting scan job is skipped."""
    s = prefill.load(token)
    if s is not None and s.get("user_id") == user.id:
        prefill.cancel_scan(db, token)
        db.commit()
        prefill.drop(token)
    return {"ok": True}


@router.get("/prefill/{token}/pages/{key}/{n}")
def prefill_page(token: str, key: str, n: int, user: User = Depends(require("claim.create"))):
    """A read page's image, for the field's source view."""
    _session(token, user)
    p = prefill.page_image(token, key, n)
    if p is None:
        raise HTTPException(404, "Page not found")
    return FileResponse(p, headers={"Cache-Control": "private, max-age=600"})


def _action_reason(d: Document, cls) -> tuple[str, str] | None:
    """(kind, message) when a filed document needs a person: failed, duplicate, unclassified or unreadable."""
    if d.status == "failed":
        return "failed", d.status_detail or "Processing failed"
    if d.status == "duplicate":
        return "duplicate", d.status_detail or "Identical to a file already in the claim"
    if d.status in ("processed", "needs_review") and d.effective_type in (None, "other"):
        return "unclassified", "Type not recognised: choose it on the document"
    if d.status in ("processed", "needs_review") and d.page_count == 0 and d.kind in ("pdf", "image"):
        return "unreadable", "No readable pages"
    if cls is not None and cls.needs_review and cls.review_status == "unreviewed":
        return "unclassified", "The type is uncertain: confirm it on the document"
    return None


@router.get("/claims/{claim_id}/progress")
def progress(claim_id: str, since: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """How far reading has got for the files of a batch, and which of them need a person (exceptions only)."""
    if not db.get(Claim, claim_id):
        raise HTTPException(404, f"Claim {claim_id} not found")
    q = select(Document).where(Document.claim_id == claim_id, Document.status != "retired")
    if since:
        try:
            q = q.where(Document.uploaded_at >= datetime.fromisoformat(since))
        except ValueError:
            raise HTTPException(400, "Bad since") from None
    docs = [d for d in db.scalars(q.order_by(Document.uploaded_at)) if d.effective_type != PACKET]
    cls = _latest_cls(db, [d.id for d in docs])
    pending = sum(d.status in ("uploaded", "processing") for d in docs)
    needs = []
    for d in docs:
        r = _action_reason(d, cls.get(d.id))
        if r:
            needs.append({"document_id": d.id, "filename": d.filename, "kind": r[0], "message": r[1],
                          "doc_type_label": doc_view(d, cls.get(d.id))["doc_type_label"]})
    return {"claim_id": claim_id, "total": len(docs), "pending": pending, "done": len(docs) - pending, "needs_action": needs}


# ---------- mail poller (§7.1) ----------

@router.get("/status")
def mail_status(db: Session = Depends(get_db), user: User = Depends(current_user)):
    counts = {}
    for it in db.scalars(select(IntakeItem)):
        counts[it.status] = counts.get(it.status, 0) + 1
    return {**mailbox.status(), "items": counts, "ambiguous": counts.get("ambiguous", 0)}


@router.post("/scan")
def scan(user: User = Depends(require("document.upload"))):
    """Poll the mailbox once now (the demo's "Check inbox now")."""
    return mailbox.poll_once()


# ---------- Ambiguous Intake queue ----------

def _item(it: IntakeItem, db: Session | None = None) -> dict:
    return {"id": it.id, "channel": it.channel, "status": it.status, "reason": it.reason, "sender": it.sender,
            "recipients": it.recipients, "subject": it.subject, "received_at": j(it.received_at), "message_id": it.message_id,
            "body_excerpt": it.body_excerpt, "attachments": it.attachments or [], "candidates": it.candidates or [],
            "claim_id": it.claim_id, "document_id": it.document_id, "decided_at": j(it.decided_at),
            "created_at": j(it.created_at)}


@router.get("/items")
def items(status: str = "ambiguous", limit: int = 100, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(IntakeItem).order_by(IntakeItem.created_at.desc()).limit(min(limit, 300))
    if status != "all":
        q = q.where(IntakeItem.status == status)
    return [_item(i) for i in db.scalars(q)]


def _open(db: Session, item_id: str) -> IntakeItem:
    it = db.get(IntakeItem, item_id)
    if not it:
        raise HTTPException(404, "Intake item not found")
    if it.status != "ambiguous":
        raise HTTPException(409, f"This item was already {it.status}")
    return it


class Assign(BaseModel):
    claim_id: str
    reason: str


class Create(BaseModel):
    claim_id: str | None = None
    reason: str


class Discard(BaseModel):
    reason: str


def _need_reason(reason: str) -> str:
    if not (reason or "").strip():
        raise HTTPException(400, "A reason is required")
    return reason.strip()


def _decide(db: Session, it: IntakeItem, claim: Claim, user: User, action: str, reason: str, created: bool) -> dict:
    doc = intake.item_file(db, it, claim, user)
    it.status, it.claim_id, it.document_id, it.decided_by, it.decided_at = "assigned", claim.id, doc.id, user.id, now()
    audit.record(db, f"intake.{action}", user=user, claim_id=claim.id, entity="intake_item", entity_id=it.id,
                 before={"status": "ambiguous"}, after={"status": "assigned", "claim_id": claim.id, "document_id": doc.id,
                                                       "claim_created": created, "subject": it.subject}, reason=reason)
    submitted = intake.auto_submit(db, claim, user=user, source="intake queue")
    workflow.refresh(db, claim.id)
    db.commit()
    return {"ok": True, "claim_id": claim.id, "document_id": doc.id, "claim_created": created, "submitted": submitted}


@router.post("/items/{item_id}/assign")
def assign(item_id: str, body: Assign, db: Session = Depends(get_db), user: User = Depends(require("intake.review"))):
    reason = _need_reason(body.reason)
    it = _open(db, item_id)
    claim, _ = intake.open_claim(db, claimno.normalise(body.claim_id), user, note="", create=False)
    return _decide(db, it, claim, user, "assigned", reason, False)


@router.post("/items/{item_id}/create-claim")
def create_claim_for(item_id: str, body: Create, db: Session = Depends(get_db), user: User = Depends(require("intake.review"))):
    reason = _need_reason(body.reason)
    it = _open(db, item_id)
    cid = claimno.normalise(body.claim_id or "") or (it.candidates or [{}])[0].get("claim_id") or None
    if cid and not claimno.valid_format(cid):
        raise HTTPException(400, "Enter the claim number, for example CLM-78452")
    if cid and db.get(Claim, cid):
        raise HTTPException(409, f"{cid} already exists: assign the item to it instead")
    from app.api import claims as claims_api

    made = claims_api.create_claim(claims_api.ClaimIn(
        id=cid, description=f"Provisional claim created from intake item: {it.subject or 'upload'}"), db, user)
    return _decide(db, it, db.get(Claim, made["id"]), user, "claim_created", reason, True)


@router.post("/items/{item_id}/discard")
def discard(item_id: str, body: Discard, db: Session = Depends(get_db), user: User = Depends(require("intake.review"))):
    reason = _need_reason(body.reason)
    it = _open(db, item_id)  # the original stays in storage; nothing is deleted
    it.status, it.decided_by, it.decided_at = "discarded", user.id, now()
    audit.record(db, "intake.discarded", user=user, entity="intake_item", entity_id=it.id, before={"status": "ambiguous"},
                 after={"status": "discarded", "subject": it.subject, "sender": it.sender}, reason=reason)
    db.commit()
    return {"ok": True}
