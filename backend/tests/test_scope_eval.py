"""scope-v1 eval (app.eval.scope): verdicts on hand-placed readings, the gates, the dev fit's tie-breaks, the held-out
score-once guard, and the pre-registered sets of the 1 Dec texts. No model, no GPU."""
from __future__ import annotations

import json

import pytest

from app.eval import claim_check as cce
from app.eval import prereg
from app.eval import scope as se

DOOR = [0.2, 0.1, 0.8, 0.95]
BIG = {"kind": "estimate_line", "text": "R&R Door - exterior steel, prehung"}
SMALL = {"kind": "estimate_line", "text": "Repair - door slab, patch small dent"}
FROZEN = {"grid": prereg.SCOPE_GRID, "prior": prereg.SCOPE_PRIOR, "bars": prereg.BARS}


def unit(t: dict, label: str, split: str = "dev") -> dict:
    return {"id": f"{split}:0", "split": split, "photo": "p.jpg", "label": label, **t}


def items(present: str = "yes", whole: bool = True) -> dict:
    return {se.item_key("p.jpg", "door"): {"content": {"item": "door", "present": present, "box": DOOR if present == "yes" else None,
                                                       "whole": whole, "version": "item-box-v1"}}}


def v5(*boxes: dict) -> dict:
    return {"p.jpg": {"observations": list(boxes)}}


def box(bbox, severity="minor", check="kept") -> dict:
    return {"component": "door", "damage_type": "dent", "severity": severity, "bbox": bbox, "check": check}


SPOT = [0.45, 0.5, 0.5, 0.55]  # about 1% of the door
MOST = [0.2, 0.1, 0.8, 0.9]  # most of the door


def verdict(t, v5c, it, small=0.15, big=0.5) -> str:
    return se.verdict_of(unit(t, "fits"), v5c, it, small, big)["verdict"]


# ---------------------------------------------------------------- the text side is the app's own
def test_text_side_reads_the_amount_asked_for():
    assert [(m.component, said) for m, said in se.mentions(BIG)] == [("door", "big")]
    assert [(m.component, said) for m, said in se.mentions(SMALL)] == [("door", "small")]
    assert se.mentions({"kind": "report", "text": "The adjuster inspected the property on Monday."}) == []


# ---------------------------------------------------------------- verdicts
def test_replace_over_one_small_mark_is_smaller():
    assert verdict(BIG, v5(box(SPOT)), items()) == "smaller"


def test_severe_damage_or_a_box_in_doubt_blocks_smaller():
    assert verdict(BIG, v5(box(SPOT, "severe")), items()) == "not_flagged"
    assert verdict(BIG, v5(box(SPOT), box(MOST, "moderate", "unsure")), items()) == "not_flagged"


def test_replace_over_no_box_is_not_flagged():
    """NEEDS_A_BOX: a reader that saw nothing on the item is not proof the item is fine."""
    assert verdict(BIG, v5(), items()) == "not_flagged"


def test_repair_over_damage_across_most_of_the_item_is_larger():
    assert verdict(SMALL, v5(box(MOST, "moderate")), items()) == "larger"
    assert verdict(SMALL, v5(box(SPOT, "severe")), items()) == "larger"
    assert verdict(SMALL, v5(box(SPOT)), items()) == "not_flagged"


def test_an_item_not_found_or_cut_off_gives_no_reading():
    assert verdict(BIG, v5(box(SPOT)), items(present="no")) == "no_reading"
    assert verdict(BIG, v5(box(SPOT)), items(whole=False)) == "no_reading"
    assert verdict(BIG, v5(box(SPOT)), {}) == "no_reading"


def test_a_text_naming_no_item_with_an_amount_is_not_checked():
    assert verdict({"kind": "report", "text": "The adjuster inspected the property on Monday."}, v5(), items()) == "not_checked"


def test_the_threshold_moves_the_verdict():
    nine = [0.2, 0.1, 0.8, 0.25]  # about 18% of the door
    assert verdict(BIG, v5(box(nine)), items(), small=0.15) == "not_flagged"
    assert verdict(BIG, v5(box(nine)), items(), small=0.2) == "smaller"


# ---------------------------------------------------------------- gates
def rows(right=0, wrong_fits=0, fits=0, unseen=0, unseen_flagged=0) -> list[dict]:
    return ([{"label": "smaller", "verdict": "smaller"}] * right + [{"label": "fits", "verdict": "smaller"}] * wrong_fits
            + [{"label": "fits", "verdict": "not_flagged"}] * fits + [{"label": "unseen", "verdict": "no_reading"}] * unseen
            + [{"label": "unseen", "verdict": "larger"}] * unseen_flagged)


def test_wilson_needs_sixteen_clean_flags():
    assert se.gates_pass(se.summarize(rows(right=16, fits=50)), FROZEN["bars"])
    assert not se.gates_pass(se.summarize(rows(right=15, fits=50)), FROZEN["bars"])


