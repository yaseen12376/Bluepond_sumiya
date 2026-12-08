"""photo-context v3 (8 Dec 2026), documents side: rules only, no database and no model. v2 failed on three real public
claims (app/eval/pcr_real.py); v3 reads Xactimate area blocks, a segment's pages, items stored without a description
and places outside the building, behind PHOTO_CONTEXT_V3 (off: every v2 answer stays as it was)."""
from __future__ import annotations

import pytest

from app.modules.photos import photo_context as px


@pytest.fixture
def v3(monkeypatch):
    monkeypatch.setenv("PHOTO_CONTEXT_V3", "on")


def _lines(page: int, texts: list[str]) -> list[dict]:
    return [{"id": f"p{page}:L{i + 1}", "text": t, "bbox": [0, i * 10, 100, i * 10 + 8]} for i, t in enumerate(texts)]


HDR = "QUANTITY | UNIT PRICE | TAX | GCO&P | RCV | AGE/LIFE | DEPREC. | ACV"
# a State Farm/Xactimate print (the Helene claim's layout, words invented): item, quantity line, bold note
P6 = _lines(6, ["State Farm", "Dwelling", "Roof Framing", "Roof Framing", HDR,
                "1. R&R Truss - 6/12 slope", "95.00 LF | 11.39 | 38.64 | 224.14 | 1,344.83", "Avg. | 11.33%",
                "**Replace 4 trusses**",
                "2. R&R Sheathing - plywood - 1/2\" CDX", "512.00 SF | 2.57 | 33.33 | 269.82 | 1,618.99",
                "Total: Roof Framing | 79.28 | 981.44 | 5,888.53", HDR,
                "6. Remove Laminated - comp. shingle rfg (per SHINGLE)", "186.00 EA | REVISED"])
P7 = _lines(7, ["State Farm", "CONTINUED - Roof", HDR, "7. Roofer - per hour", "6.00 HR | REVISED",
                "Totals: Roof | 399.29 | 2,660.44", "Front Elevation",
                "0.00 SF Walls | 0.00 SF Ceiling | 0.00 SF Walls & Ceiling", HDR,
                "* 22. R&R Gutter - aluminum - up to 5\"", "43.75 LF | 9.37 | 16.72 | 85.34 | 512.00",
                "**Floor**", "23. Clean floor", "1.00 SF | 0.58",
                "Totals: Front Elevation | 36.38 | 255.00"])
P8 = _lines(8, ["Line Item Totals: 40-P833-5X21 | 1,091.36", "3,695.54 Exterior Wall Area | 745.85 Exterior Perimeter of",
                "Walls", "3,407.00 Surface Area | 34.07 Number of Squares", "Trade Summary",
                "Clean floor | 1.00 SF | $0.58"])
# a public adjuster's print (the Andersen claim's layout): item and quantity on one line, wrapped words below
P3 = _lines(3, ["Lifeline Public Adjusters", "Orlando FL 32819", "House Roof",
                "3,975.99 Surface Area | 39.76 Number of Squares", "DESCRIPTION | QTY | RESET | REMOVE | REPLACE | TOTAL",
                "ROOFING", "10. Hip & ridge nailer board for tile | 211.83 LF | 0.00 | 3.80 | 983.13", "roofing - wood",
                "11. Tear off tile roofing (no haul off) | 39.76 SQ | 207.08 | 9,880.20",
                "Includes: Labor cost to remove tile roofing", "6. Shingle Installation",
                "6.1 At all intersections, eaves, rakes, valleys and gable ends the shingles", "edge."])


def test_text_items_read_both_prints(v3):
    items = px._text_items({6: P6, 7: P7})
    by = {it["number"]: it for it in items}
    assert by["1"]["desc"] == "R&R Truss - 6/12 slope" and by["1"]["notes"] == ["Replace 4 trusses"]
    assert by["1"]["ids"] == ["p6:L6", "p6:L7", "p6:L9"] and by["1"]["page"] == 6
    assert by["22"]["desc"] == "R&R Gutter - aluminum - up to 5\""
    assert by["22"]["notes"] == []  # "**Floor**" heads the next items: not this item's note
    assert by["23"]["desc"] == "Clean floor"
    lp = {it["number"]: it for it in px._text_items({3: P3})}
    assert lp["10"]["desc"] == "Hip & ridge nailer board for tile roofing - wood"
    assert lp["11"]["desc"] == "Tear off tile roofing (no haul off)"
    assert "6" not in lp  # a code note's numbered paragraph has no quantity


