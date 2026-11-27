"""Settlement calculation and approval routing (PRD 5.9 SET-01..08, AC-048..054).

Decimal only, rule set RS-DEMO-1. A stored calculation keeps the rule-set version, a snapshot of each input with its
source and the ordered steps, so it can be reproduced. The method is a demo methodology pending carrier approval:
ACV basis (RCV less depreciation, with recoverable depreciation held back), the deductible applied once, then verified
prior payments and reviewer-confirmed adjustments. Open flags are potential variances and are never deducted.

Approval routing (RS-DEMO-1): the examiner's recommendation is level 1. A claims manager approves at level 2. Above
the manager band a final approver with enough authority approves at level 3. Nobody approves their own
recommendation or two levels of one chain, and the final approver's authority limit must cover the net amount.
"""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.money import ROUNDING_LABEL, fmt, usd
from app.models import OPEN_FINDING, STAGES, Approval, Calculation, Claim, Finding, Payment, User
from app.services import facts
from app.services.rules import estimate as est
from app.services.rules import financial as fin
from app.services.workflow import GATES

D0 = Decimal("0")
METHOD = "Demo methodology, pending carrier approval"
MANAGER_BAND = Decimal("100000.00")
LABELS = dict(STAGES)
TREATMENT = {"blocker": "blocks", "high": "blocks", "medium": "acknowledge", "low": "waivable", "info": "waivable"}
TREATMENT_LABEL = {"blocks": "Blocks approval", "acknowledge": "Needs acknowledgement", "waivable": "Can be waived"}


def m(x: Decimal | None) -> str | None:
    return fmt(x)


def adjustments(db: Session, claim_id: str) -> list[dict]:
    """Reviewer-confirmed estimate flags (AC-045: category, source, amount, reviewer and status)."""
    out = []
    for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "estimate",
                                              Finding.status == "confirmed", Finding.code.like("EST.%"),
                                              Finding.code.notlike("EST.reconcile%")).order_by(Finding.created_at)):
        disp = f.disposition or {}
        amt = Decimal(str(disp["amount"])) if disp.get("amount") not in (None, "") else f.amount
        if amt is None:
            continue
        data = f.data or {}
        out.append({"finding_id": f.id, "code": f.code, "category": f.category, "category_label": data.get("category_label"),
                    "title": f.title, "amount": m(amt), "line": data.get("code"), "rule": data.get("rule"),
                    "by": disp.get("by"), "at": disp.get("at"), "reason": disp.get("reason"), "refs": f.source_refs or []})
    return out


def prior_payments(db: Session, claim_id: str) -> list[dict]:
    return [{"payment_id": p.id, "payment_ref": p.payment_ref, "amount": m(p.amount), "paid_on": p.paid_on.isoformat() if p.paid_on else None,
             "document_id": p.evidence_document_id, "status": p.status, "note": p.note}
            for p in db.scalars(select(Payment).where(Payment.claim_id == claim_id, Payment.kind == "prior",
                                                      Payment.status == "verified").order_by(Payment.created_at))]


def prereqs(claim: Claim) -> list[dict]:
    st = {s.key: s for s in claim.stages}
    return [{"key": k, "label": LABELS[k], "status": st[k].status if k in st else "not_started",
             "done": k in st and st[k].status in ("completed", "waived")} for k in GATES["settlement"]]


def exceptions(db: Session, claim_id: str) -> list[dict]:
    """Every open finding on the claim and how RS-DEMO-1 treats it at approval and closure."""
    out = []
    for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.status.in_(OPEN_FINDING)).order_by(Finding.created_at)):
        t = TREATMENT.get(f.severity, "acknowledge")
        out.append({"finding_id": f.id, "stage": f.stage_key, "stage_label": LABELS.get(f.stage_key, f.stage_key), "code": f.code,
                    "title": f.title, "severity": f.severity, "category": f.category, "amount": m(f.amount),
                    "treatment": t, "treatment_label": TREATMENT_LABEL[t]})
    return out


