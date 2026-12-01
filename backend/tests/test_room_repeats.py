"""Per-room repeats on long Xactimate estimates (HANDOFF entry 30). An estimate prints one line item in every room it
applies to ("Seal/prime then paint the walls" in five rooms): those lines are not duplicates, and an item outside the
adjuster's scope is one flag for all its rooms. The CLM-90008 replay (21 Nov 2026) raised 270 duplicate and 211
out-of-scope findings, mostly such repeats: its rows were read by the model, so they carry no room cell, and they cite
header, totals and neighbouring lines as well as their own.

The synthetic Xactimate estimates (seed/generate_docs.py) get real duplicates and per-room repeats planted and are read
by the rule reader (vision/rows.py). The rows are then checked three ways: with their room cells, without them, and
without them with loose citations (each row also cites the printed line above and below it). No model, GPU or real
claim data is used."""
from __future__ import annotations

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.db import SessionLocal, new_id
from app.models import AIOutput, Claim, Finding, Page
from app.services.rules import estimate as est
from app.services.rules import finding_id, run_all
from app.vision import document
from app.vision import rows as tablerows
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _row

PAINT = "Seal/prime then paint the walls (2 coats)"
TOILET = "Toilet - detach & reset"
CONTENTS = ("Contents - move out then reset", "1.00", "EA", "45.60", 0, 0, 1, "", False)
VARIANTS = ("room cells", "no room cells", "loose refs", "wide refs")
# the planted real duplicates: the kitchen walls painted twice, a second toilet reset, the bedroom walls painted again
# with its ceiling (one line covers the other's walls)
REAL = {("Kitchen", PAINT, "Kitchen", PAINT), ("Main Level Bath", TOILET, "Main Level Bath", TOILET),
        ("Bedroom 2", "Paint the walls and ceiling (2 coats)", "Bedroom 2", PAINT)}
# two pairs within one room the B4 word test flagged (alike in words, the same kind of work) and bills-v1 does not
# (1 Dec 2026): a dryer is not a washing machine, carpet pad is not carpet. They are listed as checked, never flagged
NEAR = {("Laundry Room", "Dryer - remove & reset", "Laundry Room", "Washing machine - remove & reset"),
        ("Bedroom 2", "Remove Carpet pad", "Bedroom 2", "Remove Carpet")}
WHY_NOT = {"Dryer - remove & reset": "Different items: the washing machine and the dryer",
           "Remove Carpet pad": "Different items: the carpet and the carpet pad"}


def planted() -> list:
    """XACT_ROOMS with the REAL duplicates added and one item, moving the contents out and back, in three rooms."""
    from seed import generate_docs as gen

    rooms = [(r, dims, list(items)) for r, dims, items in gen.XACT_ROOMS]
    by = {r: items for r, _, items in rooms}

    def after(room, desc, new):
        by[room].insert(next(n for n, x in enumerate(by[room]) if x[0] == desc) + 1, new)

    after("Kitchen", PAINT, next(x for x in by["Kitchen"] if x[0] == PAINT))
    after("Main Level Bath", TOILET, next(x for x in by["Main Level Bath"] if x[0] == TOILET))
    after("Bedroom 2", PAINT, ("Paint the walls and ceiling (2 coats)", "528.00", "SF", "1.08", 1, 4, 15, "Avg.", False))
    for room in ("Kitchen", "Hallway", "Bedroom 2"):
        by[room].append(CONTENTS)
    return rooms


@pytest.fixture(scope="module")
def estimates(tmp_path_factory):
    """{(set, fmt): (printed lines by page, rows read)}: the standard and the planted estimate in both column layouts."""
    from seed import generate_docs as gen

    out = tmp_path_factory.mktemp("room_repeats")
    res = {}
    for name, rooms in (("standard", None), ("planted", planted())):
        for fmt in ("rcv", "rr"):
            path = out / f"{name}_{fmt}.pdf"
            gen.xact_estimate(path, fmt, rooms)
            doc = document.load_pdf(path, ocr=False)
            res[name, fmt] = ({p.number: [ln.to_dict() for ln in p.lines] for p in doc.pages},
                              tablerows.read(doc, "estimate").rows)
    return res


