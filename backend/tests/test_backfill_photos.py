"""Photos in files read before photos were looked for (services/backfill.py, backfill-v1): a file read the way the 14 Nov
code read it (no photo boxes on its pages, no photos filed) gets its photos filed once, its page text untouched."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import AuditEvent, Claim, Document, Job, Page
from app.services import backfill, intake, storage
from app.services.jobs import HANDLERS
from seed import generate_figures as gen
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)


@pytest.fixture(scope="module")
def old_read(client, tmp_path_factory):  # noqa: F811
    """CLM-BKF with one photo report, ingested, then stripped back to how a read without photo finding left it."""
    out = tmp_path_factory.mktemp("bkf")
    gen.build(out)
    data = (out / "figures_report.pdf").read_bytes()
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-BKF", "insured_name": "Backfill LLC"}).json()["id"]
    with SessionLocal() as db:
        claim = db.get(Claim, cid)
        doc = intake.register(db, claim, "photo report.pdf", data, sniffed=("application/pdf", "pdf"))
        db.commit()
        job = db.scalars(select(Job).where(Job.document_id == doc.id, Job.kind == "ingest")).one()
        orig = intake.file_figures
        intake.file_figures = lambda *a, **k: {"photos": 0, "documents": 0, "filed": 0}  # the 14 Nov reader
        try:
            HANDLERS["ingest"](db, job)
        finally:
            intake.file_figures = orig
        for p in db.scalars(select(Page).where(Page.document_id == doc.id)):
            p.meta = {k: v for k, v in (p.meta or {}).items() if k not in backfill.PAGE_KEYS} or None
        doc.status, doc.meta = "processed", {k: v for k, v in (doc.meta or {}).items() if k != "figures"}
        for j in db.scalars(select(Job).where(Job.claim_id == cid, Job.status == "queued")):
            j.status = "done"  # the classify job the read queued: not this test's business
        job.status = "done"
        db.commit()
        lines = {p.number: p.lines for p in db.scalars(select(Page).where(Page.document_id == doc.id))}
    yield cid, doc.id, lines
    with SessionLocal() as db:  # leave no queued job for a stand-in file to later modules' drains
        for j in db.scalars(select(Job).where(Job.claim_id == cid, Job.status.in_(("queued", "running")))):
            j.status = "done"
        db.commit()


def test_a_dry_run_counts_the_photos_and_changes_nothing(old_read):
    cid, doc_id, _ = old_read
    with SessionLocal() as db:
        res = backfill.backfill(db, cid, dry_run=True)
        assert res["files"] == 1 and res["photos_found"] == 10 and res["filed"] == 0
        assert not db.scalars(select(Document).where(Document.parent_id == doc_id)).all()


def test_the_photos_are_filed_once_and_the_page_text_is_kept(old_read):
    cid, doc_id, lines = old_read
    with SessionLocal() as db:
        res = backfill.backfill(db, cid)
        assert (res["files"], res["photos_found"], res["filed"], res["pages_read_differently"]) == (1, 10, 10, 0)
        kids = db.scalars(select(Document).where(Document.parent_id == doc_id)).all()
        assert len(kids) == 10 and all(k.kind == "image" and k.source["channel"] == "figure" for k in kids)
        assert sum(1 for k in kids if k.source.get("caption")) >= 8  # captions travel with the photos
        ingest = db.scalars(select(Job).where(Job.document_id.in_([k.id for k in kids]), Job.kind == "ingest",
                                              Job.status == "queued")).all()
        assert len(ingest) == 10  # typed and checked by the job runner, like any photo
        pages = {p.number: p for p in db.scalars(select(Page).where(Page.document_id == doc_id))}
        assert {n: p.lines for n, p in pages.items()} == lines  # citations keep pointing at the same words
        assert res["pages_meta_updated"] >= 1 and any((p.meta or {}).get("figures") for p in pages.values())
        assert db.get(Document, doc_id).meta["figures"]["filed"] == 10
        ev = db.scalars(select(AuditEvent).where(AuditEvent.entity_id == doc_id,
                                                 AuditEvent.action == "document.photos_backfilled")).all()
        assert len(ev) == 1 and ev[0].after["version"] == backfill.VERSION

        again = backfill.backfill(db, cid)  # a second run files nothing new
        assert again["filed"] == 0 and again["photos_found"] == 10
        assert len(db.scalars(select(Document).where(Document.parent_id == doc_id)).all()) == 10


def test_page_ranges_photos_and_files_without_a_pdf_are_not_read(old_read):
    cid, doc_id, _ = old_read
    with SessionLocal() as db:
        part = Document(id=new_id("DOC"), claim_id=cid, filename="part.pdf", sha256=new_id("SHA"), size=0, kind="pdf",
                        storage_path=db.get(Document, doc_id).storage_path, status="processed", parent_id=doc_id,
                        page_from=1, page_to=2, source={"channel": "segment", "parent_id": doc_id, "pages": [1, 2]})
        lost = Document(id=new_id("DOC"), claim_id=cid, filename="lost.pdf", sha256=new_id("SHA"), size=1, kind="pdf",
                        storage_path="nowhere/lost.pdf", status="processed")
        db.add_all([part, lost])
        db.commit()
        ids = [d.id for d in backfill.candidates(db, cid)]
        assert doc_id in ids and lost.id in ids and part.id not in ids
        assert all(db.get(Document, i).kind != "image" for i in ids)
        assert backfill.pdf_of(lost) is None and not storage.abs_path(lost.storage_path).exists()
        part.status = lost.status = "retired"
        db.commit()
