"""Send seed/photos to CLM-78452 on the sandbox (scripts/sandbox.py) through the real upload API, or re-run failed ones.

    .venv/Scripts/python scripts/sandbox_photos.py [--port 8002] [--retry | --rerun]

--retry re-runs failed photos only; --rerun re-runs every photo (after a prompt or post-processing change).
"""
import importlib.util
import os
import sys
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pcr_fixture", BACKEND / "tests" / "conftest.py")
spec.loader.exec_module(importlib.util.module_from_spec(spec))  # same test-suite password the sandbox uses
port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8002

with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=180) as c:
    r = c.post("/api/auth/login", json={"username": "hannah", "password": os.environ["DEMO_PASSWORD"]})
    r.raise_for_status()
    c.cookies.set("pcr_session", r.cookies.get("pcr_session") or "")
    if "--retry" in sys.argv or "--rerun" in sys.argv:
        for d in c.get("/api/claims/CLM-78452/documents").json():
            if d["kind"] == "image" and ("--rerun" in sys.argv or d["status"] == "failed"):
                print(d["id"], d["filename"], c.post(f"/api/documents/{d['id']}/reprocess").status_code)
    else:
        photos = sorted(p for p in (BACKEND / "seed" / "photos").iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
        r = c.post("/api/claims/CLM-78452/documents", files=[("files", (p.name, p.read_bytes(), "image/jpeg")) for p in photos])
        print(r.status_code)
        for d in r.json():
            print(d["id"], d["filename"], d["status"], d.get("duplicate_of"))
