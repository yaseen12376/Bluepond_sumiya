"""What each line bills for, and duplicates that compare it (bills-v1, 1 Dec 2026; services/billing.py).

The user saw "billed twice" on lines that do different work: the word test (two shared words, an overlap of 0.6) let
generic words carry a match. A duplicate is now the same work on the same item in the same place, or a word-for-word
copy; a pair that only looks alike is listed as checked, with why it is other work. Rules only: no model.
bills-v2 (1 Dec 2026): the layers of a drywall wall are different items."""
from __future__ import annotations

from decimal import Decimal as D

import pytest

from app.services import billing
from app.services.rules import estimate as est

READS = [  # description, what it bills for (the sentence the screens show)
    ("Seal/prime then paint the walls (2 coats)", "Seals and paints the walls"),
    ("Paint the walls and ceiling (2 coats)", "Paints the walls and ceiling"),
    ("Interior painting - walls, 2 coats", "Paints the interior walls"),
    ("Remove Drywall - 1/2\" - hung, taped, floated, ready for paint", "Removes the drywall"),  # "ready for paint" is not painting
    ("Drywall - 1/2\" - hung, taped, floated, ready for paint", "Installs the drywall"),  # a bare item is installed
    ("Drywall - replace, tape and finish", "Replaces the drywall"),
    ("Baseboard - 3 1/4\" MDF", "Installs the baseboard"),
    ("Baseboard - replace and paint", "Replaces and paints the baseboard"),
    ("Remove Carpet pad", "Removes the carpet pad"),
    ("Remove Carpet", "Removes the carpet"),
    ("Carpet - mid grade, including tack strip, seaming and stretching", "Installs the carpet"),  # "including" is the item's
    ("Base cabinetry - lower (base) units, detach & reset including plumbing reconnection", "Detaches and resets the base cabinets"),
    ("Upper (wall) cabinets - R&R", "Removes and replaces the upper cabinets"),
    ("Cabinet - paint", "Paints the cabinets"),  # the cabinet, not a wall
    ("Paint countertop", "Paints the countertop"),
    ("Vanity top - cultured marble", "Installs the countertop"),
    ("Door casing - paint", "Paints the casing"),  # a casing is not the door
    ("Washing machine - remove & reset", "Detaches and resets the washing machine"),  # remove & reset is not a removal
    ("Dryer - remove & reset", "Detaches and resets the dryer"),
    ("Seal the walls w/anti-microbial coating (1 coat)", "Applies antimicrobial to the walls"),  # not primer for paint
    ("Ceiling tile - replace 2x4 acoustic", "Replaces the ceiling tiles"),
    ("Flooring - LVP install, commercial grade", "Installs the vinyl flooring"),
    ("Tile floor covering - ceramic, including mortar bed preparation and grout sealing", "Installs the floor tile"),
    ("Dumpster / debris removal", "Hauls away debris"),
    ("Debris removal - haul-off (lump sum)", "Hauls away debris"),
    ("Final cleaning", "Cleans the area"),
    ("Contents - move out then reset", "Moves out and resets the contents"),
    ("Equipment relocation (move-out and reset)", "Moves out and resets the equipment"),
    ("Air mover (per 24 hr period)", "Runs an air mover"),
    ("Exterior signage replacement", "Replaces the exterior sign"),
]


@pytest.mark.parametrize("desc,what", READS)
def test_each_line_says_what_it_bills_for(desc, what):
    b = billing.bills_for(desc)
    assert b["what"] == what and b["sure"] and b["version"] == billing.VERSION


def test_a_line_whose_item_is_not_read_is_not_sure():
    for desc in ("Labor minimum", "Miscellaneous", "", None):
        assert not billing.bills_for(desc)["sure"], desc
    assert billing.bills_for("Labor minimum")["what"] == "Labour charge"
    # a category code says the item when the words do not ("DRY 1/2": drywall)
    assert billing.bills_for("1/2 in. - hung, taped", "DRY 1/2")["items"] == ["drywall"]


