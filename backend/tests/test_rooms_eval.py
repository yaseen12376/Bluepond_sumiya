"""rooms-v1 eval machinery (app/eval/rooms_text.py, rooms_photo.py, prereg_rooms.py): the cell recipes plant what the
plan's rubric says, the labeller's answers are matched to their slots, the photo paths' pairs and gates count right,
and a held-out score is refused until the freeze and refused a second time. A hand-written phrase bank in the words of
tests/test_rooms_checks.py stands in for the Sonnet-written one, so no model and no network."""
from __future__ import annotations

import json
from collections import Counter

import pytest

from app.eval import prereg_rooms, rooms_photo, rooms_text

E = {"carpet_rr": "Carpet - remove & replace", "carpet_install": "Carpet - install", "carpet_remove": "Tear out carpet",
     "carpet_pad_rr": "Carpet pad - R&R", "carpet_clean": "Clean carpet", "hardfloor_rr": "R&R vinyl floor covering",
     "drywall_walls_rr": "R&R 1/2 in. drywall - walls", "drywall_ceiling_rr": "R&R 1/2 in. drywall - ceiling",
     "drywall_repair": "Drywall patch / small repair", "drywall_tearout": "Tear out wet drywall, cleanup, bag",
     "wallpaper_remove": "Remove wallpaper", "antimicrobial": "Apply anti-microbial agent to the floor",
     "light_rr": "Light fixture - R&R", "light_dr": "Light fixture - Detach & reset",
     "light_clean": "Clean light fixture", "pendant_rr": "Pendant light fixture - R&R",
     "vanity_rr": "Vanity light fixture - R&R", "recessed_rr": "Recessed light fixture - R&R",
     "fan_rr": "Ceiling fan - R&R", "fan_dr": "Ceiling fan - Detach & reset", "fan_clean": "Clean ceiling fan",
     "toilet_rr": "Toilet - R&R", "toilet_dr": "Toilet - Detach & reset", "toilet_clean": "Clean toilet",
     "wh_rr": "Water heater - 50 gallon - R&R", "wh_dr": "Water heater - 50 gallon - Detach & reset",
     "wh_supply_dr": "Water heater supply line - detach & reset", "sink_dr": "Sink - Detach & reset",
     "ptrap_dr": "P-trap assembly - Detach & reset", "door_dr": "Interior door - Detach & reset",
     "door_hw_dr": "Door knob / lockset - Detach & reset", "paint_walls_1": "Paint the walls - one coat",
     "paint_walls_2": "Paint the walls - two coats", "paint_walls_3": "Paint the walls - three coats",
     "seal_walls": "Seal the walls w/PVA primer - one coat",
     # Xactimate's count on a combined line includes the seal coat: "twice (3 coats)" is one seal and two finish coats
     "seal_paint_walls_2": "Seal/prime then paint the walls twice (3 coats)",
     "seal_paint_walls_3": "Seal/prime then paint the walls three times (4 coats)",
     "paint_ceiling_2": "Paint the ceiling - two coats", "paint_ceiling_3": "Paint the ceiling - three coats",
     "mask": "Mask and cover floor - plastic and tape"}
R = {"carpet_light": "Carpet has light staining near the closet.", "carpet_localised": "Small stain on the carpet.",
     "carpet_none": "No visible damage to the carpet.", "carpet_moderate": "Carpet has a large dark stain.",
     "carpet_heavy": "Carpet torn and heavily stained throughout.", "carpet_damp_light": "Carpet damp, light staining.",
     "carpet_wet_long": "Carpet lightly stained, wet for four days.",
     "carpet_seam": "Carpet seams separating, light staining.",
     "carpet_delam": "Carpet backing delaminating, light staining.",
     "carpet_replace_call": "Carpet has light staining; replace the carpet.",
     "carpet_match": "Carpet lightly stained; no match available.", "wall_light": "Walls show minimal staining.",
     "wall_localised": "Walls: a small stain by the door.", "wall_none": "No damage to the walls.",
     "wall_moderate": "Walls have a large stain and peeling paint.", "wall_heavy": "Walls crumbling and sagging.",
     "ceiling_light": "Ceiling has a faint water ring.", "ceiling_localised": "Small stain on the ceiling.",
     "ceiling_none": "No damage to the ceiling.", "ceiling_moderate": "Ceiling has a large dark stain.",
     "ceiling_heavy": "Ceiling collapsed.", "hardfloor_light": "Vinyl floor has minor marks.",
     "hardfloor_heavy": "Laminate floor buckled throughout.", "odour": "A musty odor in the room.",
     "microbial": "Visible mold on the lower walls.", "colour_change": "Walls go from a dark color to a light color.",
     "smoke": "Smoke residue on the walls.", "bleed": "Stains bleeding through the paint.",
     "continuity": "Walls painted for continuity with the repaired ceiling.",
     "paint_match": "Paint the walls corner to corner to match.", "count_light_1": "One light fixture.",
     "count_light_2": "Two light fixtures.", "count_fan_1": "One ceiling fan.", "count_fan_2": "Two ceiling fans.",
     "count_toilet_1": "One toilet.", "count_wh_1": "One water heater.", "count_vanity_1": "One vanity light.",
     "count_recessed": "Four recessed lights.", "light_removed": "Light fixture was already removed by the owner.",
     "filler": "Baseboards are intact.", "water_cat1": "Category 1 water from a supply line.",
     "water_cat2": "Category 2 water from the washer.", "water_cat3": "Category 3 water from a sewer backup.",
     "water_none": "Loss from a failed supply line."}
