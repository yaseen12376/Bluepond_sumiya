"""Isolated copy of the app for UI checks and model runs, without touching the real database or the real password.

    .venv/Scripts/python scripts/sandbox.py [--port 8002] [--fresh] [--name sandbox] [--seed-from <name>] [--set KEY=VALUE ...]

- First run (or --fresh) copies data/app.db and storage/ into data/<name>/ (git-ignored; default name "sandbox").
  `--seed-from sandbox` copies another sandbox instead of the real database (keeps photos already processed there).
- Demo users in the COPY get the test-suite password from tests/conftest.py (never read from .env).
- Sessions are signed with a random key kept in data/<name>/, so its cookies are worthless on the real server.
- Serve and open it on http://127.0.0.1:<port> (not localhost) so its cookie never collides with the real app's.
- RUN_JOBS is on: uploads are processed by the local models, one GPU job at a time (the machine-wide GPU lock, shared
  with :8000).
- OLLAMA_URL, GPU_LOCK and SCOPE_EMBED follow the launcher's environment, else backend/.env, as on :8000; the test values
  in conftest stay out. Launch with OLLAMA_URL=http://127.0.0.1:9 for a UI-only copy that never reaches the models.
- `--set KEY=VALUE` (repeatable) starts the copy with a switch the test values would otherwise hold off, e.g.
  `--set PHOTO_CONTEXT=story` to see a mode before it goes live. It stays "set where the server is started" there.
- The GPU guard (app/services/gpu.py) runs as on any server, but closes no app unless GPU_AUTOCLOSE is set at launch.
- If data/<name>/static/ holds a UI build (from frontend/: npx vite build --outDir ../backend/data/<name>/static), the sandbox
  serves that instead of backend/static, so a new UI can be checked while the real server keeps serving its own.
"""
import importlib.util
import os
import secrets
import shutil
import sqlite3
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def _arg(flag: str, default: str | None = None) -> str | None:
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


COPY = BACKEND / "data" / _arg("--name", "sandbox")
SEED = _arg("--seed-from")
SRC_DB, SRC_STORE = ((BACKEND / "data" / SEED / "app.db", BACKEND / "data" / SEED / "storage") if SEED
                     else (BACKEND / "data" / "app.db", BACKEND / "storage"))

if "--fresh" in sys.argv and COPY.exists():
    shutil.rmtree(COPY)
if not (COPY / "app.db").exists():
    COPY.mkdir(parents=True, exist_ok=True)
    src, dst = sqlite3.connect(SRC_DB), sqlite3.connect(COPY / "app.db")
    src.backup(dst)  # consistent copy even while another server has the WAL database open
    dst.close()
    src.close()
    shutil.copytree(SRC_STORE, COPY / "storage", dirs_exist_ok=True)

key = COPY / "session_key.txt"
if not key.exists():
    key.write_text(secrets.token_hex(32))

# conftest runs here for the test-suite passwords only. Its model and GPU switches are for tests (no real Ollama, no GPU
# lock or guard, no embedding model): a sandbox takes those from the launcher's environment, else backend/.env, like any
# server. Launch with OLLAMA_URL=http://127.0.0.1:9 for a UI-only copy that never reaches the models.
SERVER = ("GPU_GUARD", "GPU_LOCK", "OLLAMA_URL", "SCOPE_EMBED")
launcher = {k: os.environ[k] for k in (*SERVER, "GPU_AUTOCLOSE") if k in os.environ}
spec = importlib.util.spec_from_file_location("pcr_fixture", BACKEND / "tests" / "conftest.py")
spec.loader.exec_module(importlib.util.module_from_spec(spec))  # sets the test-suite passwords
for k in SERVER:
    os.environ.pop(k, None)
os.environ.update(launcher)  # GPU_AUTOCLOSE stays empty (closes no app) unless the launcher sets it
for i, a in enumerate(sys.argv):
    if a == "--set" and i + 1 < len(sys.argv) and "=" in sys.argv[i + 1]:
        k, v = sys.argv[i + 1].split("=", 1)
        os.environ[k.strip()] = v.strip()  # after conftest, so a preview can switch on what the tests keep off
os.environ.update(DATABASE_URL=f"sqlite:///{(COPY / 'app.db').as_posix()}", STORAGE_DIR=str(COPY / "storage"),
                  RUN_JOBS="on", APP_SECRET=key.read_text().strip())
if (COPY / "static" / "index.html").exists():
    os.environ["STATIC_DIR"] = str(COPY / "static")
sys.path.insert(0, str(BACKEND))
os.chdir(BACKEND)

from app.db import SessionLocal, init_db  # noqa: E402
from seed import seed as seedmod  # noqa: E402

init_db()
with SessionLocal() as db:
    seedmod.seed_users(db)  # re-hash demo users in the copy only
    db.commit()

import uvicorn  # noqa: E402

port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else int(os.environ.get("PORT", 8002))
uvicorn.run("app.main:app", host="127.0.0.1", port=port)
