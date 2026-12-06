"""terms-v1 (6 Dec 2026): the documents' own wording, understood.

summary-v1 (SUMMARY_BLOCK): an estimate's summary fields come from its summary block. On CLM-90017 the reader took the
line item total, tax and O&P from a room's "Totals:" row (11,396.41 three times); a value citing a room's or area's
totals row or a recap share row is re-read from the summary, or left for a person, never kept as the estimate's figure.

payapp-v1 (PAY_APPS): an AIA G702/G703 pay application bills by trade category; each category line is matched to the
estimate's "Recap by Category", O&P and tax to its summary, and lines that net to zero are a billing correction. On
CLM-90017 that took 12 "not in the estimate" flags ($127,920.20) to 0.
"""
from __future__ import annotations

from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from app.db import SessionLocal, new_id
from app.models import AIOutput, Claim, Page
from app.services import facts
from app.modules.payments import estsummary, payapp, terms
from app.services.rules import financial as fin
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc


def ln(page: int, i: int, text: str) -> dict:
    return {"id": f"p{page}:L{i}", "text": text, "page": page, "bbox": [0.05, 0.02 * i, 0.95, 0.02 * i + 0.015]}


def pages(spec: dict[int, list[str]]) -> list[dict]:
    return [{"number": n, "lines": [ln(n, i, t) for i, t in enumerate(texts, 1)]} for n, texts in spec.items()]


# a small estimate shaped like CLM-90017's: rooms with "Totals:" rows, the estimate-wide row, a summary, the recaps
ESTIMATE = {
    1: ["Kitchen", "DESCRIPTION | QTY | REMOVE | REPLACE | TAX | O&P | TOTAL",
        "1. Drywall - hung, taped, ready for paint | 200.00 SF | 0.00 | 3.00 | 20.00 | 124.00 | 744.00",
        "2. Paint the walls - two coats | 400.00 SF | 0.00 | 1.00 | 10.00 | 82.00 | 492.00",
        "Totals: Kitchen | 30.00 | 206.00 | 1,236.00",
        "Hallway", "3. Clean the walls - light | 250.00 SF | 0.00 | 0.40 | 0.00 | 20.00 | 120.00",
        "Totals: Hallway | 0.00 | 20.00 | 120.00",
        "Total: Main Level | 30.00 | 226.00 | 1,356.00",
        "Line Item Totals: TEST-01 | 30.00 | 226.00 | 1,356.00"],
    2: ["Summary for Dwelling", "Line Item Total | 1,100.00", "Material Sales Tax | 30.00", "Subtotal | 1,130.00",
        "Overhead | 113.00", "Profit | 113.00", "Replacement Cost Value | $1,356.00", "Net Claim | $1,356.00"],
    3: ["Recap by Room", "Kitchen | 1,000.00 | 90.91%", "Hallway | 100.00 | 9.09%", "Subtotal of Areas | 1,100.00 | 100.00%",
        "Recap by Category", "O&P Items | Total | %", "CLEANING | 100.00 | 7.37%", "DRYWALL | 600.00 | 44.25%",
        "PAINTING | 400.00 | 29.50%", "O&P Items Subtotal | 1,100.00 | 81.12%", "Material Sales Tax | 30.00 | 2.21%",
        "Overhead | 113.00 | 8.33%", "Profit | 113.00 | 8.33%", "Total | 1,356.00 | 100.00%"],
}
G703_HEAD = ("Item | Description of Work | Scheduled Value | From Previous | This Period | Presently Stored | "
             "Completed To Date | % | Balance To Finish | Retainage")
