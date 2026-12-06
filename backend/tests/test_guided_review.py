"""Guided review (5 Dec 2026): the invoices screen opens on one line that says what is wrong, with three bars of where the
money stands, and every over-the-estimate charge carries what was billed against what the estimate allows. All of it is
worked out on the server: the browser draws widths from whole percents and adds no money."""
from __future__ import annotations

from decimal import Decimal as D

from app.api.settlement import leak_groups, verdict
from app.services.rules import financial as fin


def _inv(doc: str, total: str | None, lines_total: str, ok: bool | None, n: int = 3, number: str | None = None) -> dict:
    return {"document_id": doc, "number": number or doc, "filename": f"{doc}.pdf", "total": total, "lines_total": lines_total,
            "total_ok": ok, "lines": [{}] * n}


def _summary(rcv: str | None, submitted: str) -> dict:
    return {"estimate": {"rcv": rcv}, "invoiced": {"submitted": submitted}}


def _needs(*groups: tuple[str, list[int]], decisions: int = 0) -> dict:
    return {"groups": [{"category": c, "items": ix} for c, ix in groups], "decisions": decisions}


def test_measure_gives_both_figures_and_the_allowed_share():
    m = fin.measure(D("212.59"), D("167.53"), "SF")
    assert m == {"billed": "212.59", "allowed": "167.53", "unit": "SF", "money": False, "allowed_pct": 78}
    money = fin.measure(D(450), D(300), money=True)
    assert money["billed"] == "450.00" and money["allowed"] == "300.00" and money["unit"] is None and money["allowed_pct"] == 66
    assert fin.measure(D(0), D(5))["allowed_pct"] == 0  # nothing billed: no width, no division


def test_an_open_total_flag_blocks_its_invoice_and_names_the_unexplained_part():
    invs = [_inv("D1", "47653.74", "2074.32", False, n=63, number="134281")]
    flags = [{"document_id": "D1", "category": "total"}]
    v = verdict(invs, flags, _needs(("total", [0]), decisions=1), _summary("30485.55", "47653.74"), pending=False)
    assert v["headline"] == "This invoice can't be checked in full yet"
    assert v["blocked"] == [{"document_id": "D1", "invoice": "134281", "total": "47653.74", "lines_total": "2074.32",
                             "lines": 63, "unread": 63, "gap": "45579.42"}]
    assert [(b["key"], b["amount"], b["pct"]) for b in v["bars"]] == [
        ("estimate", "30485.55", 63), ("invoiced", "47653.74", 100), ("lines", "2074.32", 4)]
    assert v["bars"][2]["label"] == "Its lines add up to"


def test_a_decided_total_no_longer_blocks_but_its_lines_bar_stays():
    invs = [_inv("D1", "500.00", "450.00", False), _inv("D2", "100.00", "100.00", True)]
    v = verdict(invs, [], _needs(decisions=0), _summary("1000.00", "600.00"), pending=False)
    assert v["blocked"] == [] and v["headline"] == "No charge goes beyond the estimate"
    assert [b["key"] for b in v["bars"]] == ["estimate", "invoiced", "lines"] and v["bars"][1]["label"] == "Invoice totals"
    assert v["bars"][2]["amount"] == "550.00"


def test_the_headline_follows_what_is_left():
    two = [_inv("D1", "100.00", "100.00", True), _inv("D2", "90.00", "120.00", False, number="B-7")]
    flags = [{"document_id": "D2", "category": "total"}]
    v = verdict(two, flags, _needs(("total", [0]), decisions=1), _summary(None, "190.00"), pending=False)
    assert v["headline"] == "Invoice B-7 can't be checked in full yet"
    assert v["blocked"][0]["gap"] == "-30.00"  # the lines add up to more than the printed total
    assert [b["key"] for b in v["bars"]] == ["invoiced", "lines"]  # no estimate: no estimate bar
    one = [_inv("D1", "100.00", "100.00", True)]
    assert verdict(one, [], _needs(("quantity", [0]), decisions=2), _summary("90", "100"), False)["headline"] == \
        "Some charges on this invoice need a decision"
    assert verdict(one, [], _needs(), _summary(None, "100"), True)["headline"] == "The invoice waits for an estimate to check it against"
    assert verdict(one, [], _needs(), _summary("90", "100"), False)["headline"] == "No charge goes beyond the estimate"
    none = verdict([], [], _needs(), _summary("90", "0"), False)
    assert none["headline"] == "No invoices on this claim yet" and [b["key"] for b in none["bars"]] == ["estimate"]


def test_admin_lists_every_model_job_with_its_switch(monkeypatch):
    from app.config import settings
    from app.services import model_roles

    for k, val in {"rooms": True, "room_photo": "on", "model_room_photo": "qwen3-vl:4b-instruct",
                   "model_room_photo_second": "gemma4:e4b", "photo_check": "v5", "photo_pipeline": "v5",
                   "second_opinion": False, "photo_second_model": ""}.items():
        monkeypatch.setattr(settings, k, val)
    by = {r["key"]: r for r in model_roles.roles()}
    assert by["room_photo_second"]["model"] == "gemma4:e4b" and by["room_photo_second"]["on"] is True
    assert by["claims"]["on"] and by["claims_second"]["on"] and by["brief"]["on"]
    assert by["second"]["on"] is False and by["photo_second"] == {**by["photo_second"], "model": None, "on": False}
    monkeypatch.setattr(settings, "room_photo", "off")
    by = {r["key"]: r for r in model_roles.roles()}
    assert not by["room_photo"]["on"] and not by["room_photo_second"]["on"]


def test_a_charge_with_no_amount_read_is_counted_apart_and_adds_nothing():
    def f(row: int, amount: str, printed: bool | None, unread: bool = False) -> dict:
        return {"category": "out_of_scope", "document_id": "D1", "row": row, "invoice": "134281", "amount": amount,
                "amount_printed": printed, "finding": {"id": "F1", "status": "open"},  # one finding per invoice
                **({"unread": True} if unread else {})}
    flags = [f(1, "160.00", True), f(2, "145.36", False), f(3, "0.00", False, unread=True), f(4, "0.00", False, unread=True)]
    nd = leak_groups(flags)
    (g,) = nd["groups"]
    assert g["amount"] == "305.36" and g["unprinted"] == "145.36" and g["unprinted_items"] == 1
    assert g["unread_items"] == 2 and g["findings"][0]["unread_items"] == 2 and nd["unread_items"] == 2
    invs = [{**_inv("D1", "500.00", "305.36", False, n=4), "lines": [{"total": "160.00"}, {"total": "145.36"}, {"total": None}, {}]}]
    v = verdict(invs, [{"document_id": "D1", "category": "total"}], {"groups": [{"category": "total", "items": [0]}], "decisions": 1},
                _summary(None, "500.00"), pending=False)
    assert v["blocked"][0]["unread"] == 2
