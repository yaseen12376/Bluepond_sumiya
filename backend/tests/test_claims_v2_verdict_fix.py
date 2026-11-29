"""claims-v2 verdict rules, 29 Nov 2026 review fixes (claim_check.settle_claim / settle_set / v2_options / proof /
observed_text): each finding's failure scenario as hand-made answers, with the corrected verdict. Pure: no model."""
from __future__ import annotations

import itertools
import random

import pytest

from app.eval import claim_check as ev
from app.vision import claim_check as cc
from app.vision import claim_reader as cr


# ---------------------------------------------------------------- hand-made answers
def yn(p):
    return {"answer": "yes" if p >= 0.5 else "no", "p": {"yes": p, "no": round(1 - p, 4)}}


def mc(stated, p_stated, p_none):
    p = {k: 0.0 for k in "ABCDE"}
    p[stated] = p_stated
    p["D"] += p_none
    p["E"] += round(1 - p_stated - p_none, 4)
    return {"p": p, "stated": stated, "no_damage": "D", "cannot_see": "E"}


def cond_ans(v3=(0.02, 0.03), st=(0.01, 0.02), nd=(0.9, 0.9), v3c=0.05, v4=None):
    c = {"v2": [mc("A", st[0], nd[0]), mc("B", st[1], nd[1])], "v3": [yn(x) for x in v3]}
    if v3c is not None:
        c["v3c"] = yn(v3c)
        c["v2c"] = mc("A", st[0], nd[0])
    if v4 is not None:
        c["v4"] = v4
    return c


def answers(*conds):
    return {"conds": list(conds) or [cond_ans()], "c0": None}


NO = dict()  # every question says no (cond_ans' defaults)
SEEN = dict(v3=(0.97, 0.96), st=(0.95, 0.93), nd=(0.02, 0.02), v3c=0.96)  # plainly seen, outside every margin
CLEAR = dict(v3=(0.02, 0.03), st=(0.01, 0.01), nd=(0.9, 0.9))
UNCLEAR = dict(v3=(0.5, 0.45), st=(0.3, 0.3), nd=(0.3, 0.3), v3c=0.5)

SUBJ = {"v1": yn(0.99), "v1b": {"p": {"A": 0.01, "B": 0.3, "C": 0.69}}, "v1c": yn(0.95)}
OUT_OF_VIEW = {**SUBJ, "v1": yn(0.05)}
SECOND_NO = {"v1": yn(0.95), "conds": [{"v3": yn(0.05)}]}
SECOND_YES = {"v1": yn(0.95), "conds": [{"v3": yn(0.95)}]}
# a room photo whose photo-v5 scene and subjects name nothing locked
ROOM = {"group": "context", "kept": [], "unsure": [], "dropped": [], "scene": "room",
        "subject": "a living room wall", "quick_subject": "a room with a door"}


def claim(**kw):
    base = {"quote": "Brown water stains on the ceiling", "assertion": "present", "part": "ceiling",
            "visual_subject": "the ceiling", "conditions": [{"damage": ["water_staining"], "kind": "look"}],
            "checkable": True, "scope": "one", "extent": None, "severity": None, "domain": False, "hedged": False}
    return {**base, **kw}


ABSENT = claim(assertion="absent", quote="No water staining on the ceiling")


def verdict(c, ans, subj=SUBJ, ev5=ROOM, second=None, th=cc.TH):
    return cc.settle_claim(c, ans, subj, ev5, th, second)["verdict"]


def test_the_check_version_moved_on():
    assert cc.VERSION == "check-2"  # stored verdicts of check-1 are re-run (services/claims_check fingerprint)


