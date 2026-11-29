"""claims-v2 in the app (28 Nov 2026): the photo-evidence view under PHOTO_CHECK=v5 and the review-queue rule. The
statement rows are written here as the claims job would store them, so no model runs."""
from __future__ import annotations

import pytest

from app.config import settings
from app.db import SessionLocal, new_id
from app.models import AIOutput
from app.services import claims_check as ccs
from app.services.rules import evidence as rules
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc
from tests.test_claims_v2 import SECOND_NO, SUBJ, answers
from tests.test_evidence import _page, _photo, _settle_jobs


class Sink:
    def __init__(self):
        self.found: list[dict] = []

    def add(self, stage, code, title, **kw):
        self.found.append({"stage": stage, "code": code, "title": title, **kw})


def _row(db, cid, doc, rep, quote, verdict, flag=False, review="unreviewed", set_key=None, members=(), photos=(),
         scope="one", assertion="present"):
    c = {"version": ccs.VERSION, "attribute": "statement", "quote": quote, "says": quote, "assertion": assertion,
         "component": "floor", "subject": "the floor", "conditions": [{"damage": ["water_staining"], "kind": "look"}],
         "damage": ["water_staining"], "scope": scope, "checkable": True, "verdict": verdict, "label": verdict,
         "observed": "On the floor: no brown, yellow or dark stains, spots, rings or streaks seen", "why": "test",
         "source": {"kind": "report", "document_id": rep.id, "page": 1}, "box": [0.1, 0.1, 0.5, 0.5],
         "answers": {"photo": answers(), "subject": SUBJ, "second": SECOND_NO}, "result_conditions": [],
         "set_key": set_key, "set_members": list(members), "set_missing": [], "set_photos": list(photos),
         "flag": flag}
    o = AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="adjuster", document_id=doc.id, output_type="photo_claim",
                 key=f"statement:{new_id('K')}", content=c, source_refs=[], confidence=None, model_metadata={},
                 needs_review=flag, review_status=review)
    db.add(o)
    return o


def _run_row(db, cid, doc):
    db.add(AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="adjuster", document_id=doc.id,
                    output_type="claims_check", key="claims", content={"version": ccs.VERSION}, source_refs=[],
                    confidence=None, model_metadata={}, needs_review=False))


@pytest.fixture(scope="module")
def v5claim(client):  # noqa: F811
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-CV2", "insured_name": "Claims Two LLC",
                                           "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "consultant report.pdf")
        db.flush()
        _page(db, rep, 1, ["Water spotting on the car floor (Photo 7).", "The floor tiles are cracked (Photo 7).",
                           "Two stains near the door (Photo 7).", "Photos 8-9 show rust on the door sill."])
        # three different pictures (perceptual hashes far apart, so none is taken for a copy of another)
        p7, p8, p9 = (_photo(db, cid, f"P{n}_photo.jpg", h) for n, h in
                      ((7, "ffffffff00000000"), (8, "0000ffff0000ffff"), (9, "f0f0f0f0f0f0f0f0")))
        db.flush()
        ids = {"p7": p7.id, "p8": p8.id, "p9": p9.id,
               "flag": _row(db, cid, p7, rep, "Water spotting on the car floor", "not_supported", flag=True).id,
               "dismissed": _row(db, cid, p7, rep, "The floor tiles are cracked", "not_supported", flag=True,
                                 review="rejected").id,
               "partly": _row(db, cid, p7, rep, "Two stains near the door", "partly_supported").id}
        for d in (p8, p9):
            _row(db, cid, d, rep, "Photos 8-9 show rust on the door sill", "not_supported", set_key="S-1",
                 members=(p8.id, p9.id), photos=("P8", "P9"), scope="together")
        for d in (p7, p8, p9):
            _run_row(db, cid, d)
        db.commit()
    yield cid, ids
    _settle_jobs(cid)


def test_the_api_shows_claims_v2_statements_with_their_proof(client, v5claim, monkeypatch):  # noqa: F811
    cid, ids = v5claim
    monkeypatch.setattr(settings, "photo_check", "v5")
    login(client, "sam")
    r = client.get(f"/api/claims/{cid}/photo-evidence").json()
    assert r["mode"] == "v5" and r["version"] == ccs.VERSION
    p7 = next(p for p in r["photos"] if p["document_id"] == ids["p7"])
    assert p7["check"] == "full" and p7["stale"] is False
    assert [c["verdict"] for c in p7["claims"]][:2] == ["not_supported", "not_supported"]  # most urgent first
    flag = next(c for c in p7["claims"] if c["output_id"] == ids["flag"])
    assert flag["flag"] is True and flag["needs_review"] is True and flag["proof"][0]["q"] == "Is the floor in view?"
    assert flag["source"]["document_name"] == "consultant report.pdf"
    assert p7["counts"]["not_supported"] == 2 and p7["counts"]["partly_supported"] == 1
    assert r["totals"]["not_checkable"] == 0
    (s,) = r["sets"]
    assert s["verdict"] == "set_not_supported" and sorted(s["members"]) == sorted([ids["p8"], ids["p9"]])


