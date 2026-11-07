from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import get_claim, j
from app.db import get_db
from app.models import PACKET, AIOutput, Document, User
from app.services import audit, intake, segments, storage, workflow
from app.services.auth import current_user, require
from app.services.docs import children, first_page, ordered, page_of, pages_of
from app.services.jobs import enqueue
from app.services.pipeline import enqueue_classify, route
from app.vision.schemas import ALL_TYPES, TYPE_LABELS

router = APIRouter(tags=["documents"])
MAX_BYTES = intake.MAX_BYTES


def doc_view(d: Document, cls: AIOutput | None = None, seg: AIOutput | None = None) -> dict:
    first = first_page(d)
    t = d.effective_type
    return {"id": d.id, "claim_id": d.claim_id, "filename": d.filename, "size": d.size, "kind": d.kind, "mime": d.mime,
            "pages": d.page_count, "status": d.status, "status_detail": d.status_detail, "duplicate_of": d.duplicate_of,
            "doc_type": t, "doc_type_label": "Split file" if t == PACKET else TYPE_LABELS.get(t or "", "Unclassified"),
            "has_copy": d.kind in intake.COPY_KINDS and bool((d.meta or {}).get("copy")),
            "machine_doc_type": d.doc_type, "doc_type_corrected": d.doc_type_corrected,
            "doc_type_confidence": d.doc_type_confidence, "ocr_used": d.ocr_used, "uploaded_at": j(d.uploaded_at),
            "classification": cls.content if cls else None, "classification_output_id": cls.id if cls else None,
            "classification_needs_review": bool(cls and cls.needs_review and cls.review_status == "unreviewed"),
            "meta": d.meta, "thumb": f"/files/documents/{d.id}/thumb/{first}" if d.page_count else None,
            # child documents: a page range of a split file (segment) or a file that came attached to an email
            "parent_id": d.parent_id, "page_from": d.page_from, "page_to": d.page_to, "first_page": first,
            "is_segment": d.is_segment, "source": d.source, "active": d.active,
            "segmentation": seg.content if seg else None, "segmentation_output_id": seg.id if seg else None,
            "segmentation_needs_review": bool(seg and seg.needs_review and seg.review_status == "unreviewed")}


@router.post("/api/claims/{claim_id}/documents")
async def upload(claim_id: str, files: list[UploadFile] = File(...), db: Session = Depends(get_db),
                 user: User = Depends(require("document.upload"))):
    claim = get_claim(db, claim_id)
    if claim.locked:
        raise HTTPException(423, "Claim is closed and locked")
    batch = []  # every file is checked before any is filed, so one unsupported file files none
    for f in files:
        data = await f.read()
        if not data:
            continue
        if len(data) > MAX_BYTES:
            raise HTTPException(413, f"{f.filename} is larger than 60 MB")
        try:
            batch.append((f.filename or "upload", data, intake.sniff(data, f.filename or "", f.content_type)))
        except intake.Unsupported as e:
            raise HTTPException(415, f"{f.filename}: {e}") from None
    pool = intake.dedupe_pool(db, claim_id)
    out = [doc_view(intake.register(db, claim, name, data, user=user, sniffed=sniffed, pool=pool)) for name, data, sniffed in batch]
    workflow.refresh(db, claim_id)
    db.commit()
    return out


def _latest_cls(db: Session, doc_ids: list[str], kind: str = "classification") -> dict[str, AIOutput]:
    res = {}
    if doc_ids:
        for o in db.scalars(select(AIOutput).where(AIOutput.document_id.in_(doc_ids), AIOutput.output_type == kind,
                                                   AIOutput.review_status != "superseded").order_by(AIOutput.created_at)):
            res[o.document_id] = o
    return res


