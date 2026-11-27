"""Portfolio reports (PRD §12): read-only views over the same audited records the claim screens use.

Each figure is derived the way its own screen derives it, so a report never disagrees with a claim:
- leakage follows the Financials grouping, and flagged amounts stay apart from reviewer-confirmed ones; neither is called
  savings (PRD §7: potential leakage is an investigative metric until a reviewer confirms it);
- approved means the latest approved calculation, paid means a confirmed settlement payment;
- money is Decimal sent as exact strings; durations are hours (floats, never money).
The audit export is a CSV of every claim event in order, with its before and after values, actor, role and reason.
"""
from __future__ import annotations

import codecs
import csv
import io
import json
import statistics
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import PurePosixPath

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.common import STATUS_LABELS, get_claim, j
from app.api.settlement import LEAKAGE, _amount, by_status
from app.config import settings
from app.db import get_db, now
from app.models import (
    CLAIM_STATUSES,
    OPEN_FINDING,
    ROLES,
    STAGES,
    AIOutput,
    Approval,
    AuditEvent,
    Calculation,
    Claim,
    Correction,
    Finding,
    Payment,
    User,
)
from app.money import fmt
from app.services import audit, removal, report
from app.services import settlement as stl
from app.services.auth import can, current_user, require
from app.services.rules import financial as fin_rules

router = APIRouter(prefix="/api/reports", tags=["reports"])
D0 = Decimal("0")
LABELS = dict(STAGES)
PAID, PROCESSING = ("confirmed", "verified"), ("requested", "sent")
CATEGORY = {"quantity": "Quantity variance", "price": "Price variance", "duplicate": "Duplicate charge", "total": "Invoice total",
            "authenticity": "Authenticity signals", "comparison": "FNOL vs adjuster", "evidence": "Evidence gaps",
            "scope": "Scope vs photos", "coverage": "Coverage", "completeness": "Completeness", "validation": "Validation",
            "reconciliation": "Estimate reconciliation", "payment": "Prior payments", "out_of_scope": "Out of scope"}  # stage-neutral
OUTPUT_TYPE = {"classification": "Document class", "extraction": "Extracted fields", "line_item": "Table rows",
               "image_observation": "Photo observations", "summary": "Summaries", "comparison": "Comparisons", "suggestion": "Suggestions"}
BANDS = [(0.0, 0.5, "below 0.50"), (0.5, 0.7, "0.50–0.69"), (0.7, 0.85, "0.70–0.84"), (0.85, 0.95, "0.85–0.94"), (0.95, 1.01, "0.95 and up")]
GROUP = {"ai_output": "AI reviews", "finding": "Flag decisions", "decision": "Coverage decisions", "approval": "Approvals",
         "payment": "Payments", "stage": "Stage sign-offs", "settlement": "Settlement", "report": "Final reports", "claim": "Claim changes",
         "document": "Documents"}
CSV_COLS = ["id", "at_utc", "claim_id", "actor", "role", "action", "entity", "entity_id", "reason", "before", "after"]  # the claim pack order


def _hours(a: datetime | None, b: datetime | None) -> float | None:
    return round((b - a).total_seconds() / 3600, 2) if a and b and b >= a else None


def _dec(v) -> Decimal:
    return Decimal(str(v)) if v not in (None, "") else D0


def _portfolio(claims: list[Claim]) -> dict:
    n = Counter(c.status for c in claims)
    return {"claims": len(claims), "open": sum(c.status not in ("settled", "closed") for c in claims),
            "settled": n["settled"], "closed": n["closed"],
            "by_status": [{"status": s, "label": STATUS_LABELS.get(s, s), "count": n[s]} for s in CLAIM_STATUSES if n[s]],
            "reported_total": fmt(sum((c.reported_amount for c in claims if c.reported_amount is not None), D0))}


