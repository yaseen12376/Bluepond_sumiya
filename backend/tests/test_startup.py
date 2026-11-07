"""Startup re-check (app.main.recheck_open_claims): rules re-run only on claims they have already run on."""
from __future__ import annotations

from sqlalchemy import delete, func, select

from app.db import SessionLocal, init_db
from app.main import recheck_open_claims
from app.models import Claim, Job

RAN, RECORD = "CLM-RECHECK-RAN", "CLM-RECHECK-RECORD"


def test_startup_recheck_leaves_claims_without_a_rule_pass_alone():
    init_db()
    with SessionLocal() as db:
        # RAN has been through the rules before. RECORD is like a seeded portfolio claim: a status, no documents, no rule pass.
        db.add_all([Claim(id=RAN, status="in_review"), Claim(id=RECORD, status="settled")])
        db.add(Job(kind="crosscheck", lane="cpu", claim_id=RAN, status="done"))
        db.commit()
        before = db.scalar(select(func.max(Job.id)))
    try:
        recheck_open_claims()
        with SessionLocal() as db:
            queued = set(db.scalars(select(Job.claim_id).where(Job.id > before, Job.kind == "crosscheck")))
            assert RAN in queued
            assert RECORD not in queued
            assert db.get(Claim, RECORD).status == "settled"
    finally:  # other test modules drain every queued job, so leave none behind
        with SessionLocal() as db:
            db.execute(delete(Job).where((Job.id > before) | Job.claim_id.in_((RAN, RECORD))))
            db.execute(delete(Claim).where(Claim.id.in_((RAN, RECORD))))
            db.commit()
