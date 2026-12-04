"""rooms-v1: the estimate and the adjuster report read on their own (est_side, adj_side), then the ledger that lines
them up (ledger.build_from). Hand-built pages and lines shaped like the stored claims: pure, no database."""
from decimal import Decimal

from app.services.rooms import adj_side, est_side, ledger


def page(pn, *texts):
    return [{"id": f"p{pn}:L{i + 1}", "page": pn, "text": t, "bbox": [0, 0.01 * i, 1, 0.01 * i + 0.01]}
            for i, t in enumerate(texts)]


def line(row, desc, lid=None, room=None, qty="1", unit="EA", acv="100.00"):
    return {"output_id": f"OUT-{row}", "document_id": "DOC-E", "row": row, "code": str(row), "description": desc,
            "room": room, "qty": Decimal(qty), "unit": unit, "total": Decimal(acv), "acv": Decimal(acv),
            "refs": [{"document_id": "DOC-E", "page": int(lid.split(":")[0][1:]), "lines": [lid]}] if lid else [],
            "excluded": False}


def rooms_of(r):
    return {x["i"]: (x["room"].id if x["room"] else None, x["room_how"]) for x in r["lines"]}


# ---------------------------------------------------------------- the estimate on its own
def test_room_cells_name_the_rooms():
    """CLM-78500: a room cell on every line; the lines of an area that is no room have none."""
    v = {"lines": [line(1, "Remove Suspended ceiling tile 2' x 2' - wet", room="Reception & Waiting Room"),
                   line(2, "R&R Dishwasher", room="Break Room"),
                   line(3, "Engineer - structural assessment", room="Structural / Ceiling Framing")]}
    r = est_side.read(v, None)
    assert rooms_of(r) == {0: ("reception + waiting", "room cell"), 1: ("break", "room cell"), 2: (None, None)}
    assert r["no_room"] == [2]


def test_headings_on_their_own_line():
    """A room name on its own line above its measurements; "Totals:" closes the room; a section that is no room
    (a name over measurements) has none; "General Conditions" has none."""
    pages = {1: page(1, "Reception & Waiting Room",
                     "Height: 9' | 1,180.00 SF Walls | 2,400.00 SF Ceiling | 3,580.00 SF Walls & Ceiling | 2,400.00 SF Floor",
                     "DESCRIPTION | QTY | UNIT PRICE | TOTAL",
                     "1. Carpet - commercial grade, replace, incl. pad | 1,800.00 SF | 4.10 | 7,380.00",
                     "Totals: Reception & Waiting Room 7,380.00",
                     "Structural / Ceiling Framing",
                     "Height: 9'",
                     "2. Sister ceiling joists | 4.00 EA | 250.00 | 1,000.00",
                     "General Conditions",
                     "3. Supervision - per hour | 10.00 HR | 75.00 | 750.00")}
    v = {"lines": [line(1, "Carpet - commercial grade, replace, incl. pad", "p1:L4", qty="1800", unit="SF"),
                   line(2, "Sister ceiling joists", "p1:L8"), line(3, "Supervision - per hour", "p1:L10")]}
    r = est_side.read(v, pages)
    assert rooms_of(r) == {0: ("reception + waiting", "heading"), 1: (None, None), 2: (None, None)}
    assert r["rooms"]["reception + waiting"]["sizes"] == {
        "walls": Decimal("1180.00"), "ceiling": Decimal("2400.00"), "walls_ceiling": Decimal("3580.00"),
        "floor": Decimal("2400.00")}