def _settlement(db: Session, claims: list[Claim], users: dict[str, User]) -> dict:
    """PRD §12 settlement report: recommended, approved and paid amounts, approval duration and adjustment reasons."""
    rows, adj_rows = [], []
    tot = {"recommended": D0, "approved": D0, "paid": D0, "processing": D0, "adjustments": D0}
    for c in claims:
        calcs = db.scalars(select(Calculation).where(Calculation.claim_id == c.id, Calculation.kind == "settlement")
                           .order_by(Calculation.created_at.desc(), Calculation.id.desc())).all()
        pays = db.scalars(select(Payment).where(Payment.claim_id == c.id, Payment.kind == "settlement").order_by(Payment.created_at)).all()
        if not calcs and not pays:
            continue
        cur = calcs[0] if calcs else None
        ok = next((x for x in calcs if x.status == "approved"), None)
        levels, submitted, approved_at = [], None, None
        if ok:
            aps = db.scalars(select(Approval).where(Approval.calculation_id == ok.id).order_by(Approval.level)).all()
            levels = [{"level": a.level, "label": a.label, "status": a.status, "at": j(a.decided_at),
                       "by": users[a.user_id].name if a.user_id in users else None} for a in aps]
            approved_at = max((a.decided_at for a in aps if a.status == "approved" and a.decided_at), default=None)
            ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == c.id, AuditEvent.action == "settlement.submitted",
                                                     AuditEvent.entity_id == ok.id).order_by(AuditEvent.id.desc())).first()
            submitted = ev.at if ev else None
        paid = sum((p.amount for p in pays if p.status in PAID), D0)
        proc = sum((p.amount for p in pays if p.status in PROCESSING), D0)
        adj = stl.adjustments(db, c.id)
        adj_total = sum((_dec(a["amount"]) for a in adj), D0)
        rec = (cur.result or {}).get("net") if cur else None
        app_net = (ok.result or {}).get("net") if ok else None
        tot["recommended"] += _dec(rec)
        tot["approved"] += _dec(app_net)
        tot["paid"] += paid
        tot["processing"] += proc
        tot["adjustments"] += adj_total
        adj_rows += [{"claim_id": c.id, **{k: a[k] for k in ("finding_id", "category", "category_label", "title", "amount", "line",
                                                               "by", "at", "reason")}} for a in adj]
        rows.append({"claim_id": c.id, "insured_name": c.insured_name, "status": c.status, "status_label": STATUS_LABELS.get(c.status, c.status),
                     "currency": c.currency or "USD", "calculation_id": cur.id if cur else None,
                     "calculation_status": cur.status if cur else None, "ruleset": cur.ruleset if cur else None,
                     "recommended": rec, "approved": app_net, "approved_calculation_id": ok.id if ok else None,
                     "paid": fmt(paid) if any(p.status in PAID for p in pays) else None,
                     "processing": fmt(proc) if any(p.status in PROCESSING for p in pays) else None,
                     "payments": [{"ref": p.payment_ref, "status": p.status, "amount": fmt(p.amount), "external_ref": p.external_ref,
                                   "paid_on": j(p.paid_on)} for p in pays],
                     "submitted_at": j(submitted), "approved_at": j(approved_at), "approval_hours": _hours(submitted, approved_at),
                     "levels": levels, "adjustments": len(adj), "adjustments_total": fmt(adj_total)})
    hrs = [r["approval_hours"] for r in rows if r["approval_hours"] is not None]
    return {"rows": rows, "adjustments": adj_rows, "totals": {k: fmt(v) for k, v in tot.items()},
            "median_approval_hours": round(statistics.median(hrs), 2) if hrs else None}


def _files(db: Session, names: dict[str, str | None]) -> list[dict]:
    """Final reports and claim packs, newest first. Only the latest of each kind per claim is served for download."""
    out, seen = [], set()
    for e in db.scalars(select(AuditEvent).where(AuditEvent.action.in_(("report.generated", "claim.closed")))
                        .order_by(AuditEvent.id.desc())):
        kind = "report" if e.action == "report.generated" else "pack"
        a = e.after or {}
        rel = a.get("path" if kind == "report" else "pack")
        if e.claim_id not in names:  # a removed claim's report and pack are not offered
            continue
        latest = (e.claim_id, kind) not in seen
        seen.add((e.claim_id, kind))
        on_disk = bool(rel) and (settings.storage_dir / rel).is_file()
        out.append({"claim_id": e.claim_id, "insured_name": names.get(e.claim_id), "kind": kind, "at": j(e.at), "by": e.actor_name,
                    "sha256": a.get("sha256"), "name": PurePosixPath(rel).name if rel else None, "latest": latest, "on_disk": on_disk,
                    "url": f"/api/claims/{e.claim_id}/{kind}" if latest and on_disk else None})
    return out


