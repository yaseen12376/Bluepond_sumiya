"""photo-v5 (tasks/photo_v5.py, services/photos.py): a photo that shows no damage stops showing damage. A quick look
first, a full read only when it is needed, every box checked close up, the code settling each photo; page headings
are not captions; downstream rules use only the boxes that were kept; a reviewer can dismiss one box (audited, the
output never edited). Model calls are mocked: no GPU."""
from __future__ import annotations

import io
import json
import sqlite3

import fitz
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.models import AIOutput, AuditEvent, Claim, Correction, Document
from app.vision import document as vdoc
from app.vision import figures as vfig
from app.vision.tasks import photo_v5 as v5
from seed import seed as seedmod
from seed.generate_figures import PHOTOS

QWEN = "qwen3-vl:4b-instruct"


def _jpeg(w: int = 640, h: int = 480) -> bytes:
    im = Image.new("RGB", (w, h), (200, 196, 188))
    d = ImageDraw.Draw(im)
    for i in range(0, w, 40):
        d.line((i, 0, i, h), fill=(150, 140, 130), width=3)
    buf = io.BytesIO()
    im.save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture()
def model(monkeypatch):
    """A scripted model: `model.answers[task]` is a list of answers given in turn; every call is logged."""
    class Log(list):
        answers: dict

    log = Log()
    log.answers = {}

    def fake(self, *, model, system, prompt, schema, images, task, num_predict):
        log.append({"model": model, "task": task, "prompt": prompt, "schema": schema, "images": len(images or []),
                    "system": system})
        return log.answers[task].pop(0), {"model": model, "task": task, "latency_s": 0.5, "output_tokens": 30}

    monkeypatch.setattr(type(v5.provider), "chat_json", fake)
    monkeypatch.setattr(v5, "box_format", lambda m: {"order": "xyxy", "scale": 1000})
    return log


def _read(obs=(), seen="yes", **kw) -> dict:
    return {"damage_visible": seen, "subject": kw.get("subject", "stained ceiling tiles"), "scene": "close_up",
            "caption_match": kw.get("match", "none"), "caption_note": "", "area": "stockroom", "image_quality": "good",
            "observations": list(obs), "summary": "Ceiling tiles.", "limitations": ["what is above the tiles"]}


def _box(t="water_staining", c="ceiling", box=(100, 100, 400, 400), sev="moderate") -> dict:
    return {"component": c, "damage_type": t, "severity": sev, "description": "A brown ring on the tile.",
            "box_2d": list(box), "confidence": "high"}


# ---------------------------------------------------------------- the steps
def test_no_damage_seen_is_context_and_never_review(model):
    model.answers = {"photo_quick": [{"subject": "elevator door in a lobby", "scene": "room", "damage_visible": "no"}]}
    r = v5.analyze_photo_v5(_jpeg(), context={"where": "upload", "filename": "IMG_0007.jpg"}, read_model=QWEN,
                            second_model="")
    assert [c["task"] for c in model] == ["photo_quick"]  # no full read: nothing points at damage
    q = model[0]
    assert "no only when every surface you can see looks intact" in q["prompt"] and "stickers, labels" in q["prompt"]
    assert "cracks (even thin ones)" in q["prompt"]  # the quick look's no skips every later step: it must not miss
    assert "IMG_0007" not in q["prompt"]  # the quick look gets the image only
    assert r["group"] == "context" and r["review"] is False and r["observations"] == [] and r["withheld"] == []
    assert r["verdict"] == "No damage visible (elevator door in a lobby)."
    assert [c["step"] for c in r["checks"]] == ["quick_look"]


def test_a_quick_look_yes_neither_read_marks_goes_to_a_look(model):
    """26 Nov: hairline cracks in concrete panels: the quick look said yes, the full read no at 1024 and 1280 px. The
    steps disagree, so a second, closer read looks again; when it marks nothing too, a person looks (never context)."""
    model.answers = {"photo_quick": [{"subject": "building exterior", "scene": "exterior", "damage_visible": "yes"}],
                     "photo_read": [_read(seen="no", subject="building exterior wall")],
                     "photo_read2": [_read(seen="no", subject="building exterior wall")]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, second_model="")
    assert [c["task"] for c in model] == ["photo_quick", "photo_read", "photo_read2"]
    assert r["group"] == "look" and r["review"] is True and r["observations"] == []
    assert r["verdict"] == "Needs a look: the quick look saw damage that neither full read marked."
    assert [c["step"] for c in r["checks"]] == ["quick_look", "full_read", "second_look"]


def test_the_second_look_marks_what_the_full_read_passed_over(model):
    """26 Nov: a water stain on a textured ceiling corner and a flooded storage room: the quick look said yes, the full
    read marked nothing. The second look, at 1280 px and told to mark faint damage too, marks the stain; the close-up
    check confirms it. Its subject and caption answer replace the first read's, which saw no damage."""
    model.answers = {"photo_quick": [{"subject": "ceiling and wall junction", "scene": "close_up", "damage_visible": "yes"}],
                     "photo_read": [_read(seen="no", subject="a ceiling corner", match="no")],
                     "photo_read2": [_read([_box()], subject="a stained ceiling corner", match="partly")],
                     "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no"}]}
    ctx = {"where": "figure", "doc_type": "adjuster_report", "page": 5, "k": 2, "of": 2,
           "caption": "Photo 9: Ceiling corner, brown stain along the wall line", "nearby": []}
    r = v5.analyze_photo_v5(_jpeg(), context=ctx, read_model=QWEN, second_model="")
    assert [c["task"] for c in model] == ["photo_quick", "photo_read", "photo_read2", "photo_check"]
    assert "A first look at it saw damage, but the first read marked no area of it" in model[2]["prompt"]
    assert "even small or faint" in model[2]["prompt"] and "an empty list is normal" not in model[2]["prompt"]
    assert "Its caption in that document reads" in model[2]["prompt"]  # the caption is judged again, damage seen
    assert r["group"] == "damage" and r["review"] is False and r["subject"] == "a stained ceiling corner"
    assert r["caption_match"] == "partly" and r["caption_mismatch"] is False  # a stain is what the caption names
    assert [c["step"] for c in r["checks"]] == ["quick_look", "full_read", "second_look", "close_up"]
    o = r["observations"][0]
    assert o["check"] == "kept" and o["confidence"] == 0.8
    assert o["agreement"] == "seen in a second, closer read, confirmed close up"
    assert r["agreement"] == ("The first full read marked no area; a second, closer read did, and the close-up check "
                              "confirmed it.")


def test_no_second_look_when_only_a_text_names_damage(model):
    """The quick look said no; the full read ran only because the caption names damage, and marked nothing. A text
    naming damage is not damage: no second look, the photo is context (CLM-90009: "Fire Report")."""
    model.answers = {"photo_quick": [{"subject": "electrical panel", "scene": "equipment", "damage_visible": "no"}],
                     "photo_read": [_read(seen="no", subject="electrical panel")]}
    ctx = {"where": "figure", "doc_type": "adjuster_report", "page": 4, "k": 1, "of": 2,
           "caption": "Photo 5: Electrical panel, third floor",
           "nearby": ["Smoke damage was reported on the third-floor landing next to the electrical room."]}
    r = v5.analyze_photo_v5(_jpeg(), context=ctx, read_model=QWEN, second_model="")
    assert [c["task"] for c in model] == ["photo_quick", "photo_read"]
    assert r["group"] == "context" and r["review"] is False


def test_an_empty_full_read_is_not_sent_to_review(model):
    model.answers = {"photo_quick": [{"subject": "a hallway", "scene": "room", "damage_visible": "unclear"}],
                     "photo_read": [_read(seen="no", subject="a hallway")]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, second_model="")
    assert [c["task"] for c in model] == ["photo_quick", "photo_read"]
    assert r["group"] == "context" and r["review"] is False and r["observations"] == []
    p = model[1]["prompt"]
    assert "an empty list is normal and correct" in p and "stickers, labels" in p
    assert "water_staining = rings, tide marks or brown blotches left by water" in p
    assert "confidence: high = " in p and "elevator" in json.dumps(model[1]["schema"])
    assert list(model[1]["schema"]["properties"])[0] == "damage_visible"


def test_close_up_check_keeps_drops_and_marks_unsure(model):
    model.answers = {"photo_quick": [{"subject": "ceiling", "scene": "close_up", "damage_visible": "yes"}],
                     "photo_read": [_read([_box(), _box("cracking", "wall", (500, 500, 900, 900)),
                                           _box("possible_microbial_growth", "ceiling", (50, 600, 300, 950), "minor")])],
                     "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no",
                                      "c2_damage": ["none"], "c2_clean": "yes",
                                      "c3_damage": ["unclear"], "c3_clean": "unclear"}]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, second_model="")
    check = model[2]
    assert check["task"] == "photo_check" and check["images"] == 3  # every crop in one call
    assert "What condition does the ceiling in image 1 show?" in check["prompt"]
    assert "Is the wall in image 2 clean and undamaged?" in check["prompt"]
    assert "staining" not in check["prompt"].split("Damage types:")[0].split("These are not damage")[0]  # neutral
    assert [o["check"] for o in r["observations"]] == ["kept", "unsure"]
    assert [o["confidence"] for o in r["observations"]] == [0.9, 0.5]  # from the steps agreeing, not the model
    assert r["observations"][0]["agreement"] == "seen in the full read, confirmed close up"
    (w,) = r["withheld"]
    assert w["damage_type"] == "cracking" and w["reason"] == "the close-up check found no damage there"
    assert r["group"] == "look" and r["review"] is True
    assert r["verdict"] == "Needs a look: possible mould on the ceiling that the close-up check could not confirm."
    assert [c["step"] for c in r["checks"]] == ["quick_look", "full_read", "close_up"]


def test_second_opinion_only_for_unsure_boxes(model):
    model.answers = {"photo_quick": [{"subject": "ceiling", "scene": "close_up", "damage_visible": "yes"}],
                     "photo_read": [_read([_box(), _box("cracking", "wall", (500, 500, 900, 900))])],
                     "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no",
                                      "c2_damage": ["cracking"], "c2_clean": "unclear"},
                                     {"c1_damage": ["cracking"], "c1_clean": "no"}]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, second_model="minicpm-v4.6:latest")
    second = model[3]
    assert second["model"] == "minicpm-v4.6:latest" and second["images"] == 1  # the unsure box only
    assert [o["check"] for o in r["observations"]] == ["kept", "kept"]
    assert r["observations"][1]["agreement"] == "seen in the full read, confirmed close up by a second model"
    assert r["group"] == "damage" and r["review"] is False and r["severity"] == "moderate"
    assert r["verdict"] == "Visible damage: staining on the ceiling; cracking on the wall."


def test_caption_or_nearby_text_naming_damage_asks_for_the_full_read(model):
    ctx = {"where": "figure", "doc_type": "adjuster_report", "filename": "fire.pdf", "page": 4, "k": 1, "of": 2,
           "caption": "Photo 5: Electrical panel, third floor",
           "nearby": ["Smoke damage was reported on the third-floor landing."]}
    model.answers = {"photo_quick": [{"subject": "breaker panel", "scene": "equipment", "damage_visible": "no"}],
                     "photo_read": [_read(seen="no", subject="breaker panel", match="yes")]}
    r = v5.analyze_photo_v5(_jpeg(), context=ctx, printed=[{"text": "MAIN 200A", "conf": 0.93},
                                                           {"text": "xq", "conf": 0.31}], read_model=QWEN, second_model="")
    p = model[1]["prompt"]
    assert 'Text printed in the photo itself (read by OCR): "MAIN 200A"' in p and "xq" not in p
    assert "can be a page heading" in p and "Never report damage because a text names it" in p
    assert r["group"] == "context" and r["caption_match"] == "yes"


