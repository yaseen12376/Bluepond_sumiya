"""In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules) and gpu (one model call
at a time - the 4 GB GPU holds one model). Jobs run by priority (classification first, then extraction by document
type: FNOL, policy, estimates/invoices/reports, correspondence, other). The gpu lane keeps the model setup that is
loaded (model + text/vision) while a job for it is within AFFINITY priority steps of the most urgent one, so a batch
of uploads is classified together, then extracted together, with few model reloads.

Before each gpu job the GPU guard (services/gpu.py) makes room for the job's model at its planned placement; while it
cannot, the job waits and says why in its message (`_gpu_room`).

Restarts (Session A3, 14 Nov 2026): a claimed job gets a lease (`job_leases`: this runner's instance id, its process
and a heartbeat every HEARTBEAT_S). At start, and with every heartbeat, a server re-queues only running jobs that no
live server holds (`recover`): its own from before the restart, whose process is gone, or a dead server's. A job
another live server is working on is left alone. An interrupted run counts as an attempt, and the job says so; after
MAX_ATTEMPTS it fails instead of being run again, so a job that stops the server cannot loop. The model answers a job
had got are checkpointed (app/checkpoints.py), so it resumes at the call it had reached."""
from __future__ import annotations

import logging
import os
import threading
import traceback
import uuid
from datetime import timedelta

from sqlalchemy import delete, or_, select, update
from sqlalchemy.orm import Session

from app import checkpoints, gpu_lock
from app.db import SessionLocal, now
from app.models import Job, JobLease
from app.services import gpu

log = logging.getLogger("jobs")
HANDLERS: dict = {}
LANES = {"ingest": "cpu", "crosscheck": "cpu", "classify": "gpu", "extract": "gpu", "photo": "gpu", "second_opinion": "gpu"}
MAX_ATTEMPTS = 3
HEARTBEAT_S = 15.0
STALE_S = 120.0  # a lease without a heartbeat this long is a dead server's, even if its pid runs again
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


def _started(pid: int) -> float | None:
    try:
        import psutil

        return psutil.Process(pid).create_time()
    except Exception:  # noqa: BLE001 - psutil missing, or the process is gone
        return None


def _alive(pid: int | None, started: float | None) -> bool | None:
    """Whether the process still runs: the same pid with the same start time. None when it cannot be told."""
    if not pid:
        return False
    try:
        import psutil
    except ImportError:
        return None
    try:
        t = psutil.Process(pid).create_time()
    except psutil.NoSuchProcess:
        return False
    except psutil.Error:  # it exists, but this user may not inspect it
        return True
    return started is None or abs(t - started) < 2