def _read(pages, rows, variant):
    """(row, cells, refs, printed room) of each read row. Without room cells the rows read as the model's do; with
    loose refs each row also cites the printed line above and below it (a dims, totals, header or neighbouring line), with
    wide refs the three lines above it: a room's first row then cites the previous room's last row and totals too."""
    flat = [(n, ln["id"]) for n in sorted(pages) for ln in pages[n]]
    pos = {x: k for k, (_, x) in enumerate(flat)}
    out = []
    for r in rows:
        cells, refs = dict(r["cells"]), [dict(x) for x in r["refs"]]
        room = cells["room"]["value"]
        if variant != "room cells":
            del cells["room"]
        if variant in ("loose refs", "wide refs"):
            ks = [pos[x] for ref in refs for x in ref.get("lines") or []]
            near = range(min(ks) - (3 if variant == "wide refs" else 1), min(ks)), [max(ks) + 1]
            refs += [{"page": flat[k][0], "lines": [flat[k][1]]} for k in [*near[0], *near[1]] if 0 <= k < len(flat)]
        out.append((r, cells, refs, room))
    return out


def _lines(est_, variant):
    pages, rows = est_
    lines, room = [], {}
    for r, cells, refs, rm in _read(pages, rows, variant):
        room[r["row"]] = rm
        lines.append(est.to_line({"output_id": f"OUT-{r['row']}", "document_id": "DOC-E", "row": r["row"], "refs": refs,
                                  "cells": cells, "arith": r["arith"], "method": "rows"}))
    groups, basis = est.grouping(None, {"lines": lines}, pages=pages)
    return lines, room, groups, basis


def _pairs(lines, room, inventory=(), checked=None, **kw):
    """The duplicate flags as (room, description, room of the line it repeats, its description). `checked`: a list the
    look-alike pairs (checked, not flagged) are added to, as (room, description, room, description, why not)."""
    chk = []
    fl, _, _ = est.flags({"lines": lines}, list(inventory), {}, None, checked=chk, **kw)
    d = {l["row"]: l["description"] for l in lines}
    if checked is not None:
        checked += [(room[c["line"]["row"]], c["line"]["description"], room[c["other"]["row"]], c["other"]["description"],
                     c["reason"]) for c in chk]
    return [(room[f["line"]["row"]], d[f["line"]["row"]], room[f["other"]["row"]], d[f["other"]["row"]])
            for f in fl if f["category"] == "duplicate"]


def test_room_edges_are_room_totals_and_room_dimensions():
    for t in ("Totals: Kitchen", "Area Totals: Main Level", "Sub-totals: Bedroom 2", "Line Item Totals: NGS-WTR-0714",
              "Height: 8'", "352.00 SF Walls", "Height: 8' | 352.00 SF Walls | 120.00 SF Ceiling", "1,240.50 Surface Area"):
        assert est.room_edge(t), t
    for t in ("Page Total: 1,234.56", f"{PAINT} | 352.00 SF | 1.08 | 27.56", "Kitchen", "CONTINUED - Kitchen",
              "Total cleaning - 2 hrs", "Totals for the room were reviewed", None):
        assert not est.room_edge(t), t


@pytest.mark.parametrize("fmt", ["rcv", "rr"])
@pytest.mark.parametrize("variant", ["no room cells", "loose refs", "wide refs"])
def test_without_room_cells_each_room_is_a_section(estimates, fmt, variant):
    """A room opens with its dimensions ("Height: 8' | 352.00 SF Walls ...") and closes with "Totals: <room>": rows a
    model read, with no room cell and citing those lines too, still split into one section per room."""
    lines, room, groups, basis = _lines(estimates["planted", fmt], variant)
    assert basis == "section"
    by_group, by_room = {}, {}
    for l in lines:
        by_group.setdefault(groups[l["row"]], []).append(l["row"])
        by_room.setdefault(room[l["row"]], []).append(l["row"])
    assert sorted(by_group.values()) == sorted(by_room.values()) and len(by_room) == 5