def _l(row, desc, room=None, qty="10", unit="SF", price="2.00", code=None):
    qn, p = D(qty), D(price)
    return {"output_id": f"OUT-{row}", "document_id": "DOC-E", "row": row, "refs": [{"page": 1, "lines": []}],
            "code": code or str(row), "description": desc, "unit": unit, "room": room, "qty": qn, "unit_price": p,
            "total": qn * p, "dep_pct": None, "depreciation": None, "acv": qn * p, "arith_ok": True, "method": "layout",
            "needs_review": False, "review_status": "unreviewed"}


def _run(lines):
    groups, basis = est.grouping(None, {"lines": lines})
    checked = []
    fl, _, _ = est.flags({"lines": lines}, [], {}, None, groups=groups, basis=basis, checked=checked)
    return [f for f in fl if f["category"] == "duplicate"], checked


def _pairs(lines):
    fl, _ = _run(lines)
    return [(f["other"]["code"], f["code"]) for f in fl]


LAYER_FACE = '5/8" drywall - hung, taped, ready for texture Front Layer'  # bills-v2: as printed on a real estimate
LAYER_2 = '5/8" drywall - hung & fire taped only Layer 2 - Fire Tape Only'

PAIRS = [  # (a, b, flagged?) in one room unless said
    ("Paint countertop", "Paint cabinets - per side", False),  # the user's case: painting two different things
    ("Door - paint", "Door casing - paint", False),
    ("Seal and paint walls", "Seal and paint ceiling", False),
    ("Washing machine - remove & reset", "Dryer - remove & reset", False),
    ("Remove Carpet", "Remove Carpet pad", False),
    ("R&R Base cabinets", "Upper (wall) cabinets - R&R", False),  # upper and base cabinets are different items
    ("Interior door - paint", "Exterior door - paint", False),
    ("Remove Drywall - flood cut", "Drywall - hung, taped, floated", False),  # removing and installing are other work
    ("Seal the walls w/anti-microbial coating (1 coat)", "Seal/prime then paint the walls (2 coats)", False),
    ("Toilet - detach & reset", "Toilet - detach & reset", True),
    ("R&R Base cabinets", "R&R Base cabinets", True),
    ("Seal/prime then paint the walls (2 coats)", "Paint the walls (2 coats)", True),  # sealing and painting covers painting
    ("Paint the walls and ceiling (2 coats)", "Paint the walls (2 coats)", True),  # the walls are in both
    ("R&R Baseboard", "Remove baseboard", True),  # an R&R removes it too
    ("Baseboard - replace and paint", "Paint baseboard - two coats", True),
    (LAYER_FACE, LAYER_2, False),  # the face and a base layer of one fire-rated wall (the user's 21 pairs, 1 Dec)
    ('5/8" drywall - hung, taped, ready for texture', LAYER_2, False),  # a finished line is the face
    ('5/8" drywall - hung & fire taped only Layer 2', '5/8" drywall - hung & fire taped only Layer 3', False),  # 3 layers
    ('5/8" drywall - hung & fire taped only Layer 2', LAYER_2, True),  # the same base layer twice
    (LAYER_FACE, '5/8" drywall - hung, taped, ready for texture Layer 2', True),  # two finished faces are one face
    ('1/2" drywall - hung, taped, floated, ready for paint', '1/2" drywall - hung, taped, ready for texture', True),
    ("Tear out wet drywall, cleanup, bag, per LF - up to 4' tall", "Tear out wet drywall, cleanup, bag for disposal", True),
]


@pytest.mark.parametrize("a,b,flagged", PAIRS)
def test_only_the_same_work_on_the_same_item_is_billed_twice(a, b, flagged):
    assert _pairs([_l(1, a, "Kitchen"), _l(2, b, "Kitchen")]) == ([("1", "2")] if flagged else [])


def test_the_same_item_in_another_room_is_not_billed_twice():
    assert _pairs([_l(1, "Toilet - detach & reset", "Main Bath"), _l(2, "Toilet - detach & reset", "Guest Bath")]) == []


def test_a_line_that_does_not_say_what_it_bills_for_repeats_only_as_a_copy():
    same = [_l(1, "Labor minimum", "Kitchen", "1", "EA", "120.00"), _l(2, "Labor minimum", "Kitchen", "1", "EA", "120.00")]
    fl, _ = _run(same)
    assert [f["match"] for f in fl] == ["copy"]
    assert fl[0]["title"] == "Line 2 repeats Line 1 word for word, with the same quantity and price"
    assert [c["label"] for c in fl[0]["why"]] == ["Word for word", "Same room", "Same quantity"]
    other = [_l(1, "Labor minimum", "Kitchen", "1", "EA", "120.00"), _l(2, "Labor minimum", "Kitchen", "3", "EA", "120.00")]
    fl, checked = _run(other)
    assert fl == [] and checked[0]["reason"].startswith("One of them doesn't say what it bills for")


