"""Leadership Dashboard (PRD v2.1 §3.3, §4, §20): portfolio KPIs, leakage identified vs addressed, cycle time; every metric
drills through to a filtered Workbench.

Leadership only (`portfolio.view`): an Adjuster gets 403. Definitions, so a figure never disagrees with a claim:
- leakage identified  = the potential amounts on findings (a finding that is no longer present is left out); it is NOT savings;
- leakage addressed   = findings a reviewer accepted with financial treatment "adjust" (the amount that changes the settlement);
- under review        = still open or evidence requested; dismissed = rejected, waived, unable to verify, not applicable;
- month               = the month the claim was received; Business Income findings are excluded everywhere.
Money is a Decimal string; durations are hours/days (floats, never money). `drill` is a Workbench query string.
"""
from __future__ import annotations

import statistics
from collections import Counter
from decimal import Decimal
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api import reports as rep
from app.api.common import j
from app.config import settings
from app.db import get_db, now
from app.models import OPEN_FINDING, STAGES, Claim, Finding, User
from app.money import fmt
from app.services import queues
from app.services.auth import require

router = APIRouter(prefix="/api/leadership", tags=["leadership"], dependencies=[Depends(require("portfolio.view"))])
D0 = Decimal("0")
UNDER = ("open", "under_review")
DISMISSED = ("rejected", "waived", "unable_to_verify", "not_applicable")


def drill(queue: str = "all", **kw: str | None) -> str:
    p = {"queue": queue, **{k: v for k, v in kw.items() if v}}
    return "/workbench?" + urlencode(p)


def _amt(f: Finding) -> Decimal:
    """The potential amount of a finding; once accepted, the amount the reviewer confirmed."""
    d = f.disposition or {}
    v = d.get("amount") if f.status == "accepted" and d.get("amount") not in (None, "") else f.amount
    return Decimal(str(v)) if v not in (None, "") else D0


def addressed(f: Finding) -> bool:
    """Accepted with financial treatment 'adjust': the only state that changes money (PRD §15)."""
    return f.status == "accepted" and (f.disposition or {}).get("treatment") == "adjust"


def split(fs: list[Finding]) -> dict:
    """Identified vs addressed, with the states between kept apart. Findings without an amount carry no money."""
    out = {"identified": D0, "under_review": D0, "addressed": D0, "accepted_no_adjustment": D0, "dismissed": D0}
    n = {"findings": 0, "under_review": 0, "addressed": 0}
    for f in fs:
        if f.status == "resolved":
            continue  # the condition is no longer present
        a = _amt(f)
        if a <= 0:
            continue
        out["identified"] += a
        n["findings"] += 1
        if f.status in UNDER:
            out["under_review"] += a
            n["under_review"] += 1
        elif addressed(f):
            out["addressed"] += a
            n["addressed"] += 1
        elif f.status == "accepted":
            out["accepted_no_adjustment"] += a
        elif f.status in DISMISSED:
            out["dismissed"] += a
    return {**{k: fmt(v) for k, v in out.items()}, "counts": n}


def _median(xs: list[float]) -> float | None:
    return round(statistics.median(xs), 2) if xs else None


# The day a reporting period reads (the Claim Audit System prototype's "Sort by Date", 8 Dec 2026): the day received
# (default, as before), the date of loss, or the day the audit was done (queues.day_of). Drill links carry it too.
DATE_BASES = queues.DATE_BASES