@pytest.mark.parametrize("fmt", ["rcv", "rr"])
@pytest.mark.parametrize("variant", VARIANTS)
def test_real_duplicates_are_flagged_and_per_room_repeats_are_not(estimates, fmt, variant):
    lines, room, groups, basis = _lines(estimates["planted", fmt], variant)
    assert basis == ("room" if variant == "room cells" else "section")
    checked = []
    flagged = _pairs(lines, room, groups=groups, basis=basis, checked=checked)
    assert set(flagged) == REAL and len(flagged) == 3
    # the look-alikes the word test flagged are checked, not flagged, each with why it is other work
    assert {c[:4] for c in checked} == NEAR and all(c[4] == WHY_NOT[c[1]] for c in checked)
    # the standard estimate holds per-room repeats only (the walls painted in all five rooms; drywall, baseboard and
    # the carpet work in two): nothing is flagged, and the same two pairs are checked
    lines0, room0, groups0, basis0 = _lines(estimates["standard", fmt], variant)
    checked0 = []
    assert _pairs(lines0, room0, groups=groups0, basis=basis0, checked=checked0) == []
    assert {c[:4] for c in checked0} == NEAR
    # compared line by line across the whole estimate (as before, with no room and no section) the repeats in the
    # other rooms are flagged: 13 of the planted estimate's 15 flags and all 10 of the standard one's cross rooms
    # (the word test: 17 of 19 and 13 of 14, carpet and its pad among them)
    every, every0 = _pairs(lines, room), _pairs(lines0, room0)
    assert (len(every), sum(a != b for a, _, b, _ in every)) == (15, 13)
    assert (len(every0), sum(a != b for a, _, b, _ in every0)) == (10, 10)


def _item(i, comp):
    return {"item_id": i, "subject": f"dmg:{i}", "values": {"component": comp}, "pre_existing": False, "refs": []}


INVENTORY = [_item("DMG-01", "Drywall"), _item("DMG-02", "Baseboard"), _item("DMG-03", "Carpet and pad"),
             _item("DMG-04", "Vinyl and tile flooring"), _item("DMG-05", "Base cabinets"), _item("DMG-06", "Vanity"),
             _item("DMG-07", "Toilet")]
OUTSIDE = {CONTENTS[0], "Washing machine - remove & reset", "Dryer - remove & reset", "Closet shelf and rod - detach & reset"}


@pytest.mark.parametrize("fmt", ["rcv", "rr"])
@pytest.mark.parametrize("variant", VARIANTS)
def test_an_item_outside_the_scope_is_one_flag_for_all_its_rooms(estimates, fmt, variant):
    lines, room, groups, basis = _lines(estimates["planted", fmt], variant)
    fl, _, scope = est.flags({"lines": lines}, INVENTORY, {}, None, groups=groups, basis=basis)
    oos = {f["line"]["description"]: f for f in fl if f["category"] == "out_of_scope"}
    assert set(oos) == OUTSIDE
    mine = [l for l in lines if l["description"] == CONTENTS[0]]
    assert [room[l["row"]] for l in mine] == ["Kitchen", "Hallway", "Bedroom 2"]
    c = oos[CONTENTS[0]]
    assert c["line"]["row"] == mine[0]["row"] and [x["row"] for x in c["repeats"]] == [l["row"] for l in mine[1:]]
    assert c["lines"] == 3 and c["title"] == f"Line {mine[0]['code']} and 2 more lines of the same item are not in the adjuster's damage inventory"
    rcv = sum(l["total"] for l in mine)
    assert rcv == 3 * D("54.72") and D(c["rcv_impact"]) == rcv and D(c["acv_impact"]) == rcv  # no depreciation on the item
    assert c["refs"] == mine[0]["refs"]  # the flag cites its own line; each repeat brings its own refs
    # an item on one line reads as before: its own title and amounts, no repeats
    w = oos["Washing machine - remove & reset"]
    assert "repeats" not in w and "lines" not in w and w["title"] == f"Line {w['code']} is not in the adjuster's damage inventory"
    # the Scope tab still lists every line: each contents line is outside the scope; the repeats of the items the
    # inventory covers (the walls painted in five rooms, drywall, baseboard, the carpet work) are in it, none flagged
    st = {r["code"]: r["status"] for r in scope}
    assert len(scope) == len(lines) and all(st[l["code"]] == "no_match" for l in mine)
    paint = [l for l in lines if l["description"] == PAINT]
    assert len(paint) == 6 and all(st[l["code"]] == "in_scope" for l in paint)
    assert sum(1 for f in fl if f["category"] == "out_of_scope" for _ in [f, *f.get("repeats", [])]) == 6  # lines covered


# ---------------------------------------------------------------- the rule run, the screens and the stored findings
CID = "CLM-RRP"