# ---------------------------------------------------------------- verdict[0]: the domain lock by part and scene
@pytest.mark.parametrize("quote, part, subject, damage", [
    ("Scorch marks on the outlet cover", "electrical", "the outlet cover", "burn_char"),
    ("Rust on the pump housing", "equipment", "the pump housing", "rust_corrosion"),
    ("Burn marks around the light switch", "electrical", "the light switch", "burn_char"),
    ("Water spotting on the operating panel", "elevator", "the operating panel", "water_staining"),
])
def test_an_electrical_equipment_or_elevator_part_never_flags(quote, part, subject, damage):
    # the reader's domain words missed it (domain False) and the photo is a room: the part alone locks it
    c = claim(quote=quote, part=part, visual_subject=subject, conditions=[{"damage": [damage], "kind": "look"}])
    r = cc.settle_claim(c, answers(), SUBJ, ROOM, second=SECOND_NO)
    assert r["verdict"] == "cannot_tell" and r["signals"]["domain"] is True
    # the lock is the only thing holding it back: the G11 probe (domain flags on) counts it
    assert verdict(c, answers(), second=SECOND_NO, th={**cc.TH, "domain_flags": True}) == "not_supported"
    assert verdict(c, answers(cond_ans(**SEEN))) == "supported"  # it may still fit


def test_an_everyday_part_on_a_room_photo_still_flags():
    r = cc.settle_claim(claim(), answers(), SUBJ, ROOM, second=SECOND_NO)
    assert r["verdict"] == "not_supported" and r["signals"]["domain"] is False


def test_photo_v5s_equipment_scene_locks_every_statement_on_the_photo():
    # subjects that name no locked word: the scene alone locks it
    box = {**ROOM, "scene": "equipment", "subject": "a white box on a wall", "quick_subject": "a grey cabinet"}
    assert cc.scene_domain(box) and not cc.scene_domain(ROOM)
    wall = claim(part="wall", visual_subject="the wall", quote="Brown stains on the wall")
    r = cc.settle_claim(wall, answers(), SUBJ, box, second=SECOND_NO)
    assert r["verdict"] == "cannot_tell" and r["signals"]["domain"] is True
    # rungs that skip photo-v5's boxes still lock the scene
    assert verdict(wall, answers(), ev5=box, second=SECOND_NO, th={**cc.TH, "use_v5": False}) == "cannot_tell"


@pytest.mark.parametrize("subject, locked", [
    ("wall outlet next to a door", True), ("white electrical panel", True), ("open breaker panel", True),
    ("a panelboard with its cover off", True), ("duplex receptacle", True), ("light switch on a wall", True),
    ("corroded bus bars", True), ("copper busbar", True), ("gas furnace", True), ("boiler room", True),
    ("sump pump in a pit", True), ("air compressor", True), ("elevator machinery", True),
    ("ceiling panels", False), ("wood panel wall", False), ("a stained acoustic panel", False),
    ("wood paneling", False), ("living room", False), ("kitchen cabinets", False), ("a room with a door", False)])
def test_the_scene_lock_words_name_electrical_and_machinery_scenes_but_no_bare_panel(subject, locked):
    assert cc.scene_domain({"subject": subject}) is locked
    assert cc.scene_domain({"quick_subject": subject}) is locked


# ---------------------------------------------------------------- verdict[1]: hedged statements never flag
@pytest.mark.parametrize("quote, subject, part, damage", [
    ("The subfloor appears to be dry", "the subfloor", "floor", cr.WATER_LOOKS),
    ("The ceiling is likely intact", "the ceiling", "ceiling", cr.ANY_DAMAGE),
    ("The cabinets may be undamaged", "the cabinets", "cabinet_counter", cr.ANY_DAMAGE),
    ("Possibly no mould on the ceiling tiles", "the ceiling tiles", "ceiling", ["possible_microbial_growth"]),
])
def test_a_hedged_absence_statement_is_never_flagged(quote, subject, part, damage):
    c = claim(assertion="absent", hedged=True, quote=quote, visual_subject=subject, part=part,
              conditions=[{"damage": list(damage), "kind": "look"}])
    assert verdict(c, answers(cond_ans(**SEEN)), second=SECOND_YES) == "cannot_tell"
    # unhedged, the same statement is flagged on these answers ...
    assert verdict({**c, "hedged": False}, answers(cond_ans(**SEEN)), second=SECOND_YES) == "not_supported"
    # ... and hedged it may still show "Nothing seen"
    assert verdict(c, answers(cond_ans(**CLEAR))) == "consistent"


