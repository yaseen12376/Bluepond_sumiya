"""The second fresh photo set (app/eval/fresh2.py, prereg_fresh2.py): set-up only, no model calls, no downloads."""
import json

from app.eval import fresh2 as f2
from app.eval import prereg_fresh2 as pf
from app.eval import rooms_fresh as rf


def test_patched_points_rooms_fresh_here_and_restores_it():
    before = rf.SRC, rf.OUT, rf.SPLIT, rf.SOURCES, rf.used_before
    with f2.patched() as r:
        assert (r.SRC, r.OUT, r.SPLIT, r.SOURCES) == (f2.SRC, f2.OUT, "fresh2", f2.SOURCES)
        with r.fresh() as rph:  # rooms_photo follows rooms_fresh's folders inside
            assert (rph.SRC, rph.OUT) == (f2.SRC, f2.OUT)
    assert (rf.SRC, rf.OUT, rf.SPLIT, rf.SOURCES, rf.used_before) == before


def test_used_before_holds_the_4dec_fresh_set():
    titles, sha1s = f2.used_before()
    first = json.loads((rf.SRC / "candidates.json").read_text(encoding="utf-8"))[0]
    assert rf._norm(first["title"]) in titles and first["sha1"] in sha1s
    old_titles, _ = f2._used_before_4dec()
    assert old_titles < titles  # Track A's and the fixed lists' too
    with f2.patched() as r:  # as harvest() calls it: inside the patch, rooms_fresh.SRC is this set's folder
        assert r.used_before() == (titles, sha1s)


def test_words_gate_uses_words_v1_bars():
    x = {"true_n": 100, "true_disagreed": 5, "clear_n": 100, "clear_caught": 92, "clear_wilson_low": 0.85}
    assert pf.words_gate(x)
    assert not pf.words_gate({**x, "true_disagreed": 6})
    assert not pf.words_gate({**x, "clear_caught": 89})
    assert not pf.words_gate({**x, "clear_wilson_low": 0.79})
