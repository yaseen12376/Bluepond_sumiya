"""Removing a claim from the workbench, and restoring it (19 Nov 2026, at the user's request).

A removed claim leaves the claims list, the dashboard, the command palette, reports and the duplicate check, and its
page and actions answer 410 (api/common.get_claim). Its queued steps are held (job status `held`): no lane picks them, the machine-wide GPU lock does not
count them, and a step queued for the claim later is held from the start (`jobs.enqueue`). Nothing is deleted. Its
documents, pages, AI outputs, findings and audit trail stay, so Restore brings it back as it was and queues its held
steps again. The PRD (§10, Retention) leaves deletion to a retention policy, which this MVP does not have yet.
Removal and restore are audited (`claim.removed`, `claim.restored`).

A step that a live server is running on the claim blocks removal (409) until it finishes.

Delete permanently (`purge`, 26 Nov 2026, the testing super admin only): the claim's rows go, in foreign-key order, and
so do its derived page images, its reports and each original file no other document still points to (originals are
stored once per content hash). The audit trail stays (append-only), with a `claim.deleted` event holding the counts, and
the claim's number is never given out again (api/claims.create_claim)."""
from __future__ import annotations

import logging
import shutil

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import now
from app.models import (
    AIOutput,
    Approval,
    Calculation,
    CallCheckpoint,
    Claim,
    Correction,
    Decision,
    Document,
    Finding,
    Job,
    JobLease,
    Page,
    Payment,
    Stage,
    User,
)
from app.services import audit
from app.services.jobs import HELD, HELD_MSG, runner

log = logging.getLogger(__name__)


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


def purge(db: Session, claim: Claim, user: User, reason: str | None = None) -> dict:
    """Delete the claim permanently: its rows now, its files once the caller has committed (`drop_files` with the
    returned "files"). The audit trail is kept. A step that a live server is running on the claim blocks it (409), as
    for removal. The caller commits."""
    cid = claim.id
    # the queued steps first: once they are held no runner can start one, so the check below sees every step that runs
    db.execute(update(Job).where(Job.claim_id == cid, Job.status == "queued").values(status=HELD, message=HELD_MSG))
    running = db.scalars(select(Job).where(Job.claim_id == cid, Job.status == "running")).all()
    leases = {x.job_id: x for x in db.scalars(select(JobLease).where(JobLease.job_id.in_([j.id for j in running])))} if running else {}
    if any(job.id in leases and runner.held(leases[job.id]) for job in running):
        db.rollback()
        raise HTTPException(409, f"A step is running on {cid}. Delete the claim once it finishes.")
    docs = list(db.scalars(select(Document).where(Document.claim_id == cid)))
    doc_ids = [d.id for d in docs] or [""]
    job_ids = list(db.scalars(select(Job.id).where(Job.claim_id == cid))) or [-1]
    before = {"status": claim.status, "removed": bool(claim.removed_at), "locked": claim.locked, "documents": len(docs)}
    n: dict[str, int] = {}

    def gone(name: str, stmt) -> None:
        n[name] = db.execute(stmt.execution_options(synchronize_session=False)).rowcount or 0

    outs = select(AIOutput.id).where(or_(AIOutput.claim_id == cid, AIOutput.document_id.in_(doc_ids)))
    gone("call_checkpoints", delete(CallCheckpoint).where(CallCheckpoint.job_id.in_(job_ids)))
    gone("job_leases", delete(JobLease).where(JobLease.job_id.in_(job_ids)))
    gone("jobs", delete(Job).where(Job.claim_id == cid))
    gone("corrections", delete(Correction).where(or_(Correction.claim_id == cid, Correction.ai_output_id.in_(outs))))
    gone("ai_outputs", delete(AIOutput).where(or_(AIOutput.claim_id == cid, AIOutput.document_id.in_(doc_ids))))
    gone("approvals", delete(Approval).where(Approval.claim_id == cid))
    gone("calculations", delete(Calculation).where(Calculation.claim_id == cid))
    gone("payments", delete(Payment).where(Payment.claim_id == cid))
    gone("decisions", delete(Decision).where(Decision.claim_id == cid))
    gone("findings", delete(Finding).where(Finding.claim_id == cid))
    gone("pages", delete(Page).where(Page.document_id.in_(doc_ids)))
    gone("documents", delete(Document).where(Document.claim_id == cid))
    gone("stages", delete(Stage).where(Stage.claim_id == cid))
    db.expunge(claim)  # its stages and documents are already deleted: the row itself goes without the ORM cascade
    gone("claims", delete(Claim).where(Claim.id == cid))

    files = [f"derived/{d.id}" for d in docs] + [f"reports/{cid}"]
    kept = 0
    for rel in sorted({d.storage_path for d in docs if d.storage_path}):
        if db.scalar(select(func.count()).select_from(Document).where(Document.storage_path == rel)):
            kept += 1  # another claim's document holds the same file (stored once per content hash)
        else:
            files.append(rel)
    named = db.scalar(select(func.count()).select_from(Document).where(Document.duplicate_of.in_(doc_ids))) or 0
    rows = {k: v for k, v in n.items() if v}
    audit.record(db, "claim.deleted", user=user, claim_id=cid, entity="claim", entity_id=cid, before=before,
                 after={"deleted": True, "rows": rows, "file_paths": len(files), "originals_kept_for_other_claims": kept,
                        "other_documents_naming_these_as_original": named},
                 reason=_reason(reason))
    return {"id": cid, "rows": rows, "files": files, "originals_kept": kept}


def drop_files(rels: list[str]) -> int:
    """Delete a purged claim's files (paths relative to the storage folder) once its rows are committed. A path that
    leaves the storage folder is skipped. Returns how many paths were removed."""
    root = settings.storage_dir.resolve()
    done = 0
    for rel in rels:
        p = (settings.storage_dir / rel).resolve()
        if root not in p.parents:
            continue
        try:
            if p.is_dir():
                shutil.rmtree(p)
            elif p.exists():
                p.unlink()
            else:
                continue
            done += 1
        except OSError as e:  # a file held open elsewhere (Windows) stays behind; the rows are already gone
            log.warning("Could not delete %s: %s", rel, e)
    return done
