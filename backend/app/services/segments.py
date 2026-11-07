"""Child documents over page ranges of a long file (segment-v1): creating them, spotting repeats, undoing a split.

A split never changes the file: the parent keeps its bytes and pages and becomes a "packet"; each child is a Document
with parent_id and page_from..page_to, classified and extracted on its own, citing the parent's real page numbers.
A re-split or "treat as one document" retires the children (kept, outputs superseded, never deleted).
"""
from __future__ import annotations

import hashlib
import os
import re
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import new_id, now
from app.models import INACTIVE, PACKET, AIOutput, Document, Job, User
from app.services import audit
from app.services.docs import children, pages_of
from app.vision.tasks.segment import PROMPT_VERSION, Part

DUP_PAGE = 0.9  # two pages match when 90% of their word triples are shared
DUP_DOC = 0.9  # a part repeats a document when 90% of the pages on each side match
MIN_SHINGLES = 8  # pages with less text than this cannot show a repeat


def retire_children(db: Session, doc: Document, reason: str, user: User | None = None) -> int:
    """Retire a file's segments (page ranges found by a split): their outputs are superseded and queued jobs skipped;
    rows stay. Children with bytes of their own (email attachments) are never touched here."""
    n = 0
    for k in children(db, doc):
        if k.status == "retired" or not k.is_segment:
            continue
        k.status, k.status_detail = "retired", reason[:300]
        db.execute(update(AIOutput).where(AIOutput.document_id == k.id, AIOutput.review_status != "superseded")
                   .values(review_status="superseded"))
        db.execute(update(Job).where(Job.document_id == k.id, Job.status == "queued")
                   .values(status="done", finished_at=now(), message="Skipped: the document was retired"))
        n += 1
    if n:
        audit.record(db, "document.children_retired", user=user, claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                     after={"retired": n}, reason=reason)
    return n


def _ocr_in(db: Session, k: Document) -> bool:
    return any(p.source == "ocr" for p in pages_of(db, k))


def create_children(db: Session, parent: Document, parts: list[Part]) -> list[Document]:
    stem, ext = os.path.splitext(parent.filename)
    kids = []
    for i, part in enumerate(parts):
        pages = f"pp. {part.start}-{part.end}" if part.end > part.start else f"p. {part.start}"
        k = Document(id=new_id("DOC"), claim_id=parent.claim_id, filename=f"{stem} ({pages}){ext}"[:250],
                     sha256=hashlib.sha256(f"{parent.sha256}:{part.start}-{part.end}".encode()).hexdigest(),
                     mime=parent.mime, size=0, kind=parent.kind, storage_path=parent.storage_path, page_count=part.pages,
                     doc_type=part.doc_type, doc_type_confidence=part.confidence, status="processing",
                     uploaded_by=parent.uploaded_by, uploaded_at=parent.uploaded_at + timedelta(microseconds=i + 1),
                     parent_id=parent.id, page_from=part.start, page_to=part.end,
                     source={"channel": "segment", "parent_id": parent.id, "pages": [part.start, part.end],
                             "reason": part.reason, "how": part.how, "version": PROMPT_VERSION})
        db.add(k)
        db.flush()
        k.ocr_used = _ocr_in(db, k)
        kids.append(k)
    return kids


# ---------------------------------------------------------------- repeats
def _shingles(text: str) -> frozenset[str]:
    w = re.findall(r"[a-z0-9]+", text.lower())
    return frozenset(" ".join(w[i:i + 3]) for i in range(len(w) - 2))


def page_sets(db: Session, doc: Document) -> list[frozenset[str]]:
    out = []
    for p in pages_of(db, doc):
        s = _shingles(" ".join(l.get("text", "") for l in (p.lines or [])))
        if len(s) >= MIN_SHINGLES:
            out.append(s)
    return out


def _jac(a: frozenset, b: frozenset) -> float:
    if not a or not b or not (0.8 <= len(a) / len(b) <= 1.25):
        return 0.0
    return len(a & b) / len(a | b)


def same_pages(mine: list[frozenset], theirs: list[frozenset]) -> bool:
    if not mine or not theirs or not (0.8 <= len(mine) / len(theirs) <= 1.25):
        return False
    hit_mine, hit_theirs = 0, set()
    for s in mine:
        found = False
        for j, t in enumerate(theirs):
            if _jac(s, t) >= DUP_PAGE:
                found = True
                hit_theirs.add(j)
        hit_mine += found
    return hit_mine >= DUP_DOC * len(mine) and len(hit_theirs) >= DUP_DOC * len(theirs)


def duplicate_of(db: Session, doc: Document) -> Document | None:
    """An earlier active document of the claim with the same pages (an invoice filed twice in one packet, or a part
    that repeats a file uploaded on its own). Earlier documents win, so the first copy stays active."""
    mine = page_sets(db, doc)
    if not mine:
        return None
    others = db.scalars(select(Document).where(Document.claim_id == doc.claim_id, Document.id != doc.id)
                        .order_by(Document.uploaded_at)).all()
    for o in others:
        if o.status in INACTIVE or o.effective_type == PACKET or o.id == doc.parent_id:
            continue
        if o.uploaded_at > doc.uploaded_at:
            continue
        if same_pages(mine, page_sets(db, o)):
            return o
    return None