PAY_APP = {
    1: ["APPLICATION AND CERTIFICATE FOR PAYMENT", "1. Original Contract Sum | $1,356.00",
        "2. Net Change By Change Order | $0.00", "3. Contract Sum To Date | $1,356.00",
        "4. Total Completed and Stored To Date | $1,416.00", "Total Retainage | $141.60",
        "6. Total Earned Less Retainage | $1,274.40", "7. Less Previous Certificates For Payments | $0.00",
        "8. Current Payment Due | $1,274.40", "9. Balance To Finish | $81.60"],
    2: ["CONTINUATION SHEET", G703_HEAD,
        "1 PAY APP ADJUSTMENT | 500.00 | 500.00 | 0.00 | 0.00 | 500.00 | 100.00% | 0.00 | 50.00",
        "2 PAY APP ADJUSTMENT | 250.00 | 250.00 | 0.00 | 0.00 | 250.00 | 100.00% | 0.00 | 25.00",
        "3 PAY APP ADJUSTMENT | -750.00 | -750.00 | 0.00 | 0.00 | -750.00 | 100.00% | 0.00 | -75.00",
        "4 | DRYWALL | 600.00 | 0.00 | 600.00 | 0.00 | 600.00 | 100.00% | 0.00 | 60.00",
        "5 | Painting | 400.00 | 200.00 | 200.00 | 0.00 | 400.00 | 100.00% | 0.00 | 40.00",
        "6 | CLEANING | 160.00 | 0.00 | 160.00 | 0.00 | 160.00 | 100.00% | 0.00 | 16.00",
        "7 | Overhead | 113.00 | 0.00 | 113.00 | 0.00 | 113.00 | 100.00% | 0.00 | 11.30",
        "8 | Profit | 113.00 | 0.00 | 113.00 | 0.00 | 113.00 | 100.00% | 0.00 | 11.30",
        "9 | Sales Tax | 30.00 | 0.00 | 30.00 | 0.00 | 30.00 | 100.00% | 0.00 | 3.00",
        "Grand Totals | 1,416.00 | 200.00 | 1,216.00 | 0.00 | 1,416.00 | 0.00 | 141.60"],
}
# the reader's stored invoice lines: (row, description, amount, cited page line)
CHARGES = [(1, "PAY APP ADJUSTMENT", "500.00", "p2:L3"), (2, "PAY APP ADJUSTMENT", "250.00", "p2:L4"),
           (3, "PAY APP ADJUSTMENT", "-750.00", "p2:L5"), (4, "DRYWALL", "600.00", "p2:L6"),
           (5, "Painting", "200.00", "p2:L7"), (6, "CLEANING", "160.00", "p2:L8")]


def field(value, page, *ids, **kw) -> dict:
    return {"value": value, "refs": [{"page": page, "lines": list(ids)}], "check": {"status": "verified"},
            "needs_review": False, "review_status": None, **kw}


def text_of(ps) -> dict:
    return {l["id"]: l["text"] for p in ps for l in p["lines"]}


# ---------------------------------------------------------------- the glossary
@pytest.mark.parametrize("label,key", [
    ("Line Item Total", "line_item_total"), ("Total Line Items", "line_item_total"), ("Material Sales Tax", "sales_tax"),
    ("Total Tax(Rep-Maint)", "sales_tax"), ("Overhead & Profit", "overhead_profit"),
    ("Overhead (10%) and profit (10%) on sections B, C, F", "overhead_profit"), ("Replacement Cost Value", "rcv"),
    ("Total RCV", "rcv"), ("Less Depreciation (recoverable)", "rec_depreciation"),
    ("Non-Recoverable Depreciation", "nonrec_depreciation"), ("Less: Depreciation", "depreciation"),
    ("Actual Cash Value Total", "acv"), ("Less Deductible", "deductible"), ("Net Claim Payable", "net_claim"),
    ("Net Claim if Depreciation is Recovered", "net_claim_recovered"),
    ("Total", None), ("O&P Items Subtotal", None), ("Grand Total", None), ("Kitchen", None)])
def test_summary_labels_are_named(label, key):
    assert terms.summary_key(label) == key


