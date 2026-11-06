from __future__ import annotations

import filetype
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import get_claim, j
from app.db import get_db, new_id
from app.models import AIOutput, Document, Page, User
from app.services import audit, storage, workflow
from app.services.auth import current_user, require
from app.services.jobs import enqueue
from app.services.pipeline import route
from app.vision.schemas import DOC_LABELS, DOC_TYPES

router = APIRouter(tags=["documents"])
MAX_BYTES = 60 * 1024 * 1024
ALLOWED = {"application/pdf": "pdf", "image/jpeg": "image", "image/png": "image", "image/webp": "image", "image/tiff": "image",
           "image/heic": "image", "image/bmp": "image"}


def doc_view(d: Document, cls: AIOutput | None = None) -> dict:
    return {"id": d.id, "claim_id": d.claim_id, "filename": d.filename, "size": d.size, "kind": d.kind, "mime": d.mime,
            "pages": d.page_count, "status": d.status, "status_detail": d.status_detail, "duplicate_of": d.duplicate_of,
            "doc_type": d.effective_type, "doc_type_label": DOC_LABELS.get(d.effective_type or "", "Unclassified"),
            "machine_doc_type": d.doc_type, "doc_type_corrected": d.doc_type_corrected,
            "doc_type_confidence": d.doc_type_confidence, "ocr_used": d.ocr_used, "uploaded_at": j(d.uploaded_at),
            "classification": cls.content if cls else None, "classification_output_id": cls.id if cls else None,
            "classification_needs_review": bool(cls and cls.needs_review and cls.review_status == "unreviewed"),
            "meta": d.meta, "thumb": f"/files/documents/{d.id}/thumb/1" if d.page_count else None}


@router.post("/api/claims/{claim_id}/documents")
async def upload(claim_id: str, files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                 user: User = Depends(require("document.upload"))):
    claim = get_claim(db, claim_id)
    if claim.locked:
        raise HTTPException(423, "Claim is closed and locked")
    out = []
    existing = {d.sha256: d for d in claim.documents}
    for f in files:
        data = await f.read()
        if not data:
            continue
        if len(data) > MAX_BYTES:
            raise HTTPException(413, f"{f.filename} is larger than 60 MB")
        kind = filetype.guess(data)
        mime = kind.mime if kind else (f.content_type or "")
        if mime not in ALLOWED:
            raise HTTPException(415, f"{f.filename}: unsupported type {mime or 'unknown'} (PDF or image expected)")
        sha, rel = storage.save_original(data, f.filename or "upload")
        dup = existing.get(sha)
        d = Document(id=new_id("DOC"), claim_id=claim_id, filename=(f.filename or "upload")[:250], sha256=sha, mime=mime,
                     size=len(data), kind=ALLOWED[mime], storage_path=rel, uploaded_by=user.id,
                     status="duplicate" if dup else "uploaded", duplicate_of=dup.id if dup else None,
                     status_detail=f"Identical to {dup.filename}" if dup else None)
        db.add(d)
        db.flush()
        existing.setdefault(sha, d)
        audit.record(db, "document.uploaded", user=user, claim_id=claim_id, entity="document", entity_id=d.id,
                     after={"filename": d.filename, "sha256": sha, "size": d.size, "duplicate_of": d.duplicate_of})
        if not dup:
            enqueue(db, "ingest", claim_id, d.id, message="Waiting to read pages", priority=3)
        out.append(doc_view(d))
    workflow.refresh(db, claim_id)
    db.commit()
    return out


def _latest_cls(db: Session, doc_ids: list[str]) -> dict[str, AIOutput]:
    res = {}
    if doc_ids:
        for o in db.scalars(select(AIOutput).where(AIOutput.document_id.in_(doc_ids), AIOutput.output_type == "classification",
                                                   AIOutput.review_status != "superseded")):
            res[o.document_id] = o
    return res


@router.get("/api/claims/{claim_id}/documents")
def list_docs(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    docs = db.scalars(select(Document).where(Document.claim_id == claim_id).order_by(Document.uploaded_at)).all()
    cls = _latest_cls(db, [d.id for d in docs])
    return [doc_view(d, cls.get(d.id)) for d in docs]


@router.get("/api/documents/{doc_id}")
def get_doc(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    v = doc_view(d, _latest_cls(db, [d.id]).get(d.id))
    v["page_list"] = [{"number": p.number, "width": p.width, "height": p.height, "source": p.source,
                       "image": f"/files/documents/{d.id}/pages/{p.number}", "lines": p.lines or []} for p in d.pages]
    return v


class TypeFix(BaseModel):
    doc_type: str
    reason: str


@router.patch("/api/documents/{doc_id}/type")
def correct_type(doc_id: str, body: TypeFix, db: Session = Depends(get_db), user: User = Depends(require("intake.review"))):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    if body.doc_type not in DOC_TYPES:
        raise HTTPException(400, "Unknown document type")
    before = d.effective_type
    d.doc_type_corrected = body.doc_type
    cls = _latest_cls(db, [d.id]).get(d.id)
    if cls:
        cls.review_status = "corrected"
        cls.reviewer_metadata = {"by": user.name, "user_id": user.id, "reason": body.reason, "corrected_to": body.doc_type}
    audit.record(db, "document.type_corrected", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id,
                 before={"doc_type": before, "machine": d.doc_type}, after={"doc_type": body.doc_type}, reason=body.reason)
    if before != body.doc_type:
        d.status = "processing"
        route(db, d)
    workflow.refresh(db, d.claim_id)
    db.commit()
    return doc_view(d, cls)


@router.post("/api/documents/{doc_id}/reprocess")
def reprocess(doc_id: str, db: Session = Depends(get_db), user: User = Depends(require("job.retry"))):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    d.status = "uploaded"
    enqueue(db, "ingest", d.claim_id, d.id, message="Re-processing requested", priority=3)
    audit.record(db, "document.reprocess", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id)
    workflow.refresh(db, d.claim_id)
    db.commit()
    return {"ok": True}


def _file(rel: str, media: str | None = None) -> FileResponse:
    p = storage.abs_path(rel)
    if not p.exists():
        raise HTTPException(404, "File missing")
    return FileResponse(p, media_type=media, headers={"Cache-Control": "private, max-age=3600"})


@router.get("/files/documents/{doc_id}/original")
def original(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    audit.record(db, "document.downloaded", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id)
    db.commit()
    return _file(d.storage_path, d.mime)


@router.get("/files/documents/{doc_id}/pages/{n}")
def page_image(doc_id: str, n: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    p = db.scalars(select(Page).where(Page.document_id == doc_id, Page.number == n)).first()
    if not p:
        raise HTTPException(404, "Page not found")
    return _file(p.image_path)


@router.get("/files/documents/{doc_id}/thumb/{n}")
def thumb(doc_id: str, n: int, user: User = Depends(current_user)):
    return _file(f"derived/{doc_id}/t{n}.jpg", "image/jpeg")
