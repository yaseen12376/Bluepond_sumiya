from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import auth, brief, claims, documents, evidence, reports, review, settlement, stages, system
from app.api import adjuster, audit, estimate, intake, leadership, sol, standards, workbench  # PRD v2.1 modules
from app.api import discrepancies  # disc-v1: the Supporting page's discrepancies to decide (1 Dec 2026)
from app.api import rooms  # rooms-v1: the Estimate > Rooms tab (2 Dec 2026; ROOMS, off by default)
from app.api import modules as modules_api  # modules-v1: Admin > Modules (6 Dec 2026)
from app.api import rulechecks  # Estimate > Rule Checks (the client's prototype, 7 Dec 2026)
from app.compress import JSONGzip
from app.config import settings
from app.db import init_db
from app.services import gpu, model_roles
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
        ids = list(db.scalars(select(Claim.id).where(Claim.locked.is_(False), Claim.removed_at.is_(None), Claim.id.in_(checked))))
        for cid in ids:
            enqueue(db, "crosscheck", cid, message="Re-running rules after an update")
        db.commit()
    runner.wake("cpu")
    return len(ids)


def hold_removed_claims() -> int:
    """Hold queued steps of removed claims before the runner starts (services/removal.hold_strays)."""
    from app.db import SessionLocal
    from app.services import removal

    with SessionLocal() as db:
        n = removal.hold_strays(db)
        db.commit()
    return n


def ensure_super_admin() -> str:
    """Create, update or turn off the testing super admin (services/auth.ensure_super_admin, SUPERADMIN in .env)."""
    from app.db import SessionLocal
    from app.services.auth import ensure_super_admin as ensure, ensure_test_admin

    with SessionLocal() as db:
        state = ensure(db)
        test = ensure_test_admin(db)  # the "test" demo login: same powers, same switch, TESTADMIN_PASSWORD
        db.commit()
    if state not in ("off", "ready"):
        logging.getLogger("app.auth").warning("Super admin: %s", state)
    if test not in ("off", "ready"):
        logging.getLogger("app.auth").warning("Test admin: %s", test)
    return state


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    from app.db import SessionLocal
    from app.modules import registry

    with SessionLocal() as db:  # modules-v1: Admin > Modules choices, before any job or the mailbox reads a switch
        moved = registry.apply(db)
    if moved:
        logging.getLogger("app.modules").info("Admin > Modules: %s", ", ".join(f"{k}={os.environ[k]}" for k in moved))
    if settings.db_mirror == "mongo":  # Track C step 2: a copy of every table in Mongo; SQLite stays the database
        from app.services import mirror

        mirror.start()
    ensure_super_admin()
    hold_removed_claims()
    runner.after_job = workflow.refresh
    if settings.run_jobs:
        runner.start()
        recheck_open_claims()
        from app.modules.intake import mailbox  # PRD v2.1 §7.1 email intake (MAILBOX_POLL=off disables the thread)

        mailbox.start()
    yield
    if settings.run_jobs:
        from app.modules.intake import mailbox

        mailbox.stop()
    runner.stop()
    if settings.db_mirror == "mongo":
        from app.services import mirror

        mirror.stop()  # the last commits' copy, if Mongo answers in time; the next start's full sync covers the rest


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(JSONGzip)  # JSON only, when the browser accepts gzip (app/compress.py)
for r in (auth.router, claims.router, documents.router, review.router, stages.router, settlement.router, reports.router,
          system.router, evidence.router, brief.router, intake.router, workbench.router, leadership.router,
          audit.router, adjuster.router, estimate.router, sol.router, standards.router, discrepancies.router, rooms.router,
          modules_api.router, rulechecks.router):
    app.include_router(r)


@app.get("/api/health")
def health():
    lanes = dict(runner.current)
    return {"ok": True, "ollama": provider.health(), "gpu": provider.gpu_status(), "guard": gpu.status(include_holders=False),
            "jobs": {"running": sum(1 for v in lanes.values() if v), "lanes": lanes, "last_model": runner.last_model,
                     "paused": not runner.started},
            "models": {"extract": settings.model_extract, "fast": settings.model_fast, "photo": settings.model_photo,
                       "text": settings.model_text, "vision": settings.model_vision,
                       "second": settings.model_second, "second_opinion": settings.second_opinion},
            "model_jobs": model_roles.roles()}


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
