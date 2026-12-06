"""The room checks' go-live (5 Dec 2026, services/rooms/live.py) and photo check A (vision/tasks/room_photo_pair.py):
the notes-only codes, the two-model photo read with its "is it there?" double-check, and ROOM.photo. No model call:
the readers and the probe are stubs."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import OPEN_FINDING, AIOutput, Claim, Finding
from app.services.rooms import checks, live, photo_room
from app.services.rules import run_all
from app.vision import providers
from app.vision.tasks import room_photo as rp
from app.vision.tasks import room_photo_pair as pair
from seed import generate_rooms as gr
from tests.test_api_contract import client  # noqa: F401  (module-scoped app fixture: the database and its users)
from tests.test_room_photo import CAPTIONS, MODEL, SPECS, Stub, _png

SECOND = "gemma4:e4b"


# ---------------------------------------------------------------- the tested prompts, word for word
def test_the_pair_prompts_are_the_tested_ones():
    from app.eval import photo_probe as pp
    from app.eval import photo_round2 as r2
    from app.vision.tasks.photo import box_format

    fmt = box_format(SECOND)
    for order in (1, -1):
        assert pair.look_first_prompt(fmt, order) == pp.look_first_prompt(fmt, order, rug=True)
        assert pair.look_first_schema(order) == pp.look_first_schema(order)
    assert pair.second_sha(SECOND) == pp.rp3_sha(SECOND)
    for s in rp.SURFACES:
        assert pair.there_prompt(s) == r2.exists_prompt(s)
    raw = {"view": "whole_room", "surfaces": {"carpet": {"in_frame": "yes", "any_mark": "yes", "condition": "none"},
                                             "wall": {"in_frame": "partly", "any_mark": "no", "condition": "heavy"},
                                             "ceiling": {"in_frame": "no", "any_mark": "yes", "condition": "light"}}}
    assert pair.norm(raw)["surfaces"] == pp.norm2(raw)["surfaces"] and pair.as_rp1(raw) == pp.as_rp1(raw)
    a, _ = rp.read(_png(), MODEL, call=Stub([SPECS[2]]))
    b, _ = rp.read(_png(), MODEL, call=Stub([SPECS[0]]))
    assert pair.combine(a, b) == pp.combine_reads(a, b)


def test_a_light_grade_counts_only_when_both_models_are_sure():
    s = {"surface": "carpet", "visible": "yes", "condition": "light", "there": {"p": [0.95, 0.91]}}
    assert pair.sure(s, 0.9)
    assert not pair.sure({**s, "there": {"p": [0.95, 0.89]}}, 0.9)  # one model unsure
    assert not pair.sure({**s, "there": {"p": [0.95, None]}}, 0.9)  # one model unanswered
    assert not pair.sure({**s, "visible": "no"}, 0.9)  # not in view: never asked in the test either
    room = {"key": "bedroom", "conflict": False}
    sure = {"view": "part_of_room", "room": room, "surfaces": [s]}
    unsure = {"view": "part_of_room", "room": room, "surfaces": [{**s, "there": {"p": [0.95, 0.5]}}]}
    heavy = {"view": "close_up", "room": room, "surfaces": [{**s, "condition": "moderate", "there": {"p": [0.1, 0.1]}}]}
    assert photo_room.sure_grade([sure], "carpet")[0] == "light"
    assert photo_room.sure_grade([unsure], "carpet") == (None, [])  # an unsure light grade cannot tell
    assert photo_room.sure_grade([sure, heavy], "carpet")[0] == "moderate"  # a heavier grade always holds it back


# ---------------------------------------------------------------- the showcase, read by both models
def _rp3(spec: dict) -> dict:
    """The second model's rp3 answer for a photo spec: the same surfaces, as in-frame / any-mark / condition."""
    out = {}
    for s in rp.SURFACES:
        x = spec["surfaces"].get(s)
        if not x or x["visible"] == "no":
            out[s] = {"in_frame": "no", "any_mark": "no", "condition": "cannot_tell"}
        else:
            out[s] = {"in_frame": x["visible"], "any_mark": "no" if x["condition"] == "none" else "yes",
                      "condition": x["condition"]}
    return {"walls_in_view": "1", "view": spec["view"], "whole_ceiling_in_frame": "no", "whole_floor_in_frame": "no",
            "items": {k: spec["items"].get(k, []) for k in rp.ITEMS}, "surfaces": out}


