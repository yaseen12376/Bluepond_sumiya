"""claims-v2 reader, 29 Nov 2026 review fixes (claim_reader.settle / amend / settle_raw / read_unit): each finding's
failure scenario as a hand-made reading, with the corrected statement. Pure: no model (read_unit's model is stubbed)."""
from __future__ import annotations

import pytest

from app.vision import claim_check as cc
from app.vision import claim_reader as cr

WATER = set(cr.WATER_LOOKS)
ANY = set(cr.ANY_DAMAGE)


def yn(p):
    return {"answer": "yes" if p >= 0.5 else "no", "p": {"yes": p, "no": round(1 - p, 4)}}


def mc(stated, p_stated, p_none):
    p = {k: 0.0 for k in "ABCDE"}
    p[stated] = p_stated
    p["D"] += p_none
    p["E"] += round(1 - p_stated - p_none, 4)
    return {"p": p, "stated": stated, "no_damage": "D", "cannot_see": "E"}


# every photo question plainly sees the condition; the second model agrees
SEEN = {"conds": [{"v2": [mc("A", 0.95, 0.02), mc("B", 0.93, 0.02)], "v3": [yn(0.97), yn(0.96)], "v3c": yn(0.96),
                   "v2c": mc("A", 0.95, 0.02)}], "c0": None}
SUBJ = {"v1": yn(0.99), "v1b": {"p": {"A": 0.01, "B": 0.3, "C": 0.69}}, "v1c": yn(0.95)}
ROOM = {"group": "context", "kept": [], "unsure": [], "dropped": [], "scene": "room", "subject": "a room",
        "quick_subject": "a room"}
SECOND_YES = {"v1": yn(0.95), "conds": [{"v3": yn(0.95)}]}


def reading(quote, assertion="present", part="wall", subject="the wall", conds=None, scope="one", about=""):
    """A model answer with one statement; conds: [(words, [types])]."""
    return {"claims": [{"quote": quote, "assertion": assertion, "about": about, "scope": scope, "visual_subject": subject,
                        "part": part, "conditions": [{"words": w, "damage": list(d)} for w, d in (conds or [])],
                        "extent": "not stated", "severity": "not stated", "count": 0}],
            "not_visual": [], "notes": ""}


def one(text, quote, *a, kind="report", refs=("P1",), target=None, **kw):
    r = cr.settle(text, kind=kind, refs=list(refs), target=target, data=reading(quote, *a, **kw))
    assert len(r["claims"]) >= 1, r
    return r["claims"][0]


def types(c):
    return {d for x in c["conditions"] for d in x["damage"]}


# ---------------------------------------------------------------- reader[0] / verdict[2]: the lost condition
@pytest.mark.parametrize("text, quote, words, want", [
    ("The ceiling shows no mould (Photo 9).", "The ceiling shows no mould", "mould", {"possible_microbial_growth"}),
    ("The ceiling shows no mould (Photo 9).", "The ceiling shows no mould", "", {"possible_microbial_growth"}),
    ("No staining on the ceiling (Photo 9).", "No staining on the ceiling", "", {"water_staining"}),
    ("The button panel shows no visible corrosion (Photo 9).", "The button panel shows no visible corrosion", "",
     {"rust_corrosion"}),
    ("The concrete panels show no cracking (Photo 9).", "The concrete panels show no cracking", "cracking",
     {"cracking"}),
    ("No water damage was documented (Photo 9).", "No water damage was documented", "", WATER),
    ("The floor appeared dry (Photo 9).", "The floor appeared dry", "", WATER),
    ("No damage to the exterior (Photo 9).", "No damage to the exterior", "", ANY),
])
def test_an_absence_is_checked_against_its_own_words_not_any_damage(text, quote, words, want):
    c = one(text, quote, "absent", conds=[(words, [])] if words else None)
    assert types(c) == want and c["checkable"]


def test_an_absence_whose_words_name_nothing_to_ask_is_not_checked():
    c = one("Nothing else was noted on the wall (Photo 9).", "Nothing else was noted on the wall", "absent")
    assert not c["checkable"] and c["why_not"] == "the reading names no condition"


def test_dry_read_present_or_absent_is_checked_the_same_way():
    text = "The floor appeared dry (Photo 9)."
    a = one(text, "The floor appeared dry", "absent", part="floor", subject="the floor")
    p = one(text, "The floor appeared dry", "present", part="floor", subject="the floor")
    assert a["assertion"] == p["assertion"] == "absent" and types(a) == types(p) == WATER


