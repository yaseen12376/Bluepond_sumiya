"""photo-context-v2 (7 Dec 2026): the Photos tab's story card and, per photo, what the AI sees beside what the documents
say, with the photo model's room answer (context_check) as a tie. Rules only here: no model runs."""
from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal, new_id
from app.models import AIOutput, AuditEvent, Job
from app.modules.photos import context_check as cc
from app.modules.photos import photo_context as px
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc
from tests.test_evidence import _page, _photo, _settle_jobs


def _seen(db, d, observations, review="unreviewed"):
    o = AIOutput(id=new_id("AIO"), claim_id=d.claim_id, stage_key="adjuster", document_id=d.id,
                 output_type="image_observation", key="photo", content={"observations": observations, "check": "full"},
                 source_refs=[], confidence=0.8, model_metadata={"model": "test"}, needs_review=True,
                 review_status=review)
    db.add(o)
    return o


def _obs(component, damage, check="kept", panel=None):
    return {"component": component, "damage_type": damage, "severity": "moderate", "check": check, "panel": panel,
            "group": "damage", "description": f"{damage} on the {component}"}


@pytest.fixture(scope="module")
def ctx_claim(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-PCX", "insured_name": "Context LLC",
                                           "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        _page(db, rep, 1, ["On March 5, 2026 a supply pipe burst above the kitchen ceiling and water leaked into the "
                           "kitchen and the hallway.",
                           "The kitchen ceiling has brown water staining over the sink.",
                           "The hallway floor boards are swollen and warped.",
                           "Equipment removed: 2026-03-09"])
        _page(db, rep, 2, ["1 | kitchen_ceiling_stain.jpg | Kitchen ceiling, brown staining",
                           "2 | hallway_floor_boards.jpg | Hallway floor, swollen boards"])
        kitchen = _photo(db, cid, "kitchen_ceiling_stain.jpg", "ffffffff00000000")
        bath = _photo(db, cid, "bath_wall.jpg", "0000ffff0000ffff")
        db.flush()
        _seen(db, kitchen, [_obs("ceiling", "water_staining")])
        _seen(db, bath, [_obs("wall", "cracking", check="unsure")])
        db.commit()
        ids = {"kitchen": kitchen.id, "bath": bath.id, "report": rep.id}
    yield cid, ids
    _settle_jobs(cid)


# ---------------------------------------------------------------- switch
def test_the_switch_is_off_by_default_and_the_api_says_so(client, ctx_claim, monkeypatch):  # noqa: F811
    monkeypatch.delenv("PHOTO_CONTEXT", raising=False)
    assert px.on() is False
    cid, _ = ctx_claim
    login(client, "sam")
    assert client.get(f"/api/claims/{cid}/photo-context").json() == {"enabled": False}


def test_the_switch_is_read_at_call_time(monkeypatch):
    monkeypatch.setenv("PHOTO_CONTEXT", "on")
    assert px.on() is True and px.mode() == "on"
    monkeypatch.setenv("PHOTO_CONTEXT", "off")
    assert px.on() is False and px.mode() == "off"
    monkeypatch.setenv("PHOTO_CONTEXT", "story")
    assert px.on() is False and px.mode() == "story"  # the per-photo part stays off


def test_story_mode_gives_the_story_card_only(client, ctx_claim, monkeypatch):  # noqa: F811
    """The client's prototype choice (7 Dec 2026): the story card, no quotes beside the photos and no job."""
    monkeypatch.setenv("PHOTO_CONTEXT", "story")
    cid, _ = ctx_claim
    login(client, "sam")
    with SessionLocal() as db:
        before = db.scalar(select(func.count()).select_from(Job).where(Job.claim_id == cid, Job.kind == px.JOB))
    r = client.get(f"/api/claims/{cid}/photo-context").json()
    assert r["enabled"] is True and r["mode"] == "story"
    assert set(r) == {"enabled", "mode", "version", "story"}  # nothing per photo
    assert any("supply pipe burst" in q["text"] for q in r["story"]["quotes"]) and all(q["refs"] for q in r["story"]["quotes"])
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Job).where(Job.claim_id == cid, Job.kind == px.JOB)) == before


# ---------------------------------------------------------------- text helpers
def test_a_table_row_keeps_its_description_words_only():
    assert px.cells_text("8. Clean the walls and ceiling - Light | 17,573. SF | 0.00 | 0.40 | 7,029.20") \
        == "Clean the walls and ceiling - Light"


def test_a_caption_of_only_file_types_names_nothing():
    assert px._names_something("jpg jpg jpg") is False
    assert px._names_something("Photo 3") is False
    assert px._names_something("Kitchen ceiling") is True


