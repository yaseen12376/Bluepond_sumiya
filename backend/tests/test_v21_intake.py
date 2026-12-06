"""PRD v2.1 §7 intake: claim-number detection, the mail poller (ambiguous routing, dedup), the Ambiguous Intake queue,
bulk upload outcomes and the §7.5 estimate safeguard. Synthetic data only; no model is called."""
from __future__ import annotations

import io
from email.message import EmailMessage

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.intake import claimno
from app.models import AuditEvent, Claim, Document, IntakeItem
from app.services import intake
from app.modules.intake import mailbox
from app.vision.document import DocContent, Line, Page
from app.vision.providers import ollama
from app.vision.tasks import classify as C
from seed import seed as seedmod


def png(color=(20, 90, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), color).save(buf, "PNG")
    return buf.getvalue()


def eml(subject: str, body: str, mid: str, attach: tuple[str, bytes] | None = None) -> bytes:
    m = EmailMessage()
    m["From"] = "Vendor <v@example.com>"
    m["To"] = "claims@example.com"
    m["Subject"] = subject
    m["Date"] = "Fri, 06 Nov 2026 10:15:00 -0500"
    m["Message-ID"] = mid
    m.set_content(body)
    if attach:
        m.add_attachment(attach[1], maintype="image", subtype="png", filename=attach[0])
    return m.as_bytes()


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        assert c.post("/api/auth/login", json={"username": "hannah", "password": "test-pass"}).status_code == 200
        yield c


@pytest.fixture
def inbox(tmp_path, monkeypatch):
    monkeypatch.setenv("MAILBOX_DIR", str(tmp_path / "inbox"))
    monkeypatch.delenv("IMAP_HOST", raising=False)
    (tmp_path / "inbox").mkdir()
    return tmp_path / "inbox"


# ---------------------------------------------------------------- claim numbers
def test_claim_number_detection_ranks_sources_and_needs_a_known_number_for_weak_text():
    known = {"CLM-78500"}.__contains__
    c = claimno.find([("body", "see clm 78500 and CLM-78500"), ("subject", "Invoice for CLM-78500"),
                      ("filename", "clm_78500.pdf")], known)
    assert len(c) == 1 and c[0]["claim_id"] == "CLM-78500" and c[0]["where"] == "subject"
    assert c[0]["also"] == ["filename", "body"] and c[0]["known"]
    # "claim no. 12345" is weak: it counts only when the claims table knows CLM-12345
    assert claimno.scan("Re: claim no. 12345", lambda x: False) == []
    assert claimno.scan("Re: claim no. 12345", lambda x: x == "CLM-12345") == ["CLM-12345"]
    assert claimno.decide([])[0] is None
    assert claimno.decide(claimno.find([("subject", "CLM-11111 CLM-22222")], lambda x: True))[0] is None
    assert claimno.decide(claimno.find([("subject", "CLM-33333")], lambda x: False)) == (None, "CLM-33333 is not in the system yet")
    assert claimno.normalise(" clm 78452 ") == "CLM-78452"


# ---------------------------------------------------------------- mail poller
def test_mail_routing_attach_ambiguous_duplicate_failed(client, inbox):
    assert client.post("/api/claims", json={"id": "CLM-71001"}).status_code == 200
    one = eml("Invoice for CLM-71001", "Please see attached.", "<m1@example.com>", ("a.png", png()))
    (inbox / "one.eml").write_bytes(one)
    (inbox / "none.eml").write_bytes(eml("Hello", "no number here", "<m2@example.com>"))
    (inbox / "two.eml").write_bytes(eml("CLM-71001 and CLM-71002", "x", "<m3@example.com>"))
    (inbox / "again.eml").write_bytes(one.replace(b"Please see attached.", b"Please see attached again."))  # same Message-ID
    (inbox / "broken.eml").write_bytes(b"\x00\x01 not an email at all")
    r = client.post("/api/intake/scan").json()
    assert r["counts"] == {"attached": 1, "ambiguous": 2, "duplicate": 1, "failed": 1}, r
    assert (inbox / "processed" / "one.eml").exists() and (inbox / "failed" / "broken.eml").exists()
    assert not list(inbox.glob("*.eml"))
    with SessionLocal() as db:
        claim = db.get(Claim, "CLM-71001")
        assert claim.status == "intake_processing"  # auto-submitted
        docs = db.scalars(select(Document).where(Document.claim_id == "CLM-71001")).all()
        assert len(docs) == 1 and docs[0].kind == "email"
        acts = {a.action for a in db.scalars(select(AuditEvent))}
        assert {"intake.email_attached", "intake.email_ambiguous", "intake.duplicate_ignored", "intake.email_failed"} <= acts
    items = client.get("/api/intake/items").json()
    assert {i["subject"] for i in items} == {"Hello", "CLM-71001 and CLM-71002"}
    assert client.get("/api/intake/status").json()["ambiguous"] == 2
    # a repeat of an attachment already received on an earlier email is ignored too
    (inbox / "re.eml").write_bytes(eml("Fwd: CLM-71001", "again", "<m9@example.com>", ("a.png", png())))
    assert client.post("/api/intake/scan").json()["counts"]["duplicate"] == 1


