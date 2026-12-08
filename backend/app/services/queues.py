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
from dataclasses import dataclass, field, replace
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
    # the client's prototype (7 Dec 2026): Business Segment, Valid / Invalid / Failed, the five audit stages, Date of Loss
    segment: str | None = None  # "SMB", "MMB" or "none" (not picked yet)
    audit: str | None = None  # one of AUDIT
    step: str | None = None  # one of STEPS
    dol_from: str | None = None
    dol_to: str | None = None
    # the day the reporting period reads (the prototype's "Sort by Date", 8 Dec 2026): None = received, "loss", "audited"
    date_basis: str | None = None

    def active(self) -> dict:
        d = {"category": self.category, "adjuster": self.adjuster, "month": self.month, "stage": self.stage,
             "loss_type": self.loss_type, "q": self.q, "reopened": "1" if self.reopened else None,
             "from": self.date_from, "to": self.date_to, "segment": self.segment, "audit": self.audit, "step": self.step,
             "dol_from": self.dol_from, "dol_to": self.dol_to, "date": self.date_basis}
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
    audit: dict[str, str] = field(default_factory=dict)  # claim id -> audit status (AUDIT)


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
    ctx.failures.update(failures(db, ids))
    for e in db.scalars(select(AuditEvent).where(AuditEvent.action.in_(("claim.reopened", "stage.reopened")))):
        if e.claim_id in ids:
            ctx.reopened.add(e.claim_id)
    # one read of the files for every claim: a claim none of whose files counts (Document.active) waits for documents
    with_files = {d.claim_id for d in db.scalars(select(Document).where(Document.claim_id.in_(ids))) if d.active} if ids else set()
    for c in claims:
        ctx.audit[c.id] = audit_status(c, workflow.stage_counts(db, c.id), bool(ctx.failures.get(c.id)), c.id in with_files)
    return ctx


def failures(db: Session, ids: set[str]) -> dict[str, list[dict]]:
    """The claims' processing issues: failed runs nobody replaced and files that could not be read, newest first."""
    out: dict[str, list[dict]] = defaultdict(list)
    if not ids:
        return out
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id.in_(ids)))}
    seen: set[str] = set()
    jobs = db.scalars(select(Job).where(Job.claim_id.in_(ids)).order_by(Job.id)).all()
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
        out[jb.claim_id].append({"document_id": d.id if d else None, "filename": d.filename if d else None, "job_kind": jb.kind,
                                 "error": (jb.message or jb.error or "Processing failed")[:200], "at": j(jb.finished_at or jb.created_at)})
    for d in docs.values():
        if d.status == "failed" and d.id not in seen:
            out[d.claim_id].append({"document_id": d.id, "filename": d.filename, "job_kind": "ingest",
                                    "error": (d.status_detail or "The file could not be read")[:200], "at": j(d.uploaded_at)})
    return out


AUDIT = ("valid", "invalid", "failed", "processing")
# the five audit stages of the client's prototype (7 Dec 2026) and the stages each shows; a claim with every stage done
# counts under Settlement
STEPS: dict[str, tuple[str, ...]] = {"initial_review": ("intake", "initial_review"), "adjuster": ("adjuster",),
                                     "estimate": ("estimate",), "supporting": ("supporting",), "settlement": ("sol", "settlement")}
STEP_LABELS = {"initial_review": "Initial Claim Review", "adjuster": "Adjuster Report", "estimate": "Estimate Report",
               "supporting": "Invoices", "settlement": "Settlement"}


def audit_status(c: Claim, counts: dict, failed: bool, has_files: bool | None = None) -> str:
    """The claim's audit status in the client's prototype words (7 Dec 2026), one rule for the Workbench and the claim
    page: "processing" while its documents are being read; "failed" when a file or a step could not be processed (the
    Processing issues queue); "invalid" while anything waits for a person (an AI reading to check or a flagged finding:
    the stage bar's own count) and while the claim has no files at all (8 Dec 2026, user: nothing was checked, so it is
    not "valid"); "valid" when files were read and nothing is open. "Invalid" means open items, never a judgement on
    the insured: findings are prompts for review. `has_files` None = read from the claim's own documents."""
    if c.status == "intake_processing":
        return "processing"
    if failed or c.disposition == "processing_failed" or any(s.status == "failed" for s in c.stages):
        return "failed"
    if has_files is None:
        has_files = any(d.active for d in c.documents)
    if not has_files:
        return "invalid"
    if any(n.open for n in counts.values()):
        return "invalid"
    return "valid"


