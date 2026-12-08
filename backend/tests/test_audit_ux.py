"""The client's prototype on the Claims Workbench (7 Dec 2026): Valid / Invalid / Failed / Processing per claim (one rule for
the Workbench and the claim page; a claim with no files is Invalid, 8 Dec), the Business Segment picked by a person (audited, SMB or MMB only), and the filters and
column sorts the Workbench adds (segment, status, audit stage, Date of Loss)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditEvent, Claim, Document, Finding
from app.services import workflow
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)


def _claim(db, cid: str, loss: date, **kw) -> Claim:
    c = Claim(id=cid, insured_name=f"{cid} Holdings", loss_type="fire", loss_date=loss, reported_amount=Decimal("5000.00"),
              status=kw.pop("status", "in_review"), **kw)
    db.add(c)
    db.flush()
    workflow.ensure_stages(db, c)
    return c


def _file(db, did: str, cid: str, status: str = "processed", **kw) -> None:
    db.add(Document(id=did, claim_id=cid, filename=f"{did}.pdf", sha256=did.ljust(64, "0")[:64], size=1, kind="pdf",
                    storage_path="x", status=status, **kw))


def _seed():
    with SessionLocal() as db:
        if db.get(Claim, "CLM-UX1"):
            return
        _claim(db, "CLM-UX1", date(2026, 9, 1), business_segment="SMB")  # its file read, nothing open: valid
        _file(db, "DOC-UX1", "CLM-UX1")
        _claim(db, "CLM-UX2", date(2026, 9, 20), business_segment="MMB")  # an open finding: invalid
        _file(db, "DOC-UX2", "CLM-UX2")
        db.add(Finding(id="UX2a", claim_id="CLM-UX2", stage_key="estimate", code="EST.L01", category="price", severity="medium",
                       title="Large line", amount=Decimal("100.00"), status="open"))
        _claim(db, "CLM-UX3", date(2026, 10, 5))  # a file that could not be read: failed
        db.add(Document(id="DOC-UX3", claim_id="CLM-UX3", filename="scan.pdf", sha256="a" * 64, size=1, kind="pdf", storage_path="x",
                        status="failed", status_detail="Unreadable scan"))
        _claim(db, "CLM-UX4", date(2026, 10, 30), status="intake_processing")  # still being read
        _claim(db, "CLM-UX5", date(2026, 8, 15))  # no files at all, nothing was checked: invalid (8 Dec)
        _claim(db, "CLM-UX6", date(2026, 8, 20))  # its only file was retired: no file counts, invalid
        _file(db, "DOC-UX6", "CLM-UX6", status="retired")
        db.commit()


def _mine(r):
    return [x for x in r["rows"] if x["claim_id"].startswith("CLM-UX")]


def test_audit_status_on_workbench_and_claim_page(client):  # noqa: F811
    _seed()
    login(client, "sam")
    r = client.get("/api/workbench?queue=all&q=Holdings").json()
    got = {x["claim_id"]: x["audit_status"] for x in _mine(r)}
    assert got == {"CLM-UX1": "valid", "CLM-UX2": "invalid", "CLM-UX3": "failed", "CLM-UX4": "processing",
                   "CLM-UX5": "invalid", "CLM-UX6": "invalid"}
    # the claim page reads the same rule
    for cid, want in got.items():
        assert client.get(f"/api/claims/{cid}").json()["audit_status"] == want
    # the tiles keep their totals under a status filter; the rows follow it
    v = client.get("/api/workbench?queue=all&q=Holdings&audit=invalid").json()
    assert sorted(x["claim_id"] for x in _mine(v)) == ["CLM-UX2", "CLM-UX5", "CLM-UX6"]
    assert v["audit_counts"] == r["audit_counts"] and v["audit_counts"]["all"] >= 6
    assert sum(v["audit_counts"][k] for k in ("valid", "invalid", "failed", "processing")) == v["audit_counts"]["all"]
    assert client.get("/api/workbench?audit=wrong").status_code == 400


def test_business_segment_is_picked_by_hand_and_audited(client):  # noqa: F811
    _seed()
    login(client, "sam")
    assert client.get("/api/claims/CLM-UX3").json()["business_segment"] is None  # blank until a person picks it
    assert client.patch("/api/claims/CLM-UX3", json={"changes": {"business_segment": "Large"}, "reason": "x"}).status_code == 422
    ok = client.patch("/api/claims/CLM-UX3", json={"changes": {"business_segment": "MMB"}, "reason": "From the policy schedule"})
    assert ok.status_code == 200, ok.text
    assert client.get("/api/claims/CLM-UX3").json()["business_segment"] == "MMB"
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == "CLM-UX3", AuditEvent.action == "claim.updated")
                        .order_by(AuditEvent.id.desc())).first()
        assert ev is not None and ev.after == {"business_segment": "MMB"} and ev.before == {"business_segment": None}
    mmb = {x["claim_id"] for x in _mine(client.get("/api/workbench?queue=all&q=Holdings&segment=MMB").json())}
    assert mmb == {"CLM-UX2", "CLM-UX3"}
    none = {x["claim_id"] for x in _mine(client.get("/api/workbench?queue=all&q=Holdings&segment=none").json())}
    assert none == {"CLM-UX4", "CLM-UX5", "CLM-UX6"}
    assert client.get("/api/workbench?segment=XL").status_code == 400


def test_stage_date_of_loss_and_sort(client):  # noqa: F811
    _seed()
    login(client, "sam")
    r = client.get("/api/workbench?queue=all&q=Holdings&dol_from=2026-09-10&dol_to=2026-10-10").json()  # UX5/6: August
    assert {x["claim_id"] for x in _mine(r)} == {"CLM-UX2", "CLM-UX3"}
    assert client.get("/api/workbench?dol_from=10/09/2026").status_code == 400
    rows = _mine(client.get("/api/workbench?queue=all&q=Holdings&sort=-dol").json())
    assert [x["claim_id"] for x in rows] == ["CLM-UX4", "CLM-UX3", "CLM-UX2", "CLM-UX1", "CLM-UX6", "CLM-UX5"]
    # every new claim is at the first audit stage; intake shows under Initial Claim Review
    first = {x["claim_id"] for x in _mine(client.get("/api/workbench?queue=all&q=Holdings&step=initial_review").json())}
    assert first == {"CLM-UX1", "CLM-UX2", "CLM-UX3", "CLM-UX4", "CLM-UX5", "CLM-UX6"}
    assert all(x["step_label"] == "Initial Claim Review" for x in rows)
    assert client.get("/api/workbench?step=closure").status_code == 400


def test_dashboard_audit_outcome_and_trend(client):  # noqa: F811
    _seed()
    login(client, "rachel")
    s = client.get("/api/leadership/summary").json()
    o = s["outcome"]
    # every claim is in exactly one slice; only Valid claims count as audited
    assert o["without"] + o["with"] + o["pending"] == s["kpis"]["claims"]["value"]
    assert o["drill_audited"].startswith("/workbench?") and "audit=valid" in o["drill_audited"]
    assert all("audited" in t and 0 <= t["audited"] <= t["claims"] for t in s["trend"])
    # with leakage needs a reviewer's confirmed adjustment: a Valid claim with only a potential amount is "without"
    with SessionLocal() as db:
        db.add(Finding(id="UX1x", claim_id="CLM-UX1", stage_key="estimate", code="EST.L01", category="price", severity="low",
                       title="Kept", amount=Decimal("50.00"), status="accepted", disposition={"treatment": "adjust", "by": "u"}))
        db.commit()
    s2 = client.get("/api/leadership/summary").json()["outcome"]
    assert s2["with"] == o["with"] + 1 and s2["without"] == o["without"] - 1


def test_business_segment_can_be_picked_at_intake(client):  # noqa: F811
    login(client, "sam")
    bad = client.post("/api/claims", json={"id": "CLM-UX9", "insured_name": "Segment Co", "business_segment": "Large"})
    assert bad.status_code == 422
    ok = client.post("/api/claims", json={"id": "CLM-UX9", "insured_name": "Segment Co", "business_segment": "SMB"})
    assert ok.status_code == 200, ok.text
    assert client.get("/api/claims/CLM-UX9").json()["business_segment"] == "SMB"
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == "CLM-UX9", AuditEvent.action == "claim.created")).one()
        assert ev.after["business_segment"] == "SMB"
