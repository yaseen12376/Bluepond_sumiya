"""PRD v2.1 §18-§19: standards catalogue and loader, peril activation, evidence checks, BLS wage outlier flag.
All data synthetic; wage figures below are test values, not BLS figures."""
from __future__ import annotations

import json
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.models import Claim, Standard, StandardMapping, WageBenchmark
from app.services import bls
from app.services import standards as std
from app.services.rules import FindingSink
from app.services.rules import standards as rs
from tests.test_build2 import _doc, _field, _row


def _db():
    init_db()
    return SessionLocal()


def test_loader_idempotent_and_catalogue():
    with _db() as db:
        a = std.load_catalogue(db)
        db.commit()
        b = std.load_catalogue(db)
        db.commit()
        assert a == b
        assert len(db.scalars(select(Standard)).all()) == 5
        assert len(db.scalars(select(StandardMapping)).all()) == a["mappings"]
        assert db.get(Standard, "IICRC-S500").edition.startswith("Fifth Edition")
        chi = std.jurisdiction_for(db, "123 Lakeview Ave, Chicago, IL 60614")
        assert chi["verified"] and chi["labor_taxable"] == "no" and chi["bls_area"] == "16980"
        assert std.jurisdiction_for(db, "1 Main St, Austin, TX 78701")["label"] == "Code reference not verified"
        n = bls.load_wages(db)
        assert bls.load_wages(db) == n  # offline file; idempotent (0 rows until the BLS file is retrieved)


def test_peril_activation():
    assert std.activated("Pipe burst in utility room") == ["IICRC-S500"]
    assert std.activated("mold growth after leak") == ["IICRC-S500", "IICRC-S520"]
    assert std.activated("kitchen fire, smoke damage") == ["IICRC-S700"]
    assert "FEMA-NFIP" not in std.activated("flood damage", "private flood policy")
    assert "FEMA-NFIP" in std.activated("flood damage", "Standard Flood Insurance Policy (SFIP) NFIP")
    assert "ICC-AHJ" in std.activated("wind", "", "Code upgrade: permit fee")


def _claim(db, cid, cause):
    db.add(Claim(id=cid, loss_type="water", cause_of_loss=cause, property_address="123 Lakeview Ave, Chicago, IL 60614"))
    db.flush()


def test_evidence_check_review_then_pass():
    with _db() as db:
        std.load_catalogue(db)
        _claim(db, "CLM-STD1", "Pipe burst in utility room")
        sink = FindingSink(db, "CLM-STD1")
        rs.run(db, "CLM-STD1", sink)
        out = {c["check_id"]: c["outcome"] for c in sink.checks}
        assert out["STD.water.moisture_readings"] == "review" and out["STD.water.drying_log"] == "review"
        assert any("evidence not found" in c["label"] for c in sink.checks)
        assert not any("non-compliant" in (c["reason"] or "").lower() for c in sink.checks)

        _claim(db, "CLM-STD2", "Pipe burst")
        d = _doc(db, "CLM-STD2", "supporting_report", "drying.pdf")
        db.flush()
        for k, v in [("report_kind", "plumber"), ("readings", "Wall 28%, subfloor 22%"), ("equipment_days", "2 dehumidifiers, 3 days"),
                     ("findings", "PRV failed, replaced")]:
            _field(db, d, "supporting", k, v)
        db.flush()
        sink = FindingSink(db, "CLM-STD2")
        rs.run(db, "CLM-STD2", sink)
        out = {c["check_id"]: c["outcome"] for c in sink.checks}
        assert out["STD.water.moisture_readings"] == "pass" and out["STD.water.drying_log"] == "pass"
        assert out["STD.water.cause_documentation"] == "pass"
        db.rollback()


def test_wage_outlier_and_band():
    with _db() as db:
        db.merge(WageBenchmark(id="16980:47-2031:TEST", area_code="16980", area_name="Chicago test", soc_code="47-2031", occupation="Carpenters",
                               reference_period="TEST", hourly_mean=Decimal("35"), hourly_median=Decimal("34"), hourly_p75=Decimal("42"),
                               hourly_p90=Decimal("50")))
        db.flush()
        b = db.get(WageBenchmark, "16980:47-2031:TEST")
        assert bls.map_trade("Carpenter - finish labor") == ("47-2031", "high")
        assert bls.compare(Decimal("70"), b, Decimal("50"))["status"] == "within"  # 40% over p90, inside the 50% margin
        r = bls.compare(Decimal("80"), b, Decimal("50"))
        assert r["status"] == "outlier" and "Comparison basis" in r["text"]
        assert bls.compare(Decimal("80"), None)["text"] == "Benchmark unavailable"

        _claim(db, "CLM-STD3", "Pipe burst")
        d = _doc(db, "CLM-STD3", "estimate", "est.pdf")
        db.flush()
        _field(db, d, "estimate", "version", "1")
        _row(db, d, "estimate", "line_items", 1, {"description": "Carpenter labor", "unit": "HR", "qty": "8", "unit_price": "80.00"})
        _row(db, d, "estimate", "line_items", 2, {"description": "Carpenter trim labor", "unit": "HR", "qty": "8", "unit_price": "55.00"})
        db.flush()
        sink = FindingSink(db, "CLM-STD3")
        rs.wages(db, db.get(Claim, "CLM-STD3"), rs._lines(db, db.get(Claim, "CLM-STD3")), sink)
        flagged = [c for c in sink.checks if c["outcome"] == "review"]
        passes = [c for c in sink.checks if c["outcome"] == "pass"]
        assert len(flagged) == 1 and len(passes) == 1
        db.rollback()


def test_bls_parse():
    ids = bls.series_ids()
    assert len(ids) == 44 and ids[0] == "OEUM0016980000000472031" + "03"
    resp = [{"Results": {"series": [{"seriesID": ids[0], "data": [{"value": "31.5"}]}, {"seriesID": ids[3], "data": [{"value": "50.1"}]}]}}]
    got = bls.parse_response(resp)
    assert got["47-2031"]["hourly_mean"] == "31.5" and got["47-2031"]["hourly_p90"] == "50.1"
    assert json.loads(bls.DATA.read_text(encoding="utf-8"))["status"] in ("retrieved", "not_retrieved")
