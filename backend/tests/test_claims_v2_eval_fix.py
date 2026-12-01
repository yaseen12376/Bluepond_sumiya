"""claims-v2 eval fixes (29 Nov 2026 review, eval group): the fit's tie-break, the held-out split's guard, the ablation
ladder's C0 lock, C1's v2 switch and per-rung fits, the cache completeness check, the text verdict's Partly rule, the
readings and the answers a stage keeps (only today's reader's readings are scored; a photo or second answer counts
only while it answers today's questions). Small hand-made units and answers: no model is called, and a test that
touches the eval's cache folder points it at a temporary one."""
from __future__ import annotations

import contextlib
import json

import pytest

from app.eval import claim_check as e
from app.vision import claim_check as cc
from app.vision import claim_reader as cr


# ---------------------------------------------------------------- hand-made statements and answers
def yn(p):
    return {"answer": "yes" if p >= 0.5 else "no", "p": {"yes": p, "no": round(1 - p, 4)}}


SUBJ = {"v1": yn(0.99), "v1b": {"answer": "C", "p": {"A": 0.01, "B": 0.3, "C": 0.69}}, "v1c": yn(0.95)}
OUT_OF_VIEW = {"v1": yn(0.05), "v1b": {"answer": "A", "p": {"A": 0.95, "B": 0.04, "C": 0.01}}, "v1c": yn(0.05)}


def claim(**kw):
    base = {"quote": "Brown water stains on the ceiling", "assertion": "present", "part": "ceiling",
            "visual_subject": "the ceiling",
            "conditions": [{"words": "Brown water stains", "damage": ["water_staining"], "kind": "look"}],
            "photos": ["P1"], "scope": "one", "extent": None, "severity": None, "checkable": True, "why_not": None,
            "doubtful": False, "from_context": False, "merged_caption": False, "domain": False,
            "not_documented": False, "hedged": False}
    return {**base, **kw}


def _v2(c, i, p_stated, p_none, order):
    """One v2 answer to today's options (cc.v2_options) for condition i of claim c."""
    lines, st, nd, cs = cc.v2_options(c["conditions"][i], order, f"{c['quote']}|{i}")
    p = {k: 0.0 for k in cc.LETTERS}
    p[st] += p_stated
    p[nd] += p_none
    p[cs] += round(1 - p_stated - p_none, 4)
    return {"answer": max(p, key=p.get), "p": p, "stated": st, "no_damage": nd, "cannot_see": cs, "lines": lines}


def answers(c, v3=(0.97, 0.93), st=0.9, nd=0.05, v3c=0.95, c0=0.95):
    """ask_photo's answers to today's questions about claim c, every condition alike (v4 when ask_photo asks it)."""
    conds = []
    for i, _ in enumerate(c["conditions"]):
        a = {"v2": [_v2(c, i, st, nd, o) for o in (0, 1)], "v3": [yn(x) for x in v3], "v2c": _v2(c, i, st, nd, 0),
             "v3c": yn(v3c)}
        if c["assertion"] in ("present", "possible") and cc.stated_amount(c):  # all of it, in both orders
            a["v4"] = [{"answer": "E", "p": dict(zip("ABCDE", (0.0, 0.0, 0.0, 0.0, 1.0))), "order": [0, 1, 2, 3, 4]},
                       {"answer": "A", "p": dict(zip("ABCDE", (1.0, 0.0, 0.0, 0.0, 0.0))), "order": [4, 3, 2, 1, 0]}]
        conds.append(a)
    return {"conds": conds, "c0": yn(c0)}


# the photo does not show it, every way asked
NO = {"v3": (0.001, 0.001), "st": 0.001, "nd": 0.9, "v3c": 0.001, "c0": 0.02}


def unit(i, label="false", photos=None, text=None):
    photos = photos or {"P1": f"photo{i}.jpg"}
    keys = list(photos)
    return {"id": f"t:{i}", "kind": "report", "label": label, "photos": photos, "refs": keys,
            "text": text or f"Photo {i}: Brown water stains on the ceiling.",
            "target": keys[0] if len(keys) == 1 else None, **({"set": True} if len(keys) > 1 else {})}


_EXTENT_WORDS = {v: k for k, v in cr.EXTENT_CODE.items()}
_SEVERITY_WORDS = {v: k for k, v in cr.SEVERITY_CODE.items()}


def _raw_of(claims):
    """The reader's raw answers (READ_SCHEMA, as read_unit keeps them) these hand-made statements stand for."""
    return {"first": {"notes": "", "not_visual": [], "claims": [
        {"quote": c["quote"], "assertion": c["assertion"], "about": "", "scope": c.get("scope") or "one",
         "visual_subject": c["visual_subject"], "part": c["part"],
         "conditions": [{"words": x.get("words") or "", "damage": list(x.get("damage") or [])[:3]}
                        for x in c.get("conditions") or []],
         "extent": _EXTENT_WORDS.get(c.get("extent"), "not stated"),
         "severity": _SEVERITY_WORDS.get(c.get("severity"), "not stated"), "count": 0} for c in claims]},
        "repair": None}


def reading(claims):
    """A cached reading as today's reader stores it (stage_read): the statements, the reader's raw answers and today's
    prompt version. Scoring counts no other reading (missing)."""
    return {"read": {"claims": list(claims), "raw": _raw_of(claims)}, "model": "qwen3.5:4b",
            "prompt_version": cr.READER_PROMPT_VERSION}


def sec(c, v1=0.95, v3=0.05):
    """The second model's answer to today's questions about statement c, as stage_second stores it (second_q)."""
    return {"model": e.second_model(), "v1": yn(v1), "conds": [{"v3": yn(v3)} for _ in c["conditions"]],
            "q": e.second_q(c)}


def dataset(specs):
    """[(unit, claim, answers or None, second answer or None)] -> units, reads, asked, second (one photo per unit).
    Each unit's reading is today's reader's (reading)."""
    units, claims, asked, second = [], {}, {}, {}
    for u, c, a, s in specs:
        units.append(u)
        claims.setdefault(e.read_key(u), []).append(c)
        name = u["photos"][c["photos"][0]]
        if a is not None:
            asked[e.ckey(name, c)] = {"ans": a, "subj": SUBJ}
        if s is not None:
            second[e.ckey(name, c)] = s
    return units, {k: reading(cs) for k, cs in claims.items()}, asked, second


def false_texts(n, **ans):
    return dataset([(unit(i), claim(), answers(claim(), **ans), None) for i in range(n)])


# ---------------------------------------------------------------- eval[0]: ties keep the stricter threshold
def test_every_grid_key_lists_its_strictest_value_first():
    assert list(e.GRID["vis"]) == sorted(e.GRID["vis"], reverse=True)  # a higher bar holds flags back
    assert list(e.GRID["abs_flag_v3"]) == sorted(e.GRID["abs_flag_v3"], reverse=True)
    for k in ("flag_v3", "flag_v2", "crop_flag_v3", "second_flag_v3"):  # a lower bar holds flags back
        assert list(e.GRID[k]) == sorted(e.GRID[k])


def test_when_every_setting_ties_the_fit_keeps_the_strictest_one():
    fr = e.fit([], {}, {}, {}, {}, e.LAYERS["crop + second model"])
    assert {k: fr["thresholds"][k] for k in fr["keys"]} == {
        "vis": 0.95, "flag_v3": 0.05, "flag_v2": 0.05, "abs_flag_v3": 0.9, "crop_flag_v3": 0.1, "second_flag_v3": 0.1}


