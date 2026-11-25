"""What a claim's jobs banner reads to say why its steps are not moving (components/jobs.tsx, 26 Nov 2026): /api/health
reports a job runner that is off (RUN_JOBS=off) as `jobs.paused`, and each step carries its lane (cpu or gpu). On
26 Nov :8000 ran with RUN_JOBS=off and CLM-90009's 16 'Reading pages' steps (cpu lane) showed "Waiting for the GPU"."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import Job, JobLease
from app.services.jobs import enqueue
from seed import seed as seedmod

CID = "CLM-JS1"


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c
    with SessionLocal() as db:  # leave no queued step for the tests that run the job runner later
        ids = list(db.scalars(select(Job.id).where(Job.claim_id == CID)))
        db.execute(delete(JobLease).where(JobLease.job_id.in_(ids)))
        db.execute(delete(Job).where(Job.id.in_(ids)))
        db.commit()


def test_a_server_with_its_job_runner_off_reports_paused_and_each_step_its_lane(client):
    assert not settings.run_jobs  # conftest: RUN_JOBS=off, as on :8000 on 26 Nov
    health = client.get("/api/health").json()
    assert health["jobs"]["paused"] is True and health["jobs"]["running"] == 0

    r = client.post("/api/auth/login", json={"username": "hannah", "password": settings.demo_password})
    assert r.status_code == 200, r.text
    r = client.post("/api/claims", json={"id": CID, "insured_name": "Job Status Co"})
    assert r.status_code == 200, r.text
    with SessionLocal() as db:
        enqueue(db, "ingest", CID, document_id="DOC-JS1")
        enqueue(db, "classify", CID, document_id="DOC-JS2", model="qwen3.5:4b")
        db.commit()

    steps = {x["kind"]: x for x in client.get(f"/api/claims/{CID}/jobs").json()}
    assert steps["ingest"]["lane"] == "cpu" and steps["ingest"]["status"] == "queued"
    assert steps["classify"]["lane"] == "gpu" and steps["classify"]["status"] == "queued"
