"""photo-v4 (tasks/photo.py): the photo is described blind, open claims become neutral questions, every not_supported
verdict is asked the opposite way round in a later call, and the result keeps photo-v3's shape. Model calls mocked."""
import io

import pytest
from PIL import Image

from app.vision import photo_claims as pc
from app.vision.tasks import photo as ph

CAPTION = "Photo 3: North wall of the kitchen, paint peeling over the entire wall. Ceiling tiles stained."
DESCRIBED = {"subject": "kitchen wall with peeling paint", "image_kind": "damage_photo", "framing": "medium",
             "image_quality": "good", "area": "kitchen",
             "components": [{"name": "wall", "fully_in_frame": "yes"}, {"name": "floor", "fully_in_frame": "no"}],
             "conditions": [
                 {"component": "wall", "type": "delamination_peeling", "extent_in_frame": "10-50%", "count": 1,
                  "visual_severity": "moderate", "description": "Paint lifting in a band above the floor.",
                  "box_2d": [100, 500, 600, 900]},
                 {"component": "wall", "type": "delamination_peeling", "extent_in_frame": "10-50%", "count": 1,
                  "visual_severity": "moderate", "description": "Paint lifting in a band above the floor.",
                  "box_2d": [110, 510, 600, 900]}],  # the same spot said twice
             "summary": "Paint is peeling from the lower part of a wall.", "not_visible": ["what is behind the wall"]}


@pytest.fixture()
def png():
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (200, 190, 180)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture()
def calls(monkeypatch):
    """Records every model call; answers with DESCRIBED, then with the answers queued in `calls.verify`."""
    class Log(list):
        verify: list

    log = Log()
    log.verify = []

    def fake(self, *, model, system, prompt, schema, images, task, num_predict):
        log.append({"task": task, "prompt": prompt, "schema": schema, "num_predict": num_predict})
        out = DESCRIBED if task == "photo_describe" else log.verify.pop(0) if task == "photo_verify" else {
            "subject": "a stockroom shelf", "image_kind": "damage_photo", "damage_visible": "no", "components": ["shelving"]}
        return out, {"model": model, "task": task, "latency_s": 1.5, "output_tokens": 40}

    monkeypatch.setattr(type(ph.provider), "chat_json", fake)  # the class: an instance patch outlives its undo
    monkeypatch.setattr(ph, "box_format", lambda model: {"order": "xyxy", "scale": 1000})
    return log


def _claims(text=CAPTION, kind="caption"):
    return pc.claims_from_text(text, {"kind": kind, "doc": "D1", "page": 2})


def test_the_description_is_blind_and_repeats_are_merged(png, calls):
    desc, meta, flags = ph.describe_photo(png, "qwen3-vl:4b-instruct")
    (p,) = calls
    assert p["task"] == "photo_describe" and "North wall" not in p["prompt"] and "entire" not in p["prompt"]
    assert len(desc["conditions"]) == 1 and desc["merged_duplicates"] == 1
    c = desc["conditions"][0]
    assert c["extent"] == "10_50" and c["box"] == [0.1, 0.5, 0.6, 0.9]
    assert desc["components"][0] == {"name": "wall", "fully_in_frame": True}
    assert meta["prompt_version"] == "photo-v4" and not flags


def test_whole_wall_against_part_of_it_is_not_supported_after_the_opposite_question(png, calls):
    calls.verify += [{"q1": ["water_staining"]}, {"q1": "no"}]  # neutral: the ceiling's condition; then the opposite
    r = ph.check_claims(png, _claims(), "qwen3-vl:4b-instruct")
    tasks = [c["task"] for c in calls]
    assert tasks == ["photo_describe", "photo_verify", "photo_verify"]
    neutral, opposite = calls[1]["prompt"], calls[2]["prompt"]
    assert "ceiling" in neutral and "stain" not in neutral.split("Damage types:")[0]  # the text's value stays hidden
    assert "entire visible wall" in opposite
    by = {(c["attribute"], c["component"]): c for c in r["claims"]}
    ext = by[("extent", "wall")]
    assert ext["verdict"] == "not_supported" and "10-50%" in ext["observed"] and ext["box"] == [0.1, 0.5, 0.6, 0.9]
    assert by[("damage", "wall")]["verdict"] == "supported"
    assert by[("damage", "ceiling")]["verdict"] == "supported"  # the neutral answer named staining
    assert r["counts"]["not_supported"] == 1