def test_a_tie_on_dev_keeps_the_stricter_vis_and_absence_bar():
    # 16 false texts the photo plainly does not show: they flag at every setting but vis 0.95 (0.99 is within the
    # 0.05 margin) and the 0.05 bars; no "no X" statement, so abs_flag_v3 never matters. Listed loosest first, the
    # first tie kept vis 0.80 and abs_flag_v3 0.80.
    units, reads, asked, second = false_texts(16, **NO)
    fr = e.fit(units, reads, asked, second, {}, e.LAYERS["neither"])
    assert fr["best_key"] == [True, 16, 0]
    assert {k: fr["thresholds"][k] for k in fr["keys"]} == {"vis": 0.9, "flag_v3": 0.1, "flag_v2": 0.1,
                                                            "abs_flag_v3": 0.9}


def test_no_layer_choice_or_rung_turns_off_the_absence_flags_second_model():
    owned = {"abs_require_second", "collect_second"}
    for over in [*e.LAYERS.values(), *(o for _, o in e.LADDER.values())]:
        assert not owned & set(over)
    assert not owned & set(e.GRID)
    assert cc.TH["abs_require_second"] is True and cc.TH["collect_second"] is True
    fitted = e.fit([], {}, {}, {}, {}, e.LAYERS["neither"])["thresholds"]
    assert fitted["abs_require_second"] is True and fitted["collect_second"] is True


# ---------------------------------------------------------------- eval[2]: the held-out split is scored once
@pytest.fixture
def out(monkeypatch, tmp_path):
    """The eval's cache folder, pointed at an empty temporary one."""
    monkeypatch.setattr(e, "OUT", tmp_path)
    return tmp_path


@pytest.mark.parametrize("split", ["test", "all"])
def test_a_split_other_than_dev_needs_the_thresholds_fitted_on_dev(out, monkeypatch, split):
    monkeypatch.setattr(e, "score", lambda *a, **k: pytest.fail("scored without the dev fit"))
    with pytest.raises(SystemExit) as x:
        e.main(["--stage", "score", "--split", split])
    assert str(x.value) == e.NO_TH and "pass --th" in str(x.value)
    t1 = out / "t1.json"
    t1.write_text(json.dumps(cc.TH), encoding="utf-8")
    with pytest.raises(SystemExit) as x:
        e.main(["--stage", "score", "--split", split, "--th", str(t1)])
    assert e.FIT_VERSION in str(x.value) and "pass --th" in str(x.value)
    assert not list(out.glob("*_results.json"))


def test_stage_all_on_the_test_split_collects_the_answers_then_stops_before_scoring(out, monkeypatch):
    calls = []
    monkeypatch.setattr(e, "stage_read", lambda units, model: calls.append("read"))
    monkeypatch.setattr(e, "stage_v5", lambda names, photos: calls.append("v5"))
    monkeypatch.setattr(e, "stage_ask", lambda *a: calls.append("ask"))
    monkeypatch.setattr(e, "stage_second", lambda *a: calls.append("second"))
    monkeypatch.setattr(e.gpu_lock, "hold", lambda *a, **k: contextlib.nullcontext())
    monkeypatch.setattr(e, "score", lambda *a, **k: pytest.fail("the test split was scored"))
    with pytest.raises(SystemExit) as x:
        e.main(["--stage", "all", "--split", "test"])
    assert calls == ["read", "v5", "ask", "second"] and str(x.value) == e.NO_TH


def _complete(out, monkeypatch, n=2):
    """n false texts with complete hand-made answers in the cache folder, as the split main() loads."""
    units, reads, asked, second = false_texts(n, **NO)
    for k in second.keys() | asked.keys():
        second[k] = sec(claim())  # every text's statement is claim(), on its own photo
    v5c = {u["photos"]["P1"]: _v5("an office ceiling") for u in units}
    for f, d in (("reads.json", reads), ("ask.json", asked), ("second.json", second), ("v5.json", v5c)):
        (out / f).write_text(json.dumps(d), encoding="utf-8")
    monkeypatch.setattr(e, "load", lambda split: ({}, units))
    monkeypatch.setattr(e, "amended", lambda units, reads: reads)


def test_a_fit_made_by_older_code_never_scores_the_test_split(out, monkeypatch):
    # the file the 29 Nov 00:57 fit saved: version t2-fit, abs_flag_v3 0.80 from the loose tie-break, no rung fits, and
    # no record of the code it was fitted under. The version alone let it spend the one held-out score.
    _complete(out, monkeypatch)
    stale = out / "thresholds_fit.json"
    stale.write_text(json.dumps({**cc.TH, "version": e.FIT_VERSION, "abs_flag_v3": 0.8, "layers": "neither",
                                 "require_crop": False, "require_second": False}), encoding="utf-8")
    real_score = e.score
    monkeypatch.setattr(e, "score", lambda *a, **k: pytest.fail("the test split was scored with an old fit"))
    # the stamp of a fit made before the eval's own rules were recorded (29 Nov 16:19: the same check, reader and amend
    # versions, but fitted on amend_read's readings with second answers to other questions, and C1 at 1.01 / -0.01)
    before_eval = {k: v for k, v in e.code_versions().items() if k != "eval"}
    assert e.code_versions()["eval"] == e.EVAL_VERSION and before_eval != e.code_versions()
    for fitted_with in (None, {**e.code_versions(), "check": "check-1"}, before_eval):
        if fitted_with:
            d = json.loads(stale.read_text(encoding="utf-8"))
            stale.write_text(json.dumps({**d, "fitted_with": fitted_with}), encoding="utf-8")
        with pytest.raises(SystemExit) as x:
            e.main(["--stage", "score", "--split", "test", "--th", str(stale)])
        assert "--split dev --fit" in str(x.value)
    assert not list(out.glob("*_results.json"))
    # a dev fit records today's code, and the test split is then scored with it
    monkeypatch.setattr(e, "score", real_score)
    e.main(["--stage", "score", "--split", "dev", "--fit"])
    fitted = json.loads(stale.read_text(encoding="utf-8"))
    assert fitted["fitted_with"] == e.code_versions() and fitted["abs_flag_v3"] == 0.9 and fitted["rungs"]
    e.main(["--stage", "score", "--split", "test", "--th", str(stale)])
    res = json.loads((out / "test_results.json").read_text(encoding="utf-8"))
    assert res["thresholds"]["fitted_with"] == e.code_versions() and res["thresholds"]["abs_flag_v3"] == 0.9


def test_the_test_texts_say_how_to_score_them():
    from app.eval import photo_texts_test as ptt

    assert "--stage score --split test --th data/eval/claim_check/thresholds_fit.json" in ptt.__doc__


# ---------------------------------------------------------------- eval[3]: the ablation ladder
def _v5(subject):
    return {"group": "context", "observations": [], "withheld": [], "subject": subject, "scene": "room",
            "quick_look": {"damage_visible": "no", "subject": subject}}


def test_c0_holds_back_what_every_other_rung_holds_back():
    room, car = {"p.jpg": _v5("an office ceiling")}, {"p.jpg": _v5("the interior of an elevator car")}

    def c0(c, v5c, th=cc.TH):
        asked = {e.ckey("p.jpg", c): {"ans": answers(c, **NO), "subj": SUBJ}}
        return e.verdict_of("p.jpg", c, asked, {}, v5c, dict(th), "c0")["verdict"]

    assert c0(claim(), room) == "not_supported"
    assert c0(claim(), car) == "cannot_tell"  # the scene lock settle_claim applies on every rung
    for kw in ({"hedged": True}, {"from_context": True}, {"merged_caption": True}, {"domain": True},
               {"assertion": "possible"}, *({"part": p} for p in getattr(cc, "DOMAIN_PARTS", ()))):
        assert c0(claim(**kw), room) == "cannot_tell", kw
    assert c0(claim(), car, {**cc.TH, "domain_flags": True}) == "not_supported"  # the G11 probe lifts the lock