class Runner:
    def __init__(self):
        self._stop = threading.Event()
        self._wake = {"cpu": threading.Event(), "gpu": threading.Event()}
        self.last_model: str | None = None
        self.last_setup: tuple | None = None
        self.current: dict[str, int | None] = {"cpu": None, "gpu": None}
        self.after_job = None  # callback(db, job) - workflow refresh
        self.started = False
        self.instance = uuid.uuid4().hex[:12]  # this server process; its leases carry it
        self.pid = os.getpid()
        self.pid_started = _started(self.pid)

    def start(self) -> None:
        if self.started:
            return
        with SessionLocal() as db:
            self.recover(db)
        for lane in ("cpu", "gpu"):
            threading.Thread(target=self._loop, args=(lane,), daemon=True, name=f"jobs-{lane}").start()
        threading.Thread(target=self._beat, daemon=True, name="jobs-heartbeat").start()
        self.started = True

    def held(self, lease: JobLease) -> bool:
        """Whether a live server holds the lease: this runner, or another whose process runs and whose heartbeat is
        fresh."""
        if lease.owner == self.instance:
            return True
        if _alive(lease.pid, lease.pid_started) is False:
            return False
        return lease.heartbeat_at is not None and (now() - lease.heartbeat_at).total_seconds() < STALE_S

    def recover(self, db: Session) -> list[int]:
        """Running jobs that no live server holds go back to the queue, or fail once they have used MAX_ATTEMPTS
        (each claim counts one). Returns their ids."""
        jobs = db.scalars(select(Job).where(Job.status == "running")).all()
        leases = {x.job_id: x for x in db.scalars(select(JobLease).where(JobLease.job_id.in_([j.id for j in jobs])))} if jobs else {}
        out = []
        for job in jobs:
            lease = leases.get(job.id)
            if lease is not None and self.held(lease):
                continue
            done = checkpoints.count(db, job.id)
            if (job.attempts or 0) >= MAX_ATTEMPTS:
                job.status, job.finished_at = "failed", now()
                job.message = f"Failed: the server stopped during each of its {job.attempts} attempts"[:300]
                checkpoints.drop(db, job.id)
                fail = HANDLERS.get(f"{job.kind}:failed")
                if fail:
                    fail(db, job)
            else:
                job.status, job.run_after = "queued", None
                job.message = (f"Re-queued: the server stopped during attempt {job.attempts} of {MAX_ATTEMPTS}"
                               + (f"; it resumes after its {done} finished model call(s)" if done else ""))[:300]
            if lease is not None:
                db.delete(lease)
            out.append(job.id)
            log.warning("job %s (%s): %s", job.id, job.kind, job.message)
        db.commit()
        return out

    def _beat(self) -> None:
        """Heartbeat for this runner's leases, and the same recovery as at start for jobs a dead server left."""
        while not self._stop.wait(HEARTBEAT_S):
            try:
                with SessionLocal() as db:
                    db.execute(update(JobLease).where(JobLease.owner == self.instance).values(heartbeat_at=now()))
                    db.commit()
                    self.recover(db)
            except Exception:  # noqa: BLE001
                log.exception("job heartbeat failed")

    def _release(self, db: Session, job_id: int, *, drop_checkpoints: bool) -> None:
        db.execute(delete(JobLease).where(JobLease.job_id == job_id))
        if drop_checkpoints:
            checkpoints.drop(db, job_id)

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
        if claimed:  # the lease is written with the claim, in one commit
            db.merge(JobLease(job_id=job.id, owner=self.instance, pid=self.pid, pid_started=self.pid_started,
                              claimed_at=now(), heartbeat_at=now()))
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
                    self._run(db, job, lane)
            except Exception:  # noqa: BLE001
                log.exception("job loop error")
                self._stop.wait(2.0)

    def _run(self, db: Session, job: Job, lane: str) -> None:
        """One claimed job to its end: done, back in the queue (an error with attempts left, or the server stopping
        while it waited for the GPU) or failed. Its lease goes with it; its checkpoints stay only for a retry."""
        self.current[lane] = job.id
        jid, claim_id = job.id, job.claim_id
        try:
            if lane == "gpu" and not self._gpu_room(db, job):
                # the server is stopping while the job waited for the GPU: it never ran, so it goes back to the
                # queue as it was (a hard stop leaves it to `recover`, where it counts as one attempt)
                job.status, job.attempts = "queued", max(0, (job.attempts or 1) - 1)
                job.message = "Queued: the server stopped while this job waited for the GPU"
                self._release(db, jid, drop_checkpoints=False)
                db.commit()
                return
            with checkpoints.bind(jid):
                HANDLERS[job.kind](db, job)
            job = db.get(Job, jid)
            job.status, job.finished_at = "done", now()
            job.message = job.message if job.message and job.message != "Running" else "Done"
            self._release(db, jid, drop_checkpoints=True)
            db.commit()
        except Exception as e:  # noqa: BLE001
            db.rollback()
            log.exception("job %s failed", jid)
            job = db.get(Job, jid)
            job.error = traceback.format_exc()[-3000:]
            if job.attempts < MAX_ATTEMPTS:  # the retry resumes from the answers checkpointed so far
                job.status, job.run_after = "queued", now() + timedelta(seconds=15 * 2 ** job.attempts)
                job.message = f"Retrying after error: {e}"[:300]
                self._release(db, jid, drop_checkpoints=False)
            else:
                job.status, job.finished_at, job.message = "failed", now(), f"Failed: {e}"[:300]
                self._release(db, jid, drop_checkpoints=True)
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


runner = Runner()