def _claim(client, estimates, cid: str = CID):  # noqa: F811
    """A claim with the planted estimate as the model reads it (no room cell, loose citations) and its printed pages,
    an adjuster inventory, and the findings the rules raised before 21 Nov: one out-of-scope finding per contents line
    and one duplicate finding for the walls painted in another room. `cid`: another claim id, for a test module
    of its own (tests/test_set_aside_checks.py): the test database is shared."""
    login(client, "sam")
    assert client.post("/api/claims", json={"id": cid, "insured_name": "Room Repeat Holdings LLC",
                                             "loss_date": "2026-06-14"}).status_code == 200
    pages, rows = estimates["planted", "rcv"]
    read = _read(pages, rows, "loose refs")
    with SessionLocal() as db:
        e, ad = _doc(db, cid, "estimate", "estimate.pdf"), _doc(db, cid, "adjuster_report", "adjuster.pdf")
        e.page_count = len(pages)
        db.flush()
        for n, printed in pages.items():
            db.add(Page(document_id=e.id, number=n, width=1700, height=2200, image_path="x", source="text", lines=printed))
        for r, cells, refs, _ in read:
            db.add(AIOutput(id=new_id("OUT"), claim_id=cid, stage_key="estimate", document_id=e.id, output_type="line_item",
                            key=f"line_items[{r['row']}]", content={"table": "line_items", "row": r["row"], "cells": cells,
                                                                    "method": "model", "arith": r["arith"]},
                            confidence=0.9, source_refs=refs, model_metadata={"model": "test"}))
        for n, it in enumerate(INVENTORY, 1):
            _row(db, ad, "adjuster", "damage_items", n, {"id": it["item_id"], "component": it["values"]["component"],
                                                         "location": "Kitchen", "damage_type": "Water", "severity": "Moderate"})
        codes = [c["code"]["value"] for _, c, _, _ in read if c["description"]["value"] == CONTENTS[0]]
        old = codes[1:] + [next(c["code"]["value"] for _, c, _, rm in read if rm == "Laundry Room"
                                and c["description"]["value"] == PAINT)]
        for code, fam in zip(old, ["EST.out_of_scope"] * 2 + ["EST.duplicate"], strict=True):
            db.add(Finding(id=finding_id(cid, fam, f"{e.id}:{code}"), claim_id=cid, stage_key="estimate", code=fam,
                           origin="rule", rule_version="RS-DEMO-1", title=f"{code}: raised per line", severity="medium",
                           category=fam.split(".")[1], status="open", amount=D("54.72")))
        db.commit()
        doc_id = e.id
    assert client.post(f"/api/claims/{cid}/submit").status_code == 200
    return doc_id, codes, old


def _open(db, *fams):
    return db.scalars(select(Finding).where(Finding.claim_id == CID, Finding.code.in_(fams), Finding.status == "open")).all()


