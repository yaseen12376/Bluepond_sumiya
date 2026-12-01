"""lines-v1 (30 Nov 2026): which rows of an estimate or invoice are line items (services/linekinds.py), the proof that the
lines add up to a printed total and the estimate by area and room as its own pages print it (rules/estimate.py tie_out
and breakdown), which the estimate page leads with.

On the real Xactimate estimates the reader's rows added up to 2.6 to 3.9 times the printed total: recap rows, room and
area totals, measurements, sketch labels and summary lines were counted as lines. These rules keep them off the lists by
the rows' own cells and printed text, never by a model, and keep every stored reading as it was."""
from __future__ import annotations

from decimal import Decimal as D

from app.db import SessionLocal, new_id
from app.models import AIOutput, Page
from app.services import facts
from app.services import linekinds as lk
from app.services.rules import estimate as est
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _field


# ---------------------------------------------------------------- what a row is
def test_numbered_rows_are_lines_unless_every_amount_is_zero():
    assert lk.row_kind({"code": "12", "description": "R&R Drywall", "qty": "10", "total": "21.50"}, "") == "line"
    assert lk.row_kind({"code": None, "description": "320. Texture drywall", "total": "88.00"}, "") == "line"
    assert lk.row_kind({"code": {"value": "7", "conf": 0.9}, "description": {"value": "Mask"}, "total": {"value": "5.00"}},
                       "") == "line"  # cells as the reader stores them
    assert lk.row_kind({"code": "13", "description": "Detach & reset", "qty": "1", "unit_price": "0.00", "total": "0.00"},
                       "") == "zero"  # "if it's $0 don't show it"
    # a numbered row, or one with its own line code, whose amount was not read is a line the reading missed: it stays
    assert lk.row_kind({"code": "14", "description": "Mask and prep"}, "") == "line"
    assert lk.row_kind({"code": "B1", "description": "Remove and replace baseboard", "qty": "445", "unit": "LF"}, "") == "line"


def test_the_estimate_s_own_summary_and_context_rows_are_not_lines():
    # a room's subtotal and its share of the estimate (the recap)
    assert lk.row_kind({"description": "Bathroom", "total": "1,234.56"}, "Bathroom 1,234.56 1.02%") == "recap"
    assert lk.row_kind({"description": "Totals: Kitchen", "total": "281.68"}, "Totals: Kitchen 0.37 281.68") == "total"
    assert lk.row_kind({"description": "Total: Unit 12", "total": "3,811.67"}, "") == "total"
    assert lk.row_kind({"description": "Overhead & Profit", "total": "500.00"}, "") == "summary"
    assert lk.row_kind({"description": "Replacement Cost Value", "total": "9,500.00"}, "") == "summary"
    assert lk.row_kind({"description": "Walls", "qty": "526.10", "unit": "SF"}, "526.10 SF Walls") == "measure"
    assert lk.row_kind({"description": "Missing Wall 3' 10\" X 8' Opens into Kitchen"}, "") == "measure"
    assert lk.row_kind({"description": "Content manipulation", "total": "0.00"}, "") == "zero"
    assert lk.row_kind({"description": "Tub/Shower"}, "") == "blank"
    assert lk.row_kind({"total": "12.00"}, "") == "fragment"
    # an ordinary charge without a line number is a line until the document rule says otherwise
    assert lk.row_kind({"description": "Exterior signage replacement", "qty": "1", "total": "2000.00"}, "") == "line"


def test_a_sketch_label_is_set_aside_but_an_amount_is_a_line_wherever_it_is_printed():
    assert lk.row_kind({"description": "Tub/Shower"}, "Tub/Shower", sketch=True) == "sketch"
    assert lk.row_kind({"description": "Tub/Shower", "total": "40.00"}, "Tub/Shower 40.00", sketch=True) == "line"