def test_copies_reuse_the_first_result():
    first = {"pipeline": "v5", "group": "damage", "observations": [{"check": "kept"}], "review": False,
             "meta": {"model": QWEN, "calls": [{"step": "full_read"}]}, "checks": [{"step": "full_read"}]}
    r = v5.reuse(first, {"where": "upload", "filename": "IMG_2.jpg"}, copy_of="DOC-1")
    assert r["copy_of"] == "DOC-1" and r["review"] is False and r["group"] == "damage"
    assert [c["step"] for c in r["checks"]] == ["copy"] and r["meta"]["calls"] == []


def test_crops_have_a_margin_and_a_minimum_size():
    img = Image.new("RGB", (1000, 800))
    data = v5.crop_box(img, [0.5, 0.5, 0.52, 0.52])  # 20 x 16 px: grown to 256 x 256
    assert Image.open(io.BytesIO(data)).size == (v5.CHECK_SIDE, v5.CHECK_SIDE)
    data = v5.crop_box(img, [0.0, 0.0, 0.5, 0.25])  # 500 x 200 + 20% of its size on each side: 700 x 280, moved inside
    w, h = Image.open(io.BytesIO(data)).size
    assert max(w, h) == v5.CHECK_SIDE and abs(w / h - 700 / 280) < 0.02


def test_box_verdicts():
    assert v5.box_verdict({"damage": ["water_staining"], "clean": "no"}) == "kept"
    assert v5.box_verdict({"damage": ["none"], "clean": "yes"}) == "dropped"
    assert v5.box_verdict({"damage": ["water_staining"], "clean": "yes"}) == "unsure"  # the answers disagree
    assert v5.box_verdict({"damage": ["none"], "clean": "no"}) == "unsure"
    assert v5.box_verdict({"damage": ["unclear"], "clean": "unclear"}) == "unsure"


def test_steps_that_disagree_go_to_a_look():
    quick = {"subject": "ceiling", "scene": "close_up", "damage_visible": "yes"}
    read = {**_read(), "observations": [{"check": "dropped", "damage_type": "water_staining", "component": "ceiling"}]}
    assert v5.settle(quick, read, False)["group"] == "look"
    assert v5.settle({**quick, "damage_visible": "unclear"}, read, False)["group"] == "context"
    kept = {**_read(match="no"), "observations": [{"check": "kept", "damage_type": "cracking", "component": "wall"}]}
    assert v5.settle(quick, kept, True)["group"] == "look"  # a caption that does not match a damage photo
    assert v5.settle(quick, kept, True)["caption_mismatch"] is True
    assert v5.settle(quick, kept, False)["group"] == "damage"


def test_a_partly_matching_caption_is_settled_by_the_code():
    """26 Nov: the full read said "partly" for all three true captions of the report's confirmed damage photos ("Unit
    3B", "below the fire", "no ceiling visible"), and every one of them landed in a look. "partly" is a mismatch only
    when the damage the caption names is of no family a shown box has."""
    quick = {"subject": "burnt room", "scene": "room", "damage_visible": "yes"}
    burnt = {**_read(match="partly"), "observations": [{"check": "kept", "damage_type": "burn_char", "component": "wall"},
                                                       {"check": "kept", "damage_type": "burn_char",
                                                        "component": "ceiling"}]}
    fams = v5.caption_families({"caption": "Photo 2: Unit 3B living room, charred walls and ceiling"})
    assert fams == {"fire"}
    s = v5.settle(quick, burnt, True, fams)
    assert s["group"] == "damage" and s["caption_mismatch"] is False
    assert s["verdict"] == "Visible damage: burning on the wall; burning on the ceiling."
    assert v5.settle(quick, burnt, True, set())["group"] == "damage"  # a caption naming no damage cannot contradict it
    roof = v5.caption_families({"caption": "Photo 6: Roof, missing shingles on the north slope"})
    assert roof == {"structure"}
    s = v5.settle(quick, burnt, True, roof)  # a swapped caption: other damage than the photo shows
    assert s["group"] == "look" and s["caption_mismatch"] is True
    assert s["verdict"] == "Needs a look: the caption names damage the photo does not show."
    assert v5.caption_families({"caption": "Lobby, no water damage visible"}) == set()  # negated
    unsure = {**_read(match="no"), "observations": [{"check": "unsure", "damage_type": "possible_microbial_growth",
                                                     "component": "ceiling"}]}
    s = v5.settle(quick, unsure, True, roof)  # both reasons are said
    assert s["verdict"] == ("Needs a look: possible mould on the ceiling that the close-up check could not confirm; "
                            "and the caption does not match what the photo shows.")
    clean = {**_read(seen="no", match="no"), "observations": []}
    s = v5.settle({**quick, "damage_visible": "no"}, clean, True, roof)  # read because the caption names damage
    assert s["group"] == "context" and s["caption_mismatch"] is False  # a caption naming damage never makes a look


def test_a_true_caption_on_confirmed_damage_lands_in_damage(model):
    ctx = {"where": "figure", "doc_type": "adjuster_report", "filename": "fire_report.pdf", "page": 5, "k": 1, "of": 1,
           "caption": "Photo 7: Unit 2B ceiling below the fire, water stain on the tiles", "nearby": []}
    model.answers = {"photo_quick": [{"subject": "ceiling tile", "scene": "close_up", "damage_visible": "yes"}],
                     "photo_read": [_read([_box()], match="partly")],
                     "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no"}]}
    r = v5.analyze_photo_v5(_jpeg(), context=ctx, read_model=QWEN, second_model="")
    assert r["caption_match"] == "partly" and r["caption_mismatch"] is False
    assert r["group"] == "damage" and r["review"] is False
    assert r["agreement"] == "Seen in the full read, confirmed close up."


# ---------------------------------------------------------------- page headings are not captions
def _heading_pdf(path, pages: int) -> None:
    photo = (PHOTOS / "ceiling_water_damage.jpg").read_bytes()
    d = fitz.open()
    for i in range(pages):
        pg = d.new_page(width=612, height=792)
        pg.insert_text((306 - fitz.get_text_length("Fire Report", fontsize=14) / 2, 46), "Fire Report", fontsize=14)
        pg.insert_image(fitz.Rect(156, 62, 456, 300), stream=photo, keep_proportion=False)
        room = ["kitchen", "hallway", "bedroom", "bathroom"][i % 4]  # different on every page: body text, not a heading
        pg.insert_text((40, 420), f"The inspector walked through the {room} and took the photo on this page.", fontsize=10)
        pg.insert_text((290, 770), f"Page {i + 1} of {pages}", fontsize=9)
    d.save(path)


def test_a_page_heading_is_not_a_caption(tmp_path):
    _heading_pdf(tmp_path / "three.pdf", 3)
    c = vdoc.load_pdf(tmp_path / "three.pdf")
    figs = [f for p in c.pages for f in p.meta["figures"]]
    assert len(figs) == 3 and all(f["caption"] == "" and f["nearby"] == [] for f in figs)
    assert c.pages[0].meta["running_rows"] == ["Fire Report", "Page 1 of 3"]
    assert all("_captions" not in p.meta for p in c.pages)
    _heading_pdf(tmp_path / "two.pdf", 2)  # two pages: not enough to call it a heading
    c = vdoc.load_pdf(tmp_path / "two.pdf")
    assert [f["caption"] for p in c.pages for f in p.meta["figures"]] == ["Fire Report", "Fire Report"]


def test_running_rows_and_photo_time_strip():
    rows = vfig.running_rows([[("Fire Report", [0.4, 0.04, 0.6, 0.06]), ("Photo 1", [0.2, 0.5, 0.3, 0.52])],
                              [("Fire Report", [0.4, 0.045, 0.6, 0.065]), ("Photo 2", [0.2, 0.5, 0.3, 0.52])],
                              [("FIRE REPORT", [0.4, 0.04, 0.6, 0.06]), ("Photo 3", [0.2, 0.5, 0.3, 0.52])]])
    assert [t for t, _ in rows] == ["fire report"]  # "Photo n" captions are captions, whatever their number
    assert vfig.without_running("Fire Report", rows) == ""
    assert vfig.without_running("Fire Report Photo 4: Roof", rows) == "Photo 4: Roof"
    assert vfig.without_running("Photo 4: Roof", rows) == "Photo 4: Roof"


# ---------------------------------------------------------------- downstream, review and the API
@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c


def login(c, user: str) -> None:
    r = c.post("/api/auth/login", json={"username": user, "password": "test-pass"})
    assert r.status_code == 200, r.text


V5_CONTENT = {"pipeline": "v5", "group": "look", "verdict": "Needs a look: possible mould.", "agreement": "x",
              "severity": "moderate", "area": "stockroom", "subject": "ceiling", "caption_match": "none",
              "checks": [{"step": "quick_look", "model": QWEN, "answer": "damage visible: yes", "seconds": 1.0}],
              "observations": [{"component": "ceiling", "damage_type": "water_staining", "severity": "moderate",
                                "bbox": [0.1, 0.1, 0.4, 0.4], "check": "kept", "confidence": 0.9},
                               {"component": "ceiling", "damage_type": "possible_microbial_growth", "severity": "severe",
                                "bbox": [0.5, 0.5, 0.7, 0.7], "check": "unsure", "confidence": 0.5},
                               {"component": "wall", "damage_type": "cracking", "severity": "moderate",
                                "bbox": [0.6, 0.1, 0.9, 0.3], "check": "kept", "confidence": 0.9}],
              "withheld": [{"component": "door", "damage_type": "water_staining", "reason": "x"}]}
V3_CONTENT = {"subject": "elevator door", "caption_match": "none", "guardrail_flags": [],
              "observations": [{"component": "electrical", "damage_type": "water_staining", "severity": "minor",
                                "bbox": [0.4, 0.4, 0.5, 0.5], "confidence": 0.9}]}


def _photo_claim(client, cid: str) -> list[dict]:
    """A claim with three photos: a photo-v5 result (two kept boxes, one unsure), a rejected photo-v3 result and an
    unreviewed photo-v3 result."""
    login(client, "hannah")
    r = client.post("/api/claims", json={"id": cid, "insured_name": "Photo Co"})
    assert r.status_code == 200 and r.json()["id"] == cid, r.text
    with SessionLocal() as db:
        return _photo_rows(db, cid)


def _photo_rows(db, cid: str) -> list[dict]:
    outs = []
    for n, (content, status) in enumerate([(V5_CONTENT, "unreviewed"), (V3_CONTENT, "rejected"),
                                           (V3_CONTENT, "unreviewed")]):
        d = Document(id=f"{cid}-D{n}", claim_id=cid, filename=f"IMG_{n}.jpg", sha256=f"{n}" * 64, size=1, kind="image",
                     storage_path="x.jpg", doc_type="photo", status="processed", meta={"phash": "0" * 16})
        db.add(d)
        db.flush()  # the document first: ai_outputs.document_id is a foreign key with no relationship to order them
        o = AIOutput(id=f"{cid}-O{n}", claim_id=cid, stage_key="adjuster", document_id=d.id,
                     output_type="image_observation", key="photo", content=content, review_status=status,
                     model_metadata={"model": QWEN, "latency_s": 12.0}, needs_review=n == 0)
        db.add(o)
        outs.append(o)
    db.commit()
    return [dict(o.content) for o in outs]