def test_amounts_are_money_cells_only():
    assert terms.to_amount("$325,401.48") == D("325401.48")
    assert terms.to_amount("(15,270.00)") == D("-15270.00") and terms.to_amount("<1,234.56>") == D("-1234.56")
    assert terms.to_amount("$-4,354.02") == D("-4354.02")
    assert terms.to_amount("100.00%") is None and terms.to_amount("Tile 12.50 sq") is None
    assert terms.amounts("PAINTING | 89,026.28 | 27.36%") == [D("89026.28")]  # the share is not an amount


def test_rows_that_never_hold_the_estimates_summary():
    assert terms.part_row("Totals: Bridal Shop Floor | 11,396.41 | 28,670.12 | 183,417.27") == "part_total"
    assert terms.part_row("Total: 2nd Floor") == "part_total"
    assert terms.part_row("Area Subtotal: 1st Floor | 2,880.80 | 100.00%") == "part_total"
    assert terms.part_row("PAINTING | 89,026.28 | 27.36%") == "recap_share"
    assert terms.part_row("Line Item Totals: FREEHOLD | 20,218.39 | 50,863.80 | 325,401.48") is None  # estimate-wide
    assert terms.part_row("1. Drywall - hung | 200.00 SF | 3.00 | 744.00") is None
    assert terms.part_row("Line Item Total | 254,319.29") is None


def test_categories_match_through_case_and_cut_names():
    assert terms.same_category("Painting", "PAINTING")
    assert terms.same_category("HAZARDOUS MATERIAL REMEDIATI", "HAZARDOUS MATERIAL REMEDIATION")
    assert not terms.same_category("DRYWALL", "PAINTING")


# ---------------------------------------------------------------- summary-v1
def test_a_value_from_a_rooms_totals_row_is_read_from_the_summary():
    ps = pages(ESTIMATE)
    s = estsummary.read_summary(ps)
    f = field("30.00", 1, "p1:L5")  # the Kitchen's TAX column, as on CLM-90017
    new = estsummary.decide("line_item_total", f, text_of(ps), s, "DOC-E")
    assert new["value"] == "1100.00" and new["check"]["status"] == "relocated"
    assert new["refs"] == [{"page": 2, "lines": ["p2:L2"], "document_id": "DOC-E", "bbox": ps[1]["lines"][1]["bbox"]}]
    pick = new["summary_pick"]
    assert pick["read"] == "30.00" and pick["rejected"] == "part_total" and pick["outcome"] == "summary"
    assert pick["read_refs"] == f["refs"]  # what the reader cited stays on record
    assert f["value"] == "30.00"  # the input is not changed


def test_op_printed_as_overhead_and_profit_is_added_up():
    ps = pages(ESTIMATE)
    new = estsummary.decide("overhead_profit", field("1236.00", 1, "p1:L5"), text_of(ps), estsummary.read_summary(ps), "D")
    assert new["value"] == "226.00" and new["check"]["status"] == "computed"
    assert [r["lines"] for r in new["refs"]] == [["p2:L5"], ["p2:L6"]]


def test_a_value_the_summary_does_not_print_is_left_for_a_person():
    ps = pages(ESTIMATE)
    new = estsummary.decide("depreciation", field("206.00", 1, "p1:L5"), text_of(ps), estsummary.read_summary(ps), "D")
    assert new["value"] is None and new["needs_review"] is True and new["check"]["status"] == "missing"
    assert new["summary_pick"]["outcome"] == "not_printed"


def test_values_read_from_the_summary_a_line_or_the_estimate_wide_row_are_kept():
    ps = pages(ESTIMATE)
    s, t = estsummary.read_summary(ps), text_of(ps)
    assert estsummary.decide("rcv", field("1356.00", 2, "p2:L7"), t, s, "D") is None
    assert estsummary.decide("rcv", field("1356.00", 1, "p1:L10"), t, s, "D") is None  # "Line Item Totals:"
    assert estsummary.decide("sales_tax", field("20.00", 1, "p1:L3"), t, s, "D") is None  # a line item: not this rule's
    assert estsummary.decide("rcv", field("1356.00", 3, "p3:L14"), t, s, "D") is None  # recap total = the summary's
    corrected = field("30.00", 1, "p1:L5", corrected_value="1100.00", review_status="corrected")
    assert estsummary.decide("line_item_total", corrected, t, s, "D") is None  # a person decided


