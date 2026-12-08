"""Public price records (services/price_records.json): complete, Decimal, cited to a page, and applied under the region
policy chosen for this build (same state, within 36 months of the loss). When a source PDF is on this machine
(python -m seed.fetch_price_sources), each record's printed words and price are found on the row of the cited page."""
from __future__ import annotations

import hashlib
from datetime import date
from decimal import Decimal

import fitz
import pytest

from app.config import settings
from app.services import pricing
from app.services.rules import estimate
from seed.fetch_price_sources import path_of

UNITS = {"EA", "EA-DAY", "SF", "LF", "SY", "DAY", "HR", "LS", "GAL"}


def test_records_are_complete():
    d = pricing.data()
    assert d["version"] == pricing.VERSION and d["region_policy"]["id"] == pricing.REGION_POLICY
    pages = {s["id"]: s["pages"] for s in d["sources"]}
    for s in d["sources"]:
        assert all(s.get(k) for k in ("short", "issuer", "title", "kind", "url", "effective", "retrieved", "sha256", "note")), s["id"]
        assert s["region"]["state"] in pricing.US_STATES and len(s["sha256"]) == 64
        assert date.fromisoformat(s["effective"]) <= date.fromisoformat(s["retrieved"])
    for r in d["records"]:
        assert r["source"] in pages and r["item"] in d["items"] and r["unit"] in UNITS, r
        assert r["unit"] == d["items"][r["item"]]["unit"]  # as printed: no unit is converted
        assert Decimal(r["price"]) > 0 and Decimal(r["price_printed"].replace("$", "").replace(",", "")) == Decimal(r["price"])
        assert isinstance(r["page"], int) and 1 <= r["page"] <= pages[r["source"]]
        assert r["printed"] and r["vendor"] and r["unit_printed"] and r["column"]


@pytest.mark.parametrize("sid", [s["id"] for s in pricing.sources()])
def test_printed_words_are_on_the_cited_page(sid):
    p = path_of(sid)
    if not p.exists():
        pytest.skip("source PDF not downloaded (python -m seed.fetch_price_sources)")
    src = next(s for s in pricing.sources() if s["id"] == sid)
    assert hashlib.sha256(p.read_bytes()).hexdigest() == src["sha256"]
    with fitz.open(p) as d:
        for r in (r for r in pricing.data()["records"] if r["source"] == sid):
            pg = d[r["page"] - 1]
            # `search`: the first printed line, where the words break across lines at a hyphen ("Anti-" / "Microbial")
            items, prices = pg.search_for(r.get("search") or r["printed"].split(" - >")[0]), pg.search_for(r["price_printed"])
            assert items and prices, r
            # the price is printed on the item's row, to its right
            assert any(abs((a.y0 + a.y1) / 2 - (b.y0 + b.y1) / 2) < 12 and b.x0 > a.x0 for a in items for b in prices), r


def test_state_and_months():
    assert pricing.state_of("123 Lakeview Ave, Chicago, IL 60614") == "IL"
    assert pricing.state_of("1 Main St, Jackson, MS") == "MS"
    assert pricing.state_of("Unit 4, Somewhere") is None and pricing.state_of(None) is None
    assert pricing.months_apart(date(2022, 8, 14), date(2026, 3, 5)) == 42
    assert pricing.months_apart(date(2026, 5, 22), date(2026, 3, 5)) == 2


def test_region_policy_decides_what_may_flag():
    il = pricing.reference_for("Air mover (per 24 hr period)", "EA-DAY", "IL", date(2026, 3, 5), demo_list=True)
    assert il["basis"] == "demo" and il["unit_price"] == Decimal("35.00") and "made up" in il["note"]
    pub = il["public"]  # Mississippi, Iowa, South Carolina and Maine records: context for an Illinois loss
    assert (pub["n"], pub["applicable"], pub["low"], pub["high"], pub["sources"]) == (8, 0, "24.88", "40.00", 4)
    ms = pricing.reference_for("Air mover (per 24 hr period)", "EA-DAY", "MS", date(2024, 6, 1))
    assert ms["basis"] == "public" and ms["unit_price"] == Decimal("40.00") and ms["public"]["applicable"] == 3
    old = pricing.reference_for("Air mover (per 24 hr period)", "EA-DAY", "MS", date(2026, 3, 5), demo_list=True)
    assert old["basis"] == "demo" and old["public"]["applicable"] == 0  # 42 months on
    assert any("42 months" in r["why"] for r in old["public"]["records"])
    ia = pricing.reference_for("Dehumidifier - large (per 24 hr period)", "EA-DAY", "IA", date(2026, 3, 5))
    assert ia["basis"] == "public" and ia["unit_price"] == Decimal("145.00") and ia["public"]["applicable"] == 2
    assert pricing.item_for("Desiccant dehumidifier 5000 CFM", "EA-DAY") is None  # another kind of machine
    assert pricing.item_for("Air mover", "EA") is None  # per day only: units are never converted
    assert pricing.reference_for("Air mover", "EA-DAY", None, None)["public"]["applicable"] == 0  # unknown state


