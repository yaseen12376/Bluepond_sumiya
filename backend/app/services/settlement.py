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

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import settings
from app.money import ROUNDING_LABEL, fmt, usd
from app.models import OPEN_FINDING, STAGES, Approval, Calculation, Claim, Finding, Payment, User
from app.services import facts
from app.services.rules import estimate as est
from app.services.rules import financial as fin
from app.services.workflow import GATES, OPTIONAL_NOTE

D0 = Decimal("0")
METHOD = "Demo methodology, pending carrier approval"
MANAGER_BAND = Decimal("100000.00")
LABELS = dict(STAGES)
TREATMENT = {"blocker": "blocks", "high": "blocks", "medium": "acknowledge", "low": "waivable", "info": "waivable"}
TREATMENT_LABEL = {"blocks": "Blocks approval", "acknowledge": "Needs acknowledgement", "waivable": "Can be waived"}


def m(x: Decimal | None) -> str | None:
    return fmt(x)


def adjustments(db: Session, claim_id: str) -> list[dict]:
    """Reviewer-confirmed estimate flags (AC-045: category, source, amount, reviewer and status). A room flag (rooms-v1,
    ROOM.*) counts only with the amount the reviewer typed: its own amount is at stake, not a saving (2 Dec 2026)."""
    out = []
    for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.stage_key == "estimate",
                                              Finding.status == "accepted",
                                              or_(Finding.code.like("EST.%"), Finding.code.like("ROOM.%")),
                                              Finding.code.notlike("EST.reconcile%")).order_by(Finding.created_at)):
        disp = f.disposition or {}
        if disp.get("treatment") != "adjust":  # PRD §15.3: accepted is not deducted until treatment is decided
            continue
        typed = disp.get("amount") not in (None, "")
        if f.code.startswith("ROOM.") and not typed:
            continue
        amt = Decimal(str(disp["amount"])) if typed else f.amount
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
    """The review modules the recommendation waits for. An optional module with no document yet (Supporting, SOL:
    workflow.OPTIONAL_NOTE) does not hold it, the same rule as the settlement gate in workflow.refresh."""
    st = {s.key: s for s in claim.stages}
    return [{"key": k, "label": LABELS[k], "status": st[k].status if k in st else "not_started",
             "done": k in st and (st[k].status in ("completed", "waived")
                                  or (k in OPTIONAL_NOTE and st[k].note == OPTIONAL_NOTE[k]))}
            for k in GATES["settlement"]]


def exceptions(db: Session, claim_id: str) -> list[dict]:
    """Every open finding on the claim and how RS-DEMO-1 treats it at approval and closure."""
    out = []
    for f in db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.status.in_(OPEN_FINDING)).order_by(Finding.created_at)):
        t = TREATMENT.get(f.severity, "acknowledge")
        out.append({"finding_id": f.id, "stage": f.stage_key, "stage_label": LABELS.get(f.stage_key, f.stage_key), "code": f.code,
                    "title": f.title, "severity": f.severity, "category": f.category, "amount": m(f.amount),
                    "treatment": t, "treatment_label": TREATMENT_LABEL[t]})
    return out


def compute(db: Session, claim: Claim, current: dict | None = None) -> dict:
    """The live recommendation: inputs, ordered steps, result and what still stands in the way of submitting it.
    `current`: the current estimate version (est.current_version) when the caller has read it already."""
    # its header only: the estimate checks (est.build) are not needed here
    cur = current if current is not None else est.current_version(db, claim)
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
        issue("input", "deductible", "The policy deductible has not been read yet", "initial_review", "initial-review?tab=source")
    for p in prereqs(claim):
        if not p["done"]:
            issue("submit", f"stage.{p['key']}", f"{p['label']} is not signed off", p["key"], p["key"].replace("_", "-"))
    for ev in fin.payment_evidence(db, claim):
        if ev["status"] == "unverified":
            issue("submit", "payment_evidence", f"Payment {ev['payment_ref'] or ev['filename']} ({usd(ev['amount'])}) on file is not "
                  "verified, so it is not deducted yet", "supporting", "supporting?tab=payments")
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
    pending = [f for f in exc if f["stage"] in ("estimate", "supporting") and f["amount"]]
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


FINAL_ROLE = "leadership"  # PRD v2.1 + the user's rule (29 Nov): only the final settlement approval is Leadership's


