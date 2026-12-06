"""op-base-v1 (7 Dec 2026): EST.L08 works the O&P percent out on the amount the estimate prints its O&P on.

CLM-90013's summary prints Line Item Total 74,684.58, Material Sales Tax 1,393.83, Subtotal 76,078.41, then Overhead
7,608.14 and Profit 7,608.14: 10 % + 10 % of the subtotal, tax included. Over the line item total alone that is 20.4 %,
and EST.L08 opened when SUMMARY_BLOCK went live (6 Dec 23:08). CLM-90017 prints its O&P straight after the line item
total (tax after it): the base stays the line item total. Without a printed base, today's behaviour is kept.
"""
from __future__ import annotations

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import Claim, Finding, RuleCheck
from app.modules.payments import estsummary
from app.services.rules import estimate as est
from app.services.rules import run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc
from tests.test_terms_v1 import ESTIMATE, _add_pages, _out, _row, pages
from tests.test_v21_estimate import L, run

# the summary blocks as the two claims print them (CLM-90013 p36, CLM-90017 p26)
CLM_90013 = {36: ["Summary for Dwelling", "Line Item Total | 74,684.58", "Material Sales Tax | 1,393.83",
                  "Subtotal | 76,078.41", "Overhead | 7,608.14", "Profit | 7,608.14",
                  "Replacement Cost Value | $91,517.02", "Net Claim | $91,517.02"]}
CLM_90017 = {26: ["Summary for Dwelling", "Line Item Total | 254,319.29", "Overhead | 25,431.90", "Profit | 25,431.90",
                  "Total Tax(Rep-Maint) | 20,218.39", "Replacement Cost Value | $325,401.48",
                  "Net Claim | $325,401.48"]}


def base_of(spec: dict) -> dict | None:
    return estsummary.op_base(estsummary.read_summary(pages(spec)), "DOC-E")


def header(ov: str, pr: str, lit: str, op_base: dict | None = None) -> dict:
    return {"overhead": D(ov), "profit": D(pr), "line_item_total": D(lit), "op": D(ov) + D(pr), "refs": [],
            "op_base": op_base}


# ---------------------------------------------------------------- what the summary prints O&P on
def test_the_subtotal_o_and_p_follows_is_the_base_when_it_ties_out():
    b = base_of(CLM_90013)
    assert b["ok"] and b["key"] == "subtotal" and b["label"] == "Subtotal" and b["version"] == "op-base-v1"
    assert b["value"] == D("76078.41") and isinstance(b["value"], D)  # money stays Decimal
    assert b["line_item_total"] == D("74684.58")
    assert [(a["label"], a["value"], a["refs"][0]["lines"]) for a in b["added"]] == [
        ("Material Sales Tax", D("1393.83"), ["p36:L3"])]
    assert b["refs"][0]["lines"] == ["p36:L4"]  # the printed Subtotal row is the source
    small = base_of({2: ESTIMATE[2]})  # the terms-v1 test estimate prints the same layout
    assert small["ok"] and small["value"] == D("1130.00") and small["line_item_total"] == D("1100.00")


def test_o_and_p_printed_straight_after_the_line_item_total_keeps_that_base():
    b = base_of(CLM_90017)
    assert b["ok"] and b["key"] == "line_item_total" and b["value"] == D("254319.29") and b["added"] == []


def test_a_subtotal_that_does_not_tie_out_is_not_the_base():
    spec = {2: ["Summary for Dwelling", "Line Item Total | 1,100.00", "Material Sales Tax | 30.00", "Subtotal | 1,150.00",
                "Overhead | 113.00", "Profit | 113.00", "Replacement Cost Value | $1,376.00"]}
    b = base_of(spec)
    assert b["ok"] is False and "1150.00" in b["note"] and "(= 1130.00)" in b["note"]
    r = est.op_percent(header("113.00", "113.00", "1100.00", b), [])
    assert r["pct"] == D("20.5") and r["inputs"]["base"] == "1100.00" and "line item total is the base" in r["inputs"]["base_note"]
    lone = base_of({2: ["Summary", "Subtotal | 1,130.00", "Overhead | 113.00", "Profit | 113.00"]})
    assert lone["ok"] is False and "no line item total before it" in lone["note"]  # nothing to show what it adds


def test_no_o_and_p_row_no_base_row_or_two_coverages_give_no_base():
    assert base_of({2: ["Summary for Dwelling", "Line Item Total | 1,100.00", "Material Sales Tax | 30.00",
                        "Replacement Cost Value | $1,130.00"]}) is None  # no O&P printed
    assert base_of({2: ["Summary", "Overhead | 113.00", "Profit | 113.00", "Line Item Total | 1,130.00"]}) is None
    assert base_of({2: ["Line Item Total | 1,100.00", "Overhead | 113.00"]}) is None  # no summary block
    two = {2: CLM_90013[36], 3: ["Summary for Other Structures", "Line Item Total | 900.00", "Overhead | 90.00",
                                 "Profit | 90.00"]}
    assert base_of(two) is None  # which coverage's base applies is for a person