def test_downstream_uses_kept_boxes_of_outputs_not_rejected(client):
    from app.services import insights
    from app.services.rules import adjuster

    _photo_claim(client, "CLM-P5A")
    with SessionLocal() as db:
        obs = adjuster.photo_observations(db, "CLM-P5A")
        # photo-v5: the two kept boxes, not the unsure one; the rejected photo-v3 output gives nothing
        assert sorted((o["document_id"], o["damage_type"]) for o in obs) == [
            ("CLM-P5A-D0", "cracking"), ("CLM-P5A-D0", "water_staining"), ("CLM-P5A-D2", "water_staining")]
        assert insights.raw_count(db, "CLM-P5A", 0) == 2  # moderate or severe, kept: the unsure severe box is out
        assert sorted(ob["damage_type"] for _, _, ob in insights._observations(db, "CLM-P5A")) == [
            "cracking", "water_staining"]


def test_dismiss_is_audited_and_the_output_is_never_edited(client):
    from app.services.rules import adjuster

    before = json.dumps(_photo_claim(client, "CLM-P5B")[0], sort_keys=True)
    login(client, "alex")
    r = client.post("/api/outputs/CLM-P5B-O0/observations/2/dismiss", json={"reason": ""})
    assert r.status_code == 400  # a reason is required
    r = client.post("/api/outputs/CLM-P5B-O0/observations/9/dismiss", json={"reason": "a shadow"})
    assert r.status_code == 404
    r = client.post("/api/outputs/CLM-P5B-O0/observations/2/dismiss", json={"reason": "a shadow, not a crack"})
    assert r.status_code == 200 and r.json() == {"dismissed": True, "observation": 2}
    assert client.post("/api/outputs/CLM-P5B-O0/observations/2/dismiss",
                       json={"reason": "again"}).json()["dismissed"] is False  # once is enough
    with SessionLocal() as db:
        o = db.get(AIOutput, "CLM-P5B-O0")
        assert json.dumps(o.content, sort_keys=True) == before and o.review_status == "unreviewed"
        (c,) = db.scalars(select(Correction).where(Correction.ai_output_id == o.id)).all()
        assert (c.field, c.corrected_value, c.reason) == ("observation:2", "dismissed", "a shadow, not a crack")
        assert json.loads(c.original_value)["damage_type"] == "cracking"
        (ev,) = db.scalars(select(AuditEvent).where(AuditEvent.action == "photo.observation_dismissed",
                                                    AuditEvent.entity_id == o.id)).all()
        assert ev.reason == "a shadow, not a crack" and ev.before["damage_type"] == "cracking"
        assert [x["damage_type"] for x in adjuster.photo_observations(db, "CLM-P5B")
                if x["document_id"] == "CLM-P5B-D0"] == ["water_staining"]


def test_photos_lists_group_verdict_and_checks_for_v3_and_v5(client):
    _photo_claim(client, "CLM-P5C")
    res = {p["document_id"]: p for p in client.get("/api/claims/CLM-P5C/photos").json()}
    p5, p3 = res["CLM-P5C-D0"], res["CLM-P5C-D2"]
    for p in (p5, p3):
        assert {"group", "area", "verdict", "severity", "checks", "agreement", "dismissed", "caption_mismatch"} <= set(p)
        assert p["caption_mismatch"] is False  # no caption on either
    assert p5["group"] == "look" and p5["checks"][0]["step"] == "quick_look" and p5["area"] == "stockroom"
    assert p3["group"] == "damage" and p3["verdict"] == "Visible damage: staining on the electrical part."
    assert p3["checks"] == [{"step": "full_read", "model": QWEN, "answer": "1 area marked", "seconds": 12.0}]
    assert p3["severity"] == "minor" and p3["dismissed"] == []
    from app.services import photos as ph

    assert ph.derive({**V3_CONTENT, "caption_match": "partly"})["caption_mismatch"] is True  # photo-v3's own rule
    assert ph.derive({**V3_CONTENT, "caption_match": "partly", "observations": []})["caption_mismatch"] is False
    assert ph.derive({**V5_CONTENT, "caption_mismatch": True})["caption_mismatch"] is True
    from app.api.review import summary

    with SessionLocal() as db:
        out = summary(db, db.get(Claim, "CLM-P5C"), {}, [], [])
    sentence = next(s["text"] for s in out["sentences"] if "photo(s) analysed" in s["text"])
    # kept boxes of photos not rejected: the unsure growth box and the rejected photo's staining are left out
    assert "possible microbial growth" not in sentence and "cracking (1)" in sentence and "water staining (2)" in sentence


def test_a_filed_figure_never_shows_its_page_heading_as_caption(client):
    """CLM-90009: photos filed before load_pdf set page headings aside kept "Fire Report" as their caption. The photo
    job and GET /photos drop it; the stored source is not changed."""
    from app.models import Page
    from app.services import pipeline

    login(client, "hannah")
    assert client.post("/api/claims", json={"id": "CLM-P5D", "insured_name": "Photo Co"}).status_code == 200
    with SessionLocal() as db:
        db.add(Document(id="CLM-P5D-R", claim_id="CLM-P5D", filename="fire.pdf", sha256="r" * 64, size=1, kind="pdf",
                        storage_path="x.pdf", doc_type="adjuster_report", status="processed", page_count=3))
        db.flush()
        for n, room in enumerate(["kitchen", "hallway", "bedroom"], 1):
            db.add(Page(document_id="CLM-P5D-R", number=n, width=612, height=792, image_path="x.png", source="text",
                        lines=[{"id": f"L{n}a", "text": "Fire Report", "bbox": [0.4, 0.045, 0.6, 0.065]},
                               {"id": f"L{n}b", "text": f"Photos of the {room}.", "bbox": [0.1, 0.5, 0.5, 0.52]}]))
        src = {"channel": "figure", "parent_id": "CLM-P5D-R", "page": 1, "k": 1, "of": 1, "caption": "Fire Report",
               "caption_lines": ["L1a"], "nearby": ["Fire Report"], "bbox": [0.25, 0.08, 0.75, 0.38]}
        db.add(Document(id="CLM-P5D-F", claim_id="CLM-P5D", filename="fire_p1_1.jpg", sha256="f" * 64, size=1,
                        kind="image", storage_path="x.jpg", doc_type="photo", status="processed", source=src))
        db.commit()
        ctx = pipeline.photo_context(db, db.get(Document, "CLM-P5D-F"))
        assert ctx["caption"] == "" and ctx["nearby"] == [] and ctx["heading_removed"] is True
        assert db.get(Document, "CLM-P5D-F").source["caption"] == "Fire Report"  # stored as filed
    row = next(p for p in client.get("/api/claims/CLM-P5D/photos").json() if p["document_id"] == "CLM-P5D-F")
    assert row["source"]["caption"] == "" and row["source"]["caption_lines"] == [] and row["source"]["heading_removed"]
    assert row["group"] is None and row["checks"] == []  # not analysed yet


def test_a_caption_that_is_only_part_of_a_page_heading_is_dropped(client):
    """CLM-90009 (27 Nov): the caption builder kept the 2 words of a 6-word page heading printed over each photo, which
    the text check missed (63 of 127 photos), and the text above some photos was another piece of it. The caption's own
    lines are checked by position, as filing does: a heading line goes with its words, a real caption line stays, and a
    body line that reads like the heading is not a heading."""
    from app.models import Page
    from app.services import pipeline

    login(client, "hannah")
    assert client.post("/api/claims", json={"id": "CLM-P5F", "insured_name": "Photo Co"}).status_code == 200
    with SessionLocal() as db:
        db.add(Document(id="CLM-P5F-R", claim_id="CLM-P5F", filename="fire.pdf", sha256="q" * 64, size=1, kind="pdf",
                        storage_path="x.pdf", doc_type="adjuster_report", status="processed", page_count=3))
        db.flush()
        for n in (1, 2, 3):
            lines = [{"id": f"H{n}", "text": f"Fire Report Incident 2024-117 Page {n}", "bbox": [0.1, 0.03, 0.9, 0.05]}]
            if n == 1:
                lines += [{"id": "C1", "text": "Photo 1: water stain on the kitchen ceiling", "bbox": [0.25, 0.06, 0.75, 0.075]},
                          {"id": "B1", "text": "Fire Report", "bbox": [0.1, 0.6, 0.3, 0.62]}]
            db.add(Page(document_id="CLM-P5F-R", number=n, width=612, height=792, image_path="x.png", source="text",
                        lines=lines))
        figs = {"F1": ("Fire Report", ["H1"], ["Incident 2024-117"], [0.25, 0.08, 0.75, 0.38]),  # all heading
                "F2": ("Report Photo 1: water stain", ["H1", "C1"], [], [0.25, 0.08, 0.75, 0.38]),  # heading + caption
                "F3": ("Fire Report", ["B1"], ["Fire Report"], [0.1, 0.65, 0.5, 0.9])}  # a body line, not a heading
        for k, (cap, ids, near, box) in figs.items():
            src = {"channel": "figure", "parent_id": "CLM-P5F-R", "page": 1, "k": 1, "of": 1, "caption": cap,
                   "caption_lines": ids, "nearby": near, "bbox": box}
            db.add(Document(id=f"CLM-P5F-{k}", claim_id="CLM-P5F", filename=f"fire_p1_{k}.jpg", sha256=k * 32,
                            size=1, kind="image", storage_path="x.jpg", doc_type="photo", status="processed", source=src))
        db.commit()
        ctx = {k: pipeline.photo_context(db, db.get(Document, f"CLM-P5F-{k}")) for k in figs}
        assert (ctx["F1"]["caption"], ctx["F1"]["nearby"], ctx["F1"]["heading_removed"]) == ("", [], True)
        assert (ctx["F2"]["caption"], ctx["F2"]["heading_removed"]) == ("Photo 1: water stain", True)
        assert (ctx["F3"]["caption"], ctx["F3"]["nearby"]) == ("Fire Report", ["Fire Report"])
        assert "heading_removed" not in ctx["F3"]
        assert db.get(Document, "CLM-P5F-F1").source["caption"] == "Fire Report"  # stored as filed
    rows = {p["document_id"]: p["source"] for p in client.get("/api/claims/CLM-P5F/photos").json()}
    shown = {k[-2:]: (s["caption"], s["caption_lines"], s["heading_removed"]) for k, s in rows.items()}
    assert shown == {"F1": ("", [], True), "F2": ("Photo 1: water stain", ["C1"], True),
                     "F3": ("Fire Report", ["B1"], False)}