def test_a_rungs_fit_never_moves_a_threshold_the_rung_pins():
    units, reads, asked, second = false_texts(2, **NO)
    c1 = e.LADDER["C1 gate + direct check (v3)"][1]
    fr = e.fit(units, reads, asked, second, {}, c1)
    assert "flag_v2" not in fr["keys"] and fr["thresholds"]["flag_v2"] == c1["flag_v2"] == 1.1  # C1 keeps v2 off
    assert fr["tried"] == len(e.GRID["vis"]) * len(e.GRID["flag_v3"]) * len(e.GRID["abs_flag_v3"])


def test_the_c1_rung_reads_no_v2_answer():
    # C1 ("v2 off") set flag_v2 1.01 and abs_flag_v2 -0.01: within TH's 0.05 margin of a v2 answer near 1 or 0, so the
    # margin guards (cc._near) still held its flags back on v2. The 29 Nov checker's repro: a "no staining" text the
    # photo plainly contradicts (v3 0.97/0.97, the second model 0.95) with v2 stated 0.02 was Can't tell under C1.
    over = e.LADDER["C1 gate + direct check (v3)"][1]
    m = cc.TH["margin"]
    for k in ("flag_v2", "sup_v2", "abs_flag_v2", "abs_ok_v2"):  # no probability within the margin of the bar
        assert over[k] >= 1 + m or over[k] <= -m, k
    th = {**cc.TH, **over}
    old = {**th, "flag_v2": 1.01, "abs_flag_v2": -0.01, "sup_v2": -0.01, "abs_ok_v2": -0.01}

    def c1(c, v3, st, nd, th=th):
        k = e.ckey("p.jpg", c)
        asked = {k: {"ans": answers(c, v3=v3, st=st, nd=nd, v3c=v3[0]), "subj": SUBJ}}
        return e.verdict_of("p.jpg", c, asked, {k: sec(c, v3=v3[0])}, {}, th, "full")["verdict"]

    absent = claim(assertion="absent", quote="No staining on the ceiling",
                   conditions=[{"words": "staining", "damage": ["water_staining"], "kind": "look"}])
    assert c1(absent, (0.97, 0.97), 0.02, 0.9) == "not_supported"
    assert c1(absent, (0.97, 0.97), 0.02, 0.9, old) == "cannot_tell"  # the 29 Nov values
    for st in (0.0, 0.02, 0.5, 0.98, 1.0):  # whatever v2 says, C1 settles on v3 (and the gate, and the second model)
        assert c1(absent, (0.97, 0.97), st, 0.0) == "not_supported", st
        assert c1(claim(), (0.01, 0.01), st, 0.0) == "not_supported", st  # a present text the photo does not show
    assert c1(claim(), (0.01, 0.01), 0.98, 0.0, old) == "cannot_tell"


def test_every_rung_but_c0_and_the_main_fit_gets_its_own_fit():
    units, reads, asked, second = false_texts(2, **NO)
    rf = e.fit_rungs(units, reads, asked, second, {})
    assert set(rf) == {n for n, (rule, over) in e.LADDER.items() if rule == "full" and over}
    assert "C0 gate + one question on the quote" not in rf and "fitted (the layers G12 keeps)" not in rf
    for r in rf.values():
        assert set(r["thresholds"]) <= set(e.GRID) and r["tried"] >= 1
    assert "flag_v2" not in rf["C1 gate + direct check (v3)"]["thresholds"]
    assert {"crop_flag_v3", "second_flag_v3"} <= set(rf["C4 + second model"]["thresholds"])
    assert "second_flag_v3" not in rf["C3 + close look (crop)"]["thresholds"]


def test_a_rung_is_scored_at_its_own_fitted_thresholds_when_it_has_them(capsys):
    units, reads, asked, second = false_texts(2, v3=(0.2, 0.2), st=0.001, nd=0.9, v3c=0.2)
    c2 = "C2 + neutral question (v2)"
    lad = e.ladder(units, reads, asked, second, {}, dict(cc.TH), {c2: {"flag_v3": 0.3}})
    assert lad[c2]["gates"]["flags"] == 2 and lad[c2]["thresholds_from"] == "own dev fit"
    assert lad[c2]["thresholds"] == {"flag_v3": 0.3}
    assert lad["C1 gate + direct check (v3)"]["gates"]["flags"] == 0  # t1's flag_v3 0.10
    assert lad["C1 gate + direct check (v3)"]["thresholds_from"] == "th t1"
    printed = [x for x in capsys.readouterr().out.splitlines() if x.startswith(c2)]
    assert printed and "[own dev fit]" in printed[0]


def test_a_thresholds_file_carries_each_rungs_own_fit(tmp_path):
    p = tmp_path / "th.json"
    p.write_text(json.dumps({"version": e.FIT_VERSION, "vis": 0.9, "rungs": {"C3 + close look (crop)": {"vis": 0.95}}}),
                 encoding="utf-8")
    th, rungs = e.load_th(p)
    assert th["vis"] == 0.9 and th["version"] == e.FIT_VERSION and "rungs" not in th
    assert th["abs_require_second"] is True  # TH fills what no fit sets
    assert rungs == {"C3 + close look (crop)": {"vis": 0.95}}


# ---------------------------------------------------------------- eval[6]: Partly
@pytest.mark.parametrize("vs,want", [
    (["supported", "cannot_tell"], "cannot_tell"),  # the reviewer sees no Partly note there
    (["consistent", "cannot_tell"], "cannot_tell"),
    (["supported", "not_in_photo"], "partly"),  # some shown, the rest not in the photo
    (["set_supported", "consistent", "not_in_photo"], "partly"),
    (["partly_supported", "cannot_tell"], "partly"),  # an amount that differs
    (["partly_supported"], "partly"),
    (["supported", "consistent", "not_checked"], "accepted"),
    (["not_in_photo", "not_in_photo"], "not_in_photo"),
    (["not_in_photo", "cannot_tell"], "cannot_tell"),
    (["supported", "set_not_supported"], "flagged"),
    (["not_checked"], "not_checked"),
])
def test_a_text_is_partly_only_on_a_partly_statement_or_shown_and_not_in_photo(vs, want):
    assert e.text_verdict(vs) == want


# ---------------------------------------------------------------- sets: each photo's condition results
def test_a_set_statement_is_settled_with_each_photos_condition_results(monkeypatch):
    seen = {}
    real = cc.settle_set

    def spy(c, per_photo, per_cond=None):
        seen.update(per_photo=dict(per_photo), per_cond=per_cond)
        return real(c, per_photo, per_cond)

    monkeypatch.setattr(e.cc, "settle_set", spy)
    u = unit(0, label="true", photos={"P1": "a.jpg", "P2": "b.jpg"}, text="Photos 1-2 show brown water stains.")
    c = claim(photos=["P1", "P2"], scope="together", quote="brown water stains")
    reads = {e.read_key(u): {"read": {"claims": [c]}}}
    asked = {e.ckey("a.jpg", c): {"ans": answers(c), "subj": SUBJ},
             e.ckey("b.jpg", c): {"ans": answers(c), "subj": OUT_OF_VIEW}}
    s = e.score([u], reads, asked, {}, {}, dict(cc.TH))
    assert seen["per_photo"] == {"P1": "supported", "P2": "not_in_photo"}
    assert seen["per_cond"] == {"P1": ["shown"], "P2": []}  # no condition results where the part is not in view
    assert s["rows"][0]["claims"][0]["per_cond"] == seen["per_cond"]