def test_a_damage_statement_read_with_no_type_is_never_the_part_alone():
    text = "Brown water stains on the ceiling tiles (Photo 3)."
    c = one(text, "Brown water stains on the ceiling tiles", part="ceiling", subject="the ceiling tiles",
            conds=[("water stains", [])])
    assert types(c) == {"water_staining"}
    # read with no condition at all: not the part alone, and no condition made up by code (verify_reader repair)
    c = one(text, "Brown water stains on the ceiling tiles", part="ceiling", subject="the ceiling tiles")
    assert not c["conditions"] and not c["checkable"] and c["why_not"] == "the words name a damage the reading does not"
    assert cc.settle_claim(c, SEEN, SUBJ, ROOM, cc.TH, SECOND_YES)["verdict"] == "not_checked"


# ---------------------------------------------------------------- reader[1]: "otherwise intact"
def test_otherwise_intact_beside_a_stated_damage_is_not_checked():
    text = "Minor smoke staining only; the room is otherwise intact (Photo 28)."
    data = {"claims": reading("Minor smoke staining only", part="other", subject="the room",
                              conds=[("smoke staining", ["soot_smoke_staining"])])["claims"]
            + reading("the room is otherwise intact", part="other", subject="the room")["claims"],
            "not_visual": [], "notes": ""}
    soot, intact = cr.settle(text, kind="report", refs=["P28"], target=None, data=data)["claims"]
    assert soot["checkable"] and types(soot) == {"soot_smoke_staining"}
    assert not intact["checkable"] and intact["why_not"] == "intact apart from the damage the text names"


@pytest.mark.parametrize("quote", ["intact", "Ceiling tiles stained but intact"])
def test_stained_but_intact_is_never_an_absence_check(quote):
    c = cr.settle("Ceiling tiles stained but intact (Photo 5).", kind="report", refs=["P5"], target=None,
                  data=reading(quote, part="ceiling", subject="the ceiling tiles"))["claims"]
    assert not any(x["assertion"] == "absent" and x["checkable"] for x in c)


def test_intact_but_stained_is_a_statement_of_stains():
    c = one("The drywall is intact but stained (Photo 5).", "The drywall is intact but stained",
            conds=[("stained", [])])
    assert c["assertion"] == "present" and types(c) == {"water_staining"} and c["checkable"]
    # read with no condition: never an absence check, and not the part alone either (verify_reader repair)
    c = one("The drywall is intact but stained (Photo 5).", "The drywall is intact but stained")
    assert c["assertion"] == "present" and not c["checkable"]


# ---------------------------------------------------------------- reader[2]: another part's sound word
@pytest.mark.parametrize("text, quote", [
    ("The wall is intact and the baseboard is damaged (Photo 4).", "The wall is intact and the baseboard is damaged"),
    ("Intact ceiling, damaged baseboard (Photo 4).", "Intact ceiling, damaged baseboard"),
    ("Photo 4 shows the undamaged wall above and the damaged baseboard.", "the undamaged wall above and the damaged "
                                                                          "baseboard"),
    ("The walls were unaffected and the floor was impacted (Photo 4).", "The walls were unaffected and the floor was "
                                                                        "impacted"),
])
def test_a_damage_statement_beside_another_parts_sound_word_stays_a_damage_statement(text, quote):
    c = one(text, quote, part="baseboard_trim", subject="the baseboard", conds=[("damaged", ["other"])])
    assert c["assertion"] == "present" and not c.get("sound_state")


def test_no_damage_and_damaged_in_one_quote_is_never_an_absence_check():
    c = one("No damage to the ceiling and the wall is damaged (Photo 4).", "No damage to the ceiling and the wall is "
            "damaged", conds=[("damaged", ["other"])])
    assert not (c["assertion"] == "absent" and c["checkable"])


@pytest.mark.parametrize("text", ["None of the ceiling tiles are intact (Photo 4).",
                                  "Not all of the ceiling tiles are intact (Photo 4).",
                                  "The glass failed to remain intact (Photo 4).",
                                  "Few of the tiles remain intact (Photo 4)."])
def test_a_negated_sound_word_states_no_absence(text):
    c = one(text, text.split(" (")[0], part="ceiling", subject="the ceiling tiles")
    assert not (c["assertion"] == "absent" and c["checkable"])


@pytest.mark.parametrize("text", ["The carpet has yet to dry (Photo 5).", "The carpet was left to dry (Photo 5).",
                                  "The carpet will take days to dry out (Photo 5).",
                                  # round 2: an adverb or a hyphen between, and "dry" as a time to come
                                  "The carpet needs to fully dry (Photo 5).", "The carpet was left to air-dry (Photo 5).",
                                  "Fans will run until the carpet is dry (Photo 5)."])