BANK = {"slots": {k: {"dev": [v], "held": [v]} for k, v in {**E, **R}.items()}}


def test_the_recipes_make_the_plans_cells():
    cs = rooms_text.cells("dev", BANK)
    by = Counter((c["check"], c["truth"]) for c in cs)
    d1d3d4 = [c for c in cs if c["check"] != "ROOM.count"]
    assert len(d1d3d4) == 300 and sum(c["truth"] for c in d1d3d4) == 88  # plan part 7: 300 cells, >= 80 to flag
    assert by[("ROOM.count", True)] == 20
    assert len({c["id"] for c in cs}) == len(cs)
    assert rooms_text.cells("dev", BANK) == cs  # the same split builds the same cells


def test_hand_phrased_cells_score_as_planted():
    """In the words the checks were built on, every recipe gets its planted answer (the real bank's phrasing is what
    the eval measures; this pins the recipes and the scorer). A check's flag is its own finding; a planted overlap a
    live rule raises (EST.X01, EST.duplicate) is that rule's and counts as found (plan D3: never flagged twice)."""
    wrong, look = [], Counter()
    for c in rooms_text.cells("dev", BANK):
        r = rooms_text.run(c)
        own = c["check"] in r["raised"]
        live = c["check"] == "ROOM.overlap" and "ROOM.overlap" in r["by_other_rule"]
        if not ((own or live) if c["truth"] else not own):
            wrong.append((c["id"], r["raised"], r["by_other_rule"]))
        if live and not c["truth"]:
            look[c["kind"]] += 1
    assert wrong == []
    # the live duplicate check (bills-v2) raises a mitigation tear-out and the repair's replacement of the same wall,
    # which plan D3 never flags: a live look-alike, reported 3 Dec (billing.py is live: changed only with an OK)
    assert look == {"tearout_replace": 6}


@pytest.mark.parametrize("slot, label, why", [
    ("paint_walls_3", {"item": "walls", "work": "paint", "finish_coats": 3}, None),
    ("paint_walls_3", {"item": "walls", "work": "paint", "finish_coats": 2}, "coats 2"),
    ("drywall_repair", {"item": "drywall_walls", "work": "repair"}, None),
    ("light_rr", {"item": "light_fixture", "work": "remove_and_replace", "fixture_kind": "pendant"}, "kind pendant"),
    ("carpet_light", {"subjects": [{"subject": "carpet", "condition": "light"}], "signals": []}, None),
    ("carpet_light", {"subjects": [{"subject": "carpet", "condition": "light"}], "signals": ["odour"]},
     "signals ['odour']"),
    ("carpet_light", {"subjects": [{"subject": "carpet", "condition": "light"},
                                   {"subject": "wall", "condition": "moderate"}], "signals": []},
     "also wall moderate None"),
    ("microbial", {"subjects": [{"subject": "wall", "condition": "moderate"}], "signals": ["microbial_growth"]}, None),
    ("count_light_1", {"subjects": [{"subject": "light_fixture", "count": 1, "fixture_kind": "none"}], "signals": []},
     None),
    ("count_light_1", {"subjects": [{"subject": "light_fixture", "count": 2}], "signals": []}, "light_fixture count 2"),
    ("water_cat3", {"subjects": [], "signals": [], "water_category": 3}, None),
    ("water_none", {"subjects": [], "signals": [], "water_category": 1}, "water category 1, slot None"),
    ("filler", {"subjects": [{"subject": "baseboard", "condition": "light"}], "signals": []},
     "also baseboard light None"),
])
def test_a_phrase_is_kept_only_when_its_blind_label_matches_its_slot(slot, label, why):
    assert rooms_text.agrees(slot, label) == why


def test_the_split_of_a_phrase_does_not_depend_on_case_or_spacing():
    assert rooms_text.split_of("Carpet  has light staining") == rooms_text.split_of("carpet has light staining")


