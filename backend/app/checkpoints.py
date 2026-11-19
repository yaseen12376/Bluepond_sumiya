"""Call checkpoints (Session A3, 14 Nov 2026): every model answer a running job gets is stored the moment it arrives
(`call_checkpoints`, one row per job and request), so a job cut short by a server restart, or retried after an
error, resumes at the call it had reached. The calls it had finished are answered from their rows, not by the GPU.

The job runner binds the job it runs to its thread (`bind`). providers/ollama.py looks each request up before it
calls the model (`get`) and stores the answer after (`put`). A request is known by a hash of everything that shapes
the answer (model, prompts, schema, images, output budget), never by its GPU placement, so a resumed job reuses an
answer only for the very same request; a cut-off answer is stored as it came, and the follow-up it led to is the
same request again. Rows go when the job ends (services/jobs.py). Calls made outside a job (evals, scripts) are
never checkpointed. Storing is best effort: a failed read or write never fails the call."""
from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import threading

from sqlalchemy import delete, func, select

log = logging.getLogger(__name__)
_local = threading.local()


def current() -> int | None:
    """The job bound to this thread, or None."""
    return getattr(_local, "job_id", None)


@contextlib.contextmanager
def bind(job_id: int | None):
    prev = current()
    _local.job_id = job_id
    try:
        yield
    finally:
        _local.job_id = prev


def key(*, model: str, system: str, prompt: str, schema: dict, images: list[bytes] | None, task: str,
        num_predict: int | None) -> str:
    req = {"model": model, "system": system, "prompt": prompt, "schema": schema, "task": task, "num_predict": num_predict,
           "images": [hashlib.sha256(b).hexdigest() for b in images or []]}
    return hashlib.sha256(json.dumps(req, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def get(k: str) -> tuple[dict, dict] | None:
    """The stored answer to request `k` in the bound job, or None."""
    jid = current()
    if jid is None:
        return None
    from app.db import SessionLocal
    from app.models import CallCheckpoint

    try:
        with SessionLocal() as s:
            row = s.scalars(select(CallCheckpoint).where(CallCheckpoint.job_id == jid, CallCheckpoint.key == k)
                            .order_by(CallCheckpoint.id).limit(1)).first()
            return (row.data or {}, row.meta or {}) if row else None
    except Exception:  # noqa: BLE001
        log.exception("checkpoint lookup failed (job %s)", jid)
        return None


def put(k: str, data: dict, meta: dict) -> None:
    """Store the answer to request `k` for the bound job, from its own short session (the job's is idle meanwhile)."""
    jid = current()
    if jid is None:
        return
    from app.db import SessionLocal
    from app.models import CallCheckpoint

    try:
        with SessionLocal() as s:
            s.add(CallCheckpoint(job_id=jid, key=k, task=meta.get("task"), data=data, meta=meta))
            s.commit()
    except Exception:  # noqa: BLE001
        log.exception("checkpoint write failed (job %s)", jid)


def count(db, job_id: int) -> int:
    from app.models import CallCheckpoint

    return db.scalar(select(func.count()).select_from(CallCheckpoint).where(CallCheckpoint.job_id == job_id)) or 0


def drop(db, job_id: int) -> None:
    """Delete a job's checkpoints, in the caller's session (committed with the job's end)."""
    from app.models import CallCheckpoint

    db.execute(delete(CallCheckpoint).where(CallCheckpoint.job_id == job_id))
