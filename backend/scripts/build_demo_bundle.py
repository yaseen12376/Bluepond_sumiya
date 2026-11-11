"""Build backend/demo_bundle: the database and files the hosted (Vercel) demo starts from on each cold start.

    .venv/Scripts/python scripts/build_demo_bundle.py           # from data/app.db and storage/ (stop the API first)
    .venv/Scripts/python scripts/build_demo_bundle.py --check   # list what would go in and write nothing

Only seeded claims may go in: the demo claim and the portfolio records from seed/seed.py. Any other claim stops the
build, because claims made through intake can hold real client files, and the bundle is committed to git and deployed.
Password hashes are blanked (the hosted demo sets them from DEMO_PASSWORD on each cold start), queued jobs are dropped
(nothing would run them) and only the stored files the documents use are copied.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.config import BUNDLE, settings  # noqa: E402
from seed.claim_data import CLAIM  # noqa: E402
from seed.seed import PORTFOLIO  # noqa: E402

SRC = settings.data_dir / "app.db"
ALLOWED = {CLAIM["claim_id"], *(p[0] for p in PORTFOLIO)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="report only")
    args = ap.parse_args()

    src = sqlite3.connect(SRC)
    claims = [r[0] for r in src.execute("select id from claims order by id")]
    extra = sorted(set(claims) - ALLOWED)
    if extra:
        print(f"Stopped: {', '.join(extra)} {'is' if len(extra) == 1 else 'are'} not seeded demo data. Remove "
              f"{'it' if len(extra) == 1 else 'them'} from data/app.db first (the bundle is committed and deployed).")
        return 1
    docs = src.execute("select id, storage_path, meta from documents").fetchall()
    files = set()
    for doc_id, rel, meta in docs:
        files.add(rel)
        copy = (json.loads(meta) if meta else {}).get("copy")
        if copy:
            files.add(copy)
        d = settings.storage_dir / "derived" / doc_id
        if d.is_dir():
            files.update(p.relative_to(settings.storage_dir).as_posix() for p in d.rglob("*") if p.is_file())
    missing = sorted(f for f in files if not (settings.storage_dir / f).is_file())
    size = sum((settings.storage_dir / f).stat().st_size for f in files if f not in missing)
    print(f"claims: {', '.join(claims)}")
    print(f"documents: {len(docs)}  files: {len(files)} ({size / 2**20:.1f} MB)  missing files: {len(missing)}")
    for f in missing[:10]:
        print("  missing:", f)
    if args.check:
        return 0

    tmp = BUNDLE.with_name(BUNDLE.name + ".new")
    if tmp.exists():
        shutil.rmtree(tmp)
    (tmp / "storage").mkdir(parents=True)
    out = sqlite3.connect(tmp / "app.db")
    src.backup(out)  # consistent copy, including pages still in the WAL
    src.close()
    out.execute("UPDATE users SET password_hash = '!'")
    out.execute("DELETE FROM jobs WHERE status IN ('queued', 'running')")
    out.commit()
    out.execute("PRAGMA journal_mode=DELETE")
    out.execute("VACUUM")
    out.close()
    for f in sorted(set(files) - set(missing)):
        dst = tmp / "storage" / f
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(settings.storage_dir / f, dst)
    if BUNDLE.exists():
        shutil.rmtree(BUNDLE)
    tmp.rename(BUNDLE)
    print(f"written: {BUNDLE} ({sum(p.stat().st_size for p in BUNDLE.rglob('*') if p.is_file()) / 2**20:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