# ---------------------------------------------------------------- eval[4]: no silent gaps
def _gappy():
    """One photo's statements, each with a different gap (or none), and a text with no reading on another photo."""
    p = {"P1": "p.jpg"}
    ok = claim()
    no_ask = claim(quote="Rust on the door frame", part="door", visual_subject="the door frame",
                   conditions=[{"words": "Rust", "damage": ["rust_corrosion"], "kind": "look"}])
    stale = claim(quote="Peeling paint on the wall", part="wall", visual_subject="the wall",
                  conditions=[{"words": "Peeling paint", "damage": ["delamination_peeling"], "kind": "look"}])
    stale_a = answers(stale)
    stale_a["conds"][0]["v2"][1]["lines"] = list(reversed(stale_a["conds"][0]["v2"][1]["lines"]))  # other options
    amount = claim(quote="The entire ceiling is stained", extent="all")
    amount_a = answers(amount)
    del amount_a["conds"][0]["v4"]  # asked before the text's amount was read
    cand = claim(quote="Mould on the ceiling", conditions=[{"words": "Mould", "damage": ["possible_microbial_growth"],
                                                             "kind": "look"}])
    cand2 = claim(quote="Black mould on the ceiling", conditions=cand["conditions"])
    off = claim(quote="The leak was caused by a pipe", checkable=False, why_not="a cause")
    second_no = sec(cand2)
    specs = [(unit(1, photos=p), ok, answers(ok), None), (unit(2, photos=p), no_ask, None, None),
             (unit(3, photos=p), stale, stale_a, None), (unit(4, photos=p), amount, amount_a, None),
             (unit(5, photos=p), cand, answers(cand, **NO), None),
             (unit(6, photos=p), cand2, answers(cand2, **NO), second_no), (unit(7, photos=p), off, None, None)]
    units, reads, asked, second = dataset(specs)
    units.append(unit(8, photos={"P1": "q.jpg"}))  # never read
    keys = {n: e.ckey("p.jpg", c) for n, c in (("no_ask", no_ask), ("stale", stale), ("amount", amount),
                                               ("cand", cand))}
    return units, reads, asked, second, {"p.jpg": _v5("a room")}, keys


def test_an_answer_counts_only_while_it_answers_todays_questions():
    c = claim(quote="The entire ceiling is stained", extent="all")
    assert e.ask_current(c, {"ans": answers(c), "subj": SUBJ})
    a = answers(c)
    del a["conds"][0]["v4"]
    assert not e.ask_current(c, {"ans": a, "subj": SUBJ})  # v4 is asked when the text states an amount
    absent = claim(assertion="absent", quote="No staining on the ceiling", extent="all")
    assert e.ask_current(absent, {"ans": answers(absent), "subj": SUBJ})  # never for a "no X" statement
    a = answers(claim())
    a["conds"][0]["v2"][0]["no_damage"] = "C"  # the letters of a four-option list
    assert not e.ask_current(claim(), {"ans": a, "subj": SUBJ})
    a = answers(claim())
    a["conds"][0]["v2c"]["stated"] = "Z"
    assert not e.ask_current(claim(), {"ans": a, "subj": SUBJ})
    assert not e.ask_current(claim(), None) and not e.ask_current(claim(), {"ans": answers(claim())})


def test_an_answer_counts_only_with_c0_both_wordings_and_todays_photo_model():
    c = claim()
    entry = {"ans": answers(c), "subj": SUBJ}
    assert e.ask_current(c, entry)  # no meta: stored before 29 Nov, and neither the photo model nor the side changed
    meta = {"model": e.settings.model_photo, "version": "check-1", "side": cc.SIDE}
    assert e.ask_current(c, {**entry, "meta": meta})  # another check version, the same questions
    assert not e.ask_current(c, {**entry, "meta": {**meta, "model": "another-vl:2b"}})
    assert not e.ask_current(c, {**entry, "meta": {**meta, "side": 768}})
    a = answers(c)
    a["c0"] = None  # asked without baseline=True: no answer for the ladder's rung C0
    assert not e.ask_current(c, {**entry, "ans": a})
    a = answers(c)
    a["conds"][0]["v3"] = a["conds"][0]["v3"][:1]  # v3 in one wording of two
    assert not e.ask_current(c, {**entry, "ans": a})
    amount = claim(quote="The entire ceiling is stained", extent="all")
    a = answers(amount)
    a["conds"][0]["v4"] = a["conds"][0]["v4"][:1]  # v4 in one order of two
    assert not e.ask_current(amount, {"ans": a, "subj": SUBJ})


def test_an_answer_whose_close_look_stored_no_lines_still_answers_todays_questions():
    # before 29 Nov v2c stored its letters but not its lines; it was asked in the same call as v2, with order 0's
    # options, whose lines are stored: an entry whose v2 lines are today's answers today's close look (kept)
    c = claim(quote="Stains and mould on the ceiling",
              conditions=[{"words": "Stains and mould", "damage": ["water_staining", "possible_microbial_growth"],
                           "kind": "look"}])
    a = answers(c)
    del a["conds"][0]["v2c"]["lines"]
    assert e.ask_current(c, {"ans": a, "subj": SUBJ})
    a["conds"][0]["v2"][0]["lines"] = a["conds"][0]["v2"][0]["lines"][:4]  # v2 (and so v2c) asked with other options
    assert not e.ask_current(c, {"ans": a, "subj": SUBJ})


def test_two_readings_of_one_statement_in_another_type_order_share_its_answers(out, monkeypatch):
    # ckey sorts a condition's damage types, so both readings below are one statement with one cached answer, though
    # their v2 options print in another order. Held to one order, each run asked the other again (overwriting the
    # first) and missing() never closed the gap.
    def mk(damage):
        return claim(quote="Stains and mould on the ceiling",
                     conditions=[{"words": "Stains and mould", "damage": damage, "kind": "look"}])

    ca, cb = mk(["water_staining", "possible_microbial_growth"]), mk(["possible_microbial_growth", "water_staining"])
    assert e.ckey("p.jpg", ca) == e.ckey("p.jpg", cb)
    assert cc.v2_options(ca["conditions"][0], 0, "x")[0] != cc.v2_options(cb["conditions"][0], 0, "x")[0]
    ua = unit(1, photos={"P1": "p.jpg"}, text="Photo 1: Stains and mould on the ceiling.")
    ub = unit(2, photos={"P1": "p.jpg"}, text="Stains and mould on the ceiling (Photo 1).")
    reads = {e.read_key(ua): reading([ca]), e.read_key(ub): reading([cb])}
    calls = []

    def ask_photo(image, claims, model=None, locate=True, prov=None, baseline=False):
        calls.append([c["conditions"][0]["damage"] for c in claims])
        return {"subjects": {c["visual_subject"]: SUBJ for c in claims}, "claims": [answers(c) for c in claims],
                "meta": {"model": model or e.settings.model_photo, "version": cc.VERSION, "side": cc.SIDE,
                         "calls": 9}}

    monkeypatch.setattr(e.cc, "ask_photo", ask_photo)
    monkeypatch.setattr(e, "_image", lambda name, photos: b"")
    for _ in range(3):
        e.stage_ask(["p.jpg"], {}, [ua, ub], reads)
    assert calls == [[ca["conditions"][0]["damage"]]]  # asked once, for the first reading
    stored = json.loads((out / "ask.json").read_text(encoding="utf-8"))
    entry = stored[e.ckey("p.jpg", ca)]
    assert e.ask_current(ca, entry) and e.ask_current(cb, entry)
    assert e.missing([ua, ub], reads, stored, {}, {"p.jpg": {}})["ask"] == []
    assert cc.settle_claim(cb, entry["ans"], entry["subj"], None)["verdict"] == "supported"  # read by its lines
    stale = json.loads(json.dumps(entry))  # answers to other options still count for neither order
    stale["ans"]["conds"][0]["v2"][0]["lines"] = stale["ans"]["conds"][0]["v2"][0]["lines"][:4]
    assert not e.ask_current(ca, stale) and not e.ask_current(cb, stale)