def _n(no: int, total: str) -> dict:
    return {"code": str(no), "description": f"Line {no}", "qty": "1", "unit": "EA", "unit_price": total, "total": total}


NUMBERED = [_n(1, "100.00"), _n(2, "50.00"), _n(3, "25.50"), _n(4, "10.00"), _n(5, "14.50")]  # 200.00


def test_rows_without_a_number_are_extra_when_the_numbered_lines_add_up_to_the_printed_total():
    stray = {"description": "Kitchen", "total": "200.00"}  # a room's subtotal read as a row of its own
    rows = [(c, "", False) for c in NUMBERED + [stray]]
    assert lk.classify(rows, [D("200.00")]) == ["line"] * 5 + ["extra"]
    assert lk.classify(rows, [D("200.40")])[-1] == "extra"  # within $1
    assert lk.classify(rows, [D("260.00")])[-1] == "line"  # the total does not prove the numbered lines are all of it
    assert lk.classify(rows, [])[-1] == "line"
    # an estimate without line numbers keeps every priced row
    coded = [({"code": f"B{i}", "description": "Paint", "total": "10.00"}, "", False) for i in range(5)]
    assert lk.classify(coded + [(stray, "", False)], [D("50.00")]) == ["line"] * 6


def test_two_totals_agree_within_a_dollar_or_half_a_percent():
    assert lk.close(D("100.40"), D("100.00")) and not lk.close(D("101.50"), D("100.00"))
    assert lk.close(D("10040.00"), D("10000.00")) and not lk.close(D("10060.00"), D("10000.00"))


# ---------------------------------------------------------------- the proof the estimate page leads with
def _v(totals: list[str], **fields: str) -> dict:
    return {"lines": [{"total": D(t), "excluded": False} for t in totals],
            "fields": {k: {"value": v, "refs": [{"document_id": "D", "page": 9, "lines": [f"p9:{k}"]}]}
                       for k, v in fields.items()}}


def test_the_proof_names_the_nearest_printed_total_the_lines_add_up_to():
    p = est.tie_out(_v(["100.00", "60.50"], line_item_total="150.00", sales_tax="10.00", rcv="160.50"))
    # 160.50 agrees with the line item total plus tax (160.00, within $1) and with the RCV: the RCV is the nearer
    assert p["ok"] is True and p["basis"] == "the RCV" and p["printed"] == "160.50" and p["difference"] == "0.00"
    assert p["lines"] == 2 and p["sum"] == "160.50" and p["share"] == 100.0 and p["refs"][0]["lines"] == ["p9:rcv"]


def test_a_failed_proof_says_by_how_much_and_set_aside_lines_are_not_added_up():
    v = _v(["100.00", "100.00"], rcv="260.00")
    v["lines"].append({"total": D("60.00"), "excluded": True})  # set aside by a person
    p = est.tie_out(v)
    assert p["ok"] is False and p["basis"] == "the RCV" and p["sum"] == "200.00" and p["difference"] == "-60.00"
    assert p["share"] == 76.9 and p["lines"] == 2


def test_no_proof_without_lines_and_nothing_to_check_without_a_printed_total():
    assert est.tie_out(_v([])) is None
    p = est.tie_out(_v(["10.00"]))
    assert p["ok"] is None and p["basis"] is None and p["printed"] is None and p["sum"] == "10.00"


# ---------------------------------------------------------------- the breakdown by area and room
def _ln(oid: str, total: str, line_id: str, desc: str, room: str | None = None) -> dict:
    page = int(line_id[1:line_id.index(":")])
    return {"output_id": oid, "row": int(oid[1:]), "total": D(total), "refs": [{"page": page, "lines": [line_id]}],
            "description": desc, "room": room, "excluded": False}