def compute(db: Session, claim: Claim) -> dict:
    """The live recommendation: inputs, ordered steps, result and what still stands in the way of submitting it."""
    eb = est.build(db, claim)
    cur = eb["current"]
    pol = facts.fields(db, claim.id, "policy")
    ded_f = pol.get("deductible") or {}
    rcv, dep, acv_printed = ((est.hval(cur, k) if cur else None) for k in ("rcv", "depreciation", "acv"))
    ded = est.g.to_decimal(ded_f.get("value"))
    adj = adjustments(db, claim.id)
    prior = prior_payments(db, claim.id)
    adj_total = sum((Decimal(a["amount"]) for a in adj), D0)
    prior_total = sum((Decimal(p["amount"]) for p in prior), D0)
    issues: list[dict] = []  # kind "input": cannot calculate; kind "submit": cannot submit or approve

    def issue(kind: str, code: str, text: str, stage: str, link: str | None = None):
        issues.append({"kind": kind, "code": code, "text": text, "stage": stage, "link": link})

    if cur is None or rcv is None or dep is None:
        issue("input", "estimate", "No estimate with RCV and depreciation has been read yet", "estimate", "estimate")
    if ded is None:
        issue("input", "deductible", "The policy deductible has not been read yet", "coverage", "coverage?tab=source")
    for p in prereqs(claim):
        if not p["done"]:
            issue("submit", f"stage.{p['key']}", f"{p['label']} is not signed off", p["key"], p["key"].replace("_", "-"))
    for ev in fin.payment_evidence(db, claim):
        if ev["status"] == "unverified":
            issue("submit", "payment_evidence", f"Payment {ev['payment_ref'] or ev['filename']} ({usd(ev['amount'])}) on file is not "
                  "verified, so it is not deducted yet", "financials", "financials?tab=payments")
    exc = exceptions(db, claim.id)
    n_block = sum(e["treatment"] == "blocks" for e in exc)
    if n_block:
        issue("submit", "exceptions", f"{n_block} open exception(s) block approval", "settlement", None)

    steps, result = [], None
    if not any(i["kind"] == "input" for i in issues):
        acv = rcv - dep
        if acv_printed is not None and abs(acv - acv_printed) > est.TOLERANCE:
            issue("submit", "reconcile", f"Estimate ACV {usd(acv_printed)} does not equal RCV less depreciation {usd(acv)}",
                  "estimate", "estimate")
        run = rcv

        def step(key, label, op, amount, refs, basis, link=None, running=True):
            steps.append({"n": len(steps) + 1, "key": key, "label": label, "op": op, "amount": m(amount),
                          "running": m(run) if running else None, "refs": refs, "basis": basis, "link": link})

        step("rcv", f"Gross amount: replacement cost value (estimate {cur['label']})", "=", rcv, est.hrefs(cur, "rcv"),
             "Printed estimate RCV, reconciled to its line items", "estimate")
        step("taxes", "Taxes", "info", None, [], "No separate tax line: taxes are inside the estimate's line pricing",
             "estimate", running=False)
        run = run - dep
        step("depreciation", "Less recoverable depreciation (held back)", "-", dep, est.hrefs(cur, "depreciation"),
             "Released when repairs are completed and documented", "estimate")
        step("acv", "Actual cash value", "subtotal", run, est.hrefs(cur, "acv"),
             f"Matches the printed ACV {usd(acv_printed)}" if acv_printed is not None and abs(acv - acv_printed) <= est.TOLERANCE
             else "RCV less depreciation", "estimate")
        run = run - ded
        step("deductible", "Less deductible (applied once)", "-", ded, ded_f.get("refs") or [], "Policy declarations",
             "coverage?tab=source")
        run = run - prior_total
        step("prior_payments", "Less verified prior payments", "-", prior_total, [],
             ", ".join(f"{p['payment_ref']} {usd(p['amount'])}" for p in prior) or "No verified prior payments",
             "financials?tab=payments")
        run = run - adj_total
        step("adjustments", "Less reviewer-confirmed adjustments", "-", adj_total, [r for a in adj for r in a["refs"]][:8],
             (", ".join(f"{a['line'] or a['code']} {usd(a['amount'])}" for a in adj) or "None confirmed")
             + "; open flags are not deducted", "estimate")
        step("net", "Recommended net settlement", "total", run, [], f"{METHOD} · {settings.ruleset}")
        result = {"net": m(run), "gross": m(rcv), "acv": m(acv), "recoverable_depreciation_held": m(dep), "deductible": m(ded),
                  "prior_payments": m(prior_total), "adjustments": m(adj_total), "currency": claim.currency or "USD",
                  "method": METHOD, "ruleset": settings.ruleset, "rounding": ROUNDING_LABEL}
        if run < 0:
            issue("submit", "negative", "The net amount is below zero; review the inputs", "settlement")
    inputs = {
        "estimate": {"document_id": cur["document"].id, "filename": cur["document"].filename, "version": cur["label"],
                     "rcv": m(rcv), "depreciation": m(dep), "acv_printed": m(acv_printed),
                     "refs": est.hrefs(cur, "rcv", "depreciation", "acv")} if cur else None,
        "deductible": {"amount": m(ded), "output_id": ded_f.get("output_id"), "refs": ded_f.get("refs") or []},
        "prior_payments": prior, "adjustments": adj, "ruleset": settings.ruleset, "method": METHOD, "rounding": ROUNDING_LABEL,
    }
    inputs["fingerprint"] = fingerprint(inputs)
    pending = [f for f in exc if f["stage"] in ("estimate", "financials") and f["amount"]]
    return {"inputs": inputs, "steps": steps, "result": result, "issues": issues, "exceptions": exc,
            "not_deducted": {"count": len(pending), "amount": m(sum((Decimal(f["amount"]) for f in pending), D0))}}


