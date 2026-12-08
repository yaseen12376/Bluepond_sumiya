"""The outdoor photo read (photo-context v3, 8 Dec 2026, PHOTO_EXTERIOR): a photo the quick look sees outside gets a
read that names the outdoor parts and what damage to each looks like, and stores the part as part_detail beside one of
today's components. Indoor photos, and every photo with the switch off, read exactly as before. Model calls mocked."""
from __future__ import annotations

from app.vision.tasks import photo_v5 as v5
from tests.test_photo_v5 import QWEN, _box, _jpeg, _read, model  # noqa: F401  (the scripted-model fixture)

OUTSIDE = {"subject": "house roof edge with torn gutter", "scene": "exterior", "damage_visible": "no"}
INSIDE = {"subject": "kitchen ceiling", "scene": "room", "damage_visible": "yes"}


def _gutter() -> dict:
    return {**_box("sagging_collapse", "wall"), "part_detail": "gutter"}


def test_off_an_outside_photo_the_quick_look_calls_clean_is_not_read(model, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PHOTO_EXTERIOR", "off")
    model.answers = {"photo_quick": [dict(OUTSIDE)]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, second_model="")
    assert [c["task"] for c in model] == ["photo_quick"] and "outdoor_read" not in r


def test_on_an_outside_photo_gets_the_outdoor_read(model, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PHOTO_EXTERIOR", "on")
    model.answers = {"photo_quick": [dict(OUTSIDE)], "photo_read": [_read([_gutter()], subject="roof edge")],
                     "photo_check": [{"c1_damage": ["sagging_collapse"], "c1_clean": "no"}]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, second_model="")
    assert [c["task"] for c in model] == ["photo_quick", "photo_read", "photo_check"]  # the quick look's "no" waits
    read = model[1]
    assert "part_detail" in read["prompt"] and "a tarp (a temporary cover)" in read["prompt"]
    assert "soffit_fascia = the underside of the eaves" in read["prompt"]
    assert "part_detail" in read["schema"]["properties"]["observations"]["items"]["required"]
    o = r["observations"][0]
    assert o["component"] == "exterior" and o["part_detail"] == "gutter"  # the component follows the outdoor part
    assert "the gutter in image 1" in model[2]["prompt"] and "a tarp" in model[2]["prompt"]
    assert r["outdoor_read"] is True and r["quick_look"]["damage_visible"] == "no"
    assert r["outdoor_prompt"] == "out-2" and "knocked out of place is damaged" in read["prompt"]


def test_on_an_inside_photo_reads_exactly_as_before(model, monkeypatch):  # noqa: F811
    prompts = []
    for switch in ("off", "on"):
        monkeypatch.setenv("PHOTO_EXTERIOR", switch)
        model.clear()
        model.answers = {"photo_quick": [dict(INSIDE)], "photo_read": [_read([_box()])],
                         "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no"}]}
        r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, second_model="")
        prompts.append([(c["task"], c["prompt"], c["schema"] is v5.PHOTO_V5_SCHEMA or c["task"] != "photo_read")
                        for c in model])
        assert "outdoor_read" not in r and "part_detail" not in r["observations"][0]
    assert prompts[0] == prompts[1]


def test_unknown_outdoor_parts_keep_the_models_component():
    assert v5.OUT_PARTS["other"] is None and v5.OUT_PARTS["chimney"] == "roof" and v5.OUT_PARTS["rooftop_unit"] == "hvac"
    assert set(c for c in v5.OUT_PARTS.values() if c) <= set(v5.COMPONENTS_V5)  # claims-v2's COMPAT needs no change
    assert v5.outdoor_scene({"scene": "close_up", "subject": "torn shingles"})
    assert not v5.outdoor_scene({"scene": "close_up", "subject": "stained ceiling tile"})
