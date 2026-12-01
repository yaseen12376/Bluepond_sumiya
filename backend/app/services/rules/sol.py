"""Statement of Loss review and settlement letter reconciliation (PRD v2.1 §13, §14.1; SC-04, SC-05, SC-06).

The latest SOL version is identified (older ones are superseded, a date/version conflict is shown, not guessed), then each
line of its bridge is compared with the app's own figures after the basis is matched: estimate amount (RCV / ACV / net
claim), recoverable and non-recoverable depreciation, the policy deductible for the peril, verified prior payments,
invoices and expenses, and the net payable. Every row is Pass, Flag, Review or Unable to verify, with source refs.

Participation is shown as printed and applied only to reproduce the SOL's own arithmetic. The module never builds a
participating-organisation allocation or carrier-share reconciliation (PRD v2.1 §13.3, SC-05).

The settlement letter is shown for human review: gross and net kept apart, breakdown, payee, release terms (listed,
never interpreted), and the exact difference from the latest SOL net. Money is Decimal; strings leave this module.
"""
from __future__ import annotations

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from itertools import combinations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, Payment
from app.money import usd
from app.services import facts
from app.services.rules import estimate as est
from app.services.rules import financial as fin
from app.services.rules import finding_id
from app.vision import grounding as g

D0 = Decimal("0")
TOL = Decimal("1.00")
CENT = Decimal("0.01")
STATUS_LABEL = {"pass": "Pass", "flag": "Flag", "review": "Review", "unable": "Unable to verify", "info": "Shown"}
OUTCOME = {"pass": "pass", "flag": "flag", "review": "review", "unable": "unable", "info": "na"}
SOL_STATUS = [("final", r"final"), ("approved", r"approv"), ("preliminary", r"prelim"), ("draft", r"draft"), ("revised", r"revis|amend")]
MAX_SUBSET = 14


def q(x: Decimal | None) -> Decimal | None:
    return x.quantize(CENT, rounding=ROUND_HALF_UP) if x is not None else None


def dec(f: dict, k: str, absolute: bool = False) -> Decimal | None:
    d = g.to_decimal((f.get(k) or {}).get("value"))
    return abs(d) if d is not None and absolute else d


def refs_of(f: dict, *keys: str) -> list:
    return [r for k in keys for r in (f.get(k) or {}).get("refs") or []]


def ref_for(doc_id: str, f: dict, *keys: str) -> list:
    return [{**r, "document_id": r.get("document_id") or doc_id} for r in refs_of(f, *keys)]


# ---------------------------------------------------------------- versions
def versions(db: Session, claim: Claim) -> list[dict]:
    out = []
    for d in facts.docs_of(db, claim.id, "statement_of_loss"):
        f = facts.doc_fields(db, d)
        text = fin.fval(f, "sol_version") or ""
        num = re.search(r"\d+", text)
        status = next((k for k, pat in SOL_STATUS if re.search(pat, text, re.I)), None)
        out.append({"document": d, "fields": f, "number": int(num.group()) if num else None, "status": status, "version_text": text,
                    "date": g.parse_date(fin.fval(f, "sol_date")), "sol_number": fin.fval(f, "sol_number"),
                    "basis": dec(f, "estimate_basis_amount"), "rec": dec(f, "rec_depreciation", True),
                    "nonrec": dec(f, "nonrec_depreciation", True), "deductible": dec(f, "deductible", True),
                    "participation": dec(f, "participation_pct"), "prior": dec(f, "prior_payments", True),
                    "expenses": dec(f, "expenses_total", True), "net": dec(f, "net_payable")})
    out.sort(key=lambda v: (v["number"] if v["number"] is not None else 0, v["date"] or date.min, v["document"].uploaded_at))
    for i, v in enumerate(out):
        v["label"] = f"v{v['number']}" if v["number"] is not None else f"Statement {i + 1}"
        v["latest"] = i == len(out) - 1
    return out


