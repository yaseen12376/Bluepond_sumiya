"""A line a reviewer sets aside is left out of the estimate checks: scope, price, quantity and duplicate (30 Nov 2026,
the user's "drop them"). Until then build() checked the version as it was read, so a set-aside line kept these four
flags and "Needs you" counted them, though the line list says set-aside lines are left out of the rule checks (the ten
legacy rules always left them out: effective()). The version keeps the line, so its totals do not move. An item whose
first line is set aside keeps that line's finding key, so a decision on the item is not lost. Saving a set-aside
re-runs the rules (api/estimate.py save_changes), which resolves the flags' open findings and reopens them when the line
is put back. No model, GPU or real claim data is used."""
from __future__ import annotations

from datetime import date
from decimal import Decimal as D

from app.db import SessionLocal
from app.models import Finding
from app.services.rules import estimate as est
from app.services.rules import run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_room_repeats import CONTENTS, INVENTORY, _claim, _lines, estimates  # noqa: F401  (estimates: a fixture)


def _line(oid: str, code: str, desc: str, unit: str, qty: str, price: str, row: int) -> dict:
    q, p = D(qty), D(price)
    return {"output_id": oid, "document_id": "DOC-E", "row": row, "refs": [], "code": code, "description": desc, "unit": unit,
            "qty": q, "unit_price": p, "total": q * p, "dep_pct": None, "depreciation": None, "acv": q * p,
            "arith_ok": True, "method": "model", "needs_review": False, "review_status": "unreviewed"}


DRYWALL = {"item_id": "DMG-01", "subject": "dmg:DMG-01", "values": {"component": "Drywall", "measured": "100 SF"},
           "pre_existing": False, "refs": []}


def test_a_set_aside_line_is_not_checked_and_gets_no_price_or_scope_row():
    v = {"lines": [_line("OUT-1", "A2", "Air mover (per 24 hr period)", "EA-DAY", "72", "45.00", 1),  # above the public record
                   _line("OUT-2", "C2", "Flooring - LVP install, commercial grade", "SF", "1200", "12.00", 2),  # demo list; no item
                   _line("OUT-3", "B3", "Drywall - replace, tape and finish", "SF", "200", "4.50", 3)]}  # 100 SF measured
    where = {"state": "MS", "loss_date": date(2024, 6, 1), "demo_list": True}
    fl, bench, scope = est.flags(v, [DRYWALL], {}, where)
    assert [(f["category"], f["code"]) for f in fl] == [("quantity", "B3"), ("price", "A2"), ("price", "C2"), ("out_of_scope", "C2")]
    assert [r["code"] for r in bench] == [r["code"] for r in scope] == ["A2", "C2", "B3"]
    fl2, bench2, scope2 = est.flags(v, [DRYWALL], {}, where, excluded={"OUT-1", "OUT-3"})
    assert fl2 == [f for f in fl if f["code"] == "C2"]  # the line not set aside keeps the very same flags
    assert [r["code"] for r in bench2] == [r["code"] for r in scope2] == ["C2"]
    assert est.price_coverage(v, bench2, True, {"OUT-1", "OUT-3"}) | {"version": None} == {
        "lines": 3, "priced": 1, "applicable": 0, "context": 0, "demo": 1, "none": 0, "set_aside": 2, "demo_list": True,
        "version": None}


def _contents(fl: list[dict]) -> dict | None:
    return next((f for f in fl if f["category"] == "out_of_scope" and f["line"]["description"] == CONTENTS[0]), None)


def test_an_item_keeps_its_finding_when_its_first_line_is_set_aside(estimates):  # noqa: F811
    lines, _, groups, basis = _lines(estimates["planted", "rcv"], "room cells")
    mine = [l for l in lines if l["description"] == CONTENTS[0]]  # the contents moved out, one line in each of three rooms
    ids = [l["output_id"] for l in mine]

    def run(*aside: str) -> tuple[list[dict], list[dict]]:
        fl, _, scope = est.flags({"lines": lines}, INVENTORY, {}, None, groups=groups, basis=basis, excluded=set(aside))
        return fl, scope

    fl, scope = run()
    c = _contents(fl)
    assert c["lines"] == 3 and "finding_key" not in c and est.flag_key(c) == est.lkey(mine[0])
    # its first line set aside: the flag moves to the other two lines and keeps the item's finding
    fl, scope = run(ids[0])
    c = _contents(fl)
    assert (c["line"]["output_id"], [x["output_id"] for x in c["repeats"]], c["lines"]) == (ids[1], [ids[2]], 2)
    assert est.flag_key(c) == est.lkey(mine[0]) != est.lkey(mine[1])
    assert c["title"] == f"Line {mine[1]['code']} and 1 more line of the same item are not in the adjuster's damage inventory"
    assert D(c["rcv_impact"]) == 2 * D("54.72") and D(c["acv_impact"]) == 2 * D("54.72")
    assert len(scope) == len(lines) - 1 and mine[0]["code"] not in {r["code"] for r in scope}
    # a later line set aside: the first line keeps the flag under its own key
    c = _contents(run(ids[2])[0])
    assert (c["line"]["output_id"], c["lines"], "finding_key" in c) == (ids[0], 2, False)
    # two of three set aside: one line left, no repeats, still the item's finding
    c = _contents(run(ids[0], ids[1])[0])
    assert c["line"]["output_id"] == ids[2] and "repeats" not in c and est.flag_key(c) == est.lkey(mine[0])
    assert _contents(run(*ids)[0]) is None  # all three set aside: no flag
    # the other flags do not move
    others = [f for f in run()[0] if f is not _contents(run()[0]) and f["category"] != "duplicate"]
    assert [f for f in run(*ids)[0] if f["category"] != "duplicate"] == [f for f in others if f["line"]["description"] != CONTENTS[0]]


