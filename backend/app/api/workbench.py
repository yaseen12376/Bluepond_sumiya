"""Adjuster Workbench (PRD v2.1 §6): Proceeding, Needs Review, Ineligible / Hold, Processing Issues and My Queue.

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
              limit: int = Query(200, ge=1, le=500), offset: int = Query(0, ge=0),
              db: Session = Depends(get_db), user: User = Depends(require("claim.view"))):
    if queue not in queues.QUEUE_KEYS:
        raise HTTPException(400, f"Unknown queue '{queue}'")
    if month and not (len(month) == 7 and month[4] == "-" and month[:4].isdigit() and month[5:].isdigit()):
        raise HTTPException(400, "month must look like 2026-11")
    try:
        period = {"date_from": queues.day(date_from, "from"), "date_to": queues.day(date_to, "to")}
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    f = queues.Filters(category=category or None, adjuster=adjuster or None, month=month or None, stage=stage or None,
                       loss_type=loss_type or None, q=(q or "").strip() or None, reopened=reopened, **period)
    ctx = queues.load(db)
    rows = queues.rows_for(db, ctx, queue, f, user)
    return {"queue": queue, "queues": [{"key": k, "label": lbl} for k, lbl in queues.QUEUES], "counts": queues.counts(ctx, f, user),
            "filters": f.active(), "total": len(rows), "rows": rows[offset:offset + limit], "as_of": j(now()),
            "review_sla_days": queues.REVIEW_SLA_DAYS}
