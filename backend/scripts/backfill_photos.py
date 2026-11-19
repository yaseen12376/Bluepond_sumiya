"""Find and file the photos in a claim's files that were read before photos were looked for (plan step 3f).

    python scripts/backfill_photos.py CLM-90008 --dry-run     # count the photos, change nothing
    python scripts/backfill_photos.py CLM-90008               # file them; their checks wait in the job queue

CPU only (page rendering, OCR of scanned pages, the PP-DocLayoutV3 layout model): it never calls a model on the GPU.
The photos it files are typed and checked by the app's job runner when jobs run (RUN_JOBS). It uses the database and
file store of the checkout it runs in (DATABASE_URL / STORAGE_DIR from backend/.env), so run it from the checkout that
serves the claim. Prints counts and timings only: no names, text or amounts. See app/services/backfill.py."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import SessionLocal  # noqa: E402
from app.models import Claim  # noqa: E402
from app.services import backfill  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("claim_id")
    ap.add_argument("--dry-run", action="store_true", help="read the files and count the photos; file nothing")
    a = ap.parse_args(argv)
    with SessionLocal() as db:
        claim = db.get(Claim, a.claim_id)
        if claim is None:
            print(f"No claim {a.claim_id} in this checkout's database.", file=sys.stderr)
            return 2
        if claim.removed_at:
            print(f"Claim {a.claim_id} was removed. Restore it in the app first.", file=sys.stderr)
            return 2
        res = backfill.backfill(db, a.claim_id, dry_run=a.dry_run, log=lambda m: print(m, flush=True))
    print("SUMMARY", json.dumps(res), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