def test_xactimate_rooms_groups_subrooms_and_sketch_labels():
    """CLM-90013's shape: the room in the cell before its height, trade headings inside the room, a subroom, a
    floor-plan label of another room, the room carried on to the next page, and each apartment closed by its
    "Total: 606" line: two kitchens in two apartments are two rooms."""
    pages = {
        1: page(1, "606",
                "5' 3\" | KITCHEN | Height: 8'",
                "6' | 2' 2' | 169.82 SF Walls | 59.83 SF Ceiling",
                "LIVING ROOM",  # a label of the floor-plan sketch
                "4' 10\" | Subroom: PANTRY (3) | Height: 8'",
                "151.82 SF Walls | 23.46 SF Ceiling",
                "ROUGH ITEMS",
                "1. Floor protection - plastic and tape | 59.83 SF | 0.35 | 25.83",
                "WALLS, CEILING, CABINETS & TRIM",
                "2. Seal/prime (1 coat) then paint (2 coats) the walls | 169.82 SF | 1.94 | 329.45"),
        2: page(2, "CONTINUED - KITCHEN",
                "3. Light fixture | 2.00 EA | 80.00 | 160.00",
                "Totals: KITCHEN | 1.00 | 2.00 | 515.28",
                "Total: 606 | 1.00 | 2.00 | 515.28",
                "5' 3\" | KITCHEN | Height: 8'",
                "4. Light fixture | 1.00 EA | 80.00 | 80.00",
                "Totals: KITCHEN | 1.00 | 2.00 | 80.00",
                "Total: 506 | 1.00 | 2.00 | 80.00")}
    v = {"lines": [line(1, "Floor protection - plastic and tape", "p1:L8", qty="59.83", unit="SF"),
                   line(2, "Seal/prime (1 coat) then paint (2 coats) the walls", "p1:L10", qty="169.82", unit="SF"),
                   line(3, "Light fixture", "p2:L2", qty="2"), line(4, "Light fixture", "p2:L6", qty="1")]}
    r = est_side.read(v, pages)
    assert rooms_of(r) == {0: ("unit 606 / kitchen", "heading"), 1: ("unit 606 / kitchen", "heading"),
                           2: ("unit 606 / kitchen", "heading"), 3: ("unit 506 / kitchen", "heading")}
    # the kitchen's own size, not the pantry's
    assert r["rooms"]["unit 606 / kitchen"]["sizes"] == {"walls": Decimal("169.82"), "ceiling": Decimal("59.83")}
    assert r["lines"][1]["coats"]["finish"] == 2 and r["lines"][1]["surfaces"] == ["wall"]


def test_a_printed_heading_wins_over_a_room_cell_naming_another_room():
    """CLM-90010's shape: the model that read the rows wrote "Hallway" in the room cell of the Master Bedroom's rows (the
    floor-plan sketch prints "Hall" beside it) and "Mech CLST" in Hall 2's. The room printed before its height places
    the row and the line keeps the cell it overrode; a cell naming the room's own subroom keeps the cell."""
    pages = {1: page(1, "Unit 1011",
                     "7' 5\" | Master Bedroom | Height: 8'",
                     "414.67 SF Walls | 167.53 SF Ceiling",
                     "Hall 3\" Master Bedroom | 582.19 SF Walls & Ceiling | 167.53 SF Floor",
                     "1. Tear out wet carpet | 167.53 SF | 0.80 | 134.77",
                     "Totals: Master Bedroom | 0.00 | 134.77",
                     "Hall 2 | Height: 8'",
                     "93.33 SF Walls | 12.53 SF Ceiling",
                     "Mech CLST",
                     "2. Tear out wet carpet | 12.53 SF | 0.80 | 10.02",
                     "Totals: Hall 2 | 0.00 | 10.02",
                     "5' 3\" | Kitchen | Height: 8'",
                     "169.82 SF Walls | 59.83 SF Ceiling",
                     "4' 10\" | Subroom: Pantry (3) | Height: 8'",
                     "3. Shelving - R&R | 4.00 LF | 20.00 | 80.00",
                     "4. Light fixture | 1.00 EA | 80.00 | 80.00",
                     "Totals: Kitchen | 0.00 | 160.00")}
    v = {"lines": [line(1, "Tear out wet carpet", "p1:L5", room="Hallway", qty="167.53", unit="SF"),
                   line(2, "Tear out wet carpet", "p1:L10", room="Mech CLST", qty="12.53", unit="SF"),
                   line(3, "Shelving - R&R", "p1:L15", room="Pantry", qty="4", unit="LF"),
                   line(4, "Light fixture", "p1:L16", room="Kitchen")]}
    r = est_side.read(v, pages)
    assert rooms_of(r) == {0: ("unit 1011 / bedroom master", "heading"), 1: ("unit 1011 / 2 hallway", "heading"),
                           2: ("unit 1011 / pantry", "room cell"), 3: ("unit 1011 / kitchen", "room cell")}
    assert [x["cell_conflict"] for x in r["lines"]] == ["Hallway", "Mech CLST", None, None]
    # each room keeps its own printed size: the bedroom's carpet is no longer weighed against the hallway's floor
    assert r["rooms"]["unit 1011 / bedroom master"]["sizes"]["floor"] == Decimal("167.53")


def test_room_named_only_by_its_totals_line():
    pages = {1: page(1, "1. Tear out wet drywall | 120.00 SF | 1.10 | 132.00", "Totals: Laundry Room 132.00")}
    v = {"lines": [line(1, "Tear out wet drywall", "p1:L1", qty="120", unit="SF")]}
    assert rooms_of(est_side.read(v, pages)) == {0: ("laundry", "room total")}


def test_set_aside_lines_have_no_say():
    v = {"lines": [line(1, "R&R Dishwasher", room="Break Room"), {**line(2, "R&R Dishwasher", room="Break Room"),
                                                                  "excluded": True}]}
    r = est_side.read(v, None)
    assert r["no_room"] == [] and r["lines"][1]["excluded"] is True


