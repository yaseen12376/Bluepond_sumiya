"""In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules) and gpu (one model call
at a time - the 4 GB GPU holds one model). The gpu lane prefers jobs for the model already loaded, so a
batch of uploads is classified together, then extracted together, without model reloads."""
from __future__ import annotations

import logging
import threading
import traceback
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.db import SessionLocal, now
from app.models import Job

log = logging.getLogger("jobs")
HANDLERS: dict = {}
LANES = {"ingest": "cpu", "crosscheck": "cpu", "classify": "gpu", "extract": "gpu", "photo": "gpu", "second_opinion": "gpu"}
MAX_ATTEMPTS = 3


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


def enqueue(db: Session, kind: str, claim_id: str, document_id: str | None = None, model: str | None = None,
            payload: dict | None = None, priority: int = 5, dedupe: bool = True, message: str | None = None) -> Job:
    if dedupe:
        q = select(Job).where(Job.kind == kind, Job.claim_id == claim_id, Job.status == "queued")
        q = q.where(Job.document_id == document_id) if document_id else q.where(Job.document_id.is_(None))
        existing = db.scalars(q).first()
        if existing:
            return existing
    j = Job(kind=kind, lane=LANES[kind], claim_id=claim_id, document_id=document_id, model=model, payload=payload,
            priority=priority, message=message or "Queued")
    db.add(j)
    runner.wake(LANES[kind])
    return j


class Runner:
    def __init__(self):
        self._stop = threading.Event()
        self._wake = {"cpu": threading.Event(), "gpu": threading.Event()}
        self.last_model: str | None = None
        self.current: dict[str, int | None] = {"cpu": None, "gpu": None}
        self.after_job = None  # callback(db, job) - workflow refresh
        self.started = False

    def start(self) -> None:
        if self.started:
            return
        with SessionLocal() as db:
            db.execute(update(Job).where(Job.status == "running").values(status="queued", message="Re-queued after restart"))
            db.commit()
        for lane in ("cpu", "gpu"):
            threading.Thread(target=self._loop, args=(lane,), daemon=True, name=f"jobs-{lane}").start()
        self.started = True

    def stop(self) -> None:
        self._stop.set()
        for e in self._wake.values():
            e.set()

    def wake(self, lane: str | None = None) -> None:
        for name, e in self._wake.items():
            if lane in (None, name):
                e.set()

    def _next(self, db: Session, lane: str) -> Job | None:
        q = (select(Job).where(Job.status == "queued", Job.lane == lane, or_(Job.run_after.is_(None), Job.run_after <= now()))
             .order_by(Job.priority, Job.id).limit(50))
        jobs = db.scalars(q).all()
        if not jobs:
            return None
        top = [j for j in jobs if j.priority == jobs[0].priority]
        job = next((j for j in top if lane == "gpu" and j.model and j.model == self.last_model), top[0])
        # Claim with a conditional update so a second server on the same database never runs the job twice
        claimed = db.execute(update(Job).where(Job.id == job.id, Job.status == "queued").values(
            status="running", started_at=now(), attempts=Job.attempts + 1, message="Running")).rowcount
        db.commit()
        if not claimed:
            return None
        db.refresh(job)
        return job

    def _loop(self, lane: str) -> None:
        while not self._stop.is_set():
            try:
                with SessionLocal() as db:
                    job = self._next(db, lane)
                    if not job:
                        self._wake[lane].wait(2.0)
                        self._wake[lane].clear()
                        continue
                    self.current[lane] = job.id
                    jid, claim_id = job.id, job.claim_id
                    try:
                        HANDLERS[job.kind](db, job)
                        job = db.get(Job, jid)
                        job.status, job.finished_at = "done", now()
                        job.message = job.message if job.message and job.message != "Running" else "Done"
                        db.commit()
                    except Exception as e:  # noqa: BLE001
                        db.rollback()
                        log.exception("job %s failed", jid)
                        job = db.get(Job, jid)
                        job.error = traceback.format_exc()[-3000:]
                        if job.attempts < MAX_ATTEMPTS:
                            job.status, job.run_after = "queued", now() + timedelta(seconds=15 * 2 ** job.attempts)
                            job.message = f"Retrying after error: {e}"[:300]
                        else:
                            job.status, job.finished_at, job.message = "failed", now(), f"Failed: {e}"[:300]
                            fail = HANDLERS.get(f"{job.kind}:failed")
                            if fail:
                                fail(db, job)
                        db.commit()
                    finally:
                        self.current[lane] = None
                        if lane == "gpu":
                            self.last_model = job.model
                    if self.after_job:
                        try:
                            self.after_job(db, claim_id)
                            db.commit()
                        except Exception:  # noqa: BLE001
                            db.rollback()
                            log.exception("after_job hook failed")
            except Exception:  # noqa: BLE001
                log.exception("job loop error")
                self._stop.wait(2.0)


runner = Runner()