def build_summary(db: Session, date_from: str | None = None, date_to: str | None = None, basis: str = "received") -> dict:
    """The portfolio, or the claims received in a reporting period (all pages, 5 Dec 2026: the dashboard's Month /
    Quarter / Year / Custom switch). Every figure and every drill link reads the same claims. `basis` picks the day the
    period reads (DATE_BASES)."""
    ctx = queues.load(db)
    if date_from or date_to:
        ctx.claims = [c for c in ctx.claims if queues.in_period(c, date_from, date_to, basis)]
    period = {"from": date_from, "to": date_to}
    # a drill opens the same claims: the Workbench reads the period on the same day (its `date`)
    link = {**period, "date": basis if basis != "received" and (date_from or date_to) else None}

    def dr(queue: str = "all", **kw: str | None) -> str:
        return drill(queue, **link, **kw)

    f0 = queues.Filters()
    live = ctx.claims
    open_ = [c for c in live if c.status not in queues.CLOSED]
    all_f = [f for c in live for f in ctx.findings.get(c.id, [])]
    counts = queues.counts(ctx, f0, None)
    anchor = now()

    cats: dict[str, list[Finding]] = {}
    for f in all_f:
        cats.setdefault(f.category or "other", []).append(f)
    by_category = []
    for k, fs in cats.items():
        s = split(fs)
        if s["counts"]["findings"] or any(x.status in OPEN_FINDING for x in fs):
            by_category.append({"category": k, "label": queues.category_label(k), "open_findings": sum(x.status in OPEN_FINDING for x in fs),
                                **s, "drill": dr("all", category=k)})
    by_category.sort(key=lambda r: (-Decimal(r["identified"]), r["label"]))

    months: dict[str, list[Claim]] = {}
    for c in live:
        months.setdefault(c.created_at.strftime("%Y-%m"), []).append(c)
    trend = []
    for m in sorted(months)[-12:]:
        s = split([f for c in months[m] for f in ctx.findings.get(c.id, [])])
        trend.append({"month": m, "claims": len(months[m]), "identified": s["identified"], "addressed": s["addressed"],
                      "audited": sum(ctx.audit.get(c.id) == "valid" for c in months[m]), "drill": dr("all", month=m)})

    # Audit Outcome (the client's prototype, 7 Dec 2026): an audited claim has nothing open for a person (Valid); it is
    # "with leakage" only when a reviewer confirmed leakage on it with a settlement adjustment (potential leakage is not
    # savings); every other claim is still a pending audit
    audited = [c for c in live if ctx.audit.get(c.id) == "valid"]
    with_leak = sum(any(addressed(f) for f in ctx.findings.get(c.id, [])) for c in audited)
    outcome = {"without": len(audited) - with_leak, "with": with_leak, "pending": len(live) - len(audited),
               "drill_audited": dr("all", audit="valid"), "drill_pending": dr("all", audit="invalid")}

    adjusters = []
    for key, name, username in [*((u.id, u.name, u.username) for u in ctx.users.values() if u.role == "adjuster"), (None, "Unassigned", "unassigned")]:
        cs = [c for c in live if c.assigned_to == key]
        if not cs:
            continue
        oc = [c for c in cs if c.status not in queues.CLOSED]
        s = split([f for c in cs for f in ctx.findings.get(c.id, [])])
        nr = sum("needs_review" in queues.memberships(ctx, c, None) for c in oc)
        closed = [(c.closed_at - c.created_at).total_seconds() / 86400 for c in cs if c.closed_at]
        adjusters.append({"id": key, "name": name, "claims": len(cs), "open": len(oc), "needs_review": nr,
                          "flags": sum(len(queues._open(ctx, c.id)) for c in oc), "identified": s["identified"], "addressed": s["addressed"],
                          "median_cycle_days": _median(closed), "drill": dr("all", adjuster=username),
                          "drill_review": dr("needs_review", adjuster=username)})
    adjusters.sort(key=lambda r: (-r["open"], r["name"]))

    closed_days = [(c.closed_at - c.created_at).total_seconds() / 86400 for c in live if c.closed_at]
    stages = []
    for key, label in STAGES:
        hrs = []
        for c in live:
            for s in c.stages:
                if s.key == key and s.status == "completed" and s.started_at and s.completed_at and s.completed_at >= s.started_at:
                    hrs.append((s.completed_at - s.started_at).total_seconds() / 3600)
        stages.append({"stage": key, "label": label, "median_hours": _median(hrs), "timed": len(hrs),
                       "waiting": sum(1 for c in open_ if queues.norm_stage(queues.workflow_stage(c)) == key),
                       "drill": dr("all", stage=key)})
    ages = [(anchor - c.created_at).total_seconds() / 86400 for c in open_]
    overdue = sum(1 for c in open_ if "needs_review" in queues.memberships(ctx, c, None) and queues.review_info(db, ctx, c)["overdue"])

    allsplit = split(all_f)
    reopened = [c for c in live if c.id in ctx.reopened]
    return {
        "as_of": j(anchor), "period": period, "ruleset": settings.ruleset, "currencies": sorted({c.currency or "USD" for c in live}) or ["USD"],
        "kpis": {
            "claims": {"value": len(live), "open": len(open_), "closed": len(live) - len(open_), "drill": dr("all")},
            "needs_review": {"value": counts["needs_review"], "overdue": overdue, "drill": dr("needs_review")},
            "ineligible_hold": {"value": counts["ineligible_hold"], "drill": dr("ineligible_hold")},
            "processing_issues": {"value": counts["processing_issues"], "drill": dr("processing_issues")},
            "open_exposure": {"amount": fmt(sum((c.reported_amount for c in open_ if c.reported_amount is not None), D0)), "drill": dr("all")},
            "reopened": {"value": len(reopened), "drill": dr("all", reopened="1")},
        },
        "leakage": {**allsplit, "note": "Identified is the potential amount flagged on findings, not savings. Addressed is what a reviewer accepted "
                                        "with a settlement adjustment.", "drill": dr("all"), "drill_review": dr("needs_review")},
        "by_category": by_category, "trend": trend, "outcome": outcome,
        "review_mix": [{"queue": k, "label": lbl, "count": counts[k], "drill": dr(k)} for k, lbl in queues.QUEUES if k != "my_queue"],
        "by_adjuster": adjusters,
        "cycle": {"closed_claims": len(closed_days), "median_days_to_close": _median(closed_days),
                  "median_open_age_days": _median(ages), "stages": stages, "overdue_reviews": overdue,
                  "review_sla_days": queues.REVIEW_SLA_DAYS},
        "reopen": {"claims": len(reopened), "rate": round(len(reopened) / len(live), 4) if live else None, "drill": dr("all", reopened="1")},
        "flag_mix": dict(Counter(f.severity for f in all_f if f.status in OPEN_FINDING)),
    }