def test_photo_log_rows_are_one_statement_each():
    lines = [{"id": "L1", "text": "1 | kitchen.jpg | Kitchen ceiling, staining"},
             {"id": "L2", "text": "2 | hall.jpg | Hall floor, swollen"}]
    text, spans = px.page_text(lines)
    assert [ln["id"] for _, _, ln in spans] == ["L1", "L2"]
    assert px.ds.NEWLINE in text  # the second row starts a statement of its own


def test_a_sentence_pairs_each_damage_with_its_own_part():
    s = px.Statement("report", "D1", "adjuster_report", 1, "Corridor ceiling stained, wall base swollen")
    s.read_words(s.text)
    ceiling_stain = px.Spot([0], None, "ceiling", "water_staining", "moderate", "kept", "", "")
    wall_stain = px.Spot([0], None, "wall", "water_staining", "moderate", "kept", "", "")
    assert px._fits(ceiling_stain, s) == "words"
    assert px._fits(wall_stain, s) is None  # the wall is swollen, not stained


def _spot(part, damage, check="kept", severity="moderate"):
    return px.Spot([0], None, part, damage, severity, check, "", "")


def _said(text, kind="report"):
    s = px.Statement(kind, "D1", "adjuster_report", 1, text)
    s.read_words(text)
    return s


def test_a_broad_word_like_water_damage_matches_no_spot():
    s = _said("The sprinkler activated, resulting in extensive water damage to the walls, ceilings and flooring.")
    for damage in ("delamination_peeling", "water_staining", "wet_saturated_material", "possible_microbial_growth"):
        assert px._fits(_spot("wall", damage), s) is None


def test_free_of_damage_is_not_damage():
    for text in ("Inside the car, all panels (ceiling, wall, floor) appeared water spot- and streak- free.",
                 "The wall is stain-free.", "Ceiling free of stains and peeling."):
        for part in ("wall", "ceiling"):  # never a match ("not" when the reader sees the negation itself)
            assert px._fits(_spot(part, "water_staining"), _said(text)) in (None, "not")


def test_a_text_naming_the_photo_must_name_the_same_part():
    caption = _said("Image 9: Water pooling on top of elevator car.", kind="caption")
    assert px._fits(_spot("wall", "wet_saturated_material"), caption, cited=True) is None


def test_a_page_heading_is_not_a_caption_that_names_the_photo():
    assert px._says_something("SUBROGATION") is False
    assert px._says_something("Fire Report") is False
    assert px._says_something("Water pooling on top of the car") is True


def test_a_sentence_from_elsewhere_that_only_names_the_damage_is_not_shown():
    """Dev 7 Dec: an untied sentence that only names the damage was wrong 16 times in 20."""
    s = _said("Holes drilled in ceiling for drying.")
    s.order = 0
    content = {"observations": [_obs("ceiling", "missing_material")]}
    (row,) = px.match_photo(content, "unreviewed", set(), [s], set(), None, None)
    assert row["label"] == "photo_only" and row["quotes"] == [] and s.key in row["near"]
    (row,) = px.match_photo(content, "unreviewed", set(), [s], {s.key}, None, None)  # a text naming the photo
    assert row["label"] == "matches"


def _line(text, work, parts, order=0, place=None):
    line = _said(text, kind="estimate_line")
    line.work, line.parts, line.order, line.place = set(work), set(parts), order, place
    return line


def test_a_repair_line_from_no_named_room_is_yours_to_decide():
    """Dev 7 Dec: untied repair lines doing the work the damage needs were right 33 times in 51: shown, no verdict."""
    line = _line("R&R Vinyl tile", {"replace", "remove"}, {"floor"})
    content = {"observations": [_obs("floor", "burn_char")]}
    (row,) = px.match_photo(content, "unreviewed", set(), [line], set(), None, None)
    assert row["label"] == "maybe" and px.LABELS["maybe"] == "You decide"
    assert [q["statement"].key for q in row["quotes"]] == [line.key]


def test_peeling_paint_takes_a_repair_line_only_when_a_document_ties_it():
    """Seal-and-paint lines are every room's finishing work (dev 7 Dec: 0 of 4 untied ones right beside peeling)."""
    line = _line("Seal/prime (1 coat) then paint (2 coats) the ceiling", {"seal", "paint"}, {"ceiling"}, place="Kitchen")
    content = {"observations": [_obs("ceiling", "delamination_peeling")]}
    (row,) = px.match_photo(content, "unreviewed", set(), [line], set(), None, None)
    assert row["label"] == "photo_only" and line.key in row["near"]
    (row,) = px.match_photo(content, "unreviewed", set(), [line], set(), "Kitchen", "same room")
    assert row["label"] == "matches"
    soot = {"observations": [_obs("ceiling", "soot_smoke_staining")]}
    (row,) = px.match_photo(soot, "unreviewed", set(), [line], set(), None, None)
    assert row["label"] == "maybe"


