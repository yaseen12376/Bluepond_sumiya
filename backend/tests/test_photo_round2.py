"""Quick photo round 2 (app/eval/photo_round2.py): the code-side rules, no model calls."""
import io

from PIL import Image

from app.eval import photo_round2 as r2


def test_said_grade_matches_the_sentences():
    # clear false: overstated on light-at-most surfaces, "no damage" on damaged ones; subtle: one step across the line
    assert [r2.said_grade("true", g) for g in r2.GRADES] == list(r2.GRADES)
    assert [r2.said_grade("clear_false", g) for g in r2.GRADES] == ["heavy", "heavy", "none", "none"]
    assert [r2.said_grade("subtle_false", g) for g in r2.GRADES] == ["moderate", "moderate", "light", "light"]


def test_w1_compares_sides_of_the_flag_line():
    assert r2.w1_answer("light", "heavy") == "disagree"  # the client's case: light staining written up as replace
    assert r2.w1_answer("heavy", "none") == "disagree"
    assert r2.w1_answer("moderate", "heavy") == "agree"  # same side: not this check's business
    assert r2.w1_answer("none", "light") == "agree"
    assert r2.w1_answer(None, "heavy") == "cannot_tell"
    assert r2.w1_answer("cannot_tell", "none") == "cannot_tell"


def test_w2_bar_reads_the_disagree_probability():
    raw = {"answer": "agree", "p": {"agree": 0.7, "disagree": 0.25, "cannot_tell": 0.05}}
    assert r2.w2_answer(raw, 0.5) == "agree"
    assert r2.w2_answer(raw, 0.2) == "disagree"
    assert r2.w2_answer({"p": {}}, 0.5) is None
    assert r2.w2_answer(None, 0.5) is None


def test_seen_only_drops_grades_of_surfaces_not_in_the_photo():
    c = {"view": "whole_room", "items": [], "surfaces": [
        {"surface": "carpet", "visible": "no", "condition": "light"},
        {"surface": "wall", "visible": "partly", "condition": "light"}]}
    out = r2.seen_only(c)
    assert [s["condition"] for s in out["surfaces"]] == ["cannot_tell", "light"]
    assert c["surfaces"][0]["condition"] == "light"  # the input is left as it was


def test_label_pair_follows_rooms_photo_score():
    m = {"label": {"surfaces": {"carpet": {"visible": "no", "condition": "light"},
                                "wall": {"visible": "yes", "condition": "light"},
                                "ceiling": {"visible": "partly", "condition": "heavy"},
                                "hard_floor": {"visible": "yes", "condition": "cannot_tell"}}}}
    assert [r2.label_pair(m, s) for s in ("carpet", "wall", "ceiling", "hard_floor")] == ["unseen", "extra", "fits", "unseen"]


def test_crop_pads_keeps_a_minimum_and_enlarges():
    b = io.BytesIO()
    Image.new("RGB", (1280, 960), "white").save(b, "JPEG")
    out = Image.open(io.BytesIO(r2.crop(b.getvalue(), [0.45, 0.45, 0.5, 0.5])))
    assert max(out.size) == r2.ZOOM_SIDE  # a small box is enlarged to the long side sent
    # the crop is at least MIN_SIDE of the frame each way: 320 x 240 px of 1280 x 960, so the same 4:3 shape
    assert abs(out.width / out.height - 4 / 3) < 0.02


def test_grade_from_follows_the_rubric():
    no = {k: 0.0 for k in r2.INDICATORS}
    assert r2.grade_from(no) == "none"
    assert r2.grade_from({**no, "broken": 0.9}) == "none"  # no mark seen: the rest is not asked
    assert r2.grade_from({**no, "mark": 0.9}) == "light"
    assert r2.grade_from({**no, "mark": 0.9, "peel": 0.6}) == "moderate"
    assert r2.grade_from({**no, "mark": 0.9, "big": 0.6, "sag": 0.7}) == "heavy"
    assert r2.grade_from({**no, "mark": 0.6, "most": 0.4}, bar=0.5) == "light"


def test_indicators_fill_unasked_questions_only_after_no_mark():
    sha, s = "x", "wall"
    seen = {f"{sha}|{s}|ind_mark": {"raw": {"p": {"yes": 0.1, "no": 0.9}}}}
    assert r2.indicators(seen, sha, s) == {k: (0.1 if k == "mark" else 0.0) for k in r2.INDICATORS}
    marked = {f"{sha}|{s}|ind_mark": {"raw": {"p": {"yes": 0.9, "no": 0.1}}}}
    assert r2.indicators(marked, sha, s) is None  # a mark seen but the rest not asked yet: not a grade
    assert r2.indicators({}, sha, s) is None