def test_the_switch_makes_the_photo_job_run_photo_v5(client, model, monkeypatch):
    """PHOTO_PIPELINE=v5 (on :8000 since 27 Nov; CLM-90009 re-run through this job): the photo job runs photo-v5. The
    photo's earlier result is superseded, never edited; the new one keeps its boxes on the photo, is audited and queues
    the rule checks. Tests run photo-v3 unless they switch (conftest), whatever backend/.env says."""
    from app.config import settings
    from app.models import Job
    from app.services import pipeline  # noqa: F401 - registers the job handlers
    from app.services import storage
    from app.services.jobs import HANDLERS, enqueue

    assert settings.photo_pipeline == "v3"
    monkeypatch.setattr(settings, "photo_pipeline", "v5")
    login(client, "hannah")
    assert client.post("/api/claims", json={"id": "CLM-P5E", "insured_name": "Photo Co"}).status_code == 200
    with SessionLocal() as db:
        for n in (1, 2):
            sha, rel = storage.save_original(_jpeg(640 + n), f"IMG_{n}.jpg")
            db.add(Document(id=f"CLM-P5E-D{n}", claim_id="CLM-P5E", filename=f"IMG_{n}.jpg", sha256=sha, size=1,
                            kind="image", storage_path=rel, doc_type="photo", status="needs_review"))
        db.flush()
        db.add(AIOutput(id="CLM-P5E-O1", claim_id="CLM-P5E", stage_key="adjuster", document_id="CLM-P5E-D1",
                        output_type="image_observation", key="photo", content=V3_CONTENT,
                        model_metadata={"model": QWEN}, needs_review=False))
        db.commit()
        model.answers = {"photo_quick": [{"subject": "elevator door in a lobby", "scene": "room", "damage_visible": "no"},
                                         {"subject": "ceiling", "scene": "close_up", "damage_visible": "yes"}],
                         "photo_read": [_read([_box()])],
                         "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no"}]}
        messages = {}
        for n in (1, 2):
            job = enqueue(db, "photo", "CLM-P5E", f"CLM-P5E-D{n}", model=QWEN, payload={"setup": "vision"}, priority=6)
            db.commit()
            HANDLERS["photo"](db, job)
            job.status = "done"
            db.commit()
            messages[n] = job.message
        assert [c["task"] for c in model] == ["photo_quick", "photo_quick", "photo_read", "photo_check"]

        old = db.get(AIOutput, "CLM-P5E-O1")
        assert old.review_status == "superseded" and old.content == V3_CONTENT  # never edited
        now = {o.document_id: o for o in db.scalars(select(AIOutput).where(
            AIOutput.claim_id == "CLM-P5E", AIOutput.output_type == "image_observation",
            AIOutput.review_status != "superseded"))}
        assert set(now) == {"CLM-P5E-D1", "CLM-P5E-D2"}
        clean, hit = now["CLM-P5E-D1"], now["CLM-P5E-D2"]
        assert clean.content["pipeline"] == hit.content["pipeline"] == "v5"
        assert clean.content["group"] == "context" and clean.content["observations"] == [] and not clean.needs_review
        assert hit.content["group"] == "damage" and not hit.needs_review
        (box,) = hit.content["observations"]
        assert box["check"] == "kept" and box["confidence"] == 0.9
        assert hit.source_refs == [{"document_id": "CLM-P5E-D2", "page": 1, "bbox": box["bbox"], "observation": 0}]
        assert hit.model_metadata["provider"] == "ollama"
        assert messages == {1: clean.content["verdict"], 2: hit.content["verdict"]}
        assert [db.get(Document, f"CLM-P5E-D{n}").status for n in (1, 2)] == ["processed", "processed"]
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == "CLM-P5E", AuditEvent.action == "photo.analyzed")
                        .order_by(AuditEvent.id)).all()
        assert [(e.entity_id, e.after["pipeline"], e.after["group"]) for e in ev] == [
            ("CLM-P5E-D1", "v5", "context"), ("CLM-P5E-D2", "v5", "damage")]
        queued = db.scalars(select(Job).where(Job.claim_id == "CLM-P5E", Job.kind == "crosscheck",
                                              Job.status == "queued")).all()
        assert len(queued) == 1  # one rule pass for the claim, however many photos asked for it
    rows = {p["document_id"]: p["group"] for p in client.get("/api/claims/CLM-P5E/photos").json()}
    assert rows == {"CLM-P5E-D1": "context", "CLM-P5E-D2": "damage"}


# ---------------------------------------------------------------- the eval
def test_triage_scores():
    from app.eval import triage

    rows = [{"id": "a", "damage": False, "types": [], "shown": [], "look": False, "seconds": 2.0},
            {"id": "b", "damage": False, "types": [], "shown": [{"damage_type": "water_staining"}], "look": True,
             "seconds": 4.0},
            {"id": "c", "damage": True, "types": ["burn_char"], "shown": [{"damage_type": "soot_smoke_staining"},
                                                                         {"damage_type": "water_staining"}],
             "look": False, "seconds": 6.0},
            {"id": "d", "damage": True, "types": ["cracking"], "shown": [], "look": False, "seconds": 2.0}]
    s = triage.score(rows)
    assert (s["false_damage"], s["missed_damage"], s["look"], s["wrong_types"]) == ("1/2", "1/2", "1/4", "1/2")
    assert s["hidden_damage"] == "1/2"  # d shows no box and is not sent to a look
    rows[3]["look"] = True
    assert triage.score(rows)["hidden_damage"] == "0/2" and triage.score(rows)["missed_damage"] == "1/2"
    assert s["s_per_photo"] == 3.5 and s["false_photos"] == ["b"] and s["missed_photos"] == ["d"]


def test_claim_mode_counts_clicks_read_only(tmp_path):
    from app.eval import triage

    db = tmp_path / "app.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE ai_outputs (id, claim_id, document_id, output_type, review_status, needs_review, content)")
    con.execute("CREATE TABLE corrections (ai_output_id, claim_id, entity, field, corrected_value)")
    for i, (content, status) in enumerate([(V5_CONTENT, "accepted"), (V3_CONTENT, "rejected"),
                                           ({**V3_CONTENT, "observations": []}, "unreviewed")]):
        con.execute("INSERT INTO ai_outputs VALUES (?, 'C1', ?, 'image_observation', ?, 0, ?)",
                    (f"O{i}", f"D{i}", status, json.dumps(content)))
    con.execute("INSERT INTO corrections VALUES ('O0', 'C1', 'ai_output', 'observation:2', 'dismissed')")
    con.commit()
    con.close()
    res = triage.claim_mode("C1", None, 1024, db_path=db)
    assert res["photo_outputs"] == 3 and res["stored_groups"] == {"look": 1, "damage": 1, "context": 1}
    assert res["clicks"] == {"looks_right": 1, "no_damage_here": 1, "boxes_dismissed": 1}
    assert res["click_vs_stored_group"] == {"looks_right / look": 1, "no_damage_here / damage": 1}
    assert db.stat().st_size > 0 and "rerun" not in res


# ---------------------------------------------------------------- golden outputs: the switches off change nothing
# Captured on 30 Nov 2026 from analyze_photo_v5 as it was BEFORE the water check existed (stubbed calls, timing fields
# latency_s and seconds dropped). With the water check off (its default) the output must stay exactly this.
GOLDEN = json.loads(r"""
{
 "kept_and_unsure": {
  "agreement": "Possible mould on the ceiling that the close-up check could not confirm.",
  "area": "stockroom",
  "caption_match": "none",
  "caption_mismatch": false,
  "caption_note": "",
  "checks": [{"answer": "damage visible: yes", "model": "qwen3-vl:4b-instruct", "step": "quick_look"}, {"answer": "damage visible: yes; 2 areas marked", "model": "qwen3-vl:4b-instruct", "step": "full_read"}, {"answer": "kept 1, unsure 1", "model": "qwen3-vl:4b-instruct", "step": "close_up"}],
  "context": null,
  "copy_of": null,
  "damage_visible": "yes",
  "group": "look",
  "guardrail_flags": [],
  "image_kind": "other",
  "image_quality": "good",
  "is_damage_photo": false,
  "limitations": ["what is above the tiles"],
  "merged_duplicates": 0,
  "meta": {"box_format": {"order": "xyxy", "scale": 1000}, "calls": [{"model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "quick_look", "task": "photo_quick"}, {"model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "full_read", "task": "photo_read"}, {"crops": 2, "model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "close_up", "task": "photo_check"}], "context_sent": false, "model": "qwen3-vl:4b-instruct", "postprocess": "merge-v2", "prompt_version": "photo-v5", "quick_model": "qwen3-vl:4b-instruct", "read_side": 1024, "second_model": null},
  "observations": [{"agreement": "seen in the full read, confirmed close up", "also": [], "bbox": [0.1, 0.1, 0.4, 0.4], "box_raw": [100, 100, 400, 400], "check": "kept", "checked_by": "close_up", "close_up": {"clean": "no", "damage": ["water_staining"]}, "component": "ceiling", "confidence": 0.9, "damage_type": "water_staining", "description": "A brown ring on the tile.", "model_confidence": "high", "severity": "moderate"}, {"agreement": "seen in the full read, not confirmed close up", "also": [], "bbox": [0.05, 0.6, 0.3, 0.95], "box_raw": [50, 600, 300, 950], "check": "unsure", "checked_by": "close_up", "close_up": {"clean": "unclear", "damage": ["unclear"]}, "component": "ceiling", "confidence": 0.5, "damage_type": "possible_microbial_growth", "description": "A brown ring on the tile.", "model_confidence": "high", "severity": "minor"}],
  "pipeline": "v5",
  "quick_look": {"damage_visible": "yes", "scene": "close_up", "subject": "ceiling"},
  "review": true,
  "scene": "close_up",
  "severity": "moderate",
  "subject": "stained ceiling tiles",
  "summary": "Ceiling tiles.",
  "verdict": "Needs a look: possible mould on the ceiling that the close-up check could not confirm.",
  "withheld": []
 },
 "no_damage": {
  "agreement": "The quick look found no damage; no full read was needed.",
  "area": "",
  "caption_match": "none",
  "caption_mismatch": false,
  "caption_note": "",
  "checks": [{"answer": "damage visible: no", "model": "qwen3-vl:4b-instruct", "step": "quick_look"}],
  "context": null,
  "copy_of": null,
  "damage_visible": "no",
  "group": "context",
  "guardrail_flags": [],
  "image_kind": "other",
  "image_quality": null,
  "is_damage_photo": false,
  "limitations": [],
  "merged_duplicates": 0,
  "meta": {"box_format": {"order": "xyxy", "scale": 1000}, "calls": [{"model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "quick_look", "task": "photo_quick"}], "context_sent": false, "model": "qwen3-vl:4b-instruct", "postprocess": "merge-v2", "prompt_version": "photo-v5", "quick_model": "qwen3-vl:4b-instruct", "read_side": 1024, "second_model": null},
  "observations": [],
  "pipeline": "v5",
  "quick_look": {"damage_visible": "no", "scene": "room", "subject": "elevator door in a lobby"},
  "review": false,
  "scene": "room",
  "severity": null,
  "subject": "elevator door in a lobby",
  "summary": "elevator door in a lobby",
  "verdict": "No damage visible (elevator door in a lobby).",
  "withheld": []
 },
 "standing_water": {
  "agreement": "Seen in the full read, confirmed close up.",
  "area": "stockroom",
  "caption_match": "none",
  "caption_mismatch": false,
  "caption_note": "",
  "checks": [{"answer": "damage visible: yes", "model": "qwen3-vl:4b-instruct", "step": "quick_look"}, {"answer": "damage visible: yes; 1 area marked", "model": "qwen3-vl:4b-instruct", "step": "full_read"}, {"answer": "kept 1", "model": "qwen3-vl:4b-instruct", "step": "close_up"}],
  "context": null,
  "copy_of": null,
  "damage_visible": "yes",
  "group": "damage",
  "guardrail_flags": [],
  "image_kind": "damage_photo",
  "image_quality": "good",
  "is_damage_photo": true,
  "limitations": ["what is above the tiles"],
  "merged_duplicates": 0,
  "meta": {"box_format": {"order": "xyxy", "scale": 1000}, "calls": [{"model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "quick_look", "task": "photo_quick"}, {"model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "full_read", "task": "photo_read"}, {"crops": 1, "model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "close_up", "task": "photo_check"}], "context_sent": false, "model": "qwen3-vl:4b-instruct", "postprocess": "merge-v2", "prompt_version": "photo-v5", "quick_model": "qwen3-vl:4b-instruct", "read_side": 1024, "second_model": null},
  "observations": [{"agreement": "seen in the full read, confirmed close up", "also": [], "bbox": [0.2, 0.5, 0.7, 0.9], "box_raw": [200, 500, 700, 900], "check": "kept", "checked_by": "close_up", "close_up": {"clean": "no", "damage": ["standing_water"]}, "component": "floor", "confidence": 0.9, "damage_type": "standing_water", "description": "A brown ring on the tile.", "model_confidence": "high", "severity": "moderate"}],
  "pipeline": "v5",
  "quick_look": {"damage_visible": "yes", "scene": "room", "subject": "a glossy floor"},
  "review": false,
  "scene": "close_up",
  "severity": "moderate",
  "subject": "a glossy floor",
  "summary": "Ceiling tiles.",
  "verdict": "Visible damage: standing water on the floor.",
  "withheld": []
 },
 "water_dropped": {
  "agreement": "The quick look and the full read saw damage that the close-up check did not confirm.",
  "area": "stockroom",
  "caption_match": "none",
  "caption_mismatch": false,
  "caption_note": "",
  "checks": [{"answer": "damage visible: yes", "model": "qwen3-vl:4b-instruct", "step": "quick_look"}, {"answer": "damage visible: yes; 1 area marked", "model": "qwen3-vl:4b-instruct", "step": "full_read"}, {"answer": "dropped 1", "model": "qwen3-vl:4b-instruct", "step": "close_up"}],
  "context": null,
  "copy_of": null,
  "damage_visible": "yes",
  "group": "look",
  "guardrail_flags": [],
  "image_kind": "other",
  "image_quality": "good",
  "is_damage_photo": false,
  "limitations": ["what is above the tiles"],
  "merged_duplicates": 0,
  "meta": {"box_format": {"order": "xyxy", "scale": 1000}, "calls": [{"model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "quick_look", "task": "photo_quick"}, {"model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "full_read", "task": "photo_read"}, {"crops": 1, "model": "qwen3-vl:4b-instruct", "output_tokens": 30, "step": "close_up", "task": "photo_check"}], "context_sent": false, "model": "qwen3-vl:4b-instruct", "postprocess": "merge-v2", "prompt_version": "photo-v5", "quick_model": "qwen3-vl:4b-instruct", "read_side": 1024, "second_model": null},
  "observations": [],
  "pipeline": "v5",
  "quick_look": {"damage_visible": "yes", "scene": "room", "subject": "a glossy floor"},
  "review": true,
  "scene": "close_up",
  "severity": null,
  "subject": "a glossy floor",
  "summary": "Ceiling tiles.",
  "verdict": "Needs a look: the quick look and the full read saw damage that the close-up check did not confirm.",
  "withheld": [{"bbox": [0.2, 0.5, 0.7, 0.9], "box_raw": [200, 500, 700, 900], "close_up": {"clean": "yes", "damage": ["none"]}, "component": "floor", "damage_type": "standing_water", "description": "A brown ring on the tile.", "model_confidence": "high", "reason": "the close-up check found no damage there", "second_opinion": null, "severity": "moderate"}]
 }
}
""")
_FLOOR = ("standing_water", "floor", (200, 500, 700, 900))
_GLOSSY = {"subject": "a glossy floor", "scene": "room", "damage_visible": "yes"}
GOLDEN_SCENARIOS = {
    "no_damage": {"photo_quick": [{"subject": "elevator door in a lobby", "scene": "room", "damage_visible": "no"}]},
    "kept_and_unsure": {
        "photo_quick": [{"subject": "ceiling", "scene": "close_up", "damage_visible": "yes"}],
        "photo_read": [_read([_box(), _box("possible_microbial_growth", "ceiling", (50, 600, 300, 950), "minor")])],
        "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no", "c2_damage": ["unclear"],
                         "c2_clean": "unclear"}]},
    "standing_water": {"photo_quick": [_GLOSSY], "photo_read": [_read([_box(*_FLOOR)], subject="a glossy floor")],
                       "photo_check": [{"c1_damage": ["standing_water"], "c1_clean": "no"}]},
    "water_dropped": {"photo_quick": [_GLOSSY], "photo_read": [_read([_box(*_FLOOR)], subject="a glossy floor")],
                      "photo_check": [{"c1_damage": ["none"], "c1_clean": "yes"}]},
}