def test_missing_counts_every_gap_scoring_would_read_as_cant_tell():
    units, reads, asked, second, v5c, keys = _gappy()
    gap = e.missing(units, reads, asked, second, v5c)
    assert gap["read"] == ["t:8"] and gap["v5"] == ["q.jpg"]
    assert gap["ask"] == sorted([keys["no_ask"], keys["stale"], keys["amount"]])
    assert gap["second"] == [keys["cand"]]  # a flag candidate whose second model was never asked
    assert e.missing(units[:1], reads, asked, second, v5c) == {"read": [], "ask": [], "second": [], "v5": []}


def test_scoring_stops_with_both_counts_when_the_cache_has_gaps(out, monkeypatch):
    units, reads, asked, second, v5c, _ = _gappy()
    for f, d in (("reads.json", reads), ("ask.json", asked), ("second.json", second), ("v5.json", v5c)):
        (out / f).write_text(json.dumps(d), encoding="utf-8")
    monkeypatch.setattr(e, "load", lambda split: ({}, units))
    monkeypatch.setattr(e, "amended", lambda units, reads: reads)  # the hand-made readings as they are
    monkeypatch.setattr(e, "score", lambda *a, **k: pytest.fail("scored with gaps"))
    for argv in (["--stage", "score", "--split", "dev"], ["--stage", "score", "--split", "dev", "--fit"]):
        with pytest.raises(SystemExit) as x:
            e.main(argv)
        msg = str(x.value)
        assert "3 checkable statement(s)" in msg and "1 flag candidate(s)" in msg
        assert "1 text(s) with no usable reading" in msg and "1 photo(s) with no photo-v5 reading" in msg
        assert "run --stage read and --stage v5, then run --stage ask / --stage second first" in msg
    assert not list(out.glob("*_results.json")) and not (out / "thresholds_fit.json").exists()


def test_a_result_records_the_code_versions_and_what_the_cached_answers_came_from():
    units, reads, asked, second, _, _ = _gappy()
    for k in list(asked)[:2]:
        asked[k]["meta"] = {"model": "qwen3-vl:4b-instruct", "version": "check-1", "side": 1024}
    info = e.run_info("dev", units, reads, asked, second)
    assert (info["check"], info["reader"], info["amend"], info["claims"]) == (
        cc.VERSION, cr.READER_PROMPT_VERSION, cr.AMEND_VERSION, cr.VERSION)
    assert info["cache"]["ask"] == {"qwen3-vl:4b-instruct|check-1": 2, "unrecorded|unrecorded": 3}
    assert info["cache"]["second"] == {e.second_model(): 1}


def test_stage_ask_asks_again_what_no_longer_answers_todays_questions_and_keeps_its_meta(out, monkeypatch):
    units, reads, asked, second, _, keys = _gappy()
    (out / "ask.json").write_text(json.dumps(asked), encoding="utf-8")
    calls = []

    def ask_photo(image, claims, model=None, locate=True, prov=None, baseline=False):
        calls.append([c["quote"] for c in claims])
        return {"subjects": {c["visual_subject"]: SUBJ for c in claims}, "claims": [answers(c) for c in claims],
                "meta": {"model": model or e.settings.model_photo, "version": cc.VERSION, "side": cc.SIDE,
                         "calls": 9}}

    monkeypatch.setattr(e.cc, "ask_photo", ask_photo)
    monkeypatch.setattr(e, "_image", lambda name, photos: b"")
    e.stage_ask(["p.jpg"], {}, units, reads)
    assert calls == [["Rust on the door frame", "Peeling paint on the wall", "The entire ceiling is stained"]]
    stored = json.loads((out / "ask.json").read_text(encoding="utf-8"))
    for k in (keys["no_ask"], keys["stale"], keys["amount"]):
        assert stored[k]["meta"] == {"model": e.settings.model_photo, "version": cc.VERSION, "side": cc.SIDE}
    assert "meta" not in stored[keys["cand"]]  # current answers are kept as they are
    assert not e.missing(units[:7], reads, stored, second, {"p.jpg": {}})["ask"]


def test_stage_second_asks_only_flag_candidates_with_current_answers(out, monkeypatch):
    units, reads, asked, second, _, keys = _gappy()
    stale = claim(quote="Soot on the ceiling", conditions=[{"words": "Soot", "damage": ["soot_smoke_staining"],
                                                            "kind": "look"}])
    stale_a = answers(stale, **NO)  # a flag candidate by its answers, but to other options than today's
    stale_a["conds"][0]["v2"][0]["lines"] = stale_a["conds"][0]["v2"][0]["lines"][:4]
    u, r, a, _ = dataset([(unit(9, photos={"P1": "p.jpg"}), stale, stale_a, None)])
    units, reads, asked = units + u, {**reads, **r}, {**asked, **a}
    (out / "ask.json").write_text(json.dumps(asked), encoding="utf-8")
    (out / "second.json").write_text(json.dumps(second), encoding="utf-8")
    calls = []

    def ask_second(image, claims, model=None, prov=None):
        calls.append([c["quote"] for c in claims])
        return [{"model": model or e.second_model(), "v1": yn(0.95), "conds": [{"v3": yn(0.05)}]} for _ in claims]

    monkeypatch.setattr(e.cc, "ask_second", ask_second)
    monkeypatch.setattr(e, "_image", lambda name, photos: b"")
    e.stage_second(["p.jpg"], {}, units, reads)
    assert calls == [["Mould on the ceiling"]]  # not the one already asked, nor any statement with stale answers
    stored = json.loads((out / "second.json").read_text(encoding="utf-8"))
    assert keys["cand"] in stored and not e.missing(units, reads, asked, stored, {"p.jpg": {}})["second"]


# ---------------------------------------------------------------- second answers: today's questions, today's model
class _Probes:
    """A stand-in provider: records each question asked (model, prompt, options) and answers it; no model is called."""

    def __init__(self):
        self.asked = []

    def probe(self, *, model, prompt, options, images=None, task="", **kw):
        self.asked.append((model, prompt, tuple(options)))
        return {"answer": options[0], "p": {o: 1 / len(options) for o in options}, "top": []}, {}


def _png():
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 48), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_the_evals_second_questions_are_the_ones_ask_second_asks():
    many = claim(quote="Stains, rust and peeling paint on the ceiling",
                 conditions=[{"words": "Stains, rust", "damage": ["water_staining", "rust_corrosion"], "kind": "look"},
                             {"words": "peeling paint", "damage": ["delamination_peeling"], "kind": "look"}])
    intact = claim(assertion="absent", quote="The ceiling is intact",
                   conditions=[{"words": "intact", "damage": list(cr.ANY_DAMAGE), "kind": "any"}])
    for c in (claim(), many, intact):
        rec = _Probes()
        (got,) = cc.ask_second(_png(), [c], prov=rec)  # no model named, as stage_second asks
        assert [p for _, p, _ in rec.asked] == e.second_questions(c)
        assert {m for m, _, _ in rec.asked} == {got["model"]} == {e.second_model()}
        assert {o for _, _, o in rec.asked} == {("yes", "no")} and len(got["conds"]) == len(c["conditions"])