def test_queue_actions_are_audited_with_a_reason(client, inbox):
    assert client.post("/api/claims", json={"id": "CLM-71010"}).status_code == 200
    for n, s in enumerate(("Water loss A", "Water loss B", "Water loss C")):
        (inbox / f"q{n}.eml").write_bytes(eml(s, "no claim number", f"<q{n}@example.com>"))
    assert client.post("/api/intake/scan").json()["counts"]["ambiguous"] == 3
    a, b, c = [i["id"] for i in client.get("/api/intake/items").json() if i["subject"].startswith("Water loss")]
    assert client.post(f"/api/intake/items/{a}/assign", json={"claim_id": "CLM-71010", "reason": ""}).status_code == 400
    r = client.post(f"/api/intake/items/{a}/assign", json={"claim_id": "clm-71010", "reason": "Sender confirmed by phone"})
    assert r.status_code == 200 and r.json()["claim_id"] == "CLM-71010"
    assert client.post(f"/api/intake/items/{a}/assign", json={"claim_id": "CLM-71010", "reason": "again"}).status_code == 409
    r = client.post(f"/api/intake/items/{b}/create-claim", json={"claim_id": "CLM-71011", "reason": "New loss"})
    assert r.status_code == 200 and r.json()["claim_created"]
    assert client.post(f"/api/intake/items/{c}/discard", json={"reason": "Spam"}).status_code == 200
    with SessionLocal() as db:
        assert db.get(Claim, "CLM-71011").status == "intake_processing"
        rows = {x.action: x.reason for x in db.scalars(select(AuditEvent).where(AuditEvent.action.like("intake.%")))}
        assert rows["intake.assigned"] == "Sender confirmed by phone" and rows["intake.discarded"] == "Spam"
        assert "intake.claim_created" in rows
        assert db.get(IntakeItem, c).status == "discarded"


def test_poller_thread_starts_and_stops(monkeypatch, inbox):
    monkeypatch.setenv("MAILBOX_POLL_SECONDS", "5")
    mailbox.start()
    assert mailbox.status()["running"]
    mailbox.stop()
    assert not mailbox.status()["running"]
    monkeypatch.setenv("MAILBOX_POLL", "off")
    mailbox.start()
    assert not mailbox.status()["running"]


# ---------------------------------------------------------------- bulk upload
def test_bulk_upload_reports_each_file_and_one_bad_file_blocks_nothing(client):
    good, other = png(), png((200, 30, 30))
    files = [("files", ("photo1.png", good, "image/png")), ("files", ("empty.png", b"", "image/png")),
             ("files", ("mail.msg", intake.OLE + b"\x00" * 64, "application/octet-stream")),
             ("files", ("photo1_copy.png", good, "image/png")), ("files", ("CLM-71999_invoice.png", other, "image/png")),
             ("files", ("photo2.png", png((5, 200, 5)), "image/png"))]
    r = client.post("/api/intake/bulk", data={"claim_number": "clm-72001"}, files=files)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["claim_id"] == "CLM-72001" and body["claim_created"] and body["submitted"]
    out = {f["filename"]: f["outcome"] for f in body["files"]}
    assert out == {"photo1.png": "filed", "empty.png": "unreadable", "mail.msg": "unreadable", "photo1_copy.png": "duplicate",
                   "CLM-71999_invoice.png": "conflict", "photo2.png": "filed"}
    assert [f["needs_action"] for f in body["files"]] == [False, True, True, True, True, False]
    with SessionLocal() as db:
        assert len(db.scalars(select(Document).where(Document.claim_id == "CLM-72001")).all()) == 3  # 2 filed + the repeat
        held = db.scalars(select(IntakeItem).where(IntakeItem.channel == "upload")).all()
        assert len(held) == 1 and held[0].status == "ambiguous" and "CLM-71999" in held[0].reason
    # an existing claim is used, not recreated
    r2 = client.post("/api/intake/bulk", data={"claim_number": "CLM-72001"}, files=[("files", ("p3.png", png((9, 9, 9)), "image/png"))])
    assert r2.json()["claim_created"] is False and r2.json()["counts"]["filed"] == 1
    assert client.post("/api/intake/bulk", data={"claim_number": "??"}, files=files[:1]).status_code == 400
    prog = client.get("/api/intake/claims/CLM-72001/progress", params={"since": body["since"]}).json()
    assert prog["total"] >= 3 and {n["kind"] for n in prog["needs_action"]} == {"duplicate"}


# ---------------------------------------------------------------- §7.5 safeguard
def _doc(rows: list[str]) -> DocContent:
    lines = [Line(f"p1:L{i}", 1, t, (0, 0, 1, 1)) for i, t in enumerate(rows, 1)]
    return DocContent("pdf", [Page(1, 100, 100, b"", "text", lines)])


def test_estimate_needs_a_priced_schedule(monkeypatch):
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", lambda self, **kw: (
        {"doc_type": "estimate", "confidence": "high", "title": "t", "reason": "r"}, {"model": "m", "latency_s": 0.1}))
    narrative = _doc(["Field inspection report", "Estimate of Loss RCV $42,000.00 ACV $39,000.00", "The roof was inspected.",
                      "Damage inventory follows.", "Recommended reserve is below.", "Adjuster notes continue here."])
    r = C.classify(narrative)
    assert r["doc_type"] == "adjuster_report" and r["review"]
    rows = ["Repair estimate", "Desc Qty Unit Price Amount"] + [f"Drywall repair {i} 10 SF 2.50 25.00" for i in range(6)]
    assert C.classify(_doc(rows))["doc_type"] == "estimate"