def test_dry_as_a_process_is_no_sound_state(text):
    c = one(text, text.split(" (")[0], part="floor", subject="the carpet", conds=[("dry", ["wet_saturated_material"])])
    assert c["assertion"] == "present" and types(c) == {"wet_saturated_material"}
    assert cr.sound_conditions(text) == []


def test_a_sound_word_before_the_quote_is_not_the_quotes_state():
    text = "The wall is intact and the baseboard is damaged (Photo 4)."
    c = one(text, "the baseboard is damaged", part="baseboard_trim", subject="the baseboard",
            conds=[("damaged", ["other"])])
    assert c["assertion"] == "present" and types(c) == ANY


# ---------------------------------------------------------------- reader[3]: removals and repairs
@pytest.mark.parametrize("assertion", ["past_action", "present"])
@pytest.mark.parametrize("text, conds", [
    ("Standing water was removed from the basement floor (Photo 5).", [("Standing water", ["standing_water"])]),
    ("Mould was removed from the wall (Photo 5).", [("Mould", ["possible_microbial_growth"])]),
    ("Crews removed the standing water from the floor (Photo 5).", [("standing water", ["standing_water"])]),
])
def test_a_removed_substance_is_gone_and_not_checked(text, conds, assertion):
    c = one(text, text.split(" (")[0], assertion, part="floor", subject="the floor", conds=conds)
    assert c["assertion"] == "past_action" and not c["checkable"]


@pytest.mark.parametrize("text, conds", [
    ("Wet drywall was removed from the lower wall (Photo 5).", [("Wet", ["wet_saturated_material"])]),
    ("The water-stained ceiling tiles were removed (Photo 5).", [("water-stained", ["water_staining"])]),
    ("Drywall was removed (Photo 5).", []),
    ("Lower drywall removed to the studs (Photo 5).", []),
])
def test_removed_material_is_checked_as_missing_not_as_its_old_state(text, conds):
    c = one(text, text.split(" (")[0], "past_action", conds=conds)
    assert c["assertion"] == "present" and types(c) == {"missing_material"} and c["checkable"]


def test_a_cut_out_that_exposed_a_damage_keeps_the_damage_after_it():
    text = "Drywall was removed, exposing wet studs (Photo 5)."
    c = one(text, text.split(" (")[0], "past_action", conds=[("wet studs", ["wet_saturated_material"])])
    assert types(c) == {"missing_material", "wet_saturated_material"}


@pytest.mark.parametrize("assertion", ["past_action", "present"])
def test_a_replaced_damage_is_not_a_present_damage(assertion):
    text = "It was noted that the damaged drywall had been replaced prior to our inspection (Photo 6)."
    c = one(text, text.split(" (")[0], assertion, conds=[("damaged", ["other"])])
    assert c["assertion"] == "past_action" and not c["checkable"]


def test_a_measured_damage_is_still_a_present_damage():
    text = "The adjuster measured 14 LF of damaged baseboard (Photo 6)."
    c = one(text, text.split(" (")[0], "past_action", part="baseboard_trim", subject="the baseboard",
            conds=[("damaged", ["other"])])
    assert c["assertion"] == "present" and c["checkable"]


# ---------------------------------------------------------------- reader[4]: amend's absence gets settle's rules
def test_unable_to_confirm_intact_read_present_is_a_note_not_a_check():
    text = "We were unable to confirm the ceiling is intact (Photo 6)."
    for assertion in ("present", "absent"):
        c = one(text, text.split(" (")[0], assertion, part="ceiling", subject="the ceiling")
        assert c["not_documented"] and not c["checkable"], assertion


def test_a_comparison_read_present_stays_a_comparison():
    text = "Compared to the kitchen, the bathroom floor appears dry (Photo 6)."
    for assertion in ("present", "absent"):
        c = one(text, text.split(" (")[0], assertion, part="floor", subject="the bathroom floor",
                conds=[("dry", ["wet_saturated_material"])])
        assert c["why_not"] == "a comparison" and not c["checkable"], assertion


@pytest.mark.parametrize("text, assertion", [("The carpet appears to be dry (Photo 6).", "absent"),
                                             ("The subfloor may be dry (Photo 6).", "absent"),
                                             ("The sheathing is possibly undamaged (Photo 6).", "present")])