def chain_for(net: Decimal) -> list[tuple[int, str]]:
    """Any user recommends; above the band a second approver of either role whose own limit covers the net signs;
    a Leadership user with authority >= net gives the final approval. The recommender never approves."""
    levels = [(1, "Recommendation")]
    if net > MANAGER_BAND:
        levels.append((2, "Second approval"))
    return levels + [(len(levels) + 1, "Final approval (Leadership)")]


def required_authority(level: int, n_levels: int, net: Decimal) -> Decimal | None:
    return net if level > 1 else None


def authority_rule(level: int, n_levels: int, net: Decimal, approver: User | None) -> str:
    band = f"band {'above' if net > MANAGER_BAND else 'up to'} {usd(MANAGER_BAND)}"
    lim = usd(approver.authority_limit) if approver and approver.authority_limit is not None else "—"
    if level == 1:
        return f"{settings.ruleset}: recommendation by any reviewer; the recommender cannot approve it"
    if level < n_levels:
        return f"{settings.ruleset} {band}: second approval by authority {lim} covering {usd(net)}; segregation of duties applied"
    return f"{settings.ruleset} {band}: final approval by Leadership, authority {lim} covers {usd(net)}; segregation of duties applied"


def override_rule(skipped: list[str]) -> str:
    """The rule text on an approval the testing super admin decided past one or more controls (api/settlement.decide)."""
    return f"Super admin override (testing): {', '.join(skipped)} not applied"


def approvers(db: Session) -> list[User]:
    """Users holding an authority limit, either role (the configured authority matrix, PRD §14.2)."""
    return list(db.scalars(select(User).where(User.role.in_(("leadership", "adjuster")), User.active.is_(True),
                                              User.authority_limit.is_not(None)).order_by(User.authority_limit)))


def candidates(db: Session, calc: Calculation, chain: list[Approval], level: int) -> list[User]:
    """Who may decide this level: someone outside the chain (not the recommender, no second level) with the authority;
    the final level is Leadership's. An earlier level is not routed to someone whose approval would leave nobody able
    to sign the final level."""
    net = Decimal(calc.result["net"])
    taken = {calc.created_by} | {a.user_id for a in chain if a.user_id and a.level != level}
    everyone = approvers(db)

    def able(lvl: int, exclude: set) -> list[User]:
        need = required_authority(lvl, len(chain), net)
        final = lvl == len(chain)
        return [u for u in everyone if u.id not in exclude and (need is None or (u.authority_limit or D0) >= need)
                and (not final or u.role == FINAL_ROLE)]

    pool = able(level, taken)
    if level < len(chain):
        pool = [u for u in pool if able(len(chain), taken | {u.id})] or pool
    return pool


def authority_matrix(db: Session, net: Decimal | None, recommender_id: str | None = None) -> list[dict]:
    """Who can sign each level of the chain for this net, and why someone cannot (PRD v2.1 §14.2; shown on the page).
    Any user recommends; above the band a second approver of either role whose limit covers the net signs; the final
    approval is a Leadership user whose limit covers the net; the recommender never approves."""
    if net is None:
        return []
    levels = chain_for(net)
    users = approvers(db)
    out = []
    for lvl, label in levels:
        final = lvl == len(levels)
        who = []
        if lvl == 1:
            rule = "Any reviewer can recommend. The recommender cannot approve the same settlement."
        elif final:
            rule = f"A Leadership user whose authority limit covers {usd(net)}. Not the recommender or the second approver."
        else:
            rule = f"Either role, with an authority limit that covers {usd(net)}. Not the recommender."
        if lvl > 1:
            for u in users:
                why = None
                if recommender_id and u.id == recommender_id:
                    why = "Made the recommendation"
                elif (u.authority_limit or D0) < net:
                    why = f"Authority limit {usd(u.authority_limit or D0)} is below the net"
                elif final and u.role != FINAL_ROLE:
                    why = "Final approval is for Leadership"
                who.append({"id": u.id, "name": u.name, "title": u.title, "role": u.role, "authority_limit": fmt(u.authority_limit),
                            "can_sign": why is None, "why_not": why})
        out.append({"level": lvl, "label": label, "final": final, "rule": rule, "required_authority": m(net) if lvl > 1 else None,
                    "people": who})
    return out
