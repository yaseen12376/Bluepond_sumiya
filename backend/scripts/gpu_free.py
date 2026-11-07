"""Exit 0 only when the main app's job queue is empty, so a GPU step here cannot fight it for the 4 GB card.

    python -I scripts/gpu_free.py [--db <path to app.db>] [--quiet]

- Opens the MAIN checkout's backend/data/app.db strictly read-only (sqlite URI `mode=ro`), never writes to it.
- Exit 1 while any job there is queued or running (any lane), exit 2 if the database cannot be read.
- Prints counts and times only: no claim content, no file names.
- Also reports what Ollama has loaded (`/api/ps`) and the card's memory use (`nvidia-smi`), for information.
"""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve()
# worktree layout: <main>/.claude/worktrees/<name>/backend/scripts/gpu_free.py ; main layout: <main>/backend/scripts/...
_root = HERE.parents[2]
MAIN = _root.parents[2] if _root.parent.name == "worktrees" else _root
DEFAULT_DB = MAIN / "backend" / "data" / "app.db"


def _arg(flag: str, default: str | None = None) -> str | None:
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def queue_state(db_path: Path) -> dict:
    uri = f"file:{db_path.as_posix()}?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=10)
    try:
        rows = con.execute("SELECT status, lane, COUNT(*) FROM jobs WHERE status IN ('queued','running') "
                           "GROUP BY status, lane").fetchall()
        running = con.execute("SELECT kind, started_at FROM jobs WHERE status='running' ORDER BY started_at").fetchall()
        last = con.execute("SELECT MAX(finished_at) FROM jobs WHERE status IN ('done','failed')").fetchone()[0]
        failed = con.execute("SELECT COUNT(*) FROM jobs WHERE status='failed'").fetchone()[0]
    finally:
        con.close()
    return {"active": {f"{s}/{lane}": n for s, lane, n in rows}, "running": [{"kind": k, "since": t} for k, t in running],
            "last_finished": last, "failed_total": failed}


def ollama_ps() -> list[dict]:
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=3) as r:
            data = json.load(r)
        return [{"model": m.get("name"), "size_mb": round(m.get("size", 0) / 2**20),
                 "vram_mb": round(m.get("size_vram", 0) / 2**20)} for m in data.get("models", [])]
    except Exception as e:  # noqa: BLE001
        return [{"error": type(e).__name__}]


def gpu_mem() -> str:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout.strip()
        used, total, util = (x.strip() for x in out.split(","))
        return f"{used}/{total} MiB used, {util}% busy"
    except Exception as e:  # noqa: BLE001
        return f"unavailable ({type(e).__name__})"


def main() -> int:
    db_path = Path(_arg("--db", str(DEFAULT_DB)))
    try:
        st = queue_state(db_path)
    except Exception as e:  # noqa: BLE001
        print(f"gpu_free: cannot read {db_path.name} read-only: {type(e).__name__}: {e}")
        return 2
    busy = sum(st["active"].values())
    if "--quiet" not in sys.argv:
        print(f"main queue: {st['active'] or 'empty'}; running: {st['running'] or 'none'}; "
              f"last finished: {st['last_finished']}; failed total: {st['failed_total']}")
        print(f"ollama loaded: {ollama_ps() or 'nothing'}; gpu: {gpu_mem()}")
    print("GPU FREE" if not busy else f"GPU BUSY: {busy} job(s) queued or running on the main app")
    return 0 if not busy else 1


if __name__ == "__main__":
    sys.exit(main())
