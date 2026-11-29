"""claims-v2 (28 Nov 2026): the code checks on a reading (claim_reader.settle), the verdict rules on the photo
answers (claim_check.settle_claim, settle_set) and the answer readout (providers.ollama.option_probs). All pure: no
model is called."""
from __future__ import annotations

import re

import pytest

from app.vision import claim_check as cc
from app.vision import claim_reader as cr
from app.vision.providers.ollama import option_probs


# ---------------------------------------------------------------- the reader's code checks
def test_find_quote_matches_word_for_word_or_not_at_all():
    text = "Brown  WATER stains on the ceiling, near the vent."
    assert text[slice(*cr.find_quote("water stains on the ceiling", text))].lower() == "water stains on the ceiling"
    s = cr.find_quote("Brown ... near the vent", text)
    assert s and text[s[0]:s[1]].startswith("Brown") and text[s[0]:s[1]].endswith("vent")
    assert cr.find_quote("mould on the ceiling", text) is None
    assert cr.find_quote("near the vent ... Brown", text) is None  # pieces out of order


@pytest.mark.parametrize("s,neg", [("the walls appeared dry", True), ("no staining was seen", True),
                                   ("it doesn't show rust", True), ("was not visible", True),
                                   ("No. 3 elevator car floor is stained", False), ("brown stains on the wall", False)])
def test_negation_cues(s, neg):
    assert cr.negated(s) is neg


def test_the_visual_subject_carries_no_damage_word_number_or_cause():
    s, cleaned = cr.clean_subject("water-stained ceiling tiles above the 2 desks due to the leak", "ceiling")
    assert cleaned and s.startswith("the ")
    assert not any(w in s.lower() for w in ("stain", "water", "leak", "2"))
    assert cr.clean_subject("no damage", "wall") == ("the wall", True)


def test_no_water_is_checked_only_against_what_water_looks_like():
    assert cr.condition_damage("water", ["water_staining"], "absent") == (cr.WATER_LOOKS, "substance")
    assert cr.condition_damage("water stains", ["water_staining"], "absent") == (["water_staining"], "look")
    dmg, kind = cr.condition_damage("water", [], "present")
    assert kind == "substance" and "water_staining" in dmg and set(cr.WATER_LOOKS) <= set(dmg)


def _one(quote, assertion="present", part="wall", subject="the wall", damage=("water_staining",), words="",
         scope="one", about="", extent="not stated", severity="not stated"):
    return {"claims": [{"quote": quote, "assertion": assertion, "about": about, "scope": scope,
                        "visual_subject": subject, "part": part,
                        "conditions": [{"words": words, "damage": list(damage)}] if damage else [],
                        "extent": extent, "severity": severity, "count": None}], "not_visual": [], "notes": ""}


def test_an_absence_statement_is_checkable():
    text = "No water staining is visible on the elevator doors (Photo 1)."
    r = cr.settle(text, kind="report", refs=["P1"], target=None,
                  data=_one("No water staining is visible on the elevator doors", "absent", "door",
                            "the elevator doors", words="water staining", about="Photo 1"))
    (c,) = r["claims"]
    assert c["assertion"] == "absent" and c["checkable"] and c["photos"] == ["P1"]
    assert c["conditions"][0]["damage"] == ["water_staining"]


def test_a_reading_that_turns_a_negation_into_damage_is_never_checked():
    text = "No staining was found on the walls."
    r = cr.settle(text, kind="report", refs=["P2"], target=None,
                  data=_one("No staining was found on the walls", "present", words="staining"))
    (c,) = r["claims"]
    assert c["doubtful"] and not c["checkable"]


def test_a_sound_state_read_as_damage_becomes_the_absence_it_states():
    # "appeared dry" read as wet material: the code's own word for it says no wet material, so it is checked as that
    text = "The walls appeared dry and intact."
    r = cr.settle(text, kind="report", refs=["P2"], target=None,
                  data=_one("The walls appeared dry", "present", damage=("wet_saturated_material",), words="dry"))
    (c,) = r["claims"]
    assert c["assertion"] == "absent" and c["checkable"] and not c["doubtful"] and c["sound_state"]
    assert [x["damage"] for x in c["conditions"]] == [cr.WATER_LOOKS]


def _sound(text, quote, damage=(), words="", part="window", subject="the window glass"):
    r = cr.settle(text, kind="report", refs=["P26"], target=None,
                  data=_one(quote, "present", part=part, subject=subject, damage=damage, words=words))
    return r["claims"][0]


