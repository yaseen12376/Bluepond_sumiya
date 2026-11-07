"""Initial claim review rules (PRD 5.4): FNOL validations, document completeness, duplicates, photo signals."""
from __future__ import annotations

import re
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, Document, Job
from app.services import facts
from app.vision import grounding as g

LOSS_TYPES = {"water", "fire", "wind", "hail", "theft", "other"}
CAUSE_WORDS = {"water": r"pipe|leak|water|flood|burst|plumb|sprinkler|overflow|drain|seep",
               "fire": r"fire|smoke|burn|flame|electrical", "wind": r"wind|storm|tornado|hurricane|gust",
               "hail": r"hail", "theft": r"theft|burglar|stolen|break-?in|vandal"}
REQUIRED = [  # (doc_type, label, needed by stage, requested from)
    ("fnol", "FNOL / loss notice", "initial_review", "Insured"),
    ("policy", "Policy & declarations", "coverage", "Underwriting"),
    ("adjuster_report", "Adjuster report", "adjuster", "Field adjuster"),
    ("photo", "Damage photographs", "adjuster", "Field adjuster"),
    ("estimate", "Repair estimate", "estimate", "Contractor"),
    ("invoice", "Invoices", "financials", "Contractor / vendors"),
]
PN_RE = re.compile(r"^[A-Z]{2,4}-?\d{5,10}$")
# Titles for photo review signals (app.vision.imagecheck). Neutral wording: each is a prompt for a person to look, and
# one photo can carry several, so the title names the signal.
SIGNAL_TITLE = {"captured_before_loss": "Photo dated before the loss", "edited": "Editing software in photo metadata",
                "gps_far": "Photo located away from the property", "near_duplicate": "Near-duplicate photo"}


def _refs(*fs) -> list:
    return [r for f in fs if f for r in (f.get("refs") or [])]


def validations(db: Session, claim: Claim) -> list[dict]:
    fn, pol = facts.fields(db, claim.id, "fnol"), facts.fields(db, claim.id, "policy")
    V = lambda d, k: (d.get(k) or {}).get("value")  # noqa: E731
    out: list[dict] = []

    def add(code, title, outcome, *, blocking=False, detail="", refs=None, compare=None):
        out.append({"code": code, "title": title, "outcome": outcome, "blocking": blocking and outcome == "fail",
                    "detail": detail, "refs": refs or [], "compare": compare or []})

    if not fn:
        add("fnol_received", "FNOL received and extracted", "fail", blocking=True, detail="No processed FNOL document yet.")
        return out
    pn = V(fn, "policy_number")
    if not pn:
        add("policy_number_format", "Policy number format", "fail", blocking=True, detail="Policy number not found on the FNOL.")
    else:
        ok = bool(PN_RE.match(str(pn).strip().upper()))
        add("policy_number_format", "Policy number format", "pass" if ok else "warning", refs=_refs(fn.get("policy_number")),
            detail=f"{pn} {'matches' if ok else 'does not match'} the expected pattern (e.g. PN-456721).")
    dl, dr = g.parse_date(V(fn, "date_of_loss")), g.parse_date(V(fn, "date_reported"))
    if not dl:
        add("loss_date_present", "Loss date present", "fail", blocking=True, detail="Date of loss is missing or unreadable.")
    else:
        add("loss_date_present", "Loss date present", "pass", refs=_refs(fn.get("date_of_loss")), detail=dl.isoformat())
        if dr and dr < dl:
            add("date_sequence", "Date sequence (loss <= reported <= today)", "fail", refs=_refs(fn.get("date_of_loss"), fn.get("date_reported")),
                detail=f"Reported {dr.isoformat()} is before the loss date {dl.isoformat()}.")
        elif dl > date.today() or (dr and dr > date.today()):
            add("date_sequence", "Date sequence (loss <= reported <= today)", "fail", detail="A date is in the future.")
        else:
            lag = (dr - dl).days if dr else None
            add("date_sequence", "Date sequence (loss <= reported <= today)", "pass" if lag is None or lag <= 30 else "warning",
                refs=_refs(fn.get("date_of_loss"), fn.get("date_reported")),
                detail=f"Loss {dl.isoformat()}, reported {dr.isoformat() if dr else 'n/a'}" + (f" ({lag} day lag)" if lag is not None else ""))
    if not pol:
        add("insured_policy_match", "Insured / policy match", "not_applicable", detail="Policy document not received yet.")
        add("loss_in_term", "Loss date within policy term", "not_applicable", detail="Policy document not received yet.")
    else:
        cmp, bad = [], []
        for label, a_key, b_key, kind in (("Policy number", "policy_number", "policy_number", "id"),
                                          ("Insured", "insured_name", "named_insured", "text")):
            a, b = V(fn, a_key), V(pol, b_key)
            same = g.same_value(a, b, kind)
            cmp.append({"label": label, "fnol": a, "policy": b, "match": same})
            if not same:
                bad.append(label)
        add("insured_policy_match", "Insured / policy match", "pass" if not bad else "fail", compare=cmp,
            refs=_refs(fn.get("policy_number"), fn.get("insured_name"), pol.get("policy_number"), pol.get("named_insured")),
            detail="FNOL and policy agree." if not bad else f"Mismatch: {', '.join(bad)}. Neither value is overwritten.")
        ps, pe = g.parse_date(V(pol, "period_start")), g.parse_date(V(pol, "period_end"))
        if dl and ps and pe:
            inside = ps <= dl <= pe
            add("loss_in_term", "Loss date within policy term", "pass" if inside else "warning",
                refs=_refs(fn.get("date_of_loss"), pol.get("period_start"), pol.get("period_end")),
                detail=f"Loss {dl.isoformat()}; term {ps.isoformat()} to {pe.isoformat()}."
                + ("" if inside else " Raised as a coverage-review issue; no coverage decision is made here."))
        else:
            add("loss_in_term", "Loss date within policy term", "not_applicable", detail="Policy period or loss date not available.")
    lt, cause = (V(fn, "loss_type") or "").strip().lower(), V(fn, "cause_of_loss") or ""
    if lt not in LOSS_TYPES:
        add("loss_type", "Loss type valid and consistent", "warning", detail=f"Loss type '{lt or 'missing'}' is not a configured type.")
    else:
        pat = CAUSE_WORDS.get(lt)
        consistent = not pat or not cause or re.search(pat, cause, re.I)
        add("loss_type", "Loss type valid and consistent", "pass" if consistent else "warning",
            refs=_refs(fn.get("loss_type"), fn.get("cause_of_loss")),
            detail=f"{lt.title()} loss; cause '{cause}'" + ("" if consistent else " does not read like a " + lt + " loss."))
    addr = V(fn, "property_address")
    if not addr:
        add("property_address", "Property address", "warning", detail="Property address not found on the FNOL.")
    else:
        zip_ok = bool(re.search(r"\b\d{5}(-\d{4})?\b", addr))
        same = not claim.property_address or g.same_value(addr, claim.property_address, "text")
        add("property_address", "Property address", "pass" if zip_ok and same else "warning", refs=_refs(fn.get("property_address")),
            compare=[{"label": "Address", "fnol": addr, "claim": claim.property_address, "match": same}] if claim.property_address else [],
            detail=addr + ("" if zip_ok else " (no ZIP code)") + ("" if same else " - differs from the claim record."))
    dups = duplicate_candidates(db, claim, pn, dl, addr)
    add("duplicate_claim", "Possible duplicate claim", "pass" if not dups else "warning",
        detail="No other claim matches policy, loss date and address." if not dups else
        "; ".join(f"{d['claim_id']} ({', '.join(d['reasons'])})" for d in dups), compare=dups)
    low = [k for k, f in fn.items() if f["needs_review"]]
    add("extraction_confidence", "Extraction confidence", "pass" if not low else "warning",
        detail="All FNOL fields verified against the source." if not low else f"Review: {', '.join(low)}.")
    return out