def test_a_duplicate_pair_drops_when_either_line_is_set_aside(estimates):  # noqa: F811
    lines, _, groups, basis = _lines(estimates["planted", "rcv"], "room cells")

    def pairs(*aside: str) -> list[frozenset]:
        fl, _, _ = est.flags({"lines": lines}, INVENTORY, {}, None, groups=groups, basis=basis, excluded=set(aside))
        return [frozenset((f["line"]["output_id"], f["other"]["output_id"])) for f in fl if f["category"] == "duplicate"]

    every = pairs()
    assert len(every) >= 3
    for p in every:
        for gone in p:
            left = pairs(gone)
            assert all(gone not in q for q in left)
            assert {q for q in every if gone not in q} <= set(left)  # every other pair is still flagged


CID = "CLM-SETASIDE"


def _save(client, oid: str, aside: bool) -> dict:  # noqa: F811
    r = client.post(f"/api/claims/{CID}/estimate/changes",
                    json={"ops": [{"op": "exclude", "output_id": oid, "excluded": aside}], "reason": "Test: not a line of this loss"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:  # the crosscheck job save_changes queued (jobs are off in the tests)
        run_all(db, CID)
        db.commit()
    return client.get(f"/api/claims/{CID}/estimate").json()


def _covers(f: dict) -> set[str]:
    return {f["line"]["output_id"], *(x["output_id"] for x in f.get("repeats") or []), *([f["other"]["output_id"]] if f.get("other") else [])}


def test_setting_aside_drops_the_flags_and_putting_back_restores_them(client, estimates):  # noqa: F811
    _claim(client, estimates, CID)
    with SessionLocal() as db:
        run_all(db, CID)
        db.commit()
    login(client, "sam")
    v0 = client.get(f"/api/claims/{CID}/estimate").json()
    lines0 = next(x for x in v0["versions"] if x["current"])["lines"]
    item = _contents(v0["flags"])  # the contents moved out: one flag for its line in each of three rooms
    dup = next(f for f in v0["flags"] if f["category"] == "duplicate" and not _covers(f) & _covers(item))
    assert item["lines"] == 3 and item["finding"]["status"] == dup["finding"]["status"] == "open"
    is_open = lambda v: sum(1 for f in v["flags"] if f["finding"]["status"] == "open")  # noqa: E731  ("Needs you")
    by_id = lambda v, fid: next(f for f in v["flags"] if (f["finding"] or {}).get("id") == fid)  # noqa: E731
    # the item's first line set aside while its flag is open: the flag covers the other two lines under the same
    # finding, still open, and the finding's amount follows them
    first = item["line"]["output_id"]
    v = _save(client, first, True)
    assert all(first not in _covers(f) for f in v["flags"]) and is_open(v) == is_open(v0)
    moved = by_id(v, item["finding"]["id"])
    assert _covers(moved) == _covers(item) - {first} and moved["finding"]["status"] == "open"
    with SessionLocal() as db:
        assert db.get(Finding, item["finding"]["id"]).amount == 2 * D("54.72")
    # a person accepts it: the decision is on the item, whichever of its lines carries the flag
    r = client.post(f"/api/findings/{item['finding']['id']}/disposition", json={"status": "accepted", "reason": "Contents are not covered"})
    assert r.status_code == 200, r.text
    # the later line of a duplicate pair set aside: the pair's flag goes and the rule run resolves its open finding
    later = dup["line"]["output_id"]
    n_open = is_open(v := client.get(f"/api/claims/{CID}/estimate").json())
    v = _save(client, later, True)
    assert all(later not in _covers(f) for f in v["flags"]) and is_open(v) == n_open - 1
    with SessionLocal() as db:
        f = db.get(Finding, dup["finding"]["id"])
        assert (f.status, f.disposition["by"], f.disposition["reason"]) == ("resolved", "system", "Condition no longer present")
    # the version keeps both lines: its lines, totals and reconciliation do not move
    assert next(x for x in v["versions"] if x["current"])["lines"] == lines0 and v["reconciliation"] == v0["reconciliation"]
    # the Scope and Price tabs leave them out; the price coverage still counts every line and says how many are aside
    gone = {l["code"] for l in lines0 if l["output_id"] in (first, later)}
    assert len(gone) == 2 and not gone & {r["code"] for r in v["scope"]} and not gone & {r["code"] for r in v["benchmarks"]}
    assert (len(v["scope"]), len(v["benchmarks"])) == (len(v0["scope"]) - 2, len(v0["benchmarks"]) - 2)
    pc, pc0 = v["price_coverage"], v0["price_coverage"]
    assert (pc["lines"], pc["priced"], pc["set_aside"], pc0["set_aside"]) == (len(lines0), pc0["priced"] - 2, 2, 0)
    # put back: the pair is flagged again under its own finding, open again; the item covers its three lines again
    v = _save(client, later, False)
    back = next(f for f in v["flags"] if f["category"] == "duplicate" and f["line"]["output_id"] == later)
    assert back["finding"]["id"] == dup["finding"]["id"] and back["finding"]["status"] == "open"
    v = _save(client, first, False)
    again = by_id(v, item["finding"]["id"])
    assert _covers(again) == _covers(item) and again["line"]["output_id"] == first and again["finding"]["status"] == "accepted"
    assert "finding_key" not in again and is_open(v) == is_open(v0) - 1  # the accepted item is the only one decided
