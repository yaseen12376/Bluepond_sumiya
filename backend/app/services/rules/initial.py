"""Initial claim review rules (PRD 5.4; PRD v2.1 §8): FNOL validations, document completeness, duplicates, photo signals,
and the §8.2 policy / SOV / endorsement checks with the §8.5 disposition."""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import now
from app.models import AIOutput, Claim, Decision, Document, Job
from app.services import audit, facts
from app.services.docs import pages_of
from app.vision import fnol as vfnol
from app.vision import grounding as g

LOSS_TYPES = {"water", "fire", "wind", "hail", "theft", "other"}
CAUSE_WORDS = {"water": r"pipe|leak|water|flood|burst|plumb|sprinkler|overflow|drain|seep",
               "fire": r"fire|smoke|burn|flame|electrical", "wind": r"wind|storm|tornado|hurricane|gust",
               "hail": r"hail", "theft": r"theft|burglar|stolen|break-?in|vandal"}
REQUIRED = [  # (doc_type, label, needed by stage, requested from)
    ("fnol", "FNOL / loss notice", "initial_review", "Insured"),
    ("policy", "Policy & declarations", "initial_review", "Underwriting"),
    ("adjuster_report", "Adjuster report", "adjuster", "Field adjuster"),
    ("photo", "Damage photographs", "adjuster", "Field adjuster"),
    ("estimate", "Repair estimate", "estimate", "Contractor"),
    ("invoice", "Invoices", "supporting", "Contractor / vendors"),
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
        td = box_turned_down(fn.get("property_address"))  # form-v1: say why, and show where the turned-down answer is printed
        add("property_address", "Property address", "warning", refs=[r for t in td for r in t["refs"]],
            detail="Property address not found on the FNOL." + "".join(f" {not_taken_text(t)}" for t in td[:2]))
    else:
        zip_ok = bool(re.search(r"\b\d{5}(-\d{4})?\b", addr))
        # ctx-compare-v1: the claim record is compared role by role in ICR.record[loss_location], not here as text
        same = settings.ctx_compare or not claim.property_address or g.same_value(addr, claim.property_address, "text")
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
            status = "missing" if stage == "initial_review" else "pending"
        out.append({"doc_type": dt, "label": label, "stage": stage, "requested_from": who, "status": status,
                    "documents": [{"id": d.id, "filename": d.filename} for d in mine]})
    return out


SUPERSEDED = {"insured_policy_match", "loss_in_term"}


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    sev = {"fail": "high", "warning": "medium"}
    res = evaluate(db, claim)
    if res["has_facts"]:
        apply(db, claim, res, sink)
    for v in validations(db, claim):
        if v["code"] in SUPERSEDED:  # the PRD v2.1 §8.2 checks above replace the v1 insured / term comparisons
            continue
        if v["outcome"] in ("fail", "warning"):
            data = {"outcome": v["outcome"], "compare": v["compare"]}
            if v.get("candidate"):  # ICR.fnol_received points at the likely FNOL
                data["candidate"] = {k: x for k, x in v["candidate"].items() if k != "refs"}
            sink.add("initial_review", f"ICR.{v['code']}", v["title"], severity="blocker" if v["blocking"] else sev[v["outcome"]],
                     category="validation", detail=v["detail"], refs=v["refs"], data=data)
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


# ================================================================ PRD v2.1 §8 Initial Claim Review checks
# One consolidated module: FNOL against the policy, the SOV and the endorsements effective on the date of loss. Every
# check writes a ledger row (pass included); a flag or review also becomes a finding with its source refs. Rules propose,
# a person confirms the disposition (api/review.py POST /claims/{id}/disposition).
ICR_RULE_VERSION = "ICR-v2.2"  # v2.2 (5 Dec 2026): the loss location says where it came from (loss_location())
CONFIG_VERSION = "icr-config-2026-11-29"  # bump when a constant below changes (stamped on every check and finding)
TERM_START_INCLUSIVE = True  # a loss on the inception date is inside the term
TERM_END_INCLUSIVE = True  # a loss on the expiry date is inside the term (the insurer may configure exclusive)
NEAR_INCEPTION_DAYS = 30  # DOL within this many days after inception: timing review callout (never a flag)
NEAR_EXPIRY_DAYS = 30  # DOL within this many days before expiry: timing review callout (never a flag)
TIMEZONE_ASSUMPTION = ("Dates are compared as the calendar dates printed on the documents, in the policy's local time zone; "
                       "no time-of-day or UTC conversion is applied.")
NAME_SIMILAR = 0.88  # name similarity (difflib ratio of the cores) that still reads as the same entity: a review, not a flag
PARTICIPATION_RANGE = (Decimal("0"), Decimal("100"))
STAGE = "initial_review"

ENTITY_WORDS = {"llc", "inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "lp", "llp", "pllc", "pc",
                "plc", "the", "trust", "properties"}
_ALIAS_SPLIT = re.compile(r"\s*(?:\bd\.?\s*/?\s*b\.?\s*/?\s*a\b\.?|\bdoing business as\b|\ba\.?\s*/?\s*k\.?\s*/?\s*a\b\.?|"
                          r"\bf\.?\s*/?\s*k\.?\s*/?\s*a\b\.?|\bformerly known as\b|\btrading as\b|\bt/a\b|\bc/o\b|;)\s*", re.I)
UNIT_WORDS = {"unit", "suite", "ste", "apt", "apartment", "bldg", "building", "floor", "fl", "room", "rm", "space", "spc"}
STREET_ABBR = {"st": "street", "str": "street", "ave": "avenue", "av": "avenue", "rd": "road", "blvd": "boulevard", "dr": "drive",
               "ln": "lane", "ct": "court", "pl": "place", "pkwy": "parkway", "hwy": "highway", "cir": "circle", "ter": "terrace",
               "n": "north", "s": "south", "e": "east", "w": "west"}
STREET_SUFFIX = {"street", "avenue", "road", "boulevard", "drive", "lane", "court", "place", "parkway", "highway", "circle", "terrace",
                 "way", "trail", "plaza", "square", "pike", "row", "loop"}
PERIL_FIELDS = {"water": "deductible_water", "wind": "deductible_wind_hail", "hail": "deductible_wind_hail"}
PERIL_WORDS = {"water": r"water|plumb|pipe|discharge|leak|burst", "wind": r"wind|storm|hurricane|tornado", "hail": r"hail",
               "fire": r"\bfire|smoke", "theft": r"theft|burglar|vandal"}
EXTENSION_WORDS = r"extend|extension|policy period|expiration date|expiry date|renew"


def _fv(d: dict, k: str):
    return (d.get(k) or {}).get("value")


# ---------------------------------------------------------------- where the loss location comes from (ICR-v2.2)
def box_turned_down(f: dict | None) -> list[dict]:
    """form-v1: the FNOL answers the box check did not take for a field left "not found" (a value printed in another
    field's box, such as the insured's mailing address given as the loss location): [{value, box, refs}], each ref
    with its document id. Empty when the field has a value (read, or corrected by a person). Outputs saved before
    `check.rejected` was stored give the model's own text (raw_value) and the box named in the note."""
    if not f or f.get("value") not in (None, ""):
        return []
    chk = f.get("check") or {}
    doc = f.get("document_id")
    out = [{"value": str(r["value"]), "box": r.get("box"),
            "refs": [{**x, "document_id": x.get("document_id") or doc} for x in r.get("refs") or []]}
           for r in chk.get("rejected") or [] if r.get("value")]
    note = str(chk.get("note") or "")
    if not out and note.startswith("Not taken") and f.get("raw_value"):
        m = re.search(r"«([^»]+)»", note)
        out = [{"value": str(f["raw_value"]), "box": m.group(1) if m else None, "refs": []}]
    return out


def not_taken_text(t: dict) -> str:
    where = f"in the «{t['box']}» box" if t.get("box") else "in a box for something else"
    return f"The FNOL's answer “{t['value']}” was not taken: it is printed {where}, not where the loss location is printed."


def same_address(a: str | None, b: str | None) -> bool:
    """One address printed twice: same number, street and unit (a unit or ZIP missing on one side still agrees), or the
    same text."""
    if not a or not b:
        return False
    return loc_match(addr_key(a), addr_key(b)) in ("full", "unit_unspecified") or g.same_value(a, b, "text")


def claim_address_refs(db: Session, claim: Claim) -> list[dict]:
    """Where intake read the claim record's address (prefill-v1), when the person kept it as read and nobody changed it
    since: that reading's source refs. Empty for an address a person typed or changed."""
    o = db.scalars(select(AIOutput).where(AIOutput.claim_id == claim.id, AIOutput.output_type == "intake_prefill",
                                          AIOutput.key == "property_address").order_by(AIOutput.created_at.desc())).first()
    c = (o.content or {}) if o is not None else {}
    kept = " ".join(str(c.get("final_value") or "").lower().split()) == " ".join((claim.property_address or "").lower().split())
    return facts.refs_of(o) if o is not None and c.get("outcome") == "accepted" and kept else []


def loss_location(db: Session, claim: Claim, fn: dict) -> dict:
    """The loss location the §8.2 checks match, and where it came from (ICR-v2.2, 5 Dec 2026):
    - "fnol": the FNOL's loss location (as read, or as a person corrected it);
    - "claim": the FNOL gives none, so the claim record's address is used, and the screen says so. Its refs are where
      intake read it when the person kept it as read; none when it was typed;
    - "not_taken": the FNOL gives none because the box check turned its answer down (form-v1), and the claim record
      holds that same address (it was filled in from the same wrong box): it is not used, a person confirms;
    - None: neither has one.
    Returns {"value", "from", "note", "refs", "turned_down"}."""
    f = fn.get("property_address")
    v, td = _fv(fn, "property_address"), box_turned_down(f)
    if v:
        return {"value": v, "from": "fnol", "note": None, "refs": list((f or {}).get("refs") or []), "turned_down": td}
    ca = (claim.property_address or "").strip()
    if not ca:
        return {"value": None, "from": None, "note": None, "refs": [], "turned_down": td}
    hit = next((t for t in td if same_address(t["value"], ca)), None)
    if hit is not None:
        where = f"«{hit['box']}» box" if hit.get("box") else "box for something else"
        return {"value": None, "from": "not_taken", "refs": hit["refs"], "turned_down": td,
                "note": f"The claim record's address ({ca}) is the one the FNOL prints in its {where}, not where the loss "
                        "happened. Confirm the loss location."}
    return {"value": ca, "from": "claim", "note": "From the claim record, not the FNOL", "refs": claim_address_refs(db, claim),
            "turned_down": td}


# ---------------------------------------------------------------- insured name (§8.2)
def _norm_name(s: str) -> str:
    t = str(s or "").lower().replace("&", " and ")
    t = re.sub(r"[.'’]", "", t)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def _core(s: str) -> str:
    return " ".join(w for w in _norm_name(s).split() if w not in ENTITY_WORDS)


def name_parts(name: str | None) -> list[str]:
    """A named insured as its legal name plus any d/b/a, a/k/a, c/o or listed names."""
    return [p.strip(" ,") for p in _ALIAS_SPLIT.split(name or "") if p and p.strip(" ,")]


def compare_names(a: str | None, b: str | None) -> dict:
    """FNOL insured against the policy's named insured. exact = same names after punctuation/entity-suffix normalisation;
    dba / entity / alias / similar = a plausible but unverified relationship (Review); none = a material mismatch (Flag)."""
    ap, bp = name_parts(a), name_parts(b)
    an, bn, ac, bc = [_norm_name(x) for x in ap], [_norm_name(x) for x in bp], [_core(x) for x in ap], [_core(x) for x in bp]
    if not an or not bn:
        return {"kind": "unknown"}
    if an == bn:
        return {"kind": "exact"}
    if ac[0] == bc[0]:
        return {"kind": "dba" if an[0] == bn[0] else "entity"}
    if set(ac) & set(bc):
        return {"kind": "alias"}
    best = max(SequenceMatcher(None, x, y).ratio() for x in ac for y in bc)
    inside = any(len(x.split()) >= 2 and len(y.split()) >= 2 and (set(x.split()) <= set(y.split()) or set(y.split()) <= set(x.split()))
                 for x in ac for y in bc)
    if best >= NAME_SIMILAR or inside:
        return {"kind": "similar"}
    return {"kind": "none"}


NAME_WHY = {
    "dba": "Same legal name; one document also lists a d/b/a or alias the other does not.",
    "entity": "Same name but the entity type differs (for example LLC and Inc).",
    "alias": "A listed alias, d/b/a or related name matches; the relationship is plausible but not verified.",
    "similar": "The names are close but not the same; they may be the same entity written differently.",
}


# ---------------------------------------------------------------- addresses (§8.2 SOV location match)
def addr_key(s: str | None) -> dict:
    t = re.sub(r"[.,]", " ", str(s or "").lower().replace("#", " unit "))
    toks = re.sub(r"[^a-z0-9\- ]", " ", t).split()
    unit = None
    for i, w in enumerate(toks):
        if w in UNIT_WORDS and i + 1 < len(toks):
            unit = toks[i + 1]
            del toks[i:i + 2]
            break
    zp = next((w[:5] for w in toks if re.fullmatch(r"\d{5}(-\d{4})?", w)), None)
    number = toks[0] if toks and re.match(r"\d", toks[0]) else None
    street: list[str] = []
    for w in (toks[1:] if number else toks):
        w = STREET_ABBR.get(w, w)
        street.append(w)
        if w in STREET_SUFFIX:
            break
    else:
        street = street[:2]
    return {"number": number, "street": street, "unit": unit, "zip": zp}


MATCH_RANK = {"full": 3, "unit_unspecified": 2, "unit_mismatch": 1, "none": 0}


def loc_match(a: dict, b: dict) -> str:
    if not a["number"] or a["number"] != b["number"] or not a["street"] or a["street"] != b["street"]:
        return "none"
    if a["zip"] and b["zip"] and a["zip"] != b["zip"]:
        return "none"
    if a["unit"] == b["unit"]:
        return "full"
    return "unit_mismatch" if a["unit"] and b["unit"] else "unit_unspecified"


# ---------------------------------------------------------------- endorsements and SOV facts
def endorsement_list(db: Session, claim_id: str, dol: date | None) -> list[dict]:
    """Each endorsement document with its effective date, change and location (read through services/facts.py)."""
    out = []
    for d in facts.docs_of(db, claim_id, "endorsement"):
        f = facts.doc_fields(db, d)
        summary = _fv(f, "change_summary") or ""
        eff = g.parse_date(_fv(f, "effective_date"))
        kind = ("delete" if re.search(r"delet|remov|terminat|cancel|no longer", summary, re.I) else
                "add" if re.search(r"\badd(?:s|ed|ing|ition|itional)?\b", summary, re.I) else "modify")
        refs = [r for k in ("endorsement_number", "effective_date", "change_summary", "location_address") for r in (f.get(k) or {}).get("refs", [])]
        out.append({"document_id": d.id, "filename": d.filename, "number": _fv(f, "endorsement_number"), "effective": eff,
                    "effective_text": _fv(f, "effective_date"), "summary": summary, "address": _fv(f, "location_address"),
                    "kind": kind, "effective_on_dol": None if not (eff and dol) else eff <= dol, "refs": refs})
    return out


def sov_locations(db: Session, claim_id: str) -> list[dict]:
    out = []
    for r in facts.rows(db, claim_id, "sov", "locations"):
        c = r.get("cells") or {}
        line = ", ".join(x for x in (c.get("address"), c.get("city"), " ".join(y for y in (c.get("state"), c.get("zip")) if y)) if x)
        out.append({"location_no": c.get("location_no"), "building_no": c.get("building_no"), "address": line, "refs": r.get("refs") or [],
                    "output_id": r.get("output_id"), "document_id": r.get("document_id")})
    return out


def peril_class(fn: dict) -> str | None:
    lt = (_fv(fn, "loss_type") or "").strip().lower()
    if lt in PERIL_WORDS:
        return lt
    text = f"{_fv(fn, 'cause_of_loss') or ''} {lt}"
    return next((k for k, pat in PERIL_WORDS.items() if re.search(pat, text, re.I)), None)


def _entries(text: str | None) -> list[str]:
    return [x.strip() for x in re.split(r"[;\n]", text or "") if x.strip()]


def _amount(entry: str) -> str:
    return re.sub(r"^[^$\d]*", "", entry) or entry


def applicable_deductible(pol: dict, peril: str | None) -> dict:
    """The deductible for this peril, with its basis. A peril-specific figure wins, then the all-other-perils entry, then
    the per-occurrence deductible. Never assumed: no figure -> value None."""
    by_peril = _entries(_fv(pol, "deductibles_by_peril"))
    bp_refs = (pol.get("deductibles_by_peril") or {}).get("refs", [])
    spec_field = PERIL_FIELDS.get(peril or "")
    specific = []
    if spec_field and _fv(pol, spec_field):
        specific.append((f"{peril} deductible", _fv(pol, spec_field), (pol.get(spec_field) or {}).get("refs", [])))
    pat = PERIL_WORDS.get(peril or "")
    if pat:
        for e in by_peril:
            if re.search(pat, e, re.I) or (peril in ("wind", "hail") and re.search(r"wind|hail", e, re.I)):
                specific.append((f"{peril} deductible (by peril)", _amount(e), bp_refs))
                break
    general = [("all other perils", _amount(e), bp_refs) for e in by_peril if re.search(r"all other|other perils|\baop\b|all perils", e, re.I)]
    if _fv(pol, "deductible"):
        general.append(("per occurrence", _fv(pol, "deductible"), (pol.get("deductible") or {}).get("refs", [])))
    pick = (specific + general)[:1]
    conflict = []
    if len(specific) >= 2:
        a, b = g.to_decimal(specific[0][1]), g.to_decimal(specific[1][1])
        if a is not None and b is not None and a != b and "%" not in f"{specific[0][1]}{specific[1][1]}":
            conflict = [specific[0][1], specific[1][1]]
    specifics_exist = any(not re.search(r"all other|other perils|\baop\b", e, re.I) for e in by_peril) or any(
        _fv(pol, f) for f in set(PERIL_FIELDS.values()))
    return {"basis": pick[0][0] if pick else None, "value": pick[0][1] if pick else None, "refs": pick[0][2] if pick else [],
            "conflict": conflict, "peril_unknown_with_specifics": (not peril) and specifics_exist}


# ---------------------------------------------------------------- the checks
def evaluate(db: Session, claim: Claim) -> dict:
    """Run the §8.2 checks on the claim's extracted facts. Pure read: returns {checks, header, disposition, ...}; the rules
    pass (run) writes it to the ledger, findings and claim, and the screen's API returns it."""
    from app.services.rules import coverage as cov

    fn, pol = facts.fields(db, claim.id, "fnol"), cov.without_bi(facts.fields(db, claim.id, "policy"))
    have_pol = bool(pol)
    insured = _fv(fn, "insured_name") or claim.insured_name
    cause = _fv(fn, "cause_of_loss") or claim.cause_of_loss
    desc = _fv(fn, "loss_description") or claim.description
    lloc = loss_location(db, claim, fn)  # the FNOL's, else the claim record's (labelled), never a turned-down box
    addr = lloc["value"]
    dol = g.parse_date(_fv(fn, "date_of_loss")) or claim.loss_date
    ps, pe = g.parse_date(_fv(pol, "period_start")), g.parse_date(_fv(pol, "period_end"))
    peril = peril_class(fn) or (claim.loss_type if claim.loss_type in PERIL_WORDS else None)
    ends = endorsement_list(db, claim.id, dol)
    ver = {"rule_version": ICR_RULE_VERSION, "config_version": CONFIG_VERSION}
    checks: list[dict] = []

    def add(code, label, outcome, *, value=None, reference=None, reason=None, refs=None, finding=None, key="", extra=None):
        """finding = (title, severity) when this outcome needs a person; flags are 'high', reviews 'low' (services/rules)."""
        checks.append({"code": code, "key": key, "label": label, "outcome": outcome, "value": value, "reference": reference,
                       "reason": reason, "refs": refs or [], "finding": finding, "extra": {**(extra or {}), **ver}})

    def finding_for(outcome, title):
        return (title, "high" if outcome == "flag" else "low") if outcome in ("flag", "review") else None

    # -- ctx-compare-v1: the claim record against the FNOL, field by field and role by role (rules/record_check.py)
    if settings.ctx_compare:
        from app.services.rules import record_check
        for r in record_check.compare(db, claim, fn):
            where = r["where"] and {k: r["where"][k] for k in ("page", "label", "own")}
            add("ICR.record", f"{r['label']}: claim record vs FNOL", r["outcome"], key=r["key"], value=r["document"],
                reference=r["record"], reason=r["reason"], refs=r["refs"],
                finding=(r["title"], "high" if r["outcome"] == "flag" else "low") if r["outcome"] in ("flag", "review") else None,
                extra={"compare_version": record_check.VERSION, "where": where,
                       "facts": [{"label": "Claim record", "value": r["record"]}, {"label": "FNOL", "value": r["document"]}]
                       + ([{"label": "Record value printed in", "value": f"«{where['label']}» box, p.{where['page']}"}] if where else [])})

    # -- insured name
    pn = _fv(pol, "named_insured")
    nrefs = [r for f in (fn.get("insured_name"), pol.get("named_insured")) if f for r in f.get("refs", [])]
    if not (insured and have_pol and pn):
        add("ICR.insured_name", "Insured name: FNOL vs policy", "missing", value=insured, reference=pn, refs=nrefs,
            reason="The FNOL insured or the policy's named insured has not been read yet.")
    else:
        k = compare_names(insured, pn)["kind"]
        outcome = "pass" if k == "exact" else "flag" if k == "none" else "review"
        reason = ("FNOL and policy name the same insured (punctuation and entity suffixes normalised)." if k == "exact" else
                  "The FNOL insured does not match the policy's named insured or any listed alias: a material mismatch." if k == "none"
                  else NAME_WHY[k] + " Confirm the entity relationship; this is not a hard failure.")
        add("ICR.insured_name", "Insured name: FNOL vs policy", outcome, value=insured, reference=pn, reason=reason, refs=nrefs,
            finding=finding_for(outcome, "Insured name differs between FNOL and policy" if outcome == "flag" else "Insured name matches only through an alias or d/b/a"),
            extra={"kind": k, "facts": [{"label": "FNOL insured", "value": insured}, {"label": "Policy named insured", "value": pn}]})

    # -- date of loss vs policy period (always one explicit row)
    drefs = [r for f in (fn.get("date_of_loss"), pol.get("period_start"), pol.get("period_end")) if f for r in f.get("refs", [])]
    term_ref = f"{ps.isoformat() if ps else '?'} to {pe.isoformat() if pe else '?'}"
    inside = None
    if dol and ps and pe:
        inside = (dol > ps or (TERM_START_INCLUSIVE and dol == ps)) and (dol < pe or (TERM_END_INCLUSIVE and dol == pe))
    if inside is None:
        add("ICR.dol_term", "Date of loss within the policy period", "missing", value=dol and dol.isoformat(), reference=term_ref, refs=drefs,
            reason="The date of loss or the policy period has not been read yet. " + TIMEZONE_ASSUMPTION)
    elif inside:
        add("ICR.dol_term", "Date of loss within the policy period", "pass", value=dol.isoformat(), reference=term_ref, refs=drefs,
            reason=f"Loss {dol.isoformat()} is inside the term {term_ref} (start {'inclusive' if TERM_START_INCLUSIVE else 'exclusive'}, "
                   f"end {'inclusive' if TERM_END_INCLUSIVE else 'exclusive'}). {TIMEZONE_ASSUMPTION}")
    else:
        ext = [e for e in ends if e["effective_on_dol"] is not False and re.search(EXTENSION_WORDS, e["summary"], re.I)]
        out = "review" if ext else "flag"
        why = (f"An endorsement ({', '.join(str(e['number'] or e['filename']) for e in ext)}) may extend the term; confirm whether it covers the loss date."
               if ext else "No endorsement extends the term.")
        add("ICR.dol_term", "Date of loss within the policy period", out, value=dol.isoformat(), reference=term_ref,
            refs=drefs + [r for e in ext for r in e["refs"]],
            reason=f"FNOL date of loss {dol.isoformat()} is outside the policy period {term_ref}. {why} {TIMEZONE_ASSUMPTION}",
            finding=("Date of loss outside the policy period", "high" if out == "flag" else "low"),
            extra={"ineligible_candidate": out == "flag", "facts": [{"label": "FNOL date of loss", "value": dol.isoformat()},
                                                                    {"label": "Policy period", "value": term_ref}]})

    # -- timing windows (review callouts only, never a flag)
    for code, label, days, cap, word in (
            ("ICR.timing_inception", "Near-inception timing", (dol - ps).days if dol and ps else None, NEAR_INCEPTION_DAYS, "after inception"),
            ("ICR.timing_expiry", "Near-expiry timing", (pe - dol).days if dol and pe else None, NEAR_EXPIRY_DAYS, "before expiry")):
        if days is None or not inside:
            add(code, label, "na", reason="Needs an in-term date of loss and policy dates.", refs=drefs)
        elif 0 <= days <= cap:
            add(code, label, "review", value=f"{days} days {word}", reference=f"window {cap} days", refs=drefs,
                reason=f"Date of loss {dol.isoformat()} is {days} day(s) {word} (window {cap} days). A timing alert for review; "
                       "proximity alone does not invalidate coverage.",
                finding=(f"Loss {days} day(s) {word}: timing alert", "low"),
                extra={"facts": [{"label": "Date of loss", "value": dol.isoformat()}, {"label": "Policy period", "value": term_ref}]})
        else:
            add(code, label, "pass", value=f"{days} days {word}", reference=f"window {cap} days", refs=drefs)

    # -- cause of loss vs exclusions, limitations and endorsements effective on the date of loss
    clauses = [c for c in cov.clause_groups(db, claim.id) if not cov.is_bi(cov.clause_text(c))]
    for c in clauses:
        c["type"] = cov.clause_type(c)
    crefs = [r for f in (fn.get("cause_of_loss"), fn.get("loss_type")) if f for r in f.get("refs", [])]
    plabel = "Cause of loss vs policy exclusions and endorsements"
    if not have_pol:
        add("ICR.peril", plabel, "missing", value=cause, refs=crefs, reason="The policy has not been read yet.")
    else:
        pc = cov.peril_check(" ".join(x for x in (cause, desc) if x), clauses, ends)
        if pc["outcome"] == "unable":
            add("ICR.peril", plabel, "unable", value=cause, refs=crefs, reason=pc["reason"],
                finding=("Cause of loss could not be checked against the policy wording", "low"))
        else:
            cl = pc["clause"]
            add("ICR.peril", plabel, pc["outcome"], value=cause, reference=cl and f"{cl['ref']}: {cl['title']}",
                refs=crefs + pc["refs"], reason=pc["reason"],
                finding=finding_for(pc["outcome"], "Reported cause is excluded by the policy" if pc["outcome"] == "flag"
                                    else "Cause of loss touches policy exclusion or limitation wording"),
                extra={"ineligible_candidate": pc["outcome"] == "flag", "clause": cl and {k: cl[k] for k in ("ref", "title", "text", "kind")},
                       "facts": [{"label": "Reported cause", "value": cause}] + ([{"label": f"Clause {cl['ref']}", "value": cl["text"] or cl["title"]}] if cl else [])})

    # -- SOV location match, after endorsement additions / deletions effective on the date of loss
    fk = addr_key(addr)
    sov = sov_locations(db, claim.id)
    srefs = list(lloc["refs"])
    via_claim = lloc["from"] == "claim"
    src = "Claim record address (not on the FNOL)" if via_claim else "FNOL loss location"
    best, best_rank = None, -1
    for s_ in sov:
        m = loc_match(fk, addr_key(s_["address"]))
        if MATCH_RANK[m] > best_rank:
            best, best_rank = (s_, m), MATCH_RANK[m]
    emat = [(e, loc_match(fk, addr_key(e["address"] or e["summary"]))) for e in ends]
    emat = [(e, m) for e, m in emat if m in ("full", "unit_unspecified")]
    adds = [e for e, _ in emat if e["kind"] == "add"]
    dels = [e for e, _ in emat if e["kind"] == "delete" and e["effective_on_dol"] is not False]
    sl = "SOV location match"
    dol_txt = dol.isoformat() if dol else "?"
    if lloc["from"] == "not_taken":
        box = next((t["box"] for t in lloc["turned_down"] if t.get("box")), None)
        add("ICR.sov_location", sl, "review", refs=srefs, reason=lloc["note"],
            finding=("Loss location to confirm: the claim's address is printed in another FNOL box", "low"),
            extra={"facts": [{"label": "Claim record address", "value": claim.property_address},
                             {"label": "Printed on the FNOL in", "value": f"«{box}» box" if box else "a box for something else"}]})
    elif not addr:
        add("ICR.sov_location", sl, "missing", refs=srefs, reason="No loss location was read from the FNOL.")
    elif not sov:
        has_docs = bool(facts.docs_of(db, claim.id, "sov"))
        add("ICR.sov_location", sl, "unable" if has_docs else "missing", value=addr, refs=srefs,
            reason=("The statement of values was read but no location rows could be extracted." if has_docs else
                    "No statement of values is on file, so the loss location cannot be matched to a scheduled location."),
            finding=("Loss location could not be checked against a statement of values", "low"))
    elif best_rank == 3 and not dels:
        s_ = best[0]
        add("ICR.sov_location", sl, "pass", value=addr, reference=s_["address"], refs=srefs + s_["refs"],
            reason=f"Matches the scheduled location {s_['address']}.")
    elif best_rank == 3:
        e = dels[0]
        add("ICR.sov_location", sl, "flag", value=addr, reference=best[0]["address"], refs=srefs + best[0]["refs"] + e["refs"],
            reason=f"The location is on the SOV, but {e['number'] or e['filename']} (effective {e['effective_text'] or 'date not read'}) "
                   "deletes it on or before the loss date.",
            finding=("Loss location deleted by an endorsement before the loss", "high"),
            extra={"ineligible_candidate": True, "before": f"On SOV: {best[0]['address']}", "after": f"Deleted by {e['number'] or e['filename']}"})
    elif adds and any(e["effective_on_dol"] for e in adds):
        e = next(e for e in adds if e["effective_on_dol"])
        add("ICR.sov_location", sl, "pass", value=addr, reference=e["address"], refs=srefs + e["refs"],
            reason=f"Not on the SOV, but added by {e['number'] or e['filename']} effective {e['effective'].isoformat()}, "
                   f"on or before the date of loss {dol_txt}.", extra={"resolved_by": e["number"] or e["filename"]})
    elif adds:
        e = adds[0]
        unknown = e["effective_on_dol"] is None
        out = "review" if unknown else "flag"
        add("ICR.sov_location", sl, out, value=addr, reference=e["address"], refs=srefs + e["refs"],
            reason=(f"The location is added by {e['number'] or e['filename']}, but its effective date could not be read. "
                    "Confirm it is on or before the date of loss." if unknown else
                    f"The location is added by {e['number'] or e['filename']} effective {e['effective'].isoformat()}, after the date of loss "
                    f"{dol_txt}. It was not scheduled on the loss date."),
            finding=finding_for(out, "Loss location added by an endorsement after the loss" if out == "flag"
                                else "Loss location added by an endorsement with no effective date"),
            extra={"ineligible_candidate": out == "flag"})
    elif best_rank in (1, 2):
        s_, m = best
        out = "review" if m == "unit_unspecified" else "flag"
        add("ICR.sov_location", sl, out, value=addr, reference=s_["address"], refs=srefs + s_["refs"],
            reason=("Same building as a scheduled location, but the unit is missing on one side: " if m == "unit_unspecified" else
                    "The building is scheduled but not this unit, and no endorsement adds it: ") + f"{'Claim record' if via_claim else 'FNOL'} {addr}; SOV {s_['address']}.",
            finding=finding_for(out, "Loss unit is not on the SOV" if out == "flag" else "Loss location matches the SOV only to the building"),
            extra={"ineligible_candidate": out == "flag",
                   "facts": [{"label": src, "value": addr}, {"label": "Closest SOV location", "value": s_["address"]}]})
    else:
        incomplete = any(e["address"] is None and e["effective_on_dol"] is not False for e in ends)
        out = "review" if incomplete else "flag"
        add("ICR.sov_location", sl, out, value=addr, reference=f"{len(sov)} scheduled location(s)", refs=srefs,
            reason=("The location is not on the SOV, and an endorsement with no readable address may add it. Check the endorsement history."
                    if incomplete else f"The {'claim record’s address' if via_claim else 'FNOL loss location'} is not on the "
                                       "statement of values and no endorsement adds it."),
            finding=finding_for(out, "Loss location is not on the SOV"),
            extra={"ineligible_candidate": out == "flag", "facts": [{"label": src, "value": addr}] +
                   [{"label": f"SOV location {s_['location_no'] or ''}".strip(), "value": s_["address"]} for s_ in sov[:6]]})
    sc = next(c for c in checks if c["code"] == "ICR.sov_location")
    sc["extra"]["loss_location_from"] = lloc["from"]
    if via_claim and sc["outcome"] == "pass":  # matched on an address no FNOL gave: a person confirms it
        sc["outcome"] = "review"
        sc["reason"] = "The FNOL gives no loss location, so this match uses the claim record's address. Confirm it. " + sc["reason"]
        sc["finding"] = ("Loss location matched with the claim record's address, not the FNOL", "low")

    # -- endorsement changes relevant to this location, peril or date (before / after)
    reported = cov.perils_in(" ".join(x for x in (cause, desc) if x))
    shown = 0
    for e in ends:
        loc = bool(e["address"]) and loc_match(fk, addr_key(e["address"])) in ("full", "unit_unspecified")
        perils = reported & cov.perils_in(e["summary"])
        if not (loc or perils) or (e["effective_on_dol"] is False and not loc):
            continue
        shown += 1
        name = e["number"] or e["filename"]
        eff = e["effective"].isoformat() if e["effective"] else (e["effective_text"] or "date not read")
        if loc:
            before = "Location not on the statement of values" if (e["kind"] == "add" and best_rank < 3) else (
                "Location scheduled" if e["kind"] != "add" else "Location already scheduled")
            after = {"add": "Location added to the schedule", "delete": "Location deleted from the schedule"}.get(e["kind"], "Location terms changed")
        else:
            before, after = "Policy wording as issued", f"{', '.join(cov.PERIL_LABEL.get(p, p) for p in sorted(perils))} terms changed"
        note = ("effective on or before the date of loss" if e["effective_on_dol"] else "effective after the date of loss: not applied"
                if e["effective_on_dol"] is False else "effective date not read")
        add("ICR.endorsement", f"Endorsement {name}: change affecting this claim", "review", value=f"{name} effective {eff}",
            reference=e["summary"], key=e["document_id"], refs=e["refs"],
            reason=f"{name}: {e['summary'] or 'change not read'} ({note}). Relevant to this claim's {'location' if loc else 'peril'}.",
            finding=(f"Endorsement {name} changes this claim's {'location' if loc else 'peril'} terms", "low"),
            extra={"before": before, "after": f"{after} ({note})", "clause": e["summary"], "endorsement": name, "effective": eff,
                   "document_id": e["document_id"]})
    if not shown:
        add("ICR.endorsement", "Endorsements affecting this location, peril or date", "pass" if have_pol else "missing",
            value=f"{len(ends)} endorsement document(s)",
            reason="No endorsement changes this claim's location or peril on the date of loss." if have_pol else "The policy has not been read yet.")

    # -- deductible by peril (not itself a claim-invalidity rule)
    dd = applicable_deductible(pol, peril) if have_pol else None
    if not have_pol:
        add("ICR.deductible", "Applicable deductible", "missing", reason="The policy has not been read yet.")
    elif dd["conflict"]:
        add("ICR.deductible", "Applicable deductible", "review", value=dd["value"], reference=" vs ".join(dd["conflict"]), refs=dd["refs"],
            reason=f"The policy shows conflicting {peril} deductibles ({' and '.join(dd['conflict'])}). Confirm which applies.",
            finding=("Conflicting deductible in the policy", "low"))
    elif dd["value"] is None or dd["peril_unknown_with_specifics"]:
        add("ICR.deductible", "Applicable deductible", "review", reference=_fv(pol, "deductibles_by_peril"),
            refs=(pol.get("deductibles_by_peril") or pol.get("deductible") or {}).get("refs", []),
            reason=("The policy lists peril-specific deductibles but the cause of loss is not established, so none is assumed."
                    if dd["peril_unknown_with_specifics"] and dd["value"] else
                    "No deductible could be established from the policy for this peril. None is assumed."),
            finding=("Applicable deductible could not be established", "low"))
    else:
        add("ICR.deductible", "Applicable deductible", "pass", value=dd["value"], reference=dd["basis"], refs=dd["refs"],
            reason=f"{dd['value']} ({dd['basis']}) for a {peril or 'general'} loss, as printed in the policy.", extra={"basis": dd["basis"]})

    # -- participation percentage: kept for the Adjuster comparison (PRD v2.1 §8.2, ICR-07)
    part_raw = _fv(pol, "participation_pct")
    part = g.to_decimal(part_raw)
    prefs = (pol.get("participation_pct") or {}).get("refs", [])
    if not have_pol:
        add("ICR.participation", "Participation percentage", "missing", reason="The policy has not been read yet.")
    elif part_raw in (None, ""):
        add("ICR.participation", "Participation percentage", "missing",
            reason="No participation percentage is printed in the policy schedule. It is not assumed.")
    elif part is None or not PARTICIPATION_RANGE[0] < part <= PARTICIPATION_RANGE[1]:
        add("ICR.participation", "Participation percentage", "review", value=part_raw, refs=prefs,
            reason="The participation value could not be read as a percentage between 0 and 100.",
            finding=("Participation percentage could not be verified", "low"))
    else:
        add("ICR.participation", "Participation percentage", "pass", value=f"{part.normalize():f}%", refs=prefs,
            reason="Kept for comparison with the adjuster report's participation.")

    # -- Business Income: excluded, never displayed or counted (PRD v2.1 §8.4)
    bi = sum(1 for k in facts.fields(db, claim.id, "policy") if k in cov.BI_FIELDS)
    add("ICR.business_income", "Business Income content excluded", "na",
        reason="Business Income, Business Interruption and Loss of Rents are not considered in this workflow (PRD v2.1 §8.4)."
               + (f" {bi} field(s) were left out of the outputs." if bi else ""))

    # -- disposition (§8.5): only three rule outcomes make an ineligible candidate; everything else is Needs Review
    trig = [c for c in checks if c["outcome"] == "flag" and c["extra"].get("ineligible_candidate")]
    soft = [c for c in checks if c["outcome"] in ("flag", "review", "missing", "unable") and c not in trig]
    if trig:
        disp, reason = "ineligible_candidate", "; ".join(c["finding"][0] if c["finding"] else c["label"] for c in trig)
    elif soft:
        disp, reason = "needs_review", "; ".join(c["finding"][0] if c["finding"] else f"{c['label']}: not read yet" for c in soft)
    else:
        disp, reason = "eligible", "All required checks passed."
    rf = lambda f: (f or {}).get("refs", [])  # noqa: E731
    header = {
        "claim_number": claim.id, "insured": insured, "cause": cause, "date_of_loss": dol and dol.isoformat(), "loss_location": addr,
        "loss_location_from": lloc["from"], "loss_location_note": lloc["note"],
        "policy_start": ps and ps.isoformat(), "policy_end": pe and pe.isoformat(),
        "deductible": None if not dd or dd["value"] is None else {"value": dd["value"], "basis": dd["basis"], "refs": dd["refs"]},
        "participation": None if part_raw in (None, "") else {"value": part_raw, "percent": None if part is None else f"{part.normalize():f}", "refs": prefs},
        "refs": {"insured": rf(fn.get("insured_name")), "cause": rf(fn.get("cause_of_loss")), "date_of_loss": rf(fn.get("date_of_loss")),
                 "loss_location": srefs, "policy_start": rf(pol.get("period_start")), "policy_end": rf(pol.get("period_end"))},
    }
    return {"checks": checks, "disposition": disp, "disposition_reason": reason[:290], "header": header, "has_facts": bool(fn or have_pol),
            "config": {"config_version": CONFIG_VERSION, "rule_version": ICR_RULE_VERSION, "term_start_inclusive": TERM_START_INCLUSIVE,
                       "term_end_inclusive": TERM_END_INCLUSIVE, "near_inception_days": NEAR_INCEPTION_DAYS,
                       "near_expiry_days": NEAR_EXPIRY_DAYS, "timezone_assumption": TIMEZONE_ASSUMPTION}}


def finding_code(c: dict) -> str:
    return c["code"] + (f"[{c['key']}]" if c["key"] else "")


def apply(db: Session, claim: Claim, res: dict, sink) -> None:
    """Write an evaluation to the ledger and findings (sink), and propose the claim's disposition unless a person set it."""
    for c in res["checks"]:
        data = {"outcome": c["outcome"], "submitted": c["value"], "reference": c["reference"], **c["extra"]}
        if c["finding"]:
            title, sev = c["finding"]
            sink.add(STAGE, c["code"], title, severity=sev, category="icr", detail=c["reason"], refs=c["refs"], data=data, key=c["key"])
        else:
            sink.check(STAGE, finding_code(c), c["label"], c["outcome"], value=c["value"], reference=c["reference"], reason=c["reason"],
                       refs=c["refs"], data=c["extra"])
    if claim.disposition_by is not None or claim.disposition == "processing_failed":
        return  # a person's decision stands; the rules never overwrite it
    old = (claim.disposition, claim.disposition_reason)
    new = (res["disposition"], res["disposition_reason"])
    if old != new:
        claim.disposition, claim.disposition_reason, claim.disposition_at = new[0], new[1], now()
        audit.record(db, "claim.disposition_proposed", claim_id=claim.id, entity="claim", entity_id=claim.id, stage_key=STAGE,
                     before={"disposition": old[0], "reason": old[1]}, after={"disposition": new[0], "reason": new[1]},
                     reason="Proposed by the Initial Claim Review rules; a person confirms.", rule_version=ICR_RULE_VERSION,
                     config_version=CONFIG_VERSION)