def test_a_sound_state_is_an_absence_statement():
    # 28 Nov dev: the reader filed "intact" as a present statement naming no damage, which a photo of broken glass
    # then "showed" by showing the glass
    c = _sound("The window glass is intact (Photo 26).", "The window glass is intact")
    assert c["assertion"] == "absent" and c["checkable"] and c["sound_state"]
    assert c["conditions"][0]["kind"] == "any" and set(c["conditions"][0]["damage"]) == set(cr.ANY_DAMAGE)
    c = _sound("The storage room floor is clean and clear (Photo 43).", "The storage room floor is clean and clear",
               part="floor", subject="the storage room floor")
    assert c["assertion"] == "absent" and [x["damage"] for x in c["conditions"]] == [
        ["water_staining", "soot_smoke_staining", "debris"], ["debris", "standing_water"]]
    c = _sound("The door is not damaged (Photo 26).", "The door is not damaged", damage=cr.ANY_DAMAGE, words="damaged",
               part="door", subject="the door")
    assert c["assertion"] == "absent" and c["checkable"] and not c["doubtful"]
    c = _sound("The door is not damaged by water (Photo 26).", "The door is not damaged by water", part="door",
               subject="the door")
    assert c["assertion"] == "absent" and c["conditions"][0]["damage"] == cr.WATER_LOOKS


def test_a_negated_or_figurative_sound_word_states_no_absence():
    c = _sound("The seal is not intact (Photo 26).", "The seal is not intact", part="other", subject="the seal")
    assert c["assertion"] == "present" and c["doubtful"] and not c["checkable"]  # not "the part is in view"
    c = _sound("Photo 26 gives a clear view of the window glass.", "a clear view of the window glass")
    assert c["assertion"] == "present" and c["checkable"] and not c.get("sound_state")
    c = _sound("Dry rot along the window frame (Photo 26).", "Dry rot along the window frame",
               damage=("other",), words="Dry rot", subject="the window frame")
    assert not c.get("sound_state")


@pytest.mark.parametrize("words, want", [
    ("The entire ceiling of the restroom is water stained", ("all", None)),
    ("The whole ceiling has peeled", ("all", None)),
    ("A small spot of mould on the ceiling", ("lt10", None)),
    ("A few spots of debris on the floor", ("lt10", None)),
    ("Possible microbial growth on the Furniture, Minor", (None, 1)),
    ("Broken bricks on the Roof, Severe", (None, 3)),
    ("Water staining on the Ceiling, Moderate", (None, 2)),
    ("The entire ceiling is badly stained", ("all", 3)),
    ("Mould covers about 30% of the visible ceiling", ("10_50", None)),
    ("Mould covers about 70% of the visible ceiling", ("50_90", None)),
    ("Black mould covers most of the wall", ("most", None)),
    ("Staining across almost the entire wall", ("most", None)),
    ("Moisture reading of 25% at the baseboard", (None, None)),  # a measurement, not an extent
    ("The entire ceiling has a small spot of staining", (None, None)),  # the words disagree: nothing stated
    ("Light brown staining under the light fixture", (None, None)),  # a colour and a fixture, not a severity
    ("Every photo shows staining on the ceiling", (None, None)),  # about the photos, not the ceiling
    ("Brown water stains on the ceiling", (None, None)),
])
def test_the_amount_is_read_from_the_texts_own_words(words, want):
    ext, sev, said = cr.amount_in(words)
    assert (ext, sev) == want
    assert bool(said) == (want != (None, None))


def test_an_amount_after_the_quote_belongs_to_its_clause():
    text = "Four stained ceiling tiles, heavily damaged."
    r = cr.settle(text, kind="caption", refs=["P9"], target="P9",
                  data=_one("Four stained ceiling tiles", part="ceiling", subject="the ceiling tiles", words="stained"))
    assert r["claims"][0]["severity"] == 3 and r["claims"][0]["amount_words"] == "heavily"
    row = "Broken glass on the Window, Severe."
    r = cr.settle(row, kind="damage_item", refs=["P9"], target="P9",
                  data=_one("Broken glass on the Window", part="window", subject="the window",
                            damage=("broken_shattered",), words="Broken glass"))
    assert r["claims"][0]["severity"] == 3


