"""Claims Workbench (PRD v2.1 §6): Proceeding, Needs Review, Ineligible / Hold, Processing Issues and My Queue, and (the
client's prototype, 7 Dec 2026) every claim by audit status (Valid / Invalid / Failed / Processing), Business Segment,
audit stage and Date of Loss, sortable by column.

One call returns the queue counts and the rows of the selected queue. Filters are the URL search params of the page, so a
Leadership metric can drill through to exactly the claims behind it. Retrying a failed document uses the existing
`POST /api/documents/{id}/reprocess`. Membership rules live in `services/queues.py`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db import get_db, now
from app.api.common import j
from app.models import User
from app.services import queues
from app.services.auth import require

router = APIRouter(prefix="/api/workbench", tags=["workbench"])


@router.get("")
def workbench(queue: str = "needs_review", category: str | None = None, adjuster: str | None = None, month: str | None = None,
              stage: str | None = None, loss_type: str | None = None, q: str | None = None, reopened: bool = False,
              date_from: str | None = Query(None, alias="from"), date_to: str | None = Query(None, alias="to"),
              segment: str | None = None, audit: str | None = None, step: str | None = None,
              dol_from: str | None = None, dol_to: str | None = None, sort: str | None = None,
              date: str | None = None, limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
              db: Session = Depends(get_db), user: User = Depends(require("claim.view"))):
    if queue not in queues.QUEUE_KEYS:
        raise HTTPException(400, f"Unknown queue '{queue}'")
    if month and not (len(month) == 7 and month[4] == "-" and month[:4].isdigit() and month[5:].isdigit()):
        raise HTTPException(400, "month must look like 2026-11")
    if segment and segment not in ("SMB", "MMB", "none"):
        raise HTTPException(400, "segment must be SMB, MMB or none")
    if audit and audit not in queues.AUDIT:
        raise HTTPException(400, f"audit must be one of {', '.join(queues.AUDIT)}")
    if step and step not in queues.STEPS:
        raise HTTPException(400, f"step must be one of {', '.join(queues.STEPS)}")
    if date and date not in queues.DATE_BASES:
        raise HTTPException(400, f"date must be one of {', '.join(queues.DATE_BASES)}")
    try:
        period = {"date_from": queues.day(date_from, "from"), "date_to": queues.day(date_to, "to"),
                  "dol_from": queues.day(dol_from, "dol_from"), "dol_to": queues.day(dol_to, "dol_to")}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    f = queues.Filters(category=category or None, adjuster=adjuster or None, month=month or None, stage=stage or None,
                       loss_type=loss_type or None, q=(q or "").strip() or None, reopened=reopened,
                       segment=segment or None, audit=audit or None, step=step or None,
                       date_basis=None if date in (None, "", "received") else date, **period)
    ctx = queues.load(db)
    rows = queues.sort_rows(queues.rows_for(db, ctx, queue, f, user), sort)
    return {"queue": queue, "queues": [{"key": k, "label": lbl} for k, lbl in queues.QUEUES], "counts": queues.counts(ctx, f, user),
            "audit_counts": queues.audit_counts(ctx, f), "filters": f.active(), "total": len(rows),
            "rows": rows[offset:offset + limit], "as_of": j(now()), "review_sla_days": queues.REVIEW_SLA_DAYS,
            "steps": [{"key": k, "label": v} for k, v in queues.STEP_LABELS.items()]}
