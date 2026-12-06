"""Build #3 and release screens: Estimate Analysis (PRD 5.7), Invoices & Financial Validation (5.8) and Settlement
Review, Approval and Closure (5.9).

Rules propose; people confirm flags, verify payments, approve, pay and close. Every change writes an audit event,
money is Decimal (sent as exact strings) and approvals follow RS-DEMO-1 routing with segregation of duties.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.claims import finding_view
from app.api.common import JSONBody, get_claim, j
from app.api.stages import _fields, _stage
from app.config import settings
from app.db import get_db, new_id, now
from app.models import (
    OPEN_FINDING,
    Approval,
    AuditEvent,
    Calculation,
    Claim,
    Document,
    Finding,
    Payment,
    User,
)
from app.money import usd
from app.services import audit, pricing, report, storage, workflow
from app.services import settlement as stl
from app.services.auth import can, current_user, is_super, require, role_label
from app.services.rules import estimate as est_rules
from app.services.rules import financial as fin_rules
from app.services.rules import finding_id
from app.services.rules import sol as sol_rules
from app.vision import grounding as g

router = APIRouter(prefix="/api", tags=["settlement"])
D0 = Decimal("0")
CALC_LABEL = {"draft": "Draft", "submitted": "Pending approval", "approved": "Approved", "rejected": "Rejected",
              "returned": "Returned for information", "superseded": "Superseded"}
APPROVAL_LABEL = {"not_started": "Not started", "pending": "Pending", "approved": "Approved", "rejected": "Rejected",
                  "info_requested": "Information requested"}
PAYMENT_LABEL = {"requested": "Payment processing", "sent": "Sent to payment platform", "confirmed": "Paid and confirmed",
                 "verified": "Verified", "failed": "Failed", "cancelled": "Cancelled"}
REQUIRED_DOCS = [("fnol", "FNOL"), ("policy", "Policy"), ("adjuster_report", "Adjuster report"), ("photo", "Damage photos"),
                 ("estimate", "Estimate")]
LEAKAGE = ("quantity", "price", "duplicate", "out_of_scope")


def locked_guard(c: Claim) -> None:
    if c.locked:
        raise HTTPException(423, "Claim is closed and locked; a claims manager can reopen it")


def _users(db: Session) -> dict[str, User]:
    return {u.id: u for u in db.scalars(select(User))}


def _name(users: dict[str, User], uid: str | None) -> str | None:
    return users[uid].name if uid in users else uid


def _amount(f: Finding) -> Decimal:
    d = f.disposition or {}
    v = d.get("amount") if f.status == "accepted" and d.get("amount") not in (None, "") else f.amount
    return Decimal(str(v)) if v not in (None, "") else D0


def by_status(fs: list[Finding]) -> dict:
    """AC-046: potential (open), evidence requested, confirmed and dismissed amounts are kept apart."""
    out = {"potential": D0, "evidence_requested": D0, "confirmed": D0, "dismissed": D0}
    n = {"open": 0, "confirmed": 0, "closed": 0}
    for f in fs:
        if f.status == "resolved":
            continue  # the condition is no longer present
        k = {"open": "potential", "under_review": "evidence_requested", "accepted": "confirmed"}.get(f.status, "dismissed")
        out[k] += _amount(f)
        n["open" if f.status in OPEN_FINDING else "confirmed" if f.status == "accepted" else "closed"] += 1
    return {**{k: est_rules.money(v) for k, v in out.items()}, "under_review": est_rules.money(out["potential"] + out["evidence_requested"]),
            "identified": est_rules.money(sum(out.values(), D0)), "counts": n}


def _join(flags: list[dict], fs: dict[str, Finding], fid) -> list[dict]:
    return [{**f, "finding": finding_view(fs[k]) if (k := fid(f)) in fs else None} for f in flags]


LEAK_GROUP = {"quantity": "Quantity above the estimate", "price": "Price above the estimate",
              "out_of_scope": "Not in the estimate", "duplicate": "Possible duplicates",
              "total": "Invoice totals that do not add up"}


def _open_flag(f: dict) -> bool:
    s = (f.get("finding") or {}).get("status") or "open"
    return s in OPEN_FINDING or s == "evidence_requested"


def _amt(f: dict) -> Decimal:
    return Decimal(f["amount"]) if f.get("amount") else D0


def _part(flags: list[dict], idx: list[int]) -> dict:
    """The money of some flags (indexes): all of it, and the part whose amount the page does not print (the model's
    reading: counted as potential leakage, and marked)."""
    loose = [i for i in idx if flags[i].get("amount_printed") is False and _amt(flags[i])]
    return {"amount": est_rules.money(sum((_amt(flags[i]) for i in idx), D0)),
            "unprinted": est_rules.money(sum((_amt(flags[i]) for i in loose), D0)), "unprinted_items": len(loose),
            "unread_items": sum(1 for i in idx if flags[i].get("unread"))}  # no amount read: they add nothing


def leak_groups(flags: list[dict]) -> dict:
    """"Needs you" on the invoices screen, grouped the way a reviewer decides (leak-v1, 30 Nov 2026): by kind of
    variance, the largest potential amount first, each group's flags largest first, and the charges not in the estimate
    by the one finding per invoice that covers them. `items` are indexes into `flags`; open flags only. The sums are
    worked out here: the browser never adds money. {groups, decisions, flags, amount, unprinted, unprinted_items}"""
    by: dict[str, list[int]] = {}
    for i, f in enumerate(flags):
        if _open_flag(f):
            by.setdefault(f["category"], []).append(i)
    out: list[dict] = []
    for cat, idx in by.items():
        idx = sorted(idx, key=lambda i: -_amt(flags[i]))
        keys = [(flags[i].get("finding") or {}).get("id") or f"{cat}:{flags[i]['document_id']}:{flags[i]['row']}" for i in idx]
        grp = {"category": cat, "label": LEAK_GROUP.get(cat, cat), "items": idx, "decisions": len(set(keys)), **_part(flags, idx)}
        if cat == "out_of_scope":
            subs: dict[str, list[int]] = {}
            for i, k in zip(idx, keys):
                subs.setdefault(k, []).append(i)
            grp["findings"] = [{"key": k, "invoice": flags[ix[0]]["invoice"], "document_id": flags[ix[0]]["document_id"],
                                "items": ix, **_part(flags, ix)} for k, ix in subs.items()]
            grp["findings"].sort(key=lambda s: -Decimal(s["amount"] or 0))
        out.append(grp)
    out.sort(key=lambda g: (g["category"] == "total", -Decimal(g["amount"] or 0)))
    every = [i for g in out for i in g["items"]]
    return {"groups": out, "decisions": sum(g["decisions"] for g in out), "flags": len(every), **_part(flags, every)}


def verdict(invoices: list[dict], flags: list[dict], needs: dict, summary: dict, pending: bool) -> dict:
    """The invoices screen's answer in one line, and where the money stands (guided review, 5 Dec 2026).
    An invoice whose total flag is still open (its lines do not add up to its printed total) cannot be checked in full:
    `blocked` names each, with the part of the printed total that no line explains (`gap`: total - lines; negative when
    the lines add up to more) and how many of its lines have no amount read (`unread`). `bars`: the estimate RCV, the invoices' total and, when a total does not add up, what their
    lines add up to; each `pct` is its whole-percent width against the largest (display only: the browser adds no money)."""
    n = len(invoices)
    open_total = {flags[i]["document_id"] for g in needs["groups"] if g["category"] == "total" for i in g["items"]}
    blocked = [{"document_id": i["document_id"], "invoice": i["number"] or i["filename"], "total": i["total"],
                "lines_total": i["lines_total"], "lines": len(i["lines"]),
                "unread": sum(1 for x in i["lines"] if x.get("total") is None),
                "gap": est_rules.money(Decimal(i["total"]) - Decimal(i["lines_total"]))}
               for i in invoices if i["document_id"] in open_total and i["total"] is not None and i["lines_total"] is not None]
    if not n:
        head = "No invoices on this claim yet"
    elif blocked:
        head = ("This invoice can't be checked in full yet" if n == 1 else
                f"Invoice {blocked[0]['invoice']} can't be checked in full yet" if len(blocked) == 1 else
                f"{len(blocked)} invoices can't be checked in full yet")
    elif pending:
        head = "The invoice waits for an estimate to check it against" if n == 1 else "The invoices wait for an estimate to check them against"
    elif needs["decisions"]:
        head = "Some charges on this invoice need a decision" if n == 1 else "Some charges need a decision"
    else:
        head = "No charge goes beyond the estimate"
    rcv = summary["estimate"]["rcv"]
    bars: list[tuple[str, str, Decimal]] = []
    if rcv is not None:
        bars.append(("estimate", "Estimate", Decimal(rcv)))
    if n:
        bars.append(("invoiced", "Invoice total" if n == 1 else "Invoice totals", Decimal(summary["invoiced"]["submitted"])))
        if any(i["total_ok"] is False for i in invoices):
            lines = sum((Decimal(i["lines_total"]) for i in invoices if i["lines_total"] is not None), D0)
            bars.append(("lines", "Its lines add up to" if n == 1 else "Their lines add up to", lines))
    top = max((a for _, _, a in bars), default=D0)
    return {"headline": head, "blocked": blocked,
            "bars": [{"key": k, "label": lbl, "amount": est_rules.money(a),
                      "pct": max(0, min(100, int(a * 100 / top))) if top > 0 else 0} for k, lbl, a in bars]}


# ---------------------------------------------------------------- Screen 7: estimate analysis
def version_view(v: dict, current: bool) -> dict:
    lines = v["lines"]
    return {"document_id": v["document"].id, "filename": v["document"].filename, "label": v["label"], "version": v["version"],
            "current": current, "uploaded_at": j(v["document"].uploaded_at), "ocr": v["document"].ocr_used,
            "header": {k: {"label": lbl, "value": est_rules.money(est_rules.hval(v, k)), "refs": est_rules.hrefs(v, k)}
                       for k, lbl in est_rules.HEADER},
            "fields": _fields(v["fields"]), "lines": [est_rules.line_view(x) for x in lines],
            "line_total": est_rules.money(sum((x["total"] for x in lines if x["total"] is not None), D0)),
            "methods": {"layout": sum(x["method"] == "layout" for x in lines), "model": sum(x["method"] != "layout" for x in lines)}}


@router.get("/claims/{claim_id}/estimate")
def estimate_view(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    b = est_rules.build(db, c)
    cur = b["current"]
    fs = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "estimate")
                                         .order_by(Finding.created_at))}
    flags = _join(b["flags"], fs, lambda f: finding_id(claim_id, f"EST.{f['category']}", est_rules.flag_key(f))) if cur else []
    cats: dict[str, list[Finding]] = {}
    for f in fs.values():
        if f.category in est_rules.CATEGORY:
            cats.setdefault(f.category, []).append(f)
    return {"stage": _stage(c, "estimate"), "versions": [version_view(v, v is cur) for v in b["versions"]],
            "current": cur["label"] if cur else None, "reconciliation": b["reconciliation"], "deltas": b["deltas"],
            "flags": flags, "benchmarks": b["benchmarks"], "scope": b["scope"], "scope_waits": b["scope_waits"],
            # bills-v1: the pairs that look alike but bill for different things, checked and not flagged
            "checked": b["checked"], "checked_count": b["checked_count"], "bills_version": b["bills_version"],
            "pricing_source": pricing.SOURCE,
            "pricing_sources": pricing.sources_view(), "pricing_version": pricing.VERSION, "region_policy": pricing.policy(),
            "loss_state": b["loss_state"]["state"], "loss_state_from": b["loss_state"]["from"],
            "loss_state_refs": b["loss_state"]["refs"], "demo_list": pricing.demo_list_for(c.id),
            "price_coverage": b["price_coverage"],
            "summary": {"by_category": [{"category": k, "label": est_rules.CATEGORY[k], **by_status(cats.get(k, []))}
                                        for k in est_rules.CATEGORY],
                        "total": by_status([f for v in cats.values() for f in v])},
            "findings": [finding_view(f) for f in fs.values()],
            "tolerances": {"total": j(est_rules.TOLERANCE), "quantity_pct": j(est_rules.QTY_TOLERANCE_PCT),
                           "price_pct": j(est_rules.PRICE_TOLERANCE_PCT)},
            "rule_version": b["rule_version"], "can_review": can(user, "estimate.review"), "locked": c.locked}


# ---------------------------------------------------------------- Screen 8: invoices & financial validation
def _inv_status(chk: dict, fl: list[dict], dup: dict | None, lines: list, pending: bool = False) -> str:
    if dup:
        return "duplicate"
    if chk["ok"] is False:
        return "total_mismatch"
    if not lines:
        return "unread"
    if pending:  # PRD v2.1 §12.2: no estimate or supported scope yet, so the reconciliation waits
        return "pending"
    return "variance" if any(f["category"] != "total" for f in fl) else "matched"


def payment_view(p: Payment, users: dict[str, User]) -> dict:
    return {"id": p.id, "kind": p.kind, "payment_ref": p.payment_ref, "amount": j(p.amount), "currency": p.currency or "USD",
            "payee": p.payee, "status": p.status, "status_label": PAYMENT_LABEL.get(p.status, p.status), "external_ref": p.external_ref,
            "paid_on": j(p.paid_on), "note": p.note, "calculation_id": p.calculation_id, "evidence_document_id": p.evidence_document_id,
            "requested_by": _name(users, p.recorded_by), "requested_at": j(p.created_at),
            "confirmed_by": _name(users, p.confirmed_by), "confirmed_at": j(p.confirmed_at)}


@router.get("/claims/{claim_id}/financials")
def financials_view(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    c = get_claim(db, claim_id)
    users = _users(db)
    b = fin_rules.build(db, c)
    fs = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "supporting")
                                         .order_by(Finding.created_at))}
    # the charges of one invoice that are not in the estimate share one finding (fin_rules.finding_key)
    flags = _join(b["flags"], fs, lambda f: finding_id(claim_id, f"FIN.{f['category']}", fin_rules.finding_key(f)))
    per_doc: dict[str, list[dict]] = {}
    for f in flags:
        per_doc.setdefault(f["document_id"], []).append(f)
    invoices, submitted = [], D0
    for inv, chk in zip(b["invoices"], b["checks"]):
        d, fl = inv["document"], per_doc.get(inv["document"].id, [])
        dup = next((f for f in fl if f["category"] == "duplicate" and f["row"] is None), None)
        lt = sum((x["total"] for x in inv["lines"] if x["total"] is not None), D0)
        submitted += inv["total"] if inv["total"] is not None else lt
        invoices.append({"document_id": d.id, "filename": d.filename, "number": inv["number"], "vendor": inv["vendor"],
                         "date": j(inv["date"]), "total": est_rules.money(inv["total"]), "lines_total": chk["lines_total"],
                         "total_ok": chk["ok"], "status": _inv_status(chk, fl, dup, inv["lines"], b["pending"]), "ocr": d.ocr_used,
                         "lines": [est_rules.line_view(x) for x in inv["lines"]], "fields": _fields(inv["fields"]),
                         "flags": len(fl), "flag_amount": est_rules.money(sum((Decimal(f["amount"]) for f in fl if f["amount"]
                                                                                and f["category"] != "total"), D0)),
                         "duplicate": {"of": dup["other"], "of_document_id": dup.get("other_document_id"), "match": dup["match"],
                                       "finding": dup["finding"]} if dup else None,
                         "methods": {"layout": sum(x["method"] == "layout" for x in inv["lines"]),
                                     "model": sum(x["method"] != "layout" for x in inv["lines"])},
                         # context-v1 (INVOICE_CONTEXT): what the total was tied to, and whether the estimate is its job
                         "total_check": {"basis": chk.get("basis"), "label": chk.get("label"), "compared": chk.get("compared"),
                                         "reason": chk.get("reason"), "unpriced": chk.get("unpriced") or 0,
                                         "backup_page": (chk.get("backup") or {}).get("page"),
                                         "backup_refs": (chk.get("backup") or {}).get("refs") or []}
                         if chk.get("version") else None,
                         "job": (b.get("jobs") or {}).get(d.id),
                         # payapp-v1 (PAY_APPS): a G702/G703 pay application's card, and lines that net to zero
                         "pay_app": (b.get("pay_apps") or {}).get(d.id),
                         "corrections": (b.get("corrections") or {}).get(d.id) or []})
    cats: dict[str, list[Finding]] = {}
    for f in fs.values():
        if f.category in LEAKAGE:
            cats.setdefault(f.category, []).append(f)
    leak = {"by_category": [{"category": k, "label": fin_rules.CATEGORY[k], **by_status(cats.get(k, []))} for k in LEAKAGE],
            "total": by_status([f for v in cats.values() for f in v])}
    live = stl.compute(db, c, b["estimate"])
    res = live["result"] or {}
    prior = db.scalars(select(Payment).where(Payment.claim_id == claim_id, Payment.kind == "prior").order_by(Payment.created_at)).all()
    paid = sum((p.amount for p in prior if p.status == "verified"), D0) + sum(
        (p.amount for p in db.scalars(select(Payment).where(Payment.claim_id == claim_id, Payment.kind == "settlement",
                                                            Payment.status.in_(("confirmed", "verified"))))), D0)
    under = Decimal(leak["total"]["potential"]) + Decimal(leak["total"]["evidence_requested"])
    confirmed = Decimal(leak["total"]["confirmed"])
    cur = b["estimate"]
    rcv = est_rules.hval(cur, "rcv") if cur else None

    def pct(x: Decimal) -> str | None:  # share of the estimate RCV, one decimal, for display
        return f"{(x * 100 / rcv).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP)}" if rcv else None

    summary = {
        "estimate": {"label": cur["label"] if cur else None, "document_id": cur["document"].id if cur else None,
                     "rcv": est_rules.money(est_rules.hval(cur, "rcv")) if cur else None,
                     "overhead_profit": est_rules.money(est_rules.hval(cur, "overhead_profit")) if cur else None,
                     "refs": est_rules.hrefs(cur, "rcv") if cur else [],
                     "basis": "Includes overhead & profit; taxes are inside line pricing"},
        "invoiced": {"submitted": est_rules.money(submitted), "under_review": est_rules.money(under),
                     "confirmed_leakage": est_rules.money(confirmed), "accepted": est_rules.money(submitted - under - confirmed),
                     "paid": est_rules.money(paid), "count": len(invoices),
                     "under_review_pct_of_rcv": pct(under), "confirmed_pct_of_rcv": pct(confirmed)},
        "settlement": {k: res.get(k) for k in ("gross", "acv", "recoverable_depreciation_held", "deductible", "prior_payments",
                                               "adjustments", "net", "currency")},
        "issues": [i for i in live["issues"] if i["kind"] == "input" or i["code"] in ("payment_evidence", "reconcile")],
    }
    needs = leak_groups(flags)
    # sent as JSONBody: on CLM-90009 this body is 8.3 MB, and FastAPI's jsonable_encoder pass alone took 1.1 s
    return JSONBody({"stage": _stage(c, "supporting"), "invoices": invoices, "reconciliation": b["reconciliation"], "flags": flags,
                     "needs": needs, "verdict": verdict(invoices, flags, needs, summary, b["pending"]),
                     "leakage": leak, "summary": summary, "payment_evidence": fin_rules.payment_evidence(db, c),
                     "prior_payments": [payment_view(p, users) for p in prior], "findings": [finding_view(f) for f in fs.values()],
                     "estimate_label": cur["label"] if cur else None, "rule_version": b["rule_version"],
                     "pending_reconciliation": b["pending"], "can_review": can(user, "financial.review"), "locked": c.locked})


@router.get("/claims/{claim_id}/supporting")
def supporting_view(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Supporting reports by peril (one line each), missing-evidence callouts, invoices pending reconciliation and expert
    invoices (PRD v2.1 §12). The invoice and leakage detail stays on /financials."""
    c = get_claim(db, claim_id)
    invs = fin_rules.invoices(db, c)
    sb = fin_rules.supporting_build(db, c, invs)
    fs = {f.id: f for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "supporting",
                                                            Finding.code.in_(("FIN.expert_fee", "FIN.expert_untied"))))}
    # a fee difference is raised once, in Adjuster Findings beside the report that states the fee (rules/financial.py)
    adj = db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.code == "ADJ.expert_fee_vs_invoice")).all()
    for e in sb["expert_invoices"]:
        if e["status"] == "fee_differs":
            d = db.get(Document, e["document_id"])
            f = next((x for x in adj if d and d.filename in (x.detail or "")), None) or (adj[0] if len(adj) == 1 else None)
        else:
            f = fs.get(finding_id(claim_id, "FIN.expert_untied", e["document_id"]))
        e["finding"] = finding_view(f) if f else None
    # pending reconciliation needs only whether the current estimate has lines, not the invoice checks (fin_rules.build,
    # 5.6 s on CLM-90009, whose results this page never showed; they are on /financials)
    cur = est_rules.current_version(db, c)
    return {**sb, "pending_reconciliation": fin_rules.pending_invoices(invs, cur["lines"] if cur else []),
            "stage": _stage(c, "supporting"), "can_review": can(user, "financial.review"), "locked": c.locked}


