"""Photos in files that were read before photos were looked for (plan step 3f, 19 Nov 2026; backfill-v1).

CLM-90008's files were read on 14 Nov by code that found no photos (the vercl_demo branch), and scanned photo sheets
were read before scan-v1 could find the photos printed on them. backfill() reads each stored file of a claim again on
the CPU, with the same reader the ingest job uses (vision/document.py: fig-v1, plus scan-v1 on scanned sheets), files
the photos it finds as child documents (intake.file_figures: a photo already filed from that page and place is not
filed again) and queues their ingest. The job runner then types them by rule and checks them as usual: photo-v3, or
photo-v4 with PHOTO_CHECK=v4, which also links each photo to the texts that describe it.

Stored page text is never changed. A page's photo boxes (Page.meta figures) are refreshed only when the new read gives
the same lines, so every citation keeps pointing at the same words; a page read differently keeps its old meta and is
counted. Every file it files photos from gets an audit row. Counts only: nothing of a file's content is printed."""
from __future__ import annotations

import time
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import INACTIVE, Document, Page
from app.services import audit, evidence, intake, storage

VERSION = "backfill-v1"
PAGE_KEYS = ("figures", "scan_figures")  # the photo boxes a read leaves in a page's meta
SKIP_CHANNELS = ("segment", "figure")  # page ranges of a packet (the packet holds the pages) and the photos themselves


def pdf_of(doc: Document) -> Path | None:
    """The PDF a file's pages were read from: the file itself, or the reading copy of an email, sheet or Word file."""
    if doc.kind == "pdf":
        p = storage.abs_path(doc.storage_path)
    elif doc.kind in intake.COPY_KINDS and (doc.meta or {}).get("copy"):
        p = storage.abs_path(doc.meta["copy"])
    else:
        return None
    return p if p.exists() else None


def candidates(db: Session, claim_id: str) -> list[Document]:
    """Files of the claim whose pages are stored and that can hold photos: read (processed or sent to review), not a
    duplicate, failed or retired file, not a packet's page range and not a photo."""
    out = []
    for d in db.scalars(select(Document).where(Document.claim_id == claim_id).order_by(Document.uploaded_at)):
        if d.status in INACTIVE or d.status not in ("processed", "needs_review"):
            continue
        if (d.source or {}).get("channel") in SKIP_CHANNELS or (d.kind != "pdf" and d.kind not in intake.COPY_KINDS):
            continue
        out.append(d)
    return out


def _same_lines(stored: list[dict] | None, page) -> bool:
    a = [(ln.get("id"), ln.get("text")) for ln in stored or []]
    b = [(ln.id, ln.text) for ln in page.lines]
    return a == b


def backfill(db: Session, claim_id: str, dry_run: bool = False, log=None) -> dict:
    """Read the claim's files again and file the photos found on their pages. Commits after each file (a long claim
    can be stopped and run again: what is filed stays filed and is not filed twice). `dry_run`: count only."""
    from app.vision import document as vdoc

    t0 = time.time()
    tot = {"version": VERSION, "claim_id": claim_id, "files": 0, "pages": 0, "photos_found": 0, "on_scans": 0,
           "filed": 0, "already_filed": 0, "repeats": 0, "not_filed": 0, "files_with_photos": 0,
           "pages_meta_updated": 0, "pages_read_differently": 0, "missing_pdf": 0, "seconds": 0.0, "dry_run": dry_run}
    for doc in candidates(db, claim_id):
        pdf = pdf_of(doc)
        if pdf is None:
            tot["missing_pdf"] += 1
            continue
        t1 = time.time()
        content = vdoc.load_pdf(pdf)
        stored = {p.number: p for p in db.scalars(select(Page).where(Page.document_id == doc.id))}
        tot["files"] += 1
        tot["pages"] += len(content.pages)
        photos = [f for p in content.pages for f in (p.meta or {}).get("figures") or [] if f.get("kind") == "photo"]
        tot["photos_found"] += len(photos)
        tot["on_scans"] += sum(1 for f in photos if f.get("found_by") == "layout")
        if dry_run:
            if log:
                log(f"{doc.id}: {len(content.pages)} page(s), {len(photos)} photo(s), {time.time() - t1:.1f}s")
            continue
        for p in content.pages:
            row = stored.get(p.number)
            if row is None:
                continue
            if not _same_lines(row.lines, p):
                tot["pages_read_differently"] += 1
                continue
            meta = {k: v for k, v in (row.meta or {}).items() if k not in PAGE_KEYS}
            meta.update({k: (p.meta or {})[k] for k in PAGE_KEYS if (p.meta or {}).get(k)})
            if meta != (row.meta or {}):
                row.meta = meta or None
                tot["pages_meta_updated"] += 1
        before = (doc.meta or {}).get("figures")
        figs = intake.file_figures(db, doc, pdf, content)
        tot["filed"] += figs["filed"]
        tot["already_filed"] += max(0, min(len(photos), intake.FIGURES_MAX) - figs["filed"])
        tot["repeats"] += figs["repeats"]
        tot["not_filed"] += figs["not_filed"]
        if figs["photos"] or figs["documents"]:
            doc.meta = {**(doc.meta or {}), "figures": figs}
        if figs["filed"]:
            tot["files_with_photos"] += 1
            audit.record(db, "document.photos_backfilled", claim_id=claim_id, entity="document", entity_id=doc.id,
                         before={"figures": before}, after={"figures": figs, "version": VERSION}, actor=VERSION)
        db.commit()
        if log:
            log(f"{doc.id}: {len(content.pages)} page(s), {len(photos)} photo(s) found, {figs['filed']} filed, "
                f"{time.time() - t1:.1f}s")
    if not dry_run and tot["filed"]:
        evidence.queue_evidence(db, claim_id)  # photo-v4: link the new photos to the texts that describe them
        db.commit()
    tot["seconds"] = round(time.time() - t0, 1)
    return tot
