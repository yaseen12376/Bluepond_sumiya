"""Photo claims (app/vision/photo_claims.py): text split into claims, and the code's verdict on each one."""
from app.vision import photo_claims as pc


def _by(claims, attribute):
    return [c for c in claims if c.attribute == attribute]


def test_a_caption_splits_into_component_damage_and_extent():
    cs = pc.claims_from_text("Photo 3: North wall of the kitchen, paint peeling over the entire wall.")
    dmg = _by(cs, "damage")
    assert [(c.component, c.damage) for c in dmg] == [("wall", ("delamination_peeling",))]
    assert [(c.component, c.asserted) for c in _by(cs, "extent")] == [("wall", "all")]
    assert [c.asserted for c in _by(cs, "component")] == ["wall"]


def test_extent_words_and_percentages_map_to_bins():
    def ext(text):
        return [c.asserted for c in _by(pc.claims_from_text(text), "extent")]

    assert ext("Most of the ceiling is stained.") == ["50_90|all"]
    assert ext("A small area of staining on the ceiling.") == ["lt10"]
    assert ext("Staining on a portion of the ceiling.") == ["lt10|10_50"]
    assert ext("Ceiling stained over about 40% of its area.") == ["10_50"]
    assert ext("Ceiling stained.") == []


def test_severity_and_counts():
    cs = pc.claims_from_text("Severe water staining on the ceiling; two stains near the vent.")
    assert [c.asserted for c in _by(cs, "severity")] == ["3"]
    assert [c.asserted for c in _by(cs, "count")] == ["2"]


def test_negated_damage_is_not_a_claim_and_a_bare_component_is():
    cs = pc.claims_from_text("No visible mould on the baseboard.")
    assert not _by(cs, "damage")
    assert [c.asserted for c in _by(cs, "component")] == ["baseboard_trim"]


def test_generic_water_damage_accepts_any_water_type():
    (c,) = _by(pc.claims_from_text("Water damage to the drywall."), "damage")
    assert c.component == "wall" and "water_staining" in c.damage and "delamination_peeling" in c.damage


DESC = {"image_kind": "damage_photo", "image_quality": "good",
        "components": [{"name": "wall", "fully_in_frame": True}, {"name": "floor", "fully_in_frame": False}],
        "conditions": [{"id": 1, "component": "wall", "type": "delamination_peeling", "extent": "10_50", "count": 1,
                        "severity": "moderate", "box": [0.1, 0.2, 0.4, 0.6]}]}


def _claim(text, attribute):
    return _by(pc.claims_from_text(text), attribute)[0]


def test_whole_wall_peeled_against_a_partly_peeled_wall_is_not_supported_after_the_opposite_question():
    c = _claim("Paint peeling over the entire wall.", "extent")
    first = pc.settle(c, DESC, {})
    assert first["verdict"] is None and first["ask"]["kind"] == "opposite"  # not_supported needs the opposite question
    r = pc.settle(c, DESC, {"opposite": "no"})
    assert r["verdict"] == "not_supported" and "10-50%" in r["observed"] and r["box"] == [0.1, 0.2, 0.4, 0.6]
    assert pc.settle(c, DESC, {"opposite": "yes"})["verdict"] == "cannot_tell"  # the model contradicts itself


def test_whole_wall_seen_whole_but_not_in_frame_is_partly_supported():
    desc = {**DESC, "components": [{"name": "wall", "fully_in_frame": False}],
            "conditions": [{**DESC["conditions"][0], "extent": "all"}]}
    r = pc.settle(_claim("Paint peeling over the entire wall.", "extent"), desc)
    assert r["verdict"] == "partly_supported" and "only part" in r["observed"]


def test_one_bin_off_is_partly_supported_and_matching_bins_are_supported():
    desc = {**DESC, "conditions": [{**DESC["conditions"][0], "extent": "50_90"}]}
    assert pc.settle(_claim("Paint peeling over the entire wall.", "extent"), desc)["verdict"] == "partly_supported"
    assert pc.settle(_claim("Most of the wall is peeling.", "extent"), desc)["verdict"] == "supported"


def test_an_unsettled_claim_asks_a_neutral_question_then_decides():
    c = _claim("Ceiling tiles stained.", "damage")
    first = pc.settle(c, DESC)
    assert first["verdict"] is None and first["ask"]["kind"] == "damage" and first["ask"]["component"] == "ceiling"
    assert pc.settle(c, DESC, {"damage": ["water_staining"]})["verdict"] == "supported"
    assert pc.settle(c, DESC, {"damage": ["unclear"]})["verdict"] == "cannot_tell"
    assert pc.settle(c, DESC, {"damage": ["none"], "opposite": "no"})["verdict"] == "not_supported"


def test_severity_two_steps_apart_is_not_supported_and_a_poor_photo_cannot_tell():
    c = _claim("Minor peeling on the wall.", "severity")
    assert pc.settle(c, DESC)["verdict"] == "partly_supported"  # minor vs moderate
    assert pc.settle(_claim("Destroyed wall, peeling everywhere.", "severity"), DESC)["verdict"] == "not_supported"
    assert pc.settle(c, {**DESC, "image_quality": "poor"})["verdict"] == "cannot_tell"


def test_counts():
    c = _claim("Two areas of peeling on the wall.", "count")
    assert pc.settle(c, DESC)["verdict"] == "partly_supported"  # one seen
    desc = {**DESC, "conditions": [{**DESC["conditions"][0], "count": 2}]}
    assert pc.settle(c, desc)["verdict"] == "supported"


def test_words_that_name_a_material_a_look_or_a_fixture_are_not_claims_of_their_own():
    def got(t):
        return [(c.attribute, c.asserted, c.component) for c in pc.claims_from_text(t)]

    # drywall is what ceilings are made of too; alone it means the wall
    assert got("Photo 2: Ceiling, paint peeling from the drywall.") == [
        ("damage", "delamination_peeling", "ceiling"), ("component", "ceiling", "ceiling")]
    assert got("Sheetrock removed two feet up.")[0] == ("damage", "missing_material", "wall")
    # "mould spots" says what the mould looks like; "most of" says how much
    assert ("extent", "50_90|all", "ceiling") in got("Bedroom ceiling, mould spots across most of the ceiling.")
    assert ("extent", "lt10", "ceiling") in got("A small spot of mould on the ceiling.")
    # a light fixture is no light damage; heavy equipment is no heavy damage
    assert not [c for c in got("Water stains on the ceiling around the light fixture.") if c[0] == "severity"]
    assert ("severity", "1", "wall") in got("Light staining on the wall.")
    assert not [c for c in got("Stained tiles near the heavy equipment.") if c[0] == "severity"]
    # furniture is contents
    assert got("Living room, mould growth on the sofas and chairs.")[0] == (
        "damage", "possible_microbial_growth", "inventory_contents")
