"""This machine's local AI: the GPU guard's state for the header's GPU panel, Run anyway, and an administrator's Close
for an app that holds GPU memory (services/gpu.py)."""
from __future__ import annotations

from ipaddress import ip_address
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.services import audit, gpu
from app.services.auth import current_user, require
from app.services.jobs import runner

router = APIRouter(prefix="/api/system", tags=["system"])


def _loopback(host: str | None) -> bool:
    if not host:
        return False
    if host == "localhost":
        return True
    try:
        return ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def same_origin(request: Request) -> None:
    """These actions touch this machine, so they are accepted only from the app's own pages: no Origin header (not a
    browser), the same host and port, or a loopback page talking to a loopback server (the Vite dev proxy)."""
    origin = request.headers.get("origin")
    if not origin:
        return
    o = urlsplit(origin)
    if o.netloc and o.netloc == request.headers.get("host"):
        return
    if _loopback(o.hostname) and _loopback(request.url.hostname):
        return
    raise HTTPException(403, "This action is only accepted from the app's own pages")


@router.get("/gpu")
def gpu_status(user: User = Depends(current_user)):
    """The guard's state plus the apps holding GPU memory (read from the performance counters, cached 8 s)."""
    return gpu.status()


@router.post("/gpu/run-anyway")
def run_anyway(request: Request, db: Session = Depends(get_db), user: User = Depends(require("job.retry"))):
    """Let the waiting GPU jobs of this batch run now, with Ollama's own placement (slower)."""
    same_origin(request)
    before = gpu.status(include_holders=False)
    out = gpu.run_anyway(user.name)
    audit.record(db, "gpu.run_anyway", user=user, entity="gpu", entity_id=(before.get("model") or "")[:60] or None,
                 before={k: before.get(k) for k in ("state", "free_mb", "need_mb")},
                 reason="Run anyway (slower): the batch runs without waiting for GPU memory")
    db.commit()
    runner.wake("gpu")
    return out


class CloseApp(BaseModel):
    pid: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=120)


@router.post("/gpu/close")
def close_app(body: CloseApp, request: Request, user: User = Depends(require("admin.manage"))):
    """An administrator closes one listed app that holds GPU memory. Protected processes are refused, and so is a pid
    whose name changed since it was listed. The close is in the audit trail (gpu.app_closed)."""
    same_origin(request)
    r = gpu.manual_close(body.pid, body.name, user)
    if not r.get("ok"):
        raise HTTPException(409, r.get("error") or "The app could not be closed")
    runner.wake("gpu")
    return {**r, "status": gpu.status()}
