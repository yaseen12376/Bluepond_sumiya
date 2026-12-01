"""Seed the showcase claim CLM-78500 and the small claims CLM-78501 / CLM-78502 with their documents.

  from seed.showcase import seed_showcase;  seed_showcase(db, photos_dir=None)

Uses the same service functions as seed/seed.py (storage.save_original, Document + ingest Job, audit, workflow). Returns
early when CLM-78500 already exists. The PDFs come from `python -m seed.generate_showcase` (run here when missing).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from app.db import new_id
from app.models import Claim, Document, Job, User
from app.services import audit, storage, workflow
from seed import showcase_data as S

HERE = Path(__file__).parent
OUT = HERE / "out" / S.CLAIM_ID
SMALL = HERE.parent / "samples" / "inbox" / "small_claims"
IMAGES = (".jpg", ".jpeg", ".png", ".webp")
DOCS = ["fnol.pdf", "policy.pdf", "sov.pdf", "endorsement_END-03.pdf", "adjuster_report_1.pdf", "adjuster_report_2.pdf",
        "plumber_report.pdf", "drying_log.pdf", "estimate_v1.pdf", "estimate_v2.pdf", "invoice_mitigation.pdf",
        "invoice_contractor_A.pdf", "invoice_contractor_B.pdf", "invoice_engineer.pdf", "payment_advice.pdf", "sol_v1.pdf",
        "sol_v2.pdf", "settlement_letter.pdf"]


def _upload(db, claim_id: str, files: list[Path], handler: User | None) -> None:
    uid = handler.id if handler else None
    for f in files:
        data = f.read_bytes()
        pdf = f.suffix.lower() == ".pdf"
        sha, rel = storage.save_original(data, f.name)
        d = Document(id=new_id("DOC"), claim_id=claim_id, filename=f.name, sha256=sha, size=len(data), kind="pdf" if pdf else "image",
                     mime="application/pdf" if pdf else "image/jpeg", storage_path=rel, uploaded_by=uid)
        db.add(d)
        db.flush()
        audit.record(db, "document.uploaded", user=handler, claim_id=claim_id, entity="document", entity_id=d.id, after={"filename": f.name})
        db.add(Job(kind="ingest", lane="cpu", claim_id=claim_id, document_id=d.id, priority=3, message="Waiting to read pages"))


def _claim(db, handler: User | None, *, cid: str, policy_no: str, insured: str, address: str, loss_date: str, reported: str,
           cause: str, description: str, amount: Decimal, contact: dict, files: list[Path], ptype: str, priority: str) -> None:
    claim = Claim(id=cid, policy_number=policy_no, carrier=S.CARRIER, insured_name=insured, property_address=address, property_type=ptype,
                  loss_date=date.fromisoformat(loss_date), reported_date=date.fromisoformat(reported), loss_type="water",
                  cause_of_loss=cause, description=description, reported_amount=amount, contact=contact, status="new",
                  priority=priority, assigned_to="U-EXAMINER", created_by=handler.id if handler else None)
    db.add(claim)
    workflow.ensure_stages(db, claim)
    audit.record(db, "claim.created", user=handler, claim_id=cid, entity="claim", entity_id=cid)
    _upload(db, cid, files, handler)
    claim.status = "intake_processing"
    audit.record(db, "claim.intake_submitted", user=handler, claim_id=cid, entity="claim", entity_id=cid, after={"documents": len(files)})
    workflow.refresh(db, cid)


def seed_showcase(db, *, photos_dir: Path | None = None) -> str:
    """Create CLM-78500 (18 documents + photos) and the small claims CLM-78501 / CLM-78502. Returns the showcase claim id."""
    if db.get(Claim, S.CLAIM_ID):
        return S.CLAIM_ID
    if not all((OUT / f).exists() for f in DOCS) or not (SMALL / "CLM-78501" / "fnol.pdf").exists():
        from seed import generate_showcase  # noqa: PLC0415

        generate_showcase.main()
    handler = db.get(User, "U-HANDLER")
    photos_dir = photos_dir or HERE / "photos"
    files = [OUT / f for f in DOCS]
    for d in (photos_dir, HERE / "photos_showcase"):
        if d and d.exists():
            files += sorted(p for p in d.iterdir() if p.suffix.lower() in IMAGES)
    c = S.CONTACT
    _claim(db, handler, cid=S.CLAIM_ID, policy_no=S.POLICY_NO, insured=S.INSURED_FNOL, address=S.LOC2,
           loss_date=S.DOL, reported=S.REPORTED, cause=S.CAUSE, description=S.NARRATIVE, amount=S.REPORTED_AMOUNT,
           contact={"name": c["name"], "phone": c["phone"], "email": c["email"]}, files=files,
           ptype="Commercial - medical office building", priority="high")
    for cid, d in S.SMALL_CLAIMS.items():
        _claim(db, handler, cid=cid, policy_no=d["policy_no"], insured=d["insured_fnol"], address=d["address"], loss_date=d["dol"],
               reported=d["reported"], cause=d["cause"], description=d["narrative"], amount=d["amount"],
               contact={"name": d["contact"], "phone": d["phone"], "email": d["email"]},
               files=[SMALL / cid / "fnol.pdf", SMALL / cid / "policy.pdf"], ptype="Commercial - medical office", priority="normal")
    return S.CLAIM_ID