# ---------------------------------------------------------------- the report on its own
REPORT_P1 = page(1, "Findings: | Water escaped suddenly from a 3/4 in. copper supply line above the reception",
                 "ceiling and ran down through the ceiling grid. No prior leak history was reported by",
                 "the insured.",
                 "Damage inventory by room",
                 "Room | Damage observed | Extent",
                 "Reception & Waiting Room | Ceiling tiles fallen and stained, carpet saturated | 2,400 SF ceiling / 1,800 SF",
                 "floor",
                 "Operatories 1-2 | Drywall wet to 24 in., flooring wet | 900 SF drywall / 1,100 SF",
                 "Break Room | Dishwasher and lower cabinets wet | 1 appliance / 18 LF",
                 "Mechanical Room | Two water heaters submerged at base | 2 units",
                 "Moisture readings and the affected-area map are in the moisture mapping report.",
                 "Photo | File | Description",
                 "1 | ceiling_water_damage.jpg | Reception ceiling, brown staining and blistering",
                 "2 | corridor.jpg | Corridor ceiling corner",
                 "Preliminary Report (Report 1) - | AR-1 | Page 1")


def report_statements():
    st = adj_side.page_statements(REPORT_P1, {"document_id": "DOC-R", "page": 1})
    return adj_side.finish(adj_side.merge(st))


def test_report_tables_sentences_and_captions():
    st = report_statements()
    got = [(s["kind"], s["room"].id if s["room"] else None) for s in st]
    assert got == [("table_row", "reception + waiting"), ("table_row", "1 operatory + 2 operatory"),
                   ("table_row", "break"), ("table_row", "mechanical"), ("caption", "reception"),
                   ("caption", "corridor"), ("sentence", "reception")]
    # the wrapped cell joins its row; the page footer under the photo log is no row
    assert st[0]["measured"] == "2,400 SF ceiling / 1,800 SF floor"
    assert st[4]["photo"] == {"number": "1", "file": "ceiling_water_damage.jpg"}
    # "No prior leak history ..." names no room: it is nobody's statement
    assert not any("leak history" in s["text"] for s in st)


def test_report_conditions_and_counts():
    st = {s["room"].id: s for s in report_statements() if s["kind"] == "table_row"}
    notes = lambda rid: {n["item"]: (n["grade"], n["count"]) for n in st[rid]["notes"]}  # noqa: E731
    assert notes("reception + waiting") == {"ceiling_tile": ("heavy", None), "carpet": ("heavy", None)}
    assert notes("1 operatory + 2 operatory") == {"drywall": ("damaged", None), "floor": ("damaged", None)}
    assert notes("break") == {"cabinet": ("damaged", None), "dishwasher": ("damaged", 1)}
    assert notes("mechanical") == {"water_heater": ("heavy", 2)}


def test_condition_words():
    cases = {
        "Carpet has light staining near the doorway": ("carpet", "light"),
        "Carpet in the bedroom, lightly stained": ("carpet", "light"),
        "Walls show minimal staining; can be cleaned": ("wall", "light"),
        "Localized staining on the ceiling, approx 2 SF": ("ceiling", "light"),
        "Drywall can be dried in place, no replacement needed": ("drywall", "light"),
        "Carpet heavily stained with odor": ("carpet", "heavy"),
        "Light staining on the carpet, but the pad is saturated": ("carpet", "heavy"),
        "No visible damage to the carpet": ("carpet", "none"),
        "Drywall wet to 24 in.": ("drywall", "damaged"),
    }
    for text, (item, grade) in cases.items():
        n = {x["item"]: x for x in adj_side.notes_of(text)}
        assert n[item]["grade"] == grade, text


def test_light_words_are_no_light_fixture():
    assert [n["item"] for n in adj_side.notes_of("Carpet has light staining")] == ["carpet"]
    n = {x["item"]: x for x in adj_side.notes_of("2 recessed lights and one ceiling fan")}
    assert (n["light"]["count"], n["light"]["fixture_kind"]) == (2, "recessed")
    assert (n["fan"]["count"], n["fan"]["fixture_kind"]) == (1, None)
    assert adj_side.notes_of("Carpet was already removed by the mitigation company")[0]["removed"] is True


def test_a_size_is_no_count():
    """"One 50 gallon water heater" is one water heater, not fifty: a number before a unit (gallon, inch, foot, BTU ...)
    is the item's size. Read as a count it hid a difference: an estimate's 2 never exceeds 50."""
    def counts(t):
        return {n["item"]: n["count"] for n in adj_side.notes_of(t)}
    assert counts("Water heater wet at the base. One 50 gallon water heater.") == {"water_heater": 1}
    assert counts("Two 40-gallon water heaters, a 30\" vanity") == {"water_heater": 2, "vanity": None}
    assert counts("50 gallon water heater leaking") == {"water_heater": None}
    assert counts("Two water heaters submerged at base") == {"water_heater": 2}


