"""Compare a claim processed by the main app (old pipeline) with its replay in this worktree. Counts only.

    python -I scripts/compare_runs.py --old CLM-90008 --new CLM-90008R

Both databases are opened strictly read-only. Files are matched by their SHA-256. For each file: types (old vs new;
a split file lists its parts' types), fields found and verified, how many values the two runs agree on (same field of
the same document type), and job seconds. Prints no names, no text and no values. Writes data/eval/compare_<new>.json.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve()
BACKEND = HERE.parents[1]
sys.path.insert(0, str(BACKEND))
sys.path.insert(0, str(HERE.parent))
import gpu_free  # noqa: E402

from app.vision import grounding as g  # noqa: E402

NEW_DB = BACKEND / "data" / "app.db"
INACTIVE = ("duplicate", "failed", "retired")


def _arg(flag: str) -> str | None:
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else None


def _ro(path: Path) -> sqlite3.Connection:
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
    con.row_factory = sqlite3.Row
    return con


def _secs(a, b) -> float:
    try:
        return (datetime.fromisoformat(str(b)) - datetime.fromisoformat(str(a))).total_seconds()
    except (TypeError, ValueError):
        return 0.0


def load(con: sqlite3.Connection, claim: str) -> dict:
    cols = {r[1] for r in con.execute("PRAGMA table_info(documents)")}
    extra = ", parent_id, page_from, page_to" if "parent_id" in cols else ", NULL parent_id, NULL page_from, NULL page_to"
    docs = [dict(r) for r in con.execute(
        f"SELECT id, sha256, page_count, status, COALESCE(doc_type_corrected, doc_type) t {extra} FROM documents "
        "WHERE claim_id=? ORDER BY uploaded_at", (claim,))]
    outs: dict[str, list[dict]] = {}
    for r in con.execute("SELECT document_id, key, content, needs_review FROM ai_outputs WHERE claim_id=? AND "
                         "output_type='extraction' AND review_status!='superseded'", (claim,)):
        c = json.loads(r["content"] or "{}")
        outs.setdefault(r["document_id"], []).append({"key": r["key"], "value": c.get("value"), "kind": c.get("kind") or "text",
                                                      "status": (c.get("check") or {}).get("status"), "type": c.get("doc_type")})
    secs: dict[str, dict[str, float]] = {}
    for r in con.execute("SELECT document_id, kind, started_at, finished_at FROM jobs WHERE claim_id=?", (claim,)):
        if r["document_id"]:
            d = secs.setdefault(r["document_id"], {})
            d[r["kind"]] = d.get(r["kind"], 0) + _secs(r["started_at"], r["finished_at"])
    return {"docs": docs, "outs": outs, "secs": secs}


def main() -> int:
    old_id, new_id = _arg("--old"), _arg("--new")
    if not old_id or not new_id:
        raise SystemExit(__doc__)
    old, new = load(_ro(gpu_free.DEFAULT_DB), old_id), load(_ro(NEW_DB), new_id)
    new_top = {d["sha256"]: d for d in new["docs"] if not d["parent_id"]}
    kids: dict[str, list[dict]] = {}
    for d in new["docs"]:
        if d["parent_id"]:
            kids.setdefault(d["parent_id"], []).append(d)
    rows, tot = [], {"agree": 0, "differ": 0, "only_old": 0, "only_new": 0, "old_found": 0, "new_found": 0,
                     "old_verified": 0, "new_verified": 0, "old_s": 0.0, "new_s": 0.0, "type_same": 0, "split": 0}
    for i, od in enumerate([d for d in old["docs"] if d["status"] != "duplicate"], 1):
        nd = new_top.get(od["sha256"])
        if not nd:
            rows.append({"file": i, "missing_in_new": True})
            continue
        parts = [k for k in kids.get(nd["id"], []) if k["status"] not in ("retired",)]
        active = [k for k in parts if k["status"] not in INACTIVE] if parts else [nd]
        o_out = old["outs"].get(od["id"], [])
        n_out = [x for k in active for x in new["outs"].get(k["id"], [])]
        o_found = [x for x in o_out if x["value"] not in (None, "")]
        n_found = [x for x in n_out if x["value"] not in (None, "")]
        nvals: dict[tuple, dict] = {}
        for x in n_found:
            nvals.setdefault((x["type"], x["key"]), x)
        agree = differ = only_old = 0
        for x in o_found:
            y = nvals.get((x["type"], x["key"]))
            if y is None:
                only_old += 1
            elif g.same_value(x["value"], y["value"], x["kind"]):
                agree += 1
            else:
                differ += 1
        ovals = {(x["type"], x["key"]) for x in o_found}
        only_new = sum(1 for k in nvals if k not in ovals)
        o_s = sum(old["secs"].get(od["id"], {}).values())
        n_s = sum(sum(new["secs"].get(k["id"], {}).values()) for k in [nd, *parts])
        row = {"file": i, "pages": od["page_count"], "old_type": od["t"],
               "new_type": nd["t"] if not parts else "split:" + ",".join(f"{k['t']}{'(repeat)' if k['status'] == 'duplicate' else ''}"
                                                                        for k in parts),
               "old_found": len(o_found), "new_found": len(n_found),
               "old_verified": sum(x["status"] == "verified" for x in o_found),
               "new_verified": sum(x["status"] == "verified" for x in n_found),
               "agree": agree, "differ": differ, "only_old": only_old, "only_new": only_new,
               "old_s": round(o_s, 1), "new_s": round(n_s, 1)}
        rows.append(row)
        tot["type_same"] += (not parts and nd["t"] == od["t"])
        tot["split"] += bool(parts)
        for k in ("agree", "differ", "only_old", "only_new", "old_found", "new_found", "old_verified", "new_verified", "old_s", "new_s"):
            tot[k] += row[k]
    tot["old_s"], tot["new_s"] = round(tot["old_s"], 1), round(tot["new_s"], 1)
    for r in rows:
        print(json.dumps(r))
    print("TOTAL", json.dumps(tot))
    (BACKEND / "data" / "eval").mkdir(parents=True, exist_ok=True)
    (BACKEND / "data" / "eval" / f"compare_{new_id}.json").write_text(json.dumps({"rows": rows, "total": tot}, indent=2),
                                                                     encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