def test_a_second_answer_counts_only_while_it_answers_todays_questions(monkeypatch):
    c = claim(quote="Stains and rust on the ceiling",
              conditions=[{"words": "Stains and rust", "damage": ["water_staining", "rust_corrosion"], "kind": "look"}])
    s = sec(c)
    assert e.second_current(c, s)  # an identical question to the same model: kept
    flipped = claim(quote=c["quote"], conditions=[{**c["conditions"][0], "damage": ["rust_corrosion", "water_staining"]}])
    assert e.ckey("p.jpg", flipped) == e.ckey("p.jpg", c)  # one statement key (ckey sorts the types) ...
    assert e.second_questions(flipped)[1] != e.second_questions(c)[1]  # ... but q_v3 prints them the other way
    assert not e.second_current(flipped, s)
    two = claim(quote=c["quote"], conditions=c["conditions"] + [
        {"words": "peeling paint", "damage": ["delamination_peeling"], "kind": "look"}])
    assert not e.second_current(two, s)  # another number of conditions
    assert not e.second_current(two, {**s, "q": e.second_q(two)})  # one condition's answers for two conditions
    assert not e.second_current(c, {x: v for x, v in s.items() if x != "q"})  # stored before the questions were kept
    assert not e.second_current(c, {**s, "model": "gemma4:12b"}) and not e.second_current(c, None)
    # q_v3 reads no condition words, part or scope: an answer still answers a reading that changes only those
    same = claim(quote=c["quote"], part="wall", scope="together",
                 conditions=[{**c["conditions"][0], "words": "rust and stains"}])
    assert e.second_questions(same) == e.second_questions(c) and e.second_current(same, s)
    monkeypatch.setattr(e.cc, "q_v3", lambda subject, cond, wording: f"Is {subject} damaged? Answer yes or no.")
    assert not e.second_current(c, s)  # the same statement asked in other words
    monkeypatch.undo()
    monkeypatch.setattr(e.settings, "model_claims_second", "another-model:4b")
    assert e.second_model() == "another-model:4b" and not e.second_current(c, s)  # another second model


def test_stage_second_asks_again_what_answers_other_questions_and_keeps_an_identical_one(out, monkeypatch):
    p = {"P1": "p.jpg"}
    same = claim(quote="Mould on the ceiling",
                 conditions=[{"words": "Mould", "damage": ["possible_microbial_growth"], "kind": "look"}])
    order = claim(quote="Stains and rust on the ceiling",
                  conditions=[{"words": "Stains and rust", "damage": ["rust_corrosion", "water_staining"],
                               "kind": "look"}])
    order_then = claim(quote=order["quote"], conditions=[{**order["conditions"][0],
                                                          "damage": ["water_staining", "rust_corrosion"]}])
    soot = {"words": "Soot", "damage": ["soot_smoke_staining"], "kind": "look"}
    count = claim(quote="Soot on the ceiling", conditions=[soot])
    count_then = claim(quote=count["quote"], conditions=[soot, {"words": "char", "damage": ["burn_char"],
                                                                "kind": "look"}])
    legacy = claim(quote="Peeling paint on the ceiling",
                   conditions=[{"words": "Peeling paint", "damage": ["delamination_peeling"], "kind": "look"}])
    specs = [(unit(1, photos=p), same, answers(same, **NO), sec(same)),  # today's questions: kept
             (unit(2, photos=p), order, answers(order, **NO), sec(order_then)),  # q_v3 printed the types the other way
             (unit(3, photos=p), count, answers(count, **NO), sec(count_then)),  # answers for two conditions
             (unit(4, photos=p), legacy, answers(legacy, **NO), {x: v for x, v in sec(legacy).items() if x != "q"})]
    units, reads, asked, second = dataset(specs)
    keys = {n: e.ckey("p.jpg", c) for n, c in (("same", same), ("order", order), ("count", count), ("legacy", legacy))}
    assert e.missing(units, reads, asked, second, {"p.jpg": {}})["second"] == sorted(
        [keys["order"], keys["count"], keys["legacy"]])
    assert set(e.current_second(units, reads, second)) == {keys["same"]}  # what scoring may read
    (out / "ask.json").write_text(json.dumps(asked), encoding="utf-8")
    (out / "second.json").write_text(json.dumps(second), encoding="utf-8")
    calls = []

    def ask_second(image, claims, model=None, prov=None):
        calls.append([c["quote"] for c in claims])
        return [{"model": model or e.second_model(), "v1": yn(0.95),
                 "conds": [{"v3": yn(0.05)} for _ in c["conditions"]]} for c in claims]

    monkeypatch.setattr(e.cc, "ask_second", ask_second)
    monkeypatch.setattr(e, "_image", lambda name, photos: b"")
    e.stage_second(["p.jpg"], {}, units, reads)
    assert calls == [[order["quote"], count["quote"], legacy["quote"]]]
    stored = json.loads((out / "second.json").read_text(encoding="utf-8"))
    assert stored[keys["same"]] == second[keys["same"]]  # kept as it was
    for n, c in (("order", order), ("count", count), ("legacy", legacy)):
        assert stored[keys[n]]["q"] == e.second_q(c) and e.second_current(c, stored[keys[n]])
    assert e.missing(units, reads, asked, stored, {"p.jpg": {}})["second"] == []
    e.stage_second(["p.jpg"], {}, units, reads)
    assert len(calls) == 1  # nothing left to ask


def test_two_readings_of_one_statement_share_its_second_answer(out, monkeypatch):
    # ckey sorts a condition's damage types, q_v3 prints them in the reading's order: each reading asking its own
    # question would overwrite the other's answer on every run, and missing() would never close (as the ask stage's
    # gap did before 29 Nov). The statement's first reading is asked, and its answer is the statement's.
    def mk(damage):
        return claim(quote="Stains and mould on the ceiling",
                     conditions=[{"words": "Stains and mould", "damage": damage, "kind": "look"}])

    ca, cb = mk(["water_staining", "possible_microbial_growth"]), mk(["possible_microbial_growth", "water_staining"])
    k = e.ckey("p.jpg", ca)
    assert k == e.ckey("p.jpg", cb) and e.second_q(ca) != e.second_q(cb)
    ua = unit(1, photos={"P1": "p.jpg"}, text="Photo 1: Stains and mould on the ceiling.")
    ub = unit(2, photos={"P1": "p.jpg"}, text="Stains and mould on the ceiling (Photo 1).")
    reads = {e.read_key(ua): reading([ca]), e.read_key(ub): reading([cb])}
    asked = {k: {"ans": answers(ca, **NO), "subj": SUBJ}}
    assert e.ask_current(cb, asked[k]) and cc.candidate(cb, asked[k]["ans"], SUBJ)
    (out / "ask.json").write_text(json.dumps(asked), encoding="utf-8")
    calls = []

    def ask_second(image, claims, model=None, prov=None):
        calls.append([c["conditions"][0]["damage"] for c in claims])
        return [{"model": e.second_model(), "v1": yn(0.95), "conds": [{"v3": yn(0.05)}]} for _ in claims]

    monkeypatch.setattr(e.cc, "ask_second", ask_second)
    monkeypatch.setattr(e, "_image", lambda name, photos: b"")
    for _ in range(3):
        e.stage_second(["p.jpg"], {}, [ua, ub], reads)
    assert calls == [[ca["conditions"][0]["damage"]]]  # asked once, for the first reading
    stored = json.loads((out / "second.json").read_text(encoding="utf-8"))
    assert e.second_current(ca, stored[k]) and not e.second_current(cb, stored[k])
    assert e.missing([ua, ub], reads, asked, stored, {"p.jpg": {}})["second"] == []
    assert e.current_second([ua, ub], reads, stored) == {k: stored[k]}  # scored for both readings


