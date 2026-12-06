from __future__ import annotations

import re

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
from app.services.docs import children, first_page, ordered, page_of, pages_of, pdf_path
from app.services.jobs import enqueue
from app.services.pipeline import enqueue_classify, route
from app.config import settings
from app.vision import form as formmod
from app.vision import pagetext
from app.vision.document import DocContent, Line
from app.vision.document import Page as VPage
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


def shown_lines(lines: list[dict] | None, rot: tuple[int, float] | None) -> list[dict]:
    """Stored lines with their boxes in the frame the page image is shown in (cite-v1). Text-layer rows were stored
    in the PDF's unrotated frame, so on a page the PDF turns they are moved; OCR rows (conf set) were read from the
    shown image and stay. The stored rows are not changed."""
    if not rot:
        return lines or []
    r, k = rot
    return [{**ln, "bbox": pagetext.shown_box(ln["bbox"], r, k)} if ln.get("conf") is None and ln.get("bbox") else ln
            for ln in lines or []]


@router.get("/api/documents/{doc_id}")
def get_doc(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    v = doc_view(d, _latest_cls(db, [d.id]).get(d.id), _latest_cls(db, [d.id], "segmentation").get(d.id))
    # a segment shows its parent's pages with their real numbers, so citations (p57:L3) open the right page
    rots = pagetext.rotations(pdf_path(db, d)) if d.kind != "image" else {}
    v["page_list"] = [{"number": p.number, "width": p.width, "height": p.height, "source": p.source,
                       "image": f"/files/documents/{d.id}/pages/{p.number}", "lines": shown_lines(p.lines, rots.get(p.number))}
                      for p in pages_of(db, d)]
    if d.parent_id:
        parent = db.get(Document, d.parent_id)
        v["parent"] = {"id": parent.id, "filename": parent.filename, "pages": parent.page_count} if parent else None
    kids = children(db, d)
    if kids:
        v["children"] = [{"id": k.id, "filename": k.filename, "kind": k.kind, "doc_type": k.effective_type, "status": k.status,
                          "page_from": k.page_from, "page_to": k.page_to} for k in kids]
    if d.kind == "image":  # context-v1: the photo-log entry suggested for this photo (a reviewer accepts or rejects it)
        from app.modules.photos import photolog

        o = photolog.asked(db, d.claim_id).get(d.id)
        if o is not None and (o.content or {}).get("key"):
            v["photo_log"] = {"output_id": o.id, "key": o.content["key"], "entry": o.content.get("entry"),
                              "p": (o.content.get("p") or {}).get(o.content.get("letter") or "", None),
                              "review_status": o.review_status, "refs": o.source_refs or []}
    return v


def _box(s: str | None) -> list[float] | None:
    try:
        b = [float(x) for x in (s or "").split(",")]
    except ValueError:
        return None
    return b if len(b) == 4 else None


@router.get("/api/documents/{doc_id}/cite")
def cite(doc_id: str, page: int, value: str | None = None, lines: str | None = None, box: str | None = None,
         db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Where a cited value is printed on one page (vision/pagetext.py, cite-v1), for the evidence viewer: the cited
    lines' boxes in the shown frame and their text without reprinted words; on a drawing (a floor-plan sketch), the
    label's own box, the labels around it and a one-line description. Read again from the PDF's text layer by rules;
    nothing stored changes. `lines`: cited line ids, comma-separated; `box`: a cited box when there are no lines."""
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    pg = page_of(db, d, page)
    if pg is None:
        raise HTTPException(404, "Page not found")
    path = pdf_path(db, d)
    rot = pagetext.rotations(path).get(page)
    stored = shown_lines(pg.lines, rot)
    by_id = {ln.get("id"): ln for ln in stored}
    ids = [x for x in (lines or "").split(",") if x in by_id]
    raw_box = _box(box)
    hints = [by_id[i]["bbox"] for i in ids if by_id[i].get("bbox")]
    if not hints and raw_box:
        hints = [pagetext.shown_box(raw_box, *rot) if rot and pg.source == "text" else [round(v, 4) for v in raw_box]]
    pt = pagetext.read(path, page) if path and pg.source == "text" else None
    clean = pagetext.clean_lines(pt, pg.lines or [], ids) if pt else {}
    out = {"version": pagetext.VERSION, "page": page, "rotation": rot[0] if rot else 0, "reprints_dropped": pt.dropped if pt else 0,
           "lines": [{"id": i, "box": by_id[i].get("bbox"), "text": clean.get(i, by_id[i].get("text") or "")} for i in ids],
           "boxes": hints, "drawing": None, "match": None, "near": [], "describe": None}
    if settings.form_check and pg.source == "text" and not rot and ids and value:
        _form_pieces(out, d, pg, path, value)
    drawing = pt.drawing if pt and pt.words else pagetext.drawing_page({"lines": pg.lines})
    if not drawing:
        return out
    if pt and pt.words:
        m = pagetext.locate(pt, value, hints)
        out["drawing"] = {"kind": pt.kind, "label": pagetext.kind_label(pt), "title": pt.title}
        out["describe"] = pagetext.describe(pt, m)
        if m:
            out["match"] = {"text": " ".join(w.text for w in m.words), "label": m.label.text, "how": m.how,
                            "box": [round(v, 4) for v in m.box]}
            out["near"] = [{"text": lab.text, "box": [round(v, 4) for v in lab.box]} for lab in pagetext.nearby(pt, m)]
            out["boxes"] = [out["match"]["box"]]
    else:  # a scanned drawing: what OCR read is all there is
        out["drawing"] = {"kind": "drawing", "label": "drawing", "title": None}
        out["describe"] = f"A drawing, p. {page}"
    return out


def _form_pieces(out: dict, d: Document, pg, path, value: str) -> None:
    """form-v1: a stored line that crosses box edges on a form ("DATE OF BIRTH | FEIN | ... | Provo, UT 84604") is
    shown as the piece that holds the value, with its box's label; `piece` carries that piece's own box. Read again
    from the PDF by rules; nothing stored changes, and a page that is not a readable form keeps its lines as they are."""
    lines = [Line(x["id"], x["page"], x["text"], tuple(x["bbox"]), x.get("conf")) for x in pg.lines or []]
    dc = DocContent("pdf", [VPage(pg.number, pg.width, pg.height, None, pg.source, lines)], path=path)
    match = as_printed(value, [ln["text"] for ln in out["lines"]])
    for ln in out["lines"]:
        try:
            got = formmod.box_text(dc, ln["id"], match)
        except Exception:  # noqa: BLE001  (a view aid must never break the viewer)
            got = None
        if got:
            text, box, label = got
            ln["piece"] = {"text": text, "box": box, "label": label, "version": formmod.VERSION}
            ln["text"] = f"{label}: {text}" if label else text


_BARE_NUMBER = re.compile(r"(?<![\d,.])\d{4,}(?![\d,])")


def as_printed(value: str, texts: list[str]) -> str:
    """A stored amount "10000" is printed "$10,000", which the box match reads as the words "10" and "000"; spell it
    the way the cited lines print it, so the box that holds the amount is marked too (a peril's deductible: "Water
    damage | $10,000"). Only for the viewer's match: nothing stored changes, and a number printed without separators
    (a ZIP, a year, a policy number) is left as it is."""
    printed = " ".join(texts)

    def one(m: re.Match) -> str:
        s = f"{int(m.group()):,}"
        return s if s in printed else m.group()

    return _BARE_NUMBER.sub(one, value)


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


class NotACopy(BaseModel):
    reason: str


@router.post("/api/documents/{doc_id}/page-copy/dismiss")
def page_copy_dismiss(doc_id: str, body: NotACopy, db: Session = Depends(get_db),
                      user: User = Depends(require("intake.review"))):
    """A reviewer says this picture is not a copy of the page the machine linked (context-v1). The machine's link is
    kept and marked dismissed, so the picture counts as a document of its own again and the scan leaves it alone."""
    from sqlalchemy.orm.attributes import flag_modified

    from app.db import now

    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    pc = (d.meta or {}).get("page_copy") or {}
    if not pc.get("of"):
        raise HTTPException(409, "This document is not linked as a copy of a page")
    if pc.get("dismissed"):
        return doc_view(d)
    reason = (body.reason or "").strip()
    if not reason:
        raise HTTPException(400, "Say why it is not a copy")
    d.meta = {**(d.meta or {}), "page_copy": {**pc, "dismissed": {"by": user.name, "user_id": user.id,
                                                                  "at": j(now()), "reason": reason}}}
    flag_modified(d, "meta")
    audit.record(db, "document.page_copy_dismissed", user=user, claim_id=d.claim_id, entity="document", entity_id=d.id,
                 before={"of": pc.get("of"), "page": pc.get("page")}, after={"dismissed": True}, reason=reason,
                 rule_version=pc.get("version"), source_ref={"document_id": pc.get("of"), "page": pc.get("page")})
    enqueue(db, "crosscheck", d.claim_id, message="Re-running rules: a picture is not a copy of a page")
    workflow.refresh(db, d.claim_id)
    db.commit()
    return doc_view(d)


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
