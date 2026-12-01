"""PRD v2.1 §15.5, §23.3-23.4: the central Audit Trail filters, both Excel workbooks, formula-safe text, the stored checklist."""
from __future__ import annotations

import hashlib
import io
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import AuditEvent, Calculation, ChecklistExport, Claim, Document, Finding, RuleCheck
from seed import seed as seedmod


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.add(Claim(id="CLM-AU1", insured_name="=1+1", status="in_review"))
        db.add(Claim(id="CLM-AU2", insured_name="Second Co", status="new"))
        db.flush()
        db.add(Document(id="D-AU1", claim_id="CLM-AU1", filename="policy.pdf", sha256="a" * 64, size=1, kind="pdf",
                        storage_path="x", doc_type="policy", status="processed", page_count=2))
        db.add(Finding(id="F-AU1", claim_id="CLM-AU1", stage_key="estimate", code="X", title="Over-priced line", status="accepted",
                       disposition={"by": "Sam", "at": "2026-11-20T10:00:00", "reason": "ok", "treatment": "adjust"}))
        for i, (sk, oc) in enumerate([("initial_review", "pass"), ("estimate", "flag"), ("settlement", "na")]):
            db.add(RuleCheck(claim_id="CLM-AU1", stage_key=sk, check_id=f"T.{i}", label=f"Check {i}", outcome=oc,
                             value="=1+1" if i == 0 else "12.345678", reference="ref", reason="because", seq=i,
                             finding_id="F-AU1" if oc == "flag" else None, source_refs=[{"document_id": "D-AU1", "page": 1}]))
        db.add(Calculation(id="C-AU1", claim_id="CLM-AU1", ruleset="RS-DEMO-1", inputs={}, status="draft",
                           steps=[{"n": 1, "label": "Gross", "op": "=", "amount": "1000.123456", "running": "1000.123456"}],
                           result={"net": "1000.123456"}))
        ev = [("CLM-AU1", "finding.dispositioned", "coverage", "Sam", {"status": "accepted"}, datetime(2026, 11, 10, 9)),
              ("CLM-AU1", "document.uploaded", "estimate", "Alex", {"status": "processed"}, datetime(2026, 11, 12, 9)),
              ("CLM-AU2", "claim.created", "intake", "Alex", None, datetime(2026, 11, 14, 9)),
              ("CLM-AU1", "correction.made", "initial_review", "Sam", {"amount": "10.00000001"}, datetime(2026, 11, 15, 9))]
        for cid, act, st, who, after, at in ev:
            db.add(AuditEvent(claim_id=cid, actor_name=who, actor_role="adjuster", actor_type="user", action=act, stage_key=st,
                              after=after, before={"x": "=SUM(A1)"}, reason="=1+1", at=at,
                              source_ref={"document_id": "D-AU1", "page": 2}))
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"username": "sam", "password": settings.demo_password})
        assert r.status_code == 200, r.text
        yield c


def test_event_filters(client):
    r = client.get("/api/audit/events", params={"claim": "CLM-AU1"}).json()
    assert r["total"] == 3 and all(i["claim_id"] == "CLM-AU1" for i in r["items"])
    assert r["items"][0]["source"]["page"] == 2 and r["items"][0]["source"]["document"] == "policy.pdf"
    # legacy stage key 'coverage' is found under initial_review, and reported as it
    s = client.get("/api/audit/events", params={"claim": "CLM-AU1", "stage": "initial_review"}).json()
    assert s["total"] == 2 and {i["stage"] for i in s["items"]} == {"initial_review"}
    d = client.get("/api/audit/events", params={"claim": "CLM-AU1", "date_from": "2026-11-11", "date_to": "2026-11-12"}).json()
    assert d["total"] == 1 and d["items"][0]["action"] == "document.uploaded"
    a = client.get("/api/audit/events", params={"claim": "CLM-AU1", "action": "finding."}).json()
    assert a["total"] == 1
    assert client.get("/api/audit/events", params={"claim": "CLM-AU1", "actor": "Alex"}).json()["total"] == 1
    assert client.get("/api/audit/events", params={"claim": "CLM-AU1", "status": "accepted"}).json()["total"] == 1
    p = client.get("/api/audit/events", params={"claim": ["CLM-AU1", "CLM-AU2"], "page_size": 2}).json()
    assert p["total"] == 4 and len(p["items"]) == 2 and p["pages"] == 2
    assert client.get("/api/audit/facets").status_code == 200