def test_a_second_answer_to_any_readings_exact_question_serves_the_statement(out, monkeypatch):
    # 29 Nov check: held to the statement's first reading, an answer to another reading's exact question was asked
    # again (thrown away), and an --only run, whose set text brings another reading first, and the next full run asked
    # one statement back and forth on every run. It serves every reading while it answers one of them.
    def mk(damage, photos=("P1",), scope="one"):
        return claim(quote="Stains and mould on the ceiling", photos=list(photos), scope=scope,
                     conditions=[{"words": "Stains and mould", "damage": damage, "kind": "look"}])

    ab, ba = ["water_staining", "possible_microbial_growth"], ["possible_microbial_growth", "water_staining"]
    calls = []

    def ask_second(image, claims, model=None, prov=None):
        calls.append([(image.decode(), tuple(c["conditions"][0]["damage"])) for c in claims])
        return [{"model": e.second_model(), "v1": yn(0.95), "conds": [{"v3": yn(0.05)}]} for _ in claims]

    monkeypatch.setattr(e.cc, "ask_second", ask_second)
    monkeypatch.setattr(e, "_image", lambda name, photos: name.encode())
    # two readings in two orders; the cache holds the second reading's answer
    ua = unit(1, photos={"P1": "p.jpg"}, text="Photo 1: Stains and mould on the ceiling.")
    ub = unit(2, photos={"P1": "p.jpg"}, text="Stains and mould on the ceiling (Photo 1).")
    ca, cb = mk(ab), mk(ba)
    reads = {e.read_key(ua): reading([ca]), e.read_key(ub): reading([cb])}
    k = e.ckey("p.jpg", ca)
    asked, second = {k: {"ans": answers(ca, **NO), "subj": SUBJ}}, {k: sec(cb)}
    assert not e.second_current(ca, second[k]) and e.second_current(cb, second[k])
    assert e.missing([ua, ub], reads, asked, second, {"p.jpg": {}})["second"] == []
    assert e.current_second([ua, ub], reads, second) == second
    (out / "ask.json").write_text(json.dumps(asked), encoding="utf-8")
    (out / "second.json").write_text(json.dumps(second), encoding="utf-8")
    e.stage_second(["p.jpg"], {}, [ua, ub], reads)
    assert calls == [] and json.loads((out / "second.json").read_text(encoding="utf-8")) == second  # kept as it was
    # an answer to an order no reading prints any more is asked again, about the first reading
    reads_now = {e.read_key(ua): reading([ca]), e.read_key(ub): reading([mk(ab)])}
    assert e.missing([ua, ub], reads_now, asked, second, {"p.jpg": {}})["second"] == [k]
    assert e.current_second([ua, ub], reads_now, second) == {}
    e.stage_second(["p.jpg"], {}, [ua, ub], reads_now)
    assert calls == [[("p.jpg", tuple(ab))]]
    # --only a.jpg brings the set text's reading of b.jpg's statement first; the full run reads another first
    calls.clear()
    u_b = unit(3, photos={"P1": "b.jpg"}, text="Photo 1 - Stains and mould on the ceiling.")
    u_set = unit(4, photos={"P1": "a.jpg", "P2": "b.jpg"}, text="Photos 1 and 2: Stains and mould on the ceiling.")
    reads2 = {e.read_key(u_b): reading([mk(ba)]), e.read_key(u_set): reading([mk(ab, ("P1", "P2"), "together")])}
    full, only = [u_b, u_set], [u_set]
    asked2 = {}
    for u in full:
        for _, name, _, c in e.claims_on(u, reads2):
            asked2.setdefault(e.ckey(name, c), {"ans": answers(c, **NO), "subj": SUBJ})
    (out / "ask.json").write_text(json.dumps(asked2), encoding="utf-8")
    (out / "second.json").write_text("{}", encoding="utf-8")
    for us in (only, full, only, full):
        e.stage_second(["a.jpg", "b.jpg"], {}, us, reads2)
    assert calls == [[("a.jpg", tuple(ab))], [("b.jpg", tuple(ab))]]  # each statement asked once
    stored = json.loads((out / "second.json").read_text(encoding="utf-8"))
    assert e.missing(full, reads2, asked2, stored, {"a.jpg": {}, "b.jpg": {}})["second"] == []


# ---------------------------------------------------------------- readings: today's code on the reader's raw answers
def _raw(quote="Brown water stains on the ceiling"):
    return {"first": {"notes": "", "not_visual": [], "claims": [{
        "quote": quote, "assertion": "present", "about": "", "scope": "one", "visual_subject": "the ceiling",
        "part": "ceiling", "conditions": [{"words": "Brown water stains", "damage": ["water_staining"]}],
        "extent": "not stated", "severity": "not stated", "count": 0}]}, "repair": None}


RAW_BAD = _raw("mould on the walls")  # not in the text: today's checks want a repair that was never asked


def _read_units(n):
    return [unit(i, photos={f"P{i}": f"photo{i}.jpg"}) for i in range(n)]


def test_a_unit_is_read_again_unless_its_entry_keeps_todays_raw_answers(out, monkeypatch):
    units = _read_units(5)
    k = [e.read_key(u) for u in units]
    cache = {k[0]: {"read": {"claims": []}, "model": "old"},  # stored before raw answers were kept
             k[1]: {"read": {"claims": [], "raw": _raw()}, "model": "old", "prompt_version": cr.READER_PROMPT_VERSION},
             k[2]: {"read": {"claims": [], "raw": _raw()}, "model": "old", "prompt_version": "reader-0"},
             k[3]: {"read": {"claims": [], "raw": RAW_BAD}, "model": "old", "prompt_version": cr.READER_PROMPT_VERSION}}
    (out / "reads.json").write_text(json.dumps(cache), encoding="utf-8")
    calls = []

    def read_unit(text, *, kind, refs=None, target=None, context="", model=None, think=False):
        calls.append(text)
        r = cr.settle(text, kind=kind, refs=refs, target=target, data=_raw()["first"])
        return {**r, "raw": _raw(), "meta": {"model": "qwen3.5:4b", "prompt_version": cr.READER_PROMPT_VERSION}}

    monkeypatch.setattr(e.cr, "read_unit", read_unit)
    e.stage_read(units, None)
    assert calls == [units[i]["text"] for i in (0, 2, 3, 4)]
    stored = json.loads((out / "reads.json").read_text(encoding="utf-8"))
    assert stored[k[1]]["model"] == "old"  # today's code settles it again without a model call
    for i in (0, 2, 3, 4):
        assert stored[k[i]]["prompt_version"] == cr.READER_PROMPT_VERSION and stored[k[i]]["model"] == "qwen3.5:4b"
        assert stored[k[i]]["read"]["raw"] == _raw() and "meta" not in stored[k[i]]["read"]
        assert e.read_current(units[i], stored[k[i]])


def test_a_reading_with_no_raw_answers_stops_the_read_stage(out, monkeypatch):
    monkeypatch.setattr(e.cr, "read_unit", lambda text, **kw: {"claims": [], "meta": {"model": "qwen3.5:4b"}})
    with pytest.raises(SystemExit) as x:
        e.stage_read(_read_units(1), None)
    assert "no raw answers" in str(x.value)
    assert not (out / "reads.json").exists()