@router.get("/api/claims/{claim_id}/documents")
def list_docs(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Files in upload order, each followed by the documents found inside it (segments by page, attachments)."""
    docs = ordered(list(db.scalars(select(Document).where(Document.claim_id == claim_id).order_by(Document.uploaded_at))))
    ids = [d.id for d in docs]
    cls, seg = _latest_cls(db, ids), _latest_cls(db, ids, "segmentation")
    return [doc_view(d, cls.get(d.id), seg.get(d.id)) for d in docs]


@router.get("/api/documents/{doc_id}")
def get_doc(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    v = doc_view(d, _latest_cls(db, [d.id]).get(d.id), _latest_cls(db, [d.id], "segmentation").get(d.id))
    # a segment shows its parent's pages with their real numbers, so citations (p57:L3) open the right page
    v["page_list"] = [{"number": p.number, "width": p.width, "height": p.height, "source": p.source,
                       "image": f"/files/documents/{d.id}/pages/{p.number}", "lines": p.lines or []} for p in pages_of(db, d)]
    if d.parent_id:
        parent = db.get(Document, d.parent_id)
        v["parent"] = {"id": parent.id, "filename": parent.filename, "pages": parent.page_count} if parent else None
    kids = children(db, d)
    if kids:
        v["children"] = [{"id": k.id, "filename": k.filename, "kind": k.kind, "doc_type": k.effective_type, "status": k.status,
                          "page_from": k.page_from, "page_to": k.page_to} for k in kids]
    return v


class TypeFix(BaseModel):
    doc_type: str
    reason: str


@router.patch("/api/documents/{doc_id}/type")
def correct_type(doc_id: str, body: TypeFix, db: Session = Depends(get_db), user: User = Depends(require("intake.review"))):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    if body.doc_type not in ALL_TYPES:
        raise HTTPException(400, "Unknown document type")
    if d.status in ("retired", "duplicate"):
        raise HTTPException(409, "This document is no longer active")
    before = d.effective_type
    d.doc_type_corrected = body.doc_type
    cls = _latest_cls(db, [d.id]).get(d.id)
    if cls:
        cls.review_status = "corrected"
        cls.reviewer_metadata = {"by": user.name, "user_id": user.id, "reason": body.reason, "corrected_to": body.doc_type}
    seg = _latest_cls(db, [d.id], "segmentation").get(d.id)
    if before == PACKET:  # "treat as one document": the parts are retired and the whole file is read as one
        n = segments.retire_children(db, d, f"Treated as one document by {user.name}: {body.reason}", user=user)
        if seg:
            seg.review_status = "rejected"
            seg.reviewer_metadata = {"by": user.name, "user_id": user.id, "reason": body.reason, "action": "treat_as_one"}
        audit.record(db, "document.split_undone", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id,
                     before={"parts": n}, after={"doc_type": body.doc_type}, reason=body.reason)
        enqueue(db, "crosscheck", d.claim_id, message="Re-running rules after the split was undone")
    audit.record(db, "document.type_corrected", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id,
                 before={"doc_type": before, "machine": d.doc_type}, after={"doc_type": body.doc_type}, reason=body.reason)
    if before != body.doc_type:
        d.status, d.status_detail = "processing", None
        route(db, d)
    workflow.refresh(db, d.claim_id)
    db.commit()
    return doc_view(d, cls, seg)


@router.post("/api/documents/{doc_id}/reprocess")
def reprocess(doc_id: str, db: Session = Depends(get_db), user: User = Depends(require("job.retry"))):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    if d.status == "retired":
        raise HTTPException(409, "This part was replaced; re-process the file it came from")
    if d.is_segment:  # no bytes of its own: classify and extract its page range again
        d.status, d.status_detail = "processing", None
        enqueue_classify(db, d)
    else:  # a split file is split afresh: its current parts are retired now, new ones come from the new reading
        if d.kind != "email":  # an email keeps its attachments; reading it again files only attachments not yet filed
            segments.retire_children(db, d, "The file is being re-processed", user=user)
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


@router.get("/files/documents/{doc_id}/copy")
def reading_copy(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """The PDF reading copy of an email, spreadsheet or Word file (what the viewer shows and citations point at)."""
    d = db.get(Document, doc_id)
    rel = (d.meta or {}).get("copy") if d and d.kind in intake.COPY_KINDS else None
    if not rel:
        raise HTTPException(404, "No reading copy")
    audit.record(db, "document.downloaded", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id,
                 after={"file": "reading_copy"})
    db.commit()
    return _file(rel, "application/pdf")


@router.get("/files/documents/{doc_id}/pages/{n}")
def page_image(doc_id: str, n: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Document, doc_id)
    p = page_of(db, d, n) if d else None  # a segment's pages live on its parent, under their real numbers
    if not p:
        raise HTTPException(404, "Page not found")
    return _file(p.image_path)


@router.get("/files/documents/{doc_id}/thumb/{n}")
def thumb(doc_id: str, n: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Document, doc_id)
    if d and d.is_segment:
        if not (d.page_from <= n <= (d.page_to or d.page_from)):
            raise HTTPException(404, "Page not found")
        doc_id = d.parent_id
    return _file(f"derived/{doc_id}/t{n}.jpg", "image/jpeg")
