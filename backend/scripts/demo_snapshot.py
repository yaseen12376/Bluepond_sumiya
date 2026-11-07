"""Keep a copy of the processed demo database and put it back after a rehearsal.

    python scripts/demo_snapshot.py save       # data/app.db -> data/demo_snapshot/app.db (once processing has finished)
    python scripts/demo_snapshot.py restore    # the snapshot -> data/app.db (stop the API first)

Decisions, approvals, payments, closures and audit events all live in the database, so restoring it undoes a
rehearsal. Stored files (originals, page images) are content-addressed and are left alone. Before a restore
overwrites the database, the current one is kept next to the snapshot as before-restore-<time>.db.
"""
from __future__ import annotations

import argparse
import socket
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import settings

LIVE = settings.data_dir / "app.db"
SNAP_DIR = settings.data_dir / "demo_snapshot"
SNAP = SNAP_DIR / "app.db"


def copy(src: Path, dst: Path) -> None:
    """SQLite online backup: a consistent copy that includes pages still in the WAL file."""
    s, d = sqlite3.connect(src), sqlite3.connect(dst)
    try:
        s.backup(d)
        if dst != LIVE:
            d.execute("PRAGMA journal_mode=DELETE")  # snapshots stay single files (no -wal/-shm beside them)
    finally:
        d.close()
        s.close()


def summary(db: Path) -> str:
    c = sqlite3.connect(db)
    try:
        claims = c.execute("SELECT id, status FROM claims ORDER BY id").fetchall()
        outputs = c.execute("SELECT count(*) FROM ai_outputs").fetchone()[0]
    finally:
        c.close()
    return f"{len(claims)} claims, {outputs} AI outputs: " + ", ".join(f"{i} {s}" for i, s in claims)


def active_jobs(db: Path) -> int:
    c = sqlite3.connect(db)
    try:
        return c.execute("SELECT count(*) FROM jobs WHERE status IN ('queued', 'running')").fetchone()[0]
    finally:
        c.close()


def server_up(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["save", "restore"])
    ap.add_argument("--port", type=int, default=8000, help="port of the API to check for before restoring (default 8000)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.action == "save":
        if not LIVE.exists():
            sys.exit(f"No database at {LIVE}")
        if busy := active_jobs(LIVE):
            sys.exit(f"{busy} job(s) are queued or running on {LIVE}. Let processing finish, then save "
                     "(a snapshot taken now would hold a half-read claim file).")
        SNAP_DIR.mkdir(parents=True, exist_ok=True)
        copy(LIVE, SNAP)
        print(f"Saved {SNAP}\n  {summary(SNAP)}")
        return
    if not SNAP.exists():
        sys.exit(f"No snapshot at {SNAP}. Run 'save' first.")
    if server_up(a.port):
        sys.exit(f"Something is listening on port {a.port}. Stop the API, then restore.")
    if LIVE.exists() and (busy := active_jobs(LIVE)):
        sys.exit(f"{busy} job(s) are queued or running on {LIVE} (a seed run or another server is processing). "
                 "Let them finish, then restore.")
    if LIVE.exists():
        keep = SNAP_DIR / f"before-restore-{time.strftime('%Y%m%d-%H%M%S')}.db"
        copy(LIVE, keep)
        print(f"Kept the current database as {keep}")
    copy(SNAP, LIVE)
    print(f"Restored {LIVE}\n  {summary(LIVE)}")


if __name__ == "__main__":
    main()
