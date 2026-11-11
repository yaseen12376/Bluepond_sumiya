"""The machine-wide GPU lock from the command line (the lock itself is app/gpu_lock.py).

    python scripts/gpu_lock.py status
    python scripts/gpu_lock.py clear                    # removes the lock only when its process has gone
    python scripts/gpu_lock.py run --owner "A: rows eval" -- python -m app.eval --docs estimate_v1.pdf
    python scripts/gpu_lock.py hold --owner "B: UI check" --minutes 20

`run` waits for its turn (another measurement, or the main app working through jobs), holds the lock while the
command runs, and exits with the command's code. `hold` keeps the lock until the time is up or it is stopped: use it
around manual work that processes documents on this worktree's server while timings matter. Both let this checkout's
own servers keep making model calls; servers in other worktrees wait.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import gpu_lock  # noqa: E402


def _opt(opts: list[str], flag: str, default=None):
    return opts[opts.index(flag) + 1] if flag in opts else default


def _resolve(cmd: str) -> str:
    """The program to start. On Windows a relative path like .venv/Scripts/python needs its .exe found first
    (Python 3.11's shutil.which skips PATHEXT for paths with a folder in them)."""
    found = shutil.which(cmd)
    if found:
        return found
    if os.name == "nt" and not os.path.splitext(cmd)[1]:
        for ext in os.environ.get("PATHEXT", ".EXE").split(os.pathsep):
            if ext and os.path.isfile(cmd + ext):
                return os.path.abspath(cmd + ext)
    return cmd


def main(argv: list[str]) -> int:
    cmd = argv[0] if argv else "status"
    if cmd == "status":
        print(json.dumps(gpu_lock.status(), indent=2, default=str))
        return 0
    if cmd == "clear":
        cur = gpu_lock.read()  # a stale lock is removed on the way
        if cur:
            print(f"not cleared: held by {cur.get('owner')} (pid {cur.get('pid')}), and that process is running")
            return 1
        print("no lock held")
        return 0
    if cmd == "run":
        if "--" not in argv:
            raise SystemExit(__doc__)
        i = argv.index("--")
        opts, command = argv[1:i], argv[i + 1:]
        if not command:
            raise SystemExit(__doc__)
        command[0] = _resolve(command[0])
        with gpu_lock.hold(_opt(opts, "--owner", " ".join(command)[:60]), allow_checkout=gpu_lock.ROOT) as info:
            env = dict(os.environ, GPU_LOCK_TOKEN=info["token"]) if info else None
            return subprocess.call(command, env=env)
    if cmd == "hold":
        opts = argv[1:]
        minutes = float(_opt(opts, "--minutes", "30"))
        with gpu_lock.hold(_opt(opts, "--owner", "manual hold"), allow_checkout=gpu_lock.ROOT):
            print(f"holding the GPU lock for up to {minutes:g} min (stop this process to release it)", flush=True)
            try:
                time.sleep(minutes * 60)
            except KeyboardInterrupt:
                pass
        return 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