def ambiguity(vs: list[dict]) -> str | None:
    """Why the latest version is not certain (PRD §13.2: show ambiguity if dates or status conflict)."""
    if len(vs) < 2:
        return None
    latest = vs[-1]
    nums = [v["number"] for v in vs]
    if None in nums:
        return "Some versions carry no version number, so the order follows their dates and upload time."
    if len(set(nums)) < len(nums):
        return "Two statements carry the same version number."
    for v in vs[:-1]:
        if v["date"] and latest["date"] and v["date"] > latest["date"]:
            return f"{v['label']} is dated after {latest['label']}: confirm which statement is the latest."
        if v["status"] == "final" and latest["status"] != "final":
            return f"{v['label']} is marked final but {latest['label']} was issued after it."
    return None


def version_view(v: dict, est_labels: dict[str, str]) -> dict:
    f, did = v["fields"], v["document"].id
    return {"document_id": did, "filename": v["document"].filename, "label": v["label"], "latest": v["latest"],
            "superseded": not v["latest"], "status": v["status"], "version_text": v["version_text"] or None,
            "date": v["date"].isoformat() if v["date"] else None, "sol_number": v["sol_number"],
            "basis": est.money(v["basis"]), "rec": est.money(v["rec"]), "nonrec": est.money(v["nonrec"]),
            "deductible": est.money(v["deductible"]), "participation": est.plain(v["participation"]) if v["participation"] is not None else None,
            "prior": est.money(v["prior"]), "expenses": est.money(v["expenses"]), "net": est.money(v["net"]),
            "estimate_version": est_labels.get(did), "refs": ref_for(did, f, "net_payable")}


# ---------------------------------------------------------------- the app's own figures
def policy_deductible(db: Session, claim: Claim, peril: str | None) -> dict | None:
    """The applicable deductible: the peril's own figure where the policy states one, else the per-occurrence deductible."""
    pol = facts.fields(db, claim.id, "policy")

    def one(name: str, label: str) -> dict | None:
        f = pol.get(name)
        d = g.to_decimal(f["value"]) if f else None
        return {"amount": abs(d), "label": label, "refs": f.get("refs") or [], "document_id": f.get("document_id")} if d is not None else None

    if peril == "water" and (r := one("deductible_water", "water deductible")):
        return r
    if peril == "storm" and (r := one("deductible_wind_hail", "wind / hail deductible")):
        return r
    by = (pol.get("deductibles_by_peril") or {}).get("value")
    if by and peril:
        pat = {"water": r"water|pipe|leak", "storm": r"wind|hail|storm", "fire": r"fire", "theft": r"theft|vandal"}.get(peril)
        m = pat and re.search(rf"(?:{pat})[^;\d$]*\$?\s?([\d,]+(?:\.\d+)?)", by, re.I)
        if m and (d := g.to_decimal(m.group(1))) is not None:
            f = pol["deductibles_by_peril"]
            return {"amount": d, "label": f"{peril} deductible", "refs": f.get("refs") or [], "document_id": f.get("document_id")}
    return one("deductible", "policy deductible")


def prior_figures(db: Session, claim: Claim) -> dict:
    pays = list(db.scalars(select(Payment).where(Payment.claim_id == claim.id, Payment.kind == "prior").order_by(Payment.created_at)))
    ver = [p for p in pays if p.status == "verified"]
    refs = [p.payment_ref for p in ver]
    return {"verified": sum((p.amount for p in ver), D0), "refs": refs, "duplicates": sorted({r for r in refs if refs.count(r) > 1}),
            "evidence": [e for e in fin.payment_evidence(db, claim) if e["status"] == "unverified"]}


def subset_match(invs: list[dict], target: Decimal) -> list[dict] | None:
    pool = [i for i in invs if i["total"] is not None][:MAX_SUBSET]
    for n in range(1, len(pool) + 1):
        for combo in combinations(pool, n):
            if abs(sum((i["total"] for i in combo), D0) - target) <= TOL:
                return list(combo)
    return None


