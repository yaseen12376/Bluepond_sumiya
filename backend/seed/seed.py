"""Seed demo users, the demo claim CLM-78452 (with its documents) and a few portfolio claims.

  python -m seed.seed [--reset] [--process] [--set showcase|digital] [--photos DIR]
--process runs the document pipeline now (pre-processing for the demo; needs Ollama)."""
from __future__ import annotations

import argparse
import shutil
import sys
import time
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal, engine, init_db, new_id, now
from app.models import STAGES, Claim, Document, Job, Stage, User
from app.services import audit, storage, workflow
from app.services.auth import hash_password
from seed import claim_data as C

OUT = Path(__file__).parent / "out" / C.CLAIM["claim_id"]
USERS = [  # id, username, name, role, title, authority limit (PRD v2.1: Leadership / Adjuster; app/migrate_v21.V21_USERS)
    ("U-HANDLER", "hannah", "Hannah Lee", "adjuster", "Intake Adjuster", "10000"),
    ("U-ADJUSTER", "alex", "Alex Rivera", "adjuster", "Field Adjuster", "25000"),
    ("U-EXAMINER", "sam", "Sam Taylor", "adjuster", "Senior Claims Adjuster", "25000"),
    ("U-FINANCE", "priya", "Priya Nair", "adjuster", "Financial Adjuster", "150000"),
    ("U-MANAGER", "michael", "Michael Chen", "leadership", "Claims Manager", "150000"),
    ("U-DIRECTOR", "rachel", "Rachel Adams", "leadership", "Claims Director", "500000"),
]
SETS = {
    "showcase": ["fnol_scanned.pdf", "policy.pdf", "adjuster_report.pdf", "estimate_v1.pdf", "estimate_v2.pdf",
                 "invoice_aquadry_INV-M-1045.pdf", "invoice_lakeview_INV-C-2210.pdf", "invoice_lakeview_INV-C-2216.pdf",
                 "invoice_midwest_INV-S-88231_photo.pdf", "payment_advice.pdf"],
    "digital": ["fnol.pdf", "policy.pdf", "adjuster_report.pdf", "estimate_v1.pdf", "estimate_v2.pdf",
                "invoice_aquadry_INV-M-1045.pdf", "invoice_lakeview_INV-C-2210.pdf", "invoice_lakeview_INV-C-2216.pdf",
                "invoice_midwest_INV-S-88231.pdf", "payment_advice.pdf"],
}
PORTFOLIO = [  # background claims for the dashboard (records only)
    ("CLM-78431", "Northside Bakery Inc.", "PN-448210", "fire", 18, "in_review", "72500.00", "high", 3),
    ("CLM-78460", "Harbor View Apartments LLC", "PN-470033", "wind", 25, "pending_approval", "41800.00", "normal", 6),
    ("CLM-78399", "Elm Street Dental Group", "PN-431877", "water", 61, "settled", "15240.00", "normal", 8),
    ("CLM-78475", "Prairie Logistics Co.", "PN-482951", "hail", 4, "intake_processing", "96000.00", "normal", 1),
    ("CLM-78488", "Maple Grove Pharmacy", "PN-490112", "theft", 2, "new", "8800.00", "low", 0),
    ("CLM-78442", "Lakeshore Fitness Center", "PN-452390", "water", 33, "pending_information", "57300.00", "high", 2),
]


def reset() -> None:
    engine.dispose()
    for p in (settings.data_dir / "app.db", settings.data_dir / "app.db-wal", settings.data_dir / "app.db-shm"):
        p.unlink(missing_ok=True)
    for d in ("originals", "derived"):
        shutil.rmtree(settings.storage_dir / d, ignore_errors=True)


def seed_users(db) -> None:
    for uid, un, name, role, title, lim in USERS:
        u = db.get(User, uid)
        if not u:
            db.add(User(id=uid, username=un, name=name, role=role, title=title, password_hash=hash_password(settings.demo_password),
                        authority_limit=Decimal(lim) if lim else None))
        else:
            u.password_hash = hash_password(settings.demo_password)
            u.role, u.title, u.authority_limit, u.active = role, title, Decimal(lim) if lim else None, True


def seed_portfolio(db) -> None:
    today = date.today()
    for cid, insured, pn, lt, age, status, amt, prio, done in PORTFOLIO:
        if db.get(Claim, cid):
            continue
        c = Claim(id=cid, insured_name=insured, policy_number=pn, carrier="Great Lakes Mutual Insurance Co.", loss_type=lt,
                  loss_date=today - timedelta(days=age + 2), reported_date=today - timedelta(days=age), status=status,
                  reported_amount=Decimal(amt), priority=prio, assigned_to="U-EXAMINER", created_by="U-HANDLER",
                  property_address="Chicago, IL", created_at=now() - timedelta(days=age), updated_at=now() - timedelta(days=min(age, 3)))
        for i, (key, _) in enumerate(STAGES, 1):
            st = "completed" if i <= done else ("needs_review" if i == done + 1 and status not in ("new",) else "not_started")
            c.stages.append(Stage(key=key, seq=i, status=st))
        db.add(c)


