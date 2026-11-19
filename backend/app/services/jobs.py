"""In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules) and gpu (one model call
at a time - the 4 GB GPU holds one model). Jobs run by priority (classification first, then extraction by document
type: FNOL, policy, estimates/invoices/reports, correspondence, other). The gpu lane keeps the model setup that is
loaded (model + text/vision) while a job for it is within AFFINITY priority steps of the most urgent one, so a batch
of uploads is classified together, then extracted together, with few model reloads.

Before each gpu job the GPU guard (services/gpu.py) makes room for the job's model at its planned placement; while it
cannot, the job waits and says why in its message (`_gpu_room`)."""
from __future__ import annotations

import logging
import threading
import traceback
from datetime import timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app import gpu_lock
from app.db import SessionLocal, now
from app.models import Job
from app.services import gpu

log = logging.getLogger("jobs")
HANDLERS: dict = {}
LANES = {"ingest": "cpu", "crosscheck": "cpu", "classify": "gpu", "extract": "gpu", "photo": "gpu", "second_opinion": "gpu",
         "evidence": "cpu"}
MAX_ATTEMPTS = 3
CLASSIFY_PRIORITY = 1
TYPE_PRIORITY = {"fnol": 2, "policy": 3, "estimate": 4, "invoice": 4, "adjuster_report": 4, "engineering_report": 4,
                 "correspondence": 5, "sov": 3, "photo": 6, "other": 7}
AFFINITY = 2  # keep the loaded model setup for a job at most this many priority steps behind the most urgent one


def priority_for(doc_type: str | None) -> int:
    return TYPE_PRIORITY.get(doc_type or "", 5)


def setup_of(job: Job) -> tuple:
    """What the GPU must hold for this job: the model and whether its calls carry images (forced layers can differ)."""
    return job.model, (job.payload or {}).get("setup")


def pick(jobs: list[Job], lane: str, last_setup: tuple | None) -> Job:
    """`jobs` are queued and sorted by (priority, id). The most urgent runs first, except that the gpu lane keeps the
    loaded model setup while a job for it is at most AFFINITY priority steps behind (no reload for a small detour)."""
    if lane == "gpu" and last_setup:
        near = [j for j in jobs if j.priority <= jobs[0].priority + AFFINITY and j.model and setup_of(j) == last_setup]
        if near:
            return near[0]
    return jobs[0]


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
        self.last_setup: tuple | None = None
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
        job = pick(jobs, lane, self.last_setup)
        # Claim with a conditional update so a second server on the same database never runs the job twice
        claimed = db.execute(update(Job).where(Job.id == job.id, Job.status == "queued").values(
            status="running", started_at=now(), attempts=Job.attempts + 1, message="Running")).rowcount
        db.commit()
        if not claimed:
            return None
        db.refresh(job)
        return job

    def _gpu_room(self, db: Session, job: Job) -> bool:
        """Before a gpu job: the GPU guard makes room for the job's model at its planned placement. While it cannot,
        the job waits, its message saying why ("Waiting for GPU memory: ..."), until there is room, someone clicks Run
        anyway, GPU_WAIT_MAX_S passes, or the server stops (False: the job stays claimed and is re-queued at the next
        start). A failing guard never fails the job: it runs as it would have without the guard."""
        if not job.model or not gpu.enabled():
            return True
        gpu_lock.wait_turn()  # another session's measurement first: never unload its model from under it
        waited = False
        while not self._stop.is_set():
            try:
                v = gpu.ensure(job.model)
            except Exception:  # noqa: BLE001
                log.exception("gpu guard failed; job %s runs without it", job.id)
                return True
            if v.ok:
                if waited:  # its time starts now, not while it waited
                    job.started_at, job.message = now(), "Running"
                    db.commit()
                return True
            if job.message != v.reason[:300]:
                job.message = v.reason[:300]
                db.commit()
            waited = True
            self._wake["gpu"].wait(gpu.POLL_S)  # Run anyway (api/system.py) wakes the lane at once
            self._wake["gpu"].clear()
        return False

    def _loop(self, lane: str) -> None:
        while not self._stop.is_set():
            try:
                with SessionLocal() as db:
                    job = self._next(db, lane)
                    if not job:
                        if lane == "gpu":
                            gpu.end_batch()  # the queue ran dry: a Run anyway lasts for one batch
                        self._wake[lane].wait(2.0)
                        self._wake[lane].clear()
                        continue
                    self.current[lane] = job.id
                    jid, claim_id = job.id, job.claim_id
                    try:
                        if lane == "gpu" and not self._gpu_room(db, job):
                            continue  # the server is stopping: the job is re-queued at the next start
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
                            self.last_model, self.last_setup = job.model, setup_of(job)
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