def test_a_light_mark_is_not_matched_and_not_called_unphotographed():
    """Dev 7 Dec: minor marks fitted the text 3 times in 73."""
    s = _said("The kitchen ceiling has brown water staining over the sink.")
    s.order, s.place = 0, "Kitchen"
    o = {**_obs("ceiling", "water_staining"), "severity": "minor"}
    (row,) = px.match_photo({"observations": [o]}, "unreviewed", set(), [s], {s.key}, "Kitchen", "cited")
    assert row["label"] == "light" and row["quotes"] == [] and s.key in row["near"]
    assert px._unphotographed([s], row["near"], set(), {}) == []


def test_the_photo_models_sure_room_ties_a_text_of_that_room():
    line = _line("Seal the ceiling (1 coat)", {"seal"}, {"ceiling"}, place="Kitchen")
    content = {"observations": [_obs("ceiling", "water_staining")]}
    (row,) = px.match_photo(content, "unreviewed", set(), [line], set(), "Kitchen", "seen")
    assert row["label"] == "matches" and row["quotes"][0]["tier"] == "photo room"
    (row,) = px.match_photo(content, "unreviewed", set(), [line], set(), None, None)  # no room answer: yours to decide
    assert row["label"] == "maybe"


def test_the_room_answer_never_hides_a_text_of_another_room():
    """Dev 7 Dec: as a hider the room answer hid 5 right texts and 5 wrong ones."""
    line = _line("Seal the ceiling (1 coat)", {"seal"}, {"ceiling"}, place="Hallway")
    content = {"observations": [_obs("ceiling", "water_staining")]}
    (row,) = px.match_photo(content, "unreviewed", set(), [line], set(), "Kitchen", "seen")
    assert row["label"] == "maybe" and row["quotes"][0]["tier"] == "claim"


def test_only_a_sure_room_answer_counts():
    assert px.sure_room({"rooms": {"Kitchen": 0.93, "Hallway": 0.05, cc.CANT: 0.02}}) == ("Kitchen", 0.93)
    assert px.sure_room({"rooms": {"Kitchen": 0.7, "Hallway": 0.28, cc.CANT: 0.02}}) is None
    assert px.sure_room({"rooms": {"Kitchen": 0.02, cc.CANT: 0.98}}) is None
    assert px.sure_room(None) is None


def test_the_room_question_is_asked_again_only_for_new_options():
    want = {"P1": {"options": ["Kitchen", "Hallway"]}, "P2": {"options": ["Kitchen", "Hallway"]}}
    have = {"P1": {"options": ["Kitchen", "Hallway"], "rooms": {"Kitchen": 0.9}}, "P2": {"options": ["Kitchen"]}}
    assert cc.missing(want, have) == {"P2": {"options": ["Kitchen", "Hallway"]}}
    assert cc.missing({"P3": {"options": ["Kitchen"]}}, {}) == {}  # one room: nothing to ask


def test_a_report_line_about_work_done_is_not_damage_to_photograph():
    s = px.Statement("report", "D1", "supporting_report", 1, "Equipment removed: 2026-09-21")
    s.read_words(s.text)
    assert px._unphotographed([s], set(), set(), {}) == []


