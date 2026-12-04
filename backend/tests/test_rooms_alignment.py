"""rooms-v1 room names and the pairing ladder (services/rooms/align.py): pure, no database."""
import pytest

from app.services.rooms import align


@pytest.mark.parametrize("label", [
    "Reception & Waiting Room", "Operatories 1-2 & Corridor", "Break Room", "Mechanical Room", "KITCHEN",
    "MASTER BEDROOM", "Bedroom #2", "Bath 2", "Hall Bath", "Living Room/Dining Room", "Unit 2 - Kitchen",
    "Kitchen (CONTINUED)", "CONTINUED - Entry/Foyer", "Sales Floor", "Stockroom", "Office 2", "Room 101", "Mech Rm",
    "Bedrooms 2 & 3", "Garage", "Laundry/Mud Room", "Entry", "Basement", "Sales floor - east wall", "Stairwell - F1",
])
def test_room_names(label):
    assert align.is_room(label)
    assert align.name_of(label) is not None


@pytest.mark.parametrize("label", [
    "Structural / Ceiling Framing", "Project level items", "WATER MITIGATION", "ROUGH ITEMS", "DRYWALL", "FLOORING",
    "hour", "Floor protection - plastic and tape", "Main Level", "Second Floor", "Unit 602", "Front Elevation",
    "Left Side", "Kitchen Cabinets", "Exterior", "CLEANING", "GENERAL", "Height: 8'", "6' 9\" x 6' 8\"",
    "25% of the hallway.", "Bedroom Bedroom", "Totals: Kitchen 1,234.56", "", None,
])
def test_not_room_names(label):
    """Trade sections, line items, levels and units alone, measurements and a floor plan's doubled labels."""
    assert not align.is_room(label)
    assert align.name_of(label) is None


@pytest.mark.parametrize("a,b", [
    ("Mech Rm", "Mechanical Room"), ("Bedroom #2", "Bedroom 2"), ("Bedroom No. 2", "bedroom two"),
    ("Primary Bedroom", "Master Bedroom"), ("Waiting Area", "Waiting Room"), ("Master Bath", "Master Bathroom"),
    ("Entryway", "Entry"), ("KITCHEN", "Kitchen (continued)"), ("Sales floor - east wall", "Sales Floor"),
    ("Living Room / Dining Room", "Dining Room & Living Room"),
])
def test_same_key(a, b):
    assert align.name_of(a).key == align.name_of(b).key


@pytest.mark.parametrize("a,b", [
    ("Bedroom", "Bedroom 2"), ("Master Bedroom", "Guest Bedroom"), ("Living Room", "Family Room"),
    ("Bathroom 1", "Bathroom 2"), ("Kitchen", "Kitchen/Dining"),
])
def test_different_key(a, b):
    assert align.name_of(a).key != align.name_of(b).key


def test_combined_names_split_into_rooms():
    assert align.name_of("Operatories 1-2 & Corridor").parts == {"1 operatory", "2 operatory", "corridor"}
    assert align.name_of("Bedrooms 2 & 3").parts == {"2 bedroom", "3 bedroom"}
    assert align.name_of("Reception & Waiting Room").parts == {"reception", "waiting"}


def test_unit_is_kept_apart_from_the_room():
    n = align.name_of("Unit 2 - Kitchen")
    assert n.key == "kitchen" and n.unit == "unit 2" and n.id == "unit 2 / kitchen"
    assert align.unit_of("Unit 602 - Source Unit") == "unit 602"
    assert align.unit_of("606") == "unit 606"
    assert align.unit_of("6th Hallway") == "6th hallway"


def test_rooms_named_in_running_text():
    """A sentence names a room only with the curated words: "entry", "study", "utility" mean other things there."""
    assert [n.key for _, _, n in align.rooms_named("Water stains on the kitchen ceiling")] == ["kitchen"]
    assert align.rooms_named("Entry was made through the rear door.") == []
    assert align.rooms_named("The utility company shut off the water; a study of the cause follows.") == []
    assert [n.key for _, _, n in align.rooms_named("Operatory ceiling, paint peeling")] == ["operatory"]
    assert [n.key for _, _, n in align.rooms_named("Break room wall and ceiling corner")] == ["break"]


def _names(*labels):
    return [align.name_of(x) for x in labels]


def test_ladder_same_name_and_parts():
    est = _names("Reception & Waiting Room", "Operatories 1-2 & Corridor", "Break Room", "Mechanical Room")
    rep = _names("Reception & Waiting Room", "Reception", "Operatories 1-2", "Corridor", "Break Room", "Mechanical Room",
                 "Operatory", "Storage Room")
    m = align.match(est, rep)
    pairs = {(p["estimate"], p["report"]): (p["how"], p["coverage"]) for p in m["pairs"]}
    assert pairs[("reception + waiting", "reception + waiting")] == ("same name", "full")
    assert pairs[("reception + waiting", "reception")] == ("part of", "report_part")
    assert pairs[("1 operatory + 2 operatory + corridor", "1 operatory + 2 operatory")] == ("part of", "report_part")
    assert pairs[("1 operatory + 2 operatory + corridor", "corridor")] == ("part of", "report_part")
    assert pairs[("break", "break")] == ("same name", "full")
    # an unnumbered "Operatory" could be either: only suggested
    assert ("1 operatory + 2 operatory + corridor", "operatory") not in pairs
    assert {"estimate": "1 operatory + 2 operatory + corridor", "report": "operatory"} == {
        k: v for k, v in m["suggested"][0].items() if k != "why"}
    assert m["report_only"] == ["operatory", "storage"]
    assert m["estimate_only"] == []


def test_ladder_contains_and_ambiguity():
    est = _names("Kitchen", "Dining Room", "Bedroom 1", "Bedroom 2")
    m = align.match(est, _names("Kitchen/Dining", "Bedroom"))
    pairs = {(p["estimate"], p["report"]): p["coverage"] for p in m["pairs"]}
    assert pairs == {("kitchen", "dining + kitchen"): "estimate_part", ("dining", "dining + kitchen"): "estimate_part"}
    assert {s["estimate"] for s in m["suggested"] if s["report"] == "bedroom"} == {"1 bedroom", "2 bedroom"}
    assert "bedroom" in m["report_only"]


def test_ladder_units():
    a, b = align.name_of("Kitchen"), align.name_of("Kitchen")
    import dataclasses
    est = [dataclasses.replace(a, unit="unit 606"), dataclasses.replace(b, unit="unit 506")]
    m = align.match(est, [align.name_of("Unit 606 Kitchen")])
    assert [(p["estimate"], p["how"]) for p in m["pairs"]] == [("unit 606 / kitchen", "same name")]
    # a report kitchen with no unit could be either: suggested, never paired
    m = align.match(est, [align.name_of("Kitchen")])
    assert m["pairs"] == [] and {s["estimate"] for s in m["suggested"]} == {"unit 606 / kitchen", "unit 506 / kitchen"}


def test_reviewer_alias_pairs_what_the_ladder_only_suggests():
    est = _names("Bedroom 1", "Bedroom 2")
    rep = _names("Bedroom")
    m = align.match(est, rep, aliases={"bedroom": "2 bedroom"})
    assert [(p["estimate"], p["report"], p["how"]) for p in m["pairs"]] == [("2 bedroom", "bedroom", "reviewer")]
    assert m["suggested"] == []