def test_a_hedged_absence_is_marked_and_never_flags(text, assertion):
    c = one(text, text.split(" (")[0], assertion, part="floor", subject="the floor")
    assert c["assertion"] == "absent" and c["hedged"]
    assert cc.settle_claim(c, SEEN, SUBJ, ROOM, cc.TH, SECOND_YES)["verdict"] != "not_supported"


# ---------------------------------------------------------------- reader[5]: the negation's span
@pytest.mark.parametrize("s", ["Water stains on the dry wall", "Dry rot along the window sill",
                               "Mould on the dry wall behind the sink", "dry-rotted framing",
                               "The wall is intact and the baseboard is swollen", "The drywall is intact but stained"])
def test_these_are_no_negations(s):
    assert cr.negated(s) is False


def test_stains_on_the_dry_wall_are_a_present_statement_and_never_need_a_repair():
    text = "Water stains on the dry wall behind the sink (Photo 1)."
    r = cr.settle(text, kind="report", refs=["P1"], target=None,
                  data=reading("Water stains on the dry wall behind the sink", conds=[("Water stains",
                                                                                      ["water_staining"])]))
    assert r["claims"][0]["checkable"] and not cr.repair_notes(r)


def test_a_negation_right_after_a_short_quote_is_the_quotes_own():
    text = "Mould growth was not observed on the walls (Photo 1)."
    a = one(text, "Mould growth", "absent", conds=[("Mould growth", ["possible_microbial_growth"])])
    assert a["assertion"] == "absent" and a["checkable"]
    p = one(text, "Mould growth", "present", conds=[("Mould growth", ["possible_microbial_growth"])])
    assert p["doubtful"] and not p["checkable"]
    # a short quote with a sound state right after it
    f = one("The floor appeared dry (Photo 1).", "The floor", "absent", part="floor", subject="the floor")
    assert f["checkable"] and types(f) == WATER


def test_a_repair_that_flips_polarity_needs_its_own_quote_to_say_so():
    text = "There is no mould and the wall is stained (Photo 1)."
    first = reading("the wall is stained", conds=[("stained", ["water_staining"])])
    flipped = reading("the wall is stained", "absent", conds=[("stained", ["water_staining"])])
    r = cr.settle_raw(text, kind="report", refs=["P1"], target=None, raw={"first": first, "repair": flipped})
    assert r["repair_failed"] and r["claims"][0]["assertion"] == "present" and not r["claims"][0]["checkable"]
    # a flip its own words carry is kept
    text = "The floor is stained (Photo 1)."
    r = cr.settle_raw(text, kind="report", refs=["P1"], target=None,
                      raw={"first": reading("The floor is stained", "absent", conds=[("stained", ["water_staining"])]),
                           "repair": reading("The floor is stained", conds=[("stained", ["water_staining"])])})
    assert r["repaired"] and r["claims"][0]["assertion"] == "present" and r["claims"][0]["checkable"]


# ---------------------------------------------------------------- reader[6]: the part's head, not a place word
@pytest.mark.parametrize("part, quote, subject, want", [
    ("ceiling", "Water staining on the ceiling near the front door", "the ceiling", "ceiling"),
    ("floor", "Water pooled on the floor around the ice machine", "the floor", "floor"),
    ("window", "Water staining on the window sill", "the window sill", "window"),
    ("wall", "Cracks in the wall beside the door frame", "the wall", "wall"),
    ("floor", "Water behind the dish machine", "the area behind the dish machine", "floor"),
    # the glossary's own fixes stay
    ("baseboard_trim", "Rust on the door jamb", "the door jamb", "door"),
    ("ceiling", "Staining on the top of the car", "the top of the car", "elevator"),
    ("cabinet_counter", "Corrosion on the circuit board", "the circuit board", "equipment"),
    # round 4: the model's subject alone never keeps a room part the text's own words do not name
    ("floor", "Rust on the brake drum", "the floor by the brake drum", "equipment"),
    ("wall", "Corrosion on the hoist motor", "the wall near the hoist motor", "equipment"),
    ("floor", "Debris on the car top", "the floor near the car top", "elevator"),
    ("ceiling", "Brown stains", "the ceiling tiles", "ceiling"),  # words that name no part: the subject's stays
])
def test_the_glossary_reads_the_subjects_head_never_a_place_word_after_it(part, quote, subject, want):
    assert cr._part_checks(part, quote, subject)[0] == want


# ---------------------------------------------------------------- reader[7]: amounts from the statement's own words
@pytest.mark.parametrize("words", [
    "Water staining on the ceiling following the severe storm", "Rust on the heavy-duty shelving",
    "Water staining from a major leak", "Rust near the heavy equipment", "The entire photo shows staining",
    "The whole image shows staining", "Staining is visible in every one of the photos",
    "Water damage isolated to the kitchen ceiling", "Light orange rust on the door frame",
    "Every other ceiling tile is stained", "Stained ceiling tiles, replace 100%", "Ceiling tiles water stained, 15% waste"])
