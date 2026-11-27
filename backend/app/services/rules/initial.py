"""Initial claim review rules (PRD 5.4): FNOL validations, document completeness, duplicates, photo signals."""
from __future__ import annotations

import re
from datetime import date, timedelta
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Claim, Decision, Document, Job
from app.services import facts
from app.services.docs import pages_of
from app.vision import fnol as vfnol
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


# ---------------------------------------------------------------- likely FNOL (vision/fnol.py)
# A first notice found inside a document of these types is proposed for the whole document; inside a policy, estimate,
# invoice or report it is not (typing the whole file FNOL would lose what it is).
WHOLE_DOC_TYPES = {None, "correspondence", "other"}
NOT_FNOL = "not_fnol"  # Decision.decision when a person turned a proposal down (subject "fnol_candidate:<doc id>")
_CANDIDATES: dict[str, tuple[tuple, dict | None]] = {}  # claim -> (its documents' state, proposal): rules run often


def _text_of(db: Session, d: Document) -> SimpleNamespace:
    """The document's pages as the FNOL scorer reads them (line ids and text only)."""
    return SimpleNamespace(pages=[SimpleNamespace(number=p.number, lines=[SimpleNamespace(id=l.get("id"), text=l.get("text") or "")
                                                                          for l in (p.lines or [])])
                                  for p in pages_of(db, d)])


def turned_down(db: Session, claim_id: str) -> set[str]:
    return {x.subject.split(":", 1)[1] for x in db.scalars(select(Decision).where(
        Decision.claim_id == claim_id, Decision.stage_key == "initial_review", Decision.decision == NOT_FNOL,
        Decision.superseded.is_(False), Decision.subject.like("fnol_candidate:%")))}


def fnol_candidate(db: Session, claim: Claim) -> dict | None:
    """The document whose pages read most like a first notice of loss (a rules result, never a model's), for a person
    to confirm on Initial Review: when no active document of the claim is typed FNOL, or when the model typed documents
    FNOL and none of them reads like one (`instead_of` names them; on the CLM-90009 replay, 19 Nov 2026, the model's
    pick hid the rules' pick). None when nothing scores LIKELY, when a person typed a document FNOL, or when a person
    turned every candidate down."""
    alls = list(db.scalars(select(Document).where(Document.claim_id == claim.id).order_by(Document.uploaded_at)))
    typed = [d for d in alls if d.active and d.effective_type == "fnol"]
    if any(d.doc_type_corrected == "fnol" for d in typed):
        return None
    docs = [d for d in alls if d.active and d.kind != "image" and d.effective_type not in ("photo", "sov", "fnol")]
    no = turned_down(db, claim.id)
    state = tuple((d.id, d.status, d.effective_type, d.page_count) for d in typed + docs) + tuple(sorted(no))
    hit = _CANDIDATES.get(claim.id)
    if hit and hit[0] == state:
        return hit[1]
    best = None
    if not any(vfnol.candidates(_text_of(db, d), email=d.kind == "email") for d in typed):
        for order, d in enumerate(docs):
            if d.id in no:
                continue
            first = d.page_from or 1
            for a, b, s in vfnol.candidates(_text_of(db, d), email=d.kind == "email"):
                inside = a != first
                if inside and d.effective_type not in WHOLE_DOC_TYPES:
                    continue
                rank = (round(s.score, 2), not inside, s.opens, -order)
                if best is None or rank > best[0]:
                    best = (rank, d, a, b, s)
    out = None
    if best:
        _, d, a, b, s = best
        by_page: dict[int, list[str]] = {}
        for lid in s.lines:
            m = re.match(r"p(\d+):", str(lid or ""))
            if m:
                by_page.setdefault(int(m.group(1)), []).append(lid)
        refs = [{"document_id": d.id, "page": n, "lines": ids} for n, ids in sorted(by_page.items()) if a <= n <= b] \
            or [{"document_id": d.id, "page": a}]
        out = {"document_id": d.id, "filename": d.filename, "doc_type": d.effective_type, "pages": [a, b],
               "score": round(s.score, 2), "level": s.level, "title": s.title, "fields": s.fields, "reporting": s.reporting,
               "reason": s.reason(), "version": vfnol.VERSION, "refs": refs,
               "instead_of": [{"document_id": x.id, "filename": x.filename} for x in typed]}
    _CANDIDATES[claim.id] = (state, out)
    return out


def _pages_text(p: list[int]) -> str:
    return f"page {p[0]}" if p[0] == p[1] else f"pages {p[0]}–{p[1]}"


def validations(db: Session, claim: Claim) -> list[dict]:
    fn, pol = facts.fields(db, claim.id, "fnol"), facts.fields(db, claim.id, "policy")
    V = lambda d, k: (d.get(k) or {}).get("value")  # noqa: E731
    out: list[dict] = []

    def add(code, title, outcome, *, blocking=False, detail="", refs=None, compare=None, candidate=None):
        out.append({"code": code, "title": title, "outcome": outcome, "blocking": blocking and outcome == "fail",
                    "detail": detail, "refs": refs or [], "compare": compare or [], "candidate": candidate})

    if not fn:
        reading = [d for d in facts.docs_of(db, claim.id, "fnol")]
        cand = None if reading else fnol_candidate(db, claim)
        if reading:
            detail = "The FNOL document is still being read."
        elif cand:
            detail = (f"No document is typed FNOL. Likely FNOL: {cand['filename']}, {_pages_text(cand['pages'])}, because "
                      f"of {cand['reason']}. A person confirms it on Initial Review.")
        else:
            detail = "No processed FNOL document yet."
        add("fnol_received", "FNOL received and extracted", "fail", blocking=True, detail=detail,
            refs=cand["refs"] if cand else None, candidate=cand)
        return out
    cand = fnol_candidate(db, claim)  # the model's FNOL does not read like one, and another document does
    if cand:
        add("fnol_reads_like", "FNOL on file reads like a first notice", "warning", refs=cand["refs"], candidate=cand,
            detail=(f"The AI typed {', '.join(x['filename'] for x in cand['instead_of'])} as the FNOL, but its pages do not "
                    f"read like a first notice of loss. Likely FNOL: {cand['filename']}, {_pages_text(cand['pages'])}, "
                    f"because of {cand['reason']}. A person confirms which is the FNOL on Initial Review."))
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
        detail="All FNOL fields verified against the source." if not low else
        f"Review: {', '.join(k.replace('_', ' ') for k in low)}.")
    return out


def duplicate_candidates(db: Session, claim: Claim, pn, dl, addr) -> list[dict]:
    res = []
    for c in db.scalars(select(Claim).where(Claim.id != claim.id, Claim.removed_at.is_(None))):  # a removed claim is no match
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
        mine = [d for d in docs if d.effective_type == dt and d.active]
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
            data = {"outcome": v["outcome"], "compare": v["compare"]}
            if v.get("candidate"):  # ICR.fnol_received points at the likely FNOL
                data["candidate"] = {k: x for k, x in v["candidate"].items() if k != "refs"}
            sink.add("initial_review", f"ICR.{v['code']}", v["title"], severity="blocker" if v["blocking"] else sev[v["outcome"]],
                     category="validation", detail=v["detail"], refs=v["refs"], data=data)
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