class VerifyIn(BaseModel):
    document_id: str
    amount: Decimal
    payment_ref: str | None = None
    paid_on: date | None = None
    note: str


def paid_on_guard(d: date | None) -> None:
    """A payment date cannot be in the future. One day of slack covers a reviewer whose time zone is ahead of the server's."""
    if d and d > date.today() + timedelta(days=1):
        raise HTTPException(400, "The payment date cannot be in the future")


@router.post("/claims/{claim_id}/payments/verify")
def verify_payment(claim_id: str, body: VerifyIn, db: Session = Depends(get_db), user: User = Depends(require("financial.review"))):
    """FIN-07: a person checks a payment record read from correspondence before it is deducted as a prior payment."""
    c = get_claim(db, claim_id)
    locked_guard(c)
    ev = next((e for e in fin_rules.payment_evidence(db, c) if e["document_id"] == body.document_id), None)
    if ev is None:
        raise HTTPException(404, "No payment record was read from that document")
    if ev["payment_id"]:
        raise HTTPException(409, "This payment is already recorded")
    note = body.note.strip()
    if len(note) < 5:
        raise HTTPException(400, "Say how you verified the payment, for example matched to the payment ledger")
    if body.amount <= 0:
        raise HTTPException(400, "The amount must be above zero")
    paid_on_guard(body.paid_on)
    read = Decimal(ev["amount"])
    if body.amount != read and len(note) < 15:
        raise HTTPException(400, f"The amount differs from the {usd(read)} read from the document: explain the difference")
    p = Payment(id=new_id("PAY"), claim_id=claim_id, payment_ref=(body.payment_ref or ev["payment_ref"] or "").strip() or "unreferenced",
                kind="prior", amount=body.amount, currency=c.currency, payee=c.insured_name,
                paid_on=body.paid_on or g.parse_date(ev["date"]), status="verified", evidence_document_id=body.document_id,
                recorded_by=user.id, note=note, confirmed_by=user.id, confirmed_at=now())
    db.add(p)
    fr = db.get(Finding, finding_id(claim_id, "FIN.payment_unverified", body.document_id))
    if fr and fr.status in OPEN_FINDING:
        fr.status = "resolved"
        fr.disposition = {"by": user.name, "user_id": user.id, "role": user.role, "at": now().isoformat(),
                          "reason": f"Payment verified: {note}", "amount": j(body.amount)}
    audit.record(db, "payment.verified", user=user, claim_id=claim_id, entity="payment", entity_id=p.id,
                 before={"read": {k: ev[k] for k in ("payment_ref", "amount", "date", "document_id")}},
                 after={"payment_ref": p.payment_ref, "amount": j(p.amount), "paid_on": j(p.paid_on), "kind": "prior"}, reason=note)
    workflow.refresh(db, claim_id)
    db.commit()
    return financials_view(claim_id, db, user)