def test_the_amendments_apply_again_to_a_stored_reading():
    text = "The window glass is intact (Photo 26)."
    fresh = cr.settle(text, kind="report", refs=["P26"], target=None,
                      data=_one("The window glass is intact", "present", part="window", subject="the window glass",
                                damage=()))
    stored = {**fresh, "claims": [{k: v for k, v in c.items() if k not in ("amended", "sound_state")} | {
        "assertion": "present", "conditions": [], "checkable": True} for c in fresh["claims"]]}
    again = cr.amend_read(stored, text, "report")
    assert again["claims"][0]["assertion"] == "absent" and again["claims"][0]["conditions"] == fresh["claims"][0]["conditions"]
    assert cr.amend_read(again, text, "report") == again  # idempotent


def test_a_quote_not_in_the_text_is_dropped():
    r = cr.settle("Ceiling tiles at the vent.", kind="caption", refs=["P3"], target="P3",
                  data=_one("mould on the tiles", part="ceiling"))
    assert not r["claims"] and r["dropped"][0]["why"] == "the quote is not in the text"


def test_removed_material_is_a_state_a_photo_shows():
    text = "Drywall was removed from the lower wall."
    r = cr.settle(text, kind="report", refs=["P4"], target=None,
                  data=_one("Drywall was removed from the lower wall", "past_action", damage=(), subject="the lower wall"))
    (c,) = r["claims"]
    assert c["assertion"] == "present" and c["checkable"]
    assert any("missing_material" in x["damage"] for x in c["conditions"])


def test_what_the_inspector_could_not_document_is_not_checked():
    text = "We were unable to document any moisture in the wall cavity."
    r = cr.settle(text, kind="report", refs=["P5"], target=None,
                  data=_one("unable to document any moisture in the wall cavity", "absent", subject="the wall cavity",
                            damage=("wet_saturated_material",), words="moisture"))
    (c,) = r["claims"]
    assert c["not_documented"] and not c["checkable"]


def test_a_hedge_makes_a_statement_possible():
    text = "Possible mould on the baseboard."
    r = cr.settle(text, kind="report", refs=["P6"], target=None,
                  data=_one("Possible mould on the baseboard", part="baseboard_trim", subject="the baseboard",
                            damage=("possible_microbial_growth",), words="mould"))
    assert r["claims"][0]["assertion"] == "possible"


def test_each_photo_needs_the_texts_own_word_for_it():
    text = "Photos 3-5 show staining on the ceiling."
    r = cr.settle(text, kind="report", refs=["P3", "P4", "P5"], target=None,
                  data=_one("staining on the ceiling", part="ceiling", subject="the ceiling", words="staining",
                            scope="each", about="Photos 3-5"))
    (c,) = r["claims"]
    assert c["photos"] == ["P3", "P4", "P5"] and c["scope"] == "together"


# ---------------------------------------------------------------- the photo questions and their readout
def test_option_probs_reads_the_answer_tokens_alternatives():
    lp = [{"token": '{"', "top_logprobs": []}, {"token": "answer", "top_logprobs": []},
          {"token": '":', "top_logprobs": []}, {"token": ' "', "top_logprobs": []},
          {"token": "no", "top_logprobs": [{"token": "no", "logprob": -0.105}, {"token": "yes", "logprob": -2.303},
                                           {"token": "No", "logprob": -4.6}, {"token": "maybe", "logprob": -3.0}]}]
    p, top = option_probs(lp, ["yes", "no"], "no")
    assert p["no"] > 0.85 and abs(p["yes"] + p["no"] - 1) < 1e-3 and top[0]["token"] == "no"
    assert option_probs([{"token": "x"}], ["yes", "no"], "no") == ({}, [])


def test_v2_hides_the_stated_condition_in_a_new_place_each_order():
    cond = {"damage": ["water_staining"]}
    a, st_a, nd, cs = cc.v2_options(cond, 0, "seed")
    b, st_b, _, _ = cc.v2_options(cond, 1, "seed")
    assert (nd, cs) == ("D", "E") and st_a != st_b
    assert cc.DESCRIPTOR["water_staining"] in a["ABCDE".index(st_a)]
    assert cc.DESCRIPTOR["water_staining"] in b["ABCDE".index(st_b)]


# ---------------------------------------------------------------- the verdict rules
def yn(p):
    return {"answer": "yes" if p >= 0.5 else "no", "p": {"yes": p, "no": round(1 - p, 4)}}