def _period(date_from: str | None, date_to: str | None) -> tuple[str | None, str | None]:
    """The reporting period's bounds as ISO days, or a 400 for a value that is not a day or a range that runs backwards."""
    try:
        lo, hi = queues.day(date_from, "from"), queues.day(date_to, "to")
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    if lo and hi and lo > hi:
        raise HTTPException(400, "from must be on or before to")
    return lo, hi


@router.get("/summary")
def summary(date_from: str | None = Query(None, alias="from"), date_to: str | None = Query(None, alias="to"),
            date: str = Query("received"), db: Session = Depends(get_db)):
    if date not in DATE_BASES:
        raise HTTPException(400, f"date must be one of {', '.join(DATE_BASES)}")
    return build_summary(db, *_period(date_from, date_to), basis=date)


@router.get("/summary.xlsx")
def summary_xlsx(date_from: str | None = Query(None, alias="from"), date_to: str | None = Query(None, alias="to"),
                 db: Session = Depends(get_db)):
    """The dashboard's Export: the same figures, for the same period, as a workbook."""
    from app.services.exports import dashboard_xlsx
    lo, hi = _period(date_from, date_to)
    name = "dashboard_" + ("_".join(x for x in (lo or "start", hi or now().date().isoformat())) if (lo or hi) else "all") + ".xlsx"
    return Response(dashboard_xlsx.build(build_summary(db, lo, hi)),
                    media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/reports")
def reports(date_from: str | None = Query(None, alias="from"), date_to: str | None = Query(None, alias="to"),
            db: Session = Depends(get_db), user: User = Depends(require("portfolio.view"))):
    """The settlement register, AI quality and productivity views folded in from the old Reports page; the settlement and
    productivity views follow the dashboard's reporting period (AI quality is the model evaluation, not per claim)."""
    return rep.build(db, *_period(date_from, date_to))