def _line(code: str, desc: str, unit: str, qty: str, price: str) -> dict:
    qn, p = Decimal(qty), Decimal(price)
    return {"output_id": None, "document_id": "DOC-E", "row": 1, "refs": [], "code": code, "description": desc, "unit": unit,
            "qty": qn, "unit_price": p, "total": qn * p, "dep_pct": None, "depreciation": None, "acv": qn * p,
            "arith_ok": True, "method": "model", "needs_review": False, "review_status": "unreviewed"}


def test_price_flags_name_their_sources():
    v = {"lines": [_line("A2", "Air mover (per 24 hr period)", "EA-DAY", "72", "45.00"),
                   _line("C2", "Flooring - LVP install, commercial grade", "SF", "1200", "12.00")]}
    fl, bench, _ = estimate.flags(v, [], {}, {"state": "MS", "loss_date": date(2024, 6, 1), "demo_list": True})
    price = {f["code"]: f for f in fl if f["category"] == "price"}
    assert set(price) == {"A2", "C2"}
    a2 = price["A2"]
    assert a2["pricing_basis"] == "public" and a2["pricing_version"] == pricing.VERSION
    assert "Mississippi Department of Finance and Administration" in a2["source"]
    assert "p. 3" in a2["source"] and "p. 9" in a2["source"] and "effective 2022-08-14" in a2["source"]
    assert a2["rcv_impact"] == "360.00"  # (45.00 - 40.00) x 72: a potential variance for review
    assert price["C2"]["pricing_basis"] == "demo" and "made up" in price["C2"]["source"]
    b = {r["code"]: r for r in bench}
    assert b["A2"]["basis"] == "public" and b["A2"]["within"] is False and b["A2"]["public"]["applicable"] == 3
    # an Illinois loss (the demo claim): the demo list checks the line; the public records are context
    fl, bench, _ = estimate.flags(v, [], {}, {"state": "IL", "loss_date": date(2026, 3, 5), "demo_list": True})
    assert next(f for f in fl if f["category"] == "price" and f["code"] == "A2")["pricing_basis"] == "demo"
    assert next(r for r in bench if r["code"] == "A2")["public"]["applicable"] == 0


def test_the_demo_list_checks_the_seeded_demo_claim_only():
    from seed.claim_data import CLAIM

    assert pricing.demo_list_for(CLAIM["claim_id"]) and CLAIM["claim_id"] in settings.demo_claims
    assert not pricing.demo_list_for("CLM-90008") and not pricing.demo_list_for(None)
    # without the demo list, a line whose records are all context is not checked, and a line nothing covers has none
    il = pricing.reference_for("Air mover (per 24 hr period)", "EA-DAY", "IL", date(2026, 3, 5))
    assert il["basis"] == "context" and il["unit_price"] is None and il["public"]["n"] == 8
    assert pricing.reference_for("Flooring - LVP install, commercial grade", "SF", "IL", date(2026, 3, 5)) is None


def test_a_real_claim_is_checked_against_public_records_only():
    v = {"lines": [_line("A2", "Air mover (per 24 hr period)", "EA-DAY", "72", "45.00"),
                   _line("C2", "Flooring - LVP install, commercial grade", "SF", "1200", "12.00"),
                   _line("C3", "Dumpster load - approx. 20 yards", "EA", "1", "900.00"),
                   {**_line("G1", "Supervision", "HR", "1", "1.00"), "unit_price": None}]}
    fl, bench, _ = estimate.flags(v, [], {}, {"state": "MS", "loss_date": date(2024, 6, 1)})  # demo_list not set
    price = [f for f in fl if f["category"] == "price"]
    assert {f["code"] for f in price} == {"A2", "C3"} and {f["pricing_basis"] for f in price} == {"public"}  # never demo
    b = {r["code"]: r for r in bench}
    assert set(b) == {"A2", "C2", "C3"}  # every priced line has a row; a line without a price has none
    assert b["C2"]["basis"] == "none" and b["C2"]["within"] is None and b["C2"]["public"] is None
    assert b["C2"]["reference"] is None and b["C2"]["unit_price"] == "12.00"
    cov = estimate.price_coverage(v, bench, False)
    assert (cov["lines"], cov["priced"], cov["applicable"], cov["none"], cov["demo"]) == (4, 3, 2, 1, 0)
    assert cov["applicable"] + cov["context"] + cov["none"] == cov["priced"]
    # an Illinois loss has no applicable record: nothing is flagged, the records are context
    fl, bench, _ = estimate.flags(v, [], {}, {"state": "IL", "loss_date": date(2026, 3, 5)})
    assert not [f for f in fl if f["category"] == "price"]
    assert {r["code"]: r["basis"] for r in bench}["A2"] == "context"