def test_the_queue_gets_photo_differs_only_never_partly_or_a_dismissed_one(v5claim, monkeypatch):
    cid, ids = v5claim
    monkeypatch.setattr(settings, "photo_check", "v5")
    sink = Sink()
    with SessionLocal() as db:
        rules.text_photo(db, cid, sink)
    by_key = {f["key"]: f for f in sink.found}
    assert set(by_key) == {ids["p7"], "set:S-1"}
    one = by_key[ids["p7"]]
    assert one["code"] == "EVD.text_photo" and one["data"]["claims"] == [ids["flag"]]  # not Partly, not rejected
    assert "Water spotting on the car floor" in one["detail"] and "consultant report.pdf, p. 1" in one["detail"]
    assert by_key["set:S-1"]["title"].startswith("Photos 8 and 9:")
    for f in sink.found:  # visual words only: no cause, coverage, safety or blame
        assert not any(w in f["detail"].lower() for w in ("caused", "fraud", "covered", "unsafe", "water damage"))


def test_under_photo_v4_the_queue_ignores_claims_v2_rows(v5claim, monkeypatch):
    cid, _ = v5claim
    monkeypatch.setattr(settings, "photo_check", "v4")
    sink = Sink()
    with SessionLocal() as db:
        rules.text_photo(db, cid, sink)
    assert sink.found == []


def test_the_claims_job_reads_asks_settles_and_stores_then_rests(client, monkeypatch, tmp_path):  # noqa: F811
    """The job end to end with the three model calls stubbed: one reading per text unit (the real code checks run on
    it), the photo questions, the second model on the flag candidate; the verdict and the fingerprint are stored, the
    API shows the photo as checked and not stale, and a second run finds nothing to do."""
    from sqlalchemy import select

    from app.models import Job
    from app.services import storage
    from app.vision import claim_check as cc
    from app.vision import claim_reader as cr
    from tests.test_claims_v2 import _one, answers as ans

    monkeypatch.setattr(settings, "photo_check", "v5")
    monkeypatch.setattr(settings, "photo_pipeline", "v5")
    img = tmp_path / "p7.jpg"
    img.write_bytes(b"stand-in bytes: the stubbed asker never opens them")
    monkeypatch.setattr(storage, "abs_path", lambda p: img)
    calls = {"read": 0, "ask": 0, "second": 0}

    def fake_read(text, *, kind, refs=None, target=None, context="", **kw):
        calls["read"] += 1
        data = (_one("Brown water stains on the ceiling tiles", part="ceiling", subject="the ceiling tiles",
                     words="water stains", about="Photo 7") if "stains" in text
                else {"claims": [], "not_visual": [], "notes": "a date only"})
        return {**cr.settle(text, kind=kind, refs=refs or [], target=target, data=data), "meta": {"model": "fake"}}

    def fake_ask(image, claims, **kw):
        calls["ask"] += 1
        return {"subjects": {c["visual_subject"]: SUBJ for c in claims}, "claims": [ans() for _ in claims],
                "meta": {"model": "fake", "calls": 9, "latency_s": 1.0}}

    def fake_second(image, claims, **kw):
        calls["second"] += 1
        return [SECOND_NO for _ in claims]

    monkeypatch.setattr(cr, "read_unit", fake_read)
    monkeypatch.setattr(cc, "ask_photo", fake_ask)
    monkeypatch.setattr(cc, "ask_second", fake_second)
    login(client, "sam")
    cid = client.post("/api/claims", json={"id": "CLM-CV3", "insured_name": "Claims Three LLC",
                                           "loss_date": "2026-03-05"}).json()["id"]
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        db.flush()
        _page(db, rep, 1, ["Brown water stains on the ceiling tiles (Photo 7).", "The leak began on 3 March (Photo 7)."])
        p7 = _photo(db, cid, "P7_ceiling.jpg", "ffffffff00000000")
        db.flush()
        db.add(AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="adjuster", document_id=p7.id,
                        output_type="image_observation", key="photo", source_refs=[], confidence=None,
                        model_metadata={}, needs_review=False,
                        content={"pipeline": "v5", "group": "context", "observations": [], "withheld": [],
                                 "subject": "office ceiling", "scene": "room",
                                 "quick_look": {"subject": "office ceiling", "scene": "room", "damage_visible": "no"}}))
        job = Job(kind=ccs.JOB, lane="gpu", claim_id=cid, status="running", priority=ccs.PRIORITY, payload={})
        db.add(job)
        db.commit()
        ccs.claims_job(db, job)
        db.commit()
        rows = db.scalars(select(AIOutput).where(AIOutput.claim_id == cid, AIOutput.output_type == "photo_claim",
                                                 AIOutput.review_status != "superseded")).all()
        (row,) = rows  # the date sentence makes no statement a photo could show
        assert row.content["verdict"] == "not_supported" and row.content["flag"] is True and row.needs_review
        assert row.content["quote"] == "Brown water stains on the ceiling tiles" and row.content["version"] == ccs.VERSION
        sec = 1 if cc.TH.get("require_second") else 0  # the second model is asked only while a flag needs it
        assert "1 differ" in job.message and calls == {"read": 2, "ask": 1, "second": sec}
        p7_id = p7.id
    r = client.get(f"/api/claims/{cid}/photo-evidence").json()
    p = next(x for x in r["photos"] if x["document_id"] == p7_id)
    assert p["check"] == "full" and p["stale"] is False and p["claims"][0]["proof"]
    with SessionLocal() as db:
        again = Job(kind=ccs.JOB, lane="gpu", claim_id=cid, status="running", priority=ccs.PRIORITY, payload={})
        db.add(again)
        db.commit()
        ccs.claims_job(db, again)
        db.commit()
        assert again.message.startswith("Every photo is checked") and calls == {"read": 2, "ask": 1, "second": sec}
    _settle_jobs(cid)