def test_could_not_confirm_is_never_flagged():
    c = claim(assertion="absent", quote="We could not confirm the subfloor was dry", visual_subject="the subfloor",
              part="floor", conditions=[{"damage": list(cr.WATER_LOOKS), "kind": "substance"}])
    for kw in ({"hedged": True}, {"not_documented": True}):
        assert verdict({**c, **kw}, answers(cond_ans(**SEEN)), second=SECOND_YES) == "cannot_tell"
    kept_out = {**c, "not_documented": True, "checkable": False, "why_not": "says what the inspector could document"}
    assert verdict(kept_out, answers(cond_ans(**SEEN)), second=SECOND_YES) == "not_checked"


def test_a_hedged_present_statement_is_never_flagged():
    c = claim(hedged=True, quote="The ceiling appears to be stained")
    assert verdict(c, answers(), second=SECOND_NO) == "cannot_tell"
    assert verdict(c, answers(cond_ans(**SEEN))) == "supported"


# ---------------------------------------------------------------- verdict[3]: a set, condition by condition
TWO = claim(quote="rust and peeling paint on the door", part="door", visual_subject="the door", scope="together",
            photos=["P3", "P4"], conditions=[{"damage": ["rust_corrosion"], "kind": "look"},
                                             {"damage": ["delamination_peeling"], "kind": "look"}])


def _sec(*p):
    return {"v1": yn(0.95), "conds": [{"v3": yn(x)} for x in p]}


def _per(**res):
    """({photo: verdict}, {photo: condition results}) from settle_claim results."""
    return ({k: r["verdict"] for k, r in res.items()},
            {k: [x["result"] for x in r.get("conditions") or []] for k, r in res.items()})


def test_a_together_statement_whose_conditions_are_shown_by_different_photos_is_shown_by_the_set():
    # "Photos 3-4 show rust and peeling paint on the door": photo 3 shows the rust, photo 4 the peeling
    r3 = cc.settle_claim(TWO, answers(cond_ans(**SEEN), cond_ans(**NO)), SUBJ, ROOM, second=_sec(0.95, 0.05))
    r4 = cc.settle_claim(TWO, answers(cond_ans(**NO), cond_ans(**SEEN)), SUBJ, ROOM, second=_sec(0.05, 0.95))
    assert r3["verdict"] == r4["verdict"] == "not_supported"
    per, per_cond = _per(P3=r3, P4=r4)
    assert per_cond == {"P3": ["shown", "differs"], "P4": ["differs", "shown"]}
    assert cc.settle_set(TWO, per, per_cond) == "set_supported"
    # the app passes only the scope and the assertion: the number of conditions comes from the results
    assert cc.settle_set({"scope": "together", "assertion": "present"}, per, per_cond) == "set_supported"


def test_a_together_statement_shown_condition_by_condition_through_unclear_photos_is_shown():
    r3 = cc.settle_claim(TWO, answers(cond_ans(**SEEN), cond_ans(**UNCLEAR)), SUBJ, ROOM)
    r4 = cc.settle_claim(TWO, answers(cond_ans(**UNCLEAR), cond_ans(**SEEN)), SUBJ, ROOM)
    assert r3["verdict"] == r4["verdict"] == "partly_supported"
    assert cc.settle_set(TWO, *_per(P3=r3, P4=r4)) == "set_supported"


def _v4(levels):
    out = []
    for rev in (False, True):
        order = list(range(5))[::-1] if rev else list(range(5))
        out.append({"p": {"ABCDE"[i]: levels[k] for i, k in enumerate(order)}, "order": order})
    return out