def test_coverage_table_counts_records_by_item_and_state():
    cov = pricing.coverage()
    cells = {(c["item"], c["state"]): c for c in cov["cells"]}
    assert set(cov["states"]) >= {"MS", "IA"} and {i["item"] for i in cov["items"]} >= {"air_mover", "dumpster"}
    assert sum(c["records"] for c in cov["cells"]) == len(pricing.data()["records"])
    ms = cells[("air_mover", "MS")]
    assert (ms["records"], ms["high"]) == (3, "40.00") and ms["newest"] == "2022-08-14"
    for c in cov["cells"]:
        assert Decimal(c["low"]) <= Decimal(c["high"]) and c["sources"] >= 1


def test_day_rates_are_read_as_printed():
    # Xactimate prints an equipment day rate as EA with the 24-hour period in the words
    assert pricing.line_unit("Air mover (per 24 hour period) - No monitoring", "EA") == "EA-DAY"
    assert pricing.line_unit("Negative air fan/Air scrubber (24 hr period) - No monit.", "ea") == "EA-DAY"
    assert pricing.line_unit("Dehumidifier", "DA") == "EA-DAY" and pricing.line_unit("Air mover", "EA") == "EA"
    assert pricing.line_unit("Air mover - weekly rental", "WK") == "WK"  # nothing is converted
    item = pricing.item_for
    assert item("Air mover (per 24 hour period) - No monitoring", "EA") == "air_mover"
    assert item("Dehumidifier (per 24 hour period) - XLarge - No monitoring", "EA") == "dehumidifier_lgr"
    assert item("Neg. air fan/Air scrub.-Large (per 24 hr period)-No monit.", "EA") == "air_scrubber"
    assert item("Apply anti-microbial agent to the surface area", "SF") == "antimicrobial"
    assert item("Air mover", "EA") is None and item("Air mover - weekly rental", "WK") is None
    assert item("Multi-port air mover adapter (per 24 hr period)- No monit.", "EA") is None  # an accessory
    assert item("Add for HEPA filter (for negative air exhaust fan)", "EA") is None
    assert item("Dehumidifier (per 24 hour period) - Desiccant - No monit.", "EA") is None
    assert item("Antimicrobial, concentrate", "GAL") is None


def test_the_loss_state_comes_from_the_documents_when_the_claim_has_none(monkeypatch):
    from types import SimpleNamespace

    from app.services import facts

    seen = []

    def fields(db, claim_id, doc_type):
        seen.append(doc_type)
        return {"loss_location": {"value": "1 Main St, Jackson, MS 39201", "refs": [{"document_id": "DOC-A", "page": 1}]}}             if doc_type == "adjuster_report" else {}
    monkeypatch.setattr(facts, "fields", fields)
    from app.config import settings
    monkeypatch.setattr(settings, "ctx_compare", False)  # today's order: the claim record's state first
    got = estimate.loss_state(None, SimpleNamespace(id="CLM-X", property_address="Pending"))
    assert got == {"state": "MS", "from": "adjuster_report", "refs": [{"document_id": "DOC-A", "page": 1}]}
    assert seen == ["fnol", "adjuster_report"]  # the FNOL is asked first
    got = estimate.loss_state(None, SimpleNamespace(id="CLM-X", property_address="9 Elm St, Ames, IA 50010"))
    assert got["state"] == "IA" and got["from"] == "claim"
    # ctx-compare-v1: the documents first (the record's address may be a mailing address), the record last
    monkeypatch.setattr(settings, "ctx_compare", True)
    got = estimate.loss_state(None, SimpleNamespace(id="CLM-X", property_address="9 Elm St, Ames, IA 50010"))
    assert got["state"] == "MS" and got["from"] == "adjuster_report"
    monkeypatch.setattr(facts, "fields", lambda *a: {})
    assert estimate.loss_state(None, SimpleNamespace(id="CLM-X", property_address="9 Elm St, Ames, IA 50010"))["from"] == "claim"
    assert estimate.loss_state(None, SimpleNamespace(id="CLM-X", property_address=None))["state"] is None