def test_a_flag_names_the_shared_work_and_shows_why():
    fl, _ = _run([_l(12, "Seal/prime then paint the walls (2 coats)", "Kitchen", "352"),
                  _l(31, "Paint the walls and ceiling (2 coats)", "Kitchen", "472")])
    f = fl[0]
    assert f["title"] == "Painting the walls may be billed twice in Kitchen (lines 12 and 31)"
    assert f["rule"] == "The same work on the same item, in the same room" and f["match"] == "work"
    assert [(c["label"], c["ok"], c["detail"]) for c in f["why"]] == [
        ("Same work", True, "painting"), ("Same item", True, "the walls"), ("Same room", True, "Kitchen"),
        ("Same quantity", False, "352 SF and 472 SF")]
    assert f["line"]["bills"]["what"] == "Paints the walls and ceiling"
    assert f["other"]["bills"]["what"] == "Seals and paints the walls"
    # kept for the screens and exports that read them
    assert {"other", "submitted", "reference", "rule", "within"} <= set(f)


def test_look_alikes_the_word_test_flagged_are_checked_with_why():
    fl, checked = _run([_l(1, "Washing machine - remove & reset", "Laundry"), _l(2, "Dryer - remove & reset", "Laundry")])
    assert fl == [] and len(checked) == 1
    c = checked[0]
    assert c["reason"] == "Different items: the washing machine and the dryer"
    assert (c["line"]["what"], c["other"]["what"]) == ("Detaches and resets the dryer", "Detaches and resets the washing machine")


def test_two_layers_of_one_drywall_wall_are_checked_not_flagged():
    """bills-v2: the face layer (finished) and a base layer (fire taped only) are two lines of one fire-rated wall. The
    word test never listed the pair and bills-v1 flagged it, so it is listed as checked, with the layers named."""
    room = "WALLS, CEILING, CABINETS & TRIM"
    fl, checked = _run([_l(32, LAYER_FACE, room, "120"), _l(33, LAYER_2, room, "120")])
    assert fl == [] and len(checked) == 1
    assert checked[0]["reason"] == "Different drywall layers: the face layer and the base layer (layer 2)"
    assert billing.bills_for(LAYER_2)["qualifiers"] == ["base layer", "layer 2"]
    assert billing.bills_for(LAYER_2)["what"] == "Installs the drywall"
    fl, checked = _run([_l(1, '5/8" drywall - hung & fire taped only Layer 2', room),
                        _l(2, '5/8" drywall - hung & fire taped only Layer 3', room)])
    assert fl == [] and checked[0]["reason"] == "Different drywall layers: layer 2 and layer 3"
    # layers are read on drywall lines only: a second layer of shingles is not a drywall layer
    assert billing.bills_for("Remove additional layer of comp. shingles")["qualifiers"] == []


def test_a_measurement_read_as_the_heading_is_no_room_name():
    """Some estimates print each room's size under its name; that size (or a 2" pipe size) read as the heading still
    groups the lines, but it is never shown as the room."""
    assert [est.room_label(x) for x in ('2"', '1/4"', "6' 9\" 6' 8\"", "10x12", "Main Level", "Bedroom 2", "", None)] == [
        None, None, None, None, "Main Level", "Bedroom 2", None, None]
    fl, _ = _run([_l(85, "Paint baseboard", "6' 9\" 6' 8\"", "40", "LF"), _l(86, "Paint baseboard - one coat", "6' 9\" 6' 8\"", "12", "LF")])
    (f,) = fl
    assert f["title"] == "Painting the baseboard may be billed twice in the same section (lines 85 and 86)"
    assert f["rule"].endswith("in the same section of the estimate") and f["within"] == "room"
    assert ("Same section", True, "the same section") in [(c["label"], c["ok"], c["detail"]) for c in f["why"]]