def material(inputs: dict) -> dict:
    """The parts of a calculation whose change re-opens approval (SET-04): amounts and the records behind them."""
    e = inputs.get("estimate") or {}
    return {"estimate": [e.get("document_id"), e.get("rcv"), e.get("depreciation")],
            "deductible": (inputs.get("deductible") or {}).get("amount"),
            "prior": sorted((p["payment_id"], p["amount"]) for p in inputs.get("prior_payments") or []),
            "adjustments": sorted((a["finding_id"], a["amount"]) for a in inputs.get("adjustments") or []),
            "ruleset": inputs.get("ruleset"), "method": inputs.get("method")}


def fingerprint(inputs: dict) -> str:
    return hashlib.sha256(json.dumps(material(inputs), sort_keys=True, default=str).encode()).hexdigest()[:16]


def latest(db: Session, claim_id: str) -> Calculation | None:
    return db.scalars(select(Calculation).where(Calculation.claim_id == claim_id, Calculation.kind == "settlement",
                                                Calculation.status != "superseded").order_by(Calculation.created_at.desc())).first()


def chain_for(net: Decimal) -> list[tuple[int, str]]:
    levels = [(1, "Examiner recommendation"), (2, "Claims manager approval")]
    return levels + [(3, "Final approval")] if net > MANAGER_BAND else levels


def required_authority(level: int, n_levels: int, net: Decimal) -> Decimal | None:
    return net if level == n_levels and level > 1 else None


def authority_rule(level: int, n_levels: int, net: Decimal, approver: User | None) -> str:
    band = f"band {'above' if net > MANAGER_BAND else 'up to'} {usd(MANAGER_BAND)}"
    if level == 1:
        return f"{settings.ruleset}: recommendation by a claims examiner; the recommender cannot approve it"
    if level < n_levels:
        return f"{settings.ruleset} {band}: manager review, then final approval by authority of at least {usd(net)}"
    lim = usd(approver.authority_limit) if approver and approver.authority_limit is not None else "—"
    return f"{settings.ruleset} {band}: final authority {lim} covers {usd(net)}; segregation of duties applied"


def override_rule(skipped: list[str]) -> str:
    """The rule text on an approval the testing super admin decided past one or more controls (api/settlement.decide)."""
    return f"Super admin override (testing): {', '.join(skipped)} not applied"


def approvers(db: Session) -> list[User]:
    return list(db.scalars(select(User).where(User.role == "claims_manager", User.active.is_(True)).order_by(User.authority_limit)))


def candidates(db: Session, calc: Calculation, chain: list[Approval], level: int) -> list[User]:
    """Who may decide this level: a manager outside the chain (not the recommender, no second level) with the authority.
    An earlier level is not routed to someone whose approval would leave nobody able to sign the final level."""
    net = Decimal(calc.result["net"])
    taken = {calc.created_by} | {a.user_id for a in chain if a.user_id and a.level != level}
    everyone = approvers(db)

    def able(lvl: int, exclude: set) -> list[User]:
        need = required_authority(lvl, len(chain), net)
        return [u for u in everyone if u.id not in exclude and (need is None or (u.authority_limit or D0) >= need)]

    pool = able(level, taken)
    if level < len(chain):
        pool = [u for u in pool if able(len(chain), taken | {u.id})] or pool
    return pool