def mc(stated, p_stated, p_none):
    p = {k: 0.0 for k in "ABCDE"}
    p[stated] = p_stated
    p["D"] += p_none
    p["E"] += round(1 - p_stated - p_none, 4)
    return {"p": p, "stated": stated, "no_damage": "D", "cannot_see": "E"}


def claim(**kw):
    base = {"quote": "Brown water stains on the ceiling", "assertion": "present", "part": "ceiling",
            "visual_subject": "the ceiling", "conditions": [{"damage": ["water_staining"], "kind": "look"}],
            "checkable": True, "scope": "one", "extent": None, "severity": None}
    return {**base, **kw}


def answers(v3=(0.02, 0.03), st=(0.01, 0.02), nd=(0.9, 0.9), v3c=0.05, v4=None):
    cond = {"v2": [mc("A", st[0], nd[0]), mc("B", st[1], nd[1])], "v3": [yn(x) for x in v3]}
    if v3c is not None:
        cond["v3c"] = yn(v3c)
        cond["v2c"] = mc("A", st[0], nd[0])
    if v4 is not None:
        cond["v4"] = v4
    return {"conds": [cond], "c0": yn(0.5)}


SUBJ = {"v1": yn(0.99), "v1b": {"p": {"A": 0.01, "B": 0.3, "C": 0.69}}, "v1c": yn(0.95)}
SECOND_NO = {"v1": yn(0.95), "conds": [{"v3": yn(0.05)}]}
SECOND_YES = {"v1": yn(0.95), "conds": [{"v3": yn(0.95)}]}
EV_CLEAN = {"group": "context", "kept": [], "unsure": [], "dropped": []}


def test_a_statement_kept_out_of_the_check_is_not_checked():
    assert cc.settle_claim(claim(checkable=False, why_not="a cause"), None, None, None)["verdict"] == "not_checked"


def test_a_part_out_of_view_is_never_a_flag():
    r = cc.settle_claim(claim(), answers(), {**SUBJ, "v1": yn(0.05)}, EV_CLEAN, second=SECOND_NO)
    assert r["verdict"] == "not_in_photo"


def test_shown_damage_supports_the_statement():
    r = cc.settle_claim(claim(), answers(v3=(0.97, 0.93), st=(0.9, 0.8), nd=(0.05, 0.05), v3c=0.9), SUBJ, EV_CLEAN)
    assert r["verdict"] == "supported"


def test_the_close_look_never_overrides_a_whole_photo_no():
    # 28 Nov dev: the crop alone "saw" heavy rust on clean stainless doors that both v3 wordings and v2 denied
    denied = answers(v3=(0.59, 0.0), st=(0.0, 0.0), nd=(0.9, 0.9), v3c=0.95)
    assert cc.settle_claim(claim(), denied, SUBJ, EV_CLEAN)["verdict"] == "cannot_tell"
    # a collapse the multiple choice files under a confuser, but both wordings and the close look see
    agreed = answers(v3=(0.99, 0.98), st=(0.1, 0.1), nd=(0.05, 0.05), v3c=0.99)
    assert cc.settle_claim(claim(), agreed, SUBJ, EV_CLEAN)["verdict"] == "supported"


def test_a_flag_needs_every_signal_to_agree():
    full = cc.settle_claim(claim(), answers(), SUBJ, EV_CLEAN, second=SECOND_NO)
    assert full["verdict"] == "not_supported"
    assert cc.settle_claim(claim(), answers(), SUBJ, EV_CLEAN, second=None)["verdict"] == "cannot_tell"
    assert cc.settle_claim(claim(), answers(v3c=None), SUBJ, EV_CLEAN, second=SECOND_NO)["verdict"] == "cannot_tell"
    assert cc.settle_claim(claim(), answers(), SUBJ, EV_CLEAN, second=SECOND_YES)["verdict"] == "cannot_tell"
    near = answers(v3=(0.02, 0.09))  # within the margin of the 0.10 bar
    assert cc.settle_claim(claim(), near, SUBJ, EV_CLEAN, second=SECOND_NO)["verdict"] == "cannot_tell"


