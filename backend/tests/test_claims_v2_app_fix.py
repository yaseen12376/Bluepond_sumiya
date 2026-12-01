"""claims-v2 in the app, review fixes (29 Nov 2026): one test per finding, each from its failure scenario. The temp test
database (tests/conftest.py) and the three model calls stubbed (reader, photo questions, second model): no model runs.

- app[0] a reviewer's decision is carried to an identical re-check (audit row), and asked again when the verdict changes;
- app[1] a damage row that lists several photos is one unit, read once, its photos a set;
- app[2] a picture whose checked copy reused another copy's reading is checked; a photo read before photo-v5 gets its
  photo-v5 reading queued, and the job does not say every photo is checked; when a larger copy becomes the copy
  checked, the old copy's check is superseded (one live check per picture), its reviews carry, and the other photos
  of its sets are checked again (their rows name the same members); through the job runner, a photo-v5 reading that
  always fails is tried MAX_ATTEMPTS times, the photo is marked failed and never queued again (no GPU loop), and one
  that fails once is read on its retry and checked; a photo whose reading failed is named in the photo evidence with
  a plain reason and in the run's message, until a later reading succeeds; a person's decision on the older reading
  holds the automatic photo-v5 reading until someone checks the photo, and a photo with a job pending (a re-process)
  gets no second reading;
- app[3] a photo number resolves the way the index linked the text, not claim-wide;
- app[4] dismissing the box a verdict rests on makes the photo due again (and queues the run), also when the box is
  dismissed on the copy checked whose reading is reused from another copy;
- app[5] a stored reading is settled again from its raw answers; one today's code cannot settle is read again;
- app[6] a reading is never shared across claims, a new reader model reads again, and the metadata names the models
  that actually answered;
- the second model is asked on a flag candidate whenever require_second, abs_require_second or collect_second wants it;
- set_findings hands each photo's condition results to settle_set (per_cond);
- app[7] Descriptions: a set member's own "not_supported" is no flag, and "Not an issue" takes a flag off the card."""
from __future__ import annotations

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal, new_id
from app.models import AIOutput, AuditEvent, Job
from app.services import claims_check as ccs
from app.services import evidence as ev
from app.services import storage
from app.services.rules import evidence as rules
from app.vision import claim_check as cc
from app.vision import claim_reader as cr
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc
from tests.test_build2 import _row as _table_row
from tests.test_claims_v2 import SECOND_NO, SUBJ, _one, answers
from tests.test_claims_v2_api import Sink
from tests.test_evidence import _page, _photo, _settle_jobs

SHOW = {"v3": (0.97, 0.93), "st": (0.9, 0.8), "nd": (0.05, 0.05), "v3c": 0.9}  # the questions see the damage
UNSURE = {"v3": (0.5, 0.5), "st": (0.3, 0.3), "nd": (0.3, 0.3), "v3c": 0.5}
V5_CLEAN = {"pipeline": "v5", "group": "context", "observations": [], "withheld": [], "subject": "office ceiling",
            "scene": "room", "quick_look": {"subject": "office ceiling", "scene": "room", "damage_visible": "no"}}
STAINS = "Brown water stains on the ceiling tiles"


def _stains(**kw):
    return _one(STAINS, part="ceiling", subject="the ceiling tiles", words="water stains", about="Photo 7", **kw)


class Models:
    """The model calls, stubbed. `readings`: a piece of a unit's text -> the reader's JSON answer (read_unit's result
    keeps it as `raw`, as the reader's contract says); `seen`: a photo's file -> the answers' shape (default: the part in
    clear view and no damage seen). Each photo's file holds its own name, so the asker knows which photo it is asked."""

    def __init__(self, monkeypatch, tmp_path):
        self.tmp = tmp_path
        self.calls = {"read": 0, "ask": 0, "second": 0}
        self.readings: dict[str, dict] = {}
        self.seen: dict[str, dict] = {}
        monkeypatch.setattr(settings, "photo_check", "v5")
        monkeypatch.setattr(settings, "photo_pipeline", "v5")
        monkeypatch.setattr(storage, "abs_path", self.path)
        monkeypatch.setattr(cr, "read_unit", self.read)
        monkeypatch.setattr(cc, "ask_photo", self.ask)
        monkeypatch.setattr(cc, "ask_second", self.second)

    def path(self, p):
        f = self.tmp / str(p)
        if not f.exists():
            f.write_bytes(str(p).encode())
        return f

    def read(self, text, *, kind, refs=None, target=None, context="", **kw):
        self.calls["read"] += 1
        data = next((d for k, d in self.readings.items() if k in text), {"claims": [], "not_visual": [], "notes": ""})
        out = cr.settle(text, kind=kind, refs=refs or [], target=target, data=data)
        return {**out, "raw": {"first": data, "repair": None}, "meta": {"model": cr.default_model()}}

    def ask(self, image, claims, **kw):
        self.calls["ask"] += 1
        one = answers(**self.seen.get(image.decode(), {}))
        return {"subjects": {c["visual_subject"]: dict(SUBJ) for c in claims},
                "claims": [{"conds": [one["conds"][0] for _ in c.get("conditions") or []], "c0": one["c0"]}
                           for c in claims],
                "meta": {"model": "fake-vl", "calls": 9, "latency_s": 1.0}}

    def second(self, image, claims, **kw):
        self.calls["second"] += 1
        return [{"model": "fake-second", "v1": SECOND_NO["v1"],
                 "conds": [SECOND_NO["conds"][0] for _ in c.get("conditions") or []]} for c in claims]


def _claim(client, cid):  # noqa: F811
    login(client, "sam")
    r = client.post("/api/claims", json={"id": cid, "insured_name": f"{cid} LLC", "loss_date": "2026-03-05"})
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _pic(db, cid, name, phash, **kw):
    d = _photo(db, cid, name, phash, **kw)
    d.storage_path = name  # the stubbed asker tells the photos apart by their file
    return d


def _obs(db, cid, doc, content=None, **extra):
    o = AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="adjuster", document_id=doc.id,
                 output_type="image_observation", key="photo", source_refs=[], confidence=None, model_metadata={},
                 needs_review=False, content={**(content or V5_CLEAN), **extra})
    db.add(o)
    return o


def _report_with_photo7(db, cid, sentence=f"{STAINS} (Photo 7).", photo="P7_ceiling.jpg"):
    rep = _doc(db, cid, "adjuster_report", "report.pdf")
    db.flush()
    _page(db, rep, 1, [sentence])
    p7 = _pic(db, cid, photo, "ffffffff00000000")
    db.flush()
    return rep, p7


def _run(cid) -> str:
    with SessionLocal() as db:
        job = Job(kind=ccs.JOB, lane="gpu", claim_id=cid, status="running", priority=ccs.PRIORITY, payload={})
        db.add(job)
        db.commit()
        ccs.claims_job(db, job)
        job.status = "done"
        db.commit()
        return job.message


def _live(cid, output_type="photo_claim", doc_id=None) -> list[dict]:
    with SessionLocal() as db:
        q = select(AIOutput).where(AIOutput.claim_id == cid, AIOutput.output_type == output_type,
                                   AIOutput.review_status != "superseded")
        if doc_id:
            q = q.where(AIOutput.document_id == doc_id)
        return [{"id": o.id, "document_id": o.document_id, "content": o.content, "review_status": o.review_status,
                 "needs_review": o.needs_review, "reviewer_metadata": o.reviewer_metadata,
                 "model_metadata": o.model_metadata, "flag": (o.content or {}).get("flag"), "key": o.key,
                 "claim_id": o.claim_id} for o in db.scalars(q.order_by(AIOutput.created_at))]


