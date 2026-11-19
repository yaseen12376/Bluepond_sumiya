"""Removing a claim and restoring it (services/removal.py): the claim leaves every list and its steps are held,
nothing is deleted, and Restore brings it back with its steps queued again."""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import AuditEvent, Claim, Job, JobLease
from app.services.jobs import HELD, enqueue, runner
from app.services.rules import initial
from seed import seed as seedmod

CLAIMS = ("CLM-RM1", "CLM-RM2", "CLM-RM3", "CLM-RM4", "CLM-RM5", "CLM-RM6")


@pytest.fixture(scope="module")
def client():
    init_db()
    with SessionLocal() as db:
        seedmod.seed_users(db)
        db.commit()
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True, scope="module")
def _drop_test_steps():
    """Leave no queued step of these claims for the tests that run the job runner later."""
    yield
    with SessionLocal() as db:
        ids = list(db.scalars(select(Job.id).where(Job.claim_id.in_(CLAIMS))))
        db.execute(delete(JobLease).where(JobLease.job_id.in_(ids)))
        db.execute(delete(Job).where(Job.id.in_(ids)))
        db.commit()


def login(c, user):
    r = c.post("/api/auth/login", json={"username": user, "password": settings.demo_password})
    assert r.status_code == 200, r.text


def new_claim(c, cid, **kw):
    r = c.post("/api/claims", json={"id": cid, "insured_name": f"{cid} Co", **kw})
    assert r.status_code == 200, r.text


def steps(cid):
    with SessionLocal() as db:
        return sorted(j.status for j in db.scalars(select(Job).where(Job.claim_id == cid)))


def ids(rows):
    return {x["id"] for x in rows}


def test_remove_hides_the_claim_holds_its_steps_and_restore_brings_it_back(client):
    login(client, "hannah")
    new_claim(client, "CLM-RM1")
    with SessionLocal() as db:
        enqueue(db, "crosscheck", "CLM-RM1")
        db.add(Job(kind="extract", lane="gpu", claim_id="CLM-RM1", status="running", attempts=1))  # a stopped server's
        db.commit()

    r = client.post("/api/claims/CLM-RM1/remove", json={"reason": "Test claim"})
    assert r.status_code == 200, r.text
    assert r.json()["steps_held"] == 2 and steps("CLM-RM1") == [HELD, HELD]
    assert "CLM-RM1" not in ids(client.get("/api/claims").json())
    assert not client.get("/api/claims", params={"q": "CLM-RM1"}).json()
    assert "CLM-RM1" not in ids(client.get("/api/dashboard").json()["claims"])
    r = client.get("/api/claims/CLM-RM1")  # the claim page and its actions stop
    assert r.status_code == 410 and r.headers["cache-control"] == "no-store"  # never cached: a restore must show at once
    assert client.post("/api/claims/CLM-RM1/documents", files={"files": ("a.txt", b"x")}).status_code == 410
    assert client.post("/api/claims/CLM-RM1/remove", json={}).status_code == 410
    gone = {x["id"]: x for x in client.get("/api/claims/removed").json()}
    assert gone["CLM-RM1"]["removed_by"] == "Hannah Lee" and gone["CLM-RM1"]["removed_reason"] == "Test claim"
    # a step queued for it now waits with the others, and its number cannot be used again
    with SessionLocal() as db:
        assert enqueue(db, "photo", "CLM-RM1", document_id="DOC-RM1").status == HELD
        db.commit()
    r = client.post("/api/claims", json={"id": "CLM-RM1"})
    assert r.status_code == 409 and "was removed" in r.json()["detail"]
    with SessionLocal() as db:  # nothing was deleted
        assert db.get(Claim, "CLM-RM1").stages

    r = client.post("/api/claims/CLM-RM1/restore", json={"reason": "Removed by mistake"})
    assert r.status_code == 200, r.text
    assert r.json()["steps_queued"] == 3 and steps("CLM-RM1") == ["queued"] * 3
    assert client.get("/api/claims/CLM-RM1").status_code == 200
    assert "CLM-RM1" in ids(client.get("/api/claims").json())
    assert "CLM-RM1" not in ids(client.get("/api/claims/removed").json())
    assert client.post("/api/claims/CLM-RM1/restore", json={}).status_code == 409
    with SessionLocal() as db:
        acts = [a.action for a in db.scalars(select(AuditEvent).where(AuditEvent.claim_id == "CLM-RM1").order_by(AuditEvent.id))]
    assert acts.index("claim.removed") < acts.index("claim.restored")


def test_the_duplicate_check_skips_a_removed_claim(client):
    login(client, "hannah")
    for cid in ("CLM-RM2", "CLM-RM3"):
        new_claim(client, cid, policy_number="PN-RM-77", loss_date="2026-05-02")

    def found() -> set[str]:
        with SessionLocal() as db:
            rm2 = db.get(Claim, "CLM-RM2")
            return {d["claim_id"] for d in initial.duplicate_candidates(db, rm2, "PN-RM-77", date(2026, 5, 2), None)}

    assert "CLM-RM3" in found()
    assert client.post("/api/claims/CLM-RM3/remove", json={}).status_code == 200
    assert "CLM-RM3" not in found()


def test_only_roles_that_may_remove_can(client):
    login(client, "hannah")
    new_claim(client, "CLM-RM4")
    login(client, "olivia")  # auditor: read-only
    assert client.post("/api/claims/CLM-RM4/remove", json={}).status_code == 403
    login(client, "michael")  # claims manager
    assert client.post("/api/claims/CLM-RM4/remove", json={}).status_code == 200
    assert client.post("/api/claims/CLM-RM4/restore", json={}).status_code == 200


def test_a_step_that_is_running_blocks_removal(client):
    login(client, "hannah")
    new_claim(client, "CLM-RM5")
    with SessionLocal() as db:
        enqueue(db, "crosscheck", "CLM-RM5")
        run = Job(kind="extract", lane="gpu", claim_id="CLM-RM5", status="running", attempts=1)
        db.add(run)
        db.flush()
        db.add(JobLease(job_id=run.id, owner=runner.instance, pid=runner.pid, pid_started=runner.pid_started))
        db.commit()
    r = client.post("/api/claims/CLM-RM5/remove", json={})
    assert r.status_code == 409 and "running" in r.json()["detail"]
    assert steps("CLM-RM5") == ["queued", "running"]  # nothing changed
    assert client.get("/api/claims/CLM-RM5").status_code == 200


def test_startup_holds_a_step_an_older_server_queued_for_a_removed_claim(client):
    login(client, "hannah")
    new_claim(client, "CLM-RM6")
    assert client.post("/api/claims/CLM-RM6/remove", json={}).status_code == 200
    with SessionLocal() as db:  # older code queues without looking at the claim
        db.add(Job(kind="crosscheck", lane="cpu", claim_id="CLM-RM6", status="queued"))
        db.commit()
    from app.main import hold_removed_claims

    assert hold_removed_claims() == 1 and steps("CLM-RM6") == [HELD]
