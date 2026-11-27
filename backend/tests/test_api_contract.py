"""Contract tests for the endpoints the React screens read: response shapes match frontend/src/types.ts,
permissions gate stage sign-off, and the photo post-processing merges repeated observations."""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from app.db import SessionLocal, init_db
from app.models import Job
from app.services.jobs import HANDLERS, HELD, runner
from app.vision.providers import ollama
from app.vision.tasks import photo
from seed import seed as seedmod

STAGE_KEYS = {"key", "seq", "label", "status", "note", "started_at", "completed_at", "completed_by", "open_items", "blocker", "can_act"}


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c


def login(c, user):
    r = c.post("/api/auth/login", json={"username": user, "password": "test-pass"})
    assert r.status_code == 200, r.text


def test_health_counts_running_jobs(client):
    h = client.get("/api/health").json()
    assert isinstance(h["jobs"]["running"], int)  # the sidebar renders this number
    assert set(h["models"]) >= {"extract", "fast", "photo", "second", "second_opinion"}


def test_claim_screens_contract(client):
    login(client, "hannah")
    cid = client.post("/api/claims", json={"id": "clm-c1", "insured_name": "Contract Co", "policy_number": "PN-1",
                                           "loss_date": "2026-03-05", "reported_amount": "185000.00"}).json()["id"]
    assert cid == "CLM-C1"
    assert client.post("/api/claims", json={"id": "CLM-C1"}).status_code == 409
    # Intake only submits when files were added: submitting an empty claim is refused
    assert client.post(f"/api/claims/{cid}/submit").status_code == 400

    d = client.get("/api/dashboard").json()
    assert {"as_of", "kpis", "by_status", "claims"} <= set(d)
    assert {"open_claims", "in_review", "pending_approval", "items_to_review", "open_exceptions", "leakage_flags",
            "reported_total"} <= set(d["kpis"])

    c = client.get(f"/api/claims/{cid}").json()
    assert len(c["stages"]) == 8 and STAGE_KEYS <= set(c["stages"][0])
    assert set(c["next_action"]) == {"stage", "label", "detail", "kind"}
    assert set(c["exposure"]) >= {"amount", "basis", "refs"} and isinstance(c["locked"], bool)
    assert c["reported_amount"] == "185000.00"  # money stays a Decimal string

    for key in ("coverage", "adjuster", "estimate", "financials"):
        v = client.get(f"/api/claims/{cid}/stage/{key}").json()
        assert v["stage"]["key"] == key and isinstance(v["groups"], list) and isinstance(v["findings"], list)
    assert client.get(f"/api/claims/{cid}/stage/nope").status_code == 404
    assert isinstance(client.get(f"/api/claims/{cid}/insights").json(), list)
    assert isinstance(client.get(f"/api/claims/{cid}/review-queue").json(), list)
    ir = client.get(f"/api/claims/{cid}/initial-review").json()
    assert {"stage", "can_review", "fields", "validations", "completeness", "summary", "blocking"} <= set(ir)

    # sign-off is permission-gated per stage; a handler cannot sign off coverage
    assert client.post(f"/api/claims/{cid}/stages/coverage/complete", json={}).status_code == 403
    login(client, "sam")
    r = client.post(f"/api/claims/{cid}/stages/coverage/complete", json={})
    assert r.status_code in (200, 409), r.text
    if r.status_code == 409:
        assert isinstance(r.json()["detail"]["problems"], list)
        assert client.post(f"/api/claims/{cid}/stages/coverage/complete", json={"override": True, "reason": "no"}).status_code == 400
    else:
        assert client.post(f"/api/claims/{cid}/stages/coverage/reopen", json={"reason": "Re-check limits"}).status_code == 200


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (200, 190, 170)).save(buf, "JPEG")
    return buf.getvalue()


def test_photo_repeats_are_merged(monkeypatch):
    seen = {}

    def fake(self, *, model, system, prompt, schema, images=None, **kw):
        seen["prompt"] = prompt
        o = {"component": "ceiling", "damage_type": "water_staining", "severity": "moderate", "confidence": "high"}
        return {"is_damage_photo": True, "area": "sales floor", "image_quality": "good", "limitations": [], "summary": "Stain.",
                "observations": [
                    {**o, "description": "Brown stain on ceiling tile.", "box_2d": [100, 100, 500, 400]},
                    {**o, "description": "Stain spreads across tiles.", "box_2d": [110, 105, 505, 410]},  # same area again
                    {**o, "component": "wall", "description": "Streak below.", "box_2d": [100, 400, 300, 900]},
                    {**o, "description": "Second stain far away.", "box_2d": [700, 100, 900, 300]},
                ]}, {"model": model, "latency_s": 0.1}

    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", fake)
    r = photo.analyze_photo(_jpeg(), model="qwen3.5:4b")
    assert r["merged_duplicates"] == 1 and len(r["observations"]) == 3
    assert r["meta"]["prompt_version"] == "photo-v3" and "standing_water = pooled water" in seen["prompt"]
    assert r["caption_match"] == "none" and "Context from the claim file" not in seen["prompt"]  # no caption, no context
    assert photo._iou([0, 0, 0.5, 0.5], [0, 0, 0.5, 0.5]) == pytest.approx(1.0)
    assert photo._iou([0, 0, 0.2, 0.2], [0.5, 0.5, 1, 1]) == 0.0