# ---------------------------------------------------------------- EST.L08
def test_clm_90013_passes_on_its_printed_subtotal_and_shows_its_steps():
    h = header("7608.14", "7608.14", "74684.58", base_of(CLM_90013))
    r = run([L(1, "x")], header=h)[8]
    assert r["outcome"] == "pass" and r["value"] == "20.0" and not r["hits"]
    assert "“Subtotal”" in r["reason"] and "Material Sales Tax $1,393.83" in r["reason"]
    assert "20.4% of the line items alone" in r["reason"]
    d = r["data"]
    assert d["base"] == "76078.41" and d["line_item_total"] == "74684.58" and d["pct_of_line_items"] == "20.4"
    assert d["overhead_pct"] == d["profit_pct"] == "10.0" and d["op_base_version"] == "op-base-v1"
    assert [(s["label"], s["value"], s["op"]) for s in d["steps"]] == [
        ("Overhead", "7608.14", None), ("Profit", "7608.14", "+"), ("O&P", "15216.28", "="),
        ("Line item total", "74684.58", None), ("Material Sales Tax", "1393.83", "+"), ("Subtotal", "76078.41", "="),
        ("O&P ÷ Subtotal × 100", "20.0", "=")]
    assert d["steps"][-1]["result"] and d["steps"][-1]["unit"] == "%"


def test_without_a_printed_base_the_line_item_total_is_used_as_before():
    r = run([L(1, "x")], header=header("7608.14", "7608.14", "74684.58"))[8]
    assert r["outcome"] == "flag" and r["hits"][0]["title"] == "O&P is 20.4% of the line items"  # SUMMARY_BLOCK off
    assert "on $74,684.58 of line items" in r["hits"][0]["detail"] and r["hits"][0]["data"]["base"] == "74684.58"
    assert "op_base_version" not in r["hits"][0]["data"] and r["hits"][0]["data"]["steps"][-1]["value"] == "20.4"
    j = run([L(1, "x")], header=header("25431.90", "25431.90", "254319.29", base_of(CLM_90017)))[8]
    assert j["outcome"] == "pass" and j["reason"] == "O&P is 20.0%, within the legacy 20% baseline"  # CLM-90017 as before
    assert j["data"]["base"] == "254319.29" and j["data"]["op_base_version"] == "op-base-v1"
    assert run([L(1, "x", op=None)], header={"op_base": base_of(CLM_90013)})[8]["outcome"] == "unable"  # never a guess


def test_o_and_p_above_the_baseline_on_the_subtotal_still_flags():
    r = run([L(1, "x")], header=header("150.00", "150.00", "1100.00", base_of({2: ESTIMATE[2]})))[8]
    h = r["hits"][0]
    assert r["outcome"] == "flag" and h["value"] == "26.5" and h["title"] == "O&P is 26.5% of the subtotal"
    assert "on the $1,130.00 “Subtotal” it is printed on (line items $1,100.00 + Material Sales Tax $30.00)" in h["detail"]
    assert "not a universal legal maximum" in h["detail"] and h["data"]["pct_of_line_items"] == "27.3"
    assert ["p2:L4"] in [x["lines"] for x in h["refs"]]  # the printed subtotal is cited


def test_a_line_item_total_a_person_changed_keeps_the_line_item_base():
    r = est.op_percent(header("113.00", "113.00", "1000.00", base_of({2: ESTIMATE[2]})), [])
    assert r["inputs"]["base"] == "1000.00" and r["pct"] == D("22.6") and r.get("base_label") is None
    assert "not the 1100.00 the summary prints" in r["inputs"]["base_note"]


# ---------------------------------------------------------------- the switch, on a stored estimate
@pytest.fixture()
def op_claim(client):  # noqa: F811
    login(client, "sam")
    cid = f"CLM-OB{new_id('X')[-4:]}"
    assert client.post("/api/claims", json={"id": cid, "insured_name": "O&P Co", "loss_date": "2026-06-03"}).status_code == 200
    with SessionLocal() as db:
        e = _doc(db, cid, "estimate", "estimate.pdf")
        e.page_count = 3
        db.flush()
        _add_pages(db, e, ESTIMATE)
        for key, value, line in (("line_item_total", "1100.00", "p2:L2"), ("overhead", "113.00", "p2:L5"),
                                 ("profit", "113.00", "p2:L6"), ("rcv", "1356.00", "p2:L7")):
            _out(db, e, "estimate", key, value, 2, line)
        for n, (desc, total, line) in enumerate([("Drywall - hung, taped, ready for paint", "744.00", "p1:L3"),
                                                 ("Paint the walls - two coats", "492.00", "p1:L4"),
                                                 ("Clean the walls - light", "120.00", "p1:L7")], 1):
            _row(db, e, "estimate", n, {"code": str(n), "description": desc, "total": total}, 1, line)
        db.commit()
    return cid


def l08(db, cid) -> tuple[list[Finding], RuleCheck | None]:
    fs = db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code == "EST.L08")).all()
    ck = db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid, RuleCheck.check_id.startswith("EST.L08"))).first()
    return fs, ck


def test_summary_switch_resolves_the_tax_base_flag_on_the_next_run(op_claim, monkeypatch):
    cid = op_claim
    with SessionLocal() as db:
        claim = db.get(Claim, cid)
        monkeypatch.setenv("SUMMARY_BLOCK", "off")
        assert est.header_values(est.current_version(db, claim), db)["op_base"] is None
        run_all(db, cid)
        db.commit()
        fs, ck = l08(db, cid)
        assert [f.status for f in fs] == ["open"] and fs[0].title == "O&P is 20.5% of the line items"  # 226 / 1,100
        monkeypatch.setenv("SUMMARY_BLOCK", "on")
        run_all(db, cid)
        db.commit()
        fs, ck = l08(db, cid)
        assert [f.status for f in fs] == ["resolved"] and fs[0].disposition["reason"] == "Condition no longer present"
        assert ck.check_id == "EST.L08" and ck.outcome == "pass" and ck.value == "20.0"  # 226 / 1,130
        assert ck.data["config_version"] == est.CONFIG_VERSION and ck.data["op_base_version"] == "op-base-v1"
        assert ck.data["base"] == "1130.00" and ck.data["steps"][-1]["value"] == "20.0"
