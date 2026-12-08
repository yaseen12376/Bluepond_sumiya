"""All pages, 5 Dec 2026: the dashboard's reporting period (Month / Quarter / Year / Custom) is a real server filter on the
day a claim was received. Every dashboard figure and every drill link reads the same claims, and the Workbench filters
the same way, so a click on a figure opens exactly the claims behind it."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from app.db import SessionLocal
from app.models import Claim, Finding
from app.services import workflow
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)


def _seed() -> None:
    # 2025 dates: every other test module's claims are received "now" (2026), so a 2025 period holds only these
    with SessionLocal() as db:
        for cid, received, amount in (("CLM-PRD1", datetime(2025, 3, 10, 9), "1200.00"), ("CLM-PRD2", datetime(2025, 6, 20, 15), "700.00")):
            c = Claim(id=cid, insured_name=f"{cid} LLC", loss_type="water", loss_date=date(2025, 2, 1), reported_amount=Decimal("5000.00"),
                      status="in_review", disposition="eligible", created_at=received)
            db.add(c)
            db.flush()
            workflow.ensure_stages(db, c)
            db.add(Finding(id=f"{cid}-f", claim_id=cid, stage_key="estimate", code=f"EST.{cid}", category="ptest_price", severity="medium",
                           title=f"Finding {cid}", amount=Decimal(amount), status="open"))
        db.commit()


def test_summary_reads_only_the_period(client):  # noqa: F811
    _seed()
    login(client, "rachel")
    march = client.get("/api/leadership/summary?from=2025-03-01&to=2025-03-31").json()
    assert march["period"] == {"from": "2025-03-01", "to": "2025-03-31"}
    assert march["kpis"]["claims"]["value"] == 1
    cats = {c["category"]: c for c in march["by_category"]}
    assert Decimal(cats["ptest_price"]["identified"]) == Decimal("1200.00")  # March's finding only, not June's
    assert [t["month"] for t in march["trend"]] == ["2025-03"]

    half = client.get("/api/leadership/summary?from=2025-01-01&to=2025-06-30").json()
    assert half["kpis"]["claims"]["value"] == 2
    # the whole portfolio when no period is given, and it holds both
    assert client.get("/api/leadership/summary").json()["kpis"]["claims"]["value"] >= 2


def test_drill_links_carry_the_period(client):  # noqa: F811
    login(client, "rachel")
    s = client.get("/api/leadership/summary?from=2025-03-01&to=2025-03-31").json()
    q = parse_qs(urlparse(s["kpis"]["claims"]["drill"]).query)
    assert q["from"] == ["2025-03-01"] and q["to"] == ["2025-03-31"]
    # and the Workbench honours them: only the March claim
    login(client, "sam")
    rows = client.get("/api/workbench?queue=all&from=2025-03-01&to=2025-03-31").json()["rows"]
    assert {r["claim_id"] for r in rows} == {"CLM-PRD1"}
    rows = client.get("/api/workbench?queue=all&from=2025-06-20").json()["rows"]  # one bound open, the bound day inclusive
    assert "CLM-PRD2" in {r["claim_id"] for r in rows} and "CLM-PRD1" not in {r["claim_id"] for r in rows}


def test_bad_period_is_refused(client):  # noqa: F811
    login(client, "rachel")
    assert client.get("/api/leadership/summary?from=March").status_code == 400
    assert client.get("/api/leadership/summary?from=2025-04-01&to=2025-03-01").status_code == 400
    login(client, "sam")
    assert client.get("/api/workbench?to=2025-13-01").status_code == 400


def test_export_and_tabs_follow_the_period(client):  # noqa: F811
    from io import BytesIO

    from openpyxl import load_workbook
    login(client, "rachel")
    r = client.get("/api/leadership/summary.xlsx?from=2025-03-01&to=2025-03-31")
    assert r.status_code == 200 and 'filename="dashboard_2025-03-01_2025-03-31.xlsx"' in r.headers["content-disposition"]
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["Summary", "By category", "By month", "By adjuster"]
    figures = {row[0]: row[1] for row in wb["Summary"].iter_rows(min_row=5, values_only=True)}
    assert figures["Total claims"] == 1
    assert [row[0] for row in wb["By month"].iter_rows(min_row=2, values_only=True)] == ["2025-03"]
    rows = client.get("/api/leadership/reports?from=2025-03-01&to=2025-03-31").json()
    assert rows["portfolio"]["claims"] == 1 and rows["period"]["from"] == "2025-03-01"


def test_period_can_read_the_loss_or_audit_day(client):  # noqa: F811
    """The Claim Audit System prototype's "Sort by Date" (8 Dec 2026): the period reads the day received (default), the
    date of loss, or the day every stage was signed off."""
    login(client, "rachel")
    feb = "/api/leadership/summary?from=2025-02-01&to=2025-02-28"
    cats = lambda s: {c["category"]: c for c in s["by_category"]}  # noqa: E731
    assert "ptest_price" not in cats(client.get(feb).json())  # received in March and June, not February
    by_loss = client.get(feb + "&date=loss").json()
    assert Decimal(cats(by_loss)["ptest_price"]["identified"]) == Decimal("1900.00")  # both lost on 1 Feb 2025
    assert "ptest_price" not in cats(client.get("/api/leadership/summary?from=2025-01-01&to=2025-12-31&date=audited").json())
    assert client.get(feb + "&date=closed").status_code == 400


def test_date_basis_drills_and_audited_day(client):  # noqa: F811
    """A drill under "Date of Loss" opens the claims the figure counted (8 Dec 2026 review), and "audited" reads claims
    whose stages are all completed or waived even when a stage carries no sign-off stamp."""
    login(client, "rachel")
    s = client.get("/api/leadership/summary?from=2025-02-01&to=2025-02-28&date=loss").json()
    q = parse_qs(urlparse(s["kpis"]["claims"]["drill"]).query)
    assert q["date"] == ["loss"] and q["from"] == ["2025-02-01"]
    login(client, "sam")
    rows = client.get("/api/workbench?queue=all&from=2025-02-01&to=2025-02-28&date=loss").json()["rows"]
    assert {"CLM-PRD1", "CLM-PRD2"} <= {r["claim_id"] for r in rows}
    assert client.get("/api/workbench?queue=all&date=closed").status_code == 400

    from app.services import queues
    with SessionLocal() as db:
        c = db.get(Claim, "CLM-PRD2")
        for st in c.stages:
            st.status, st.completed_at = "completed", None
        c.stages[0].status = "waived"
        c.stages[-1].completed_at = datetime(2025, 7, 4, 10)
        db.flush()
        assert queues.day_of(c, "audited") == "2025-07-04"
        c.stages[-1].completed_at = None
        assert queues.day_of(c, "audited") is None  # no stamp and not closed: no audited day
        c.stages[1].status = "in_progress"
        c.stages[-1].completed_at = datetime(2025, 7, 4, 10)
        assert queues.day_of(c, "audited") is None  # a stage still open
        db.rollback()