def _exceptions(db: Session, claims: list[Claim]) -> dict:
    """PRD §12 exception report: counts and amounts by category, status, source, reviewer and disposition."""
    fs = db.scalars(select(Finding).where(Finding.claim_id.in_(removal.live()))).all()
    cats: dict[str, list[Finding]] = {}
    for f in fs:
        cats.setdefault(f.category or "other", []).append(f)

    def row(key: str, group: list[Finding]) -> dict:
        n = Counter("open" if f.status in OPEN_FINDING else f.status for f in group)
        amt = {"open": D0, "confirmed": D0}
        for f in group:
            k = "open" if f.status in OPEN_FINDING else f.status
            if k in amt:
                amt[k] += _amount(f)
        return {"category": key, "label": CATEGORY.get(key, key.replace("_", " ").capitalize()), "total": len(group),
                "open": n["open"], "confirmed": n["confirmed"], "dismissed": n["dismissed"] + n["waived"], "resolved": n["resolved"],
                "open_amount": fmt(amt["open"]), "confirmed_amount": fmt(amt["confirmed"]),
                "stages": sorted({LABELS.get(f.stage_key, f.stage_key) for f in group})}

    reviewers: dict[str, Counter] = {}
    for f in fs:
        by = (f.disposition or {}).get("by")
        if by and f.status in ("confirmed", "dismissed", "waived"):
            reviewers.setdefault(by, Counter())[f.status] += 1
    fin = [f for f in fs if f.stage_key == "financials" and f.category in LEAKAGE]
    adj = sum((_dec(a["amount"]) for c in claims for a in stl.adjustments(db, c.id)), D0)
    return {"rows": sorted((row(k, v) for k, v in cats.items()), key=lambda r: (-r["open"], -r["total"], r["label"])),
            "total": len(fs), "open": sum(f.status in OPEN_FINDING for f in fs),
            "blocking": sum(f.status in OPEN_FINDING and f.severity in ("blocker", "high") for f in fs),
            "by_source": dict(Counter(f.origin or "rule" for f in fs)),
            "by_stage": [{"stage": k, "label": lbl, "open": sum(f.stage_key == k and f.status in OPEN_FINDING for f in fs),
                          "closed": sum(f.stage_key == k and f.status not in OPEN_FINDING for f in fs)} for k, lbl in STAGES],
            "reviewers": [{"name": k, "decided": sum(v.values()), **dict(v)} for k, v in sorted(reviewers.items())],
            "leakage": {"by_category": [{"category": k, "label": fin_rules.CATEGORY[k], **by_status([f for f in fin if f.category == k])}
                                        for k in LEAKAGE], "total": by_status(fin)},
            "confirmed_adjustments": fmt(adj)}


