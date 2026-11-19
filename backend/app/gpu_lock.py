"""Machine-wide GPU lock: one measurement at a time on the 4 GB card (11 Nov 2026).

Side sessions run in worktrees with their own servers, but they share one GPU and one Ollama with each other and
with the main app. Timings and GPU-placement checks only mean something when one measurement runs at a time:

- Measurements (app.eval, scripts/replay_claim.py, scripts/fit_probe.py) take the lock with `hold(owner)`. It waits
  until no other live process holds the lock and the MAIN app is not working through jobs.
- A worktree server calls `wait_turn()` before each model call (providers/ollama.py). While another process holds
  the lock, the call waits. The holder's own process, a child it started (GPU_LOCK_TOKEN), and servers in the
  checkout the holder names in `allow_checkout` (a replay against its own worktree's server) go straight on.
- The main checkout never waits: the user's own processing comes first, and measurements wait for it instead.

The lock is a JSON file at %LOCALAPPDATA%\\ClaimsApp\\gpu.lock (GPU_LOCK_PATH overrides the path, GPU_LOCK=off turns
the lock off), created atomically. A lock whose process has gone (pid plus process start time) is stale and removed.
CLI: python scripts/gpu_lock.py status | clear | run ... | hold ...
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

log = logging.getLogger(__name__)

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]  # this checkout: <main> or <main>/.claude/worktrees/<name>
MAIN = ROOT.parents[2] if ROOT.parent.name == "worktrees" else ROOT
IS_MAIN = MAIN == ROOT
MAIN_DB = MAIN / "backend" / "data" / "app.db"
MAIN_HEALTH = "http://127.0.0.1:8000/api/health"
POLL_S = 2.0


class Busy(RuntimeError):
    """hold(wait=False) found the lock taken, or the main app working through jobs."""


def lock_path() -> Path:
    if os.environ.get("GPU_LOCK_PATH"):
        return Path(os.environ["GPU_LOCK_PATH"])
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / ".local" / "share")
    return Path(base) / "ClaimsApp" / "gpu.lock"


def enabled() -> bool:
    return os.environ.get("GPU_LOCK", "on").strip().lower() not in ("off", "0", "false", "no")


def norm(path) -> str:
    return os.path.normcase(os.path.abspath(str(path)))


def _started(pid: int) -> float | None:
    try:
        import psutil

        return psutil.Process(pid).create_time()
    except Exception:  # noqa: BLE001 - psutil missing, or the process is gone
        return None


def alive(info: dict) -> bool:
    """Whether the process that wrote `info` still runs: the same pid with the same start time (pids get reused)."""
    pid = info.get("pid")
    if not isinstance(pid, int):
        return False
    try:
        import psutil
    except ImportError:  # no psutil: trust a lock younger than a day
        return time.time() - float(info.get("at") or 0) < 86400
    try:
        started = psutil.Process(pid).create_time()
    except psutil.NoSuchProcess:
        return False
    except psutil.Error:  # it exists, but this user may not inspect it
        return True
    want = info.get("pid_started")
    return want is None or abs(started - float(want)) < 2


def _remove_if(token) -> None:
    """Delete the lock file only while it still holds `token`, never someone else's fresh lock."""
    p = lock_path()
    try:
        if json.loads(p.read_text(encoding="utf-8")).get("token") == token:
            p.unlink()
    except (OSError, ValueError):
        pass


def read() -> dict | None:
    """The live holder, or None. A stale lock is removed on the way."""
    p = lock_path()
    for _ in range(5):
        try:
            info = json.loads(p.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):  # being written right now
            time.sleep(0.05)
            continue
        if alive(info):
            return info
        _remove_if(info.get("token"))
        return None
    with contextlib.suppress(OSError):
        if time.time() - p.stat().st_mtime > 30:  # a crash left it empty or half-written
            p.unlink()
            return None
    return {"owner": "a lock file that could not be read", "pid": None, "started": None, "token": None}


def main_alive(timeout: float = 5.0) -> bool:
    """Whether the main app answers on :8000. A slow answer counts as alive; a refused connection does not."""
    try:
        with urllib.request.urlopen(MAIN_HEALTH, timeout=timeout):
            return True
    except urllib.error.HTTPError:
        return True
    except urllib.error.URLError as e:
        return isinstance(e.reason, TimeoutError)
    except TimeoutError:
        return True
    except OSError:
        return False


IDLE_RECHECK_S = 3.0