# ---------------------------------------------------------------- Screen 9: settlement, approval and closure
def approval_view(db: Session, calc: Calculation, chain: list[Approval], a: Approval, users: dict[str, User]) -> dict:
    u = users.get(a.user_id)
    need = stl.required_authority(a.level, len(chain), Decimal(calc.result["net"]))
    cands = stl.candidates(db, calc, chain, a.level) if a.status in ("pending", "not_started") and calc.status == "submitted" else []
    return {"level": a.level, "label": a.label, "status": a.status, "status_label": APPROVAL_LABEL.get(a.status, a.status),
            "by": u.name if u else None, "by_id": a.user_id, "role": role_label(u.role) if u else None, "title": u.title if u else None,
            "authority_limit": j(u.authority_limit) if u else None, "comment": a.comment, "decided_at": j(a.decided_at),
            "amount": j(a.amount), "authority_rule": a.authority_rule, "required_authority": j(need),
            "candidates": [{"id": x.id, "name": x.name, "title": x.title, "authority_limit": j(x.authority_limit)} for x in cands]}


def calc_view(db: Session, calc: Calculation, users: dict[str, User], live_fp: str | None) -> dict:
    chain = workflow.approvals_for(db, calc.id)
    pending = next((a for a in chain if a.status == "pending"), None)
    return {"id": calc.id, "status": calc.status, "status_label": CALC_LABEL.get(calc.status, calc.status), "ruleset": calc.ruleset,
            "created_by": _name(users, calc.created_by), "created_by_id": calc.created_by, "created_at": j(calc.created_at),
            "inputs": calc.inputs, "steps": calc.steps, "result": calc.result, "fingerprint": calc.inputs.get("fingerprint"),
            "stale": live_fp is not None and calc.inputs.get("fingerprint") != live_fp and calc.status in ("draft", "submitted", "approved"),
            "approvals": [approval_view(db, calc, chain, a, users) for a in chain], "pending_level": pending.level if pending else None}