def test_these_words_state_no_amount_of_the_damage(words):
    assert cr.amount_in(words)[:2] == (None, None)


def test_an_amount_is_never_taken_from_another_statements_words():
    c = one("Staining on the ceiling tiles and heavy rust on the door frame (Photo 3).", "Staining on the ceiling tiles",
            part="ceiling", subject="the ceiling tiles", conds=[("Staining", ["water_staining"])])
    assert c["severity"] is None
    c = one("Photo 3 shows water staining on the ceiling, and the entire wall was repainted.",
            "water staining on the ceiling", part="ceiling", subject="the ceiling",
            conds=[("water staining", ["water_staining"])], refs=("P3",))
    assert c["extent"] is None
    c = one("Brown water stains on the ceiling tiles after the severe storm (Photo 3).", "Brown water stains on the "
            "ceiling tiles", part="ceiling", subject="the ceiling tiles", conds=[("water stains", ["water_staining"])])
    assert c["severity"] is None


def test_a_damage_rows_severity_column_wins_over_its_component_name():
    c = one("Rust on the Heavy equipment, Moderate.", "Rust on the Heavy equipment", kind="damage_item",
            target="P1", part="equipment", subject="the equipment", conds=[("Rust", ["rust_corrosion"])])
    assert c["severity"] == 2


# ---------------------------------------------------------------- app[1]: a damage row that cites several photos
def test_a_damage_row_that_cites_several_photos_is_about_them_together():
    text = "water staining on the ceiling."
    c = one(text, "water staining on the ceiling", kind="damage_item", refs=("P3", "P4"), target=None,
            part="ceiling", subject="the ceiling", conds=[("water staining", ["water_staining"])])
    assert c["photos"] == ["P3", "P4"] and c["scope"] == "together"
    assert cr._photos_line("damage_item", ["P3", "P4"], None, "") == "The row is linked to 2 photos."
    assert cr._photos_line("damage_item", ["P3"], "P3", "") == "The row is linked to one photo."
    one_photo = one(text, "water staining on the ceiling", kind="damage_item", refs=("P3",), target="P3",
                    part="ceiling", subject="the ceiling", conds=[("water staining", ["water_staining"])])
    assert one_photo["photos"] == ["P3"] and one_photo["scope"] == "one"


# ---------------------------------------------------------------- verdict[0]: electrical words lock the statement
@pytest.mark.parametrize("quote", ["Scorch marks on the outlet cover", "Rust on the sump pump", "Corroded bus bars",
                                   # round 4: the rest of PART_GUIDE's electrical part
                                   "Burn marks around the light switch", "Rust on the conduit along the ceiling"])
def test_electrical_and_machinery_words_mark_a_statement_domain(quote):
    c = one(f"{quote} (Photo 2).", quote, part="wall", subject="the wall")
    assert c["domain"]


def test_ceiling_and_wall_panels_are_no_domain_words():
    c = one("Water stains on the ceiling panels (Photo 2).", "Water stains on the ceiling panels", part="ceiling",
            subject="the ceiling panels")
    assert not c["domain"]


# ---------------------------------------------------------------- app[5]: the raw answers are kept and settled again
def test_read_unit_keeps_the_models_raw_answers_and_settles_them(monkeypatch):
    from app.vision.providers.ollama import OllamaProvider

    text = "The floor is stained (Photo 1)."
    answers = [reading("The floor is stained", "absent", conds=[("stained", ["water_staining"])]),
               reading("The floor is stained", conds=[("stained", ["water_staining"])])]
    calls = []

    def chat_json(self, **kw):
        calls.append(kw["task"])
        return answers[len(calls) - 1], {"model": "fake", "latency_s": 0.1}

    monkeypatch.setattr(OllamaProvider, "chat_json", chat_json)
    out = cr.read_unit(text, kind="report", refs=["P1"])
    assert calls == ["claims_read", "claims_repair"]
    assert out["raw"] == {"first": answers[0], "repair": answers[1]} and out["repaired"]
    assert out["claims"][0]["assertion"] == "present" and out["meta"]["prompt_version"] == "reader-2"
    again = cr.reuse_read({**out, "claims": []}, text, kind="report", refs=["P1"], target=None)
    assert again["claims"] == out["claims"]  # settled again from the raw answers, not from the stored claims