# ---------------------------------------------------------------- rows
def mk(key: str, label: str, sol, app, status: str, reason: str, refs: list | None = None, *, link: str | None = None,
       severity: str | None = None, **extra) -> dict:
    diff = q(sol - app) if isinstance(sol, Decimal) and isinstance(app, Decimal) else None
    return {"key": key, "label": label, "sol": est.money(sol) if isinstance(sol, Decimal) else sol,
            "app": est.money(app) if isinstance(app, Decimal) else app, "difference": est.money(diff) if diff is not None else None,
            "status": status, "status_label": STATUS_LABEL[status], "reason": reason, "refs": refs or [], "link": link,
            "severity": severity or ("medium" if status == "flag" else "low"), **extra}


def compare(key: str, label: str, sol: Decimal | None, app: Decimal | None, refs: list, ok_reason: str, bad_reason, *,
            severity: str | None = None, link: str | None = None, missing_app: str = "The app has no figure to compare with") -> dict:
    if sol is None:
        return mk(key, label, None, q(app), "unable", "The Statement of Loss does not show this amount", refs, link=link)
    if app is None:
        return mk(key, label, sol, None, "unable", missing_app, refs, link=link)
    if abs(sol - app) <= TOL:
        return mk(key, label, sol, app, "pass", ok_reason, refs, link=link)
    return mk(key, label, sol, app, "flag", bad_reason(sol - app), refs, link=link, severity=severity)