class Models:
    """providers.chat_json for both models: the reader answers rp-1 from its spec, the second model rp3; each photo's
    specs in the order the job reads them (the reader's chunk first, then the second model's)."""

    def __init__(self, specs):
        self.specs, self.calls = specs, {MODEL: 0, SECOND: 0}

    def __call__(self, *, model, system, prompt, schema, images, task, num_predict=None, timeout=None):
        spec = self.specs[self.calls[model] // 2]
        self.calls[model] += 1
        if model == SECOND:
            assert "in_frame" in prompt and "rug" in prompt  # rp3, with its rug line
            return _rp3(spec), {"latency_s": 2.0, "server": "ollama"}
        mirrored = list(schema["properties"]["items"]["properties"])[0] != list(rp.ITEMS)[0]
        from tests.test_room_photo import _answer

        return _answer(spec, mirrored), {"latency_s": 1.0, "server": "ollama"}


def _probe(p_yes: float):
    asked = []

    def probe(*, model, prompt, options, images, system, task):
        asked.append((model, prompt))
        return {"answer": "yes", "p": {"yes": p_yes, "no": 1 - p_yes}}, {"latency_s": 0.5}
    probe.asked = asked
    return probe


def _on(mp):
    mp.setattr(settings, "rooms", True)
    mp.setattr(settings, "room_photo", "on")
    mp.setattr(settings, "model_room_photo", MODEL)
    mp.setattr(settings, "model_room_photo_second", SECOND)
    mp.setattr(settings, "room_photo_there", 0.9)
    mp.setattr(settings, "rooms_notes_only", frozenset({"ROOM.scope", "ROOM.overlap"}))


@pytest.fixture(scope="module")
def paired(client, tmp_path_factory):  # noqa: F811
    out = tmp_path_factory.mktemp("rooms_live")
    with pytest.MonkeyPatch.context() as mp:
        _on(mp)
        with SessionLocal() as db:
            for cid in gr.CLAIMS:
                gr.seed(db, cid, out)
                db.commit()
            order = [p["source"]["caption"].split(": ", 1)[-1]
                     for p in photo_room.photo_list(db, photo_room._ledger(db, db.get(Claim, gr.SHOWCASE)))]
            models = Models([SPECS[CAPTIONS.index(c)] for c in order])
            mp.setattr(providers, "chat_json", models)
            probe = _probe(0.97)
            got = photo_room.read_missing(db, gr.SHOWCASE, MODEL, probe=probe)
            again = photo_room.read_missing(db, gr.SHOWCASE, MODEL, probe=_probe(0.97))
            for cid in gr.CLAIMS:
                run_all(db, cid)
            db.commit()
            flags = {cid: sorted(f.code for f in db.scalars(select(Finding).where(  # open: another module's run may
                Finding.claim_id == cid, Finding.code.like("ROOM.%"), Finding.status.in_(OPEN_FINDING))))  # have closed some
                for cid in gr.CLAIMS}
            l10 = db.scalars(select(Finding).where(Finding.claim_id == gr.SHOWCASE, Finding.code == "EST.L10")).all()
            from app.api import rooms as api_rooms

            view = api_rooms.view(db, db.get(Claim, gr.SHOWCASE))
            ledger = {c.check_id: c for c in _ledger(db, gr.SHOWCASE)}
        yield {"models": models, "probe": probe, "got": got, "again": again, "flags": flags, "l10": l10,
               "view": view, "ledger": ledger, "mp": mp}
        # leave the shared test database as the showcase seed files it (test_rooms_showcase reads it after us): the
        # checks as scored, every code a flag, no photo check A, so ROOM.scope stands and ROOM.photo is gone
        mp.setattr(settings, "rooms_notes_only", frozenset())
        mp.setattr(settings, "room_photo", "off")
        mp.setattr(settings, "model_room_photo_second", "")
        with SessionLocal() as db:
            for f in db.scalars(select(Finding).where(Finding.claim_id.in_(list(gr.CLAIMS)), Finding.code == "ROOM.photo")):
                db.delete(f)
            for o in db.scalars(select(AIOutput).where(AIOutput.claim_id.in_(list(gr.CLAIMS)),
                                                       AIOutput.output_type == "room_photo")):
                if (o.content or {}).get("version") == pair.VERSION:
                    db.delete(o)
            db.flush()
            for cid in gr.CLAIMS:
                run_all(db, cid)
            db.commit()


def _ledger(db, cid):
    from app.models import RuleCheck

    return db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid, RuleCheck.check_id.like("ROOM.%"))).all()


