"""Replay a claim's files through THIS worktree's server, as a new claim, and time it. Counts only.

    python -I scripts/replay_claim.py --claim CLM-90008 [--as CLM-90008R] [--api http://127.0.0.1:8010] [--user hannah]

- Reads the source claim's document list from the MAIN database strictly read-only (sqlite `mode=ro`) and the files
  from the main storage folder read-only. Writes nothing there.
- Uploads the files, in their original order, to this worktree's server on 127.0.0.1 only (never :8000), submits the
  claim and waits until every job has finished. The new claim gets a neutral name: no claim details are copied.
- Uses the worktree's own backend/.env DEMO_PASSWORD to sign in (never the main .env).
- Prints counts and times only: no file names, no text, no values. Writes data/eval/replay_<claim>.json (counts).
- Holds the machine-wide GPU lock (app/gpu_lock.py) for the whole replay. It waits while another session measures or
  the main app is working through jobs, and reports if the main app becomes busy. This worktree's own servers keep
  running model calls; servers in other worktrees pause until the replay ends.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.cookiejar import CookieJar
from pathlib import Path

HERE = Path(__file__).resolve()
BACKEND = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(BACKEND))
import gpu_free  # noqa: E402

from app import gpu_lock  # noqa: E402

MAIN_BACKEND = gpu_free.MAIN / "backend"


def _arg(flag: str, default: str | None = None) -> str | None:
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def _password() -> str:
    for line in (BACKEND / ".env").read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("DEMO_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise SystemExit("DEMO_PASSWORD missing from this worktree's backend/.env")


class Api:
    def __init__(self, base: str):
        u = urllib.parse.urlparse(base)
        if u.hostname not in ("127.0.0.1", "localhost") or u.port in (None, 8000):
            raise SystemExit("refusing: the replay only talks to this worktree's server on 127.0.0.1 (not :8000)")
        self.base = base.rstrip("/")
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def call(self, method: str, path: str, body: dict | None = None, data: bytes | None = None, ctype: str | None = None):
        if body is not None:
            data, ctype = json.dumps(body).encode(), "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers={"Content-Type": ctype} if ctype else {})
        try:
            with self.op.open(req, timeout=600) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw and r.headers.get("content-type", "").startswith("application/json") else None)
        except urllib.error.HTTPError as e:
            return e.code, None

    def upload(self, claim: str, name: str, payload: bytes, mime: str):
        b = uuid.uuid4().hex
        head = (f"--{b}\r\nContent-Disposition: form-data; name=\"files\"; filename=\"{name}\"\r\n"
                f"Content-Type: {mime}\r\n\r\n").encode()
        return self.call("POST", f"/api/claims/{claim}/documents", data=head + payload + f"\r\n--{b}--\r\n".encode(),
                         ctype=f"multipart/form-data; boundary={b}")


def main() -> int:
    src, api = _arg("--claim"), Api(_arg("--api", "http://127.0.0.1:8010"))
    if not src:
        raise SystemExit(__doc__)
    dst, user = _arg("--as", f"{src}R"), _arg("--user", "hannah")
    with gpu_lock.hold(f"replay {src}", allow_checkout=BACKEND.parent):
        return _replay(src, dst, user, api)


def _replay(src: str, dst: str, user: str, api: Api) -> int:
    con = sqlite3.connect(f"file:{gpu_free.DEFAULT_DB.as_posix()}?mode=ro", uri=True, timeout=10)
    docs = con.execute("SELECT filename, storage_path, mime FROM documents WHERE claim_id=? AND status!='duplicate' "
                       "ORDER BY uploaded_at", (src,)).fetchall()
    con.close()
    if not docs:
        raise SystemExit("no documents found for that claim")
    st, _ = api.call("POST", "/api/auth/login", {"username": user, "password": _password()})
    if st != 200:
        raise SystemExit(f"login failed ({st})")
    st, _ = api.call("POST", "/api/claims", {"id": dst, "insured_name": f"Replay of {src}"})
    if st != 200:
        raise SystemExit(f"could not create {dst} ({st}); it may exist already")
    t0 = time.time()
    total_bytes = 0
    for i, (name, rel, mime) in enumerate(docs, 1):
        data = (MAIN_BACKEND / "storage" / rel).read_bytes()
        total_bytes += len(data)
        st, _ = api.upload(dst, f"file_{i:02d}{Path(name).suffix.lower()}", data, mime or "application/pdf")
        if st != 200:
            raise SystemExit(f"upload {i} failed ({st})")
    print(f"uploaded {len(docs)} file(s), {total_bytes / 2**20:.1f} MB in {time.time() - t0:.0f}s", flush=True)
    api.call("POST", f"/api/claims/{dst}/submit")
    busy_seen, last = 0, 0.0
    while True:
        time.sleep(20)
        st, jobs = api.call("GET", f"/api/claims/{dst}/jobs")
        if st != 200 or jobs is None:
            continue
        by = {}
        for j in jobs:
            by[j["status"]] = by.get(j["status"], 0) + 1
        if gpu_lock.main_busy():  # the main app started working meanwhile: the timings are shared
            busy_seen += 1
        if time.time() - last > 120:
            print(f"t={time.time() - t0:6.0f}s jobs {by}" + (f" (main queue was busy {busy_seen}x)" if busy_seen else ""), flush=True)
            last = time.time()
        if by.get("done") and not by.get("queued") and not by.get("running"):
            break
    wall = round(time.time() - t0, 1)
    st, jobs = api.call("GET", f"/api/claims/{dst}/jobs")
    secs: dict[str, float] = {}
    for j in jobs or []:
        if j["started_at"] and j["finished_at"]:
            from datetime import datetime

            d = (datetime.fromisoformat(j["finished_at"].replace("Z", "")) - datetime.fromisoformat(j["started_at"].replace("Z", ""))).total_seconds()
            secs[j["kind"]] = round(secs.get(j["kind"], 0) + d, 1)
    out = {"source_claim": src, "replay_claim": dst, "files": len(docs), "wall_seconds": wall, "job_seconds": secs,
           "jobs": len(jobs or []), "failed": sum(j["status"] == "failed" for j in jobs or []), "main_busy_polls": busy_seen,
           "finished": time.strftime("%Y-%m-%d %H:%M")}
    (BACKEND / "data" / "eval").mkdir(parents=True, exist_ok=True)
    (BACKEND / "data" / "eval" / f"replay_{dst}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("REPLAY", json.dumps(out), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