def _event(db: Session, claim_id: str, action: str) -> AuditEvent | None:
    return db.scalars(select(AuditEvent).where(AuditEvent.claim_id == claim_id, AuditEvent.action == action)
                      .order_by(AuditEvent.id.desc())).first()


def _state_key(calc: Calculation | None, pays: list[Payment], open_ids: list[str]) -> str:
    parts = {"calc": [calc.id, calc.status, calc.inputs.get("fingerprint")] if calc else None,
             "pays": sorted((p.id, p.status) for p in pays), "open": sorted(open_ids)}
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:16]


def _file_event(e: AuditEvent | None, users: dict[str, User], key: str = "path") -> dict | None:
    if not e:
        return None
    a = e.after or {}
    return {"at": j(e.at), "by": e.actor_name, "path": a.get(key), "sha256": a.get("sha256"), "state": a.get("state")}


def closure_state(db: Session, c: Claim, calc: Calculation | None, live_fp: str, pays: list[Payment], users: dict[str, User],
                  sb: dict | None = None) -> dict:
    docs = {d.effective_type for d in c.documents if d.active}
    missing = [lbl for t, lbl in REQUIRED_DOCS if t not in docs]
    open_f = db.scalars(select(Finding).where(Finding.claim_id == c.id, Finding.status.in_(OPEN_FINDING))).all()
    blocking = [f for f in open_f if f.severity in ("blocker", "high")]
    paid = next((p for p in pays if p.status in ("confirmed", "verified")), None)
    processing = next((p for p in pays if p.status in ("requested", "sent")), None)
    approved = bool(calc and calc.status == "approved" and calc.inputs.get("fingerprint") == live_fp)
    key = _state_key(calc, pays, [f.id for f in open_f])
    rep = _file_event(_event(db, c.id, "report.generated"), users)
    report_ok = bool(rep and rep["state"] == key)
    closed = _event(db, c.id, "claim.closed")
    sb = sb if sb is not None else sol_rules.build(db, c)
    lat, lt = sb["latest"], sb["letter"]
    identified = [f"Statement of Loss {lat['label']}" if lat else None, f"settlement letter {lt['number'] or lt['filename']}" if lt else None]
    checklist = [
        {"key": "sol_letter", "label": "Latest SOL and settlement letter identified", "ok": True,
         "detail": (", ".join(x for x in identified if x) + " identified") if any(identified) else "No Statement of Loss or settlement letter was supplied"},
        {"key": "approved", "label": "Settlement approved", "ok": approved,
         "detail": f"Calculation {calc.id} approved" if approved else ("Approved, but the inputs changed since: recalculate" if calc and calc.status == "approved"
                                                                      else "Final approval not recorded yet")},
        {"key": "payment", "label": "Payment confirmed", "ok": bool(paid), "alternative": "or a non-payment reason approved by a claims manager",
         "detail": f"{paid.payment_ref} confirmed, reference {paid.external_ref}" if paid else (
             f"{processing.payment_ref} is processing: not settled until confirmed" if processing else "No settlement payment requested")},
        {"key": "documents", "label": "Required documents filed", "ok": not missing,
         "detail": "Missing: " + ", ".join(missing) if missing else ", ".join(lbl for _, lbl in REQUIRED_DOCS) + " on file"},
        {"key": "exceptions", "label": "Exceptions resolved or waived", "ok": not blocking,
         "detail": (f"{len(blocking)} blocking exception(s) open" if blocking else "No blocking exceptions open")
                   + (f"; {len(open_f) - len(blocking)} non-blocking {'acknowledged at closure' if c.locked else 'to acknowledge'}"
                      if len(open_f) > len(blocking) else "")},
        {"key": "report", "label": "Final report generated", "ok": report_ok,
         "detail": f"Generated {rep['at'][:16].replace('T', ' ')} UTC by {rep['by']}" + ("" if report_ok else ": out of date, generate it again")
         if rep else "Not generated yet"},
    ]
    return {"checklist": checklist, "ready": all(x["ok"] for x in checklist), "state_key": key,
            "pack_contents": pack_contents(db, c, sb, open_f),
            "non_blocking": [{"finding_id": f.id, "title": f.title, "stage": f.stage_key, "severity": f.severity}
                             for f in open_f if f not in blocking],
            "report": rep and {**rep, "current": report_ok}, "pack": _file_event(closed, users, "pack"),
            "closed_at": j(c.closed_at), "reopened": _file_event(_event(db, c.id, "claim.reopened"), users)}