def _without_timing(x):
    if isinstance(x, dict):
        return {k: _without_timing(v) for k, v in x.items() if k not in ("latency_s", "seconds")}
    if isinstance(x, list):
        return [_without_timing(v) for v in x]
    return x


def _golden_run(model, name: str, **kw) -> dict:
    model.answers = {k: list(v) for k, v in GOLDEN_SCENARIOS[name].items()}
    return _without_timing(v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="",
                                               read_side=1024, **kw))


@pytest.mark.parametrize("name", sorted(GOLDEN_SCENARIOS))
def test_switches_off_the_output_is_what_it_was_before_the_water_check(model, name):
    """30 Nov 2026: with PHOTO_WATER_CHECK off (the default), analyze_photo_v5's output is identical to what the code
    gave before the check existed, and not one extra model call is made."""
    from app.config import settings

    assert settings.photo_water_check is False and settings.photo_panels is False
    out = _golden_run(model, name)
    assert out == GOLDEN[name]
    assert "water_check" not in out["meta"] and "water_check" not in [c["step"] for c in out["checks"]]
    assert {c["task"] for c in model} <= {"photo_quick", "photo_read", "photo_check"}  # no probe, nothing else


# ---------------------------------------------------------------- the water check: a reflection is not standing water
@pytest.fixture()
def probes(monkeypatch):
    """A scripted provider.probe: `probes.script(n)` gives the probabilities by MEANING for the n-th call (0-based); they
    are mapped to the letters the question printed, so each option order is honoured. Every call is logged."""
    class Log(list):
        script = None

    log = Log()
    log.script = lambda n: {"puddle": 1.0}
    seen = {v: k for k, v in v5.WATER_MEANINGS.items()}

    def fake(self, *, model, prompt, options, images=None, system="", task="probe", timeout=600):
        lines = [x for x in prompt.splitlines() if x[1:3] == ") "]
        letter_of = {seen[x[3:]]: x[0] for x in lines}
        want = log.script(len(log))
        p = {letter_of[m]: want.get(m, 0.0) for m in v5.WATER_MEANINGS}
        log.append({"model": model, "task": task, "prompt": prompt, "options": options, "images": list(images or []),
                    "system": system, "letters": letter_of})
        return {"answer": max(p, key=p.get), "p": p, "top": []}, {"model": model, "task": task, "latency_s": 0.3}

    monkeypatch.setattr(type(v5.provider), "probe", fake)
    return log


REFLECT = {"reflection": 0.9, "wet": 0.04, "puddle": 0.03, "cannot_tell": 0.03}
PUDDLE = {"reflection": 0.05, "wet": 0.1, "puddle": 0.8, "cannot_tell": 0.05}
WET = {"reflection": 0.1, "wet": 0.7, "puddle": 0.1, "cannot_tell": 0.1}
MIXED = {"reflection": 0.5, "wet": 0.1, "puddle": 0.3, "cannot_tell": 0.1}  # doubt (>= 0.4), not a drop (< 0.6)
KEPT_WATER = {"c1_damage": ["standing_water"], "c1_clean": "no"}


def _water_run(model, boxes, checks, **kw) -> dict:
    """A photo the quick look says shows damage, read with `boxes`, checked close up with `checks` (one answer set for
    all the crops), then through the water check."""
    model.answers = {"photo_quick": [dict(_GLOSSY)], "photo_read": [_read(boxes, subject="a glossy floor")],
                     "photo_check": [checks]}
    return v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", read_side=1024,
                               **{"water_check": True, **kw})


def test_a_reflection_is_dropped_and_withheld_and_the_group_is_settled_again(model, probes):
    """CLM-90011 p.4: a lamp's reflection on a glossy floor was read as standing water and the close-up check confirmed
    it. The water check reads the close-up as a reflection: the box is withheld with its reason, settle() re-decides."""
    probes.script = lambda n: REFLECT
    r = _water_run(model, [_box(*_FLOOR)], KEPT_WATER)
    assert r["observations"] == []
    (w,) = r["withheld"]
    assert w["damage_type"] == "standing_water" and w["reason"] == v5.WATER_REASON
    assert w["reason"] == "the close-up looks like light reflected by a dry surface, not water"
    assert w["water_check"]["p"]["reflection"] == 0.9 and w["water_check"]["verdict"] == "dropped"
    assert w["close_up"] == {"damage": ["standing_water"], "clean": "no"}  # the close-up's own answers stay
    assert r["group"] == "look" and r["review"] is True and r["is_damage_photo"] is False  # the quick look saw damage
    assert r["verdict"] == "Needs a look: the quick look and the full read saw damage that the close-up check did not confirm."
    assert [c["step"] for c in r["checks"]] == ["quick_look", "full_read", "close_up", "water_check"]
    assert r["checks"][-1]["answer"] == "1 water area checked: dropped 1"
    assert r["meta"]["water_check"] is True
    assert [c["step"] for c in r["meta"]["calls"]].count("water_check") == 2  # one call per order per box
    assert [c["task"] for c in probes] == ["water_check", "water_check"] and all(c["model"] == QWEN for c in probes)