def test_a_photo_partly_only_on_the_amount_shows_the_set():
    whole = claim(scope="together", extent="all", photos=["P1", "P2"], quote="the entire ceiling is stained")
    small = cond_ans(**SEEN, v4=_v4([0.0, 0.7, 0.25, 0.05, 0.0]))
    r1 = cc.settle_claim(whole, answers(small), SUBJ, ROOM)
    r2 = cc.settle_claim(whole, answers(), OUT_OF_VIEW, ROOM)
    assert (r1["verdict"], r2["verdict"]) == ("partly_supported", "not_in_photo")
    assert cc.settle_set(whole, *_per(P1=r1, P2=r2)) == "set_supported"


def test_a_set_still_differs_when_some_condition_is_shown_by_no_listed_photo():
    one = claim(scope="together", photos=["P1", "P2"])
    r1 = cc.settle_claim(one, answers(), SUBJ, ROOM, second=SECOND_NO)
    r2 = cc.settle_claim(one, answers(), OUT_OF_VIEW, ROOM)
    assert cc.settle_set(one, *_per(P1=r1, P2=r2)) == "set_not_supported"
    # rust shown, peeling seen nowhere though the door is in clear view in both photos
    r3 = cc.settle_claim(TWO, answers(cond_ans(**SEEN), cond_ans(**NO)), SUBJ, ROOM, second=_sec(0.95, 0.05))
    r4 = cc.settle_claim(TWO, answers(cond_ans(**NO), cond_ans(**NO)), SUBJ, ROOM, second=_sec(0.05, 0.05))
    assert cc.settle_set(TWO, *_per(P3=r3, P4=r4)) == "set_not_supported"
    # rust shown, peeling unclear: no flag, and not shown either
    r5 = cc.settle_claim(TWO, answers(cond_ans(**SEEN), cond_ans(**UNCLEAR)), SUBJ, ROOM)
    r6 = cc.settle_claim(TWO, answers(), OUT_OF_VIEW, ROOM)
    assert cc.settle_set(TWO, *_per(P3=r5, P4=r6)) == "set_cannot_tell"


def test_each_photo_and_absence_sets_keep_their_rules():
    r3 = cc.settle_claim(TWO, answers(cond_ans(**SEEN), cond_ans(**NO)), SUBJ, ROOM, second=_sec(0.95, 0.05))
    r4 = cc.settle_claim(TWO, answers(cond_ans(**NO), cond_ans(**SEEN)), SUBJ, ROOM, second=_sec(0.05, 0.95))
    assert cc.settle_set({**TWO, "scope": "each"}, *_per(P3=r3, P4=r4)) == "set_not_supported"
    absent = {**ABSENT, "scope": "together"}
    a1 = cc.settle_claim(absent, answers(cond_ans(**CLEAR)), SUBJ, ROOM)
    a2 = cc.settle_claim(absent, answers(cond_ans(**SEEN)), SUBJ, ROOM, second=SECOND_YES)
    assert (a1["verdict"], a2["verdict"]) == ("consistent", "not_supported")
    assert cc.settle_set(absent, *_per(P1=a1, P2=a2)) == "set_not_supported"
    assert cc.settle_set(absent, *_per(P1=a1, P2=cc.settle_claim(absent, answers(), OUT_OF_VIEW, ROOM))) == \
        "set_supported"


# ---------------------------------------------------------------- verdict[4]: the absence flag's guards
def test_an_absence_flag_keeps_the_margin_around_every_threshold():
    # TH: vis 0.85, abs_flag_v3 0.90, abs_flag_v2 0.85, abs_crop_v3 0.90, second_abs_v3 0.80, margin 0.05
    border = answers(cond_ans(v3=(0.91, 0.92), st=(0.86, 0.87), nd=(0.02, 0.02), v3c=0.91))
    assert verdict(ABSENT, border, {**SUBJ, "v1": yn(0.86)}, second=_sec(0.81)) == "cannot_tell"
    strong = answers(cond_ans(**SEEN))
    assert verdict(ABSENT, strong, second=SECOND_YES) == "not_supported"  # outside every margin: a flag
    # each borderline value alone holds the flag back
    assert verdict(ABSENT, strong, {**SUBJ, "v1": yn(0.86)}, second=SECOND_YES) == "cannot_tell"
    assert verdict(ABSENT, answers(cond_ans(**{**SEEN, "v3": (0.97, 0.92)})), second=SECOND_YES) == "cannot_tell"
    assert verdict(ABSENT, answers(cond_ans(**{**SEEN, "st": (0.95, 0.87)})), second=SECOND_YES) == "cannot_tell"
    # the mirror case on a present statement (its rule always had the margin)
    assert verdict(claim(), answers(), {**SUBJ, "v1": yn(0.86)}, second=SECOND_NO) == "cannot_tell"