def pack_contents(db: Session, c: Claim, sb: dict, open_f: list[Finding]) -> list[dict]:
    """What the closed-claim pack holds (PRD v2.1 §23.5), with what is on file for this claim."""
    docs = [d for d in c.documents if d.active]
    n = lambda t: sum(d.effective_type == t for d in docs)  # noqa: E731
    nf = db.scalar(select(func.count()).select_from(Finding).where(Finding.claim_id == c.id)) or 0
    nd = db.scalar(select(func.count()).select_from(Finding).where(Finding.claim_id == c.id, Finding.status.notin_(OPEN_FINDING))) or 0
    return [
        {"key": "report", "label": "Final review report", "detail": "PDF, generated before closure"},
        {"key": "index", "label": "Source-document index", "detail": f"{len(docs)} documents with their hashes"},
        {"key": "policy", "label": "Policy and endorsement references", "detail": f"{n('policy')} policy, {n('endorsement')} endorsement"},
        {"key": "adjuster", "label": "Adjuster findings", "detail": f"{n('adjuster_report')} adjuster report(s)"},
        {"key": "estimates", "label": "Estimate versions and deltas", "detail": f"{n('estimate')} version(s)"},
        {"key": "photos", "label": "Photo findings", "detail": f"{n('photo')} photo(s)"},
        {"key": "invoices", "label": "Invoices", "detail": f"{n('invoice')} invoice(s)"},
        {"key": "sol", "label": "Statement of Loss", "detail": f"{sb['latest']['label']} and {len(sb['versions']) - 1} earlier" if sb["latest"] else "Not supplied"},
        {"key": "approval", "label": "Settlement approval", "detail": "Calculation, approval chain and authority rules"},
        {"key": "payment", "label": "Payment confirmation", "detail": "Amount, date, payee, reference and confirmation source"},
        {"key": "history", "label": "Finding disposition history", "detail": f"{nf} findings, {nd} decided; {len(open_f)} open at closure"},
    ]


def pay_states(sb: dict, pays: list[Payment]) -> list[dict]:
    """Offer, payment requested and payment confirmed are separate states (PRD v2.1 §14.1, SC-07)."""
    lt = sb["letter"]
    req = [p for p in pays if p.status in ("requested", "sent", "confirmed", "verified")]
    conf = next((p for p in pays if p.status in ("confirmed", "verified")), None)
    return [
        {"key": "offer", "label": "Settlement offer", "state": "done" if lt else "none",
         "detail": f"Letter {lt['number'] or lt['filename']}: net {money_text(lt['net'])}" if lt else "No settlement letter on file"},
        {"key": "requested", "label": "Payment requested", "state": "done" if req else "none",
         "detail": f"{req[0].payment_ref} for {money_text(req[0].amount)}" if req else "Not requested yet. A request is not proof of payment."},
        {"key": "confirmed", "label": "Payment confirmed", "state": "done" if conf else ("waiting" if req else "none"),
         "detail": f"Reference {conf.external_ref}, paid {j(conf.paid_on)}" if conf else ("Waiting for a verified confirmation" if req else "Not paid")},
    ]


def money_text(v) -> str:
    return usd(v) if v not in (None, "") else "—"