def step_of(c: Claim) -> str:
    """The audit stage a claim is at: the step holding its first stage not yet done (all done: Settlement)."""
    cur = norm_stage(workflow_stage(c)) if workflow_stage(c) else None
    return next((k for k, stages in STEPS.items() if cur in stages), "settlement")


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


DATE_BASES = ("received", "loss", "audited")
STAGE_DONE = ("completed", "waived")


def day_of(c: Claim, basis: str | None = None) -> str | None:
    """The day a reporting period reads for a claim (ISO): received (default), its date of loss, or the day its audit was
    done: every stage completed or waived (the queues' own rule), dated by the latest sign-off stamp, else the closure."""
    if basis == "loss":
        return c.loss_date.isoformat() if c.loss_date else None
    if basis == "audited":
        if not c.stages or any(s.status not in STAGE_DONE for s in c.stages):
            return None
        stamps = [s.completed_at for s in c.stages if s.completed_at]
        last = max(stamps) if stamps else c.closed_at
        return last.date().isoformat() if last else None
    return c.created_at.date().isoformat()


def in_period(c: Claim, date_from: str | None, date_to: str | None, basis: str | None = None) -> bool:
    """Whether the claim's day (day_of: received unless a basis is given) falls in the period (inclusive); either bound
    may be open, and a claim with no such day is out."""
    d = day_of(c, basis)
    return d is not None and (not date_from or d >= date_from) and (not date_to or d <= date_to)


def matches(ctx: Ctx, c: Claim, f: Filters) -> bool:
    if f.month and _month(c) != f.month:
        return False
    if (f.date_from or f.date_to) and not in_period(c, f.date_from, f.date_to, f.date_basis):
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
    if f.segment and (c.business_segment or "none") != f.segment:
        return False
    if f.audit and ctx.audit.get(c.id) != f.audit:
        return False
    if f.step and step_of(c) != f.step:
        return False
    if f.dol_from or f.dol_to:
        d = c.loss_date.isoformat() if c.loss_date else None
        if not d or (f.dol_from and d < f.dol_from) or (f.dol_to and d > f.dol_to):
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
            "reopened": c.id in ctx.reopened, "business_segment": c.business_segment,
            "audit_status": ctx.audit.get(c.id, "valid"), "step": step_of(c), "step_label": STEP_LABELS[step_of(c)]}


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
        else:  # every claim: a failed one carries its first file to retry (the prototype's "Reprocess claim")
            doc = next((x["document_id"] for x in ctx.failures.get(c.id, []) if x["document_id"]), None)
            out.append({**base, "retry_url": f"/api/documents/{doc}/reprocess" if doc else None})
    if queue in ("needs_review", "my_queue"):
        out.sort(key=lambda r: (not r.get("overdue"), -(r["flags"] * 10 + r["reviews"])))
    return out


def audit_counts(ctx: Ctx, f: Filters) -> dict[str, int]:
    """The Workbench tiles: every claim (closed ones too) by audit status, under every filter but the status itself."""
    g = replace(f, audit=None)
    n = {"all": 0, **{k: 0 for k in AUDIT}}
    for c in ctx.claims:
        if matches(ctx, c, g):
            n["all"] += 1
            n[ctx.audit.get(c.id, "valid")] += 1
    return n


SORTS = {"claim": lambda r: r["claim_id"], "insured": lambda r: (r["insured_name"] or "").lower(),
         "dol": lambda r: r["loss_date"] or "", "segment": lambda r: r["business_segment"] or "~",
         "stage": lambda r: list(STEPS).index(r["step"]), "status": lambda r: AUDIT.index(r["audit_status"])}


def sort_rows(rows: list[dict], sort: str | None) -> list[dict]:
    """A column sort ("dol", "-dol"); unknown keys leave the queue's own order."""
    key = (sort or "").lstrip("-")
    if key not in SORTS:
        return rows
    return sorted(rows, key=SORTS[key], reverse=(sort or "").startswith("-"))


def counts(ctx: Ctx, f: Filters, user: User | None) -> dict[str, int]:
    n = {k: 0 for k in QUEUE_KEYS}
    for c in ctx.claims:
        if not matches(ctx, c, f):
            continue
        for k in memberships(ctx, c, user):
            n[k] += 1
        n["all"] += c.status not in CLOSED
    return n