def test_a_dropped_water_box_leaves_the_other_kept_box_to_decide_the_group(model, probes):
    probes.script = lambda n: REFLECT
    model.answers = {"photo_quick": [dict(_GLOSSY)],
                     "photo_read": [_read([_box(*_FLOOR), _box("cracking", "wall", (500, 100, 900, 400))])],
                     "photo_check": [{"c1_damage": ["standing_water"], "c1_clean": "no", "c2_damage": ["cracking"],
                                      "c2_clean": "no"}]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", water_check=True)
    assert [o["damage_type"] for o in r["observations"]] == ["cracking"] and "water_check" not in r["observations"][0]
    assert [w["damage_type"] for w in r["withheld"]] == ["standing_water"]
    assert r["group"] == "damage" and r["verdict"] == "Visible damage: cracking on the wall."
    assert len(probes) == 2  # the cracking box was never asked about


def test_a_puddle_or_wet_answer_leaves_the_box_unchanged(model, probes):
    for answer in (PUDDLE, WET):
        probes.clear()
        probes.script = lambda n, a=answer: a
        r = _water_run(model, [_box(*_FLOOR)], KEPT_WATER)
        (o,) = r["observations"]
        assert o["check"] == "kept" and o["checked_by"] == "close_up" and o["confidence"] == 0.9
        assert o["agreement"] == "seen in the full read, confirmed close up" and r["withheld"] == []
        assert o["water_check"]["verdict"] == "unchanged"
        assert r["group"] == "damage" and r["verdict"] == "Visible damage: standing water on the floor."
        assert r["checks"][-1]["answer"] == "1 water area checked: unchanged 1" and r["meta"]["water_check"] is True
        # nothing but the water check's additions differs from today's output
        base = {k: v for k, v in _without_timing(r).items() if k != "meta"}
        base["checks"] = [c for c in base["checks"] if c["step"] != "water_check"]
        base["observations"] = [{k: v for k, v in o.items() if k != "water_check"} for o in base["observations"]]
        want = {k: v for k, v in GOLDEN["standing_water"].items() if k != "meta"}
        assert base == want


def test_a_doubtful_kept_box_becomes_unsure_and_the_photo_goes_to_a_look(model, probes):
    probes.script = lambda n: MIXED
    r = _water_run(model, [_box(*_FLOOR)], KEPT_WATER)
    (o,) = r["observations"]
    assert o["check"] == "unsure" and o["checked_by"] == "water_check" and o["confidence"] == 0.5
    assert o["agreement"] == "seen in the full read; the close-up may show a reflection, not water"
    assert r["withheld"] == [] and r["group"] == "look" and r["review"] is True and r["is_damage_photo"] is False
    assert r["verdict"] == "Needs a look: standing water on the floor that the close-up check could not confirm."
    assert r["checks"][-1]["answer"] == "1 water area checked: unsure 1"


def test_the_water_check_never_upgrades_an_unsure_box(model, probes):
    unsure = {"c1_damage": ["unclear"], "c1_clean": "unclear"}
    for answer in (PUDDLE, WET, MIXED):  # whatever it reads, an unsure box stays unsure
        probes.clear()
        probes.script = lambda n, a=answer: a
        r = _water_run(model, [_box(*_FLOOR)], unsure)
        (o,) = r["observations"]
        assert o["check"] == "unsure" and o["checked_by"] == "close_up" and o["confidence"] == 0.5
        assert o["agreement"] == "seen in the full read, not confirmed close up"
        assert r["group"] == "look" and len(probes) == 2
    probes.clear()
    probes.script = lambda n: REFLECT  # a clear reflection may still remove it
    r = _water_run(model, [_box(*_FLOOR)], unsure)
    assert r["observations"] == [] and r["withheld"][0]["reason"] == v5.WATER_REASON
    # a box the close-up check dropped is not asked about at all
    probes.clear()
    r = _water_run(model, [_box(*_FLOOR)], {"c1_damage": ["none"], "c1_clean": "yes"})
    assert probes == [] and r["withheld"][0]["reason"] == "the close-up check found no damage there"
    assert "water_check" not in [c["step"] for c in r["checks"]] and "water_check" not in r["meta"]


def test_boxes_that_are_not_standing_water_are_left_alone(model, probes):
    probes.script = lambda n: REFLECT
    model.answers = {"photo_quick": [dict(_GLOSSY)],
                     "photo_read": [_read([_box("water_staining"), _box("wet_saturated_material", "floor", (500, 500, 900, 900)),
                                           _box(*_FLOOR)])],
                     "photo_check": [{"c1_damage": ["water_staining"], "c1_clean": "no",
                                      "c2_damage": ["wet_saturated_material"], "c2_clean": "no",
                                      "c3_damage": ["standing_water"], "c3_clean": "no"}]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", water_check=True)
    assert [(o["damage_type"], o["check"]) for o in r["observations"]] == [("water_staining", "kept"),
                                                                           ("wet_saturated_material", "kept")]
    assert all("water_check" not in o for o in r["observations"])
    assert [w["damage_type"] for w in r["withheld"]] == ["standing_water"] and len(probes) == 2
    assert v5.WATER_TYPES == ("standing_water",)
    probes.clear()  # no standing_water box at all: no probe, no step
    model.answers = {"photo_quick": [{"subject": "ceiling", "scene": "close_up", "damage_visible": "yes"}],
                     "photo_read": [_read([_box()])], "photo_check": [KEPT_WATER]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", water_check=True)
    assert probes == [] and [c["step"] for c in r["checks"]] == ["quick_look", "full_read", "close_up"]
    assert "water_check" not in r["meta"]


def test_both_orders_are_asked_and_their_answers_averaged(model, probes):
    order0 = {"reflection": 0.7, "wet": 0.2, "puddle": 0.05, "cannot_tell": 0.05}
    order1 = {"reflection": 0.5, "wet": 0.1, "puddle": 0.3, "cannot_tell": 0.1}
    probes.script = lambda n: (order0, order1)[n]
    (res,) = v5.water_lookalike(_jpeg(), [{"bbox": [0.2, 0.5, 0.7, 0.9]}], QWEN)
    assert res["p"] == {"reflection": 0.6, "wet": 0.15, "puddle": 0.175, "cannot_tell": 0.075}
    assert [o["order"] for o in res["orders"]] == [list(o) for o in v5.WATER_ORDERS]
    assert [o["answer"] for o in res["orders"]] == ["A", "B"]  # the raw answers, each as its own order printed it
    assert [o["meaning"] for o in res["orders"]] == ["reflection", "reflection"]
    assert res["orders"][1]["p"] == {"puddle": 0.3, "reflection": 0.5, "wet": 0.1, "cannot_tell": 0.1}
    first, second = probes
    assert first["prompt"] != second["prompt"] and first["options"] == second["options"] == ["A", "B", "C", "D"]
    assert first["letters"]["reflection"] == "A" and second["letters"]["reflection"] == "B"
    assert all(first["letters"][m] != second["letters"][m] for m in ("reflection", "wet", "puddle"))  # each moves
    assert first["letters"]["cannot_tell"] == second["letters"]["cannot_tell"] == "D"


def test_an_averaged_answer_cancels_a_liking_for_one_letter(model, probes):
    """A model that leans to "A" says reflection in the first order and puddle in the second; one order alone would
    have dropped the box, the average does not."""
    def lean(n):
        letter_first = {"reflection": 0.9, "wet": 0.04, "puddle": 0.03, "cannot_tell": 0.03}
        return letter_first if n % 2 == 0 else {"puddle": 0.9, "reflection": 0.04, "wet": 0.03, "cannot_tell": 0.03}

    probes.script = lean
    r = _water_run(model, [_box(*_FLOOR)], KEPT_WATER)
    (o,) = r["observations"]
    assert o["water_check"]["p"]["reflection"] == 0.47 and o["water_check"]["p"]["puddle"] == 0.465
    assert o["check"] == "unsure" and o["checked_by"] == "water_check"  # doubt, no drop: 0.47 < 0.6
    assert v5.water_verdict("kept", o["water_check"]["orders"][0]["p"]) == "dropped"  # the first order alone would drop


def test_the_water_question_is_about_the_crop_only(model, probes):
    probes.script = lambda n: PUDDLE
    box = {**_box(*_FLOOR), "description": "Pooled water reflecting a lamp on the floor"}
    r = _water_run(model, [box], KEPT_WATER)
    assert r["observations"][0]["description"].startswith("Pooled water")  # the full read's words are stored...
    for q in probes:
        p = q["prompt"].lower()
        assert "lamp" not in p and "pooled" not in p and "full read" not in p and "caption" not in p  # ...never asked
        assert "standing_water" not in p and "damage" not in p and "close-up" in p
        assert q["system"] == v5.SYSTEM and len(q["images"]) == 1
        side = Image.open(io.BytesIO(q["images"][0])).size
        assert max(side) == v5.CHECK_SIDE  # the box's own crop (crop_box), not the whole photo
    assert probes[0]["images"][0] == probes[1]["images"][0]  # both orders see the same crop (Ollama caches it)


def test_an_unreadable_probe_never_removes_anything(model, probes, monkeypatch):
    def empty(self, *, model, prompt, options, images=None, system="", task="probe", timeout=600):
        return {"answer": "", "p": {}, "top": []}, {"model": model, "task": task}

    monkeypatch.setattr(type(v5.provider), "probe", empty)
    (res,) = v5.water_lookalike(_jpeg(), [{"bbox": None}], QWEN)
    assert res["p"] == {"reflection": 0.0, "wet": 0.0, "puddle": 0.0, "cannot_tell": 1.0}
    assert v5.water_verdict("kept", res["p"]) is None
    r = _water_run(model, [_box(*_FLOOR)], KEPT_WATER)
    assert r["observations"][0]["check"] == "kept" and r["group"] == "damage"


def test_the_thresholds_are_the_codes_bars():
    assert (v5.WATER_DROP, v5.WATER_DOUBT) == (0.6, 0.4)
    p = lambda r, w=0.0, pu=0.0: {"reflection": r, "wet": w, "puddle": pu, "cannot_tell": 0.0}  # noqa: E731
    assert v5.water_verdict("kept", p(0.6)) == "dropped" and v5.water_verdict("unsure", p(0.6)) == "dropped"
    assert v5.water_verdict("kept", p(0.6, 0.35, 0.3)) == "unsure"  # >= 0.6 but not above wet + puddle: doubt only
    assert v5.water_verdict("kept", p(0.4)) == "unsure" and v5.water_verdict("kept", p(0.39)) is None
    assert v5.water_verdict("unsure", p(0.5)) is None and v5.water_verdict("unsure", p(0.0)) is None  # never upgraded
    assert v5.water_verdict("dropped", p(1.0)) is None  # only kept or unsure boxes are looked at


def test_the_switch_in_settings_turns_the_check_on_and_off(model, probes, monkeypatch):
    from app.config import settings

    probes.script = lambda n: REFLECT
    model.answers = {"photo_quick": [dict(_GLOSSY)], "photo_read": [_read([_box(*_FLOOR)])], "photo_check": [KEPT_WATER]}
    off = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="")  # None: the setting, off
    assert probes == [] and off["group"] == "damage" and "water_check" not in off["meta"]
    monkeypatch.setattr(settings, "photo_water_check", True)
    model.answers = {"photo_quick": [dict(_GLOSSY)], "photo_read": [_read([_box(*_FLOOR)])], "photo_check": [KEPT_WATER]}
    on = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="")
    assert len(probes) == 2 and on["meta"]["water_check"] is True and on["observations"] == []
    probes.clear()
    model.answers = {"photo_quick": [dict(_GLOSSY)], "photo_read": [_read([_box(*_FLOOR)])], "photo_check": [KEPT_WATER]}
    forced_off = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", water_check=False)
    assert probes == [] and forced_off["group"] == "damage"  # the parameter wins over the setting


def test_the_second_look_boxes_go_through_the_water_check_too(model, probes):
    probes.script = lambda n: REFLECT
    model.answers = {"photo_quick": [dict(_GLOSSY)], "photo_read": [_read(seen="no", subject="a glossy floor")],
                     "photo_read2": [_read([_box(*_FLOOR)], subject="a glossy floor")], "photo_check": [KEPT_WATER]}
    r = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", water_check=True)
    assert [c["step"] for c in r["checks"]] == ["quick_look", "full_read", "second_look", "close_up", "water_check"]
    assert r["observations"] == [] and r["withheld"][0]["reason"] == v5.WATER_REASON and len(probes) == 2
    assert r["group"] == "look"


# ---------------------------------------------------------------- panels: one image holding several photos
# 30 Nov 2026, CLM-90011 p.4: two photos side by side; the full read put both boxes in the left half. With PHOTO_PANELS
# on, each photo is read on its own and ONE result is stored, boxes mapped back to the whole image. find_panels and the
# models are stubbed here (the detector has its own tests: tests/test_panels.py).
LEFT_RIGHT = [(0.0, 0.0, 0.5, 1.0), (0.5, 0.0, 1.0, 1.0)]


@pytest.fixture()
def split(monkeypatch):
    """find_panels stubbed: `split.rects` is what it returns (an Exception is raised); `split.calls` counts the calls."""
    class S:
        rects: object = list(LEFT_RIGHT)
        calls = 0

    def fake(image):
        S.calls += 1
        if isinstance(S.rects, Exception):
            raise S.rects
        return list(S.rects)

    monkeypatch.setattr(v5.panel_finder, "find_panels", fake)
    S.calls = 0
    S.rects = list(LEFT_RIGHT)
    return S


def _task(quick, read=None, check=None, subject="a photo", scene="equipment") -> dict:
    out = {"photo_quick": {"subject": subject, "scene": scene, "damage_visible": quick}}
    if read is not None:
        out["photo_read"] = read
    if check is not None:
        out["photo_check"] = check
    return out


def _panel_run(model, left: dict, right: dict, ctx=None, **kw) -> dict:
    """`left` and `right`: each panel's scripted answers by task (`_task`); the panels run in reading order."""
    answers: dict = {}
    for side in (left, right):
        for task, ans in side.items():
            answers.setdefault(task, []).append(ans)
    model.answers = answers
    kw = {"read_model": QWEN, "quick_model": QWEN, "second_model": "", "read_side": 1024, "panels": True, **kw}
    return v5.analyze_photo_v5(_jpeg(), context=ctx, **kw)


BLUE_UNIT = _task("no", subject="a blue unit")
CHAR = _task("yes", _read([_box("burn_char", "equipment", (100, 100, 400, 400))], subject="burnt equipment"),
             {"c1_damage": ["burn_char"], "c1_clean": "no"}, subject="burnt equipment")
STAIN = _task("yes", _read([_box()], subject="a stained ceiling"), {"c1_damage": ["water_staining"], "c1_clean": "no"},
              subject="a stained ceiling", scene="close_up")
CRACK = _task("yes", _read([_box("cracking", "wall", (500, 500, 900, 900), "severe")], subject="a cracked wall"),
              {"c1_damage": ["cracking"], "c1_clean": "no"}, subject="a cracked wall", scene="close_up")
MOULD = _task("yes", _read([_box("possible_microbial_growth", "ceiling", (50, 600, 300, 950), "minor")], subject="a ceiling"),
              {"c1_damage": ["unclear"], "c1_clean": "unclear"}, subject="a ceiling", scene="close_up")
HALLWAY = _task("no", subject="a hallway", scene="room")


def test_the_char_in_the_right_photo_is_a_right_panel_box(model, split):
    """CLM-90011 p.4 as a stub: the left photo shows a blue unit and no damage, the right one the charring. The box is
    the right panel's, mapped to the whole image; the left photo shows nothing."""
    r = _panel_run(model, BLUE_UNIT, CHAR)
    (o,) = r["observations"]
    assert o["damage_type"] == "burn_char" and o["panel"] == 2 and o["panel_rect"] == [0.5, 0.0, 1.0, 1.0]
    assert o["bbox"] == [0.55, 0.1, 0.7, 0.4] and o["box_raw"] == [100, 100, 400, 400]  # 0.5 + 0.1 * 0.5; raw = the panel's
    assert o["bbox"][0] >= 0.5  # in the right half of the whole image, never the left
    assert o["check"] == "kept" and o["confidence"] == 0.9
    assert r["group"] == "damage" and r["review"] is False and r["is_damage_photo"] is True
    assert r["verdict"] == "Visible damage: burning on the equipment (right photo)."
    assert r["agreement"] == ("Left photo: The quick look found no damage; no full read was needed. "
                              "Right photo: Seen in the full read, confirmed close up.")
    assert r["subject"] == "2 photos in one image: a blue unit; burnt equipment"
    assert r["quick_look"] == {"subject": "2 photos in one image: a blue unit; burnt equipment", "scene": "equipment",
                               "damage_visible": "yes"}
    assert [c["task"] for c in model] == ["photo_quick", "photo_quick", "photo_read", "photo_check"]  # left: quick; right: all
    assert r["meta"]["panels"] == [{"rect": [0.0, 0.0, 0.5, 1.0], "group": "context", "name": "left photo"},
                                   {"rect": [0.5, 0.0, 1.0, 1.0], "group": "damage", "name": "right photo"}]
    assert r["panels"] == r["meta"]["panels"]  # stored with the reading (meta is not), so the photo viewer can draw them
    assert o["panel"] == 2 and o["panel_rect"] == [0.5, 0.0, 1.0, 1.0]
    assert [(c["step"], c["panel"]) for c in r["meta"]["calls"]] == [("quick_look", 1), ("quick_look", 2),
                                                                      ("full_read", 2), ("close_up", 2)]
    assert r["meta"]["latency_s"] == 2.0 and r["meta"]["prompt_version"] == "photo-v5"
    assert [c["answer"] for c in r["checks"]] == ["left photo: damage visible: no", "right photo: damage visible: yes",
                                                  "right photo: damage visible: yes; 1 area marked",
                                                  "right photo: kept 1"]
    assert [c["step"] for c in r["checks"]] == ["quick_look", "quick_look", "full_read", "close_up"]


def test_each_panel_is_cut_out_of_the_original_and_its_read_is_told_which_panel_it_is(model, split, monkeypatch):
    sizes = []
    orig = type(v5.provider).chat_json

    def wrap(self, **kw):
        sizes.append((kw["task"], [Image.open(io.BytesIO(b)).size for b in kw["images"]]))
        return orig(self, **kw)

    monkeypatch.setattr(type(v5.provider), "chat_json", wrap)
    _panel_run(model, STAIN, CHAR)
    by_task: dict = {}
    for t, s in sizes:
        by_task.setdefault(t, []).append(s)
    assert by_task["photo_quick"] == [[(320, 480)], [(320, 480)]]  # each panel: half of 640 x 480, not the whole image
    assert by_task["photo_read"] == [[(320, 480)], [(320, 480)]]
    reads = [c for c in model if c["task"] == "photo_read"]
    assert "This picture is the left photo (panel 1 of 2) of one image that holds 2 photos printed together." in reads[0]["prompt"]
    assert "This picture is the right photo (panel 2 of 2) of one image that holds 2 photos printed together." in reads[1]["prompt"]
    assert "printed together" not in [c for c in model if c["task"] == "photo_quick"][0]["prompt"]  # the quick look stays blind
    note = v5.panel_note("left photo", 1, 2)
    assert "damage" not in note and "caption" not in note and "fire" not in note  # neutral
    # the note stands after the claim-file context, and alone when there is none
    assert v5.context_text(None) == "" and v5.context_text({"panel_note": "N."}) == "N."
    ctx = {"where": "upload", "filename": "site notes.jpg"}
    assert v5.context_text({**ctx, "panel_note": "N."}) == v5.context_text(ctx) + " N."


def test_the_panels_groups_are_combined_by_the_code(model, split):
    """look beats damage beats context; the worst severity; the reasons named by panel."""
    both = _panel_run(model, STAIN, CRACK)  # damage + damage
    assert both["group"] == "damage" and both["severity"] == "severe" and both["review"] is False
    assert both["verdict"] == "Visible damage: staining on the ceiling (left photo); cracking on the wall (right photo)."
    assert [(o["damage_type"], o["panel"]) for o in both["observations"]] == [("water_staining", 1), ("cracking", 2)]
    assert both["observations"][1]["bbox"] == [0.75, 0.5, 0.95, 0.9]  # 0.5 + 0.5 * 0.5 ... 0.5 + 0.9 * 0.5
    assert both["damage_visible"] == "yes" and both["area"] == "stockroom"

    mixed = _panel_run(model, STAIN, MOULD)  # damage + a box the close-up check could not confirm: a look
    assert mixed["group"] == "look" and mixed["review"] is True and mixed["is_damage_photo"] is False
    assert mixed["verdict"] == ("Needs a look: right photo: possible mould on the ceiling that the close-up check could "
                                "not confirm.")
    assert [(o["panel"], o["check"]) for o in mixed["observations"]] == [(1, "kept"), (2, "unsure")]  # both still shown
    assert mixed["severity"] == "moderate"

    both_look = _panel_run(model, MOULD, MOULD)
    assert both_look["verdict"] == ("Needs a look: left photo: possible mould on the ceiling that the close-up check "
                                    "could not confirm; and right photo: possible mould on the ceiling that the close-up "
                                    "check could not confirm.")

    none = _panel_run(model, BLUE_UNIT, HALLWAY)  # nothing in either
    assert none["group"] == "context" and none["review"] is False and none["observations"] == [] and none["severity"] is None
    assert none["verdict"] == "No damage visible (2 photos in one image: a blue unit; a hallway)."
    assert none["damage_visible"] == "no" and none["image_kind"] == "other" and none["scene"] == "equipment"


def test_a_panel_the_steps_disagree_on_sends_the_whole_image_to_a_look(model, split):
    right = {"photo_quick": {"subject": "a wall", "scene": "exterior", "damage_visible": "yes"},
             "photo_read": _read(seen="no", subject="a wall"), "photo_read2": _read(seen="no", subject="a wall")}
    r = _panel_run(model, BLUE_UNIT, right)
    assert r["group"] == "look" and r["review"] is True and r["observations"] == []
    assert r["verdict"] == "Needs a look: right photo: the quick look saw damage that neither full read marked."
    assert [c["step"] for c in r["checks"]] == ["quick_look", "quick_look", "full_read", "second_look"]
    assert r["damage_visible"] == "no" and r["quick_look"]["damage_visible"] == "yes"  # as a single photo: the full read's


def test_the_caption_must_misfit_every_panel_that_shows_damage(model, split):
    ctx = {"where": "figure", "doc_type": "adjuster_report", "page": 4, "k": 1, "of": 1,
           "caption": "Photo 4: Charred equipment in the mechanical room", "nearby": []}
    left = _task("yes", _read([_box()], subject="a stained ceiling", match="no"),
                 {"c1_damage": ["water_staining"], "c1_clean": "no"}, subject="a stained ceiling")
    right = _task("yes", _read([_box("burn_char", "equipment")], subject="burnt equipment", match="yes"),
                  {"c1_damage": ["burn_char"], "c1_clean": "no"}, subject="burnt equipment")
    r = _panel_run(model, left, right, ctx)
    # the caption fits the right photo: the left one is not sent to a look for it, and no mismatch is stored
    assert r["caption_match"] == "yes" and r["caption_mismatch"] is False
    assert r["group"] == "damage" and r["review"] is False
    assert [o["panel"] for o in r["observations"]] == [1, 2]
    assert r["verdict"] == "Visible damage: staining on the ceiling (left photo); burning on the equipment (right photo)."
    assert r["context"]["caption"] == ctx["caption"] and r["context"]["text"].startswith("Context from the claim file")
    assert "panel" not in r["context"]["text"] and "panel_note" not in r["context"]
    # every panel that shows damage misfits: both say no
    both_no = _task("yes", _read([_box("burn_char", "equipment")], subject="x", match="no"),
                    {"c1_damage": ["burn_char"], "c1_clean": "no"})
    r = _panel_run(model, left, both_no, ctx)
    assert r["caption_match"] == "no" and r["caption_mismatch"] is True and r["group"] == "look" and r["review"] is True
    assert r["verdict"] == ("Needs a look: left photo: the caption does not match what the photo shows; and right photo: "
                            "the caption does not match what the photo shows.")
    # a panel with no damage never counts against the caption, and the best answer across the panels is kept
    blue = _task("no", _read(seen="no", subject="a blue unit", match="no"), subject="a blue unit")  # read: the caption names damage
    r = _panel_run(model, blue, right, ctx)
    assert r["caption_match"] == "yes" and r["caption_mismatch"] is False and r["group"] == "damage"


def test_the_combined_result_has_the_shape_of_a_single_photos(model, split):
    r = _panel_run(model, BLUE_UNIT, CHAR)
    split.rects = []
    model.answers = {"photo_quick": [{"subject": "ceiling", "scene": "close_up", "damage_visible": "no"}]}
    single = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", panels=True)
    assert set(r) - set(single) == {"panels"} and set(single) <= set(r)  # "panels": the viewer's divider and labels
    assert set(r["meta"]) - set(single["meta"]) == {"panels"}
    assert set(r["quick_look"]) == set(single["quick_look"])
    assert {k for o in r["observations"] for k in o} >= {"panel", "panel_rect", "bbox", "box_raw", "check", "agreement"}
    json.dumps(r)  # storable


def test_panels_off_or_not_split_the_output_is_what_it_was(model, split, monkeypatch):
    """The golden outputs captured before any of this: the switch off, on for an image find_panels does not split, on
    for a detector that fails, on for one rect, for a tiny rect and for more than 4 all give today's output; the
    detector is not even called with the switch off."""
    from app.config import settings

    assert settings.photo_panels is False
    for name in sorted(GOLDEN_SCENARIOS):
        split.calls = 0
        split.rects = list(LEFT_RIGHT)
        assert _golden_run(model, name) == GOLDEN[name] and split.calls == 0  # off: find_panels never called
        assert _golden_run(model, name, panels=False) == GOLDEN[name] and split.calls == 0
        split.rects = []
        assert _golden_run(model, name, panels=True) == GOLDEN[name] and split.calls == 1  # not a composite
        split.rects = [(0.0, 0.0, 1.0, 1.0)]  # one panel is no composite
        assert _golden_run(model, name, panels=True) == GOLDEN[name]
        split.rects = RuntimeError("detector failed")
        assert _golden_run(model, name, panels=True) == GOLDEN[name]
        split.rects = [(0.0, 0.0, 0.01, 1.0), (0.01, 0.0, 1.0, 1.0)]  # a 6 px wide panel: a doubt, the image is read whole
        assert _golden_run(model, name, panels=True) == GOLDEN[name]
        split.rects = [(0.0, 0.0, 0.2, 0.2)] * 5  # more than 4 is no photo collage
        assert _golden_run(model, name, panels=True) == GOLDEN[name]


def test_the_panel_switch_in_settings_turns_the_step_on_and_off(model, split, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "photo_panels", True)
    model.answers = {"photo_quick": [BLUE_UNIT["photo_quick"], BLUE_UNIT["photo_quick"]]}
    on = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="")  # None: the setting, on
    assert split.calls == 1 and "panels" in on["meta"] and len(model) == 2
    split.calls = 0
    model.clear()
    model.answers = {"photo_quick": [BLUE_UNIT["photo_quick"]]}
    off = v5.analyze_photo_v5(_jpeg(), read_model=QWEN, quick_model=QWEN, second_model="", panels=False)
    assert split.calls == 0 and "panels" not in off["meta"] and len(model) == 1  # the parameter wins