PAGES = {1: [{"id": "p1:L1", "text": "1. Remove drywall 20.00"},
             {"id": "p1:L2", "text": "2. Paint walls 30.00"},
             {"id": "p1:L3", "text": "Totals: Kitchen 0.37 50.00"},
             {"id": "p1:L4", "text": "3. Replace carpet 99.00"},
             {"id": "p1:L5", "text": "Totals: Bedroom 99.00"},
             {"id": "p1:L6", "text": "Total: Unit 12 150.00"}],
         2: [{"id": "p2:L1", "text": "4. Regrout tile 40.00"},
             {"id": "p2:L2", "text": "Totals: Bath 45.00"},
             {"id": "p2:L3", "text": "Total: Unit 14 40.00"}]}
LINES = [_ln("o1", "20.00", "p1:L1", "Remove drywall"), _ln("o2", "30.00", "p1:L2", "Paint walls"),
         _ln("o3", "99.00", "p1:L4", "Replace carpet"), _ln("o4", "40.00", "p2:L1", "Regrout tile")]


def test_the_breakdown_follows_the_rooms_and_areas_the_estimate_prints():
    b = est.breakdown(None, {"lines": LINES, "document": None}, PAGES)
    assert b["basis"] == "printed"
    u12, u14 = b["areas"]
    assert u12["name"] == "Unit 12" and u12["total"] == "149.00"
    # an area total's columns vary by report: one that does not match proves nothing either way, the rooms carry it
    assert u12["ok"] is None and u12["printed"] is None
    assert [(r["name"], r["total"], r["printed"], r["ok"], r["lines"]) for r in u12["rooms"]] == [
        ("Kitchen", "50.00", "50.00", True, ["o1", "o2"]), ("Bedroom", "99.00", "99.00", True, ["o3"])]
    assert u12["rooms"][0]["ref"] == {"document_id": None, "page": 1, "lines": ["p1:L3"]}  # its printed totals line
    assert u14["name"] == "Unit 14" and u14["ok"] is True and u14["printed"] == "40.00"
    bath = u14["rooms"][0]
    assert bath["name"] == "Bath" and bath["ok"] is False and bath["printed"] == "45.00"  # the lines read 40.00
    assert bath["share"] == 21.2  # of the 189.00 the lines add up to


def test_without_printed_room_totals_the_room_cells_group_the_lines():
    lines = [_ln("o1", "20.00", "p1:L1", "Remove drywall", "Kitchen"), _ln("o2", "30.00", "p1:L2", "Paint walls", "Kitchen"),
             _ln("o3", "99.00", "p1:L4", "Replace carpet", "Bedroom")]
    pages = {1: [x for x in PAGES[1] if not x["text"].lower().startswith("total")]}
    b = est.breakdown(None, {"lines": lines, "document": None}, pages)
    assert b["basis"] == "room cells"
    assert sorted((r["name"], r["total"]) for r in b["areas"][0]["rooms"]) == [("Bedroom", "99.00"), ("Kitchen", "50.00")]
    assert est.breakdown(None, {"lines": lines, "document": None}, {}) is None  # nothing printed to group by


# ---------------------------------------------------------------- stored rows, the lists and the estimate page
PRINTED = [("p1:L1", "1. Remove drywall 10.00 SF 2.00 20.00"), ("p1:L2", "2. Paint walls 15.00 SF 2.00 30.00"),
           ("p1:L3", "Totals: Kitchen 50.00"), ("p1:L4", "3. Replace carpet 33.00 SF 3.00 99.00"),
           ("p1:L5", "4. Detach & reset 1.00 EA 0.00 0.00"), ("p1:L6", "Totals: Bedroom 99.00"),
           ("p1:L7", "Total: Unit 12 149.00"), ("p1:L8", "Kitchen 50.00 33.56%"), ("p1:L9", "526.10 SF Walls")]