def duplicate_candidates(db: Session, claim: Claim, pn, dl, addr) -> list[dict]:
    res = []
    for c in db.scalars(select(Claim).where(Claim.id != claim.id)):
        reasons = []
        if pn and c.policy_number and g.same_value(pn, c.policy_number, "id"):
            reasons.append("same policy")
        if dl and c.loss_date and abs((c.loss_date - dl).days) <= 7:
            reasons.append("loss date within 7 days")
        if addr and c.property_address and g.same_value(addr, c.property_address, "text"):
            reasons.append("same address")
        if len(reasons) >= 2:
            res.append({"claim_id": c.id, "insured": c.insured_name, "loss_date": c.loss_date and c.loss_date.isoformat(),
                        "status": c.status, "reasons": reasons})
    return res


def completeness(db: Session, claim: Claim) -> list[dict]:
    docs = db.scalars(select(Document).where(Document.claim_id == claim.id)).all()
    active = {j.document_id for j in db.scalars(select(Job).where(Job.claim_id == claim.id, Job.status.in_(("queued", "running"))))}
    out = []
    for dt, label, stage, who in REQUIRED:
        mine = [d for d in docs if d.effective_type == dt and d.status not in ("duplicate", "failed")]
        unclassified = [d for d in docs if d.effective_type is None and d.id in active]
        if mine:
            status = "processing" if any(d.id in active for d in mine) else "received"
        elif unclassified:
            status = "processing"
        else:
            status = "missing" if stage in ("initial_review", "coverage") else "pending"
        out.append({"doc_type": dt, "label": label, "stage": stage, "requested_from": who, "status": status,
                    "documents": [{"id": d.id, "filename": d.filename} for d in mine]})
    return out


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    sev = {"fail": "high", "warning": "medium"}
    for v in validations(db, claim):
        if v["outcome"] in ("fail", "warning"):
            sink.add("initial_review", f"ICR.{v['code']}", v["title"], severity="blocker" if v["blocking"] else sev[v["outcome"]],
                     category="validation", detail=v["detail"], refs=v["refs"], data={"outcome": v["outcome"], "compare": v["compare"]})
            if v["code"] == "loss_in_term":
                sink.add("coverage", "COV.loss_outside_term", "Loss date outside policy term", severity="high",
                         category="coverage", detail=v["detail"], refs=v["refs"])
    for c in completeness(db, claim):
        if c["status"] == "missing":
            sink.add(c["stage"], f"DOC.missing.{c['doc_type']}", f"Missing document: {c['label']}", severity="high",
                     category="completeness", detail=f"Request from {c['requested_from']}.", key=c["doc_type"])
    for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image")):
        for s in (d.meta or {}).get("signals", []):
            if s["severity"] == "review":
                sink.add("adjuster", f"PHOTO.{s['code']}", f"{SIGNAL_TITLE.get(s['code'], 'Photo review signal')}: {d.filename}",
                         severity="medium",
                         category="authenticity", detail=s["message"] + " This is a prompt for review, not a finding of misconduct.",
                         refs=[{"document_id": d.id, "page": 1}], key=d.id)


def _days(a: date, b: date) -> int:
    return abs((a - b) / timedelta(days=1))
