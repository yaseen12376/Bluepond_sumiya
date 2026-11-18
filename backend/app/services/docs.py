"""Documents and their pages, including child documents.

A long file can be split into segments: each segment is a child Document (parent_id, page_from..page_to) that owns no
bytes and no Page rows. Its pages are the parent's, with their original page numbers and line ids (p57:L3), so every
citation, highlight and search keeps pointing at the real page of the real file. An email attachment is also a child
(parent_id = the email), but it has its own bytes and pages. Everything that reads pages goes through `pages_of`.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import INACTIVE, PACKET, Document, Page


def file_doc(db: Session, doc: Document) -> Document:
    """The document whose bytes back `doc`: the parent for a segment, the document itself otherwise."""
    if doc.is_segment:
        parent = db.get(Document, doc.parent_id)
        if parent is not None:
            return parent
    return doc


def pages_of(db: Session, doc: Document) -> list[Page]:
    """Page rows of a document in order. For a segment: the parent's pages in its range (original numbers)."""
    if doc.is_segment:
        parent = file_doc(db, doc)
        return [p for p in parent.pages if doc.page_from <= p.number <= (doc.page_to or doc.page_from)]
    return list(doc.pages)


def page_of(db: Session, doc: Document, number: int) -> Page | None:
    """One page by its real (original) number, for the page image and thumbnail routes."""
    owner = file_doc(db, doc)
    if doc.is_segment and not (doc.page_from <= number <= (doc.page_to or doc.page_from)):
        return None
    return db.scalars(select(Page).where(Page.document_id == owner.id, Page.number == number)).first()


def pdf_path(db: Session, doc: Document):
    """The PDF a document's pages were read from: its own file, a segment's parent, or the reading copy of an email,
    sheet or Word file. None for an image, or when the file is gone. Used by the row reader's second candidate
    (vision/rows.py, PyMuPDF find_tables), which reads the PDF itself."""
    from app.services import storage
    from app.services.intake import COPY_KINDS

    owner = file_doc(db, doc)
    rel = owner.storage_path if owner.kind == "pdf" else (
        (owner.meta or {}).get("copy") if owner.kind in COPY_KINDS else None)
    try:
        p = storage.abs_path(rel) if rel else None
    except ValueError:
        return None
    return p if p is not None and p.is_file() else None


def first_page(doc: Document) -> int:
    return doc.page_from if doc.is_segment else 1


def children(db: Session, doc: Document, active_only: bool = False) -> list[Document]:
    kids = db.scalars(select(Document).where(Document.parent_id == doc.id).order_by(Document.page_from, Document.uploaded_at)).all()
    return [k for k in kids if k.status not in INACTIVE] if active_only else list(kids)


def is_active(doc: Document) -> bool:
    """Takes part in the claim: not a duplicate, failed or retired document, and not a split packet's parent."""
    return doc.status not in INACTIVE and doc.effective_type != PACKET


def ordered(docs: list[Document]) -> list[Document]:
    """Upload order, with each file's children right after it (segments by page, attachments by arrival)."""
    by_parent: dict[str, list[Document]] = {}
    tops = []
    ids = {d.id for d in docs}
    for d in docs:
        if d.parent_id and d.parent_id in ids:
            by_parent.setdefault(d.parent_id, []).append(d)
        else:
            tops.append(d)
    out: list[Document] = []

    def add(d: Document, depth: int = 0) -> None:
        out.append(d)
        if depth > 3:
            return
        for k in sorted(by_parent.get(d.id, []), key=lambda x: (x.page_from or 0, x.uploaded_at)):
            add(k, depth + 1)

    for d in sorted(tops, key=lambda x: x.uploaded_at):
        add(d)
    return out