def bridge(db: Session, claim: Claim, latest: dict, eb: dict | None) -> tuple[list[dict], dict]:
    f, did = latest["fields"], latest["document"].id
    cur = eb["current"] if eb else None
    peril = fin.reported_peril(db, claim)
    rows: list[dict] = []
    info: dict = {"estimate": None}
    rcv = acv = net_claim = rec_e = non_e = None
    if cur:
        rcv, acv, net_claim = (est.hval(cur, k) for k in ("rcv", "acv", "net_claim"))
        rec_e = est.hval(cur, "rec_depreciation")
        if rec_e is None:
            rec_e = est.hval(cur, "depreciation")
        non_e = est.hval(cur, "nonrec_depreciation")
        info["estimate"] = {"label": cur["label"], "document_id": cur["document"].id, "filename": cur["document"].filename}
    e_ref = lambda *k: ref_for(cur["document"].id, cur["fields"], *k) if cur else []  # noqa: E731

    # 1. estimate amount, after the basis is matched
    if not cur:
        rows.append(mk("basis", "Estimate amount", latest["basis"], None, "unable", "No estimate has been read yet", ref_for(did, f, "estimate_basis_amount"),
                       link="estimate"))
    elif latest["basis"] is None:
        rows.append(mk("basis", "Estimate amount", None, rcv, "unable", "The SOL does not show the estimate amount it starts from",
                       e_ref("rcv"), link="estimate"))
    else:
        cands = [(n, v) for n, v in (("RCV", rcv), ("ACV", acv), ("net claim", net_claim)) if v is not None]
        hit = next((n for n, v in cands if abs(latest["basis"] - v) <= TOL), None)
        if hit:
            rows.append(mk("basis", "Estimate amount", latest["basis"], dict(cands)[hit], "pass",
                           f"Equals the {hit} of estimate {cur['label']}", e_ref({"RCV": "rcv", "ACV": "acv", "net claim": "net_claim"}[hit]),
                           link="estimate", basis=hit))
        else:
            other = next((ev["label"] for ev in eb["versions"] if (est.hval(ev, "rcv") is not None
                                                                     and abs(latest["basis"] - est.hval(ev, "rcv")) <= TOL)), None)
            rows.append(mk("basis", "Estimate amount", latest["basis"], rcv, "flag",
                           f"Matches none of the RCV, ACV or net claim of estimate {cur['label']}"
                           + (f"; it matches {other}" if other else "") + f". Difference shown against RCV {usd(rcv)}.",
                           e_ref("rcv") + ref_for(did, f, "estimate_basis_amount"), link="estimate", severity="high"))
    # 2-3. depreciation
    rows.append(compare("rec_dep", "Recoverable depreciation", latest["rec"], rec_e, ref_for(did, f, "rec_depreciation") + e_ref("rec_depreciation", "depreciation"),
                        "Equals the estimate's recoverable depreciation",
                        lambda d: f"SOL holds {usd(latest['rec'])}; the estimate breakdown shows {usd(rec_e)} (difference {usd(abs(d))})",
                        link="estimate", missing_app="The estimate does not show recoverable depreciation separately"))
    rows.append(compare("nonrec_dep", "Non-recoverable depreciation", latest["nonrec"], non_e, ref_for(did, f, "nonrec_depreciation") + e_ref("nonrec_depreciation"),
                        "Equals the estimate's non-recoverable depreciation",
                        lambda d: f"SOL deducts {usd(latest['nonrec'])}; the estimate breakdown shows {usd(non_e)} (difference {usd(abs(d))})",
                        link="estimate", missing_app="The estimate does not show non-recoverable depreciation separately"))
    # 4. deductible
    pd = policy_deductible(db, claim, peril)
    ded_amt = pd["amount"] if pd else None
    rows.append(compare("deductible", "Deductible", latest["deductible"], ded_amt, ref_for(did, f, "deductible") + (pd["refs"] if pd else []),
                        f"Equals the {pd['label']}" if pd else "",
                        lambda d: f"SOL applies {usd(latest['deductible'])}; the {pd['label']} is {usd(ded_amt)} (SOL is {usd(abs(d))} "
                                  f"{'lower' if d < 0 else 'higher'}). Exact difference {usd(abs(d))}.",
                        severity="high", link="initial-review?tab=source", missing_app="The policy deductible has not been read yet"))
    # 5. prior payments
    pr = prior_figures(db, claim)
    s_prior = latest["prior"]
    ev_sum = sum((Decimal(e["amount"]) for e in pr["evidence"]), D0)
    pref = ref_for(did, f, "prior_payments")
    if pr["duplicates"]:
        rows.append(mk("prior", "Prior payments", s_prior, pr["verified"], "flag",
                       f"Payment {', '.join(pr['duplicates'])} is recorded more than once", pref, link="supporting?tab=payments", severity="high"))
    elif s_prior is None and pr["verified"] == 0 and not pr["evidence"]:
        rows.append(mk("prior", "Prior payments", None, D0, "pass", "No prior payment shown or on record", pref))
    elif s_prior is not None and abs(s_prior - pr["verified"]) <= TOL and pr["verified"] > 0:
        rows.append(mk("prior", "Prior payments", s_prior, pr["verified"], "pass", f"Equals the verified payment record ({', '.join(pr['refs'])})", pref,
                       link="supporting?tab=payments"))
    elif s_prior is not None and pr["verified"] == 0 and pr["evidence"] and abs(s_prior - ev_sum) <= TOL:
        e0 = pr["evidence"][0]
        rows.append(mk("prior", "Prior payments", s_prior, ev_sum, "review",
                       f"Matches the payment advice on file ({e0['payment_ref'] or e0['filename']}), which no one has verified yet. "
                       "Verify it on Supporting before it counts.", pref + e0["refs"], link="supporting?tab=payments"))
    elif s_prior is None:
        rows.append(mk("prior", "Prior payments", None, pr["verified"], "flag", f"Verified payments of {usd(pr['verified'])} are not shown in the SOL",
                       pref, link="supporting?tab=payments"))
    else:
        rows.append(mk("prior", "Prior payments", s_prior, pr["verified"] if pr["verified"] else ev_sum, "flag",
                       "No verified payment record supports the SOL figure" if not pr["verified"] else
                       f"SOL shows {usd(s_prior)}; verified payments total {usd(pr['verified'])}", pref, link="supporting?tab=payments"))
    # 6. invoices and expenses
    invs = fin.invoices(db, claim)
    exp, matched = latest["expenses"], None
    xref = ref_for(did, f, "expenses_total")
    if exp is None or exp == 0:
        rows.append(mk("expenses", "Invoices / expenses", exp, None, "pass" if not invs else "review",
                       "No expenses claimed in the SOL" if not invs else "The SOL claims no expenses; invoices are on file, so confirm none are payable",
                       xref, link="supporting"))
    elif not invs:
        rows.append(mk("expenses", "Invoices / expenses", exp, None, "unable", "No invoice is on file to support the expenses claimed", xref, link="supporting"))
    else:
        matched = subset_match(invs, exp)
        all_total = sum((i["total"] for i in invs if i["total"] is not None), D0)
        if matched:
            names = ", ".join(f"{i['vendor'] or i['number']} {usd(i['total'])}" for i in matched)
            rows.append(mk("expenses", "Invoices / expenses", exp, exp, "pass", f"Equals the invoices on file: {names}", xref, link="supporting"))
        else:
            rows.append(mk("expenses", "Invoices / expenses", exp, None, "flag",
                           f"{usd(exp)} equals no combination of the {len(invs)} invoices on file ({usd(all_total)} in all): unsupported, unpaid or duplicate value",
                           xref, link="supporting"))
    # possible double count: an expert invoice paid as an expense while the estimate carries a specialist line
    if matched and cur:
        expert = [i for i in matched if fin.EXPERT_LIKE.search(i["vendor"] or "")]
        spec = [l for l in cur["lines"] if re.search(r"engineer|specialist|consult", l["description"] or "", re.I)]
        if expert and spec:
            e, l = expert[0], spec[0]
            rows.append(mk("double_count", "Possible double count", e["total"], l["total"], "review",
                           f"{e['vendor']} {usd(e['total'])} is in the SOL expenses, and estimate {cur['label']} has a specialist line "
                           f"“{l['description']}”{' (' + usd(l['total']) + ')' if l['total'] is not None else ''}. Check that the fee is paid once.",
                           ref_for(did, f, "expenses_total") + l["refs"], link="estimate", severity="medium"))
    # 7. net payable: its own arithmetic, then the app's figures
    pct = latest["participation"]
    info["participation"] = {"pct": est.plain(pct) if pct is not None else None,
                             "note": "Shown as printed. This review does not allocate shares between participating organisations (PRD v2.1 §13.3)."}

    def run_net(basis, rec, non, ded, exp_, prior, m_order) -> Decimal:
        loss = basis - rec - non - ded + (exp_ or D0)
        share = pct / 100 if pct is not None and D0 < pct < 100 else Decimal(1)
        return q(loss * share - prior) if m_order == "share_first" else q((loss - prior) * share)

    nref = ref_for(did, f, "net_payable")
    need = (latest["basis"], latest["rec"], latest["nonrec"], latest["deductible"], latest["net"])
    if any(x is None for x in need):
        rows.append(mk("net_arith", "Net follows from the SOL's own lines", latest["net"], None, "unable", "A line of the bridge is not shown, so the net cannot be rebuilt", nref))
    else:
        ps = s_prior or D0
        calc = [run_net(latest["basis"], latest["rec"], latest["nonrec"], latest["deductible"], latest["expenses"], ps, o) for o in ("share_first", "prior_first")]
        hit = next((c for c in calc if abs(c - latest["net"]) <= TOL), None)
        if hit is not None:
            rows.append(mk("net_arith", "Net follows from the SOL's own lines", latest["net"], hit, "pass",
                           "Rebuilt from its own lines" + (f", participation {est.plain(pct)}% applied as printed" if pct is not None and D0 < pct < 100 else ""), nref))
        else:
            rows.append(mk("net_arith", "Net follows from the SOL's own lines", latest["net"], calc[0], "flag",
                           f"Its own lines give {usd(calc[0])}, not the {usd(latest['net'])} printed (difference {usd(abs(latest['net'] - calc[0]))})", nref, severity="high"))
    base = (rcv, rec_e, non_e) if None not in (rcv, rec_e, non_e, ded_amt) else None
    if latest["net"] is None or base is None:
        rows.append(mk("net", "Net payable", latest["net"], None, "unable", "The app's figures are not complete enough to rebuild the net", nref, link="estimate"))
    else:
        exp_app = exp if (exp and matched) else D0
        prior_app = pr["verified"] if pr["verified"] else (ev_sum if (s_prior and pr["evidence"] and abs(s_prior - ev_sum) <= TOL) else pr["verified"])
        app_net = run_net(base[0], base[1], base[2], ded_amt, exp_app, prior_app, "share_first")
        steps = [{"label": "Estimate amount (basis matched)", "app": est.money(base[0])},
                 {"label": "Less recoverable depreciation", "app": est.money(base[1])},
                 {"label": "Less non-recoverable depreciation", "app": est.money(base[2])},
                 {"label": f"Less {pd['label'] if pd else 'deductible'}", "app": est.money(ded_amt)},
                 {"label": "Plus invoices / expenses supported", "app": est.money(exp_app)},
                 {"label": "Less prior payments", "app": est.money(prior_app)}]
        d = q(latest["net"] - app_net)
        if abs(d) <= TOL:
            rows.append(mk("net", "Net payable", latest["net"], app_net, "pass", "Equals the net rebuilt from the app's own figures", nref, steps=steps))
        else:
            why = [r["label"].lower() for r in rows if r["status"] == "flag" and r["key"] in ("basis", "rec_dep", "nonrec_dep", "deductible", "prior", "expenses")]
            rows.append(mk("net", "Net payable", latest["net"], app_net, "flag",
                           f"SOL net is {usd(abs(d))} {'above' if d > 0 else 'below'} the net rebuilt from the app's figures"
                           + (f"; it follows from {', '.join(why)}" if why else ""), nref, steps=steps, severity="high"))
    return rows, info


