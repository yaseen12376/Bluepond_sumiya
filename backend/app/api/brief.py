"""The claim's Brief (UI v2, 26 Nov 2026): the few facts the claim page opens on, in one call.

"Answer first, proof on demand": four key figures, each with where it comes from, then the counts the folded
"Everything else" section shows. Money is a string (Decimal, two places). The insight cards and the Bottom line keep their
own endpoints (api/review.py), so asking for the Brief never queues the local model.

Potential leakage is not a saving until a reviewer confirms it (PRD §7): the open-findings figure carries the amounts under
review, the invoice leakage and the estimate variance apart (they can describe the same overcharge, so they are never added
up), and what reviewers confirmed is a separate number.
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import exposure, get_claim, j
from app.api.settlement import LEAKAGE, by_status
from app.db import get_db, now
from app.models import INACTIVE, OPEN_FINDING, PACKET, AIOutput, Document, Finding, Payment, User
from app.money import fmt
from app.services import settlement as stl
from app.services import workflow
from app.services.auth import current_user
from app.services.rules import estimate as est_rules
from app.vision.schemas import DOC_LABELS

router = APIRouter(prefix="/api/claims", tags=["brief"])

CALC_LABEL = {"draft": "Draft settlement", "submitted": "Recommended settlement", "returned": "Settlement sent back",
              "approved": "Approved settlement", "rejected": "Settlement rejected"}
PAID = ("sent", "confirmed", "verified")
BLOCKING = ("blocker", "high")


def _settlement(db: Session, claim_id: str) -> dict:
    """Paid when a settlement payment went out, else the current calculation's net, else not calculated yet."""
    out = [p for p in db.scalars(select(Payment).where(Payment.claim_id == claim_id, Payment.kind == "settlement"))
           if p.status in PAID]
    if out:
        total = sum((p.amount for p in out), Decimal("0"))
        return {"key": "settlement", "label": "Paid", "amount": fmt(total), "value": None, "refs": [],
                "note": f"{len(out)} settlement payment{'' if len(out) == 1 else 's'}"}
    calc = stl.latest(db, claim_id)
    if not calc:
        return {"key": "settlement", "label": "Settlement", "amount": None, "value": None, "refs": [],
                "note": "Not calculated yet"}
    return {"key": "settlement", "label": CALC_LABEL.get(calc.status, "Settlement"), "amount": (calc.result or {}).get("net"),
            "value": None, "refs": [], "note": "Net amount in the current calculation", "calculation_id": calc.id}


def _open_findings(fs: list[Finding], open_items: int) -> dict:
    """The Brief's count (the user's choice, 2 Dec 2026): every open item of every stage, the total the stage tracker adds
    up to (findings, readings to check, inventory items nobody decided), so the Brief, the tracker and the pages agree."""
    open_ = [f for f in fs if f.status in OPEN_FINDING]
    leak = by_status([f for f in fs if f.stage_key == "supporting" and f.category in LEAKAGE])
    var = by_status([f for f in fs if f.stage_key == "estimate" and f.category in est_rules.CATEGORY])
    return {"key": "open", "label": "Open items", "amount": None, "value": open_items, "refs": [],
            "blocking": sum(f.severity in BLOCKING for f in open_),
            "leakage_under_review": leak["under_review"], "leakage_confirmed": leak["confirmed"],
            "variance_under_review": var["under_review"], "variance_confirmed": var["confirmed"],
            "note": "Potential leakage is not a saving until a reviewer confirms it"}


@router.get("/{claim_id}/brief")
def brief(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    fs = list(db.scalars(select(Finding).where(Finding.claim_id == c.id)))
    ex = exposure(db, c)
    figures = [
        {"key": "reported", "label": "Reported", "amount": j(c.reported_amount), "value": None, "refs": [],
         "note": "On the first notice of loss"},
        {"key": "exposure", "label": "Current exposure", "amount": ex["amount"], "value": None, "refs": ex["refs"],
         "note": ex["basis"]},
        _settlement(db, c.id),
        _open_findings(fs, sum(x.open for x in workflow.stage_counts(db, c.id).values())),
    ]
    open_ = [f for f in fs if f.status in OPEN_FINDING]
    docs = [d for d in db.scalars(select(Document).where(Document.claim_id == c.id, Document.status.notin_(INACTIVE)))
            if (d.doc_type_corrected or d.doc_type or "") != PACKET]
    types = Counter(d.doc_type_corrected or d.doc_type or "unclassified" for d in docs)
    waiting = db.scalar(select(func.count()).select_from(AIOutput).where(
        AIOutput.claim_id == c.id, AIOutput.needs_review.is_(True), AIOutput.review_status == "unreviewed")) or 0
    reviewed = db.scalar(select(func.count()).select_from(AIOutput).where(
        AIOutput.claim_id == c.id, AIOutput.review_status != "unreviewed")) or 0
    return {
        "claim_id": c.id, "as_of": j(now()), "figures": figures,
        "findings": {"open": len(open_), "blocking": sum(f.severity in BLOCKING for f in open_), "closed": len(fs) - len(open_),
                     "open_by_stage": dict(Counter(f.stage_key for f in open_))},
        "ai": {"waiting": waiting, "reviewed": reviewed},
        "documents": {"total": len(docs), "photos": types.get("photo", 0),
                      "by_type": [{"type": t, "label": DOC_LABELS.get(t, t.replace("_", " ").capitalize()), "count": n}
                                  for t, n in types.most_common()]},
    }