def settlement_state(db: Session, c: Claim, user: User) -> dict:
    users = _users(db)
    live = stl.compute(db, c)
    sb = sol_rules.build(db, c)
    if sb["letter"]:  # each letter line that differs carries its finding, as on the SOL page, so it is decided on this page
        ids = [r["finding_id"] for r in sb["letter"]["rows"] if r.get("finding_id")]
        fs = {f.id: f for f in db.scalars(select(Finding).where(Finding.id.in_(ids)))} if ids else {}
        sb["letter"]["rows"] = [{**r, "finding": finding_view(fs[r["finding_id"]]) if r.get("finding_id") in fs else None} for r in sb["letter"]["rows"]]
    fp = live["inputs"]["fingerprint"]
    calc = stl.latest(db, c.id)
    calcs = db.scalars(select(Calculation).where(Calculation.claim_id == c.id, Calculation.kind == "settlement")
                       .order_by(Calculation.created_at.desc())).all()
    pays = db.scalars(select(Payment).where(Payment.claim_id == c.id, Payment.kind == "settlement").order_by(Payment.created_at)).all()
    prior = db.scalars(select(Payment).where(Payment.claim_id == c.id, Payment.kind == "prior").order_by(Payment.created_at)).all()
    history = []
    for x in calcs:
        if calc and x.id == calc.id:
            continue
        chain = workflow.approvals_for(db, x.id)
        history.append({"id": x.id, "status": x.status, "status_label": CALC_LABEL.get(x.status, x.status), "net": x.result.get("net"),
                        "created_by": _name(users, x.created_by), "created_at": j(x.created_at),
                        "approvals": [{"level": a.level, "label": a.label, "status_label": APPROVAL_LABEL.get(a.status, a.status),
                                       "by": _name(users, a.user_id), "comment": a.comment, "decided_at": j(a.decided_at)} for a in chain]})
    return {"claim_id": c.id, "locked": c.locked, "status": c.status, "currency": c.currency or "USD",
            "stage": _stage(c, "settlement"), "closure_stage": _stage(c, "settlement"), "prereqs": stl.prereqs(c), "live": live,
            "calculation": calc_view(db, calc, users, fp) if calc else None, "history": history,
            "payments": [payment_view(p, users) for p in pays], "prior_payments": [payment_view(p, users) for p in prior],
            "payment_evidence": fin_rules.payment_evidence(db, c), "closure": closure_state(db, c, calc, fp, pays, users, sb),
            "sol": {"latest": sb["latest"], "ambiguity": sb["ambiguity"], "counts": sb["counts"], "has_sol": sb["has_sol"]},
            "letter": sb["letter"], "states": pay_states(sb, pays),
            "authority": stl.authority_matrix(db, Decimal(calc.result["net"]) if calc else (Decimal(live["result"]["net"]) if live["result"] else None),
                                              calc.created_by if calc else user.id),
            "approvers": [{"id": u.id, "name": u.name, "title": u.title, "authority_limit": j(u.authority_limit)} for u in stl.approvers(db)],
            "manager_band": j(stl.MANAGER_BAND), "ruleset": settings.ruleset,
            "me": {"id": user.id, "name": user.name, "role": user.role, "authority_limit": j(user.authority_limit)},
            "can": {"recommend": can(user, "settlement.recommend"), "approve": can(user, "settlement.approve"),
                    "request_payment": can(user, "settlement.recommend") or can(user, "payment.record"),
                    "record_payment": can(user, "payment.record"), "close": can(user, "claim.close"),
                    "reopen": can(user, "claim.reopen"), "verify_payments": can(user, "financial.review"),
                    "close_without_payment": close_without_payment(user),
                    # the testing super admin may decide any pending level; the skipped controls are recorded
                    "override": is_super(user)}}


def close_without_payment(user: User) -> bool:
    """A claims manager approves closing without a settlement payment (or the testing super admin, recorded)."""
    return can(user, "settlement.final_approve") or is_super(user)