def test_an_absence_flag_needs_the_close_look_and_the_second_model_to_see_the_part():
    strong = answers(cond_ans(**SEEN))
    not_the_part = {**SUBJ, "v1c": yn(0.02)}  # the crop is not the ceiling
    assert verdict(ABSENT, strong, not_the_part, second=SECOND_YES) == "cannot_tell"
    blind = {"v1": yn(0.02), "conds": [{"v3": yn(0.95)}]}  # the second model does not see the ceiling
    assert verdict(ABSENT, strong, second=blind) == "cannot_tell"
    # the present flag has always needed both
    assert verdict(claim(), answers(), not_the_part, second=SECOND_NO) == "cannot_tell"
    assert verdict(claim(), answers(), second={"v1": yn(0.02), "conds": [{"v3": yn(0.05)}]}) == "cannot_tell"


# ---------------------------------------------------------------- eval[1]: absence flags always need the second model
@pytest.mark.parametrize("layer", list(ev.LAYERS))
def test_an_absence_flag_needs_the_second_model_whatever_the_layers(layer):
    th = {**cc.TH, **ev.LAYERS[layer]}
    strong = answers(cond_ans(**SEEN))
    assert verdict(ABSENT, strong, second=None, th=th) == "cannot_tell"
    assert verdict(ABSENT, strong, second=SECOND_NO, th=th) == "cannot_tell"
    assert verdict(ABSENT, strong, second=SECOND_YES, th=th) == "not_supported"
    # present flags follow the layer choice
    assert verdict(claim(), answers(), second=None, th=th) == ("cannot_tell" if th["require_second"] else "not_supported")


def test_the_layer_choice_never_sets_the_absence_second_look():
    assert cc.TH["abs_require_second"] is True and cc.TH["collect_second"] is True
    assert not any("abs_require_second" in v for v in ev.LAYERS.values()) and "abs_require_second" not in ev.GRID
    off = {**cc.TH, "require_second": False, "abs_require_second": False}  # only both keys off turn it off
    assert verdict(ABSENT, answers(cond_ans(**SEEN)), second=None, th=off) == "not_supported"
    # never looser than before: with require_second on, the absence flag needs the second model whatever this key says
    assert verdict(ABSENT, answers(cond_ans(**SEEN)), second=None, th={**off, "require_second": True}) == "cannot_tell"


# ---------------------------------------------------------------- verdict[6]: five v2 options, letters as printed
WATER3 = {"damage": ["water_staining", "possible_microbial_growth", "delamination_peeling"]}


@pytest.mark.parametrize("cond", [WATER3, {"damage": ["standing_water", "water_staining", "wet_saturated_material"]},
                                  {"damage": ["water_staining"]}, {"damage": list(cr.ANY_DAMAGE)}])
@pytest.mark.parametrize("seed", ["a", "b", "c", "No staining, mould or peeling on the ceiling|0"])
def test_v2_always_prints_five_options_whose_letters_match(cond, seed):
    a = cc.v2_options(cond, 0, seed)
    b = cc.v2_options(cond, 1, seed)
    stated_text = cc.cond_text(cond)
    for lines, st, nd, cs in (a, b):
        assert [x[0] for x in lines] == list("ABCDE")
        assert lines["ABCDE".index(st)] == f"{st}) {stated_text}"
        assert lines["ABCDE".index(nd)] == f"{nd}) {cc.NO_DAMAGE_TEXT}"
        assert lines["ABCDE".index(cs)] == f"{cs}) {cc.CANNOT_SEE_TEXT}"
        assert cc.v2_letters({"lines": lines}, stated_text) == (st, nd, cs)
    assert a[0] != b[0] and a[1] != b[1]  # two orders, never the same one twice