def test_photo_v5_evidence_blocks_a_flag():
    look = {**EV_CLEAN, "group": "look"}
    assert cc.settle_claim(claim(), answers(), SUBJ, look, second=SECOND_NO)["verdict"] == "cannot_tell"
    peel = {**EV_CLEAN, "kept": [{"part": "ceiling", "type": "delamination_peeling", "box": [0, 0, 1, 1]}]}
    assert cc.settle_claim(claim(), answers(), SUBJ, peel, second=SECOND_NO)["verdict"] == "cannot_tell"
    stain = {**EV_CLEAN, "kept": [{"part": "ceiling", "type": "water_staining", "box": [0, 0, 1, 1]}]}
    assert cc.settle_claim(claim(), answers(), SUBJ, stain, second=SECOND_NO)["verdict"] == "supported"


@pytest.mark.parametrize("kw", [{"assertion": "possible"}, {"from_context": True}, {"merged_caption": True},
                                {"domain": True}])
def test_a_statement_that_may_only_be_shown_to_fit_is_never_flagged(kw):
    assert cc.settle_claim(claim(**kw), answers(), SUBJ, EV_CLEAN, second=SECOND_NO)["verdict"] == "cannot_tell"


def test_an_absence_statement_is_flagged_only_on_a_plain_sighting():
    absent = claim(assertion="absent", quote="No water staining on the ceiling")
    # v3 0.96, not 0.95 (29 Nov review): an absence flag now keeps the 0.05 margin around its thresholds, and in floats
    # 0.95 - 0.90 is 0.0499..., inside the margin of abs_flag_v3 0.90
    seen = answers(v3=(0.97, 0.96), st=(0.9, 0.9), nd=(0.02, 0.02), v3c=0.95)
    assert cc.settle_claim(absent, seen, SUBJ, EV_CLEAN, second=SECOND_YES)["verdict"] == "not_supported"
    assert cc.settle_claim({**absent, "not_documented": True}, seen, SUBJ, EV_CLEAN,
                           second=SECOND_YES)["verdict"] == "cannot_tell"
    assert cc.settle_claim(absent, seen, SUBJ, EV_CLEAN, second=SECOND_NO)["verdict"] == "cannot_tell"
    clear = answers(v3=(0.02, 0.03), st=(0.01, 0.01), nd=(0.9, 0.9))
    assert cc.settle_claim(absent, clear, SUBJ, EV_CLEAN)["verdict"] == "consistent"


def _v4(levels):
    """v4 answers that put these probabilities on amount levels 0-4, in both orders."""
    out = []
    for rev in (False, True):
        order = list(range(5))[::-1] if rev else list(range(5))
        out.append({"p": {"ABCDE"[i]: levels[k] for i, k in enumerate(order)}, "order": order})
    return out


def test_much_less_damage_than_the_text_says_is_a_partly_note_never_a_flag():
    shown = dict(v3=(0.97, 0.93), st=(0.9, 0.8), nd=(0.05, 0.05), v3c=0.9)
    small = _v4([0.0, 0.7, 0.25, 0.05, 0.0])
    r = cc.settle_claim(claim(extent="all"), answers(**shown, v4=small), SUBJ, EV_CLEAN)
    assert r["verdict"] == "partly_supported" and "much less" in r["why"]
    assert cc.settle_claim(claim(extent="lt10"), answers(**shown, v4=small), SUBJ, EV_CLEAN)["verdict"] == "supported"
    big = _v4([0.0, 0.0, 0.05, 0.45, 0.5])
    assert cc.settle_claim(claim(severity=1), answers(**shown, v4=big), SUBJ, EV_CLEAN)["verdict"] == "supported"
    assert cc.settle_claim(claim(extent="lt10"), answers(**shown, v4=big), SUBJ,
                           EV_CLEAN)["verdict"] == "partly_supported"


@pytest.mark.parametrize("scope,assertion,per,want", [
    ("together", "present", {"P1": "supported", "P2": "not_supported", "P3": "not_in_photo"}, "set_supported"),
    ("together", "present", {"P1": "not_supported", "P2": "not_in_photo"}, "set_not_supported"),
    ("together", "present", {"P1": "not_supported", "P2": "cannot_tell"}, "set_cannot_tell"),
    ("each", "present", {"P1": "supported", "P2": "not_supported"}, "set_not_supported"),
    ("each", "present", {"P1": "supported", "P2": "supported"}, "set_supported"),
    ("together", "absent", {"P1": "consistent", "P2": "not_supported"}, "set_not_supported"),
    ("together", "absent", {"P1": "consistent", "P2": "not_in_photo"}, "set_supported"),
    ("together", "absent", {"P1": "not_checked", "P2": "not_checked"}, "not_checked"),
])
def test_a_statement_about_a_set_of_photos(scope, assertion, per, want):
    assert cc.settle_set({"scope": scope, "assertion": assertion}, per) == want