def _photo_view(client, cid, doc_id):  # noqa: F811
    r = client.get(f"/api/claims/{cid}/photo-evidence").json()
    return next(p for p in r["photos"] if p["document_id"] == doc_id), r


def _findings(cid) -> list[dict]:
    with SessionLocal() as db:
        sink = Sink()
        rules.text_photo(db, cid, sink)
        return sink.found


# ---------------------------------------------------------------- app[0]
def test_a_reviewers_not_an_issue_is_carried_to_an_identical_recheck_and_asked_again_when_it_changes(
        client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    cid = _claim(client, "CLM-FX0")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        obs = _obs(db, cid, p7)
        db.commit()
        p7_id, obs_id = p7.id, obs.id
    assert "1 differ" in _run(cid)
    (flag,) = _live(cid)
    assert flag["flag"] and flag["needs_review"] and flag["review_status"] == "unreviewed"
    login(client, "sam")
    r = client.post(f"/api/outputs/{flag['id']}/review", json={"action": "reject", "reason": "the text was read wrongly"})
    assert r.status_code == 200 and _findings(cid) == []
    # the reviewer then confirms the photo's own reading: the photo is checked again
    assert client.post(f"/api/outputs/{obs_id}/review", json={"action": "accept"}).status_code == 200
    assert _photo_view(client, cid, p7_id)[0]["stale"] is True
    assert "1 differ" in _run(cid)
    (new,) = _live(cid)
    assert new["id"] != flag["id"] and new["flag"] and new["content"]["verdict"] == "not_supported"
    assert new["review_status"] == "rejected"  # the person's decision stands on the identical re-check
    assert new["reviewer_metadata"]["carried_from"] == flag["id"] and new["reviewer_metadata"]["action"] == "reject"
    with SessionLocal() as db:
        old = db.get(AIOutput, flag["id"])
        assert old.review_status == "superseded" and old.reviewer_metadata["action"] == "reject"  # never edited
        (carry,) = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid,
                                                       AuditEvent.action == "ai_output.review_carried")).all()
        assert carry.entity_id == new["id"] and carry.before == {"from": flag["id"], "review_status": "rejected"}
    assert _findings(cid) == []  # the finding does not come back
    p, _ = _photo_view(client, cid, p7_id)
    shown = next(c for c in p["claims"] if c["output_id"] == new["id"])
    assert shown["review_status"] == "rejected" and shown["needs_review"] is False
    # the photo is read again and now shows the stains: a changed verdict is not carried; an audit row says so
    m.seen["P7_ceiling.jpg"] = SHOW
    with SessionLocal() as db:
        from app.services import pipeline as pl

        pl._supersede(db, p7_id, ("image_observation",))
        _obs(db, cid, db.get(type(p7), p7_id))
        db.commit()
    _run(cid)
    (now,) = _live(cid)
    assert now["content"]["verdict"] == "supported" and now["review_status"] == "unreviewed"
    assert not (now["reviewer_metadata"] or {}).get("carried_from")
    with SessionLocal() as db:
        (drop,) = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid,
                                                      AuditEvent.action == "ai_output.review_not_carried")).all()
        assert drop.entity_id == new["id"] and drop.before["review_status"] == "rejected"
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[1]
def test_a_damage_row_that_lists_several_photos_is_read_once_and_its_photos_are_a_set(client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    m.readings["water staining on the ceiling"] = _one("water staining on the ceiling", part="ceiling",
                                                       subject="the ceiling", words="water staining")
    m.seen["P3_ceiling.jpg"] = SHOW  # photo 3 shows the stain; photo 4, a wider shot, does not
    cid = _claim(client, "CLM-FX1")
    with SessionLocal() as db:
        ad = _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        _table_row(db, ad, "adjuster", "damage_items", 1, {"id": "DMG-01", "component": "ceiling",
                                                           "damage_type": "water staining", "severity": "",
                                                           "photo_refs": "P3, P4"})
        p3 = _pic(db, cid, "P3_ceiling.jpg", "ffffffff00000000")
        p4 = _pic(db, cid, "P4_ceiling_wide.jpg", "0000ffff0000ffff")
        db.flush()
        _obs(db, cid, p3)
        _obs(db, cid, p4)
        db.commit()
        ids = {"p3": p3.id, "p4": p4.id}
        units = {g.primary.id: ccs.units_of(g)[0] for g in ev.index(db, cid).groups}
    (u3,), (u4,) = units[ids["p3"]], units[ids["p4"]]
    assert u3["t"].keys == ["P3", "P4"]  # the row carries its photo column's keys
    assert u3["refs"] == u4["refs"] == ["P3", "P4"] and u3["target"] is None and u4["target"] is None
    assert u3["hash"] == u4["hash"] and u3["here"] == ["P3"] and u4["here"] == ["P4"]
    _run(cid)
    assert m.calls["read"] == 1  # one reading for the row, not one per photo
    rows = _live(cid)
    assert {r["document_id"] for r in rows} == set(ids.values())
    assert not any(r["flag"] or r["needs_review"] for r in rows)  # photo 4 alone is no "Photo differs"
    with SessionLocal() as db:
        (s,) = ccs.set_findings(db, cid)
    assert sorted(s["members"]) == sorted(ids.values()) and s["scope"] == "together"
    assert s["verdict"] == "set_supported"  # one photo that shows it is enough
    assert _findings(cid) == []
    _settle_jobs(cid)


def test_a_damage_row_with_one_photo_is_still_a_one_photo_unit(client, monkeypatch, tmp_path):  # noqa: F811
    Models(monkeypatch, tmp_path)
    cid = _claim(client, "CLM-FX1B")
    with SessionLocal() as db:
        ad = _doc(db, cid, "adjuster_report", "adjuster.pdf")
        db.flush()
        _table_row(db, ad, "adjuster", "damage_items", 1, {"id": "DMG-02", "component": "wall",
                                                           "damage_type": "cracking", "photo_refs": "P5"})
        _pic(db, cid, "P5_wall.jpg", "ffffffff00000000")
        db.flush()
        (g,) = ev.index(db, cid).groups
        (u,), _ = ccs.units_of(g)
    assert u["refs"] == ["P5"] and u["target"] == "P5" and u["here"] == ["P5"]
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[2]
def test_a_picture_whose_checked_copy_reused_another_copys_reading_is_checked(client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    cid = _claim(client, "CLM-FX2")
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        db.flush()
        _page(db, rep, 1, [f"{STAINS} (Photo 7)."])
        first = _pic(db, cid, "P7_figure.jpg", "ffffffff00000000", size=500)  # read first by photo-v5
        db.flush()
        big = _pic(db, cid, "P7_original.jpg", "ffffffff00000000", size=5000)  # the same picture, larger, read second
        db.flush()
        o1 = _obs(db, cid, first)
        db.flush()
        _obs(db, cid, big, copy_of=first.id)  # photos.photo_job: copy_source -> photo_v5.reuse(copy_of=first.id)
        db.commit()
        (g,) = ev.index(db, cid).groups
        assert g.primary.id == big.id  # the largest file is the copy checked
        first_id, big_id, o1_id = first.id, big.id, o1.id
    msg = _run(cid)
    assert msg.startswith("1 photo(s) checked") and m.calls["ask"] == 1
    (row,) = _live(cid)
    assert row["document_id"] == big_id and row["content"]["observation_id"] == o1_id  # the first copy's reading
    p, _ = _photo_view(client, cid, big_id)
    assert p["check"] == "full" and p["stale"] is False and len(p["claims"]) == 1
    # a box a reviewer dismisses on that first copy's reading (where a reviewer looks) counts for the picture
    with SessionLocal() as db:
        (last,) = db.scalars(select(AIOutput).where(AIOutput.document_id == big_id,
                                                    AIOutput.output_type == "claims_check",
                                                    AIOutput.review_status != "superseded")).all()
        assert last.content["observation_document"] == first_id
    assert _run(cid).startswith("Every photo is checked")
    _settle_jobs(cid)


def test_a_described_photo_read_before_photo_v5_gets_its_photo_v5_reading_queued(client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    cid = _claim(client, "CLM-FX2B")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        _obs(db, cid, p7, {"observations": [], "check": None, "subject": "ceiling", "summary": "read by photo-v3"})
        db.commit()
        pid = p7.id
    msg = _run(cid)
    assert not msg.startswith("Every photo is checked") and "wait for their photo reading" in msg

    def queued():
        with SessionLocal() as db:
            return db.scalars(select(Job).where(Job.claim_id == cid, Job.kind == "photo", Job.document_id == pid,
                                                Job.status == "queued")).all()

    assert len(queued()) == 1
    p, _ = _photo_view(client, cid, pid)
    assert p["check"] == "waiting" and p["job"] == "queued"
    _run(cid)
    assert len(queued()) == 1  # queued once, not again while it waits
    assert m.calls == {"read": 0, "ask": 0, "second": 0}
    _settle_jobs(cid)


def test_when_a_larger_copy_becomes_the_copy_checked_the_old_copys_check_is_superseded_and_its_review_carried(
        client, monkeypatch, tmp_path):  # noqa: F811
    """Repair (29 Nov check of app[2]): the report's figure is checked while it is the picture's only copy; the larger
    original filed later (its reading reused from the figure's) becomes the copy checked. The figure's rows are
    superseded by the original's check (one live check per picture, so never two findings for one statement), and the
    reviewer's "Not an issue" on the figure's flag carries to the identical re-check."""
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    cid = _claim(client, "CLM-FX2C")
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        db.flush()
        _page(db, rep, 1, [f"{STAINS} (Photo 7)."])
        fig = _pic(db, cid, "P7_figure.jpg", "ffffffff00000000", size=500)
        db.flush()
        _obs(db, cid, fig)
        db.commit()
        fig_id = fig.id
    assert "1 differ" in _run(cid)
    (flag,) = _live(cid)
    assert flag["document_id"] == fig_id and flag["flag"]
    login(client, "sam")
    r = client.post(f"/api/outputs/{flag['id']}/review", json={"action": "reject", "reason": "the text was misread"})
    assert r.status_code == 200
    with SessionLocal() as db:
        big = _pic(db, cid, "P7_original.jpg", "ffffffff00000000", size=5000)
        db.flush()
        _obs(db, cid, big, copy_of=fig_id)  # photos.photo_job: copy_source -> photo_v5.reuse(copy_of=the figure)
        db.commit()
        big_id = big.id
    assert _run(cid).startswith("1 photo(s) checked")
    (now,) = _live(cid)  # the picture's one live check, on the copy checked
    assert now["document_id"] == big_id and now["flag"] and now["content"]["verdict"] == "not_supported"
    assert now["review_status"] == "rejected" and now["reviewer_metadata"]["carried_from"] == flag["id"]
    with SessionLocal() as db:
        assert db.get(AIOutput, flag["id"]).review_status == "superseded"  # superseded, never edited
        runs = db.scalars(select(AIOutput).where(AIOutput.document_id == fig_id,
                                                 AIOutput.output_type == "claims_check")).all()
        assert [o.review_status for o in runs] == ["superseded"]
    assert _findings(cid) == []  # not a second "Photo P7" finding from the figure's old row
    _settle_jobs(cid)


def test_when_a_set_members_picture_moves_to_a_larger_copy_the_sets_other_photos_are_checked_again(
        client, monkeypatch, tmp_path):  # noqa: F811
    """Repair (29 Nov check of app[2]): "Photos 3-4 show ..." is checked while photo 3 is only the report's figure; the
    larger original photo 3 filed later becomes the copy checked and the figure's rows are superseded. The photos each
    unit's numbers resolve to are part of what a check rests on, so photo 4 is checked again in the same run: every
    row of the set names the same members, and the set keeps its verdict (never "Waiting for every photo")."""
    m = Models(monkeypatch, tmp_path)
    m.readings["show brown stains on the ceiling"] = _one("show brown stains on the ceiling", part="ceiling",
                                                          subject="the ceiling", words="brown stains",
                                                          about="Photos 3-4", scope="together")
    cid = _claim(client, "CLM-FX2D")
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        db.flush()
        _page(db, rep, 1, ["Photos 3-4 show brown stains on the ceiling."])
        f3 = _pic(db, cid, "P3_figure.jpg", "ffffffff00000000", size=500)
        p4 = _pic(db, cid, "P4.jpg", "0000ffff0000ffff", size=3000)
        db.flush()
        _obs(db, cid, f3)
        _obs(db, cid, p4)
        db.commit()
        f3_id, p4_id = f3.id, p4.id
    assert _run(cid).startswith("2 photo(s) checked")
    with SessionLocal() as db:
        o3 = _pic(db, cid, "P3_original.jpg", "ffffffff00000000", size=5000)
        db.flush()
        _obs(db, cid, o3, copy_of=f3_id)
        db.commit()
        o3_id = o3.id
    assert _run(cid).startswith("2 photo(s) checked")  # the original, and photo 4 with it
    rows = _live(cid)
    assert sorted(r["document_id"] for r in rows) == sorted([o3_id, p4_id])
    assert all(sorted(r["content"]["set_members"]) == sorted([o3_id, p4_id]) for r in rows)
    with SessionLocal() as db:
        (s,) = ccs.set_findings(db, cid)
    assert s["pending"] == [] and s["verdict"] == "set_not_supported"
    (f,) = _findings(cid)
    assert f["title"] == "Photos 3 and 4: the photos differ from a statement about them"
    assert _run(cid).startswith("Every photo is checked")
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[2] leftover: a photo-v5 reading that fails
PHOTO_V3 = {"observations": [], "check": None, "subject": "ceiling", "summary": "read by photo-v3"}


class PhotoRead:
    """photo-v5's read of a photo (photos.photo_job -> photo_v5.analyze_photo_v5), stubbed: it raises on the first
    `fails` calls (-1: on every call), as when the photo model cannot be loaded, then gives a clean reading."""

    def __init__(self, monkeypatch, fails: int):
        from app.vision.tasks import photo_v5

        self.fails, self.calls = fails, 0
        monkeypatch.setattr(photo_v5, "analyze_photo_v5", self)

    def __call__(self, image, context=None, printed=None, **kw):
        self.calls += 1
        if self.fails:
            if self.fails > 0:
                self.fails -= 1
            raise RuntimeError("the photo model could not be loaded (stand-in)")
        return {**V5_CLEAN, "verdict": "No damage visible.", "agreement": "", "severity": None, "caption_match": "none",
                "caption_mismatch": False, "guardrail_flags": [], "checks": [], "copy_of": None, "review": False,
                "meta": {"model": "fake-photo", "calls": [], "latency_s": 0.0}}


def _drive(cid: str, limit: int = 20) -> list[tuple[str, str]]:
    """The claim's queued jobs, run one at a time by a job runner (jobs.Runner._run: its retries, MAX_ATTEMPTS and the
    photo:failed handler) with the retry backoff skipped, until none is left: (kind, status) after each run. Only this
    claim's jobs: never another test's."""
    from app.services import jobs

    runner = jobs.Runner()  # its own runner: the app's runner state is left alone
    runs = []
    for _ in range(limit):
        with SessionLocal() as db:
            job = db.scalars(select(Job).where(Job.claim_id == cid, Job.status == "queued")
                             .order_by(Job.priority, Job.id)).first()
            if job is None:
                return runs
            job.status, job.attempts, job.run_after = "running", (job.attempts or 0) + 1, None  # as Runner._next claims
            db.commit()
            runner._run(db, job, job.lane)
            runs.append((job.kind, db.get(Job, job.id).status))
    raise AssertionError(f"the claim's jobs still run after {limit} runs: {runs[-6:]}")


def _photo_v3_read_photo7(client, cid):  # noqa: F811
    """Photo 7, described by a report sentence and read before photo-v5, and the claim's check queued."""
    _claim(client, cid)
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        _obs(db, cid, p7, PHOTO_V3)
        ccs.queue(db, cid)
        db.commit()
        return p7.id


def test_a_photo_whose_photo_v5_reading_always_fails_is_tried_max_attempts_times_and_not_queued_again(
        client, monkeypatch, tmp_path):  # noqa: F811
    """29 Nov check of app[2] (_queue_readings), through the job runner itself, not a job set to failed by hand: the
    claims run queues the photo-v5 reading once; the runner tries it MAX_ATTEMPTS times and fails it, and the
    photo:failed handler marks the photo failed with the error, so it leaves the index. Later claims runs queue no
    reading and ask no model: there is no claims job <-> photo job loop on the GPU lane."""
    from app.models import Document
    from app.services.jobs import MAX_ATTEMPTS

    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    read = PhotoRead(monkeypatch, fails=-1)
    cid = "CLM-FXQ1"
    pid = _photo_v3_read_photo7(client, cid)
    assert _drive(cid) == [("claims", "done")] + [("photo", "queued")] * (MAX_ATTEMPTS - 1) + [("photo", "failed")]
    assert read.calls == MAX_ATTEMPTS and m.calls == {"read": 0, "ask": 0, "second": 0}
    with SessionLocal() as db:
        d = db.get(Document, pid)
        assert d.status == "failed" and "could not be loaded" in d.status_detail
        assert db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid, AuditEvent.entity_id == pid,
                                                   AuditEvent.action == "photo.failed")).first() is not None
    for _ in range(3):  # what queues the claims run again: another photo read, a text read, a box set aside
        with SessionLocal() as db:
            ccs.queue(db, cid)
            db.commit()
        assert _drive(cid) == [("claims", "done")]
    assert read.calls == MAX_ATTEMPTS and m.calls == {"read": 0, "ask": 0, "second": 0}
    with SessionLocal() as db:
        assert [j.status for j in db.scalars(select(Job).where(Job.claim_id == cid, Job.kind == "photo"))] == ["failed"]
    _settle_jobs(cid)


def test_a_photo_v5_reading_that_fails_once_is_read_on_its_retry_and_its_statements_are_checked(
        client, monkeypatch, tmp_path):  # noqa: F811
    """A transient failure (the photo model could not be loaded once) is recovered by the photo job's own retry: the
    reading is stored, the photo job queues the claims run, and the statement is checked against it."""
    from app.models import Document

    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    read = PhotoRead(monkeypatch, fails=1)
    cid = "CLM-FXQ2"
    pid = _photo_v3_read_photo7(client, cid)
    runs = _drive(cid)
    assert runs[:3] == [("claims", "done"), ("photo", "queued"), ("photo", "done")] and read.calls == 2
    assert ("claims", "done") in runs[3:] and all(status == "done" for _, status in runs[3:])
    (row,) = _live(cid)
    assert row["document_id"] == pid and row["content"]["verdict"] == "not_supported" and row["flag"]
    with SessionLocal() as db:
        assert db.get(Document, pid).status == "processed"
    p, _ = _photo_view(client, cid, pid)
    assert p["check"] == "full" and p["stale"] is False and p["job"] is None
    _settle_jobs(cid)


def _claims_message(cid: str) -> str:
    with SessionLocal() as db:
        return db.scalars(select(Job.message).where(Job.claim_id == cid, Job.kind == ccs.JOB)
                          .order_by(Job.id.desc())).first()


def test_a_photo_whose_photo_v5_reading_failed_is_named_with_a_plain_reason_until_a_later_reading_succeeds(
        client, monkeypatch, tmp_path):  # noqa: F811
    """Round-2 check of app[2]: the failed photo leaves the index, so it was simply missing from the photo evidence
    (its viewer's "Texts vs this photo" stayed empty) and later claims runs said "Every photo is checked against the
    texts that describe it" although its text was never checked. The evidence now names it with a plain reason, the
    run says it is left out, a Check on it queues no reading (no GPU loop), and a later reading clears it all."""
    from app.models import Document

    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    read = PhotoRead(monkeypatch, fails=-1)
    cid = "CLM-FXQ3"
    pid = _photo_v3_read_photo7(client, cid)
    _drive(cid)
    with SessionLocal() as db:
        assert db.get(Document, pid).status == "failed"
    r = client.get(f"/api/claims/{cid}/photo-evidence").json()
    assert r["photos"] == []
    (f,) = r["failed"]
    assert f["document_id"] == pid and f["filename"] == "P7_ceiling.jpg"
    assert f["reason"] == ("The photo reading failed after 3 tries, so no text is checked against this photo. "
                           "Re-process it from the Documents tab to read it again.")
    login(client, "sam")
    assert client.post(f"/api/documents/{pid}/photo-check").status_code == 200  # the viewer's Check: the run only
    assert _drive(cid) == [("claims", "done")] and read.calls == 3
    msg = _claims_message(cid)
    assert not msg.startswith("Every photo is checked") and msg == (
        "Every photo read is checked against the texts that describe it; 1 photo(s) whose photo reading failed are "
        "left out until they are re-processed")
    read.fails = 0  # a later reading succeeds: Re-process files the photo again, and its photo job reads it
    with SessionLocal() as db:
        d = db.get(Document, pid)
        d.status = "uploaded"  # api/documents.reprocess (ingest and classify then queue the photo job, as here)
        ev.queue_check(db, d)
        db.commit()
    runs = _drive(cid)
    assert runs[0] == ("photo", "done") and ("claims", "done") in runs and read.calls == 4
    r = client.get(f"/api/claims/{cid}/photo-evidence").json()
    assert r["failed"] == [] and [p["document_id"] for p in r["photos"]] == [pid]
    assert r["photos"][0]["check"] == "full" and [c["verdict"] for c in r["photos"][0]["claims"]] == ["not_supported"]
    assert _claims_message(cid).startswith("1 photo(s) checked") and "reading failed" not in _claims_message(cid)
    _settle_jobs(cid)


def test_a_set_members_rows_stop_counting_in_its_set_once_its_reading_fails(client, monkeypatch, tmp_path):  # noqa: F811
    """Round-3 check of app[2]: "Photos 3-4 show brown stains on the ceiling" differs from both photos (a set finding).
    A person re-processes photo 3 and its photo-v5 reading fails MAX_ATTEMPTS times: the photo is marked failed and
    named as left out ("no text is checked against this photo"), but its old rows stay live (only a check of its own
    picture supersedes them) and set_findings still counted them, so the set finding rested on photo 3, also after
    photo 4 was checked again without it (photo 4's row: photo 3 missing). The rows of a photo out of the check no
    longer count, as its own findings already did not: the set waits for photo 3, then can't tell without it, and
    raises nothing. The rows themselves are kept as they were."""
    from app.models import Document
    from app.services.jobs import MAX_ATTEMPTS

    m = Models(monkeypatch, tmp_path)
    m.readings["show brown stains on the ceiling"] = _one("show brown stains on the ceiling", part="ceiling",
                                                          subject="the ceiling", words="brown stains",
                                                          about="Photos 3-4", scope="together")
    cid = _claim(client, "CLM-FXS1")
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        db.flush()
        _page(db, rep, 1, ["Photos 3-4 show brown stains on the ceiling."])
        p3 = _pic(db, cid, "P3.jpg", "ffffffff00000000")
        p4 = _pic(db, cid, "P4.jpg", "0000ffff0000ffff")
        db.flush()
        _obs(db, cid, p3)
        _obs(db, cid, p4)
        db.commit()
        p3_id, p4_id = p3.id, p4.id
    assert _run(cid).startswith("2 photo(s) checked")
    assert _drive(cid) == [("crosscheck", "done")]  # the rule checks the run queued
    with SessionLocal() as db:
        (s,) = ccs.set_findings(db, cid)
    assert s["verdict"] == "set_not_supported" and sorted(s["per_photo"]) == sorted([p3_id, p4_id])
    (f,) = _findings(cid)  # while both photos are in the check
    assert f["title"] == "Photos 3 and 4: the photos differ from a statement about them"
    kept = {r["id"]: (r["review_status"], r["content"]["verdict"], r["content"]["set_members"]) for r in _live(cid)}
    read = PhotoRead(monkeypatch, fails=-1)
    with SessionLocal() as db:  # api/documents.reprocess: ingest and classify then queue its photo job, as here
        d = db.get(Document, p3_id)
        d.status = "uploaded"
        ev.queue_check(db, d)
        db.commit()
    assert _drive(cid) == [("photo", "queued")] * (MAX_ATTEMPTS - 1) + [("photo", "failed")]
    with SessionLocal() as db:
        assert db.get(Document, p3_id).status == "failed"
        (s,) = ccs.set_findings(db, cid)
    assert {r["id"]: (r["review_status"], r["content"]["verdict"], r["content"]["set_members"])
            for r in _live(cid)} == kept  # photo 3's rows are not edited, only left out
    assert s["verdict"] == "set_pending" and s["pending"] == [p3_id] and list(s["per_photo"]) == [p4_id]
    assert _findings(cid) == []
    r = client.get(f"/api/claims/{cid}/photo-evidence").json()
    assert [x["document_id"] for x in r["failed"]] == [p3_id] and [x["verdict"] for x in r["sets"]] == ["set_pending"]
    with SessionLocal() as db:  # what queues the claims run again: here photo 4 is checked again without photo 3
        ccs.queue(db, cid)
        db.commit()
    assert _drive(cid)[0] == ("claims", "done")
    (row4,) = _live(cid, doc_id=p4_id)
    assert row4["content"]["set_members"] == [p4_id] and row4["content"]["set_missing"] == ["P3"]
    with SessionLocal() as db:
        (s,) = ccs.set_findings(db, cid)
    assert s["verdict"] == "set_cannot_tell" and s["missing"] == ["P3"] and list(s["per_photo"]) == [p4_id]
    assert _findings(cid) == [] and read.calls == MAX_ATTEMPTS and len(_live(cid, doc_id=p3_id)) == 1
    _settle_jobs(cid)


PHOTO_V3_BOX = {**PHOTO_V3, "observations": [
    {"component": "ceiling", "damage_type": "water_staining", "severity": "moderate", "bbox": [0.1, 0.1, 0.4, 0.4],
     "confidence": 0.8, "description": "brown stain"}]}


def _photo_jobs(cid, pid) -> list[str]:
    with SessionLocal() as db:
        return list(db.scalars(select(Job.status).where(Job.claim_id == cid, Job.kind == "photo",
                                                        Job.document_id == pid).order_by(Job.id)))


@pytest.mark.parametrize("decision", ["reject", "accept", "dismiss"])
def test_a_persons_decision_on_a_photo_read_before_photo_v5_holds_its_automatic_rereading_until_someone_checks_it(
        client, monkeypatch, tmp_path, decision):  # noqa: F811
    """Round-2 check of app[2]: the automatic photo-v5 reading of a photo read before photo-v5 superseded the older
    reading with the person's decision on it ("No damage here", "Looks right", a box set aside): the new reading came
    back unreviewed and its boxes counted again. Now it waits, the run says so, the older reading keeps its decision,
    and the photo's own Check (the person asking) has it read and its statement checked."""
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    read = PhotoRead(monkeypatch, fails=0)
    cid = _claim(client, f"CLM-FXQ4{decision[:2].upper()}")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        old = _obs(db, cid, p7, PHOTO_V3_BOX)
        db.commit()
        pid, old_id = p7.id, old.id
    if decision == "dismiss":
        r = client.post(f"/api/outputs/{old_id}/observations/0/dismiss", json={"reason": "a shadow, not damage"})
    else:
        r = client.post(f"/api/outputs/{old_id}/review", json={"action": decision, "reason": "seen in the photo"})
    assert r.status_code == 200, r.text
    for _ in range(2):  # every automatic run: the reading is held, never queued
        assert _run(cid) == ("1 described photo(s) wait for their photo reading; their texts are checked after it; "
                             "1 reviewed on an older reading are read again only when someone checks them")
    assert "photo" not in [k for k, _ in _drive(cid)]  # nor in the runs the decision queued (rules, a box set aside)
    assert _photo_jobs(cid, pid) == [] and read.calls == 0 and m.calls == {"read": 0, "ask": 0, "second": 0}
    (kept,) = _live(cid, "image_observation", pid)
    assert kept["id"] == old_id and kept["review_status"] == {"reject": "rejected", "accept": "accepted",
                                                              "dismiss": "unreviewed"}[decision]
    p, _ = _photo_view(client, cid, pid)
    assert p["check"] == "waiting" and p["job"] is None
    assert client.post(f"/api/documents/{pid}/photo-check").status_code == 200  # the person asks: it is read now
    runs = _drive(cid)
    assert [k for k, _ in runs].count("photo") == 1 and all(s == "done" for _, s in runs) and read.calls == 1
    (row,) = _live(cid)
    assert row["document_id"] == pid and row["content"]["verdict"] == "not_supported"
    (now,) = _live(cid, "image_observation", pid)
    assert now["content"]["pipeline"] == "v5"
    with SessionLocal() as db:
        assert db.get(AIOutput, old_id).review_status == "superseded"  # superseded once the person asked, never edited
    _settle_jobs(cid)


def test_a_check_asked_before_the_persons_decision_does_not_release_the_rereading(client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    cid = _claim(client, "CLM-FXQ5")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        old = _obs(db, cid, p7, PHOTO_V3_BOX)
        db.commit()
        pid, old_id = p7.id, old.id
    assert client.post(f"/api/documents/{pid}/photo-check").status_code == 200
    r = client.post(f"/api/outputs/{old_id}/review", json={"action": "reject", "reason": "no damage"})
    assert r.status_code == 200
    assert "1 reviewed on an older reading" in _run(cid) and _photo_jobs(cid, pid) == []
    _settle_jobs(cid)


def test_a_photo_read_before_photo_v5_with_a_job_pending_gets_no_second_reading(client, monkeypatch, tmp_path):  # noqa: F811
    """Round-2 check of app[2]: _queue_readings only looked for a pending photo job. A re-process of the photo (its
    ingest queued, or running) let a claims run queue a photo-v5 reading next to it, so the photo was read twice (the
    ingest's own photo job), the first time while its pages were being replaced. A photo job running is pending too:
    enqueue's de-duplication only covers a queued one."""
    from app.services.jobs import enqueue

    Models(monkeypatch, tmp_path)
    cid = _claim(client, "CLM-FXQ6")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        _obs(db, cid, p7, PHOTO_V3)
        p7.status = "uploaded"  # api/documents.reprocess
        ingest = enqueue(db, "ingest", cid, p7.id, message="Re-processing requested", priority=3)
        db.commit()
        pid, ingest_id = p7.id, ingest.id
    waits = "1 described photo(s) wait for their photo reading; their texts are checked after it"
    for status in ("queued", "running"):
        with SessionLocal() as db:
            db.get(Job, ingest_id).status = status
            db.commit()
        assert _run(cid) == waits and _photo_jobs(cid, pid) == []
    with SessionLocal() as db:
        db.get(Job, ingest_id).status = "done"
        db.commit()
    assert "(1 queued now)" in _run(cid) and _photo_jobs(cid, pid) == ["queued"]
    with SessionLocal() as db:  # the reading runs: a claims run meanwhile queues no second one
        db.scalars(select(Job).where(Job.document_id == pid, Job.kind == "photo")).one().status = "running"
        db.commit()
    assert _run(cid) == waits and _photo_jobs(cid, pid) == ["running"]
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[3]
def test_a_photo_number_resolves_within_the_citing_report_not_claim_wide(client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    m.readings["show brown stains on the ceiling"] = _one("show brown stains on the ceiling", part="ceiling",
                                                          subject="the ceiling", words="brown stains",
                                                          about="Photos 3-4", scope="together")
    cid = _claim(client, "CLM-FX3")
    with SessionLocal() as db:
        r1, r2 = _doc(db, cid, "adjuster_report", "adjuster.pdf"), _doc(db, cid, "engineering_report", "engineer.pdf")
        db.flush()
        _page(db, r1, 1, ["Photos 3-4 show brown stains on the ceiling."])
        _page(db, r2, 1, ["Roof overview."])
        # both reports number their own photos from 1: each has a Photo 3 and a Photo 4
        figs = {n: _pic(db, cid, f"{n}.png", h, parent=p, page=2, caption=cap) for n, h, p, cap in (
            ("a3", "ffffffff00000000", r1, "Photo 3: office"), ("a4", "0000ffff0000ffff", r1, "Photo 4: office"),
            ("b3", "f0f0f0f0f0f0f0f0", r2, "Photo 3: roof"), ("b4", "0f0f0f0f0f0f0f0f", r2, "Photo 4: roof"))}
        db.flush()
        for f in figs.values():
            _obs(db, cid, f)
        db.commit()
        ids = {k: f.id for k, f in figs.items()}
    _run(cid)
    _run(cid)
    with SessionLocal() as db:
        (s,) = ccs.set_findings(db, cid)
    assert sorted(s["members"]) == sorted([ids["a3"], ids["a4"]]) and s["missing"] == []
    assert s["verdict"] == "set_not_supported"  # neither photo shows the stains, both show the ceiling
    (f,) = _findings(cid)
    assert f["title"] == "Photos 3 and 4: the photos differ from a statement about them"
    _, view = _photo_view(client, cid, ids["a3"])
    assert all(ids["a3"] in x["members"] or ids["a4"] in x["members"] for x in view["sets"])
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[4]
BOXED = {**V5_CLEAN, "group": "damage",
         "observations": [{"component": "ceiling", "damage_type": "water_staining", "bbox": [0.1, 0.1, 0.4, 0.4],
                           "check": "kept", "severity": 2, "confidence": 0.9}],
         "quick_look": {"subject": "office ceiling", "scene": "room", "damage_visible": "yes"}}


def test_dismissing_the_box_a_verdict_rests_on_checks_the_photo_again(client, monkeypatch, tmp_path):  # noqa: F811
    # a verdict rests on a photo-v5 box only while use_v5 is on (t1); the live C4 thresholds leave it off
    monkeypatch.setitem(ccs.TH, "use_v5", True)
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    m.seen["P7_ceiling.jpg"] = UNSURE  # the questions are unsure: only photo-v5's confirmed box makes it "shown"
    cid = _claim(client, "CLM-FX4")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        obs = _obs(db, cid, p7, BOXED)
        db.commit()
        p7_id, obs_id = p7.id, obs.id
    _run(cid)
    (row,) = _live(cid)
    assert row["content"]["verdict"] == "supported" and row["content"]["box"] == [0.1, 0.1, 0.4, 0.4]
    login(client, "sam")
    r = client.post(f"/api/outputs/{obs_id}/observations/0/dismiss", json={"reason": "a shadow, not a stain"})
    assert r.status_code == 200 and r.json()["dismissed"] is True
    with SessionLocal() as db:  # the dismissal queues the claim's check
        assert db.scalars(select(Job).where(Job.claim_id == cid, Job.kind == ccs.JOB,
                                            Job.status == "queued")).first() is not None
    assert _photo_view(client, cid, p7_id)[0]["stale"] is True
    assert _run(cid).startswith("1 photo(s) checked")
    (now,) = _live(cid)
    assert now["content"]["verdict"] == "cannot_tell" and now["content"]["box"] is None  # the box no longer counts
    assert _photo_view(client, cid, p7_id)[0]["stale"] is False
    _settle_jobs(cid)


def test_a_box_dismissed_on_the_copy_checked_counts_when_its_reading_is_reused_from_another_copy(
        client, monkeypatch, tmp_path):  # noqa: F811
    """Repair (29 Nov check of app[2] with app[4]): the copy checked (the largest file) holds a reading reused from a
    smaller copy read first, and the verdict rests on its box. The reviewer opens the copy checked and sets the box
    aside there: the same box of the same reading, so the picture is due again and the verdict no longer rests on it.
    A copy whose boxes are no longer the reading's (the first copy read again since) lends it no dismissal."""
    monkeypatch.setitem(ccs.TH, "use_v5", True)  # resting on a photo-v5 box needs use_v5 (t1); C4 leaves it off
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    m.seen["P7_original.jpg"] = UNSURE  # the questions are unsure: only photo-v5's confirmed box makes it "shown"
    cid = _claim(client, "CLM-FX4B")
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        db.flush()
        _page(db, rep, 1, [f"{STAINS} (Photo 7)."])
        first = _pic(db, cid, "P7_figure.jpg", "ffffffff00000000", size=500)
        db.flush()
        big = _pic(db, cid, "P7_original.jpg", "ffffffff00000000", size=5000)
        db.flush()
        o1 = _obs(db, cid, first, BOXED)
        db.flush()
        own = _obs(db, cid, big, BOXED, copy_of=first.id)
        db.commit()
        first_id, big_id, o1_id, own_id, doc_cls = first.id, big.id, o1.id, own.id, type(first)
    _run(cid)
    (row,) = _live(cid)
    assert row["document_id"] == big_id and row["content"]["observation_id"] == o1_id
    assert row["content"]["verdict"] == "supported" and row["content"]["box"] == [0.1, 0.1, 0.4, 0.4]
    login(client, "sam")
    r = client.post(f"/api/outputs/{own_id}/observations/0/dismiss", json={"reason": "a shadow, not a stain"})
    assert r.status_code == 200 and r.json()["dismissed"] is True
    assert _photo_view(client, cid, big_id)[0]["stale"] is True
    assert _run(cid).startswith("1 photo(s) checked")
    (now,) = _live(cid)
    assert now["content"]["verdict"] == "cannot_tell" and now["content"]["box"] is None
    assert _photo_view(client, cid, big_id)[0]["stale"] is False
    with SessionLocal() as db:
        from app.services import pipeline as pl

        pl._supersede(db, first_id, ("image_observation",))
        moved = {**BOXED["observations"][0], "bbox": [0.5, 0.5, 0.8, 0.8]}
        again = _obs(db, cid, db.get(doc_cls, first_id), {**BOXED, "observations": [moved]})
        db.commit()
        (g,) = ev.index(db, cid).groups
        assert ccs.reading_of(db, g.primary).id == again.id
        assert ccs.dismissed_of(db, db.get(AIOutput, again.id), g) == set()
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[5]
def _store_old_reading(db, cid, claims: list[dict], raw: dict | None) -> str:
    """A text_claims row as an earlier run stored it: `claims` as the code of that day settled them, `raw` the model's
    answers (None: a reading stored before raw answers were kept)."""
    (g,) = ev.index(db, cid).groups
    (u,), _ = ccs.units_of(g)
    content = {"version": ccs.VERSION, "reader_prompt": cr.READER_PROMPT_VERSION, "hash": u["hash"], "kind": u["kind"],
               "text": u["text"], "refs": u["refs"], "target": u["target"], "context": u["context"],
               "source": u["t"].source(), "claims": claims, "dropped": [], "not_visual": [], "notes": "",
               "describes": True, **({"raw": raw} if raw is not None else {})}
    o = AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="adjuster", document_id=u["t"].document_id,
                 output_type="text_claims", key=u["hash"], content=content, source_refs=[], confidence=None,
                 model_metadata={"provider": "ollama", "model": cr.default_model()}, needs_review=False)
    db.add(o)
    return o.id


def test_a_stored_reading_is_settled_again_from_its_raw_answers_not_amended_again(client, monkeypatch, tmp_path):  # noqa: F811
    """The stored claims were settled by an older code (a checkable statement); today's code reads the same raw
    answers as planned work, not checkable. The reused reading follows today's code, with no model call."""
    m = Models(monkeypatch, tmp_path)
    text = f"{STAINS} (Photo 7)."
    cid = _claim(client, "CLM-FX5")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        _obs(db, cid, p7)
        db.flush()
        stale_claims = cr.settle(text, kind="report", refs=["P7"], target=None, data=_stains())["claims"]
        assert stale_claims[0]["checkable"]
        stored = _store_old_reading(db, cid, stale_claims, {"first": _stains(assertion="planned"), "repair": None})
        db.commit()
    _run(cid)
    assert m.calls["read"] == 0 and m.calls["ask"] == 0  # reused, and nothing left to ask
    (row,) = _live(cid)
    assert row["content"]["verdict"] == "not_checked" and row["content"]["text_claims_id"] == stored
    assert row["content"]["why_not"] == "planned or recommended work"
    assert row["model_metadata"]["model"] is None  # no photo question was asked
    assert row["model_metadata"]["reader"] == cr.default_model() and row["model_metadata"]["second"] is None
    _settle_jobs(cid)


def test_a_stored_reading_todays_code_cannot_settle_is_read_again(client, monkeypatch, tmp_path):  # noqa: F811
    """Today's checks want a repair the stored reading never asked (its quote is not in the text): the unit is read
    again; the new reading supersedes the old one, which is never edited."""
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    cid = _claim(client, "CLM-FX5B")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid)
        _obs(db, cid, p7)
        db.flush()
        stored = _store_old_reading(db, cid, [], {"first": _one("Mould on the walls"), "repair": None})
        db.commit()
    _run(cid)
    assert m.calls["read"] == 1
    (reading,) = _live(cid, "text_claims")
    assert reading["id"] != stored and reading["content"]["raw"]["first"] == _stains()
    (row,) = _live(cid)
    assert row["content"]["text_claims_id"] == reading["id"] and row["content"]["verdict"] == "not_supported"
    with SessionLocal() as db:
        old = db.get(AIOutput, stored)
        assert old.review_status == "superseded" and old.content["claims"] == []
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[6]
def test_a_reading_is_never_shared_across_claims_and_a_new_reader_model_reads_again(client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    m.readings["Brown water stains"] = _stains()
    m.seen["P7_ceiling.jpg"] = SHOW  # supported: no flag candidate, so the second model is not asked
    monkeypatch.setattr(settings, "model_claims", "reader-old:4b")
    for cid in ("CLM-FX6A", "CLM-FX6B"):  # the same file in two claims
        _claim(client, cid)
        with SessionLocal() as db:
            _, p7 = _report_with_photo7(db, cid)
            _obs(db, cid, p7)
            db.commit()
        before = m.calls["read"]
        _run(cid)
        assert m.calls["read"] - before == 1  # its own reading
        (row,) = _live(cid)
        (reading,) = _live(cid, "text_claims")
        assert row["content"]["text_claims_id"] == reading["id"] and reading["claim_id"] == cid
    monkeypatch.setattr(settings, "model_claims", "reader-new:9b")  # MODEL_CLAIMS switched to a better reader
    before = m.calls["read"]
    assert _run("CLM-FX6B").startswith("1 photo(s) checked")  # the reader model is part of what a check rests on
    assert m.calls["read"] - before == 1
    (row,) = _live("CLM-FX6B")
    (reading,) = _live("CLM-FX6B", "text_claims")
    assert reading["model_metadata"]["model"] == "reader-new:9b" and row["content"]["text_claims_id"] == reading["id"]
    assert row["model_metadata"]["reader"] == "reader-new:9b" == row["content"]["reader_model"]
    assert row["model_metadata"]["second"] is None and row["content"]["second_model"] is None
    assert row["content"]["answers"]["second"] is None and m.calls["second"] == 0
    assert row["model_metadata"]["model"] == "fake-vl" == row["content"]["photo_model"]
    for cid in ("CLM-FX6A", "CLM-FX6B"):
        _settle_jobs(cid)


# ---------------------------------------------------------------- the second model
@pytest.mark.parametrize("n,th,assertion,want", [
    (1, {"require_second": False, "abs_require_second": False, "collect_second": True}, "present", 1),
    (2, {"require_second": True, "abs_require_second": False, "collect_second": False}, "present", 1),
    (3, {"require_second": False, "abs_require_second": True, "collect_second": False}, "present", 0),
    (4, {"require_second": False, "abs_require_second": True, "collect_second": False}, "absent", 1),
    (5, {"require_second": False, "abs_require_second": False, "collect_second": False}, "present", 0),
])
def test_the_second_model_is_asked_on_a_flag_candidate_whenever_a_rule_or_the_collection_wants_it(
        client, monkeypatch, tmp_path, n, th, assertion, want):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    for k, v in th.items():  # the app's own thresholds (services/claims_check.TH: rung C4 since 1 Dec)
        monkeypatch.setitem(ccs.TH, k, v)
    if assertion == "absent":  # "no stains": a candidate when the stains are plainly seen
        sentence = "No water stains were seen on the ceiling tiles (Photo 7)."
        m.readings["No water stains"] = _one("No water stains were seen on the ceiling tiles", assertion="absent",
                                             part="ceiling", subject="the ceiling tiles", words="water stains",
                                             about="Photo 7")
        m.seen["P7_ceiling.jpg"] = SHOW
    else:  # "stains": a candidate when nothing is seen
        sentence = f"{STAINS} (Photo 7)."
        m.readings["Brown water stains"] = _stains()
    cid = _claim(client, f"CLM-FX7{n}")
    with SessionLocal() as db:
        _, p7 = _report_with_photo7(db, cid, sentence)
        _obs(db, cid, p7)
        db.commit()
    _run(cid)
    assert m.calls["second"] == want
    (row,) = _live(cid)
    assert row["content"]["second_model"] == ("fake-second" if want else None)
    assert row["model_metadata"]["second"] == ("fake-second" if want else None)
    _settle_jobs(cid)


# ---------------------------------------------------------------- sets: per-photo condition results
def _set_row(db, cid, doc, rep, *, set_key, members, photos, verdict, results, conditions, missing=(),
             assertion="present"):
    c = {"version": ccs.VERSION, "attribute": "statement", "quote": "Photos 8-9 show stains and rust",
         "says": "Photos 8-9 show stains and rust", "assertion": assertion, "component": "door",
         "subject": "the door", "conditions": conditions, "damage": [], "scope": "together", "checkable": True,
         "verdict": verdict, "label": verdict, "observed": "", "why": "test",
         "source": {"kind": "report", "document_id": rep.id, "page": 1}, "box": None, "answers": {},
         "result_conditions": [{"result": x} for x in results], "set_key": set_key, "set_members": list(members),
         "set_missing": list(missing), "set_photos": list(photos), "flag": False}
    db.add(AIOutput(id=new_id("AIO"), claim_id=cid, stage_key="adjuster", document_id=doc.id,
                    output_type="photo_claim", key=f"statement:{new_id('K')}", content=c, source_refs=[],
                    confidence=None, model_metadata={}, needs_review=False))


def test_set_findings_hands_each_photos_condition_results_to_settle_set(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "photo_check", "v5")
    cid = _claim(client, "CLM-FX8")
    conds = [{"damage": ["water_staining"], "kind": "look"}, {"damage": ["rust_corrosion"], "kind": "look"}]
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        p8, p9 = _photo(db, cid, "P8.jpg", "ffffffff00000000"), _photo(db, cid, "P9.jpg", "0000ffff0000ffff")
        db.flush()
        members = (p8.id, p9.id)
        _set_row(db, cid, p8, rep, set_key="S-PC", members=members, photos=("P8", "P9", "P10"), missing=("P10",),
                 verdict="not_supported", results=["shown", "differs"], conditions=conds)
        _set_row(db, cid, p9, rep, set_key="S-PC", members=members, photos=("P8", "P9", "P10"), missing=("P10",),
                 verdict="not_in_photo", results=[], conditions=conds)  # not in view: no condition results
        db.commit()
        seen = {}
        real = cc.settle_set

        def spy(claim, per_photo, per_cond=None):
            seen.update(claim=claim, per_photo=per_photo, per_cond=per_cond)
            return real(claim, per_photo, per_cond)

        monkeypatch.setattr(cc, "settle_set", spy)
        (s,) = ccs.set_findings(db, cid)
        ids = {"p8": p8.id, "p9": p9.id}
    assert seen["per_cond"] == {ids["p8"]: ["shown", "differs"], ids["p9"]: ["unclear", "unclear"],
                                "missing:P10": ["unclear", "unclear"]}  # one result per condition, in order
    assert set(seen["per_photo"]) == set(seen["per_cond"])
    assert seen["claim"]["conditions"] == conds and s["verdict"] == real(seen["claim"], seen["per_photo"],
                                                                          seen["per_cond"])
    _settle_jobs(cid)


def test_the_set_finding_for_a_no_damage_statement_says_what_was_seen(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "photo_check", "v5")
    cid = _claim(client, "CLM-FX9")
    conds = [{"damage": ["water_staining"], "kind": "look"}]
    with SessionLocal() as db:
        rep = _doc(db, cid, "adjuster_report", "report.pdf")
        p8, p9 = _photo(db, cid, "P8.jpg", "ffffffff00000000"), _photo(db, cid, "P9.jpg", "0000ffff0000ffff")
        db.flush()
        for d, v in ((p8, "not_supported"), (p9, "consistent")):
            _set_row(db, cid, d, rep, set_key="S-AB", members=(p8.id, p9.id), photos=("P8", "P9"), verdict=v,
                     results=["differs" if v == "not_supported" else "nothing_seen"], conditions=conds,
                     assertion="absent")
        db.commit()
    (f,) = _findings(cid)
    assert f["key"] == "set:S-AB" and "plainly shows what the text says is not there" in f["detail"]
    assert "none of the photos shows it" not in f["detail"]
    _settle_jobs(cid)


# ---------------------------------------------------------------- app[7]
def test_descriptions_show_a_set_members_own_verdict_as_no_flag_and_drop_a_flag_marked_not_an_issue(
        client, monkeypatch, tmp_path):  # noqa: F811
    m = Models(monkeypatch, tmp_path)
    m.readings["Photos 3-4 show brown stains"] = _one("show brown stains on the ceiling", part="ceiling",
                                                      subject="the ceiling", words="brown stains",
                                                      about="Photos 3-4", scope="together")
    m.readings["Brown water stains on the floor"] = _one("Brown water stains on the floor", part="floor",
                                                         subject="the floor", words="water stains", about="Photo 5")
    m.seen["fig3.png"] = SHOW  # photo 3 shows the stains, photo 4 does not: the set is supported
    cid = _claim(client, "CLM-FX10")
    with SessionLocal() as db:
        r1, r2 = _doc(db, cid, "adjuster_report", "adjuster.pdf"), _doc(db, cid, "engineering_report", "engineer.pdf")
        db.flush()
        _page(db, r1, 1, ["Photos 3-4 show brown stains on the ceiling.", "Brown water stains on the floor (Photo 5)."])
        _page(db, r2, 1, ["Brown stains on the ceiling near the vent (Photo 4).", "The floor has stains (Photo 5)."])
        figs = {n: _pic(db, cid, f"fig{n}.png", h, parent=r1, page=2, caption=f"Photo {n}: office")
                for n, h in ((3, "ffffffff00000000"), (4, "0000ffff0000ffff"), (5, "f0f0f0f0f0f0f0f0"))}
        db.flush()
        for f in figs.values():
            _obs(db, cid, f)
        db.commit()
        ids = {n: f.id for n, f in figs.items()}
    _run(cid)
    with SessionLocal() as db:
        (s,) = ccs.set_findings(db, cid)
    assert s["verdict"] == "set_supported" and s["per_photo"][ids[4]] == "not_supported"

    def results():
        d = client.get(f"/api/claims/{cid}/descriptions").json()
        out = [(card, pr) for card in d["cards"] for st in card["statements"] for pr in st["photo_results"]]
        return d, out

    d, out = results()
    member = [pr for _, pr in out if pr["photo"] == ids[4] and pr["verdict"] == "not_supported"]
    assert member and all(pr["flag"] is False and pr["in_set"] is True and pr["doubtful"] is False for pr in member)
    assert not any(diff.get("photo") == ids[4] for card in d["cards"] for diff in card["differences"])
    flag = [pr for _, pr in out if pr["photo"] == ids[5] and pr["flag"]]
    assert flag and all(pr["doubtful"] for pr in flag)
    assert any(diff.get("output_id") == flag[0]["output_id"] for card in d["cards"] for diff in card["differences"])
    login(client, "sam")
    assert client.post(f"/api/outputs/{flag[0]['output_id']}/review",
                       json={"action": "reject", "reason": "misread"}).status_code == 200
    d, out = results()
    after = [pr for _, pr in out if pr["output_id"] == flag[0]["output_id"]]
    assert after and all(pr["doubtful"] is False and pr["review_status"] == "rejected" for pr in after)
    assert not any(diff.get("output_id") == flag[0]["output_id"] for card in d["cards"] for diff in card["differences"])
    _settle_jobs(cid)
