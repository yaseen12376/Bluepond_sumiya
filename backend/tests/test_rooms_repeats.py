"""rooms-v1, what the repeat and paint checks stand on: each line's work family, its coats, the items billing may read
on it, and a room printed twice kept as two groups (est_side). Pure, no database."""
from decimal import Decimal

import pytest

from app.services import billing
from app.services.rooms import est_side


def bills(desc):
    return billing.bills_for(est_side.for_items(desc), None)


@pytest.mark.parametrize("desc,family", [
    ("R&R Dishwasher", "replace"),
    ("Remove and replace dishwasher", "replace"),
    ("Detach & Reset Dishwasher", "reset"),
    ("Water heater - Remove and Reset", "reset"),
    ("Water heater - 50 gallon gas - R&R", "replace"),
    ("Carpet", "install"),
    ("Tear out wet drywall", "remove"),
    ("Clean floor - Light", "clean"),
])
def test_work_family(desc, family):
    assert est_side.op_family(bills(desc)["work"])[0] == family, bills(desc)["work"]


@pytest.mark.parametrize("desc,finish", [
    ("Seal/prime (1 coat) then paint (2 coats) the walls", 2),
    ("Seal (1 coat) & paint (1 coat) the surface area", 1),
    ("Paint door/window trim & jamb - 2 coats (per side)", 2),
    ("Seal/prime then paint the walls twice (3 coats)", 2),
    ("Seal/prime then paint the walls (2 coats)", 1),
    ("Paint the walls - two coats", 2),
    ("Paint accent wall - 3 coats", 3),
    ("Paint the walls twice", 2),
    ("Seal the walls w/PVA primer - one coat", 0),
    ("Paint the ceiling", None),
])
def test_finish_coats(desc, finish):
    assert est_side.coats(desc, bills(desc)["work"])["finish"] == finish


def test_coats_on_a_line_that_paints_nothing():
    assert est_side.coats("R&R Dishwasher", bills("R&R Dishwasher")["work"])["finish"] is None


@pytest.mark.parametrize("desc,item,billed", [
    ("Clean floor - Light", "light", False),
    ("Drywall - light hand texture", "light", False),
    ("Light fixture", "light", True),
    ("R&R Light fixture - standard grade", "light", True),
    ("Toilet paper holder", "toilet", False),
    ("Detach & Reset Toilet", "toilet", True),
])
def test_items_billing_reads(desc, item, billed):
    assert (item in bills(desc)["items"]) is billed


def test_line_keeps_its_own_words():
    v = {"lines": [{"output_id": "O1", "document_id": "D", "row": 1, "code": "1", "description": "Clean floor - Light",
                    "room": "Kitchen", "qty": Decimal("120"), "unit": "SF", "total": Decimal("36.00"),
                    "acv": Decimal("36.00"), "refs": [], "excluded": False}]}
    x = est_side.read(v, None)["lines"][0]
    assert x["description"] == "Clean floor - Light" and "light" not in x["items"] and x["op"] == "clean"


def test_paint_surfaces():
    v = {"lines": [{"output_id": f"O{i}", "document_id": "D", "row": i, "code": str(i), "description": d,
                    "room": "Bedroom 2", "qty": Decimal("400"), "unit": "SF", "total": Decimal("1.00"),
                    "acv": Decimal("1.00"), "refs": [], "excluded": False}
                   for i, d in enumerate(["Seal/prime then paint the walls twice (3 coats)", "Paint the ceiling - 2 coats",
                                          "Paint accent wall - 3 coats"], start=1)]}
    got = [x["surfaces"] for x in est_side.read(v, None)["lines"]]
    assert got == [["wall"], ["ceiling"], ["accent_wall"]]


def test_room_printed_twice_is_two_groups():
    """The overlap check compares lines within one group: a kitchen the estimate prints again later (a second pass,
    another trade) is a second group of the same room."""
    rooms = ["Kitchen", "Kitchen", "Bedroom", "Kitchen"]
    v = {"lines": [{"output_id": f"O{i}", "document_id": "D", "row": i, "code": str(i), "description": "R&R Dishwasher",
                    "room": r, "qty": Decimal("1"), "unit": "EA", "total": Decimal("1.00"), "acv": Decimal("1.00"),
                    "refs": [], "excluded": False} for i, r in enumerate(rooms, start=1)]}
    r = est_side.read(v, None)
    assert [x["group"] for x in r["lines"]] == ["kitchen#1", "kitchen#1", "bedroom#1", "kitchen#2"]
    assert r["rooms"]["kitchen"]["groups"] == ["kitchen#1", "kitchen#2"]


def test_room_sizes_read_from_a_measurement_line():
    t = "Height: 9' | 1,180.00 SF Walls | 2,400.00 SF Ceiling | 3,580.00 SF Walls & Ceiling | 2,400.00 SF Floor"
    assert est_side.sizes_in(t) == {"walls": Decimal("1180.00"), "ceiling": Decimal("2400.00"),
                                    "walls_ceiling": Decimal("3580.00"), "floor": Decimal("2400.00")}
    assert est_side.sizes_in("169.82 SF Walls | 59.83 SF Ceiling") == {"walls": Decimal("169.82"),
                                                                        "ceiling": Decimal("59.83")}
    assert est_side.sizes_in("Carpet - 1,800.00 SF") == {}
