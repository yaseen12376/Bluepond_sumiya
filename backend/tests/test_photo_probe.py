"""The quick photo probe's own rules (app/eval/photo_probe.py): no model is called."""
from __future__ import annotations

from app.eval import photo_probe as pp


def _surf(frame, mark, cond):
    return {"in_frame": frame, "any_mark": mark, "condition": cond}


def test_look_first_turns_no_mark_into_none_and_out_of_frame_into_cannot_tell():
    r = pp.norm2({"view": "whole_room", "whole_ceiling_in_frame": "no", "whole_floor_in_frame": "yes",
                  "surfaces": {"carpet": _surf("no", "yes", "heavy"), "hard_floor": _surf("yes", "no", "light"),
                               "wall": _surf("partly", "yes", "none"), "ceiling": _surf("yes", "cannot_tell", "moderate")}})
    assert r["surfaces"] == {"carpet": "cannot_tell", "hard_floor": "none", "wall": "light", "ceiling": "cannot_tell"}
    assert r["view"] == "whole_room" and r["view_by_code"] == "whole_room"
    assert r["view_by_walls"] == "part_of_room"  # no wall count given
    r = pp.norm2({"view": "whole_room", "walls_in_view": "3", "whole_ceiling_in_frame": "no",
                  "whole_floor_in_frame": "cannot_tell", "surfaces": {}})
    assert r["view_by_code"] == "part_of_room"  # whole room by its own word, but neither ceiling nor floor whole
    assert r["view_by_walls"] == "whole_room"
    assert pp.norm2({"view": "close_up", "walls_in_view": "4"})["view_by_walls"] == "close_up"  # never widened
    assert pp.norm2(None)["surfaces"] == dict.fromkeys(("carpet", "hard_floor", "wall", "ceiling"), "cannot_tell")


def test_rp3_goes_through_the_readers_two_reads_with_its_own_prompt(monkeypatch):
    import io

    from PIL import Image

    from app.vision import providers
    from app.vision.tasks import room_photo as rp

    seen = []

    def stub(**kw):
        seen.append((kw["prompt"], kw["schema"]["properties"]["surfaces"]["required"], kw["num_predict"]))
        first = len(seen) == 1
        return {"walls_in_view": "3", "view": "whole_room" if first else "part_of_room",
                "whole_ceiling_in_frame": "no", "whole_floor_in_frame": "no",
                "items": {"light": [[500, 100]], "recessed_light": [], "fan": [], "water_heater": [], "toilet": []},
                "surfaces": {"carpet": _surf("yes", "no", "none"), "hard_floor": _surf("no", "no", "none"),
                             "wall": _surf("yes", "yes", "none"), "ceiling": _surf("partly", "no", "light")}}, {}

    monkeypatch.setattr(providers, "chat_json", stub)
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), "white").save(buf, "JPEG")
    fmt = {"order": "yxyx", "scale": 1000}
    content, _ = rp.read(buf.getvalue(), "gemma4:e4b", call=pp.rp3_call(fmt))
    assert [s[1][0] for s in seen] == ["carpet", "ceiling"]  # the second read lists surfaces in reverse
    assert all(pp.RUG.strip() in s[0] and s[2] == 1100 for s in seen)
    assert content["view"] == "part_of_room"  # merge keeps the narrower view
    got = {s["surface"]: (s["visible"], s["condition"]) for s in content["surfaces"]}
    assert got == {"carpet": ("yes", "none"), "hard_floor": ("no", "cannot_tell"), "wall": ("yes", "light"),
                   "ceiling": ("partly", "none")}  # a seen mark graded none counts as light; no mark is none
    assert {c["item"]: c["count"] for c in content["items"]}["light"] == 1


def test_the_look_first_prompt_without_the_rug_line_is_rp2():
    fmt = {"order": "xyxy", "scale": 1000}
    assert pp.look_first_prompt(fmt, 1) == pp.prompt2(fmt) and pp.RUG.strip() not in pp.prompt2(fmt)
    assert pp.look_first_schema(-1)["properties"]["surfaces"]["required"][0] == "ceiling"


def test_two_models_combined_flag_only_where_both_agree():
    def read(view, light, wall, ceiling, agree=True):
        return {"view": view, "items": [{"item": "light", "count": light, "reads_agree": agree}],
                "surfaces": [{"surface": "wall", "visible": "yes", "condition": wall},
                             {"surface": "ceiling", "visible": ceiling[0], "condition": ceiling[1]}]}
    a = read("whole_room", 2, "light", ("yes", "none"))
    b = read("part_of_room", 2, "moderate", ("no", "cannot_tell"))
    c = pp.combine_reads(a, b)
    assert c["view"] == "part_of_room"  # the narrower view
    assert {s["surface"]: (s["visible"], s["condition"]) for s in c["surfaces"]} == {
        "wall": ("yes", "moderate"), "ceiling": ("no", "cannot_tell")}  # heavier; one model unsure means unsure
    assert c["items"][0]["count"] == 2 and c["items"][0]["reads_agree"]
    assert pp.combine_reads(a, read("whole_room", 1, "light", ("yes", "none")))["items"][0]["count"] is None
    assert pp.combine_reads(a, read("whole_room", 2, "light", ("yes", "none"), agree=False))["items"][0]["count"] is None


def test_kinds_name_the_baselines_failures():
    m = {"set": "count", "label": {"view": "part_of_room", "counts": {"light": 1},
                                   "surfaces": {"wall": {"visible": "yes", "condition": "none"},
                                                "carpet": {"visible": "no", "condition": "cannot_tell"}}}}
    read = {"view": "whole_room", "surfaces": [{"surface": "wall", "condition": "light"},
                                               {"surface": "carpet", "condition": "light"}]}
    assert pp.kinds_of(m, read) == {"view_trap", "none_trap", "unseen_trap"}


def test_each_doc_sentence_is_said_true_and_false(monkeypatch):
    monkeypatch.setattr(pp, "probe_set", lambda: [
        {"sha256": "a", "file": "x.jpg", "subject": "carpet",
         "label": {"surfaces": {"carpet": {"visible": "yes", "condition": "light"},
                                "wall": {"visible": "yes", "condition": "heavy"}}}},
        {"sha256": "b", "file": "y.jpg", "subject": "room",
         "label": {"surfaces": {"ceiling": {"visible": "no", "condition": "cannot_tell"}}}}])
    d = pp.doc_items()
    assert [(x["surface"], x["true"]) for x in d] == [("carpet", True), ("carpet", False)]  # nothing visible on b
    assert d[0]["say"] == "The carpet has light staining only." and "heavily damaged" in d[1]["say"]