def _evals() -> list[dict]:
    """Extraction quality on the labelled sample set, from `python -m app.eval` runs (data/eval/<model>_<images>.json)."""
    out = []
    for p in sorted((settings.data_dir / "eval").glob("*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not isinstance(d.get("summary"), dict):
            continue
        docs = d.get("docs") or []
        rows = [x for e in docs for x in e.get("field_detail") or []]

        def acc(sel: list[dict]) -> float | None:
            n = sum(e.get("fields", 0) for e in sel)
            return round(sum(e.get("fields_ok", 0) for e in sel) / n, 4) if n else None

        s = d["summary"]
        out.append({"model": d.get("model"), "images": d.get("images"), "started": d.get("started"), "documents": len(docs),
                    "field_accuracy": s.get("field_accuracy"), "cell_accuracy": s.get("cell_accuracy"),
                    "class_accuracy": s.get("class_accuracy"), "verified_precision": s.get("verified_precision"),
                    "extract_seconds": s.get("extract_seconds"), "fields": len(rows),
                    "wrong": sum(1 for x in rows if not x.get("ok") and x.get("pred") not in (None, "")),
                    "missed": sum(1 for x in rows if not x.get("ok") and x.get("pred") in (None, "")),
                    "digital": acc([e for e in docs if not e.get("scanned")]), "scanned": acc([e for e in docs if e.get("scanned")])})
    return out


def _ai(db: Session) -> dict:
    """PRD §12 AI quality report: extraction quality, confidence distribution, correction rate, false positives/negatives."""
    outs = db.scalars(select(AIOutput).where(AIOutput.review_status != "superseded", AIOutput.claim_id.in_(removal.live()))).all()
    st = Counter(o.review_status for o in outs)
    reviewed = st["accepted"] + st["corrected"] + st["rejected"]
    conf = [o.confidence for o in outs if o.confidence is not None]
    types: dict[str, list[AIOutput]] = {}
    for o in outs:
        types.setdefault(o.output_type, []).append(o)
    corr = db.scalars(select(Correction).where(Correction.claim_id.in_(removal.live()))).all()
    return {"outputs": len(outs), "by_status": {k: st[k] for k in ("unreviewed", "accepted", "corrected", "rejected")},
            "waiting": sum(o.needs_review and o.review_status == "unreviewed" for o in outs),
            "rule_verified": sum(not o.needs_review and o.review_status == "unreviewed" for o in outs),
            "reviewed": reviewed, "correction_rate": round(st["corrected"] / reviewed, 4) if reviewed else None,
            "rejection_rate": round(st["rejected"] / reviewed, 4) if reviewed else None,
            "confidence": [{"band": lbl, "count": sum(lo <= x < hi for x in conf)} for lo, hi, lbl in BANDS],
            "by_type": [{"type": k, "label": OUTPUT_TYPE.get(k, k), "count": len(v),
                         "waiting": sum(o.needs_review and o.review_status == "unreviewed" for o in v),
                         "reviewed": sum(o.review_status in ("accepted", "corrected", "rejected") for o in v)}
                        for k, v in sorted(types.items(), key=lambda kv: -len(kv[1]))],
            "models": [{"model": k, "count": n} for k, n in Counter((o.model_metadata or {}).get("model") or "rules / text layer"
                                                                    for o in outs).most_common()],
            "corrections": len(corr), "filled_blank": sum(1 for c in corr if c.original_value in (None, "")),
            "evals": _evals()}


def _productivity(db: Session, claims: list[Claim]) -> dict:
    """PRD §12 review productivity report: stage cycle time, rework, pending workload and reviewer throughput."""
    waiting = Counter(o.stage_key for o in db.scalars(select(AIOutput).where(AIOutput.needs_review.is_(True),
                                                                              AIOutput.review_status == "unreviewed",
                                                                              AIOutput.claim_id.in_(removal.live()))))
    stages = []
    for key, label in STAGES:
        ss = [s for c in claims for s in c.stages if s.key == key]
        hrs = [h for s in ss if s.status == "completed" and (h := _hours(s.started_at, s.completed_at)) is not None]
        stages.append({"stage": key, "label": label, "completed": sum(s.status in ("completed", "waived") for s in ss),
                       "active": sum(s.status in ("queued", "in_progress", "needs_review") for s in ss),
                       "blocked": sum(s.status in ("blocked", "failed") for s in ss), "waiting_items": waiting[key],
                       "median_hours": round(statistics.median(hrs), 2) if hrs else None, "timed": len(hrs)})
    evs = db.scalars(select(AuditEvent).where(AuditEvent.actor_id.is_not(None), AuditEvent.claim_id.is_not(None))
                     .order_by(AuditEvent.id)).all()
    people: dict[str, dict] = {}
    for e in evs:
        g = e.action.split(".", 1)[0]
        p = people.setdefault(e.actor_id, {"name": e.actor_name, "role": ROLES.get(e.actor_role or "", e.actor_role), "actions": 0,
                                           "groups": Counter(), "claims": set(), "last": None})
        p["actions"] += 1
        p["groups"][GROUP.get(g, g.replace("_", " ").capitalize())] += 1
        p["claims"].add(e.claim_id)
        p["last"] = e.at
    act = Counter(e.action for e in evs)
    return {"stages": stages,
            "rework": {"stages_reopened": act["stage.reopened"], "claims_reopened": act["claim.reopened"],
                       "decisions_withdrawn": act["decision.withdrawn"], "reviews_reset": act["ai_output.reset"],
                       "documents_reprocessed": act["document.reprocess"]},
            "people": sorted(({"name": p["name"], "role": p["role"], "actions": p["actions"], "claims": len(p["claims"]),
                               "last": j(p["last"]), "groups": [{"label": k, "count": n} for k, n in p["groups"].most_common()]}
                              for p in people.values()), key=lambda p: -p["actions"])}


def _event_view(e: AuditEvent) -> dict:
    return {"id": e.id, "at": j(e.at), "claim_id": e.claim_id, "action": e.action, "entity": e.entity, "entity_id": e.entity_id,
            "actor": e.actor_name, "role": ROLES.get(e.actor_role or "", e.actor_role), "reason": e.reason}


@router.get("")
def reports(db: Session = Depends(get_db), user: User = Depends(current_user)):
    claims = db.scalars(select(Claim).where(Claim.removed_at.is_(None)).order_by(Claim.id)).all()  # removed claims are left out
    users = {u.id: u for u in db.scalars(select(User))}
    names = {c.id: c.insured_name for c in claims}
    recent = db.scalars(select(AuditEvent).where(AuditEvent.claim_id.is_not(None)).order_by(AuditEvent.id.desc()).limit(40)).all()
    return {"as_of": j(now()), "period": {"from": j(min((c.created_at for c in claims), default=None)), "to": j(now())},
            "currencies": sorted({c.currency or "USD" for c in claims}) or ["USD"], "ruleset": settings.ruleset,
            "portfolio": _portfolio(claims), "settlement": _settlement(db, claims, users), "files": _files(db, names),
            "exceptions": _exceptions(db, claims), "ai": _ai(db), "productivity": _productivity(db, claims),
            "activity": [{**_event_view(e), "insured_name": names.get(e.claim_id)} for e in recent],
            "events": db.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.claim_id.is_not(None))),
            "can_export": can(user, "audit.export")}