def test_each_photo_is_read_by_both_models_once(paired):
    assert paired["got"] == (5, 5) and paired["again"] == (0, 0)
    assert paired["models"].calls == {MODEL: 10, SECOND: 10}  # two reads each, both models
    asked = paired["probe"].asked
    assert {m for m, _ in asked} == {MODEL, SECOND} and len(asked) == 5 * 2 * len(rp.SURFACES)
    with SessionLocal() as db:
        rows = db.scalars(select(AIOutput).where(AIOutput.claim_id == gr.SHOWCASE, AIOutput.output_type == "room_photo",
                                                 AIOutput.review_status != "superseded")).all()
    assert len(rows) == 5 and {o.content["version"] for o in rows} == {pair.VERSION}
    assert {o.content["model"]["name"] for o in rows} == {pair.pair_name(MODEL, SECOND)}
    carpet = next(o for o in rows if o.content["source"]["caption"].endswith("carpet, light staining"))
    s = next(x for x in carpet.content["surfaces"] if x["surface"] == "carpet")
    assert (s["condition"], s["there"]["sure"], s["there"]["p"]) == ("light", True, [0.97, 0.97])
    assert s["boxes"]  # the reader's box is kept for the evidence
    assert set(carpet.content["reads"]) == {"reader", "second"}


def test_the_carpet_is_a_photo_flag_and_the_word_scope_a_note(paired):
    assert paired["flags"][gr.SHOWCASE] == ["ROOM.count", "ROOM.paint", "ROOM.photo"]
    assert paired["flags"][gr.TWIN] == ["ROOM.count", "ROOM.paint"]  # no photos; scope is a note
    cards = {c["name"].label: c for c in paired["view"]["rooms"]}
    bed = cards["Bedroom 2"]
    (flag,) = [f for f in bed["flags"] if f["code"] == live.PHOTO]
    assert flag["item"] == "carpet" and flag["data"]["verdict_label"] == live.VERDICT_LABEL
    assert flag["data"]["disc"] == "photo_text" and flag["data"]["not_savings"] is True
    assert flag["data"]["values"]["photo_grade"] == "light" and flag["amount"]
    assert "light marks at most" in flag["title"] and "cleaning" in flag["data"]["check"]
    for word in ("fraud", "cause", "covered", "coverage", "safe"):
        assert word not in (flag["title"] + flag["detail"]).lower(), word  # visible damage only
    assert any(r["document_id"] == flag["data"]["photos"][0]["document_id"] for r in flag["refs"])
    assert any("not a flag" in n for n in bed["notes"])  # the word path's scope verdict, as a note
    carpet = next(x for x in bed["cells"] if x["item"] == "carpet")
    assert {ch["code"] for ch in carpet["checks"]} >= {"ROOM.scope", live.PHOTO}
    # the carpet prompt (EST.L10) would step back for a replaced carpet the photo flag stands on; this carpet is
    # installed new ("Carpet - install"), which EST.L10 does not raise, so there is nothing to fold
    assert flag["finding_id"] and paired["l10"] == [] and flag["data"]["supersedes"] == []


def test_the_ledger_says_notes_only_and_photo(paired):
    led = paired["ledger"]
    assert led["ROOM.scope"].outcome == "na" and "Notes only" in led["ROOM.scope"].reason
    assert led["ROOM.overlap"].outcome == "na"
    (row,) = [c for k, c in led.items() if k.startswith("ROOM.photo[")]  # a raised flag is its own ledger row
    assert row.outcome == "flag" and "ROOM.photo" not in led


def test_notes_only_lines_are_not_covered(paired):
    with SessionLocal() as db:
        twin = checks.for_claim(db, db.get(Claim, gr.TWIN))  # Category 3: the scope verdict is held, no note
        assert twin["covered"]["scope"] == set()
        res = checks.for_claim(db, db.get(Claim, gr.SHOWCASE))
        assert [x["code"] for x in res["live"]["notes_only"]] == ["ROOM.scope"]
        assert not any(f["code"] in settings.rooms_notes_only for f in res["findings"])
        photo_lines = {l["output_id"] for f in res["findings"] if f["code"] == live.PHOTO for l in f["data"]["lines"]}
        assert photo_lines and res["covered"]["scope"] == photo_lines  # only the lines the photo flag stands on