def test_v2_options_for_every_condition_of_up_to_three_types():
    for n in (1, 2, 3):
        for combo in itertools.permutations(cc.DESCRIPTOR, n):
            cond = {"damage": list(combo)}
            a, st_a, nd, cs = cc.v2_options(cond, 0, "seed")
            b, st_b, _, _ = cc.v2_options(cond, 1, "seed")
            assert len(a) == len(b) == 5 and (nd, cs) == ("D", "E") and st_a != st_b, combo
            texts = [x[3:] for x in a[:3]]
            own = {cc.DESCRIPTOR[t] for t in combo}
            assert len(set(texts)) == 3 and not own & (set(texts) - {cc.cond_text(cond)}), combo


def _four(stated_first: bool, p: dict) -> dict:
    """A v2 answer as check-1 stored it for a condition left with one confuser: four printed options (C no damage,
    D cannot see) under stored letters that said D and E."""
    s, soot = cc.cond_text(WATER3), cc.DESCRIPTOR["soot_smoke_staining"]
    texts = ([s, soot] if stated_first else [soot, s]) + [cc.NO_DAMAGE_TEXT, cc.CANNOT_SEE_TEXT]
    return {"answer": max(p, key=p.get), "p": dict(p), "stated": "A" if stated_first else "B", "no_damage": "D",
            "cannot_see": "E", "lines": [f"{k}) {t}" for k, t in zip("ABCD", texts)]}


P_NO_DAMAGE = {"A": 0.02, "B": 0.02, "C": 0.9, "D": 0.05, "E": 0.01}
P_CANNOT_SEE = {"A": 0.02, "B": 0.02, "C": 0.05, "D": 0.9, "E": 0.01}


def test_a_stored_four_option_answer_is_read_by_its_own_lines():
    c = claim(assertion="absent", quote="No staining, mould or peeling on the ceiling",
              conditions=[{**WATER3, "kind": "look"}])

    def ans(p):
        return {"conds": [{"v2": [_four(True, p), _four(False, p)], "v3": [yn(0.02), yn(0.03)]}]}

    r = cc.settle_claim(c, ans(P_NO_DAMAGE), SUBJ, ROOM)
    assert r["verdict"] == "consistent" and r["conditions"][0]["v2_none"] == [0.9, 0.9]
    assert verdict(c, ans(P_CANNOT_SEE)) == "cannot_tell"  # "cannot see it clearly" is not "no damage"
    content = {**c, "subject": "the ceiling", "answers": {"photo": ans(P_NO_DAMAGE), "subject": SUBJ, "second": None},
               "result_conditions": r["conditions"]}
    assert any(x["a"] == cc.NO_DAMAGE_TEXT for x in cc.proof(content))


def test_v2_letters_reads_the_printed_options_and_falls_back_to_the_stored_ones():
    x = _four(False, P_NO_DAMAGE)
    assert cc.v2_letters(x, cc.cond_text(WATER3)) == ("B", "C", "D")
    reordered = "; or ".join(reversed(cc.cond_text(WATER3).split("; or ")))  # the same option, joined another way
    assert cc.v2_letters(x, reordered)[0] == "B"
    assert cc.v2_letters({"stated": "C", "no_damage": "D", "cannot_see": "E"}, "x") == ("C", "D", "E")


def test_a_flag_never_rests_on_two_orders_that_were_the_same_question():
    c = claim(quote="Brown stains, mould and peeling on the ceiling", conditions=[{**WATER3, "kind": "look"}])
    p_no = {"A": 0.01, "B": 0.01, "C": 0.9, "D": 0.06, "E": 0.02}

    def ans(*v2):
        return {"conds": [{"v2": list(v2), "v3": [yn(0.02), yn(0.03)], "v3c": yn(0.05)}]}

    assert verdict(c, ans(_four(True, p_no), _four(False, p_no)), second=SECOND_NO) == "not_supported"
    assert verdict(c, ans(_four(True, p_no), _four(True, p_no)), second=SECOND_NO) == "cannot_tell"