def test_two_coverages_printing_different_values_go_to_a_person():
    spec = dict(ESTIMATE)
    spec[2] = ESTIMATE[2] + ["Summary for Other Structures", "Line Item Total | 500.00", "Replacement Cost Value | $610.00"]
    ps = pages(spec)
    new = estsummary.decide("rcv", field("1236.00", 1, "p1:L5"), text_of(ps), estsummary.read_summary(ps), "D")
    assert new["value"] is None and new["check"]["status"] == "conflict" and new["summary_pick"]["outcome"] == "ambiguous"


def test_no_summary_block_keeps_the_value_and_marks_it():
    spec = {1: ESTIMATE[1]}
    ps = pages(spec)
    new = estsummary.decide("rcv", field("1236.00", 1, "p1:L5"), text_of(ps), estsummary.read_summary(ps), "D")
    assert new["value"] == "1236.00" and new["needs_review"] is True and new["check"]["status"] == "conflict"


def test_depreciation_printed_as_one_part_is_taken_when_rcv_less_it_is_the_acv():
    spec = {1: ESTIMATE[1], 2: ["Summary for Dwelling", "Line Item Total | 1,100.00", "Replacement Cost Value | $1,356.00",
                                 "Less Depreciation (recoverable) | (56.00)", "Actual Cash Value | $1,300.00",
                                 "Net Claim | $1,300.00"]}
    ps = pages(spec)
    s, t = estsummary.read_summary(ps), text_of(ps)
    new = estsummary.decide("depreciation", field("206.00", 1, "p1:L5"), t, s, "D")
    assert new["value"] == "56.00" and new["check"]["status"] == "relocated"
    spec[2][4] = "Actual Cash Value | $1,250.00"  # does not add up: a person decides
    ps = pages(spec)
    new = estsummary.decide("depreciation", field("206.00", 1, "p1:L5"), text_of(ps), estsummary.read_summary(ps), "D")
    assert new["value"] is None


# ---------------------------------------------------------------- payapp-v1
def test_continuation_sheet_rows_are_read_with_item_and_description_in_one_or_two_cells():
    a = payapp.parse_g703("4 ACOUSTICAL TREATMENTS | 3,717.12 | 0.00 | 3,717.12 | 0.00 | 3,717.12 | 100.00% | 0.00")
    b = payapp.parse_g703("4 | ACOUSTICAL TREATMENTS | 3,717.12 | 0.00 | 3,717.12 | 0.00 | 3,717.12 | 100.00% | 0.00")
    assert a == b and a[0] == 4 and a[1] == "ACOUSTICAL TREATMENTS" and a[3] is True
    assert a[2]["completed"] == D("3717.12") and a[2]["pct"] == "100.00%"
    bad = payapp.parse_g703("5 | DRYWALL | 600.00 | 0.00 | 600.00 | 0.00 | 650.00 | 100.00% | 0.00")
    assert bad[3] is False  # its columns do not add up: the reader's own amount is used instead


def test_a_pay_application_is_told_from_a_plain_invoice():
    pa = payapp.read(pages(PAY_APP))
    assert pa is not None and len(pa.rows) == 9 and pa.grand.completed == D("1416.00")
    assert pa.g702["original_contract_sum"].value == D("1356.00")
    assert payapp.read(pages({1: ["INVOICE", "1 | Water extraction | 650.00", "Total Due | 650.00"]})) is None


def test_a_grand_total_with_numbers_run_together_is_not_read():
    spec = {1: PAY_APP[1], 2: PAY_APP[2][:-1] + ["Grand Totals | 1,416.00200.00 | 1,216.00 | 0.00 | 1,416.00 | 0.00 | 141.60"]}
    assert payapp.read(pages(spec)).grand is None


