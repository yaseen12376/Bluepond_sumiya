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
    r = client.post("/api/outputs/CLM-P5B-O0/observations/2/dismiss", json={"reason": "a shadow"})
    assert r.status_code == 403  # a claims handler does not review the adjuster's photos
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
