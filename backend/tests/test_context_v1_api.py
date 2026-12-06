"""context-v1 API: a reviewer says a picture is not a copy of the page the machine linked (reason required, the
machine's link kept and marked dismissed, an audit row), and the document view shows the link."""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditEvent, Claim, Document
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

CID, DID = "CLM-PC1", "DOC-PC1PIC"


def _make():
    with SessionLocal() as db:
        if db.get(Claim, CID) is None:
            db.add(Claim(id=CID))
            db.add(Document(id=DID, claim_id=CID, filename="18.png", sha256="pc1", size=10, kind="image",
                            storage_path="x.png", status="processed", doc_type="estimate",
                            meta={"page_copy": {"of": "DOC-PC1PDF", "file": "Enclosure 2.pdf", "page": 18, "score": 0.98,
                                                "bad_tiles": 0, "tiles": 153, "same_as": [], "version": "pagecopy-v1"}}))
            db.commit()


def test_not_a_copy_needs_a_reason_and_keeps_the_machine_link(client):  # noqa: F811
    _make()
    login(client, "hannah")
    v = client.get(f"/api/documents/{DID}").json()
    assert v["meta"]["page_copy"]["page"] == 18
    assert client.post(f"/api/documents/{DID}/page-copy/dismiss", json={"reason": " "}).status_code == 400
    r = client.post(f"/api/documents/{DID}/page-copy/dismiss", json={"reason": "a different page of a newer estimate"})
    assert r.status_code == 200, r.text
    pc = r.json()["meta"]["page_copy"]
    assert pc["of"] == "DOC-PC1PDF" and pc["page"] == 18  # never overwritten
    assert pc["dismissed"]["reason"] == "a different page of a newer estimate"
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.entity_id == DID,
                                                 AuditEvent.action == "document.page_copy_dismissed")).all()
        assert len(ev) == 1 and ev[0].reason == "a different page of a newer estimate"


def test_not_a_copy_refuses_a_document_with_no_link(client):  # noqa: F811
    _make()
    login(client, "hannah")
    with SessionLocal() as db:
        if db.get(Document, "DOC-PC1OTHER") is None:
            db.add(Document(id="DOC-PC1OTHER", claim_id=CID, filename="a.jpg", sha256="pc1b", size=10, kind="image",
                            storage_path="y.jpg", status="processed", doc_type="photo"))
            db.commit()
    assert client.post("/api/documents/DOC-PC1OTHER/page-copy/dismiss", json={"reason": "no"}).status_code == 409