def test_fits_flagged_and_unseen_flagged_have_their_own_bars():
    assert not se.gates_pass(se.summarize(rows(right=40, wrong_fits=2, fits=40)), FROZEN["bars"])  # 2 of 42 fits: 4.8%
    assert se.gates_pass(se.summarize(rows(right=40, unseen=19, unseen_flagged=1)), FROZEN["bars"])
    g = se.summarize(rows(right=40, unseen=18, unseen_flagged=2))
    assert g["gates"]["unseen_flagged"] == 2 and not se.gates_pass(g, FROZEN["bars"])  # max(1, 5% of 20) = 1


# ---------------------------------------------------------------- the dev fit
def test_fit_takes_most_right_then_fewest_wrong_then_the_stricter(monkeypatch):
    right = {0.05: 10, 0.1: 20, 0.15: 20, 0.2: 20, 0.25: 22}
    wrong = {0.05: 0, 0.1: 0, 0.15: 0, 0.2: 1, 0.25: 5}
    monkeypatch.setattr(se, "score", lambda u, v, i, small, big: se.summarize(rows(right=right[small], wrong_fits=wrong[small], fits=300)))
    f = se.fit([], {}, {}, FROZEN)
    assert (f["small"], f["big"], f["from"]) == (0.1, 0.7, "dev fit")  # 0.1 and 0.15 tie: the stricter wins
    assert f["passing"] == 8 and f["tried"] == 20


def test_fit_falls_back_to_the_prior_when_nothing_passes(monkeypatch):
    monkeypatch.setattr(se, "score", lambda *a: se.summarize(rows(right=5, fits=30)))
    f = se.fit([], {}, {}, FROZEN)
    assert (f["small"], f["big"]) == (0.15, 0.5) and f["from"].startswith("prior")


# ---------------------------------------------------------------- held out: once, at an unchanged fit
@pytest.fixture
def held(monkeypatch, tmp_path):
    monkeypatch.setattr(se, "OUT", tmp_path)
    monkeypatch.setattr(prereg, "frozen", lambda: {"scope_v1": FROZEN})
    monkeypatch.setattr(prereg, "verify", lambda group: [])
    monkeypatch.setattr(se, "load", lambda split: ({"p.jpg": ("x", "")}, [unit(BIG, "smaller", "test")]))
    monkeypatch.setattr(se, "check_sets", lambda units: [])
    monkeypatch.setattr(se, "gaps", lambda *a: {"v5": [], "items": [], "stale": []})
    monkeypatch.setattr(se, "fitted_with", lambda: {"scope_eval": "a", "texts": "b", "prereg": "c"})
    return tmp_path


def test_held_out_is_scored_once(held, monkeypatch, capsys):
    cce._save(held / "held_results.json", {"scored_at": "2026-12-01", "thresholds": {"small": 0.1}, "pass": False,
                                           "gates": {}, "by_split": {}})
    monkeypatch.setattr(se, "score", lambda *a: pytest.fail("the held-out set was scored a second time"))
    se.main(["--stage", "score", "--split", "held"])
    assert "scored once" in capsys.readouterr().out


def test_held_out_refuses_a_fit_made_with_other_code(held):
    cce._save(held / "fit.json", {"small": 0.1, "big": 0.7, "from": "dev fit", "fitted_with": {"scope_eval": "old"}})
    with pytest.raises(SystemExit, match="changed since the dev fit"):
        se.main(["--stage", "score", "--split", "held"])


def test_held_out_scores_and_stores_its_result(held):
    cce._save(held / "fit.json", {"small": 0.1, "big": 0.7, "from": "dev fit", "fitted_with": se.fitted_with()})
    se.main(["--stage", "score", "--split", "held"])
    res = json.loads((held / "held_results.json").read_text(encoding="utf-8"))
    assert res["thresholds"] == {"small": 0.1, "big": 0.7, "from": "dev fit"} and set(res["by_split"]) == {"test", "scope"}


def test_scoring_refuses_gaps_in_the_cache(held, monkeypatch):
    monkeypatch.setattr(se, "gaps", lambda *a: {"v5": ["p.jpg"], "items": [], "stale": []})
    with pytest.raises(SystemExit, match="gaps"):
        se.main(["--stage", "score", "--split", "dev"])


# ---------------------------------------------------------------- the 1 Dec texts
def test_scope_texts_sit_in_their_preregistered_sets():
    from app.eval import photo_texts, photo_texts_scope, photo_texts_test, scope_texts

    photos, units = se.load("all")
    assert se.check_sets(units) == []
    assert {u["label"] for u in units} <= set(se.LABELS) and {u["kind"] for u in units} <= set(se.DOC)
    source = {"dev": photo_texts.PHOTOS, "test": photo_texts_test.PHOTOS, "scope": photo_texts_scope.PHOTOS}
    for u in units:
        assert scope_texts.PHOTOS[u["photo"]][0] == source[u["split"]][u["photo"]][0], u["photo"]
    assert {u["split"] for u in se.load("held")[1]} == {"test", "scope"}


def test_claims_eval_loads_the_1_dec_photos_apart_from_dev():
    photos, units = cce.load("scope")
    assert len(photos) == 42 and units and {u["label"] for u in units} <= set(cce.LABELS)
    dev, _ = cce.load("dev")
    assert not set(photos) & set(dev)
    held, hunits = cce.load("held")
    assert set(photos) <= set(held) and len(hunits) > len(units)