def test_lines_that_net_to_zero_are_a_correction():
    amt = lambda *xs: [{"total": D(x)} for x in xs]  # noqa: E731
    assert payapp.corrections(amt("284367.27", "18839.33", "-303206.60", "100.00")) == [[0, 1, 2]]  # CLM-90017
    assert payapp.corrections(amt("3200.00", "50.00", "60.00", "70.00", "80.00", "90.00", "-3200.00")) == [[0, 6]]
    assert payapp.corrections(amt("2450.00", "1180.00", "-150.00")) == []  # a discount is not a correction


def _inv(column="completed"):
    rows = {r: l for r, _, _, l in CHARGES}
    lines = [{"row": r, "description": d, "total": D(a), "refs": [{"page": 2, "lines": [rows[r]]}]} for r, d, a, _ in CHARGES]
    if column == "this_period":  # the reader took THIS PERIOD: the reversal rows bill 0.00 this period
        lines[0]["total"] = lines[1]["total"] = lines[2]["total"] = D("0.00")
    return {"document": SimpleNamespace(id="DOC-I"), "lines": lines, "page_rows": pages(PAY_APP)}


@pytest.mark.parametrize("column", ["completed", "this_period"])
def test_a_pay_application_is_checked_against_the_recap_and_summary(column):
    r = payapp.review(_inv(column), pages(ESTIMATE), "DOC-E")
    dec = r["lines"]
    assert [g["rows"] for g in r["corrections"]] == [[1, 2, 3]] and r["corrections"][0]["net"] == "0.00"
    assert all(dec[i]["status"] == "correction" for i in (1, 2, 3))
    assert (dec[4]["status"], dec[4]["category"], dec[4]["how"]) == ("match", "DRYWALL", "category")
    assert (dec[5]["status"], dec[5]["category"], dec[5]["billed"]) == ("match", "PAINTING", "400.00")  # to date
    assert (dec[6]["status"], dec[6]["allowed"], dec[6]["difference"]) == ("over", "100.00", "60.00")
    card = r["pay_app"]
    assert card["recap_page"] == 3 and card["matched"] == 2 and card["over"] == 1 and card["unmatched"] == []
    assert {s["key"]: s["status"] for s in card["summary_lines"]} == {"overhead": "match", "profit": "match",
                                                                       "sales_tax": "match"}
    assert all(c["ok"] for c in card["g702_checks"]) and len(card["g702_checks"]) == 5
    assert card["contract_vs_rcv"]["ok"] is True


def test_a_category_billed_under_another_name_matches_by_its_amount_alone():
    inv = _inv()
    inv["lines"][3]["description"] = "WALLBOARD"
    inv["page_rows"] = pages({1: PAY_APP[1], 2: [t.replace("DRYWALL", "WALLBOARD") for t in PAY_APP[2]]})
    d = payapp.review(inv, pages(ESTIMATE), "DOC-E")["lines"][4]
    assert (d["status"], d["category"], d["how"]) == ("match", "DRYWALL", "category_amount")


# ---------------------------------------------------------------- the switches, on stored outputs
def _add_pages(db, d, spec):
    for n, texts in spec.items():
        db.add(Page(document_id=d.id, number=n, width=1650, height=1275, image_path="x", source="text",
                    lines=[ln(n, i, t) for i, t in enumerate(texts, 1)]))


def _out(db, d, stage, key, value, page, line, kind="money"):
    o = AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key=stage, document_id=d.id, output_type="extraction",
                 key=key, content={"value": value, "kind": kind, "check": {"status": "verified"}}, confidence=0.98,
                 source_refs=[{"page": page, "lines": [line]}], model_metadata={"model": "test"})
    db.add(o)
    return o