ROWS = [  # (cells, the printed lines it cites, what lines-v1 makes of it)
    ({"code": "1", "description": "Remove drywall", "qty": "10.00", "unit": "SF", "unit_price": "2.00", "total": "20.00"},
     ["p1:L1"], "line"),
    ({"code": "2", "description": "Paint walls", "qty": "15.00", "unit": "SF", "unit_price": "2.00", "total": "30.00"},
     ["p1:L2"], "line"),
    ({"code": "3", "description": "Replace carpet", "qty": "33.00", "unit": "SF", "unit_price": "3.00", "total": "99.00"},
     ["p1:L4"], "line"),
    ({"code": "4", "description": "Detach & reset", "qty": "1.00", "unit": "EA", "unit_price": "0.00", "total": "0.00"},
     ["p1:L5"], "zero"),
    ({"description": "Kitchen", "total": "50.00"}, ["p1:L8"], "recap"),
    ({"description": "Totals: Kitchen", "total": "50.00"}, ["p1:L3"], "total"),
    ({"description": "Walls", "qty": "526.10", "unit": "SF"}, ["p1:L9"], "measure"),
    ({"description": "Overhead & Profit", "total": "14.90"}, [], "summary"),
]


def test_set_aside_rows_stay_stored_and_the_estimate_page_leads_with_the_proof(client):  # noqa: F811
    cid = "CLM-LN1"
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Lines Co", "loss_date": "2026-06-03"}).status_code == 200
    with SessionLocal() as db:
        d = _doc(db, cid, "estimate", "estimate.pdf")
        db.flush()
        db.add(Page(document_id=d.id, number=1, width=1650, height=1275, image_path="x", source="text",
                    lines=[{"id": i, "text": t, "page": 1, "bbox": [0.1, 0.05 * n, 0.9, 0.05 * n + 0.03]}
                           for n, (i, t) in enumerate(PRINTED, 1)]))
        for k, v in (("line_item_total", "149.00"), ("rcv", "163.90"), ("overhead_profit", "14.90")):
            _field(db, d, "estimate", k, v, "money")
        ids = []
        for n, (cells, cites, _) in enumerate(ROWS, 1):
            o = AIOutput(id=new_id("OUT"), claim_id=cid, stage_key="estimate", document_id=d.id, output_type="line_item",
                         key=f"line_items[{n}]", content={"table": "line_items", "row": n, "method": "model",
                                                          "cells": {k: {"value": v} for k, v in cells.items()}},
                         confidence=0.9, source_refs=[{"page": 1, "lines": cites}], model_metadata={"model": "test"})
            db.add(o)
            ids.append(o.id)
        db.commit()
        doc_id = d.id

    want = {}
    for (_, _, kind), oid in zip(ROWS, ids):
        want.setdefault(kind, []).append(oid)
    with SessionLocal() as db:
        assert [r["output_id"] for r in facts.rows(db, cid, "estimate")] == want["line"]
        assert facts.set_aside(db, cid, "estimate") == {doc_id: {k: len(v) for k, v in want.items() if k != "line"}}
        for oid in ids:  # nothing stored is changed or reviewed by the rule
            o = db.get(AIOutput, oid)
            assert o is not None and o.review_status == "unreviewed"

    d = client.get(f"/api/claims/{cid}/estimate-review").json()
    assert [x["output_id"] for x in d["lines"]] == want["line"]
    p = d["proof"]
    assert p["ok"] is True and p["lines"] == 3 and p["sum"] == "149.00" and p["basis"] == "the line item total"
    assert {x["kind"]: x["rows"] for x in d["set_aside"]} == {"zero": 1, "recap": 1, "total": 1, "measure": 1, "summary": 1}
    assert all(x["label"] == lk.LABEL[x["kind"]] for x in d["set_aside"])
    (area,) = d["breakdown"]["areas"]
    assert area["name"] == "Unit 12" and area["ok"] is True and area["printed"] == "149.00"
    assert [(r["name"], r["ok"]) for r in area["rooms"]] == [("Kitchen", True), ("Bedroom", True)]
    assert all("printed" in x and "needs_review" in x for x in d["lines"])  # the screen marks what it is unsure of