def test_the_versions_moved_on():
    assert cr.READER_PROMPT_VERSION == "reader-2" and cr.AMEND_VERSION.startswith("amend-")


# ---------------------------------------------------------------- round 3 (29 Nov): the adversarial sweep
def test_an_exception_named_beside_a_sound_state_is_not_an_absence_of_that_exception():
    # "intact apart from a small stain" read as an absence was asked about stains: a stain flagged the text that admits one
    c = one("The floor is intact apart from a small stain (Photo 1).", "The floor is intact", "absent", part="floor")
    assert not c["checkable"] and "stain" not in " ".join(x["words"] for x in c["conditions"])


@pytest.mark.parametrize("text, quote, words, damage", [
    ("The room is otherwise dry (Photo 2).", "The room is otherwise dry", "dry", []),
    ("Dry except for the corner (Photo 2).", "Dry", "Dry", []),
    ("The shaft was clean, aside from some dust (Photo 2).", "The shaft was clean", "clean", []),
    ("No staining, apart from the ceiling tile (Photo 2).", "No staining", "staining", ["water_staining"]),
])
def test_a_specific_absence_said_with_an_exception_is_not_checked(text, quote, words, damage):
    c = one(text, quote, "absent", conds=[(words, damage)])
    assert not c["checkable"] and c["why_not"] == "said apart from something the text names"


def test_a_plain_absence_next_to_another_clause_stays_checked():
    c = one("The wall is stained, but the ceiling is dry (Photo 2).", "the ceiling is dry", "absent",
            conds=[("dry", ["standing_water"])], part="ceiling")
    assert c["checkable"] and c["assertion"] == "absent"


@pytest.mark.parametrize("pol", ["present", "absent"])
@pytest.mark.parametrize("text, quote", [
    ("There is hardly any staining on the wall (Photo 1).", "staining on the wall"),
    ("There is almost no staining on the wall (Photo 1).", "almost no staining on the wall"),
    ("Little to no mould is visible (Photo 1).", "Little to no mould"),
])
def test_hardly_any_is_neither_a_presence_nor_an_absence(text, quote, pol):
    c = one(text, quote, pol, conds=[("staining", ["water_staining"])])
    assert not c["checkable"]  # (a wrong-polarity reading is refused for its polarity first; the right one for the amount)


@pytest.mark.parametrize("text, quote, damage", [
    ("The water was not removed (Photo 1).", "The water was not removed", ["standing_water"]),
    ("The wall has not been dried (Photo 1).", "The wall has not been dried", ["wet_saturated_material"]),
    ("The rust was not treated (Photo 1).", "The rust was not treated", ["rust_corrosion"]),
])
def test_a_negation_of_work_done_is_not_an_absence_of_the_thing(text, quote, damage):
    c = one(text, quote, "absent", conds=[("x", damage)])
    assert not c["checkable"]


def test_neither_nor_is_a_negation():
    t = "Neither the wall nor the ceiling shows staining (Photo 2)."
    q = "Neither the wall nor the ceiling shows staining"
    assert one(t, q, "absent", conds=[("staining", ["water_staining"])])["checkable"]
    wrong = one(t, q, "present", conds=[("staining", ["water_staining"])])
    assert not (wrong["checkable"] and wrong["assertion"] == "present")  # the wrong polarity never reaches the photo


def test_the_round_three_checks_are_idempotent():
    # a settled statement carries this version's stamp, and amend returns a stamped statement as it is: the stamp is
    # taken off so each check really runs again, on its own output (round 4: the old assert compared a no-op with itself)
    for t, q, a in [("The floor is intact apart from a small stain (Photo 1).", "The floor is intact", "absent"),
                    ("There is hardly any staining on the wall (Photo 1).", "staining on the wall", "present"),
                    ("The water was not removed (Photo 1).", "The water was not removed", "absent"),
                    ("The carpet is not yet dry (Photo 1).", "The carpet is not yet dry", "absent"),
                    ("There is no doubt that mould is on the wall (Photo 1).", "mould is on the wall", "absent"),
                    ("The floor appeared dry (Photo 1).", "The floor appeared dry", "present")]:
        c = one(t, q, a, conds=[("x", ["water_staining"])])
        once = cr.amend(t, {k: v for k, v in c.items() if k != "amended"})
        assert once == c, q  # settle's own amend, run again on what it kept
        assert cr.amend(t, {k: v for k, v in once.items() if k != "amended"}) == once, q


