"""The Angular port's parity sandbox: backend/scripts/sandbox.py as `--name ng --port 8006`, UI-only.

    backend/.venv/Scripts/python frontend-ng/scripts/ng_sandbox.py [--fresh]

- Its own copy of the database in backend/data/ng/ (git-ignored); the test-suite password signs in there, as on any sandbox.
- It serves the React build in backend/data/ng/static (from frontend/: npx vite build --outDir ../backend/data/ng/static
  --emptyOutDir), so React (:8006) and Angular (ng serve on :4206, proxying /api and /files here) read the same data.
- It never reaches the models: OLLAMA_URL points at a closed port and the GPU guard is off. The GPU lock stays on, so
  anything that does touch the GPU still queues behind the other sessions' work. Embeddings come from the cache only.
- ROOMS is on (unless the launcher sets it), so the Estimate page's Rooms tab has data in both apps. The tab is worked
  out on the CPU from the stored lines and report; photo reads stay off (ROOM_PHOTO is not set here).
"""
import os
import runpy
import sys
from pathlib import Path

os.environ.update(OLLAMA_URL="http://127.0.0.1:9", GPU_GUARD="off", SCOPE_EMBED="cached")
os.environ.setdefault("ROOMS", "on")
script = Path(__file__).resolve().parents[2] / "backend" / "scripts" / "sandbox.py"
sys.argv = [str(script), "--port", "8006", "--name", "ng", *sys.argv[1:]]
runpy.run_path(str(script), run_name="__main__")
