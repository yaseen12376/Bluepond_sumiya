from __future__ import annotations

import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import auth, claims, documents, reports, review, settlement, stages
from app.config import settings
from app.db import init_db
from app.services import pipeline  # noqa: F401  (registers job handlers)
from app.services import workflow
from app.services.jobs import runner
from app.vision.providers.ollama import provider

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def recheck_open_claims() -> int:
    """Queue a rule pass for every open claim the rules have already run on, so its stored findings match the rule code
    that is running after an update. A claim with no rule pass yet has no findings to update; its first pass comes from
    the document pipeline. Checking it here would give it a missing-document finding for every document type and
    overwrite its status, as happened to the seeded portfolio records, which have no documents."""
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import Claim, Job
    from app.services.jobs import enqueue

    with SessionLocal() as db:
        checked = select(Job.claim_id).where(Job.kind == "crosscheck")
        ids = list(db.scalars(select(Claim.id).where(Claim.locked.is_(False), Claim.id.in_(checked))))
        for cid in ids:
            enqueue(db, "crosscheck", cid, message="Re-running rules after an update")
        db.commit()
    runner.wake("cpu")
    return len(ids)


def hosted_demo_start() -> None:
    """Hosted demo cold start (config.HOSTED_DEMO): tables up to date, and every demo user signs in with DEMO_PASSWORD.
    The bundle carries no password hashes, so without DEMO_PASSWORD nobody can sign in."""
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import User
    from app.services.auth import hash_password

    init_db()
    runner.after_job = workflow.refresh  # also set by lifespan; set here in case the host skips lifespan events
    h = hash_password(settings.demo_password) if settings.demo_password else "!"
    with SessionLocal() as db:
        for u in db.scalars(select(User)):
            u.password_hash = h
        db.commit()


if settings.hosted_demo:
    hosted_demo_start()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    runner.after_job = workflow.refresh
    if settings.run_jobs:
        runner.start()
        recheck_open_claims()
    yield
    runner.stop()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
for r in (auth.router, claims.router, documents.router, review.router, stages.router, settlement.router, reports.router):
    app.include_router(r)

UPLOADS = re.compile(r"^/api/(claims/[^/]+/documents|documents/[^/]+/reprocess)$")
HOSTED_OFF = "Uploads and AI processing are off in this hosted demo. They run on the local install."

if settings.hosted_demo:
    @app.middleware("http")
    async def hosted_demo_guard(request: Request, call_next):
        """No uploads or model work in the hosted demo. The rule passes a change queues run before the answer goes out,
        because the function is frozen once it has answered."""
        if request.method == "POST" and UPLOADS.match(request.url.path):
            return JSONResponse({"detail": HOSTED_OFF}, status_code=403)
        response = await call_next(request)
        if request.method in ("POST", "PATCH", "PUT", "DELETE"):
            await run_in_threadpool(runner.drain, "cpu", {"crosscheck"})
        return response


@app.get("/api/health")
def health():
    lanes = dict(runner.current)
    out = {"ok": True, "hosted_demo": settings.hosted_demo,
           "jobs": {"running": sum(1 for v in lanes.values() if v), "lanes": lanes, "last_model": runner.last_model},
           "models": {"extract": settings.model_extract, "fast": settings.model_fast, "photo": settings.model_photo,
                      "text": settings.model_text, "vision": settings.model_vision,
                      "second": settings.model_second, "second_opinion": settings.second_opinion}}
    if settings.hosted_demo:
        return {**out, "ollama": {"ok": False, "error": HOSTED_OFF}}
    return {**out, "ollama": provider.health(), "gpu": provider.gpu_status()}


INDEX = settings.static_dir / "index.html"
if (settings.static_dir / "assets").exists():
    app.mount("/assets", StaticFiles(directory=settings.static_dir / "assets"), name="assets")


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
def spa(path: str, request: Request):
    if path.startswith(("api/", "files/")):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    f = settings.static_dir / path
    if path and f.is_file() and settings.static_dir.resolve() in f.resolve().parents:
        return FileResponse(f)
    if "." in path.rsplit("/", 1)[-1]:  # a missing file (favicon.ico, robots.txt), not an app route
        return JSONResponse({"detail": "Not found"}, status_code=404)
    if INDEX.exists():
        return FileResponse(INDEX, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "UI not built yet: cd frontend && npm run build"}, status_code=503)
