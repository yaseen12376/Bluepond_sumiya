"""Central Audit Trail and exports (PRD v2.1 §15.4-15.5, §23.3-23.4): the event log, Export Audit Trail .xlsx and the per-claim Audit Checklist .xlsx."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.common import get_claim
from app.db import get_db, now
from app.models import LEGACY_STAGE, AuditEvent, Claim, Document, User, stage_key
from app.models import STAGES as STAGE_LIST
from app.services import audit
from app.services.auth import require, role_label
from app.services.exports import audit_xlsx, checklist_xlsx
from app.stages import label as stage_label
from app.stages import route as stage_route

router = APIRouter(prefix="/api", tags=["audit"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_EXPORT = 50000


def _list(v: list[str] | None) -> list[str]:
    out: list[str] = []
    for item in v or []:
        out += [x.strip() for x in item.split(",") if x.strip()]
    return out


class Filters:
    def __init__(self, claim, date_from, date_to, stage, action, actor, status):
        self.claims, self.date_from, self.date_to = _list(claim), date_from, date_to
        self.stage, self.action, self.actor, self.status = stage, action, actor, status

    def as_dict(self) -> dict:
        return {"claims": self.claims, "date_from": self.date_from.isoformat() if self.date_from else None,
                "date_to": self.date_to.isoformat() if self.date_to else None,
                "stage": stage_label(self.stage) if self.stage else None, "action": self.action, "actor": self.actor,
                "status": self.status}


def filters(claim: list[str] | None = Query(None), date_from: date | None = None, date_to: date | None = None,
            stage: str | None = None, action: str | None = None, actor: str | None = None, status: str | None = None) -> Filters:
    return Filters(claim, date_from, date_to, stage or None, action or None, actor or None, status or None)


def _stmt(f: Filters):
    q = select(AuditEvent)
    if f.claims:
        q = q.where(AuditEvent.claim_id.in_(f.claims))
    if f.date_from:
        q = q.where(AuditEvent.at >= datetime.combine(f.date_from, time.min))
    if f.date_to:
        q = q.where(AuditEvent.at < datetime.combine(f.date_to + timedelta(days=1), time.min))
    if f.stage:
        keys = {f.stage, *[old for old, new in LEGACY_STAGE.items() if new == f.stage]}
        q = q.where(AuditEvent.stage_key.in_(keys))
    if f.action:  # exact event type, or a family when it ends with "." (e.g. "finding.")
        q = q.where(AuditEvent.action.like(f.action + "%") if f.action.endswith(".") else AuditEvent.action == f.action)
    if f.actor:
        q = q.where(or_(AuditEvent.actor_id == f.actor, AuditEvent.actor_name == f.actor))
    if f.status:  # the status an event moved something to (finding, document, claim, stage ...)
        q = q.where(AuditEvent.after["status"].as_string() == f.status)
    return q


def _view(e: AuditEvent, claims: dict[str, Claim], docs: dict[str, Document]) -> dict:
    sk = stage_key(e.stage_key)
    ref = e.source_ref if isinstance(e.source_ref, dict) else None
    d = docs.get((ref or {}).get("document_id") or "")
    after = e.after if isinstance(e.after, dict) else {}
    c = claims.get(e.claim_id or "")
    return {"id": e.id, "at": e.at.isoformat(), "claim_id": e.claim_id, "insured": c.insured_name if c else None,
            "stage": sk, "stage_label": stage_label(sk) if sk else None,
            "stage_href": f"/claims/{e.claim_id}/{stage_route(sk)}" if e.claim_id and sk else None,
            "action": e.action, "actor": e.actor_name, "actor_type": e.actor_type or ("system" if e.actor_role == "system" else "user"),
            "role": role_label(e.actor_role) if e.actor_role and e.actor_role != "system" else None, "entity": e.entity,
            "entity_id": e.entity_id, "before": e.before, "after": e.after, "reason": e.reason, "model": e.model,
            "rule_version": e.rule_version, "config_version": e.config_version, "finding_id": e.finding_id,
            "correlation_id": e.correlation_id, "status": after.get("status") if isinstance(after.get("status"), str) else None,
            "source": {"document_id": d.id if d else ref.get("document_id") if ref else None, "document": d.filename if d else None,
                       "page": ref.get("page") if ref else None,
                       "href": (f"/claims/{e.claim_id}/documents/{ref['document_id']}" + (f"?page={ref['page']}" if ref.get("page") else ""))
                       if ref and ref.get("document_id") and e.claim_id else None} if ref else None}


@router.get("/audit/events")
def events(f: Filters = Depends(filters), page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200),
           user: User = Depends(require("audit.view")), db: Session = Depends(get_db)):
    q = _stmt(f)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    cids = {e.claim_id for e in rows if e.claim_id}
    claims = {c.id: c for c in db.scalars(select(Claim).where(Claim.id.in_(cids)))} if cids else {}
    dids = {e.source_ref.get("document_id") for e in rows if isinstance(e.source_ref, dict)} - {None}
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.id.in_(dids)))} if dids else {}
    return {"items": [_view(e, claims, docs) for e in rows], "total": total, "page": page, "page_size": page_size,
            "pages": max(1, -(-total // page_size))}


@router.get("/audit/facets")
def facets(user: User = Depends(require("audit.view")), db: Session = Depends(get_db)):
    """Options for the filter bar: event types, actors, statuses and the claims that have events."""
    actions = db.scalars(select(AuditEvent.action).distinct().order_by(AuditEvent.action)).all()
    actors = db.execute(select(AuditEvent.actor_name, func.count()).where(AuditEvent.actor_name.is_not(None))
                        .group_by(AuditEvent.actor_name).order_by(AuditEvent.actor_name)).all()
    claims = db.execute(select(Claim.id, Claim.insured_name).where(Claim.id.in_(select(AuditEvent.claim_id).distinct()))
                        .order_by(Claim.id)).all()
    return {"actions": actions, "actors": [a for a, _ in actors], "stages": [{"key": k, "label": lab} for k, lab in STAGE_LIST],
            "statuses": ["open", "under_review", "accepted", "rejected", "resolved", "waived", "unable_to_verify", "not_applicable"],
            "claims": [{"id": i, "insured": n} for i, n in claims]}


@router.get("/audit/export.xlsx")
def export_audit(f: Filters = Depends(filters), user: User = Depends(require("audit.export")), db: Session = Depends(get_db)):
    rows = db.scalars(_stmt(f).order_by(AuditEvent.at, AuditEvent.id).limit(MAX_EXPORT)).all()
    at = now()
    data = audit_xlsx.build(db, list(rows), f.as_dict(), user, at)
    audit.record(db, "audit.export", user=user, entity="audit_trail", after={"events": len(rows), "filters": f.as_dict()},
                 reason="Export Audit Trail (.xlsx)")
    db.commit()
    return Response(data, media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="audit-trail-{at:%Y%m%d-%H%M}.xlsx"', "Cache-Control": "no-store"})


@router.get("/claims/{claim_id}/audit-checklist.xlsx")
def audit_checklist(claim_id: str, user: User = Depends(require("audit.export")), db: Session = Depends(get_db)):
    claim = get_claim(db, claim_id)
    row, data, reused = checklist_xlsx.generate(db, claim, user)
    return Response(data, media_type=XLSX, headers={
        "Content-Disposition": f'attachment; filename="audit-checklist-{claim.id}-{row.created_at:%Y%m%d-%H%M}.xlsx"',
        "Cache-Control": "no-store", "X-Checklist-Export": row.id, "X-Checklist-Sha256": row.sha256,
        "X-Checklist-Reused": "1" if reused else "0"})
