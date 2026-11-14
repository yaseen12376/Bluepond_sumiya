"""Replay a claim's files through THIS worktree's server, as a new claim, and time it. Counts only.

    python -I scripts/replay_claim.py --claim CLM-90008 [--as CLM-90008R] [--api http://127.0.0.1:8010] [--user hannah]
        [--source-db <app.db>] [--source-storage <storage dir>] [--replay-db <the replay server's app.db>]

- Reads the source claim's document list from the MAIN database strictly read-only (sqlite `mode=ro`) and the files
  from the main storage folder read-only. Writes nothing there. --source-db / --source-storage read a backup instead
  (CLM-90009 lives only in data/backup-pre-claim-removal-20261111-224809 since 11 Nov), also read-only.
- Uploads only the files people uploaded (no parent): email attachments and the parts of a split packet are made
  again by the pipeline, as they were the first time.
- With --replay-db (the replay server's own database, opened read-only after the run), it adds counts: rows read by
  rules vs the model, cut-off calls, GPU layers per call, tables that match their printed grand total, the second
  field reader's agreement, verified / partial / review counts, and whether the claim's documents agree on the claim
  number, policy number and date of loss. The source run's recorded job times are read from the source database.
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
    import os

    if os.environ.get("DEMO_PASSWORD"):  # a replay server seeded with its own test password
        return os.environ["DEMO_PASSWORD"]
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


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=10)


def _secs(a: str | None, b: str | None) -> float | None:
    from datetime import datetime

    if not a or not b:
        return None
    return (datetime.fromisoformat(b.replace("Z", "")) - datetime.fromisoformat(a.replace("Z", ""))).total_seconds()


def recorded(db: Path, claim: str) -> dict:
    """The source run as its database recorded it: jobs per kind (count, seconds, status), documents and pages."""
    con = _ro(db)
    jobs: dict[str, dict] = {}
    for kind, st, a, b in con.execute("SELECT kind, status, started_at, finished_at FROM jobs WHERE claim_id=?", (claim,)):
        d = jobs.setdefault(kind, {"jobs": 0, "seconds": 0.0, "status": {}})
        d["jobs"] += 1
        d["status"][st] = d["status"].get(st, 0) + 1
        d["seconds"] += _secs(a, b) or 0.0
    for d in jobs.values():
        d["seconds"] = round(d["seconds"], 1)
    first, last = con.execute("SELECT MIN(created_at), MAX(finished_at) FROM jobs WHERE claim_id=?", (claim,)).fetchone()
    docs = con.execute("SELECT COUNT(*), SUM(page_count) FROM documents WHERE claim_id=? AND parent_id IS NULL AND "
                       "status!='duplicate'", (claim,)).fetchone()
    parts = con.execute("SELECT COUNT(*) FROM documents WHERE claim_id=? AND parent_id IS NOT NULL", (claim,)).fetchone()[0]
    con.close()
    return {"jobs": jobs, "first_job_to_last_finish_s": round(_secs(first, last) or 0), "files": docs[0], "pages": docs[1],
            "child_documents": parts}


def _norm(v) -> str:
    import re

    return re.sub(r"[^0-9a-z]", "", str(v or "").lower())


def counts(db: Path, claim: str) -> dict:
    """Counts only, from the replay server's database (read-only, after the run)."""
    con = _ro(db)
    out: dict = {}
    out["documents"] = dict(con.execute("SELECT kind, COUNT(*) FROM documents WHERE claim_id=? GROUP BY kind", (claim,)).fetchall())
    out["pages"] = con.execute("SELECT SUM(page_count) FROM documents WHERE claim_id=? AND parent_id IS NULL", (claim,)).fetchone()[0]
    calls, cut, ck, layers, shares, rows_read = 0, 0, 0, {}, [], []
    for kind, payload in con.execute("SELECT kind, payload FROM jobs WHERE claim_id=?", (claim,)):
        pl = (json.loads(payload) if payload else None) or {}
        for c in pl.get("calls") or []:
            calls += 1
            cut += c.get("salvaged") is not None
            ck += bool(c.get("checkpoint"))
            if c.get("num_gpu") is not None:
                key = f"{c.get('model')}={c['num_gpu']}"
                layers[key] = layers.get(key, 0) + 1
            if c.get("gpu_share") is not None:
                shares.append(c["gpu_share"])
        if kind == "extract" and pl.get("rows_read"):
            rows_read.append(pl["rows_read"])
    out["calls"] = {"total": calls, "cut_off": cut, "from_checkpoint": ck, "layers": layers,
                    "min_gpu_share": min(shares) if shares else None}
    out["tables"] = {"read_by_rules": len(rows_read),
                     "grand_total_matches": sum(1 for r in rows_read if r.get("grand_total_ok") is True),
                     "grand_total_differs": sum(1 for r in rows_read if r.get("grand_total_ok") is False),
                     "no_grand_total": sum(1 for r in rows_read if r.get("grand_total_ok") is None),
                     "rows_rules_ok": sum(r.get("rows_ok") or 0 for r in rows_read),
                     "unread_lines": sum(r.get("unread_lines") or 0 for r in rows_read)}
    meth: dict[str, int] = {}
    for (content,) in con.execute("SELECT content FROM ai_outputs WHERE claim_id=? AND output_type='line_item' AND "
                                  "review_status!='superseded'", (claim,)):
        m = (json.loads(content) or {}).get("method") or "model"
        meth[m] = meth.get(m, 0) + 1
    out["rows_by_method"] = meth
    status: dict[str, int] = {}
    cal = {"scored": 0, "verified": 0}
    review = kv_agree = kv_disagree = 0
    reread: dict[str, int] = {}
    xdoc: dict[str, list[str]] = {"claim_number": [], "policy_number": [], "date_of_loss": []}
    for key, content, needs in con.execute("SELECT key, content, needs_review FROM ai_outputs WHERE claim_id=? AND "
                                           "output_type='extraction' AND review_status!='superseded'", (claim,)):
        c = json.loads(content) or {}
        if c.get("value") in (None, ""):
            continue
        st = (c.get("check") or {}).get("status") or "none"
        status[st] = status.get(st, 0) + 1
        review += bool(needs)
        k = c.get("calibrated") or {}
        if k:
            cal["scored"] += 1
            cal["verified"] += bool(k.get("verified"))
            x = k.get("x") or {}
            kv_agree += bool(x.get("kv_agree"))
            kv_disagree += bool(x.get("kv_disagree"))
        if c.get("reread"):
            r = c["reread"].get("status") or "none"
            reread[r] = reread.get(r, 0) + 1
        if key in xdoc:
            xdoc[key].append(_norm(c["value"]))
    out["fields"] = {"with_value": sum(status.values()), "grounding": status, "needs_review": review,
                     "calibrated": cal, "second_reader": {"agree": kv_agree, "disagree": kv_disagree}, "reread": reread}
    agree = {}
    for key, vals in xdoc.items():
        vals = [v for v in vals if v]
        top = max((vals.count(v) for v in set(vals)), default=0)
        agree[key] = {"documents": len(vals), "distinct": len(set(vals)), "agree_with_most_common": top}
    out["cross_document"] = agree
    con.close()
    return out


def _replay(src: str, dst: str, user: str, api: Api) -> int:
    src_db = Path(_arg("--source-db") or gpu_free.DEFAULT_DB)
    src_storage = Path(_arg("--source-storage") or MAIN_BACKEND / "storage")
    con = _ro(src_db)
    docs = con.execute("SELECT filename, storage_path, mime FROM documents WHERE claim_id=? AND status!='duplicate' "
                       "AND parent_id IS NULL ORDER BY uploaded_at", (src,)).fetchall()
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
        data = (src_storage / rel).read_bytes()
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
           "finished": time.strftime("%Y-%m-%d %H:%M"), "recorded": recorded(src_db, src)}
    if _arg("--replay-db"):
        out["counts"] = counts(Path(_arg("--replay-db")), dst)
    (BACKEND / "data" / "eval").mkdir(parents=True, exist_ok=True)
    (BACKEND / "data" / "eval" / f"replay_{dst}.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print("REPLAY", json.dumps(out), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