def test_damage_row_and_its_printed_row_are_one_statement():
    rows = [{"output_id": "OUT-D1", "document_id": "DOC-R", "refs": [{"page": 1, "lines": []}],
             "cells": {"location": {"value": "Mechanical Room"}, "component": {"value": "Water heaters"},
                       "damage_type": {"value": "submerged"}, "measured": {"value": "2 units"}}}]
    st = adj_side.damage_rows(rows) + adj_side.page_statements(REPORT_P1, {"document_id": "DOC-R", "page": 1})
    merged = adj_side.merge(st)
    mech = [s for s in merged if s["room"] is not None and s["room"].id == "mechanical"]
    assert len(mech) == 1 and mech[0]["kind"] == "table_row" and mech[0]["output_id"] == "OUT-D1"


def test_water_categories_are_read_not_inferred():
    assert adj_side.categories_in("IICRC Category 3 water from a sewer backup") == [(3, "IICRC Category 3"),
                                                                                    (3, "sewer backup")]
    assert adj_side.categories_in("Cat 2 water loss") == [(2, "Cat 2")]
    assert adj_side.categories_in("Category: Water damage") == []
    assert adj_side.categories_in("Class 3 drying, burst supply line") == []


# ---------------------------------------------------------------- the ledger
def estimate_78500():
    v = {"lines": [line(1, "Remove Suspended ceiling tile 2' x 2' - wet", room="Reception & Waiting Room", qty="2400",
                        unit="SF"),
                   line(2, "Carpet - commercial grade, replace, incl. pad", room="Reception & Waiting Room", qty="1800",
                        unit="SF"),
                   line(3, "Drywall - 5/8\" - hang, tape, float", room="Operatories 1-2 & Corridor", qty="900", unit="SF"),
                   line(4, "R&R Dishwasher", room="Break Room"), line(5, "Detach & Reset Dishwasher", room="Break Room"),
                   line(6, "Water heater - 50 gallon gas - R&R", room="Mechanical Room", qty="2")]}
    return est_side.read(v, None)


def test_ledger_room_by_room():
    L = ledger.build_from(estimate_78500(), {"statements": report_statements(), "water": {}, "photos": []})
    rooms = {r["id"]: r for r in L["rooms"]}
    assert set(rooms) == {"reception + waiting", "1 operatory + 2 operatory + corridor", "break", "mechanical"}
    rec = rooms["reception + waiting"]
    assert {(p["report"], p["coverage"]) for p in rec["matched"]} == {("reception + waiting", "full"),
                                                                       ("reception", "report_part")}
    items = {i["item"]: i for i in rec["items"]}
    carpet_notes = [L["statements"][x["statement"]]["notes"][x["note"]] for x in items["carpet"]["notes"]]
    assert [(n["item"], n["grade"]) for n in carpet_notes] == [("carpet", "heavy")]
    mech = {i["item"]: i for i in rooms["mechanical"]["items"]}["water_heater"]
    assert [L["statements"][x["statement"]]["notes"][x["note"]]["count"] for x in mech["notes"]] == [2]
    # the flooring the report calls "flooring" lines up with a carpet or vinyl line (one family); drywall with walls
    ops = {i["item"]: i for i in rooms["1 operatory + 2 operatory + corridor"]["items"]}
    assert ops["drywall"]["notes"]
    assert L["stats"]["paired"] == 6 and L["stats"]["lines_in_rooms"] == 6


def test_ledger_lists_unmatched_rooms_on_both_sides():
    e = est_side.read({"lines": [line(1, "Paint the walls - two coats", room="Bedroom 2", qty="400", unit="SF")]}, None)
    a = {"statements": adj_side.finish([{"kind": "sentence", "text": "Bedroom carpet lightly stained",
                                         "room": est_side.align.name_of("Bedroom"), "room_text": "Bedroom",
                                         "document_id": "DOC-R", "page": 1, "lines": [], "bbox": None,
                                         "output_id": None, "photo": None, "figure_id": None, "measured": None}])}
    L = ledger.build_from(e, a)
    assert L["rooms"][0]["matched"] == [] and L["rooms"][0]["suggested"][0]["report"] == "bedroom"
    assert [r["id"] for r in L["report_only"]] == ["bedroom"]


def test_same_item():
    assert ledger.same_item("carpet", "floor") and ledger.same_item("drywall", "wall")
    assert ledger.same_item("ceiling_tile", "ceiling") and not ledger.same_item("carpet", "vinyl_floor")
    assert not ledger.same_item("light", "fan")
