"""The fresh photo set's own rules (app/eval/rooms_fresh.py, app/eval/prereg_fresh.py): no model is called."""
from __future__ import annotations

import pytest

from app.eval import prereg_fresh as pf
from app.eval import rooms_fresh as rf
from app.eval import rooms_photo as rph


def test_fresh_points_track_as_code_at_its_own_folders_and_back():
    old = rph.SRC, rph.OUT
    track_a = rph.label_prompt()
    with rf.fresh() as r:
        assert (r.SRC, r.OUT) == (rf.SRC, rf.OUT)
        fresh = r.label_prompt()
    assert (rph.SRC, rph.OUT) == old
    # word for word Track A's instructions; only the folder named differs
    assert fresh.replace(rf.OUT.as_posix(), "<out>") == track_a.replace(rph.OUT.as_posix(), "<out>")


def test_a_photo_used_before_is_known_by_any_spelling_of_its_title():
    assert rf._norm("File:Ceiling_water_damage.jpg") == rf._norm("b/b9/Ceiling_water_damage.jpg") \
        == rf._norm("Ceiling  water damage.jpg") == "ceiling water damage.jpg"


def test_each_photo_is_said_true_clearly_false_and_subtly_false():
    ms = [{"sha256": "a", "file": "x.jpg", "subject": "wall",
           "label": {"surfaces": {"wall": {"visible": "yes", "condition": "light"},
                                  "carpet": {"visible": "yes", "condition": "heavy"}}}},
          {"sha256": "b", "file": "y.jpg", "subject": "mixed",
           "label": {"surfaces": {"ceiling": {"visible": "partly", "condition": "heavy"},
                                  "wall": {"visible": "no", "condition": "cannot_tell"}}}},
          {"sha256": "c", "file": "z.jpg", "subject": "carpet",
           "label": {"surfaces": {"carpet": {"visible": "no", "condition": "cannot_tell"}}}}]
    d = rf.words_items(ms)
    assert [(x["sha256"], x["surface"], x["kind"]) for x in d] == [
        ("a", "wall", "true"), ("a", "wall", "clear_false"), ("a", "wall", "subtle_false"),
        ("b", "ceiling", "true"), ("b", "ceiling", "clear_false"), ("b", "ceiling", "subtle_false")]
    assert "light staining" in d[0]["say"] and "heavily damaged" in d[1]["say"]
    assert "clearly damaged" in d[2]["say"]  # light-at-most said to be moderate: across the line
    assert "light staining" in d[5]["say"]  # heavy said to be light: across the line


def test_the_words_gate_counts_a_cannot_tell_as_neither_catch_nor_alarm():
    items = [{"sha256": str(i), "surface": "wall", "kind": k} for i in range(20) for k in ("true", "clear_false")]
    cache = {f"{i}|wall|true": {"raw": {"agrees": "agree" if i else "cannot_tell"}, "sec": 1} for i in range(20)}
    cache.update({f"{i}|wall|clear_false": {"raw": {"agrees": "disagree"}, "sec": 1} for i in range(20)})
    s = rf.score_words(items, cache)
    assert s["true"]["disagreed"] == 0 and s["true"]["cannot_tell"] == 1
    assert s["clear_false"]["caught"] == 20 and s["gate"] is True  # 20/20: Wilson low 0.84
    cache["0|wall|true"] = {"raw": {"agrees": "disagree"}, "sec": 1}
    assert rf.score_words(items, cache)["gate"] is True  # 1 of 20 true sentences disagreed: 5%, the bar allows it
    cache["1|wall|true"] = {"raw": {"agrees": "disagree"}, "sec": 1}
    assert rf.score_words(items, cache)["gate"] is False  # 2 of 20: 10%
    cache["1|wall|true"] = {"raw": {"agrees": "agree"}, "sec": 1}
    cache["2|wall|clear_false"] = {"raw": {"agrees": "cannot_tell"}, "sec": 1}
    cache["3|wall|clear_false"] = {"raw": {"agrees": "agree"}, "sec": 1}
    assert rf.score_words(items, cache)["gate"] is False  # 18/20 caught: 90%, but Wilson low 0.70


def test_the_combo_bars_are_track_as_own():
    from app.eval import prereg_rooms

    assert pf.COMBO_BARS == prereg_rooms.BARS


def test_plan_then_freeze_then_one_score(tmp_path, monkeypatch):
    monkeypatch.setattr(pf, "PLAN", tmp_path / "plan.json")
    monkeypatch.setattr(pf, "FREEZE", tmp_path / "freeze.json")
    monkeypatch.setattr(pf, "SCORED", tmp_path / "scored.json")
    monkeypatch.setattr(pf, "digests", lambda: {"m": "d1"})
    with pytest.raises(SystemExit):
        pf.guard()  # not frozen
    with pytest.raises(SystemExit):
        pf.freeze()  # no plan yet
    pf.plan()
    with pytest.raises(SystemExit):
        pf.plan()  # written once
    assert pf.freeze()["changed_since_plan"] == []
    assert pf.verify() == []
    pf.guard()
    monkeypatch.setattr(pf, "digests", lambda: {"m": "d2"})  # the model was re-pulled
    with pytest.raises(SystemExit):
        pf.guard()
    monkeypatch.setattr(pf, "digests", lambda: {"m": "d1"})
    pf.mark_scored()
    with pytest.raises(SystemExit):
        pf.guard()  # scored once