# ---------------------------------------------------------------- critique items, 28 Nov 2026 (second pass)
def test_an_elevator_scene_never_flags_even_when_the_part_is_a_plain_floor():
    """Critique item 4: the domain lock follows the scene ("the floor" of a car), not only the part's own words."""
    floor = claim(part="floor", visual_subject="the floor", quote="Water spotting on the floor")
    car = {**EV_CLEAN, "quick_subject": "inside an elevator car", "subject": "elevator interior"}
    assert cc.scene_domain(car) and not cc.scene_domain(EV_CLEAN)
    assert cc.settle_claim(floor, answers(), SUBJ, EV_CLEAN, second=SECOND_NO)["verdict"] == "not_supported"
    r = cc.settle_claim(floor, answers(), SUBJ, car, second=SECOND_NO)
    assert r["verdict"] == "cannot_tell" and r["signals"]["domain"] is True
    shown = answers(v3=(0.97, 0.93), st=(0.9, 0.8), nd=(0.05, 0.05), v3c=0.9)
    assert cc.settle_claim(floor, shown, SUBJ, car)["verdict"] == "supported"  # it may still fit
    off = {**cc.TH, "use_v5": False}  # rungs that skip photo-v5's boxes still lock the scene
    assert cc.settle_claim(floor, answers(), SUBJ, car, off, second=SECOND_NO)["verdict"] == "cannot_tell"


def test_a_quick_look_that_saw_damage_no_box_marks_blocks_flags_and_nothing_seen():
    """Critique item 5, also after a reviewer dismissed every box (the stored group may still say "damage")."""
    unboxed = {**EV_CLEAN, "group": "damage", "quick": "yes", "kept": []}
    assert cc.settle_claim(claim(), answers(), SUBJ, unboxed, second=SECOND_NO)["verdict"] == "cannot_tell"
    absent = claim(assertion="absent", quote="No water staining on the ceiling")
    clear = answers(v3=(0.02, 0.03), st=(0.01, 0.01), nd=(0.9, 0.9))
    assert cc.settle_claim(absent, clear, SUBJ, EV_CLEAN)["verdict"] == "consistent"
    assert cc.settle_claim(absent, clear, SUBJ, unboxed)["verdict"] == "cannot_tell"


def test_a_no_damage_flag_needs_the_second_model_even_with_a_photo_v5_box():
    """Critique item 2: photo-v5's damage type never stands in for the independent second look."""
    absent = claim(assertion="absent", quote="No water staining on the ceiling")
    seen = answers(v3=(0.97, 0.96), st=(0.9, 0.9), nd=(0.02, 0.02), v3c=0.95)  # 0.96: outside the margin (29 Nov)
    boxed = {**EV_CLEAN, "group": "damage", "kept": [{"part": "ceiling", "type": "water_staining", "box": [0, 0, 1, 1]}]}
    assert cc.settle_claim(absent, seen, SUBJ, boxed, second=None)["verdict"] == "cannot_tell"
    assert cc.settle_claim(absent, seen, SUBJ, boxed, second=SECOND_NO)["verdict"] == "cannot_tell"
    assert cc.settle_claim(absent, seen, SUBJ, boxed, second=SECOND_YES)["verdict"] == "not_supported"


def test_the_proof_lists_the_answers_in_plain_words_without_the_files_words():
    c = claim(quote="Brown water stains on the ceiling over the bar")
    a = answers()
    for i, x in enumerate(a["conds"][0]["v2"]):
        x["lines"] = ["A) brown, yellow or dark stains, spots, rings or streaks", "B) peeling", "C) soot",
                      "D) no damage or marks", "E) cannot see it clearly"] if i == 0 else \
                     ["A) brown, yellow or dark stains, spots, rings or streaks", "B) soot", "C) peeling",
                      "D) no damage or marks", "E) cannot see it clearly"]
    res = cc.settle_claim(c, a, SUBJ, EV_CLEAN, second=SECOND_NO)
    content = {**c, "subject": c["visual_subject"], "answers": {"photo": a, "subject": SUBJ, "second": SECOND_NO},
               "result_conditions": res["conditions"]}
    lines = cc.proof(content)
    qs = [x["q"] for x in lines]
    assert qs[0] == "Is the ceiling in view?" and lines[0]["a"] == "Yes"
    assert any(x["a"] == "no damage or marks" for x in lines)  # v2's best option, averaged over both orders
    assert "A second model, the same question" in qs
    assert lines[-1] == {"q": "Photo reading (photo-v5)", "a": "no damage of this kind boxed on the part", "p": None}
    assert not any("bar" in x["q"] or "water" in x["q"].lower() for x in lines)  # no file words, no cause