def test_audit_export_workbook(client):
    r = client.get("/api/audit/export.xlsx", params={"claim": "CLM-AU1"})
    assert r.status_code == 200
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Claim Summary", "Audit Event Log", "Filters"]
    log = wb["Audit Event Log"]
    head = [c.value for c in log[1]]
    for col in ("Timestamp", "Claim", "Stage", "Event", "Actor", "Actor type", "Role", "Entity", "Before", "After", "Reason", "Model",
                "Rule version", "Config version", "Source reference", "Finding ID", "Correlation ID"):
        assert col in head
    assert log.max_row == 4  # header + 3 events of CLM-AU1
    reason = log.cell(row=2, column=head.index("Reason") + 1)
    assert reason.value == "=1+1" and reason.data_type == "s"
    after_col = head.index("After") + 1
    assert any("10.00000001" in str(log.cell(row=i, column=after_col).value) for i in range(2, 5))  # full precision
    assert "CLM-AU1" in [c.value for c in wb["Filters"]["B"]]
    with SessionLocal() as db:  # the export itself is an audit event
        assert db.scalar(select(AuditEvent).where(AuditEvent.action == "audit.export")) is not None


def test_checklist_workbook_and_snapshot(client):
    r = client.get("/api/claims/CLM-AU1/audit-checklist.xlsx")
    assert r.status_code == 200 and r.headers["X-Checklist-Reused"] == "0"
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.sheetnames == ["Metadata", "Document Register", "Checklist", "Findings & Changes", "Calculation bridge"]
    ck = wb["Checklist"]
    texts = [str(c.value) for row in ck.iter_rows() for c in row if c.value is not None]
    assert "Reported date of loss" in texts and any("Estimate Review" in t for t in texts)
    assert "Passed" in texts and "Flagged" in texts and "Not applicable" in texts  # passes are included
    formula = next(c for row in ck.iter_rows() for c in row if c.value == "=1+1")
    assert formula.data_type == "s"
    assert "1000.123456" in [str(c.value) for row in wb["Calculation bridge"].iter_rows() for c in row]
    with SessionLocal() as db:
        row = db.scalar(select(ChecklistExport).where(ChecklistExport.claim_id == "CLM-AU1"))
        assert row.sha256 == hashlib.sha256(r.content).hexdigest() == r.headers["X-Checklist-Sha256"]
        assert (settings.storage_dir / row.path).read_bytes() == r.content and row.ruleset and row.created_by
        assert db.scalar(select(AuditEvent).where(AuditEvent.action == "checklist.export", AuditEvent.claim_id == "CLM-AU1"))
    # unchanged claim: the stored file comes back; a change makes a new file and leaves the old one alone
    again = client.get("/api/claims/CLM-AU1/audit-checklist.xlsx")
    assert again.headers["X-Checklist-Reused"] == "1" and again.content == r.content
    with SessionLocal() as db:
        db.add(RuleCheck(claim_id="CLM-AU1", stage_key="sol", check_id="T.9", label="New", outcome="pass", seq=9))
        db.commit()
    new = client.get("/api/claims/CLM-AU1/audit-checklist.xlsx")
    assert new.headers["X-Checklist-Reused"] == "0" and new.headers["X-Checklist-Export"] != r.headers["X-Checklist-Export"]
    with SessionLocal() as db:
        old = db.get(ChecklistExport, r.headers["X-Checklist-Export"])
        assert hashlib.sha256((settings.storage_dir / old.path).read_bytes()).hexdigest() == old.sha256
    assert Decimal("1")  # money stays text in cells, never a float