def test_an_unsure_double_check_raises_no_photo_flag(paired):
    with SessionLocal() as db:
        claim = db.get(Claim, gr.SHOWCASE)
        for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == gr.SHOWCASE, AIOutput.output_type == "room_photo")):
            if (o.content or {}).get("version") != pair.VERSION:
                continue  # another module's single-reader reads
            c = dict(o.content)
            c["surfaces"] = [{**s, "there": {**s["there"], "p": [0.97, 0.6]}} for s in c["surfaces"]]
            o.content = c
        db.flush()
        res = checks.for_claim(db, claim)
        assert not [f for f in res["findings"] if f["code"] == live.PHOTO]
        bed = next(c for c in res["rooms"] if c["name"].label == "Bedroom 2")
        cell = next(x for x in bed["cells"] if x["item"] == "carpet")
        assert any(ch["code"] == live.PHOTO and ch["verdict"] == "cannot_tell" for ch in cell["checks"])
        db.rollback()


def test_shadow_and_a_single_reader_raise_no_photo_flag(paired):
    with SessionLocal() as db, pytest.MonkeyPatch.context() as mp:
        _on(mp)
        mp.setattr(settings, "room_photo", "shadow")
        assert not photo_room.paired()
        res = checks.for_claim(db, db.get(Claim, gr.SHOWCASE))
        assert not [f for f in res["findings"] if f["code"] == live.PHOTO]
        mp.setattr(settings, "room_photo", "on")
        mp.setattr(settings, "model_room_photo_second", "")
        assert not photo_room.paired()
        assert photo_room.identity(MODEL) == (rp.VERSION, MODEL, rp.prompt_sha(MODEL))


# ---------------------------------------------------------------- the job never holds the database through a model call
def test_no_write_lock_is_held_through_a_model_call(client, tmp_path_factory, monkeypatch):  # noqa: F811
    """5 Dec live: a copy took its twin's answer, then the twin's "also_in" update was flushed by the next query and
    held SQLite's write lock through the next chunk's model calls, so every checkpoint write waited 30 s and failed
    (about 6 minutes lost a photo). The model calls must find the database free."""
    import sqlite3

    monkeypatch.setattr(settings, "rooms", True)
    monkeypatch.setattr(settings, "room_photo", "shadow")
    monkeypatch.setattr(settings, "model_room_photo", "lock-test-model")  # its own identity: every photo is read
    monkeypatch.setattr(settings, "model_room_photo_second", "")
    monkeypatch.setattr(photo_room, "CHUNK", 2)
    monkeypatch.setattr(providers, "release", lambda *a, **k: None)
    path = settings.db_url.split("sqlite:///", 1)[1]
    with SessionLocal() as db:
        gr.seed(db, gr.SHOWCASE, tmp_path_factory.mktemp("rooms_lock"))
        db.commit()
        before = {o.id: o.review_status for o in db.scalars(select(AIOutput).where(
            AIOutput.claim_id == gr.SHOWCASE, AIOutput.output_type == "room_photo"))}
        ids = [p["document_id"] for p in photo_room.photo_list(db, photo_room._ledger(db, db.get(Claim, gr.SHOWCASE)))]
    assert len(ids) == 5
    answer = rp.read(_png(), MODEL, call=Stub([SPECS[0]]))
    locked: list = []

    def batch(ps, model, *, call=None, probe=None):
        try:  # what a checkpoint write from another connection meets
            con = sqlite3.connect(path, timeout=0.2)
            con.execute("BEGIN IMMEDIATE")
            con.rollback()
            con.close()
        except sqlite3.OperationalError:
            locked.append([p["document_id"] for p in ps])
        return [(dict(answer[0]), dict(answer[1])) for _ in ps]

    def copy_of(p, done):  # the third photo is a copy of the first
        return next((q for q in done if q["document_id"] == ids[0]), None) if p["document_id"] == ids[2] else None

    monkeypatch.setattr(photo_room, "_read_batch", batch)
    monkeypatch.setattr(photo_room, "_copy_of", copy_of)
    try:
        with SessionLocal() as db:
            got = photo_room.read_missing(db, gr.SHOWCASE, "lock-test-model")
        assert got == (4, 5)  # four model reads, five rows (one copy)
        assert locked == []
    finally:  # leave the showcase's reads as they were
        with SessionLocal() as db:
            for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == gr.SHOWCASE,
                                                       AIOutput.output_type == "room_photo")):
                if o.id not in before:
                    db.delete(o)
                elif o.review_status != before[o.id]:
                    o.review_status = before[o.id]
            db.commit()