# ---------------------------------------------------------------- G14: no photo prompt carries the file's words
class _Recorder:
    """A stand-in provider: records every prompt, answers the first option (and an empty box)."""

    def __init__(self):
        self.prompts: list[str] = []

    def probe(self, *, model, prompt, options, images=None, task="probe", **kw):
        self.prompts.append(prompt)
        p = {o: (0.9 if i == 0 else 0.1 / max(1, len(options) - 1)) for i, o in enumerate(options)}
        return {"answer": options[0], "p": p, "top": []}, {"prompt_tokens": 10}

    def chat_json(self, *, model, system, prompt, schema=None, images=None, task="", **kw):
        self.prompts.append(prompt)
        return {"box_2d": [100, 100, 600, 600]}, {"prompt_tokens": 10}


_CAUSE_OR_PARTY = re.compile(r"\b(?:caus\w*|due|because|result\w*|leak\w*|flood\w*|storm|hail|wind|burst|fire|"
                             r"report\w*|stated|said|according|insured|tenant|adjuster|inspector|claim\w*)\b", re.I)
_NEGATION = re.compile(r"\b(?:no|not|none|never|without|nothing|n't)\b", re.I)


def test_no_photo_prompt_carries_the_files_words_a_negation_a_cause_or_a_number():
    import io as _io

    from PIL import Image

    buf = _io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(buf, format="PNG")
    texts = [("No water staining is visible on the elevator doors (Photo 1).", "report", ["P1"], None,
              _one("No water staining is visible on the elevator doors", "absent", "door", "the elevator doors",
                   words="water staining", about="Photo 1")),
             ("Photo 3: Heavy rust on the pit buffer caused by the 12 March flood.", "caption", ["P3"], "P3",
              _one("Heavy rust on the pit buffer", "present", "elevator", "the pit buffer", damage=("rust_corrosion",),
                   words="heavy rust", severity="severe")),
             ("Brown water stains over about 40% of the ceiling, per the tenant.", "report", ["P2"], "P2",
              _one("Brown water stains over about 40% of the ceiling", "present", "ceiling", "the ceiling",
                   words="brown water stains", extent="about 40%"))]
    rec = _Recorder()
    claims = []
    for text, kind, refs, target, data in texts:
        claims += [c for c in cr.settle(text, kind=kind, refs=refs, target=target, data=data)["claims"]
                   if c.get("checkable")]
    assert len(claims) == 3
    cc.ask_photo(buf.getvalue(), claims, prov=rec)
    assert len(rec.prompts) > 20
    # the fixed parts every question shares (answer formats, the not-damage list, the box format) and the options
    fixed = (cc.NOT_DAMAGE, "Answer yes or no.", "Answer with the letter.", "If it is not in the photo, give [0, 0, 0, 0].",
             "as box_2d [x1, y1, x2, y2] on a 0-1000 scale")
    for p in rec.prompts:
        stem = p
        for f in fixed:
            stem = stem.replace(f, "")
        stem = "\n".join(ln for ln in stem.splitlines() if not re.match(r"^[A-E]\) ", ln))
        assert not re.search(r"\d", stem), p
        assert not _CAUSE_OR_PARTY.search(p), p
        assert not _NEGATION.search(stem), p
        for c in claims:  # the file's condition words never reach a question (only the fixed descriptors do)
            for w in (x.get("words") or "" for x in c.get("conditions") or []):
                assert not w or w.lower() not in p.lower() or w.lower() in " ".join(cc.DESCRIPTOR.values()), p
    with_c0 = _Recorder()
    cc.ask_photo(buf.getvalue(), claims[:1], prov=with_c0, locate=False, baseline=True)
    assert any("No water staining is visible on the elevator doors" in p for p in with_c0.prompts)  # eval only