# ---------------------------------------------------------------- the tab
def test_each_photo_gets_what_the_ai_sees_beside_what_the_documents_say(client, ctx_claim, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PHOTO_CONTEXT", "on")
    cid, ids = ctx_claim
    login(client, "sam")
    r = client.get(f"/api/claims/{cid}/photo-context").json()
    assert r["enabled"] is True and r["version"] == px.VERSION

    kitchen = r["photos"][ids["kitchen"]]
    assert kitchen["status"] == "match"
    (row,) = kitchen["rows"]
    assert row["label"] == "matches" and row["label_text"] == "Matches"
    assert row["spot"]["part_label"] and row["spot"]["damage_label"]
    quotes = [q["text"] for q in row["quotes"]]
    assert any("kitchen_ceiling_stain.jpg" in t or "kitchen ceiling" in t.lower() for t in quotes)
    assert not any("hallway_floor_boards.jpg" in t for t in quotes)  # a log line about another photo is not this one's
    for q in row["quotes"]:  # every quote points back to its page and lines
        assert q["document_id"] == ids["report"] and q["page"] in (1, 2) and q["refs"]
    assert kitchen["named"] and "kitchen_ceiling_stain.jpg" in kitchen["named"][0]["text"]

    bath = r["photos"][ids["bath"]]
    assert [x["label"] for x in bath["rows"]] == ["photo_only"]  # no text speaks of a cracked wall

    story = r["story"]
    assert any("supply pipe burst" in q["text"] for q in story["quotes"])
    assert all(q["page"] for q in story["quotes"])

    missing = [m["text"] for m in r["unphotographed"]]
    assert any("hallway floor" in t.lower() or "hallway_floor_boards.jpg" in t for t in missing)
    assert not any("Equipment removed" in t for t in missing)
    assert r["counts"]["match"] == 1 and r["counts"]["unphotographed"] == len(r["unphotographed"])


def test_photo_words_stay_on_what_is_visible(client, ctx_claim, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PHOTO_CONTEXT", "on")
    cid, _ = ctx_claim
    login(client, "sam")
    r = client.get(f"/api/claims/{cid}/photo-context").json()
    words = " ".join(f"{x['label_text']} {(x['spot'] or {}).get('damage_label', '')}"
                     for p in r["photos"].values() for x in p["rows"]).lower()
    for w in ("caused", "fraud", "covered", "unsafe", "coverage"):
        assert w not in words


def test_the_job_stores_the_result_with_its_sources_and_an_audit_row(client, ctx_claim, monkeypatch):  # noqa: F811
    monkeypatch.setenv("PHOTO_CONTEXT", "on")
    cid, _ = ctx_claim
    login(client, "sam")
    r = client.get(f"/api/claims/{cid}/photo-context").json()
    assert r["job"] == "queued"  # nothing stored yet
    with SessionLocal() as db:
        job = db.scalars(select(Job).where(Job.claim_id == cid, Job.kind == px.JOB, Job.status == "queued")).one()
        px.context_job(db, job)
        job.status = "done"
        db.commit()
        out = px.current(db, cid)
        assert out is not None and out.content["version"] == px.VERSION and out.source_refs
        assert out.model_metadata["room_sure"] == px.ROOM_SURE and out.model_metadata["version"] == px.VERSION
        assert db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid,
                                                   AuditEvent.action == "photo.context_built")).first() is not None
    again = client.get(f"/api/claims/{cid}/photo-context").json()
    assert again["job"] is None and again["output_id"] == out.id  # up to date: no new job


def test_photos_without_a_documented_room_get_the_room_question(client, ctx_claim, monkeypatch, tmp_path):  # noqa: F811
    """The bath photo has no text giving its room; the kitchen photo is named in the photo log (its room is cited)."""
    monkeypatch.setenv("PHOTO_CONTEXT", "on")
    cid, ids = ctx_claim
    with SessionLocal() as db:
        want = px.wanted_checks(db, cid)
    assert set(want) == {ids["bath"]}
    opts = want[ids["bath"]]["options"]
    assert len(opts) >= 2 and any("itchen" in o for o in opts) and any("allway" in o for o in opts)

    login(client, "sam")
    client.get(f"/api/claims/{cid}/photo-context")
    with SessionLocal() as db:
        job = db.scalars(select(Job).where(Job.claim_id == cid, Job.kind == cc.JOB, Job.status == "queued")).one()
        # the model's answer, stood in: "Hallway" at 0.95
        hall = next(o for o in opts if "allway" in o)
        monkeypatch.setattr(cc, "ask_rooms", lambda data, options, model=None: {
            **{o: 0.0 for o in options}, hall: 0.95, cc.CANT: 0.05})
        monkeypatch.setattr(cc, "image_data", lambda raw: raw)
        f = tmp_path / "bath.jpg"
        f.write_bytes(b"img")
        from app.services import storage
        monkeypatch.setattr(storage, "abs_path", lambda p: f)
        cc.check_job(db, job)
        job.status = "done"
        db.commit()
        assert cc.stored(db, cid)[ids["bath"]]["rooms"][hall] == 0.95
        assert db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid,
                                                   AuditEvent.action == "photo.context_checked")).first() is not None
        assert cc.missing(px.wanted_checks(db, cid), cc.stored(db, cid)) == {}  # nothing left to ask
    r = client.get(f"/api/claims/{cid}/photo-context").json()
    bath = r["photos"][ids["bath"]]
    assert bath["place"] == {"label": hall, "how": "seen", "p": 0.95}
    assert [x["label"] for x in bath["rows"]] == ["photo_only"]  # still no hallway text about a cracked wall