def test_the_water_check_runs_on_each_panel_and_its_drops_keep_their_panel(model, probes, split):
    probes.script = lambda n: REFLECT
    floor = _task("yes", _read([_box(*_FLOOR)], subject="a glossy floor"), KEPT_WATER, subject="a glossy floor", scene="room")
    r = _panel_run(model, BLUE_UNIT, floor, water_check=True)
    assert r["observations"] == [] and r["meta"]["water_check"] is True
    (w,) = r["withheld"]
    assert w["panel"] == 2 and w["panel_rect"] == [0.5, 0.0, 1.0, 1.0] and w["reason"] == v5.WATER_REASON
    assert w["bbox"] == [0.6, 0.5, 0.85, 0.9] and w["box_raw"] == [200, 500, 700, 900]
    assert r["group"] == "look" and r["verdict"].startswith("Needs a look: right photo: the quick look and the full read saw")
    assert [c["panel"] for c in r["meta"]["calls"] if c["step"] == "water_check"] == [2, 2]
    assert r["checks"][-1]["answer"] == "right photo: 1 water area checked: dropped 1"


def test_panel_names_and_ocr_rows_follow_where_the_panels_are():
    n = v5.panel_names
    assert n(LEFT_RIGHT) == ["left photo", "right photo"]
    assert n([(0, 0, 1, 0.5), (0, 0.5, 1, 1)]) == ["top photo", "bottom photo"]
    assert n([(0, 0, 0.33, 1), (0.33, 0, 0.66, 1), (0.66, 0, 1, 1)]) == ["left photo", "middle photo", "right photo"]
    grid = [(0, 0, 0.5, 0.5), (0.5, 0, 1, 0.5), (0, 0.5, 0.5, 1), (0.5, 0.5, 1, 1)]
    assert n(grid) == ["top-left photo", "top-right photo", "bottom-left photo", "bottom-right photo"]
    assert len(set(n([(0, 0, 0.5, 1), (0.5, 0, 1, 0.5), (0.5, 0.5, 1, 1)]))) == 3  # an odd layout: names stay distinct
    rows = [{"text": "L", "bbox": [0.1, 0.1, 0.2, 0.2]}, {"text": "R", "bbox": [0.7, 0.1, 0.8, 0.2]}, {"text": "?"}]
    assert [x["text"] for x in v5._printed_in(rows, [0.5, 0, 1, 1])] == ["R", "?"]
    assert [x["text"] for x in v5._printed_in(rows, [0, 0, 0.5, 1])] == ["L", "?"]
    assert v5._printed_in(None, [0, 0, 1, 1]) is None
    assert v5._map_box(None, LEFT_RIGHT[1]) is None and v5._map_box([0, 0, 1, 1], LEFT_RIGHT[1]) == [0.5, 0.0, 1.0, 1.0]
    assert v5._map_box([0.2, 0.4, 0.6, 0.8], (0.25, 0.5, 0.75, 1.0)) == [0.35, 0.7, 0.55, 0.9]