# ---------------------------------------------------------------- round 2 (29 Nov): checks that had no test
def test_could_not_determine_or_verify_is_a_note_not_a_check():
    for text in ("We could not determine whether the ceiling is intact (Photo 6).",
                 "The inspector was not able to verify that the floor is dry (Photo 6)."):
        for assertion in ("present", "absent"):
            c = one(text, text.split(" (")[0], assertion, part="ceiling", subject="the ceiling")
            assert not c["checkable"], (text, assertion)
            assert c["not_documented"] or assertion == "present", (text, assertion)
            assert cc.settle_claim(c, SEEN, SUBJ, ROOM, cc.TH, SECOND_YES)["verdict"] == "not_checked"


@pytest.mark.parametrize("assertion", ["present", "absent"])
@pytest.mark.parametrize("text, quote, words, damage", [
    ("It is not clear whether mould is present on the wall (Photo 1).",
     "It is not clear whether mould is present on the wall", "mould", ["possible_microbial_growth"]),
    ("It is not known if staining is present on the ceiling (Photo 1).",
     "It is not known if staining is present on the ceiling", "staining", ["water_staining"]),
])
def test_not_clear_whether_is_uncertainty_never_an_absence_that_flags(text, quote, words, damage, assertion):
    c = one(text, quote, assertion, conds=[(words, damage)])
    assert c["hedged"] and cc.settle_claim(c, SEEN, SUBJ, ROOM, cc.TH, SECOND_YES)["verdict"] != "not_supported"


@pytest.mark.parametrize("words", ["mould", ""])
def test_an_absence_typed_other_is_read_from_its_own_words(words):
    # "the ceiling shows no mould" typed "other" was asked about any visible damage
    c = one("The ceiling shows no mould (Photo 9).", "The ceiling shows no mould", "absent", part="ceiling",
            subject="the ceiling", conds=[(words, ["other"])])
    assert types(c) == {"possible_microbial_growth"}


@pytest.mark.parametrize("assertion", ["past_action", "present"])
@pytest.mark.parametrize("text", ["The drywall was not removed (Photo 5).", "The drywall will be removed (Photo 5).",
                                  "The drywall has yet to be removed (Photo 5).",
                                  # round 4: one adverb between the modal and "removed"
                                  "The drywall must first be removed (Photo 5).",
                                  "The drywall will then be removed (Photo 5).",
                                  "The drywall should still be removed (Photo 5)."])
def test_a_removal_denied_or_still_to_come_leaves_nothing_missing(text, assertion):
    c = one(text, text.split(" (")[0], assertion)
    assert "missing_material" not in types(c) and not c["checkable"]


@pytest.mark.parametrize("assertion", ["past_action", "present"])
@pytest.mark.parametrize("text", ["The drywall was removed and replaced (Photo 5).", "Crews removed it (Photo 5).",
                                  "The carpet was removed, dried and reinstalled (Photo 5).", "They were removed (Photo 5)."])
def test_a_removal_put_back_or_named_by_a_pronoun_leaves_nothing_to_check(text, assertion):
    c = one(text, text.split(" (")[0], assertion)
    assert c["assertion"] == "past_action" and not c["checkable"]


@pytest.mark.parametrize("text, quote, words, damage, kept", [
    ("It is not clear whether mould is present on the wall (Photo 1).", "mould is present on the wall", "mould",
     ["possible_microbial_growth"], False),
    ("Damage includes but is not limited to staining on the ceiling (Photo 1).", "staining on the ceiling", "staining",
     ["water_staining"], False),
    ("There was no evidence of mould on the wall (Photo 1).", "mould on the wall", "mould", ["possible_microbial_growth"],
     True),
    ("We found no rust on the wall (Photo 1).", "rust on the wall", "rust", ["rust_corrosion"], True),
])
def test_a_repair_to_absent_needs_a_negation_with_only_its_noun_phrase_between(text, quote, words, damage, kept):
    raw = {"first": reading(quote, conds=[(words, damage)]), "repair": reading(quote, "absent", conds=[(words, damage)])}
    r = cr.settle_raw(text, kind="report", refs=["P1"], target=None, raw=raw)
    c = r["claims"][0]
    if kept:
        assert r["repaired"] and c["assertion"] == "absent" and c["checkable"]
    else:
        assert r["repair_failed"] and not c["checkable"]
        assert cc.settle_claim(c, SEEN, SUBJ, ROOM, cc.TH, SECOND_YES)["verdict"] == "not_checked"


