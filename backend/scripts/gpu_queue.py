"""Run GPU eval steps one after another, detached from the Claude session (a usage-limit stop leaves it running).
Each step takes the machine-wide GPU lock itself and caches its work, so a step that is cut off resumes. First used
for Track A on 3-4 Dec 2026 (HANDOFF entry 58).

  queue.json   [{"id": ..., "cmd": ["-m", "app.eval....", ...], "env": {...}}, ...]  re-read after every step:
               append steps while it runs
  done.jsonl   one line per finished step (id, exit code, start, end)
  <id>.log     each step's output;  runner.log  the runner's own errors
  status.json  {"running": id | null, "done": bool, "pid": ...}
  stop         if this file exists, the runner exits after the current step

Started with pythonw (no console) through WMI, so it lives outside the Claude desktop app. Two things follow:
- The app's processes see %LOCALAPPDATA% through the app package's private copy, so the GPU lock they share is the
  package's file: every step gets GPU_LOCK_PATH pointing at it (else a step would not see the app's lock, nor it ours).
  On this machine that file is
  C:\\Users\\asus\\AppData\\Local\\Packages\\Claude_pzs8sxrjxfjjc\\LocalCache\\Local\\ClaimsApp\\gpu.lock.
- Each step gets its own hidden console, and the Intel Fortran runtime (numpy/torch MKL) is told not to abort on a
  console close event (FOR_DISABLE_CONSOLE_CTRL_HANDLER): a closed console killed a step once.

Usage: pythonw gpu_queue.py <queue dir> <backend dir> <gpu lock path>

Start it detached from PowerShell (paths quoted; the queue dir must hold queue.json):
  $py = "<backend>\\.venv\\Scripts\\pythonw.exe"
  Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = "`"$py`" `"<backend>\\scripts\\gpu_queue.py`" `"<queue dir>`" `"<backend>`" `"<lock>`"";
    CurrentDirectory = "<backend>"}
"""
import json
import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

Q, BACKEND, LOCK = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
PY = str(BACKEND / ".venv" / "Scripts" / "python.exe")
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def status(**kw):
    (Q / "status.json").write_text(json.dumps({"pid": os.getpid(), **kw}), encoding="utf-8")


def done_ids():
    p = Q / "done.jsonl"
    return {json.loads(x)["id"] for x in p.read_text(encoding="utf-8").splitlines() if x.strip()} if p.exists() else set()


try:
    while True:
        if (Q / "stop").exists():
            status(running=None, done=True, stopped=True)
            break
        steps = json.loads((Q / "queue.json").read_text(encoding="utf-8"))
        todo = [s for s in steps if s["id"] not in done_ids()]
        if not todo:
            status(running=None, done=True)
            break
        s = todo[0]
        status(running=s["id"], done=False, since=time.strftime("%H:%M:%S"))
        t0 = time.strftime("%Y-%m-%d %H:%M:%S")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "GPU_LOCK_PATH": LOCK,
               "FOR_DISABLE_CONSOLE_CTRL_HANDLER": "1", **s.get("env", {})}
        with open(Q / f"{s['id']}.log", "a", encoding="utf-8") as log:
            log.write(f"--- {t0} {' '.join(s['cmd'])}\n")
            log.flush()
            rc = subprocess.call([PY, *s["cmd"]], cwd=BACKEND, stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, env=env, creationflags=NO_WINDOW)
        with open(Q / "done.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": s["id"], "rc": rc, "start": t0, "end": time.strftime("%Y-%m-%d %H:%M:%S")}) + "\n")
except Exception:  # noqa: BLE001
    with open(Q / "runner.log", "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc())
    status(running=None, done=True, crashed=True)
