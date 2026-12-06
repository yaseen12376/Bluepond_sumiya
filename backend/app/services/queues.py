"""Workbench queues (PRD v2.1 §6.2-§6.4): which claims can proceed, which need a reviewer, which are ineligible or on hold,
which have processing issues, and which are assigned to the signed-in user.

Queue membership is derived from the claim's records, never stored:
- ineligible_hold  : disposition ineligible_candidate / ineligible_confirmed / on_hold (or claim status on_hold);
- needs_review     : not held, and a disposition of needs_review, or an open finding, an AI read waiting for a person,
                     or a blocked module;
- proceeding       : not held, no open item, disposition eligible (or not set yet and intake is done);
- processing_issues: a failed document or a failed job that nothing has replaced, or disposition processing_failed;
- my_queue         : open claims assigned to the user.
needs_review / proceeding / ineligible_hold are mutually exclusive; processing_issues and my_queue overlap them.
Closed and settled claims are in no queue. Business Income findings are never counted (PRD §8, ICR-08).

The same filters drive Leadership drill-through (`/workbench?queue=needs_review&category=...&adjuster=...&month=...`).
Money is a Decimal string; the strip carries no clauses or extracted fields (PRD §6.3).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import STATUS_LABELS, j
from app.db import now
from app.models import DISPOSITIONS, OPEN_FINDING, AIOutput, Claim, Document, Finding, Job, User
from app.services import workflow
from app.stages import label as stage_label
from app.stages import stage_key as norm_stage
from app.stages import route as stage_route

QUEUES = [("proceeding", "Proceeding"), ("needs_review", "Needs Review"), ("ineligible_hold", "Ineligible / Hold"),
          ("processing_issues", "Processing Issues"), ("my_queue", "My Queue")]
QUEUE_KEYS = [k for k, _ in QUEUES] + ["all"]
REVIEW_SLA_DAYS = 3  # default review turnaround: a reviewer decision is due this many days after the oldest open item appeared
SEV = {"blocker": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
HELD = ("ineligible_candidate", "ineligible_confirmed", "on_hold")
CLOSED = ("closed", "settled")
CATEGORY = {"quantity": "Quantity variance", "price": "Price variance", "duplicate": "Duplicate charge", "total": "Invoice total",
            "authenticity": "Authenticity signals", "comparison": "FNOL vs adjuster", "evidence": "Evidence gaps",
            "scope": "Scope vs photos", "coverage": "Coverage", "completeness": "Completeness", "validation": "Validation",
            "reconciliation": "Estimate reconciliation", "payment": "Prior payments", "out_of_scope": "Out of scope",
            # the rest in words too (5 Dec 2026: the dashboard ring read "Sol" and "Icr")
            "sol": "Statement of loss", "icr": "Initial review", "letter": "Cover letter", "photos": "Photos",
            "progression": "Damage progression", "reserve": "Reserves", "standards": "Standards", "experts": "Experts",
            "expert_fee": "Expert fees", "legacy": "Earlier checks"}
D0 = Decimal("0")


def is_bi(f: Finding) -> bool:
    """Business Income content is excluded from every output and metric (PRD §8, ICR-08)."""
    s = f"{f.code or ''} {f.category or ''}".lower()
    return "business_income" in s or "business income" in s or s.startswith("bi.") or " bi." in s or (f.category or "").lower() == "bi"


def category_label(cat: str | None) -> str:
    return CATEGORY.get(cat or "", (cat or "other").replace("_", " ").capitalize())


@dataclass
class Filters:
    category: str | None = None
    adjuster: str | None = None  # user id, username, name, or "unassigned"
    month: str | None = None  # YYYY-MM the claim was received
    stage: str | None = None
    loss_type: str | None = None
    q: str | None = None
    reopened: bool = False
    # the reporting period (all pages, 5 Dec 2026): the day the claim was received, inclusive, ISO YYYY-MM-DD
    date_from: str | None = None
    date_to: str | None = None

    def active(self) -> dict:
        d = {"category": self.category, "adjuster": self.adjuster, "month": self.month, "stage": self.stage,
             "loss_type": self.loss_type, "q": self.q, "reopened": "1" if self.reopened else None,
             "from": self.date_from, "to": self.date_to}
        return {k: v for k, v in d.items() if v}


@dataclass
class Ctx:
    """Everything the queues need, read once (a handful of queries, not one per claim)."""
    claims: list[Claim]
    users: dict[str, User]
    findings: dict[str, list[Finding]] = field(default_factory=lambda: defaultdict(list))  # all non-BI findings by claim
    reviews: dict[str, list[AIOutput]] = field(default_factory=lambda: defaultdict(list))  # AI reads waiting for a person
    failures: dict[str, list[dict]] = field(default_factory=lambda: defaultdict(list))
    reopened: set[str] = field(default_factory=set)


def load(db: Session) -> Ctx:
    from app.models import AuditEvent  # local: keeps this module importable without pulling every table at import time
    claims = db.scalars(select(Claim).where(Claim.removed_at.is_(None)).order_by(Claim.updated_at.desc())).all()
    ids = {c.id for c in claims}
    ctx = Ctx(claims=claims, users={u.id: u for u in db.scalars(select(User))})
    for f in db.scalars(select(Finding)):
        if f.claim_id in ids and not is_bi(f):
            ctx.findings[f.claim_id].append(f)
    for o in db.scalars(select(AIOutput).where(AIOutput.needs_review.is_(True), AIOutput.review_status == "unreviewed")):
        if o.claim_id in ids:
            ctx.reviews[o.claim_id].append(o)
    docs = {d.id: d for d in db.scalars(select(Document)) if d.claim_id in ids}
    seen: set[str] = set()
    jobs = [x for x in db.scalars(select(Job).order_by(Job.id)) if x.claim_id in ids]
    for jb in reversed(jobs):  # newest first
        if jb.status != "failed":
            continue
        d = docs.get(jb.document_id or "")
        if d and d.status in ("processed", "needs_review", "retired", "duplicate"):
            continue  # the file has been read since
        if any(o.id > jb.id and o.claim_id == jb.claim_id and o.document_id == jb.document_id and o.kind == jb.kind
               and o.status in ("done", "queued", "running") for o in jobs):
            continue  # a later run replaced it
        if d:
            seen.add(d.id)
        ctx.failures[jb.claim_id].append({"document_id": d.id if d else None, "filename": d.filename if d else None, "job_kind": jb.kind,
                                          "error": (jb.message or jb.error or "Processing failed")[:200], "at": j(jb.finished_at or jb.created_at)})
    for d in docs.values():
        if d.status == "failed" and d.id not in seen:
            ctx.failures[d.claim_id].append({"document_id": d.id, "filename": d.filename, "job_kind": "ingest",
                                             "error": (d.status_detail or "The file could not be read")[:200], "at": j(d.uploaded_at)})
    for e in db.scalars(select(AuditEvent).where(AuditEvent.action.in_(("claim.reopened", "stage.reopened")))):
        if e.claim_id in ids:
            ctx.reopened.add(e.claim_id)
    return ctx


def _open(ctx: Ctx, cid: str) -> list[Finding]:
    return sorted((f for f in ctx.findings.get(cid, []) if f.status in OPEN_FINDING), key=lambda f: (SEV.get(f.severity, 5), f.created_at))


def _owner(ctx: Ctx, c: Claim, stage_key: str | None) -> str | None:
    st = next((s for s in c.stages if s.key == stage_key), None) if stage_key else None
    u = ctx.users.get(st.owner_id) if st and st.owner_id else ctx.users.get(c.assigned_to or "")
    return u.name if u else None


def _month(c: Claim) -> str:
    return c.created_at.strftime("%Y-%m")


def day(value: str | None, name: str) -> str | None:
    """A reporting-period bound as ISO YYYY-MM-DD, or None; ValueError (the endpoint's 400) for anything else."""
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        raise ValueError(f"{name} must look like 2026-11-30") from None


def in_period(c: Claim, date_from: str | None, date_to: str | None) -> bool:
    """Whether the claim was received in the period (inclusive); either bound may be open."""
    d = c.created_at.date().isoformat()
    return (not date_from or d >= date_from) and (not date_to or d <= date_to)


def matches(ctx: Ctx, c: Claim, f: Filters) -> bool:
    if f.month and _month(c) != f.month:
        return False
    if (f.date_from or f.date_to) and not in_period(c, f.date_from, f.date_to):
        return False
    if f.adjuster:
        a = f.adjuster.lower()
        u = ctx.users.get(c.assigned_to or "")
        if a == "unassigned":
            if u:
                return False
        elif not u or a not in (u.id.lower(), u.username.lower(), u.name.lower()):
            return False
    if f.stage and norm_stage(workflow_stage(c)) != f.stage:
        return False
    if f.loss_type and (c.loss_type or "").lower() != f.loss_type.lower():
        return False
    if f.category and not any(x.category == f.category for x in ctx.findings.get(c.id, [])):
        return False
    if f.reopened and c.id not in ctx.reopened:
        return False
    if f.q:
        t = f.q.lower()
        if not any(t in (v or "").lower() for v in (c.id, c.insured_name, c.policy_number, c.property_address, c.loss_type)):
            return False
    return True


def workflow_stage(c: Claim) -> str | None:
    cur = next((s for s in c.stages if s.status not in ("completed", "waived")), None)
    return cur.key if cur else None


def memberships(ctx: Ctx, c: Claim, user: User | None) -> set[str]:
    """The queues a claim is in (empty for a closed or settled claim)."""
    if c.status in CLOSED:
        return set()
    out: set[str] = set()
    if user and c.assigned_to == user.id:
        out.add("my_queue")
    if ctx.failures.get(c.id) or c.disposition == "processing_failed":
        out.add("processing_issues")
    if c.disposition in HELD or c.status == "on_hold":
        out.add("ineligible_hold")
        return out
    blocked = any(s.status in ("blocked", "failed", "needs_review") for s in c.stages)
    if c.disposition == "needs_review" or _open(ctx, c.id) or ctx.reviews.get(c.id) or blocked:
        out.add("needs_review")
    elif c.disposition == "eligible" or (c.disposition is None and "processing_issues" not in out and c.status not in ("new", "intake_processing")):
        out.add("proceeding")
    return out


def strip(ctx: Ctx, c: Claim) -> dict:
    """The minimal identifying strip (PRD §6.3) plus the counts a reviewer scans."""
    cur = workflow_stage(c)
    owner = ctx.users.get(c.assigned_to or "")
    return {"claim_id": c.id, "insured_name": c.insured_name, "loss_type": c.loss_type, "cause_of_loss": c.cause_of_loss,
            "loss_date": j(c.loss_date), "stage": cur, "stage_label": stage_label(cur) if cur else "Complete",
            "status": c.status, "status_label": STATUS_LABELS.get(c.status, c.status), "disposition": c.disposition,
            "disposition_label": DISPOSITIONS.get(c.disposition) if c.disposition else None,
            "flags": len(_open(ctx, c.id)), "reviews": len(ctx.reviews.get(c.id, [])),
            "amount": j(c.reported_amount), "currency": c.currency or "USD", "priority": c.priority,
            "owner": owner.name if owner else None, "updated_at": j(c.updated_at), "month": _month(c),
            "reopened": c.id in ctx.reopened}


def _next(db: Session, c: Claim, stage_key: str | None = None) -> dict:
    na = workflow.next_action(db, c)
    key = stage_key or na.get("stage")
    return {"label": na["label"], "kind": na["kind"], "stage": key, "route": stage_route(key) if key else ""}


def review_info(db: Session, ctx: Ctx, c: Claim) -> dict:
    """Why a claim needs a person: the most serious open item, the field, who owns it and when it is due."""
    fs = _open(ctx, c.id)
    blocked = next((s for s in c.stages if s.status in ("blocked", "failed", "needs_review")), None)
    if fs:
        f = fs[0]
        fld = (f.data or {}).get("field") or (f.data or {}).get("label") or category_label(f.category)
        reason, field_, sk = f.title, str(fld), f.stage_key
        since = min(x.created_at for x in fs)
        more = len(fs) - 1
    elif ctx.reviews.get(c.id):
        o = ctx.reviews[c.id][0]
        reason = f"{len(ctx.reviews[c.id])} AI reads are waiting for a reviewer"
        field_, sk = (o.key or o.output_type or "Extracted values").replace("_", " "), o.stage_key
        since, more = min(x.created_at for x in ctx.reviews[c.id]), len(ctx.reviews[c.id]) - 1
    elif blocked:
        reason, field_, sk = blocked.note or f"{stage_label(blocked.key)} is blocked", stage_label(blocked.key), blocked.key
        since, more = c.updated_at, 0
    else:
        reason, field_, sk = c.disposition_reason or "A reviewer decision is needed", "Eligibility", "initial_review"
        since, more = c.disposition_at or c.updated_at, 0
    due = since + timedelta(days=REVIEW_SLA_DAYS)
    return {"reason": reason, "field": field_, "more": max(more, 0), "review_owner": _owner(ctx, c, norm_stage(sk) if sk else None),
            "due": j(due), "overdue": due < now(), "next_action": _next(db, c, norm_stage(sk) if sk else None)}


def rows_for(db: Session, ctx: Ctx, queue: str, f: Filters, user: User | None) -> list[dict]:
    out: list[dict] = []
    for c in ctx.claims:
        m = memberships(ctx, c, user)
        if not matches(ctx, c, f) or (queue != "all" and queue not in m):
            continue
        if c.status in CLOSED and queue != "all":
            continue
        base = strip(ctx, c)
        if queue == "processing_issues":
            fails = ctx.failures.get(c.id) or [{"document_id": None, "filename": None, "job_kind": None, "at": j(c.updated_at),
                                                 "error": c.disposition_reason or "Processing failed"}]
            for x in fails:
                out.append({**base, "issue": {**x, "retry": {"document_id": x["document_id"], "url": f"/api/documents/{x['document_id']}/reprocess"}
                                              if x["document_id"] else None},
                            "reason": x["error"], "next_action": {"label": "Retry processing" if x["document_id"] else "Open the claim",
                                                                  "kind": "retry" if x["document_id"] else "act", "stage": "intake", "route": "documents"}})
        elif queue == "needs_review":
            out.append({**base, **review_info(db, ctx, c)})
        elif queue == "ineligible_hold":
            out.append({**base, "reason": c.disposition_reason or DISPOSITIONS.get(c.disposition or "on_hold", "On hold"),
                        "hold_until": j(c.hold_until), "next_action": {"label": "Review the eligibility finding" if c.disposition != "on_hold" else "Review on hold",
                                                                      "kind": "act", "stage": "initial_review", "route": stage_route("initial_review")}})
        elif queue == "my_queue":
            na = _next(db, c)
            out.append({**base, "reason": na["label"], "next_action": na})
        elif queue == "proceeding":
            out.append({**base, "next_action": _next(db, c)})
        else:
            out.append(base)
    if queue in ("needs_review", "my_queue"):
        out.sort(key=lambda r: (not r.get("overdue"), -(r["flags"] * 10 + r["reviews"])))
    return out


def counts(ctx: Ctx, f: Filters, user: User | None) -> dict[str, int]:
    n = {k: 0 for k in QUEUE_KEYS}
    for c in ctx.claims:
        if not matches(ctx, c, f):
            continue
        for k in memberships(ctx, c, user):
            n[k] += 1
        n["all"] += c.status not in CLOSED
    return n
