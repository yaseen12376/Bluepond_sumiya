"""rooms-v1 dry run (plan, part 7): every rule run with ROOMS=on, claim by claim, on a COPY of the database (a sandbox's
data/<name>/app.db, made by scripts/sandbox.py). Reports what the room checks would raise on the stored claims, so a
person can read a sample before the word checks go live. Never opens data/app.db.

  python scripts/rooms_dryrun.py --name rooms [--claim CLM-90009] [--tag dryrun]

Per claim: the room flags (code, title, amount at stake), the rooms compared and not, the cells another rule raises
instead, the "cannot tell" cells, and any line that a room flag and an existing rule (EST.X01, EST.duplicate, EST.L10,
PHO.*) both still raise: the "never flag twice" check. Writes data/eval/rooms_<tag>.json and prints a table.

Model calls are off for the run (OLLAMA_URL points nowhere, SCOPE_EMBED off), so rules that need a model fall back as
they do in the test suite; the room checks themselves use no model."""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--name", default="rooms", help="the sandbox copy under data/ (scripts/sandbox.py --name)")
    ap.add_argument("--claim", action="append", help="only these claims (repeatable)")
    ap.add_argument("--tag", default="dryrun")
    a = ap.parse_args(argv)

    db_path = (BACKEND / "data" / a.name / "app.db").resolve()
    if not db_path.exists():
        sys.exit(f"No copy at {db_path}: make one first (scripts/sandbox.py --name {a.name})")
    if db_path == (BACKEND / "data" / "app.db").resolve():
        sys.exit("Refusing to run on the real database")
    os.environ.update(DATABASE_URL=f"sqlite:///{db_path.as_posix()}", STORAGE_DIR=str(db_path.parent / "storage"),
                      ROOMS="on", RUN_JOBS="off", OLLAMA_URL="http://127.0.0.1:9", SCOPE_EMBED="off", GPU_LOCK="off",
                      GPU_GUARD="off")
    sys.path.insert(0, str(BACKEND))
    os.chdir(BACKEND)

    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import OPEN_FINDING, Claim, Finding
    from app.services.rooms import checks
    from app.services.rules import run_all

    out, table = {"db": str(db_path), "claims": []}, []
    with SessionLocal() as db:
        ids = a.claim or [c.id for c in db.scalars(select(Claim).order_by(Claim.id))]
        for cid in ids:
            claim = db.get(Claim, cid)
            if claim is None:
                print(f"{cid}: not found")
                continue
            try:
                run_all(db, cid)
                db.commit()
            except Exception as e:  # noqa: BLE001  (one claim's failure is reported, the others still run)
                db.rollback()
                out["claims"].append({"claim": cid, "error": f"{type(e).__name__}: {e}"[:300]})
                print(f"{cid}: rules failed: {type(e).__name__}: {e}"[:200])
                continue
            res = checks.for_claim(db, claim)
            fs = list(db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.stage_key.in_(("estimate", "adjuster")))))
            room = [f for f in fs if f.code.startswith("ROOM.") and f.status in OPEN_FINDING]
            others = [f for f in fs if not f.code.startswith("ROOM.") and f.status in OPEN_FINDING
                      and (f.code.startswith(("EST.X01", "EST.duplicate", "EST.L10", "PHO.")))]
            doubles = []
            for f in room:
                outs = {l.get("output_id") for l in (f.data or {}).get("lines") or [] if l.get("output_id")}
                for o in others:
                    blob = json.dumps(o.data or {}, default=str) + json.dumps(o.source_refs or [], default=str)
                    if any(x and x in blob for x in outs):
                        doubles.append({"room": f.code, "room_title": f.title, "other": o.code, "other_title": o.title})
            cells = [x for r in res["rooms"] for x in r["cells"]]
            row = {"claim": cid, "rooms": res["stats"].get("rooms"), "matched": res["stats"].get("matched"),
                   "report_only": len(res["report_only"]), "has_report": res["stats"].get("has_report"),
                   "flags": [{"code": f.code, "title": f.title, "amount": str(f.amount) if f.amount is not None else None,
                              "detail": f.detail, "check": (f.data or {}).get("check")} for f in room],
                   "by_code": dict(Counter(f.code for f in room)),
                   "at_stake": str(sum((f.amount for f in room if f.amount is not None), Decimal("0"))),
                   "elsewhere": [{"item": x["item"], "by": ch["by"]} for x in cells for ch in x["checks"] if ch.get("by")],
                   "cannot_tell": sum(1 for x in cells if x["verdict"] == "cannot_tell"),
                   "consistent": sum(1 for x in cells if x["verdict"] == "consistent"),
                   "doubles": doubles, "water": res["water"]}
            out["claims"].append(row)
            table.append(row)
            print(f"{cid}: rooms {row['matched']}/{row['rooms']} matched, report-only {row['report_only']}, "
                  f"flags {len(room)} {row['by_code']} at stake {row['at_stake']}, cannot tell {row['cannot_tell']}, "
                  f"elsewhere {len(row['elsewhere'])}, doubles {len(doubles)}", flush=True)
    dest = BACKEND / "data" / "eval" / f"rooms_{a.tag}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    tot = Counter()
    for r in table:
        tot.update(r["by_code"])
    print(f"\n{len(table)} claims; room flags by code: {dict(tot)}; doubles: {sum(len(r['doubles']) for r in table)}")
    print(f"written {dest}")


if __name__ == "__main__":
    main()
