"""Removing a claim from the workbench, and restoring it (19 Nov 2026, at the user's request).

A removed claim leaves the claims list, the dashboard, the command palette, reports and the duplicate check, and its
page and actions answer 410 (api/common.get_claim). Its queued steps are held (job status `held`): no lane picks them, the machine-wide GPU lock does not
count them, and a step queued for the claim later is held from the start (`jobs.enqueue`). Nothing is deleted. Its
documents, pages, AI outputs, findings and audit trail stay, so Restore brings it back as it was and queues its held
steps again. The PRD (§10, Retention) leaves deletion to a retention policy, which this MVP does not have yet.
Removal and restore are audited (`claim.removed`, `claim.restored`).

A step that a live server is running on the claim blocks removal (409) until it finishes."""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.db import now
from app.models import Claim, Job, JobLease, User
from app.services import audit
from app.services.jobs import HELD, HELD_MSG, runner


def live():
    """Ids of the claims that are not removed, as a subquery for `in_`."""
    return select(Claim.id).where(Claim.removed_at.is_(None))


def _reason(reason: str | None) -> str | None:
    return (reason or "").strip()[:240] or None


def remove(db: Session, claim: Claim, user: User | None, reason: str | None = None) -> dict:
    """Hide the claim and hold its steps. The caller commits."""
    if claim.removed_at:
        raise HTTPException(409, f"Claim {claim.id} is already removed")
    # the queued steps first: once they are held no runner can start one, so the check below sees every step that runs
    held = db.execute(update(Job).where(Job.claim_id == claim.id, Job.status == "queued")
                      .values(status=HELD, message=HELD_MSG)).rowcount
    running = db.scalars(select(Job).where(Job.claim_id == claim.id, Job.status == "running")).all()
    leases = {x.job_id: x for x in db.scalars(select(JobLease).where(JobLease.job_id.in_([j.id for j in running])))} if running else {}
    if any(job.id in leases and runner.held(leases[job.id]) for job in running):
        db.rollback()
        raise HTTPException(409, f"A step is running on {claim.id}. Remove the claim once it finishes.")
    for job in running:  # left 'running' by a server that stopped: held with the rest (its checkpoints stay)
        job.status, job.message = HELD, HELD_MSG
    if running:
        db.execute(delete(JobLease).where(JobLease.job_id.in_([j.id for j in running])))
    n = held + len(running)
    why = _reason(reason)
    audit.record(db, "claim.removed", user=user, claim_id=claim.id, entity="claim", entity_id=claim.id,
                 before={"removed": False, "status": claim.status}, after={"removed": True, "steps_held": n}, reason=why)
    claim.removed_at, claim.removed_by, claim.removed_reason = now(), user.id if user else None, why
    return {"id": claim.id, "steps_held": n}


def restore(db: Session, claim: Claim, user: User | None, reason: str | None = None) -> dict:
    """Bring the claim back and queue its held steps again. The caller commits, then wakes the runner."""
    if not claim.removed_at:
        raise HTTPException(409, f"Claim {claim.id} is not removed")
    queued = db.execute(update(Job).where(Job.claim_id == claim.id, Job.status == HELD)
                        .values(status="queued", message="Queued again: the claim was restored")).rowcount
    was = {"removed": True, "removed_at": claim.removed_at.isoformat(), "removed_by": claim.removed_by}
    audit.record(db, "claim.restored", user=user, claim_id=claim.id, entity="claim", entity_id=claim.id, before=was,
                 after={"removed": False, "steps_queued": queued}, reason=_reason(reason))
    claim.removed_at = claim.removed_by = claim.removed_reason = None
    return {"id": claim.id, "steps_queued": queued}


def hold_strays(db: Session) -> int:
    """Hold queued steps of removed claims. A server on older code, without the hold in `jobs.enqueue`, may have
    queued them. Runs at startup, before the runner starts. The caller commits."""
    removed = select(Claim.id).where(Claim.removed_at.is_not(None))
    return db.execute(update(Job).where(Job.status == "queued", Job.claim_id.in_(removed))
                      .values(status=HELD, message=HELD_MSG).execution_options(synchronize_session=False)).rowcount