# ---------------------------------------------------------------- settlement letter (§14.1)
def letters(db: Session, claim: Claim) -> list[dict]:
    out = []
    for d in facts.docs_of(db, claim.id, "settlement_letter"):
        f = facts.doc_fields(db, d)
        out.append({"document": d, "fields": f, "date": g.parse_date(fin.fval(f, "letter_date")), "number": fin.fval(f, "letter_number"),
                    "payee": fin.fval(f, "payee"), "gross": dec(f, "gross_amount"), "deductible": dec(f, "deductible", True),
                    "prior": dec(f, "prior_payments", True), "net": dec(f, "net_payable"), "release": fin.fval(f, "release_terms"),
                    "sol_ref": fin.fval(f, "sol_reference")})
    out.sort(key=lambda x: (x["date"] or date.min, x["document"].uploaded_at))
    return out


def letter_rows(db: Session, claim: Claim, lt: dict, latest: dict | None) -> list[dict]:
    f, did = lt["fields"], lt["document"].id
    rows = []
    sol_net = latest["net"] if latest else None
    sol_gross = (latest["net"] + (latest["prior"] or D0)) if latest and latest["net"] is not None else None
    lab = latest["label"] if latest else "the SOL"
    rows.append(compare("net", "Net settlement vs SOL net", lt["net"], sol_net, ref_for(did, f, "net_payable") + (ref_for(latest["document"].id, latest["fields"], "net_payable") if latest else []),
                        f"Equals the net of {lab}", lambda d: f"The letter's net is {usd(abs(d))} {'above' if d > 0 else 'below'} the {lab} net of {usd(sol_net)}. Exact difference {usd(abs(d))}.",
                        severity="high", link="sol", missing_app="No Statement of Loss to compare with"))
    rows.append(compare("gross", "Gross settlement vs SOL", lt["gross"], sol_gross, ref_for(did, f, "gross_amount"),
                        f"Equals the amount before prior payments in {lab}", lambda d: f"The letter's gross is {usd(abs(d))} {'above' if d > 0 else 'below'} the {lab} amount before prior payments ({usd(sol_gross)})",
                        link="sol", missing_app="No Statement of Loss to compare with"))
    if lt["gross"] is not None and lt["net"] is not None and lt["prior"] is not None:
        calc = lt["gross"] - lt["prior"]
        if abs(calc - lt["net"]) <= TOL:
            rows.append(mk("arith", "Letter net follows from its gross and prior payments", lt["net"], q(calc), "pass", "Gross less prior payments equals the net", ref_for(did, f, "net_payable")))
        else:
            rows.append(mk("arith", "Letter net follows from its gross and prior payments", lt["net"], q(calc), "flag",
                           f"Gross {usd(lt['gross'])} less prior {usd(lt['prior'])} is {usd(calc)}; the net is {usd(abs(calc - lt['net']))} "
                           f"{'higher' if lt['net'] > calc else 'lower'}, an amount the letter does not itemise", ref_for(did, f, "net_payable", "gross_amount", "prior_payments")))
    pr = prior_figures(db, claim)
    if lt["prior"] is not None:
        rows.append(compare("prior", "Prior payments vs payment record", lt["prior"], pr["verified"] or (latest["prior"] if latest else None), ref_for(did, f, "prior_payments"),
                            "Equals the payment record", lambda d: f"The letter deducts {usd(lt['prior'])}; the record shows {usd(pr['verified'])}", link="supporting?tab=payments"))
    if lt["deductible"] is not None and latest and latest["deductible"] is not None:
        rows.append(compare("deductible", "Deductible vs SOL", lt["deductible"], latest["deductible"], ref_for(did, f, "deductible"),
                            f"Equals the {lab} deductible", lambda d: f"The letter states {usd(lt['deductible'])}; {lab} applies {usd(latest['deductible'])}", link="sol"))
    # payee against the authorised payee record (the insured on the claim)
    if lt["payee"]:
        a, b = fin._tokens(lt["payee"]), fin._tokens(claim.insured_name)
        ok = bool(a & b) if b else None
        rows.append(mk("payee", "Payee", lt["payee"], claim.insured_name, "pass" if ok else ("review" if ok is False else "unable"),
                       "Matches the insured on the claim" if ok else ("Does not match the insured on the claim: confirm the authorised payee"
                                                                       if ok is False else "No payee record to compare with"), ref_for(did, f, "payee")))
    if lt["sol_ref"] and latest:
        nums = set(re.findall(r"\d+", lt["sol_ref"]))
        mine = {str(latest["number"])} if latest["number"] is not None else set()
        ok = bool(nums & mine) or (latest["sol_number"] and latest["sol_number"].lower() in lt["sol_ref"].lower())
        rows.append(mk("sol_ref", "Statement of Loss the letter refers to", lt["sol_ref"], latest["label"], "pass" if ok else "review",
                       "Refers to the latest Statement of Loss" if ok else f"The letter refers to a different statement than the latest ({latest['label']})", ref_for(did, f, "sol_reference")))
    rows.append(mk("release", "Release / acceptance terms", lt["release"], None, "review" if lt["release"] else "info",
                   "Shown for human review. The app does not interpret the terms or their enforceability." if lt["release"] else "No release terms found in the letter",
                   ref_for(did, f, "release_terms")))
    from app.services import settlement as stl  # local: settlement imports the rule modules

    calc = stl.latest(db, claim.id)
    if calc and lt["net"] is not None and calc.result.get("net"):
        app = Decimal(calc.result["net"])
        rows.append(compare("calc", "Net settlement vs approved calculation", lt["net"], app, ref_for(did, f, "net_payable"),
                            "Equals the app's settlement calculation", lambda d: f"The letter's net is {usd(abs(d))} {'above' if d > 0 else 'below'} the app's calculation of {usd(app)}", link="settlement"))
    return rows


