"""leak-v1 (30 Nov 2026): every invoice flag carries its two sources side by side and how its amount is worked out, and
the invoices screen groups what needs a decision the way a reviewer decides: by kind of variance, the largest first, the
charges not in the estimate by the one finding per invoice that covers them. An amount the page does not print where its
line points is still counted as potential leakage, and marked as the model's reading. The sums are worked out on the
server: the browser never adds money."""
from __future__ import annotations

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AIOutput
from app.services.rules import financial as fin
from app.services.rules import run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build3 import build_claim

CID = "CLM-LK1"


@pytest.fixture(autouse=True, scope="module")
def _demo_claims():
    """The claim is built from the demo's ground truth, so the made-up demo price list checks it (settings.demo_claims)."""
    from app.config import settings

    old = settings.demo_claims
    settings.demo_claims = old | {CID}
    yield
    settings.demo_claims = old


# ---------------------------------------------------------------- names, marks and steps
def test_an_item_is_named_by_what_it_is_then_where_it_is():
    assert fin.item_name({"description": "320. Texture drywall", "code": None}) == "Texture drywall (line 320)"
    assert fin.item_name({"description": "Final  cleaning", "code": "F2"}) == "Final cleaning (F2)"
    assert fin.item_name({"description": "Final cleaning", "code": None}) == "Final cleaning"
    long = fin.item_name({"description": "Dehumidifier " * 10, "code": "7"})
    assert long.endswith("… (line 7)") and len(long) == fin.NAME_MAX + len(" (line 7)")
    assert fin.item_name({"description": None, "code": None, "row": 4}) == "Row 4"


def test_a_figure_is_printed_only_when_every_amount_it_comes_from_is():
    assert fin.printed_all(True, True) is True
    assert fin.printed_all(True, None) is None  # one was not checked
    assert fin.printed_all(None, False, True) is False  # one is the model's reading
    assert fin.printed_all() is None


def test_a_step_shows_a_quantity_with_its_unit_and_money_to_the_cent():
    assert fin.step("Billed", D("2400.00"), unit="SF", qty=True) == {
        "label": "Billed", "value": "2400", "unit": "SF", "qty": True, "op": None, "printed": None, "result": False}
    assert fin.step("Potential leakage", D("1200.5"), "=", result=True)["value"] == "1200.50"


def _e(row: int, desc: str, unit: str = "EA") -> dict:
    return {"output_id": f"o{row}", "document_id": "E", "row": row, "code": str(row), "description": desc, "unit": unit,
            "qty": D("1"), "unit_price": D("10.00"), "total": D("10.00"), "refs": [{"page": 1, "lines": [f"p1:L{row}"]}]}


def test_the_closest_estimate_lines_beside_a_charge_no_line_matches():
    charge = {"description": "Exterior signage replacement", "unit": "EA"}
    lines = [_e(1, "Interior painting - walls", "SF"), _e(2, "Signage - exterior, remove"),
             _e(3, "Exterior trim replacement", "LF"), _e(4, "Exterior signage", "LF"), _e(5, "Final cleaning", "SF")]
    near = fin.closest(charge, lines)
    # every word of line 4 is in the charge; 2 and 3 share two words each, and the same unit puts 2 first
    assert [x["row"] for x in near] == [4, 2, 3] and [x["score"] for x in near] == [1.0, 0.72, 0.67]
    assert near[0]["name"] == "Exterior signage (line 4)" and near[0]["total"] == "10.00" and near[0]["refs"]


# ---------------------------------------------------------------- the invoices screen
def _fin(client) -> dict:  # noqa: F811
    return client.get(f"/api/claims/{CID}/financials").json()


def _invoice_rows(db, f: dict, number: str) -> list[AIOutput]:
    doc = next(d for d in f["invoices"] if d["number"] == number)["document_id"]
    return list(db.scalars(select(AIOutput).where(AIOutput.document_id == doc, AIOutput.output_type == "line_item")))


