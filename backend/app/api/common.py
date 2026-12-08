from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import CLAIM_STATUSES, INACTIVE, OPEN_FINDING, PACKET, AIOutput, Claim, Document, Finding, User
from app.services import facts
from app.services.auth import role_label, user_perms


def j(v):
    """JSON-safe conversion (Decimal as exact string)."""
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, dict):
        return {k: j(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [j(x) for x in v]
    return v


class JSONBody(JSONResponse):
    """The bytes FastAPI sends for a route's dict, without its jsonable_encoder pass over every value first:
    Starlette's json.dumps, with jsonable_encoder only for a value json cannot write itself (a Decimal, a date ...).
    For the largest bodies: CLM-90009's /financials is 8.3 MB, and jsonable_encoder took 1.1 s over its 1.4 million
    values before json.dumps wrote them in 0.13 s (2 Dec 2026). Unlike jsonable_encoder it keeps dict keys that start
    with "_sa" (SQLAlchemy state), so keep such keys out of a body sent this way."""

    def render(self, content) -> bytes:
        return json.dumps(content, ensure_ascii=False, allow_nan=False, indent=None, separators=(",", ":"),
                          default=jsonable_encoder).encode("utf-8")


def get_claim(db: Session, claim_id: str) -> Claim:
    """The claim, or 404; 410 once it was removed (services/removal.py), so every claim screen and action stops."""
    c = db.get(Claim, claim_id)
    if not c:
        raise HTTPException(404, f"Claim {claim_id} not found")
    if c.removed_at:  # no-store: browsers keep a plain 410 as permanent, and a restored claim would still look removed
        raise HTTPException(410, f"Claim {claim_id} was removed. Restore it from the Removed list in Claims.",
                            headers={"Cache-Control": "no-store"})
    return c


def user_view(u: User) -> dict:
    return {"id": u.id, "username": u.username, "name": u.name, "role": u.role, "role_label": role_label(u.role),
            "title": u.title, "initials": "".join(p[0] for p in u.name.split()[:2]).upper(), "perms": user_perms(u),
            "authority_limit": j(u.authority_limit)}


STATUS_LABELS = {s: s.replace("_", " ").title() for s in CLAIM_STATUSES}


def exposure(db: Session, claim: Claim) -> dict:
    adj = facts.fields(db, claim.id, "adjuster_report")
    est = facts.fields(db, claim.id, "estimate")
    from app.vision.grounding import to_decimal

    res = to_decimal((adj.get("recommended_reserve") or {}).get("value"))
    exp = to_decimal((adj.get("expense_reserve") or {}).get("value"))
    if res is not None:
        return {"amount": j(res + (exp or 0)), "basis": "Adjuster recommended reserve" + (" + expense reserve" if exp else ""),
                "refs": (adj["recommended_reserve"].get("refs") or [])}
    rcv = to_decimal((est.get("rcv") or {}).get("value"))
    if rcv is not None:
        return {"amount": j(rcv), "basis": "Latest estimate RCV", "refs": est["rcv"].get("refs") or []}
    return {"amount": j(claim.reported_amount), "basis": "Reported amount (FNOL)", "refs": []}


def claim_card(db: Session, c: Claim, users: dict[str, User] | None = None) -> dict:
    users = users or {}
    n_docs = db.scalar(select(func.count()).select_from(Document).where(  # a split file counts as its parts
        Document.claim_id == c.id, Document.status.notin_(INACTIVE),
        func.coalesce(Document.doc_type_corrected, Document.doc_type, "") != PACKET))
    n_open = db.scalar(select(func.count()).select_from(Finding).where(Finding.claim_id == c.id, Finding.status.in_(OPEN_FINDING)))
    n_rev = db.scalar(select(func.count()).select_from(AIOutput).where(AIOutput.claim_id == c.id, AIOutput.needs_review.is_(True),
                                                                      AIOutput.review_status == "unreviewed"))
    cur = next((s for s in c.stages if s.status not in ("completed", "waived")), None)
    owner = users.get(c.assigned_to)
    return {"id": c.id, "insured_name": c.insured_name, "policy_number": c.policy_number, "carrier": c.carrier,
            "loss_type": c.loss_type, "loss_date": j(c.loss_date), "reported_date": j(c.reported_date),
            "property_address": c.property_address, "reported_amount": j(c.reported_amount), "currency": c.currency,
            "status": c.status, "status_label": STATUS_LABELS.get(c.status, c.status), "priority": c.priority,
            "assigned_to": owner.name if owner else None, "documents": n_docs, "open_exceptions": n_open,
            "items_to_review": n_rev, "current_stage": cur.key if cur else None, "updated_at": j(c.updated_at),
            "business_segment": c.business_segment,
            "created_at": j(c.created_at)}