# ---------------------------------------------------------------- round 4 (29 Nov): what the round 3 review missed
@pytest.mark.parametrize("text, words, damage", [
    ("The carpet is not yet dry (Photo 5).", "dry", ["wet_saturated_material"]),
    ("The carpet is no longer dry (Photo 5).", "dry", ["wet_saturated_material"]),
    ("The subfloor was never dry (Photo 5).", "dry", ["wet_saturated_material"]),
    ("None of the carpet is dry (Photo 5).", "dry", ["wet_saturated_material"]),
    ("The floor is not clean (Photo 5).", "clean", ["debris"]),
])
def test_an_absence_read_from_a_denied_sound_state_is_not_checked(text, words, damage):
    # "the carpet is not yet dry" says the carpet is wet: read absent with "dry" typed wet, it was asked whether the
    # carpet looks wet, and the wet carpet flagged the text that states it
    c = one(text, text.split(" (")[0], "absent", part="floor", subject="the carpet", refs=("P5",),
            conds=[(words, damage)])
    assert not c["checkable"] and c["why_not"] == f"the words say it is not {words}"
    assert cc.settle_claim(c, SEEN, SUBJ, ROOM, cc.TH, SECOND_YES)["verdict"] == "not_checked"


def test_a_repair_to_the_absence_of_a_denied_sound_state_is_not_checked():
    # the right present reading is doubtful (its words hold a negation); the repair note asks for the absent one, which
    # was kept checkable and flagged the wet carpet
    text, q = "The carpet is not yet dry (Photo 5).", "The carpet is not yet dry"
    raw = {"first": reading(q, part="floor", subject="the carpet", conds=[("not yet dry", ["wet_saturated_material"])]),
           "repair": reading(q, "absent", part="floor", subject="the carpet", conds=[("dry", ["wet_saturated_material"])])}
    r = cr.settle_raw(text, kind="report", refs=["P5"], target=None, raw=raw)
    assert r["repaired"] and r["claims"][0]["assertion"] == "absent" and not r["claims"][0]["checkable"]


@pytest.mark.parametrize("text, quote, words, damage", [
    ("There is no doubt that mould is on the wall (Photo 1).", "mould is on the wall", "mould",
     ["possible_microbial_growth"]),
    ("There is no doubt that mould is on the wall (Photo 1).", "There is no doubt that mould is on the wall", "mould",
     ["possible_microbial_growth"]),
    ("Damage includes but is not limited to staining on the ceiling (Photo 1).",
     "Damage includes but is not limited to staining on the ceiling", "staining", ["water_staining"]),
    ("No one disputes the staining on the ceiling (Photo 1).", "No one disputes the staining on the ceiling", "staining",
     ["water_staining"]),
    ("Mould has not been ruled out on the wall (Photo 1).", "Mould has not been ruled out on the wall", "Mould",
     ["possible_microbial_growth"]),
    ("Staining is not only on the ceiling but on the wall (Photo 1).", "Staining is not only on the ceiling", "Staining",
     ["water_staining"]),
    ("No more than a trace of mould remains (Photo 1).", "No more than a trace of mould remains", "mould",
     ["possible_microbial_growth"]),
])
def test_a_pseudo_negation_states_no_absence(text, quote, words, damage):
    # read absent first, these were checked and flagged the damage they state
    c = one(text, quote, "absent", conds=[(words, damage)])
    assert c["doubtful"] and not c["checkable"]
    assert cc.settle_claim(c, SEEN, SUBJ, ROOM, cc.TH, SECOND_YES)["verdict"] == "not_checked"


@pytest.mark.parametrize("text, quote, words, damage, part", [
    ("The carpet is dry (Photo 5).", "The carpet is dry", "dry", ["wet_saturated_material"], "floor"),
    ("There is no standing water on the floor (Photo 5).", "There is no standing water on the floor", "standing water",
     ["standing_water"], "floor"),
    ("There is no staining on the ceiling (Photo 5).", "There is no staining on the ceiling", "staining",
     ["water_staining"], "ceiling"),
])
def test_a_plain_absence_is_still_checked(text, quote, words, damage, part):
    c = one(text, quote, "absent", part=part, subject=f"the {part}", refs=("P5",), conds=[(words, damage)])
    assert c["checkable"] and c["assertion"] == "absent"


def test_a_machinery_statement_read_on_a_room_part_is_locked():
    # the model's subject "the floor by the brake drum" kept the floor, which unlocked a statement about the brake
    c = one("Rust on the brake drum (Photo 2).", "Rust on the brake drum", part="floor", subject="the floor by the brake drum",
            conds=[("Rust", ["rust_corrosion"])], refs=("P2",))
    assert c["part"] == "equipment" and c["part"] in cc.DOMAIN_PARTS