def test_the_opposite_answer_contradicting_the_first_gives_cannot_tell(png, calls):
    calls.verify += [{"q1": "yes"}]  # the model says yes, the whole wall: it contradicts its own description
    r = ph.check_claims(png, _claims("Paint peeling over the entire wall."), "m")
    (ext,) = [c for c in r["claims"] if c["attribute"] == "extent"]
    assert ext["verdict"] == "cannot_tell" and "other way round" in ext["why"]


def test_one_question_serves_every_claim_that_needs_it_and_answers_left_out_read_unclear(png, calls):
    calls.verify += [{}]  # the answer came back empty
    claims = _claims("Ceiling stained.") + _claims("Water stains on the ceiling tiles.", "report")
    r = ph.check_claims(png, claims, "m")
    (v,) = [c for c in calls if c["task"] == "photo_verify"]
    # two damage claims share one question, two "a ceiling is shown" claims another
    assert v["prompt"].count("What condition does the ceiling show?") == 1 and "q2: Is any ceiling visible" in v["prompt"]
    assert "q3:" not in v["prompt"]
    assert {c["verdict"] for c in r["claims"] if c["attribute"] in ("damage", "component")} == {"cannot_tell"}


def test_no_claims_means_one_call_and_the_v3_shape(png, calls):
    r = ph.analyze_photo_v4(png, "m", context={"where": "figure", "caption": "", "page": 2})
    assert [c["task"] for c in calls] == ["photo_describe"]
    assert r["caption_match"] == "none" and r["claims"] == [] and r["is_damage_photo"]
    o = r["observations"][0]
    assert {"component", "damage_type", "severity", "description", "bbox", "confidence", "also"} <= set(o)
    assert r["meta"]["prompt_version"] == "photo-v4" and r["meta"]["context_sent"] is False


def test_the_caption_chip_follows_the_caption_claims(png, calls):
    calls.verify += [{"q1": ["water_staining"]}, {"q1": "no"}]
    r = ph.analyze_photo_v4(png, "m", context={"where": "figure", "caption": CAPTION, "page": 2}, claims=_claims())
    assert r["caption_match"] == "no" and r["review"] and "10-50%" in r["caption_note"]
    assert len(r["meta"]["calls"]) == 3 and r["meta"]["latency_s"] == 4.5


def test_the_quick_tag(png, calls):
    tag, meta = ph.tag_photo(png, "m")
    assert tag == {"subject": "a stockroom shelf", "image_kind": "damage_photo", "damage_visible": "no",
                   "components": ["shelving"], "guardrail_flags": []}
    assert calls[0]["num_predict"] == ph.TAG_PREDICT


def test_questions_and_answers():
    (c,) = [x for x in _claims("Paint peeling over the entire wall.") if x.attribute == "extent"]
    ask = pc.settle(c, {"image_kind": "damage_photo", "components": [], "conditions": []})["ask"]
    text = pc.question_text(ask)
    assert ask["kind"] == "extent" and "entire" not in text and "Is the whole wall inside the frame?" in text
    a = pc.answer_for(ask, {"share": "50-90%", "whole_in_frame": "no", "box_2d": [0, 0, 500, 500]},
                      lambda b: [v / 1000 for v in b])
    assert a == {"extent": "50_90", "in_frame": False, "box": [0.0, 0.0, 0.5, 0.5]}
    assert pc.answer_for({"kind": "count"}, "2 areas") == {"count": 2}
    assert pc.answer_for({"kind": "count"}, "unclear") == {"count": "unclear"}
    assert pc.answer_for({"kind": "opposite"}, "maybe") == {"opposite": "unclear"}