def seed_demo(db, doc_set: str, photos: Path | None) -> str:
    cid = C.CLAIM["claim_id"]
    if db.get(Claim, cid):
        return cid
    c = C.CLAIM
    claim = Claim(id=cid, policy_number=c["policy_number"], carrier=c["carrier"], insured_name=c["insured_name"],
                  property_address="{line1}, {city}, {state} {postal_code}".format(**c["property_address"]),
                  property_type="Commercial - retail store", loss_date=date.fromisoformat(c["date_of_loss"]),
                  reported_date=date.fromisoformat(c["date_reported"]), loss_type=c["loss_type"], cause_of_loss=c["cause_of_loss"],
                  description=c.get("description"), reported_amount=Decimal(str(c["reported_amount"])),
                  contact={"name": c["contact_name"], "phone": c["contact_phone"], "email": c["contact_email"]},
                  status="new", priority="high", assigned_to="U-EXAMINER", created_by="U-HANDLER")
    db.add(claim)
    workflow.ensure_stages(db, claim)
    handler = db.get(User, "U-HANDLER")
    audit.record(db, "claim.created", user=handler, claim_id=cid, entity="claim", entity_id=cid)
    files = [OUT / f for f in SETS[doc_set]]
    if photos and photos.exists():
        files += sorted(p for p in photos.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    for f in files:
        data = f.read_bytes()
        sha, rel = storage.save_original(data, f.name)
        d = Document(id=new_id("DOC"), claim_id=cid, filename=f.name, sha256=sha, size=len(data),
                     kind="pdf" if f.suffix.lower() == ".pdf" else "image",
                     mime="application/pdf" if f.suffix.lower() == ".pdf" else "image/jpeg", storage_path=rel, uploaded_by=handler.id)
        db.add(d)
        db.flush()
        audit.record(db, "document.uploaded", user=handler, claim_id=cid, entity="document", entity_id=d.id, after={"filename": f.name})
        db.add(Job(kind="ingest", lane="cpu", claim_id=cid, document_id=d.id, priority=3, message="Waiting to read pages"))
    claim.status = "intake_processing"
    audit.record(db, "claim.intake_submitted", user=handler, claim_id=cid, entity="claim", entity_id=cid, after={"documents": len(files)})
    workflow.refresh(db, cid)
    return cid


def process(cid: str) -> None:
    from app.services import pipeline  # noqa: F401  (registers handlers)
    from app.services.jobs import runner

    runner.after_job = workflow.refresh
    runner.start()
    t0 = time.time()
    last = None
    while True:
        with SessionLocal() as db:
            rows = dict(db.execute(select(Job.status, func.count()).where(Job.claim_id == cid).group_by(Job.status)).all())
            cur = db.scalars(select(Job).where(Job.claim_id == cid, Job.status == "running")).all()
        line = f"[{time.time() - t0:6.0f}s] " + " ".join(f"{k}={v}" for k, v in sorted(rows.items())) + "  " + \
               "; ".join(f"{j.kind}:{j.document_id}" for j in cur)
        if line[9:] != last:
            print(line, flush=True)
            last = line[9:]
        if not rows.get("queued") and not rows.get("running"):
            break
        time.sleep(3)
    runner.stop()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--process", action="store_true")
    ap.add_argument("--set", default="showcase", choices=sorted(SETS))
    ap.add_argument("--photos", type=Path, default=Path(__file__).parent / "photos")
    ap.add_argument("--v21", action="store_true", help="also seed the PRD v2.1 showcase CLM-78500 + CLM-78501/78502")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.reset:
        reset()
    init_db()
    with SessionLocal() as db:
        seed_users(db)
        seed_portfolio(db)
        cid = seed_demo(db, a.set, a.photos)
        extra = []
        if a.v21:
            from seed.showcase import seed_showcase
            from seed import showcase_data

            extra = [seed_showcase(db, photos_dir=a.photos), *showcase_data.SMALL_CLAIMS]
        db.commit()
    print(f"Seeded users ({len(USERS)}), demo claim {cid}, portfolio claims ({len(PORTFOLIO)}). Password: DEMO_PASSWORD in backend/.env")
    if extra:
        print("PRD v2.1 showcase claims:", ", ".join(extra))
    if a.process:
        for c in [cid, *extra]:
            process(c)


if __name__ == "__main__":
    main()