# ---------------------------------------------------------------- the collage set of the triage eval (no model)
def _item(kind, left, right, i=1):
    """A collage item as app.eval.triage builds them, without the image: each panel's labelled families and x range."""
    fams = {"fire": ["fire"], "water": ["water"], None: []}
    return {"id": f"c{i} {kind}", "kind": kind, "gutter": 0,
            "panels": [{"file": "a", "damage": left is not None, "types": [], "families": fams[left], "x": [0.0, 0.5]},
                       {"file": "b", "damage": right is not None, "types": [], "families": fams[right], "x": [0.5, 1.0]}]}


def _res(group, boxes=(), found=0):
    return {"group": group, "observations": [{"damage_type": t, "check": c, "bbox": b} for t, c, b in boxes],
            "withheld": [], "subject": "x", "meta": {"panels": [{}] * found}}


def test_collage_scoring_counts_boxes_by_the_panel_they_lie_in():
    from app.eval import triage

    rows = [
        # fire | clean: the char box is on the fire photo (right panel); a soot box on the clean photo is the wrong panel
        triage.collage_row(_item("damage+clean", "fire", None, 1),
                           _res("damage", [("burn_char", "kept", [0.1, 0.1, 0.3, 0.3]),
                                           ("soot_smoke_staining", "unsure", [0.6, 0.1, 0.8, 0.3]),
                                           ("cracking", "dropped", [0.1, 0.1, 0.2, 0.2])], found=2)),  # dropped: not shown
        # clean | water: no box anywhere, filed as no damage: the water panel is missed and the pair is hidden
        triage.collage_row(_item("clean+damage", None, "water", 2), _res("context")),
        # fire | water: char left (right panel), water right (right panel), a crack at the seam (neither's family: false)
        triage.collage_row(_item("damage+damage", "fire", "water", 3),
                           _res("look", [("burn_char", "kept", [0.1, 0.2, 0.4, 0.5]),
                                         ("standing_water", "kept", [0.7, 0.2, 0.9, 0.5]),
                                         ("cracking", "kept", [0.45, 0.2, 0.5, 0.5])], found=2)),
        triage.collage_row(_item("clean+clean", None, None, 4), _res("context")),
        {"id": "c5 clean+clean", "kind": "clean+clean", "error": "TimeoutError: x", "seconds": 1.0}]
    s = triage.score_collage(rows)
    b = [x["cls"] for r in rows[:4] for x in r["boxes"]]
    assert b == ["right", "wrong", "right", "right", "false"] and [x["panel"] for x in rows[0]["boxes"]] == [1, 2]
    assert (s["collages"], s["errors"], s["boxes"]) == (5, 1, 5)
    assert (s["right_panel"], s["wrong_panel"], s["false"]) == (3, 1, 1)
    assert (s["right_panel_pct"], s["wrong_panel_pct"], s["false_pct"]) == (60.0, 20.0, 20.0)
    assert (s["damage_panels"], s["missed"], s["missed_pct"]) == (4, "1/4", 25.0)
    assert s["missed_list"] == ["c2 clean+damage #2"] and s["wrong_list"] == ["c1 damage+clean soot_smoke_staining"]
    assert (s["clean_panels"], s["clean_panels_with_a_box"]) == (4, "1/4")  # the soot box lies in a clean panel
    assert s["hidden_collages"] == "1/3"  # the clean + damage pair filed as context
    assert s["groups"] == {"damage+clean": {"damage": 1}, "clean+damage": {"context": 1}, "damage+damage": {"look": 1},
                           "clean+clean": {"context": 1}}
    assert s["panels_found"] == "2/4"
    assert rows[0]["withheld"] == 0 and rows[2]["look"] is True and rows[0]["found"] == 2
    json.dumps(rows)


def test_a_collage_box_in_the_gutter_goes_to_the_nearer_panel_and_v3_shows_every_box():
    from app.eval import triage

    panels = [{"x": [0.0, 0.46]}, {"x": [0.5, 1.0]}]
    assert triage._panel_at([0.47, 0, 0.51, 1], panels) == 1  # centre 0.49: in the gutter, nearer the right photo
    assert triage._panel_at([0.40, 0, 0.50, 1], panels) == 0  # centre 0.45
    assert triage._panel_at(None, panels) is None and triage._panel_at([0.1, 0.1], panels) is None
    row = triage.collage_row(_item("damage+clean", "fire", None), {"observations": [
        {"damage_type": "burn_char", "bbox": [0.1, 0.1, 0.3, 0.3]}, {"damage_type": "burn_char", "bbox": None}]}, "v3")
    assert [b["cls"] for b in row["boxes"]] == ["right", "unplaced"] and row["group"] == "damage"


def test_the_collage_set_is_the_same_24_collages_every_time():
    from app.eval import triage

    if not (triage.TRIAGE / "labels.json").exists():
        pytest.skip("no test photos (python -m seed.fetch_photos --set triage)")
    a, b = triage.collage_items(), triage.collage_items()
    assert [x["data"] for x in a] == [x["data"] for x in b] and [x["id"] for x in a] == [x["id"] for x in b]
    assert len(a) == 24 and [sum(1 for x in a if x["kind"] == k) for k in
                             ("damage+clean", "clean+damage", "damage+damage", "clean+clean")] == [8, 8, 4, 4]
    assert sorted({x["gutter"] for x in a}) == [0, 8] and sum(1 for x in a if x["gutter"] == 8) == 12
    for x in a:
        im = Image.open(io.BytesIO(x["data"]))
        assert im.height == triage.COLLAGE_HEIGHT
        (p1, p2) = x["panels"]
        assert p1["x"][0] == 0.0 and p2["x"][1] == 1.0 and p1["x"][1] <= p2["x"][0]  # the gutter lies between them
        assert round((p2["x"][0] - p1["x"][1]) * im.width) in (0, x["gutter"], x["gutter"] - 1, x["gutter"] + 1)
        assert [p["damage"] for p in x["panels"]] == [k == "damage" for k in x["kind"].split("+")]
        if x["kind"] == "damage+damage":  # different families: a box can be told to be on the wrong photo
            assert not set(p1["families"]) & set(p2["families"])
    assert triage.CONFIGS["v5-a+p"]["panels"] and not triage.CONFIGS["v5-a+p"].get("water_check")
    assert triage.CONFIGS["v5-a+w"]["water_check"] and not triage.CONFIGS["v5-a+w"].get("panels")
    assert triage.CONFIGS["v5-a+pw"]["panels"] and triage.CONFIGS["v5-a+pw"]["water_check"]
    assert all(triage.CONFIGS[c][k] == triage.CONFIGS["v5-a"][k] for c in ("v5-a+p", "v5-a+w", "v5-a+pw")
               for k in ("quick", "read", "second"))  # v5-a's models


def test_run_photo_passes_the_switches_through(model, split, monkeypatch):
    """The configs' switches reach analyze_photo_v5 (stubbed here: no model), and a config without them runs with both
    off whatever the settings say."""
    from app.config import settings
    from app.eval import triage

    seen = []
    monkeypatch.setattr(v5, "analyze_photo_v5", lambda data, **kw: seen.append(kw) or {"ok": True})
    monkeypatch.setattr(settings, "photo_panels", True)
    monkeypatch.setattr(settings, "photo_water_check", True)
    for name in ("v5-a", "v5-a+p", "v5-a+w", "v5-a+pw"):
        triage.run_photo(triage.CONFIGS[name], b"x", None, None, 1024)
    assert [(k["panels"], k["water_check"]) for k in seen] == [(False, False), (True, False), (False, True), (True, True)]
    assert all(k["quick_model"] == QWEN and k["read_model"] == QWEN and k["second_model"] is None for k in seen)
