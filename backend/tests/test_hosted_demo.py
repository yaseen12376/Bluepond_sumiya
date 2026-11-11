"""Hosted (Vercel) demo mode: config.HOSTED_DEMO. Each check runs in a fresh interpreter, since the mode is read once
at import time and this test session's own settings point at the test database."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
PASSWORD = "hosted-test-pass"

SCRIPT = r"""
import json, sys
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Document, Job
from app.services.jobs import enqueue

out = {"data_dir": str(settings.data_dir), "db_url": settings.db_url}
with TestClient(app) as c:
    out["health"] = c.get("/api/health").json()
    out["bad_login"] = c.post("/api/auth/login", json={"username": "sam", "password": "wrong"}).status_code
    out["login"] = c.post("/api/auth/login", json={"username": "sam", "password": sys.argv[1]}).status_code
    out["claims"] = len(c.get("/api/claims").json())
    with SessionLocal() as db:
        doc = db.scalars(select(Document).where(Document.page_count > 0)).first()
        out["page"] = c.get(f"/files/documents/{doc.id}/pages/1").status_code
        up = c.post(f"/api/claims/{doc.claim_id}/documents", files={"files": ("a.pdf", b"%PDF-1.4", "application/pdf")})
        out["upload"], out["upload_detail"] = up.status_code, up.json().get("detail")
        out["reprocess"] = c.post(f"/api/documents/{doc.id}/reprocess").status_code
        job = enqueue(db, "crosscheck", doc.claim_id, message="queued by the test")
        db.commit()
        jid = job.id
    c.post("/api/auth/logout")  # any change: queued rule passes run before its answer
    with SessionLocal() as db:
        out["job"] = db.get(Job, jid).status
print("RESULT" + json.dumps(out))
"""


def run(tmp_path: Path, **env: str) -> subprocess.CompletedProcess:
    e = {k: v for k, v in os.environ.items() if k not in ("STORAGE_DIR", "STATIC_DIR")}
    # DATABASE_URL (the test database) stays set: the hosted demo must ignore it and use its own copy
    e.update(HOSTED_DEMO="on", DEMO_RUNTIME_DIR=str(tmp_path), **env)
    return subprocess.run([sys.executable, "-c", SCRIPT, PASSWORD], cwd=BACKEND, env=e, capture_output=True, text=True,
                          timeout=300)


@pytest.mark.skipif(not (BACKEND / "demo_bundle" / "app.db").exists(), reason="no demo bundle built")
def test_hosted_demo_serves_the_bundle_read_only(tmp_path):
    p = run(tmp_path, APP_SECRET="test-secret-for-the-hosted-demo-mode-0123456789", DEMO_PASSWORD=PASSWORD)
    assert p.returncode == 0, p.stderr[-3000:]
    out = json.loads(p.stdout.split("RESULT", 1)[1])
    assert Path(out["data_dir"]).is_relative_to(tmp_path)  # the bundle is unpacked into the writable folder
    assert out["db_url"].endswith((Path(out["data_dir"]) / "app.db").as_posix())
    assert out["health"]["hosted_demo"] is True and out["health"]["ollama"]["ok"] is False
    assert out["bad_login"] == 401 and out["login"] == 200
    assert out["claims"] == 7
    assert out["page"] == 200
    assert out["upload"] == 403 and "hosted demo" in out["upload_detail"]
    assert out["reprocess"] == 403
    assert out["job"] == "done"


def test_hosted_demo_refuses_to_start_without_a_secret(tmp_path):
    p = run(tmp_path, APP_SECRET="", DEMO_PASSWORD=PASSWORD)
    assert p.returncode != 0
    assert "APP_SECRET" in p.stderr