def _js(v) -> str:
    return "" if v is None else json.dumps(v, ensure_ascii=False, default=str, sort_keys=True)


@router.get("/audit.csv")
def audit_csv(claim_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(require("audit.export"))):
    """PRD §12 audit/export report: chronological claim activity, approvals, overrides and evidence references."""
    cid = None
    if claim_id:  # a claim deleted permanently has no row, but its trail stays exportable
        gone = db.get(Claim, claim_id) is None and db.scalar(
            select(AuditEvent.id).where(AuditEvent.claim_id == claim_id).limit(1)) is not None
        cid = claim_id if gone else get_claim(db, claim_id).id
    q = select(AuditEvent).where(AuditEvent.claim_id.is_not(None)).order_by(AuditEvent.at, AuditEvent.id)
    if cid:
        q = q.where(AuditEvent.claim_id == cid)
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(CSV_COLS)
    n = 0
    for e in db.scalars(q):
        w.writerow([report.cell(x) for x in (e.id, j(e.at), e.claim_id, e.actor_name, e.actor_role, e.action, e.entity, e.entity_id,
                                             e.reason, _js(e.before), _js(e.after))])
        n += 1
    audit.record(db, "audit.exported", user=user, entity="audit", entity_id=cid or "all",
                 after={"claim_id": cid, "rows": n})
    db.commit()
    name = f"audit_trail_{cid or 'all_claims'}_{now().date().isoformat()}.csv"
    return Response(codecs.BOM_UTF8 + buf.getvalue().encode("utf-8"), media_type="text/csv; charset=utf-8",  # BOM: Excel reads UTF-8
                    headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"})