def letter_view(db: Session, claim: Claim, vs: list[dict]) -> dict | None:
    ls = letters(db, claim)
    if not ls:
        return None
    lt, latest = ls[-1], (vs[-1] if vs else None)
    rows = letter_rows(db, claim, lt, latest)
    did = lt["document"].id
    for r in rows:
        r["finding_id"] = finding_id(claim.id, f"SET.letter.{r['key']}", did) if r["status"] in ("flag", "review") and r["key"] != "release" else None
    net_row = next((r for r in rows if r["key"] == "net"), None)
    return {"document_id": did, "filename": lt["document"].filename, "number": lt["number"], "date": lt["date"].isoformat() if lt["date"] else None,
            "payee": lt["payee"], "gross": est.money(lt["gross"]), "net": est.money(lt["net"]), "deductible": est.money(lt["deductible"]),
            "prior": est.money(lt["prior"]), "release_terms": lt["release"], "sol_reference": lt["sol_ref"], "versions": len(ls),
            "difference_vs_sol": net_row["difference"] if net_row else None, "sol_label": latest["label"] if latest else None,
            "rows": rows, "refs": ref_for(did, lt["fields"], "net_payable", "gross_amount"),
            "payment_state": "Offer / letter received. A payment request and a confirmed payment are separate states (PRD v2.1 §14.1)."}