@router.get("/claims/{claim_id}/settlement")
def settlement_view(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return settlement_state(db, get_claim(db, claim_id), user)


def _problems(msg: str, problems: list[str]):
    raise HTTPException(409, {"message": msg, "problems": problems})


def _reopen_settlement_stage(db: Session, c: Claim, user: User, reason: str) -> None:
    s = next(s for s in c.stages if s.key == "settlement")
    if s.status in ("completed", "waived"):
        before = s.status
        s.status, s.completed_at, s.completed_by = "in_progress", None, None
        audit.record(db, "stage.reopened", user=user, claim_id=c.id, entity="stage", entity_id="settlement",
                     before={"status": before}, after={"status": "in_progress"}, reason=reason)


@router.post("/claims/{claim_id}/settlement/calculate")
def calculate(claim_id: str, db: Session = Depends(get_db), user: User = Depends(require("settlement.recommend"))):
    """SET-01: store the calculation with its rule set, input snapshot and ordered steps (AC-047/048)."""
    c = get_claim(db, claim_id)
    locked_guard(c)
    live = stl.compute(db, c)
    if live["result"] is None:
        _problems("The settlement cannot be calculated yet", [i["text"] for i in live["issues"] if i["kind"] == "input"])
    fp = live["inputs"]["fingerprint"]
    prev = stl.latest(db, claim_id)
    if prev and prev.status in ("draft", "submitted", "approved") and prev.inputs.get("fingerprint") == fp:
        return settlement_state(db, c, user)  # nothing material changed: keep the current calculation and its approvals
    active = db.scalars(select(Payment).where(Payment.claim_id == claim_id, Payment.kind == "settlement",
                                              Payment.status.in_(("requested", "sent", "confirmed")))).first()
    if active:
        _problems("A payment is already in progress", [f"{active.payment_ref} is {PAYMENT_LABEL[active.status].lower()}; "
                                                       "cancel it before recalculating"])
    before = None
    if prev and prev.status in ("draft", "submitted", "approved"):
        before = {"id": prev.id, "status": prev.status, "net": prev.result.get("net")}
        if prev.status in ("submitted", "approved"):
            _reopen_settlement_stage(db, c, user, "Recommendation recalculated: approvals start again (SET-04)")
        prev.status = "superseded"
    calc = Calculation(id=new_id("CALC"), claim_id=claim_id, kind="settlement", ruleset=settings.ruleset, inputs=live["inputs"],
                       steps=live["steps"], result=live["result"], status="draft", created_by=user.id)
    db.add(calc)
    audit.record(db, "settlement.calculated", user=user, claim_id=claim_id, entity="calculation", entity_id=calc.id, before=before,
                 after={"net": live["result"]["net"], "ruleset": settings.ruleset, "fingerprint": fp, "steps": len(live["steps"])})
    workflow.refresh(db, claim_id)
    db.commit()
    return settlement_state(db, c, user)


class SubmitIn(BaseModel):
    comment: str
    acknowledge: bool = False


@router.post("/claims/{claim_id}/settlement/submit")
def submit(claim_id: str, body: SubmitIn, db: Session = Depends(get_db), user: User = Depends(require("settlement.recommend"))):
    c = get_claim(db, claim_id)
    locked_guard(c)
    calc = stl.latest(db, claim_id)
    if not calc or calc.status != "draft":
        _problems("Calculate a draft first", ["There is no draft calculation to submit"])
    live = stl.compute(db, c)
    if live["inputs"]["fingerprint"] != calc.inputs.get("fingerprint"):
        _problems("The inputs changed since this draft", ["Recalculate, then submit the new draft"])
    problems = [i["text"] for i in live["issues"]]
    ack = [e for e in live["exceptions"] if e["treatment"] == "acknowledge"]
    if ack and not body.acknowledge:
        problems.append(f"Acknowledge {len(ack)} open exception(s); open flags are not deducted")
    comment = body.comment.strip()
    if len(comment) < 10:
        problems.append("Add a recommendation note of at least 10 characters")
    if problems:
        _problems("The recommendation cannot be submitted yet", problems)
    net = Decimal(calc.result["net"])
    levels = stl.chain_for(net)
    for lvl, label in levels:
        a = Approval(claim_id=claim_id, calculation_id=calc.id, level=lvl, label=label, status="pending" if lvl == 2 else "not_started")
        if lvl == 1:
            a.status, a.user_id, a.comment, a.decided_at, a.amount = "approved", user.id, comment, now(), net
            a.authority_rule = stl.authority_rule(1, len(levels), net, user)
        db.add(a)
    calc.status = "submitted"
    audit.record(db, "settlement.submitted", user=user, claim_id=claim_id, entity="calculation", entity_id=calc.id,
                 before={"status": "draft"}, after={"status": "submitted", "net": j(net), "levels": len(levels),
                                                     "acknowledged": [e["finding_id"] for e in ack]}, reason=comment)
    workflow.refresh(db, claim_id)
    db.commit()
    return settlement_state(db, c, user)


class ApprovalIn(BaseModel):
    action: str  # approve | reject | request_info
    comment: str | None = None


@router.post("/claims/{claim_id}/settlement/approvals/{level}")
def decide(claim_id: str, level: int, body: ApprovalIn, db: Session = Depends(get_db), user: User = Depends(require("settlement.approve"))):
    """SET-02/03: authority routing, segregation of duties and decision capture; a stale recommendation cannot be approved."""
    c = get_claim(db, claim_id)
    locked_guard(c)
    calc = stl.latest(db, claim_id)
    if not calc or calc.status != "submitted":
        raise HTTPException(409, "No recommendation is waiting for approval")
    chain = workflow.approvals_for(db, calc.id)
    a = next((x for x in chain if x.level == level), None)
    if a is None or a.status != "pending":
        raise HTTPException(409, f"Level {level} is not the pending approval")
    sup = is_super(user)
    skipped: list[str] = []  # controls the super admin went past (testing): recorded on the approval and in the audit trail
    if user.id == calc.created_by or any(x.user_id == user.id for x in chain if x.level != level):
        if not sup:
            raise HTTPException(403, "Segregation of duties: you already acted on this recommendation, so another approver must decide")
        skipped.append("segregation of duties")
    if body.action not in ("approve", "reject", "request_info"):
        raise HTTPException(400, "Unknown action")
    comment = (body.comment or "").strip()
    if body.action != "approve" and len(comment) < 5:
        raise HTTPException(400, "Add a comment explaining the decision")
    net = Decimal(calc.result["net"])
    final = level == len(chain)
    if final and not can(user, "settlement.final_approve"):
        if not sup:
            raise HTTPException(403, "The final settlement approval is given by a Leadership user")
        skipped.append("final approval by Leadership")
    if body.action == "approve":
        live = stl.compute(db, c)
        if live["inputs"]["fingerprint"] != calc.inputs.get("fingerprint"):
            raise HTTPException(409, "The inputs changed after submission, so this recommendation cannot be approved; "
                                     "the examiner must recalculate and resubmit")
        need = stl.required_authority(level, len(chain), net)
        if need is not None and (user.authority_limit or D0) < need:
            if not sup:
                raise HTTPException(403, f"{usd(net)} is above your authority limit of {usd(user.authority_limit or D0)}")
            skipped.append("authority limit")
        routed = stl.candidates(db, calc, chain, level)
        if user.id not in {u.id for u in routed}:
            if not sup:
                raise HTTPException(403, f"Under {settings.ruleset} this level is routed to {' or '.join(u.name for u in routed) or 'another approver'}, "
                                         "so that someone with enough authority is left for the final approval")
            skipped.append("routing")
    before = {"level": level, "status": a.status, "calculation_status": calc.status}
    a.user_id, a.comment, a.decided_at = user.id, comment or None, now()
    a.authority_rule = stl.override_rule(skipped) if skipped else stl.authority_rule(level, len(chain), net, user)
    if body.action == "approve":
        a.status, a.amount = "approved", net
        if final:
            calc.status = "approved"  # Settlement & Closure stays open until payment is confirmed and the claim closes
        else:
            nxt = next(x for x in chain if x.level == level + 1)
            nxt.status = "pending"
    elif body.action == "reject":
        a.status, calc.status = "rejected", "rejected"
    else:
        a.status, calc.status = "info_requested", "returned"
    audit.record(db, f"approval.{body.action}", user=user, claim_id=claim_id, entity="approval", entity_id=f"{calc.id}:L{level}",
                 before=before, after={"level": level, "status": a.status, "amount": j(a.amount), "calculation_status": calc.status,
                                       "authority_rule": a.authority_rule, "final": final,
                                       **({"override": "super_admin", "skipped_controls": skipped} if skipped else {})},
                 reason=comment or None)
    workflow.refresh(db, claim_id)
    db.commit()
    return settlement_state(db, c, user)


class PayRequestIn(BaseModel):
    payee: str | None = None
    note: str | None = None


@router.post("/claims/{claim_id}/payments/request")
def request_payment(claim_id: str, body: PayRequestIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """SET-05: a payment request only after final approval, on an approval whose inputs still hold."""
    if not (can(user, "settlement.recommend") or can(user, "payment.record")):
        raise HTTPException(403, f"Your role ({role_label(user.role)}) cannot request payments")
    c = get_claim(db, claim_id)
    locked_guard(c)
    calc = stl.latest(db, claim_id)
    if not calc or calc.status != "approved":
        raise HTTPException(409, "A payment can be requested only after final approval")
    live = stl.compute(db, c)
    if live["inputs"]["fingerprint"] != calc.inputs.get("fingerprint"):
        raise HTTPException(409, "The inputs changed after approval: recalculate and resubmit before paying (SET-04)")
    if any(i["code"] == "payment_evidence" for i in live["issues"]):
        raise HTTPException(409, "Verify the payment records on file before requesting a payment")
    pays = db.scalars(select(Payment).where(Payment.claim_id == claim_id, Payment.kind == "settlement")).all()
    if any(p.status in ("requested", "sent", "confirmed") for p in pays):
        raise HTTPException(409, "A settlement payment is already in progress")
    p = Payment(id=new_id("PAY"), claim_id=claim_id, payment_ref=f"PR-{claim_id}-{len(pays) + 1:02d}", kind="settlement",
                amount=Decimal(calc.result["net"]), currency=calc.result.get("currency") or c.currency,
                payee=(body.payee or "").strip() or c.insured_name, status="requested", calculation_id=calc.id, recorded_by=user.id,
                note=(body.note or "").strip() or None)
    db.add(p)
    audit.record(db, "payment.requested", user=user, claim_id=claim_id, entity="payment", entity_id=p.id,
                 after={"payment_ref": p.payment_ref, "amount": j(p.amount), "currency": p.currency, "payee": p.payee,
                        "calculation_id": calc.id})
    workflow.refresh(db, claim_id)
    db.commit()
    return settlement_state(db, c, user)


class PayStatusIn(BaseModel):
    status: str  # sent | confirmed | failed | cancelled
    external_ref: str | None = None
    paid_on: date | None = None
    note: str | None = None


NEXT_PAYMENT = {"requested": {"sent", "confirmed", "failed", "cancelled"}, "sent": {"confirmed", "failed"}}


@router.post("/claims/{claim_id}/payments/{payment_id}/status")
def payment_status(claim_id: str, payment_id: str, body: PayStatusIn, db: Session = Depends(get_db),
                   user: User = Depends(require("payment.record"))):
    """SET-06: settled only on a verified confirmation or authorised manual evidence (AC-051)."""
    c = get_claim(db, claim_id)
    locked_guard(c)
    p = db.get(Payment, payment_id)
    if not p or p.claim_id != claim_id or p.kind != "settlement":
        raise HTTPException(404, "Payment not found")
    if body.status not in NEXT_PAYMENT.get(p.status, set()):
        raise HTTPException(409, f"A payment that is {PAYMENT_LABEL.get(p.status, p.status).lower()} cannot become {body.status}")
    ref, note = (body.external_ref or "").strip(), (body.note or "").strip()
    if body.status in ("sent", "confirmed") and not (ref or p.external_ref):
        raise HTTPException(400, "Enter the payment platform reference")
    if body.status == "confirmed":
        if not body.paid_on:
            raise HTTPException(400, "Enter the date the payment was made")
        paid_on_guard(body.paid_on)
        if len(note) < 5:
            raise HTTPException(400, "Describe the confirmation evidence, for example the remittance advice or bank confirmation")
    if body.status in ("failed", "cancelled") and len(note) < 5:
        raise HTTPException(400, "Give a reason")
    before = {"status": p.status, "external_ref": p.external_ref}
    p.status, p.external_ref, p.note = body.status, ref or p.external_ref, note or p.note
    if body.status == "confirmed":
        p.paid_on, p.confirmed_by, p.confirmed_at = body.paid_on, user.id, now()
    audit.record(db, f"payment.{body.status}", user=user, claim_id=claim_id, entity="payment", entity_id=p.id, before=before,
                 after={"status": p.status, "external_ref": p.external_ref, "paid_on": j(p.paid_on), "amount": j(p.amount)},
                 reason=note or None)
    workflow.refresh(db, claim_id)
    db.commit()
    return settlement_state(db, c, user)


@router.post("/claims/{claim_id}/report")
def generate_report(claim_id: str, db: Session = Depends(get_db), user: User = Depends(require("claim.close"))):
    c = get_claim(db, claim_id)
    locked_guard(c)
    v = settlement_state(db, c, user)
    path = report.build_report(db, c, v)
    audit.record(db, "report.generated", user=user, claim_id=claim_id, entity="report", entity_id=path.name,
                 after={"path": report.rel(path), "sha256": report.sha256(path), "state": v["closure"]["state_key"],
                        "calculation_id": (v["calculation"] or {}).get("id")})
    db.commit()
    return settlement_state(db, c, user)


def _stored(rel: str | None):
    if not rel:
        raise HTTPException(404, "Not generated yet")
    try:
        p = storage.abs_path(rel)  # on Blob: brought back when the folder lacks it
    except ValueError:
        raise HTTPException(404, "File missing") from None
    if not p.exists():
        raise HTTPException(404, "File missing")
    return p


@router.get("/claims/{claim_id}/report")
def download_report(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_claim(db, claim_id)
    e = _event(db, claim_id, "report.generated")
    p = _stored(e and (e.after or {}).get("path"))
    return FileResponse(p, media_type="application/pdf", filename=f"{claim_id}_final_report.pdf")


@router.get("/claims/{claim_id}/pack")
def download_pack(claim_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    get_claim(db, claim_id)
    e = _event(db, claim_id, "claim.closed")
    p = _stored(e and (e.after or {}).get("pack"))
    return FileResponse(p, media_type="application/zip", filename=p.name)


class CloseIn(BaseModel):
    reason: str | None = None
    acknowledge: bool = False
    non_payment_reason: str | None = None


@router.post("/claims/{claim_id}/close")
def close_claim(claim_id: str, body: CloseIn, db: Session = Depends(get_db), user: User = Depends(require("claim.close"))):
    """SET-07 / AC-052/053: closure gate, final claim pack, then the claim is locked."""
    c = get_claim(db, claim_id)
    locked_guard(c)
    v = settlement_state(db, c, user)
    cl = v["closure"]
    npr = (body.non_payment_reason or "").strip()
    problems = []
    for item in cl["checklist"]:
        if item["ok"]:
            continue
        if item["key"] == "payment" and npr:
            if not close_without_payment(user):
                problems.append("Only a claims manager can approve closing without a payment")
            elif len(npr) < 10:
                problems.append("The non-payment reason needs at least 10 characters")
            continue
        problems.append(f"{item['label']}: {item['detail']}")
    if cl["non_blocking"] and not body.acknowledge:
        problems.append(f"Acknowledge {len(cl['non_blocking'])} open non-blocking exception(s)")
    if problems:
        _problems("The claim cannot be closed yet", problems)
    rep = _stored((cl["report"] or {}).get("path"))
    pack = report.build_pack(db, c, {**v, "non_payment_reason": npr or None}, rep)
    c.locked, c.status, c.closed_at = True, "closed", now()
    s = next(s for s in c.stages if s.key == "settlement")
    s.status, s.completed_at, s.completed_by, s.note = "completed", now(), user.id, None
    audit.record(db, "claim.closed", user=user, claim_id=claim_id, entity="claim", entity_id=claim_id,
                 before={"status": v["status"]}, after={"status": "closed", "locked": True, "pack": report.rel(pack),
                                                       "sha256": report.sha256(pack), "report": cl["report"]["path"],
                                                       "non_payment_reason": npr or None,
                                                       "acknowledged": [x["finding_id"] for x in cl["non_blocking"]],
                                                       **({"override": "super_admin"} if npr and is_super(user)
                                                          and user.role != "leadership" else {})},
                 reason=(body.reason or "").strip() or None)
    db.commit()
    return settlement_state(db, c, user)


class ReopenIn(BaseModel):
    reason: str


@router.post("/claims/{claim_id}/reopen")
def reopen_claim(claim_id: str, body: ReopenIn, db: Session = Depends(get_db), user: User = Depends(require("claim.reopen"))):
    """SET-08 / AC-054: authorised reopen with reason; the workflow returns to closure checks."""
    c = get_claim(db, claim_id)
    if not c.locked:
        raise HTTPException(409, "The claim is not closed")
    reason = body.reason.strip()
    if len(reason) < 10:
        raise HTTPException(400, "Give a reason of at least 10 characters")
    c.locked, c.status, c.closed_at = False, "in_review", None
    s = next(s for s in c.stages if s.key == "settlement")
    s.status, s.completed_at, s.completed_by = "in_progress", None, None
    workflow.refresh(db, claim_id)
    audit.record(db, "claim.reopened", user=user, claim_id=claim_id, entity="claim", entity_id=claim_id,
                 before={"status": "closed", "locked": True}, after={"status": c.status, "locked": False}, reason=reason)
    db.commit()
    return settlement_state(db, c, user)