def _row(db, d, stage, n, cells, page, line):
    db.add(AIOutput(id=new_id("OUT"), claim_id=d.claim_id, stage_key=stage, document_id=d.id, output_type="line_item",
                    key=f"line_items[{n}]", content={"table": "line_items", "row": n, "method": "model",
                                                     "cells": {k: {"value": v} for k, v in cells.items()}},
                    confidence=0.9, source_refs=[{"page": page, "lines": [line]}], model_metadata={"model": "test"}))


@pytest.fixture()
def pay_claim(client):  # noqa: F811
    login(client, "sam")
    cid = f"CLM-T1{new_id('X')[-4:]}"
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Terms Co", "loss_date": "2026-06-03"}).status_code == 200
    with SessionLocal() as db:
        e = _doc(db, cid, "estimate", "estimate.pdf")
        e.page_count = 3
        i = _doc(db, cid, "invoice", "pay_app.pdf")
        i.page_count = 2
        db.flush()
        _add_pages(db, e, ESTIMATE)
        _add_pages(db, i, PAY_APP)
        lit = _out(db, e, "estimate", "line_item_total", "30.00", 1, "p1:L5")  # read from the Kitchen's totals row
        _out(db, e, "estimate", "rcv", "1356.00", 2, "p2:L7")
        for n, (desc, total, line) in enumerate([("Drywall - hung, taped, ready for paint", "744.00", "p1:L3"),
                                                 ("Paint the walls - two coats", "492.00", "p1:L4"),
                                                 ("Clean the walls - light", "120.00", "p1:L7")], 1):
            _row(db, e, "estimate", n, {"code": str(n), "description": desc, "total": total}, 1, line)
        for r, desc, amount, line in CHARGES:
            _row(db, i, "invoice", r, {"code": str(r), "description": desc, "total": amount}, 2, line)
        db.commit()
        return cid, e.id, i.id, lit.id


def test_summary_switch_on_reads_the_summary_and_never_overwrites_the_stored_value(pay_claim, monkeypatch):
    cid, eid, _, oid = pay_claim
    with SessionLocal() as db:
        d = facts.docs_of(db, cid, "estimate")[0]
        monkeypatch.setenv("SUMMARY_BLOCK", "off")
        assert facts.doc_fields(db, d)["line_item_total"]["value"] == "30.00"
        monkeypatch.setenv("SUMMARY_BLOCK", "on")
        f = facts.doc_fields(db, d)["line_item_total"]
        assert f["value"] == "1100.00" and f["check"]["status"] == "relocated" and f["refs"][0]["page"] == 2
        assert facts.fields(db, cid, "estimate")["line_item_total"]["value"] == "1100.00"
        assert db.get(AIOutput, oid).content["value"] == "30.00"  # the machine's reading is kept as stored


def test_pay_app_switch_takes_category_lines_off_the_not_in_estimate_list(pay_claim, monkeypatch, client):  # noqa: F811
    cid, _, iid, _ = pay_claim
    with SessionLocal() as db:
        claim = db.get(Claim, cid)
        monkeypatch.setenv("PAY_APPS", "off")
        off = fin.build(db, claim)
        assert not off.get("pay_apps") and "correction" not in {r["status"] for r in off["reconciliation"]}
        monkeypatch.setenv("PAY_APPS", "on")
        on = fin.build(db, claim)
    status = {r["line"]["row"]: r["status"] for r in on["reconciliation"] if r["line"].get("row")}
    assert [status[i] for i in (1, 2, 3)] == ["correction"] * 3
    assert status[4] == status[5] == "match" and status[6] == "variance"
    assert [f["category"] for f in on["flags"]] == ["price"] and "CLEANING" in on["flags"][0]["title"]
    assert on["out_of_scope"] == {}
    v = client.get(f"/api/claims/{cid}/financials").json()
    inv = next(x for x in v["invoices"] if x["document_id"] == iid)
    assert inv["pay_app"]["matched"] == 2 and inv["corrections"][0]["rows"] == [1, 2, 3]