def test_area_blocks_are_places(v3):
    heads = px._heading_rooms({("D", 6): P6, ("D", 7): P7, ("D", 8): P8}, v3_rules=True)
    assert heads[("D", 6, "p6:L6")] == "Roof Framing"  # name printed twice over the column header
    assert ("D", 6, "p6:L14") in heads and heads[("D", 6, "p6:L14")] == "Roof"  # back-filled by "CONTINUED - Roof"
    assert heads[("D", 7, "p7:L4")] == "Roof"
    assert heads[("D", 7, "p7:L10")] == "Front Elevation"  # a name over its measurements, no "Height:"
    assert ("D", 8, "p8:L6") not in heads  # "Walls" is a measurement's wrapped end, and the summary has no area
    v2 = px._heading_rooms({("D", 6): P6, ("D", 7): P7}, v3_rules=False)
    assert ("D", 7, "p7:L10") not in v2  # v2 unchanged: no area blocks
    house = px._heading_rooms({("A", 3): P3}, v3_rules=True)
    assert house[("A", 3, "p3:L7")] == "House Roof"
    assert ("A", 3, "p3:L2") not in house  # an address line is not an area


def test_recap_pages_after_line_item_totals(v3):
    after = px._after_areas({6: P6, 7: P7, 8: P8})
    assert "p8:L6" in after and "p8:L1" in after and "p7:L13" not in after


def test_outside_places_keep_their_side(monkeypatch):
    monkeypatch.setenv("PHOTO_CONTEXT_V3", "off")
    assert px.same_place("Front Elevation", "Rear Elevation")  # v2 strips side words: unchanged when off
    monkeypatch.setenv("PHOTO_CONTEXT_V3", "on")
    assert not px.same_place("Front Elevation", "Rear Elevation")
    assert px.same_place("Back Elevation", "Rear Elevation")
    assert px.same_place("Roof", "House Roof")
    assert not px.same_place("Roof", "Attic")
    assert px.same_place("Kitchen", "the kitchen area")


def test_outside_words_and_parts(monkeypatch):
    monkeypatch.setenv("PHOTO_CONTEXT_V3", "off")
    assert "ceiling" in px.parts_of("R&R Soffit - wood")
    monkeypatch.setenv("PHOTO_CONTEXT_V3", "on")
    assert px.parts_of("R&R Soffit - wood") == {"exterior"}
    assert "ceiling" in px.parts_of("soffit and ceiling stained")
    assert px.parts_of("R&R Truss - 6/12 slope") == {"roof"}
    assert {"roof", "exterior"} <= px.parts_of("coping displaced at the parapet")
    assert px.outside_place("Coping was displaced along the north elevation parapet.") == "North Elevation"
    assert px.outside_place("Shingles were torn from the roof.") == "Roof"
    assert px.outside_place("The kitchen ceiling is stained.") is None


def _st(kind="estimate_line", place=None, text="R&R Shingles", parts=("roof",), work=("replace",), how=None):
    s = px.Statement(kind, "D", "estimate", 1, text, place=place, place_how=how)
    s.parts, s.work = set(parts), set(work)
    return s


def test_tiers_outside_inside_and_photo_logs(v3):
    roof, room, none = _st(place="Roof"), _st(place="Kitchen"), _st()
    assert px._tier(roof, set(), None, "scene") == "outside"
    assert px._tier(room, set(), None, "scene") is None  # a photo seen outside is not the kitchen
    assert px._tier(none, set(), None, "scene") == "claim"
    assert px._tier(roof, set(), "Kitchen", "best fit", inside=True) is None  # a room seen inside is not the roof
    log = _st(kind="report", text="Photo 4: Exterior - Upper Facade - soot above the windows")
    assert px._tier(log, set(), None, None) is None
    assert px._tier(log, {log.key}, None, None) == "cited"