def test_photo_upload_ingests(client):
    """Regression: numpy booleans in the photo quality check made every photo ingest fail."""
    login(client, "hannah")
    cid = client.post("/api/claims", json={"id": "CLM-P1", "insured_name": "Photo Co"}).json()["id"]
    r = client.post(f"/api/claims/{cid}/documents", files=[("files", ("roof.jpg", _jpeg(), "image/jpeg"))])
    assert r.status_code == 200, r.text
    doc_id = r.json()[0]["id"]
    with SessionLocal() as db:
        while job := runner._next(db, "cpu"):
            HANDLERS[job.kind](db, job)
            job.status = "done"
            db.commit()
        # The photo read is not this test's business. Hold its queued gpu job: the test modules share one database,
        # and a later module's drain (test_segment) would run it under a fake model that cannot answer a photo prompt.
        for j in db.scalars(select(Job).where(Job.claim_id == cid, Job.status == "queued")):
            j.status = HELD
        db.commit()
    d = client.get(f"/api/documents/{doc_id}").json()
    assert d["status"] != "failed" and d["kind"] == "image" and d["pages"] == 1
    assert isinstance(d["meta"]["quality"]["blurry"], bool) and d["meta"]["phash"]


def test_photo_labels_on_one_spot_are_folded():
    """Real qwen3.5:4b output on the flooded storage-room photo: four damage types on one identical box."""
    box = [0.78, 0.35, 0.91, 0.48]
    obs = [{"component": "floor", "damage_type": t, "severity": "minor", "description": t, "bbox": b, "confidence": c}
           for t, b, c in [("standing_water", box, 0.9), ("wet_saturated_material", [0.7, 0.58, 0.91, 0.73], 0.9),
                           ("water_staining", box, 0.7), ("missing_material", box, 0.7), ("possible_microbial_growth", box, 0.4)]]
    out, merged = photo._dedupe(obs)
    assert merged == 3 and [o["damage_type"] for o in out] == ["standing_water", "wet_saturated_material"]
    assert [a["damage_type"] for a in out[0]["also"]] == ["water_staining", "missing_material", "possible_microbial_growth"]
    assert out[1]["also"] == []
    # the strongest label wins even when the model listed it last
    out, _ = photo._dedupe(list(reversed(obs[2:])) + [obs[0]])
    assert out[0]["damage_type"] == "standing_water" and len(out[0]["also"]) == 3


def test_claim_number_equal_to_policy_number_is_flagged():
    from app.vision.tasks import extract
    f = {"claim_number": {"value": "PN-456721", "check": {"status": "verified"}, "confidence": 0.96, "review": False},
         "policy_number": {"value": "PN 456721", "check": {"status": "verified"}, "confidence": 0.98, "review": False}}
    extract._cross_checks(f)
    assert f["claim_number"]["value"] == "PN-456721"  # never overwritten
    assert f["claim_number"]["check"]["status"] == "conflict" and f["claim_number"]["review"] and f["claim_number"]["confidence"] <= 0.3
    assert f["policy_number"]["check"]["status"] == "verified"


def test_spa_fallback(client):
    assert client.head("/").status_code in (200, 503)  # 503 only when the UI is not built; never 405
    assert client.get("/favicon.ico").status_code == 404  # a missing file is not an app route
    assert client.get("/api/nope").status_code == 404


def test_garbled_money_symbol_is_canonicalised():
    from app.vision import grounding as g
    assert g.canonical("She3500000.00", "money", {"status": "verified"}) == "3500000.00"
    assert g.canonical("$25,000.00", "money", {"status": "relocated"}) == "25000.00"
    assert g.canonical("She3500000.00", "money", {"status": "unverified"}) == "She3500000.00"  # unverified: leave as read
    assert g.canonical("Riverside Retail LLC", "text", {"status": "verified"}) == "Riverside Retail LLC"