def _read(view, counts, surfaces):
    return {"view": view, "items": [{"item": k, "count": n, "reads_agree": n is not None, "reads": [n, n]}
                                    for k, n in counts.items()],
            "surfaces": [{"surface": s, "condition": c, "visible": "yes"} for s, c in surfaces.items()]}


def test_the_photo_pairs_and_gate(tmp_path, monkeypatch):
    """Count path: a whole-room photo gives fits and extra pairs, a partial view an unseen pair; the gate counts
    precision on the extra pairs. Condition path: light at most is the flag side."""
    label = {"usable": True, "view": "whole_room", "counts": {"light": 1, "fan": 0, "water_heater": 0, "toilet": 0,
                                                             "recessed_light": 2},
             "surfaces": {"carpet": {"visible": "yes", "condition": "light"},
                          "wall": {"visible": "yes", "condition": "moderate"},
                          "ceiling": {"visible": "no", "condition": "cannot_tell"},
                          "hard_floor": {"visible": "no", "condition": "cannot_tell"}}}
    part = {**label, "view": "part_of_room"}
    rows = [{"id": "p1", "file": "count/a.jpg", "set": "count", "subject": "room", "split": "dev", "sha256": "a",
             "usable": True},
            {"id": "p2", "file": "count/b.jpg", "set": "count", "subject": "room", "split": "dev", "sha256": "b",
             "usable": True},
            {"id": "p3", "file": "condition/c.jpg", "set": "condition", "subject": "carpet", "split": "dev",
             "sha256": "c", "usable": True}]
    reads = {"a": _read("whole_room", {"light": 1, "recessed_light": 2}, {}),
             "b": _read("whole_room", {"light": 1}, {}),  # a partial view the model takes for a whole room
             "c": _read("close_up", {}, {"carpet": "light", "wall": "light", "ceiling": "none"})}
    monkeypatch.setattr(rooms_photo, "OUT", tmp_path)
    (tmp_path / "photo_manifest.json").write_text(json.dumps(rows))
    (tmp_path / "photo_labels.json").write_text(json.dumps({"count/a.jpg": label, "count/b.jpg": part,
                                                            "condition/c.jpg": label}))
    (tmp_path / "reads").mkdir()
    rooms_photo.cache_path("m").write_text(json.dumps({k: {"content": v, "meta": {"latency_s": 9}, "prompt_sha": "x"}
                                                       for k, v in reads.items()}))
    o = rooms_photo.score("dev", "m")
    cp = o["count_path"]
    assert cp["pairs"] == {"extra": {"flagged": 1, "of": 1}, "fits": {"flagged": 0, "of": 1},
                           "unseen": {"flagged": 1, "of": 1}}
    assert (cp["flags"], cp["right"], cp["precision"]) == (2, 1, 0.5) and cp["gate"] is False
    kp = o["condition_path"]
    # carpet light -> light (a right flag); wall moderate -> light (a fits pair flagged); ceiling unseen -> none
    assert kp["pairs"] == {"extra": {"flagged": 1, "of": 1}, "fits": {"flagged": 1, "of": 1},
                           "unseen": {"flagged": 1, "of": 2}}
    assert o["counts"]["recessed_light:agree"] == 1


def test_a_held_out_score_waits_for_the_freeze_and_runs_once(tmp_path, monkeypatch):
    monkeypatch.setattr(prereg_rooms, "EVAL", tmp_path)
    monkeypatch.setattr(prereg_rooms, "SCORED", tmp_path / "scored.json")
    monkeypatch.setattr(prereg_rooms, "FILES", {"rooms_text": ["app/eval/prereg_rooms.py"]})
    monkeypatch.setattr(prereg_rooms, "snapshot", lambda g: {"files": {"app/eval/prereg_rooms.py": "h"},
                                                             "settings": {}, "bars": prereg_rooms.BARS, g: {}})
    with pytest.raises(SystemExit, match="not frozen"):
        prereg_rooms.guard("rooms_text")
    prereg_rooms.freeze("rooms_text")
    with pytest.raises(SystemExit, match="written once"):
        prereg_rooms.freeze("rooms_text")
    prereg_rooms.guard("rooms_text")  # frozen and unchanged: allowed
    prereg_rooms.mark_scored("rooms_text")
    with pytest.raises(SystemExit, match="scored once"):
        prereg_rooms.guard("rooms_text")
    monkeypatch.setattr(prereg_rooms, "snapshot", lambda g: {"files": {"app/eval/prereg_rooms.py": "changed"},
                                                             "settings": {}, "bars": prereg_rooms.BARS, g: {}})
    assert prereg_rooms.verify("rooms_text") == ["app/eval/prereg_rooms.py changed"]