def test_outside_tier_never_matches(v3):
    content = {"observations": [{"component": "roof", "damage_type": "missing_material", "severity": "severe",
                                 "check": "kept"},
                                {"component": "exterior", "damage_type": "missing_material", "severity": "severe",
                                 "check": "kept"}]}
    sts = [_st(place="Roof"), _st(place="Front Elevation", text="R&R Gutter", parts=("exterior",))]
    rows = {r["spot"]["component"]: r for r in px.match_photo(content, "unreviewed", set(), sts, set(), None, "scene")}
    assert rows["roof"]["label"] == "fits_unconfirmed" and rows["roof"].get("side_unknown")
    assert rows["exterior"]["label"] == "photo_only"  # "exterior" by work alone is a guess
    view = px._row_view(rows["roof"], {}, {})
    assert view["label_text"] == px.SIDE_UNKNOWN


def test_the_outdoor_part_must_agree(v3):
    def spot(detail):
        return {"observations": [{"component": "exterior", "damage_type": "missing_material", "severity": "severe",
                                  "check": "kept", "part_detail": detail}]}

    gutter = _st(place="Front Elevation", text="R&R Gutter - aluminum", parts=("exterior",))
    bare = _st(place="Rear Elevation", text="R&R exterior surface", parts=("exterior",))
    rows = px.match_photo(spot("siding"), "unreviewed", set(), [gutter], set(), None, "scene")
    assert rows[0]["label"] == "photo_only" and not rows[0]["near"]  # a gutter line is not about torn siding
    rows = px.match_photo(spot("gutter"), "unreviewed", set(), [gutter, bare], set(), None, "scene")
    assert rows[0]["label"] == "fits_unconfirmed" and [q["statement"].text for q in rows[0]["quotes"]] == [gutter.text]
    assert px.details_of("R&R Gutter guard/screen - Premium grade") == {"gutter"}
    assert px.details_of("Laminated - comp. shingle rfg") == px.details_of("R&R Sheathing - plywood") == {"roof"}


def _said(text: str) -> px.Statement:
    s = px.Statement("report", "D", "adjuster_report", 1, text)
    s.read_words()
    return s


def test_storm_words_are_said_of_the_nearest_part(v3):
    s = _said("All of the large windows of the gymnasium were blown away with the frames.")
    assert s.pairs == {("window", "missing_material")} and s.specific == {"missing_material"}
    s = _said("Soffit: panels hanging loose with insulation pulled out at the roof edge")
    assert ("exterior", "sagging_collapse") in s.pairs and "ceiling" not in s.parts  # a soffit is outside
    assert _said("The roof was not lifted.").not_pairs == {("roof", "missing_material")}
    assert not _said("Trees: limbs down across the driveway and yard").pairs  # no part of the building near
    assert ("window", "broken_shattered") in _said("Upper window: burned out, frame charred").pairs


def test_storm_words_off_without_v3():
    assert not _said("All of the large windows were blown away with the frames.").pairs


def test_the_exterior_is_every_side_but_never_one(v3):
    ext, front = _st(place="Exterior"), _st(place="Front Elevation")
    assert px.outside_any("Exterior") and px.outside_any("Exterior walls") and not px.outside_any("Roof")
    assert px._tier(ext, set(), "Front Elevation", "cited") == "outside"
    assert px._tier(front, set(), "Exterior", "seen") == "outside"
    assert px._tier(_st(place="Rear Elevation"), set(), "Front Elevation", "cited") is None
    assert px._tier(_st(place="Exterior"), set(), "Exterior", "seen") == "photo room"


def test_damaged_part_fits_but_never_matches(v3):
    content = {"observations": [{"component": "roof", "damage_type": "missing_material", "severity": "severe",
                                 "check": "kept"}]}
    cap = _st(kind="caption", text="Damaged roof coping.", parts=("roof", "exterior"), work=())
    rows = px.match_photo(content, "unreviewed", set(), [cap], {cap.key}, None, None)
    assert rows[0]["label"] == "fits_unconfirmed" and rows[0]["quotes"][0]["how"] == "part"
    rows = px.match_photo(content, "unreviewed", set(), [cap], set(), None, None)
    assert rows[0]["label"] == "photo_only"  # no document ties it: any roof photo would do


def test_storm_damage_types_are_one_family(v3, monkeypatch):
    assert {"missing_material", "broken_shattered", "sagging_collapse"} <= px._family("sagging_collapse")
    monkeypatch.setenv("PHOTO_CONTEXT_V3", "off")
    assert px._family("sagging_collapse") == {"sagging_collapse"}