def test_the_cached_readings_are_settled_again_by_todays_code():
    units = _read_units(3)
    k = [e.read_key(u) for u in units]
    stale = claim(quote="Brown water stains on the ceiling", visual_subject="the old reading's subject")
    today = cr.READER_PROMPT_VERSION
    reads = {k[0]: {"read": {"claims": [stale], "raw": _raw()}, "model": "qwen3.5:4b", "prompt_version": today},
             k[1]: {"read": {"claims": [stale]}, "model": "qwen3.5:4b"},  # no raw: amended again
             k[2]: {"read": {"claims": [stale], "raw": RAW_BAD}, "model": "qwen3.5:4b", "prompt_version": today}}
    got = e.amended(units, reads)
    assert [c["visual_subject"] for c in got[k[0]]["read"]["claims"]] == ["the ceiling"]  # settled from raw
    assert got[k[0]]["read"]["raw"] == _raw() and got[k[0]]["model"] == "qwen3.5:4b"
    (c1,) = got[k[1]]["read"]["claims"]
    assert c1["visual_subject"] == "the old reading's subject" and c1.get("amended") == cr.AMEND_VERSION
    assert k[2] not in got  # read again
    # the GPU stages may reuse the amended reading; scoring never does (it has no raw answers)
    assert e.missing(units, got, {}, {}, {u["photos"][f"P{i}"]: {} for i, u in enumerate(units)})["read"] == [
        "t:1", "t:2"]


def test_scoring_counts_a_reading_not_made_by_todays_reader_as_a_text_to_read_again(out, monkeypatch):
    # amended() still gives a reading stored before raw answers were kept (amended again) and one stored under another
    # prompt version (settled from its raw answers), so the GPU stages may reuse them; scored, either would describe
    # another reading path than today's, so scoring stops with "run --stage read", on every split
    units = _read_units(3)
    k = [e.read_key(u) for u in units]
    reads = {k[0]: {"read": {"claims": [], "raw": _raw()}, "model": "qwen3.5:4b",
                    "prompt_version": cr.READER_PROMPT_VERSION},  # today's reader
             k[1]: {"read": {"claims": [claim()]}, "model": "qwen3.5:4b"},  # no raw answers
             k[2]: {"read": {"claims": [], "raw": _raw()}, "model": "qwen3.5:4b", "prompt_version": "reader-1"}}
    got = e.amended(units, reads)
    assert set(got) == set(k) and all(got[x]["read"]["claims"] for x in k)
    v5c = {f"photo{i}.jpg": _v5("an office ceiling") for i in range(3)}
    gap = e.missing(units, got, {}, {}, v5c)
    assert gap["read"] == ["t:1", "t:2"]
    assert gap["ask"] == [e.ckey("photo0.jpg", c) for c in got[k[0]]["read"]["claims"]]  # today's reading is checked
    for f, d in (("reads.json", reads), ("ask.json", {}), ("second.json", {}), ("v5.json", v5c)):
        (out / f).write_text(json.dumps(d), encoding="utf-8")
    th = out / "thresholds_fit.json"
    th.write_text(json.dumps({**cc.TH, "version": e.FIT_VERSION, "fitted_with": e.code_versions()}), encoding="utf-8")
    monkeypatch.setattr(e, "load", lambda split: ({}, units))
    monkeypatch.setattr(e, "score", lambda *a, **kw: pytest.fail("scored a reading not made by today's reader"))
    for argv in (["--split", "dev"], ["--split", "dev", "--fit"], ["--split", "test", "--th", str(th)]):
        with pytest.raises(SystemExit) as x:
            e.main(["--stage", "score", *argv])
        assert "2 text(s) with no usable reading" in str(x.value) and "run --stage read" in str(x.value), argv
    assert not list(out.glob("*_results.json"))


def test_the_evals_repair_notes_are_the_ones_read_unit_asks_about(monkeypatch):
    # _first_notes stands for the notes read_unit's repair prompt carries: pinned to read_unit itself (a stand-in
    # provider records the repair prompt; no model is called)
    sent = []

    class Prov:
        def chat_json(self, *, model, system, prompt, schema=None, task="", **kw):
            sent.append((task, prompt))
            return json.loads(json.dumps((RAW_BAD if task == "claims_read" else _raw())["first"])), {"model": model}

    monkeypatch.setattr("app.vision.providers.ollama.OllamaProvider", lambda *a, **k: Prov())
    (u,) = _read_units(1)
    r = cr.read_unit(u["text"], kind=u["kind"], refs=u["refs"], target=u["target"], model="m")
    (prompt,) = [p for task, p in sent if task == "claims_repair"]
    asked = prompt.split("had these problems:\n", 1)[1].split("\nRead the text again", 1)[0].split("\n")
    assert [x.removeprefix("- ") for x in asked] == e._first_notes(u, r["raw"]) != []


def test_a_reading_whose_repair_answered_other_notes_is_read_again(out, monkeypatch):
    # 30 Nov check: a repair is asked with the notes the checks write at read time. Once the checks change, a cached
    # repair may answer other notes: read_current and missing() kept it, and settle_raw marked it repaired for today's
    # notes (a repair asked about one statement was kept as the repair of two). An entry keeps the notes its repair was
    # asked with, and the text is read again when today's checks write others; one stored before keeps no record.
    units = _read_units(4)
    k = [e.read_key(u) for u in units]
    now = e._first_notes(units[0], RAW_BAD)  # the first answer's quote is not in the text: copy it exactly
    assert now and all(e._first_notes(u, RAW_BAD) == now for u in units)
    repaired = {"first": RAW_BAD["first"], "repair": _raw()["first"]}
    base = {"model": "qwen3.5:4b", "prompt_version": cr.READER_PROMPT_VERSION}
    cache = {k[0]: {"read": {"claims": [], "raw": repaired}, **base,
                    "repair_notes": ['"stains" is not word for word in the text: copy the quote exactly.']},  # others
             k[1]: {"read": {"claims": [], "raw": repaired}, **base, "repair_notes": now},  # today's notes
             k[2]: {"read": {"claims": [], "raw": repaired}, **base},  # stored before the notes were kept
             # today's checks want no repair of this first answer: settle_raw never reads the repair
             k[3]: {"read": {"claims": [], "raw": {"first": _raw()["first"], "repair": _raw()["first"]}}, **base,
                    "repair_notes": ["another note"]}}
    assert [e.read_current(u, cache[x]) for u, x in zip(units, k)] == [False, True, True, True]
    v5c = {f"photo{i}.jpg": {} for i in range(4)}
    got = e.amended(units, cache)
    assert set(got) == set(k)  # the GPU stages may still reuse it; scoring never does
    assert e.missing(units, got, {}, {}, v5c)["read"] == ["t:0"]
    (out / "reads.json").write_text(json.dumps(cache), encoding="utf-8")
    calls = []

    def read_unit(text, *, kind, refs=None, target=None, context="", model=None, think=False):
        calls.append(text)
        raw = {"first": RAW_BAD["first"], "repair": _raw()["first"]}  # asked about today's notes
        r = cr.settle_raw(text, kind=kind, refs=refs, target=target, raw=raw)
        return {**r, "raw": raw, "meta": {"model": "qwen3.5:4b", "prompt_version": cr.READER_PROMPT_VERSION}}

    monkeypatch.setattr(e.cr, "read_unit", read_unit)
    e.stage_read(units, None)
    assert calls == [units[0]["text"]]
    stored = json.loads((out / "reads.json").read_text(encoding="utf-8"))
    assert stored[k[0]]["repair_notes"] == now and e.read_current(units[0], stored[k[0]])
    assert {x: stored[x] for x in k[1:]} == {x: cache[x] for x in k[1:]}  # kept as they were
    e.stage_read(units, None)
    assert len(calls) == 1  # nothing left to read
    assert e.missing(units, e.amended(units, stored), {}, {}, v5c)["read"] == []