# ---------------------------------------------------------------- verdict[7]: the readouts
ROOF = claim(assertion="absent", quote="The roof is intact", part="roof", visual_subject="the roof",
             conditions=[{"words": "", "damage": list(cr.ANY_DAMAGE), "kind": "any"}], sound_state=True)


def test_a_no_damage_statement_never_reads_as_every_kind_of_damage_seen():
    r = cc.settle_claim(ROOF, answers(cond_ans(**SEEN)), SUBJ, ROOM, second=SECOND_YES)
    assert r["verdict"] == "not_supported"
    text = cc.observed_text(ROOF, r)
    assert text == "On the roof: damage seen" and not any(w in text for w in ("mould", "burning", "rust"))
    assert cc.observed_text(ROOF, {"verdict": "consistent", "conditions": [{"result": "nothing_seen"}]}) == \
        "On the roof: no damage seen"
    assert cc.observed_text(ROOF, {"verdict": "cannot_tell", "conditions": [{"result": "unclear"}]}) == \
        "On the roof: unclear whether there is damage"
    no_kind = {**ROOF, "conditions": [{"damage": list(cr.ANY_DAMAGE)}]}  # the any-damage list by its text alone
    assert cc.observed_text(no_kind, r) == "On the roof: damage seen"
    damaged = claim(quote="Damage to the baseboard", part="baseboard_trim", visual_subject="the baseboard",
                    conditions=[{"words": "Damage", "damage": list(cr.ANY_DAMAGE), "kind": "any"}])
    assert cc.observed_text(damaged, {"verdict": "supported", "conditions": [{"result": "shown"}]}) == \
        "On the baseboard: damage seen"
    # a named condition still names what was seen
    assert cc.observed_text(ABSENT, r) == f"On the ceiling: {cc.DESCRIPTOR['water_staining']} seen"


def test_the_proof_shows_each_v3_wording_with_its_own_answer():
    a = answers(cond_ans(v3=(0.85, 0.05), st=(0.9, 0.8), nd=(0.05, 0.05), v3c=0.9))
    r = cc.settle_claim(claim(), a, SUBJ, ROOM)
    assert r["verdict"] == "supported"  # one wording decided it
    content = {**claim(), "subject": "the ceiling", "answers": {"photo": a, "subject": SUBJ, "second": SECOND_NO},
               "result_conditions": r["conditions"]}
    lines = cc.proof(content)
    got = {x["q"]: (x["a"], x["p"]) for x in lines}
    d = cc.DESCRIPTOR["water_staining"]
    assert got[f"Does it show {d}?"] == ("Yes", 0.85)
    assert got[f"Asked another way: can you see {d} on it?"] == ("No", 0.95)
    assert ("No", 0.55) not in got.values()  # never the mean of the two wordings
    assert not any("water" in x["q"].lower() for x in lines)  # still no file words


# ---------------------------------------------------------------- candidate() is wider than every flag rule
def _grid() -> dict:
    """Every threshold value the eval's fit tries (its GRID, and the values its fixed keys take)."""
    g = {k: set(v) for k, v in ev.GRID.items()}
    for k, v in {"vis": (0.8, 0.85, 0.9, 0.95), "flag_v3": (0.05, 0.1, 0.2, 0.3), "flag_v2": (0.05, 0.1, 0.2, 0.3),
                 "abs_flag_v3": (0.8, 0.85, 0.9), "crop_flag_v3": (0.1, 0.2, 0.3), "second_flag_v3": (0.1, 0.2, 0.3),
                 "second_abs_v3": (0.8,), "abs_flag_v2": (0.85,)}.items():
        g.setdefault(k, set()).update(v)
    for k in g:
        g[k].add(cc.TH[k])
    return {k: sorted(v) for k, v in g.items()}