def test_every_invoice_flag_carries_both_sources_and_steps_that_end_in_its_amount(client):  # noqa: F811
    build_claim(client, CID)
    flags = _fin(client)["flags"]
    assert {x["category"] for x in flags} == {"quantity", "price", "duplicate", "out_of_scope"}
    for x in flags:
        c = x["compare"]
        assert c["left"]["lines"] or c["left"]["values"], x["title"]
        assert c["right"]["lines"] or c["right"]["values"] or c["right"]["note"], x["title"]
        last = c["steps"][-1]
        assert last["result"] is True and last["value"] == x["amount"], x["title"]
        assert x["amount_printed"] is None, x["title"]  # the planted rows carry no cell checks: not checked
    q = next(x for x in flags if x["category"] == "quantity")
    assert [s["op"] for s in q["compare"]["steps"]] == [None, "−", "=", "×", "="]
    assert (q["compare"]["left"]["role"], q["compare"]["right"]["role"]) == ("Invoice", "Estimate")
    assert ": billed " in q["title"] and "the estimate allows" in q["title"]  # names the item, never a bare row
    oos = next(x for x in flags if x["category"] == "out_of_scope")
    assert oos["title"] == "Exterior signage replacement: not in the estimate"
    right = oos["compare"]["right"]
    assert right["lines"] == [] and right["note"].startswith("No line matches") and right["label"] == "Estimate v2"
    assert oos["compare"]["closest"] == []  # no estimate line shares a word with it: the note says so, nothing is shown
    dup = next(x for x in flags if x["category"] == "duplicate")
    assert (dup["compare"]["left"]["role"], dup["compare"]["right"]["role"]) == ("This invoice", "Earlier invoice")
    assert dup["compare"]["right"]["label"] == "Invoice INV-C-2210" and dup["compare"]["same"]
    assert dup["title"].endswith(": also billed on Invoice INV-C-2210")


def test_needs_you_groups_by_kind_largest_first_with_one_decision_per_invoice_off_the_estimate(client):  # noqa: F811
    # two more charges of INV-C-2210 that no estimate line matches: three charges, one finding
    renamed = {"Final cleaning": "Gutter guard installation", "Floor prep and leveling": "Rooftop unit service"}
    f = _fin(client)
    with SessionLocal() as db:
        for o in _invoice_rows(db, f, "INV-C-2210"):
            d = o.content["cells"].get("description")
            if d in renamed:
                o.content = {**o.content, "cells": {**o.content["cells"], "description": renamed[d]}}
        run_all(db, CID)
        db.commit()
    f = _fin(client)
    nd, flags = f["needs"], f["flags"]
    groups = nd["groups"]
    amounts = [D(g["amount"]) for g in groups]
    assert amounts == sorted(amounts, reverse=True)  # no invoice total is off here; one would come last
    for g in groups:
        mine = [D(flags[i]["amount"] or 0) for i in g["items"]]
        assert mine == sorted(mine, reverse=True) and D(g["amount"]) == sum(mine, D(0))
        assert {flags[i]["category"] for i in g["items"]} == {g["category"]}
    oos = next(g for g in groups if g["category"] == "out_of_scope")
    assert len(oos["items"]) == 3 and oos["decisions"] == 1 and oos["label"] == "Not in the estimate"
    (one,) = oos["findings"]
    assert one["invoice"] == "INV-C-2210" and one["amount"] == "5960.00" and sorted(one["items"]) == sorted(oos["items"])
    assert nd["flags"] == sum(len(g["items"]) for g in groups) and nd["decisions"] == sum(g["decisions"] for g in groups)
    assert nd["decisions"] < nd["flags"]
    assert D(nd["amount"]) == sum(amounts, D(0)) and nd["unprinted"] == "0.00" and nd["unprinted_items"] == 0


def test_an_amount_the_page_does_not_print_is_counted_and_marked(client):  # noqa: F811
    f = _fin(client)
    with SessionLocal() as db:
        o = next(o for o in _invoice_rows(db, f, "INV-C-2210")
                 if o.content["cells"].get("description") == "Exterior signage replacement")
        o.content = {**o.content, "cell_checks": {"total": {"status": "missing"}}}  # not found where the row points
        db.commit()
    f = _fin(client)
    x = next(x for x in f["flags"] if x["title"].startswith("Exterior signage replacement"))
    assert x["amount_printed"] is False and x["compare"]["steps"][-1]["printed"] is False
    assert x["compare"]["left"]["lines"][0]["printed"] == {"qty": None, "unit_price": None, "total": False}
    nd = f["needs"]
    oos = next(g for g in nd["groups"] if g["category"] == "out_of_scope")
    assert oos["amount"] == "5960.00"  # still potential leakage: counted, and marked
    assert oos["unprinted"] == "2000.00" and oos["unprinted_items"] == 1 and oos["findings"][0]["unprinted"] == "2000.00"
    assert nd["unprinted"] == "2000.00" and nd["unprinted_items"] == 1


def test_a_decided_flag_leaves_needs_you(client):  # noqa: F811
    dup = next(x for x in _fin(client)["flags"] if x["category"] == "duplicate")
    login(client, "sam")
    r = client.post(f"/api/findings/{dup['finding']['id']}/disposition",
                    json={"status": "dismissed", "reason": "A separate haul-off, checked in the test", "amount": None})
    assert r.status_code == 200, r.text
    nd = _fin(client)["needs"]
    assert all(g["category"] != "duplicate" for g in nd["groups"])