def _health(timeout: float = 5.0) -> dict | None:
    """The main app's /api/health answer, or None (no answer, an error page, not JSON)."""
    try:
        with urllib.request.urlopen(MAIN_HEALTH, timeout=timeout) as r:
            body = json.loads(r.read(1 << 16))
    except (OSError, ValueError):
        return None
    return body if isinstance(body, dict) else None


def _lanes_idle(body: dict | None) -> bool:
    jobs = (body or {}).get("jobs")
    if not isinstance(jobs, dict):
        return False
    if jobs.get("paused") is True:
        return True
    lanes = jobs.get("lanes")
    return isinstance(lanes, dict) and not jobs.get("running") and not any(lanes.values())


def main_idle() -> bool:
    """Whether the main app is working through none of the jobs its database holds: its job runner is paused
    (RUN_JOBS=off reports `jobs.paused`), or no job lane holds a job on two looks IDLE_RECHECK_S apart (an app without
    the flag). 19 Nov 2026: :8000 served `main` for browsing with CLM-90008's ten jobs paused, and every measurement
    waited behind them. An answer without lanes, or no answer, counts as working."""
    body = _health()
    if not _lanes_idle(body):
        return False
    if body["jobs"].get("paused") is True:
        return True
    time.sleep(IDLE_RECHECK_S)
    return _lanes_idle(_health())


def main_busy() -> int:
    """Jobs the MAIN app is working through: queued or running rows in its database, read strictly read-only. They
    count only while the app answers on :8000, because a stopped app's queue is paused, not using the GPU, and only
    while it works on them (main_idle: a paused job runner holds its queue without using the GPU)."""
    if not MAIN_DB.exists():
        return 0
    try:
        con = sqlite3.connect(f"file:{MAIN_DB.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            n = con.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('queued','running')").fetchone()[0]
        finally:
            con.close()
    except sqlite3.Error:
        return 0
    return n if n and main_alive() and not main_idle() else 0


def _mine(cur: dict) -> bool:
    token = os.environ.get("GPU_LOCK_TOKEN")
    return cur.get("pid") == os.getpid() or bool(token and cur.get("token") == token)


@contextlib.contextmanager
def hold(owner: str, *, allow_checkout=None, wait: bool = True, quiet: bool = False):
    """Hold the lock for one measurement. Re-entrant within a process and for children started under it.

    `allow_checkout`: a checkout whose servers keep making model calls meanwhile (a replay's own worktree)."""
    if not enabled():
        yield None
        return
    cur = read()
    if cur and _mine(cur):
        yield cur
        return
    me = os.getpid()
    info = {"owner": owner, "pid": me, "pid_started": _started(me), "at": time.time(),
            "started": time.strftime("%Y-%m-%d %H:%M:%S"), "checkout": str(ROOT),
            "allow_checkout": norm(allow_checkout) if allow_checkout else None, "token": uuid.uuid4().hex}
    p = lock_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    said, t0 = None, time.time()
    while True:
        cur = read()
        busy = 0 if cur else main_busy()
        if not cur and not busy:
            try:
                fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:  # someone was quicker
                time.sleep(0.05)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(info, f)
            break
        why = (f"held by {cur.get('owner')} (pid {cur.get('pid')}, since {cur.get('started')})" if cur
               else f"the main app is working through {busy} job(s)")
        if not wait:
            raise Busy(why)
        if why != said and not quiet:
            print(f"gpu_lock: waiting, {why}", file=sys.stderr, flush=True)
            said = why
        time.sleep(POLL_S)
    if said and not quiet:
        print(f"gpu_lock: acquired after {time.time() - t0:.0f}s", file=sys.stderr, flush=True)
    try:
        yield info
    finally:
        _remove_if(info["token"])


def wait_turn() -> None:
    """Before a model call in a server. Returns at once in the main checkout, when no other live process holds the
    lock, or when the holder allows this checkout. Otherwise waits until it does."""
    if IS_MAIN or not enabled() or not lock_path().exists():
        return
    here, said = norm(ROOT), False
    while True:
        cur = read()
        if not cur or _mine(cur) or cur.get("allow_checkout") == here:
            if said:
                log.warning("gpu_lock: model calls resumed")
            return
        if not said:
            log.warning("gpu_lock: model call waiting; the GPU lock is held by %s (pid %s) since %s",
                        cur.get("owner"), cur.get("pid"), cur.get("started"))
            said = True
        time.sleep(POLL_S)


def status() -> dict:
    return {"path": str(lock_path()), "enabled": enabled(), "holder": read(), "main_app_jobs": main_busy(),
            "checkout": str(ROOT), "is_main_checkout": IS_MAIN}
