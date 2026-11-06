"""Contract tests for the endpoints the React screens read: response shapes match frontend/src/types.ts,
permissions gate stage sign-off, and the photo post-processing merges repeated observations."""
from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.db import SessionLocal, init_db
from app.services.jobs import HANDLERS, runner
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
    assert r["meta"]["prompt_version"] == "photo-v2" and "standing_water = pooled water" in seen["prompt"]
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
    d = client.get(f"/api/documents/{doc_id}").json()
    assert d["status"] != "failed" and d["kind"] == "image" and d["pages"] == 1
    assert isinstance(d["meta"]["quality"]["blurry"], bool) and d["meta"]["phash"]