def _sample(rng: random.Random, assertion: str, th: dict) -> tuple[dict, dict, dict, dict | None]:
    """Answers drawn around both rules' edges: each value lands on the flag side of its threshold (beyond the margin)
    most of the time, else in a band from the threshold across candidate()'s own bounds (v3 0.4 / 0.6, vis 0.5)."""
    m = th["margin"]

    def u(lo, hi):
        lo, hi = max(0.0, min(lo, hi)), min(1.0, max(lo, hi))
        return round(rng.uniform(lo, hi), 3)

    def low(t, band=0.6):  # flags when at most t (and, with `m`, outside the margin)
        return u(0, t) if rng.random() < 0.8 else u(t, band)

    def high(t, band=0.3):  # flags when at least t
        return u(t, 1) if rng.random() < 0.8 else u(band, t)

    absent = assertion == "absent"

    def v3():
        return high(th["abs_flag_v3"] + m, 0.4) if absent else low(th["flag_v3"] - m)

    def v2(stated_p):
        p = {k: 0.0 for k in "ABCDE"}
        st = rng.choice("ABC")
        nd = round(rng.uniform(0, 1 - stated_p), 4)
        p[st], p["D"], p["E"] = stated_p, nd, round(max(0.0, 1 - stated_p - nd), 4)
        return {"p": p, "stated": st, "no_damage": "D", "cannot_see": "E"}

    def st():
        return high(th["abs_flag_v2"] + m, 0.4) if absent else low(th["flag_v2"] - m)

    def crop3():
        return high(th["abs_crop_v3"]) if absent else low(th["crop_flag_v3"], 1)

    def sec3():
        return high(th["second_abs_v3"]) if absent else low(th["second_flag_v3"], 1)

    n = rng.choice((1, 1, 2))
    conds = [{"damage": [rng.choice([t for t in cc.DESCRIPTOR if t != "other"])], "kind": "look"} for _ in range(n)]
    c = claim(assertion=assertion, conditions=conds, hedged=rng.random() < 0.1, domain=rng.random() < 0.1)
    ans = {"conds": []}
    for _ in range(n):
        a = {"v2": [v2(st()), v2(st())], "v3": [yn(v3()), yn(v3())]}
        if rng.random() < 0.9:
            a["v3c"] = yn(crop3())
        ans["conds"].append(a)
    subj = {"v1": yn(high(th["vis"] + m, 0.4))}
    if rng.random() < 0.9:
        subj["v1c"] = yn(high(th["crop_v1"], 0.0))
    second = None
    if rng.random() < 0.9:
        second = {"v1": yn(high(th["second_v1"], 0.0)), "conds": [{"v3": yn(sec3())} for _ in range(n)]}
    return c, ans, subj, second


def test_candidate_is_wider_than_every_flag_rule_the_fit_can_choose():
    """No flag without candidate() true (the app asks the second model only on candidates), for every threshold value
    the eval's GRID tries, every layer choice, and the G11 probe (domain flags on). Sampled, seeded."""
    rng = random.Random(29112026)
    grid = _grid()
    layers = list(ev.LAYERS.values())
    flags = outside = 0
    for i in range(24000):
        assertion = ("present", "absent", "possible")[i % 3]
        th = {**cc.TH, **{k: rng.choice(v) for k, v in grid.items()}, **rng.choice(layers),
              "domain_flags": rng.random() < 0.5}
        c, ans, subj, second = _sample(rng, assertion, th)
        ev5 = rng.choice((ROOM, None))
        r = cc.settle_claim(c, ans, subj, ev5, th, second)
        cand = cc.candidate(c, ans, subj)
        if r["verdict"] == "not_supported":
            flags += 1
            assert cand, (c, ans, subj, second, {k: th[k] for k in grid})
        elif not cand:
            outside += 1
    assert flags >= 300 and outside >= 1000  # the sample reaches both rules' edges
