"""PRD v2.1 §6 Workbench queues and the Leadership Dashboard: queue membership, drill-through filters, the Leadership 403
for an Adjuster and the leakage identified vs addressed split."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.db import SessionLocal, now
from app.models import Claim, Document, Finding
from app.services import workflow
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)


def _claim(db, cid: str, **kw) -> Claim:
    c = Claim(id=cid, insured_name=f"{cid} LLC", loss_type="water", loss_date=date(2026, 10, 3), reported_amount=Decimal("10000.00"),
              status="in_review", **kw)
    db.add(c)
    db.flush()
    workflow.ensure_stages(db, c)
    return c


def _finding(db, cid: str, fid: str, status="open", amount="500.00", category="price", treatment=None, severity="medium") -> None:
    db.add(Finding(id=fid, claim_id=cid, stage_key="estimate", code=f"EST.{fid}", category=category, severity=severity, title=f"Finding {fid}",
                   amount=Decimal(amount), status=status, disposition={"treatment": treatment} if treatment else None))


def _seed():
    from app.models import User
    from sqlalchemy import select
    with SessionLocal() as db:
        sam = db.scalar(select(User).where(User.username == "sam"))
        _claim(db, "CLM-W1", disposition="eligible", assigned_to=sam.id)
        _claim(db, "CLM-W2", disposition="eligible")
        _finding(db, "CLM-W2", "W2a")
        _claim(db, "CLM-W3", disposition="ineligible_candidate", disposition_reason="Loss date outside the policy period")
        _claim(db, "CLM-W4", disposition="on_hold", hold_until=date(2026, 12, 15))
        c5 = _claim(db, "CLM-W5", disposition="eligible")
        db.add(Document(id="DOC-W5", claim_id="CLM-W5", filename="scan.pdf", sha256="x" * 64, size=1, kind="pdf", storage_path="x",
                        status="failed", status_detail="Unreadable scan"))
        c5.status = "in_review"
        _claim(db, "CLM-W6", disposition="eligible")
        _finding(db, "CLM-W6", "W6a", status="accepted", amount="800.00", category="wtest_qty", treatment="adjust")
        _finding(db, "CLM-W6", "W6b", status="accepted", amount="200.00", category="wtest_qty")  # accepted, no money change
        _finding(db, "CLM-W6", "W6c", status="open", amount="300.00", category="wtest_qty")
        _finding(db, "CLM-W6", "W6d", status="rejected", amount="100.00", category="wtest_qty")
        _finding(db, "CLM-W6", "W6e", status="open", amount="9999.00", category="business_income")  # BI is never counted
        db.commit()


def _ids(r):  # this module's claims only: other test modules share the database
    return {x["claim_id"] for x in r["rows"] if x["claim_id"].startswith("CLM-W")}


def test_queue_membership_and_counts(client):  # noqa: F811
    _seed()
    login(client, "sam")
    r = client.get("/api/workbench?queue=needs_review").json()
    assert {"CLM-W2", "CLM-W6"} <= _ids(r) and not ({"CLM-W1", "CLM-W3", "CLM-W4"} & _ids(r))
    row = next(x for x in r["rows"] if x["claim_id"] == "CLM-W2")
    assert row["reason"] == "Finding W2a" and row["field"] and row["due"] and row["next_action"]["label"] and row["flags"] == 1
    assert row["amount"] == "10000.00" and isinstance(row["amount"], str)
    assert "CLM-W1" in _ids(client.get("/api/workbench?queue=proceeding").json())
    assert "CLM-W2" not in _ids(client.get("/api/workbench?queue=proceeding").json())
    hold = client.get("/api/workbench?queue=ineligible_hold").json()
    assert {"CLM-W3", "CLM-W4"} <= _ids(hold)
    pi = client.get("/api/workbench?queue=processing_issues").json()
    issue = next(x for x in pi["rows"] if x["claim_id"] == "CLM-W5")
    assert issue["issue"]["retry"]["url"] == "/api/documents/DOC-W5/reprocess" and issue["issue"]["error"] == "Unreadable scan"
    assert _ids(client.get("/api/workbench?queue=my_queue").json()) == {"CLM-W1"}
    n = client.get("/api/workbench?queue=all").json()["counts"]
    assert n["ineligible_hold"] >= 2 and n["my_queue"] >= 1 and n["processing_issues"] >= 1
    assert client.get("/api/workbench?queue=nope").status_code == 400


def test_filters_drill_through(client):  # noqa: F811
    login(client, "sam")
    r = client.get("/api/workbench?queue=all&category=wtest_qty").json()
    assert _ids(r) == {"CLM-W6"} and r["filters"] == {"category": "wtest_qty"}
    assert _ids(client.get("/api/workbench?queue=all&adjuster=sam").json()) == {"CLM-W1"}
    assert _ids(client.get("/api/workbench?queue=all&adjuster=unassigned&category=wtest_qty").json()) == {"CLM-W6"}
    m = now().strftime("%Y-%m")
    assert "CLM-W6" in _ids(client.get(f"/api/workbench?queue=all&month={m}").json())
    assert _ids(client.get("/api/workbench?queue=all&month=1999-01").json()) == set()


def test_leadership_guard(client):  # noqa: F811
    login(client, "sam")
    assert client.get("/api/leadership/summary").status_code == 403
    assert client.get("/api/leadership/reports").status_code == 403
    assert client.get("/api/reports").status_code == 403
    login(client, "rachel")
    assert client.get("/api/leadership/summary").status_code == 200
    assert client.get("/api/reports").status_code == 200


def test_leakage_identified_vs_addressed(client):  # noqa: F811
    login(client, "rachel")
    s = client.get("/api/leadership/summary").json()
    qty = next(x for x in s["by_category"] if x["category"] == "wtest_qty")
    assert qty["identified"] == "1400.00"  # 800 + 200 + 300 + 100; the Business Income finding is excluded
    assert qty["addressed"] == "800.00" and qty["under_review"] == "300.00"
    assert qty["accepted_no_adjustment"] == "200.00" and qty["dismissed"] == "100.00"
    assert not any("business" in x["category"] for x in s["by_category"])
    assert Decimal(s["leakage"]["identified"]) >= Decimal(s["leakage"]["addressed"]) >= Decimal("800.00")
    assert qty["drill"] == "/workbench?queue=all&category=wtest_qty"
    assert s["kpis"]["needs_review"]["drill"] == "/workbench?queue=needs_review"
    assert all(isinstance(x["identified"], str) for x in s["trend"]) and s["review_mix"]