def test_the_rule_run_raises_one_finding_per_item_and_closes_the_per_line_ones(client, estimates):  # noqa: F811
    doc_id, codes, old = _claim(client, estimates)
    with SessionLocal() as db:
        run_all(db, CID)
        db.commit()
        dup, oos = _open(db, "EST.duplicate"), _open(db, "EST.out_of_scope")
        assert len(dup) == 3 and {f.data["submitted"] for f in oos} == OUTSIDE  # the three REAL pairs (bills-v1)
        c = next(f for f in oos if f.data["submitted"] == CONTENTS[0])
        assert c.id == finding_id(CID, "EST.out_of_scope", f"{doc_id}:{codes[0]}")
        assert c.data["lines"] == 3 and c.data["codes"] == codes and c.amount == D("164.16")
        assert f"The same line item is on 3 lines ({', '.join(codes)}); one decision covers them." in c.detail
        assert {x for r in c.source_refs for x in r.get("lines") or []} >= {
            x for _, cl, refs, _ in _read(*estimates["planted", "rcv"], "loose refs")
            if cl["description"]["value"] == CONTENTS[0] for r in refs[:1] for x in r["lines"]}  # every room's line cited
        assert all("lines" not in (f.data or {}) for f in oos if f is not c)
        # the per-line findings of the earlier rules are resolved by the system: the repeats are covered by the item's
        # finding, and the walls painted in the laundry room are not a duplicate of the kitchen's
        for code, fam in zip(old, ["EST.out_of_scope"] * 2 + ["EST.duplicate"], strict=True):
            f = db.get(Finding, finding_id(CID, fam, f"{doc_id}:{code}"))
            assert f.status == "resolved" and f.disposition["by"] == "system"

    v = client.get(f"/api/claims/{CID}/estimate").json()
    fl = [f for f in v["flags"] if f["category"] in ("duplicate", "out_of_scope")]
    assert len(fl) == 7 and all(f["finding"] for f in fl)
    assert {(c["line"]["description"], c["other"]["description"]) for c in v["checked"]} == {(x[1], x[3]) for x in NEAR}
    dup = next(f for f in fl if f["category"] == "duplicate" and f["line"]["description"] == TOILET)
    # the title says what is billed twice and where; the chips say why the two lines read as one charge
    assert dup["title"] == ("Detaching and resetting the toilet may be billed twice in the same section "
                            f"(lines {dup['other']['code']} and {dup['code']})")
    assert [c["label"] for c in dup["why"]] == ["Same work", "Same item", "Same section", "Same quantity"]
    assert all(c["ok"] for c in dup["why"]) and dup["line"]["bills"]["what"] == "Detaches and resets the toilet"
    cf = next(f for f in fl if f["category"] == "out_of_scope" and f["line"]["description"] == CONTENTS[0])
    assert cf["lines"] == 3 and [x["code"] for x in cf["repeats"]] == codes[1:] and cf["finding"]["id"] == c.id
    assert sum(r["status"] == "no_match" for r in v["scope"]) == 6  # the Scope tab lists every line outside the scope
    cards = {x["code"]: x for x in client.get(f"/api/claims/{CID}/insights").json()}
    assert cards["EST.out_of_scope"]["count"] == 6 and cards["EST.duplicate"]["count"] == 3
    assert cards["EST.out_of_scope"]["headline"] == "6 estimate lines outside the adjuster's scope"
    assert D(cards["EST.out_of_scope"]["amount"]) == D("164.16") + D("58.03") + D("47.66") + D("70.92")

    # one decision covers the item in every room: dismissed once, nothing is raised again for its other lines
    r = client.post(f"/api/findings/{c.id}/disposition", json={"status": "dismissed", "reason": "Contents handled under the contents claim"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        run_all(db, CID)
        db.commit()
        assert db.get(Finding, c.id).status == "rejected"
        assert {f.data["submitted"] for f in _open(db, "EST.out_of_scope")} == OUTSIDE - {CONTENTS[0]}
        assert len(_open(db, "EST.duplicate")) == 3
        for code in old[:2]:
            assert db.get(Finding, finding_id(CID, "EST.out_of_scope", f"{doc_id}:{code}")).status == "resolved"


def test_each_flag_names_the_lines_it_covers_by_their_ids(client, estimates):  # noqa: F811
    """The All line items table puts each flag on the lines it covers by line id (Estimate.tsx flagsByLine): a scope
    flag on every room's line of its item, a duplicate on both lines of its pair. It keyed flags by code until 30 Nov,
    so lines without a code showed one another's flags (tests/test_pagetext.py, CLM-CITE5)."""
    with SessionLocal() as db:
        exists = db.get(Claim, CID) is not None
    if not exists:  # run on its own, without the test above
        _claim(client, estimates)
    with SessionLocal() as db:
        run_all(db, CID)
        db.commit()
    login(client, "sam")
    v = client.get(f"/api/claims/{CID}/estimate").json()
    current = {x["output_id"] for x in next(x for x in v["versions"] if x["current"])["lines"]}

    def covers(f: dict) -> list[str]:
        ids = [f["line"]["output_id"], *(x["output_id"] for x in f.get("repeats") or [])]
        return ids + [f["other"]["output_id"]] if f["category"] == "duplicate" else ids

    for f in v["flags"]:
        ids = covers(f)
        assert len(set(ids)) == len(ids) and set(ids) <= current, f["title"]
    scope = next(f for f in v["flags"] if f["category"] == "out_of_scope" and f.get("repeats"))
    assert len(covers(scope)) == scope["lines"] == 3  # the item's line in each of its three rooms
    dups = [f for f in v["flags"] if f["category"] == "duplicate"]
    assert dups and all(len(covers(f)) == 2 for f in dups)  # each pair: the line and the earlier one it may repeat