# ---------------------------------------------------------------- the view and the rule run
def build(db: Session, claim: Claim) -> dict:
    vs = versions(db, claim)
    evs = est.versions(db, claim)
    eb = {"current": evs[-1], "versions": evs} if evs else None
    est_labels: dict[str, str] = {}
    if eb:
        for v in vs:
            for ev in eb["versions"]:
                rcv = est.hval(ev, "rcv")
                if v["basis"] is not None and rcv is not None and abs(v["basis"] - rcv) <= TOL:
                    est_labels[v["document"].id] = ev["label"]
    latest = vs[-1] if vs else None
    rows, info = [], {"estimate": None, "participation": None}
    if latest:
        rows, info = bridge(db, claim, latest, eb)
        for r in rows:
            r["finding_id"] = finding_id(claim.id, f"SOL.{r['key']}", latest["document"].id) if r["status"] in ("flag", "review") else None
    counts = {k: sum(r["status"] == k for r in rows) for k in ("pass", "flag", "review", "unable")}
    return {"has_sol": bool(vs), "latest": version_view(latest, est_labels) if latest else None,
            "versions": [version_view(v, est_labels) for v in reversed(vs)], "ambiguity": ambiguity(vs), "bridge": rows, "counts": counts,
            "estimate": info["estimate"], "participation": info["participation"], "letter": letter_view(db, claim, vs)}


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    b = build(db, claim)
    if not b["has_sol"] and not b["letter"]:
        sink.check("sol", "SOL.latest", "Latest Statement of Loss identified", "na", reason="No Statement of Loss received yet")
        return
    if b["has_sol"]:
        lat = b["latest"]
        sink.check("sol", "SOL.latest", "Latest Statement of Loss identified", "review" if b["ambiguity"] else "pass", value=lat["label"],
                   reason=b["ambiguity"] or (f"{len(b['versions']) - 1} earlier version(s) superseded" if len(b["versions"]) > 1 else None), refs=lat["refs"])
        pct = (b["participation"] or {}).get("pct")
        if pct is not None:
            sink.check("sol", "SOL.participation", "Participation shown as printed (no allocation check, PRD v2.1 §13.3)", "na", value=f"{pct}%")
    for stage, code, rows, doc in ([("sol", "SOL", b["bridge"], (b["latest"] or {}).get("document_id"))] +
                                   ([("settlement", "SET.letter", b["letter"]["rows"], b["letter"]["document_id"])] if b["letter"] else [])):
        for r in rows:
            cid = f"{code}.{r['key']}"
            if r["status"] in ("flag", "review") and r["key"] != "release":
                diff = Decimal(r["difference"]) if r["difference"] else None
                sink.add(stage, cid, f"{r['label']}: {r['reason'].split('. ')[0]}"[:200],
                         severity=r["severity"] if r["status"] == "flag" else "low", category="sol" if stage == "sol" else "letter", key=doc,
                         amount=abs(diff) if diff else None, detail=r["reason"], refs=r["refs"],
                         data={"outcome": r["status"], "submitted": r["sol"], "reference": r["app"], "difference": r["difference"]})
            else:
                sink.check(stage, cid, r["label"], OUTCOME[r["status"]], value=r["sol"], reference=r["app"], reason=r["reason"], refs=r["refs"])
