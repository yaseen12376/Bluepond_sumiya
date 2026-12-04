"""AI Insights, grouped (WRK-05). The claim's open findings and its unreviewed photo observations become one card per
stage and rule family, ranked blockers > high > medium > low > info, then by the money at stake. A card says what is
wrong in a headline of at most 12 words, gives one line of evidence and one next step, and links to its sources. A
family's review note ("potential leakage is not a saving until a reviewer confirms it") is listed once, not per card.

A "Bottom line" of 2-3 sentences sits above the cards. The fast local model writes it from the cards' facts only, in a
low-priority GPU job; the answer is stored in ai_outputs (output_type "summary") and reused while the facts are the same
(keyed by their hash). An answer with a number or a date the facts do not hold (digits, spelled-out numbers and dates
in any common format are all checked), a word the product rules forbid or the wrong length is kept for audit but never
shown: the template stands, as it does until the model has answered. The review notes are listed once under the
cards, so neither the template nor the model repeats them.

Money is Decimal and summed here, never in the browser."""
from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id
from app.models import OPEN_FINDING, STAGES, AIOutput, Claim, Document, Finding, Job
from app.money import fmt, usd
from app.services import disc, jobs
from app.services.docs import is_active

VERSION = "insights-v1"
TOP_MAX, TOP_MIN = 8, 5  # cards shown before "N more"; past TOP_MIN, low and info cards wait behind it
HEADLINE_WORDS = 12
EVIDENCE_CHARS = 170
KIND = "bottom_line"  # the job that asks the model for the Bottom line
# Ahead of photo analysis (6) by more than jobs.AFFINITY, so a long run of photo jobs (158 on a real claim, about an
# hour) does not keep the drawer on the template; behind classification and the FNOL. It is queued only while someone
# has the drawer open, one job at a time per claim, and reads the facts when it runs, so it is a few seconds of GPU.
PRIORITY = 3
D0 = Decimal("0")
RANK = {"blocker": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
STAGE_RANK = {k: i for i, (k, _) in enumerate(STAGES)}
STAGE_LABEL = dict(STAGES)
OBS = "AI.photo_observations"  # the card for the photo analysis' moderate and severe observations
# codes that carry a key of their own (DOC.missing.policy, ADJ.contradiction.cause): one card per family
FAMILIES = ("DOC.missing", "ADJ.contradiction", "ADJ.gap", "EST.reconcile")

NOTES = {
    "variance": "Estimate flags are potential variances for review, not findings of overcharging.",
    "leakage": "Potential leakage is not a saving until a reviewer confirms it.",
    "authenticity": "Photo signals are prompts for review, never findings of misconduct.",
    "photo": "Photo descriptions cover visible damage only, never cause, coverage or safety.",
    "pre_existing": "Pre-existing items are flagged for review; nothing is excluded automatically.",
}
# the same notes as the rules write them into each finding's detail: dropped from the evidence line, listed once
_NOTE_IN_DETAIL = re.compile(
    r"\s*(?:A potential variance for review, not a finding of overcharging|Potential leakage for review; it is not a "
    r"saving until a reviewer confirms it|This is a prompt for review, not a finding of misconduct|Flagged for review; "
    r"it is not excluded automatically)\.")

ICR = {  # Initial Review checks: the finding's title names the check, the headline says what failed
    "fnol_received": "No processed FNOL on file",
    "fnol_reads_like": "The FNOL on file may not be the first notice of loss",
    "policy_number_format": "Policy number missing or not in the expected format",
    "loss_date_present": "Date of loss missing or unreadable",
    "date_sequence": "Loss, report and today's dates need checking",
    "insured_policy_match": "Insured or policy details differ from the policy",
    "loss_in_term": "Loss date may fall outside the policy term",
    "loss_type": "Loss type not configured or not consistent",
    "property_address": "Property address missing or not matching",
    "duplicate_claim": "Possible duplicate claim for this policy",
    "extraction_confidence": "Some FNOL fields were read with low confidence",
}
MANY = {
    "DOC.missing": "{n} required documents are missing",
    "ADJ.contradiction": "FNOL and adjuster report disagree on {n} points",
    "ADJ.gap": "{n} evidence gaps in the adjuster file",
    "ADJ.pre_existing": "{n} items noted as pre-existing damage",
    "ADJ.reserve_variance": "Reserve outside its band in {n} comparisons",
    "EST.reconcile": "Estimate totals do not reconcile on {n} checks",
    "EST.duplicate": "{n} estimate lines may repeat earlier lines",
    "EST.quantity": "{n} estimate quantities above the adjuster's measured scope",
    "EST.price": "{n} estimate unit prices above the reference",
    "EST.out_of_scope": "{n} estimate lines outside the adjuster's scope",
    "FIN.duplicate": "{n} invoice charges may be duplicates",
    "FIN.quantity": "{n} invoice quantities above the estimate",
    "FIN.price": "{n} invoice prices above the estimate",
    "FIN.out_of_scope": "Charges not in the estimate on {n} invoices",
    "FIN.total": "{n} invoices whose lines do not add up",
    "FIN.payment_unverified": "{n} payments on file are not verified",
    "PHOTO.captured_before_loss": "{n} photos dated before the loss",
    "PHOTO.edited": "Editing software in the metadata of {n} photos",
    "PHOTO.gps_far": "{n} photos located away from the property",
    "PHOTO.near_duplicate": "{n} near-duplicate photos",
    OBS: "{n} moderate or severe damage observations on {m} photos",
}
ONE = {  # a single finding whose own title runs long (it quotes a line): a short headline, the title goes to evidence
    "FIN.duplicate": "An invoice charge may repeat an earlier invoice",
    "FIN.out_of_scope": "Invoice charges not found in the estimate",
    "FIN.quantity": "Invoice quantity above the estimate",
    "FIN.price": "Invoice price above the estimate",
    "EST.out_of_scope": "Estimate line outside the adjuster's scope",
}
NEXT = {
    "ICR.fnol_received": "Upload or locate the first notice of loss.",
    "ICR.fnol_reads_like": "Confirm which document is the FNOL on Initial Review.",
    "ICR": "Check the value against its source on Initial Review.",
    "DOC.missing": "Request the missing documents from the party named on Initial Review.",
    "COV.loss_outside_term": "Compare the loss date with the policy period.",
    "COV.mold_sublimit": "Decide whether the fungus sub-limit applies.",
    "COV.unmapped_items": "Assign a coverage category to each damage item.",
    "ADJ.contradiction": "Compare the FNOL and adjuster statements side by side.",
    "ADJ.scope_expanded": "Review the added damage against the FNOL.",
    "ADJ.scope_missing": "Check why FNOL damage is missing from the inventory.",
    "ADJ.pre_existing": "Decide whether each pre-existing item stays in scope.",
    "ADJ.gap": "Request the missing evidence from the adjuster.",
    "ADJ.reserve_variance": "Review the reserve against the estimate and invoices.",
    "EST.reconcile": "Check the estimate's printed totals against its lines.",
    "EST.version_order": "Confirm or correct the version number on each estimate's document page.",
    "EST": "Review each flagged line, then confirm or dismiss it.",
    "FIN.payment_unverified": "Verify the payment before it is deducted.",
    "FIN.total": "Check the invoice lines against the printed total.",
    "FIN": "Review each flagged invoice charge, then confirm or dismiss it.",
    "PHOTO": "Look at the photo and its metadata, then record a decision.",
    OBS: "Review the photo descriptions on the Photos page.",
}


def family(code: str) -> str:
    return next((f for f in FAMILIES if code.startswith(f + ".")), code)


NOT_VARIANCE = ("EST.reconcile", "EST.version_order")  # estimate findings that are not about a line's amount


def note_of(fam: str) -> str | None:
    if fam.startswith("EST.") and fam not in NOT_VARIANCE:
        return "variance"
    if fam.startswith("FIN.") and fam not in ("FIN.total", "FIN.payment_unverified"):
        return "leakage"
    if fam.startswith("PHOTO."):
        return "authenticity"
    return {OBS: "photo", "ADJ.pre_existing": "pre_existing"}.get(fam)


def summed(fam: str) -> bool:
    """Do the family's amounts add up to money at stake? (A reserve variance is a difference, not a sum.)"""
    return fam.startswith(("EST.", "FIN.")) and fam not in NOT_VARIANCE


def amount_label(fam: str) -> str:
    return {"variance": "potential variance", "leakage": "potential leakage"}.get(note_of(fam) or "") or (
        "to verify" if fam == "FIN.payment_unverified" else "at stake")


def words(text: str, n: int = HEADLINE_WORDS) -> str:
    w = text.split()
    return text if len(w) <= n else " ".join(w[:n]).rstrip(",;:") + "…"


def first_sentence(text: str | None, limit: int = EVIDENCE_CHARS) -> str:
    t = _NOTE_IN_DETAIL.sub("", text or "").strip()
    t = re.split(r"(?<=[.!?])\s+(?=[A-Z(])", t, maxsplit=1)[0] if t else ""
    if len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return t


def _n(template: str, n: int, m: int | None = None) -> str:
    s = template.format(n=n, m=m)
    return s.replace("1 photos", "1 photo") if m == 1 else s


# ---------------------------------------------------------------- cards
def _finding_card(fam: str, items: list[Finding]) -> dict:
    items = sorted(items, key=lambda f: (RANK.get(f.severity, 5), -abs(f.amount or D0), f.created_at))
    lead, n = items[0], len(items)
    sev = lead.severity
    head_key = fam.split(".", 1)[1] if fam.startswith("ICR.") else None
    amount = sum((f.amount for f in items if f.amount is not None), D0) if summed(fam) else None
    # FIN.out_of_scope is one finding per invoice (rules/financial.py) and EST.out_of_scope one per line item, with its
    # lines in every room (rules/estimate.py): the card counts the charges and lines inside them
    charges = sum(int((f.data or {}).get("lines") or 1) for f in items) if fam in ("FIN.out_of_scope", "EST.out_of_scope") else n
    if head_key and head_key in ICR:
        headline = ICR[head_key]
        if head_key == "fnol_received" and (lead.data or {}).get("candidate"):
            headline = "No document typed FNOL; a likely FNOL was found"
    elif charges > 1 and fam == "FIN.out_of_scope":
        headline = f"{charges} invoice charges not in the estimate" + (f", on {n} invoices" if n > 1 else "")
    elif charges > 1 and fam == "EST.out_of_scope":
        headline = _n(MANY[fam], charges)
    elif n > 1 and fam in MANY:
        headline = _n(MANY[fam], n)
    elif n == 1 and len(lead.title.split()) > HEADLINE_WORDS and fam in ONE:
        headline = ONE[fam]
    else:
        headline = words(lead.title) if n == 1 else f"{n} × {words(lead.title, HEADLINE_WORDS - 2)}"
    if fam == "DOC.missing":
        what = [f.title.split(":", 1)[-1].strip() for f in items]
        evidence = "Not on file: " + ", ".join(what) + "." if n > 1 else first_sentence(lead.detail) or lead.title
    elif n > 1 and lead.amount:
        evidence = f"Largest: {words(lead.title, 14)} ({usd(lead.amount)})."
    elif n == 1 and fam.startswith("EST.") and _est_evidence(lead):
        evidence = _est_evidence(lead)
    elif headline != words(lead.title) and n == 1 and not head_key:
        evidence = words(lead.title, 20)  # the specific title under a short headline
        rest = first_sentence(lead.detail, EVIDENCE_CHARS - len(evidence) - 2)
        evidence = f"{evidence}. {rest}" if rest and not evidence.endswith((".", "…")) else evidence
    else:
        evidence = first_sentence(lead.detail) or words(lead.title, 20)
    next_step = NEXT.get(fam) or NEXT.get(fam.split(".")[0]) or "Open the stage and review each item."
    if fam == "ICR.fnol_received" and (lead.data or {}).get("candidate"):
        next_step = "Confirm the likely FNOL on Initial Review, or upload one."
    elif fam == "ICR.fnol_received" and "still being read" in (lead.detail or ""):
        next_step = "Let the FNOL finish reading, then check its fields."
    elif fam == "DOC.missing" and n == 1 and (lead.detail or "").startswith("Request"):
        next_step = lead.detail
    return {"id": f"{lead.stage_key}:{fam}", "kind": "finding", "stage": lead.stage_key, "code": fam, "severity": sev,
            "count": charges, "amount": fmt(amount) if amount else None, "amount_label": amount_label(fam) if amount else None,
            "headline": headline, "evidence": evidence,
            "next_step": next_step, "page": None, "refs": _refs(f.source_refs for f in items),
            "finding_ids": [f.id for f in items], "origin": lead.origin, "note": note_of(fam),
            # calm review (2 Dec 2026): open, or under_review while it waits for information. A one-item card is decided
            # on the Brief, and its Undo puts the item back as it was
            "status": lead.status,
            # disc-v1: a discrepancy is decided on Supporting, so the card opens its card there (#d-<finding id>)
            "disc_id": next((f.id for f in items if disc.kind_of(f.code, f.data)), None)}


def clip(text: str, limit: int = EVIDENCE_CHARS) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0].rstrip(",;:·") + "…"


def _est_evidence(f: Finding) -> str | None:
    """An estimate flag's detail opens with the rule's name; the evidence is what was submitted against what."""
    d = f.data or {}
    sub, ref, cat = d.get("submitted"), d.get("reference"), f.code.split(".", 1)[-1]
    if not sub:
        return None
    if cat == "out_of_scope":
        return clip(f"“{sub}”: {_lc(ref or 'no matching damage item')}.")
    if not ref:
        return None
    return clip(f"{sub} repeats {ref}." if cat == "duplicate" else f"Estimate {sub} against {ref}.")


def _refs(groups, cap: int = 6) -> list[dict]:
    out, seen = [], set()
    for refs in groups:
        for r in (refs or [])[:1]:  # the first source of each item: one link per item, up to the cap
            k = (r.get("document_id"), r.get("page"), json.dumps(r.get("bbox")))
            if r.get("document_id") and k not in seen:
                seen.add(k)
                out.append(r)
    return out[:cap]


def _observations(db: Session, claim_id: str) -> list[tuple[AIOutput, int, dict]]:
    """Moderate and severe observations on active photos that nobody has reviewed yet: kept boxes only
    (services/photos.kept), so photo-v5's unsure and dismissed boxes never make the card."""
    from app.services import photos

    q = (select(AIOutput, Document).join(Document, AIOutput.document_id == Document.id)
         .where(AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation",
                AIOutput.review_status == "unreviewed").order_by(AIOutput.created_at))
    outs = [o for o, d in db.execute(q) if is_active(d)]
    return [(o, i, ob) for o, i, ob in photos.kept_outputs(db, outs) if ob.get("severity") in ("moderate", "severe")]


def _obs_card(obs: list[tuple[AIOutput, int, dict]]) -> dict:
    obs = sorted(obs, key=lambda x: (x[2].get("severity") != "severe", -(x[2].get("confidence") or 0)))
    o, _, ob = obs[0]
    photos = len({x[0].document_id for x in obs})

    def what(b: dict) -> str:
        return (f"{(b.get('damage_type') or 'damage').replace('_', ' ').capitalize()} on "
                f"{(b.get('component') or 'an unnamed part').replace('_', ' ')} ({b.get('severity')})")
    n = len(obs)
    headline = _n(MANY[OBS], n, photos) if n > 1 else what(ob)
    desc = first_sentence(ob.get("description"), EVIDENCE_CHARS - 40)
    evidence = (f"Most marked: {what(ob)}" + (f": {desc}" if desc else "") if n > 1 else desc or what(ob))
    return {"id": f"adjuster:{OBS}", "kind": "photo", "stage": "adjuster", "code": OBS, "severity": "info", "count": n,
            "amount": None, "amount_label": None, "headline": words(headline), "evidence": evidence, "next_step": NEXT[OBS], "page": "photos",
            "refs": _refs([[{"document_id": x[0].document_id, "page": 1, "bbox": x[2].get("bbox")}] for x in obs]),
            "finding_ids": [], "origin": "ai", "note": "photo"}


def shown_of(cards: list[dict]) -> int:
    n = min(len(cards), TOP_MAX)
    while n > TOP_MIN and RANK.get(cards[n - 1]["severity"], 5) >= RANK["low"]:
        n -= 1
    return n


def build(db: Session, claim: Claim) -> dict:
    """{cards (ranked, each with `top`), shown, total_groups, raw (the flat items they group), notes, facts,
    facts_hash, version}."""
    found = db.scalars(select(Finding).where(Finding.claim_id == claim.id, Finding.status.in_(OPEN_FINDING))
                       .order_by(Finding.created_at)).all()
    groups: dict[tuple[str, str], list[Finding]] = {}
    for f in found:
        groups.setdefault((f.stage_key, family(f.code)), []).append(f)
    cards = [_finding_card(fam, items) for (_, fam), items in groups.items()]
    obs = _observations(db, claim.id)
    if obs:
        cards.append(_obs_card(obs))
    cards.sort(key=lambda c: (RANK.get(c["severity"], 5), -abs(Decimal(c["amount"] or 0)), -c["count"],
                              STAGE_RANK.get(c["stage"], 99), c["code"]))
    shown = shown_of(cards)
    for i, c in enumerate(cards):
        c["top"] = i < shown
    notes = []
    for c in cards:
        if c["note"] and NOTES[c["note"]] not in notes:
            notes.append(NOTES[c["note"]])
    f = facts_of(cards)
    return {"cards": cards, "shown": shown, "total_groups": len(cards), "raw": raw_count(db, claim.id, len(found)),
            "notes": notes, "facts": f, "facts_hash": facts_hash(f), "version": VERSION}


def raw_count(db: Session, claim_id: str, open_findings: int) -> int:
    """What the flat list showed before grouping (before insights-v1): every open finding plus every moderate or severe
    observation of a photo analysis still in force."""
    from app.services import photos

    outs = db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation",
                                             AIOutput.review_status != "superseded")).all()
    return open_findings + sum(1 for _, _, ob in photos.kept_outputs(db, outs) if ob.get("severity") in ("moderate", "severe"))


# ---------------------------------------------------------------- Bottom line
def facts_of(cards: list[dict]) -> dict:
    """The only facts the Bottom line may use: counts, amounts and the top cards' words."""
    def total(pred) -> str | None:
        t = sum((Decimal(c["amount"]) for c in cards if c["amount"] and pred(c["code"])), D0)
        return usd(t) if t else None
    by = {s: sum(1 for c in cards if c["severity"] == s) for s in RANK}
    return {"groups_open": len(cards), "blockers": by["blocker"], "high": by["high"], "medium": by["medium"],
            "low_or_info": by["low"] + by["info"],
            "estimate_flags_total": total(lambda k: k.startswith("EST.")),
            "invoice_flags_total": total(lambda k: k.startswith("FIN.") and k != "FIN.payment_unverified"),
            "unverified_payments_total": total(lambda k: k == "FIN.payment_unverified"),
            "top": [{"severity": c["severity"], "stage": STAGE_LABEL.get(c["stage"], c["stage"]), "headline": c["headline"],
                     "items": c["count"], "amount": usd(c["amount"]) if c["amount"] else None, "next_step": c["next_step"]}
                    for c in cards if c["top"]]}


def facts_hash(f: dict) -> str:
    return hashlib.sha1((VERSION + json.dumps(f, sort_keys=True)).encode()).hexdigest()[:16]


def _lc(s: str) -> str:
    return s[:1].lower() + s[1:] if s[:2] != s[:2].upper() else s  # keep "FNOL ...", lower "No processed ..."


def template(f: dict) -> str:
    top = f["top"]
    if not top:
        return "Nothing is open on this claim right now."
    s = []
    if f["blockers"]:
        b = f["blockers"]
        s.append(f"{b} blocker{'s' if b > 1 else ''} stop{'s' if b == 1 else ''} this claim: {_lc(top[0]['headline'])}"
                 + (f", and {b - 1} more" if b > 1 else "") + ".")
    elif f["high"]:
        s.append(f"No blockers; {f['high']} high-severity group{'s' if f['high'] > 1 else ''} lead{'s' if f['high'] == 1 else ''}"
                 f" the review, starting with {_lc(top[0]['headline'])}.")
    else:
        n = f["groups_open"]
        s.append(f"No blockers or high-severity items; {n} group{'s' if n > 1 else ''} {'is' if n == 1 else 'are'} open for review.")
    money = [x for x in (f["estimate_flags_total"] and f"{f['estimate_flags_total']} on the estimate",
                         f["invoice_flags_total"] and f"{f['invoice_flags_total']} on invoices") if x]
    if money:  # "up for review": the leakage note itself is listed once under the cards
        s.append(f"Flags put {' and '.join(money)} up for review.")
    s.append(f"Next: {_lc(top[0]['next_step'])}")
    return " ".join(s)


SYSTEM = ("You write the Bottom line at the top of a property claim reviewer's insights panel: 2 or 3 short sentences "
          "in plain English, from the facts given and nothing else. Lead with what blocks the claim or most needs review, "
          "then the money flagged, then the next step. Write every number with digits, exactly as the facts write it, "
          "and amounts in the facts' $ format. Add no facts, dates, causes, coverage opinions or blame; never suggest "
          "fraud; never call flagged money a saving. The panel lists its review notes separately: do not repeat them.")
SCHEMA = {"type": "object", "properties": {"bottom_line": {"type": "string"}}, "required": ["bottom_line"]}
SENTENCES = (2, 3)
_NUM = re.compile(r"(?<![\w.])\$?\d[\d,]*(?:\.\d+)?")
_BANNED = re.compile(r"\b(?:fraud\w*|misconduct|dishonest\w*|caused by|not covered|(?:is|are) covered|unsafe)\b", re.I)
_SAVING = re.compile(r"\bsav(?:e|es|ed|ing|ings)\b", re.I)
_SAVING_OK = re.compile(r"\b(?:not|never|no|none)\b[^.]{0,60}\bsav(?:e|es|ed|ing|ings)\b"
                        r"|\bsav(?:e|es|ed|ing|ings)\b[^.]{0,60}\buntil\b", re.I)
# numbers written as words: each must be a number the facts hold ("one of", "no one" are not counts); a magnitude word
# ("12.5 thousand", "a dozen") cannot be checked against the facts at all
_WORD_NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                        "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}
_WORD_NUM.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
                  "single": 1, "both": 2, "twice": 2})
_WORDS = re.compile(r"\b(" + "|".join(sorted(_WORD_NUM, key=len, reverse=True)) + r")\b", re.I)
_NOT_A_COUNT = re.compile(r"\b(?:no|any|every|each|some)\s+one\b|\bone\s+(?:of|another|by one)\b", re.I)
_MAGNITUDE = re.compile(r"\b(?:hundreds?|thousands?|millions?|billions?|dozens?)\b|\d(?:\.\d+)?\s*[km]\b", re.I)
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MON = (r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?"
        r"|nov(?:ember)?|dec(?:ember)?)\b\.?")
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DATE_NUM = re.compile(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{2}|\d{4})\b")
_DATE_MDY = re.compile(_MON + r"\s+(\d{1,2})(?:st|nd|rd|th)?\b(?:,?\s+(\d{4}))?", re.I)
_DATE_DMY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MON + r"(?:,?\s+(\d{4}))?", re.I)
_DATE_MY = re.compile(_MON + r",?\s+(\d{4})\b", re.I)


def numbers(text: str) -> set[Decimal]:
    out = set()
    for m in _NUM.findall(text or ""):
        try:
            out.add(Decimal(m.replace("$", "").replace(",", "")))
        except InvalidOperation:
            pass
    return out


def word_numbers(text: str) -> set[int]:
    t = _NOT_A_COUNT.sub(" ", text or "")
    return {_WORD_NUM[m.lower()] for m in _WORDS.findall(t)}


def _year(y: str | None) -> int | None:
    return None if not y else int(y) + (2000 if len(y) == 2 else 0)


def dates(text: str) -> set[tuple]:
    """(year or None, month, day or None) for each date written in the text: ISO, 3/5/2026 (read both ways round),
    March 5[, 2026], 5 March[ 2026] and March 2026."""
    t, out = text or "", set()
    for y, m, d in _DATE_ISO.findall(t):
        out.add((int(y), int(m), int(d)))
    for a, b, y in _DATE_NUM.findall(t):
        out.add(("either", _year(y), int(a), int(b)))
    for mon, d, y in _DATE_MDY.findall(t):
        out.add((_year(y), MONTHS[mon[:3].lower()], int(d)))
    for d, mon, y in _DATE_DMY.findall(t):
        out.add((_year(y), MONTHS[mon[:3].lower()], int(d)))
    for mon, y in _DATE_MY.findall(t):
        out.add((_year(y), MONTHS[mon[:3].lower()], None))
    return out


def _same_day(a: tuple, b: tuple) -> bool:
    return all(x is None or y is None or x == y for x, y in zip(a, b))


def _date_known(d: tuple, known: set[tuple]) -> bool:
    readings = [(d[1], d[2], d[3]), (d[1], d[3], d[2])] if d[0] == "either" else [d]
    flat = [k for x in known for k in ([(x[1], x[2], x[3]), (x[1], x[3], x[2])] if x[0] == "either" else [x])]
    return any(_same_day(r, k) for r in readings for k in flat)


def check(text: str, f: dict, *, sentences: tuple[int, int] = SENTENCES, chars: tuple[int, int] = (20, 600)) -> dict:
    """Every number (digits or words) and every date must be one the facts hold; no forbidden claim; 2-3 sentences
    (rooms-v1's one-line advice passes its own `sentences` and `chars`: services/rooms/brief.py)."""
    facts_text = json.dumps(f, ensure_ascii=False)
    found = [x for x in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if x]
    known = numbers(facts_text)
    unknown = sorted(str(x) for x in numbers(text) - known)
    unknown += sorted(f"{w}" for w in word_numbers(text) if Decimal(w) not in known)
    unknown += [m.group(0) for m in _MAGNITUDE.finditer(text or "")]
    facts_dates = dates(facts_text)
    unknown_dates = sorted(str(d) for d in dates(text) if not _date_known(d, facts_dates))
    banned = sorted({m.lower() for m in _BANNED.findall(text or "")})
    if _SAVING.search(text or "") and not _SAVING_OK.search(text or ""):
        banned.append("saving")
    lo, hi = sentences
    ok = (bool(text) and lo <= len(found) <= hi and chars[0] <= len(text) <= chars[1] and not unknown
          and not unknown_dates and not banned)
    return {"ok": ok, "sentences": len(found), "unknown_numbers": unknown, "unknown_dates": unknown_dates,
            "banned": banned}


def write(f: dict) -> tuple[str, dict]:
    """One call to the text model (MODEL_BRIEF, MODEL_FAST unless set: plan A1); the answer is checked by the caller."""
    from app.vision import providers
    from app.vision.providers.ollama import compact

    prompt = "Facts (JSON):\n" + json.dumps(f, ensure_ascii=False, indent=1) + "\n\nWrite the Bottom line."
    data, meta = providers.chat_json(model=settings.model_brief, system=SYSTEM, prompt=prompt, schema=SCHEMA,
                                     task="summary", num_predict=220)
    return str((data or {}).get("bottom_line") or "").strip(), {"provider": meta.get("server") or "ollama",
                                                                **compact(meta)}


def _cached(db: Session, claim_id: str, h: str) -> AIOutput | None:
    return db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "summary",
                                             AIOutput.key == f"{KIND}:{h}").order_by(AIOutput.created_at.desc())).first()


def _request(db: Session, claim_id: str, h: str) -> str | None:
    """Queue the model's Bottom line for these facts, once. The job's state ("queued" or "running") while one is on its
    way, else None."""
    js = db.scalars(select(Job).where(Job.claim_id == claim_id, Job.kind == KIND).order_by(Job.id.desc()).limit(20)).all()
    live = next((j for j in js if j.status in ("queued", "running")), None)
    if live is not None:
        return live.status
    if any((j.payload or {}).get("facts_hash") == h for j in js):
        return None  # asked for these facts already (the model was down, or nothing new): the template stands
    jobs.enqueue(db, KIND, claim_id, model=settings.model_brief, payload={"facts_hash": h, "setup": "text"},
                 priority=PRIORITY, message="Waiting to write the insights summary")
    return "queued"


def bottom_line(db: Session, claim: Claim, b: dict, *, request: bool = True) -> dict:
    """`job`: "queued" (behind the GPU job running now and any more urgent one) or "running" while the model's answer
    is on its way."""
    h = b["facts_hash"]
    out = {"text": template(b["facts"]), "source": "template", "pending": False, "job": None, "facts_hash": h}
    if not b["cards"]:
        return out
    o = _cached(db, claim.id, h)
    if o is not None:
        if (o.content or {}).get("check", {}).get("ok"):
            return {**out, "text": o.content["text"], "source": "ai", "output_id": o.id,
                    "model": (o.model_metadata or {}).get("model"), "template": out["text"]}
        return out  # the model's answer failed the checks: kept for audit, the template stands
    state = _request(db, claim.id, h) if request else None
    return {**out, "pending": state is not None, "job": state}


jobs.LANES.setdefault(KIND, "gpu")


@jobs.handler(KIND)
def bottom_line_job(db: Session, job: Job) -> None:
    claim = db.get(Claim, job.claim_id)
    b = build(db, claim)
    h = b["facts_hash"]
    job.payload = {**(job.payload or {}), "facts_hash": h}
    if not b["cards"] or _cached(db, claim.id, h) is not None:
        job.message = "The insights summary is up to date"
        return
    db.commit()  # no write lock held while the model answers
    from app.vision import providers

    try:
        text, meta = write(b["facts"])
    finally:
        providers.release(settings.model_brief)  # a llama.cpp model's server gives the card back to Ollama
    chk = check(text, b["facts"])
    for old in db.scalars(select(AIOutput).where(AIOutput.claim_id == claim.id, AIOutput.output_type == "summary",
                                                 AIOutput.key.like(f"{KIND}:%"), AIOutput.review_status == "unreviewed")):
        old.review_status = "superseded"
    db.add(AIOutput(id=new_id("AIO"), claim_id=claim.id, stage_key=None, document_id=None, output_type="summary",
                    key=f"{KIND}:{h}", content={"text": text, "facts_hash": h, "facts": b["facts"], "check": chk,
                                                "version": VERSION},
                    source_refs=[r for c in b["cards"] if c["top"] for r in c["refs"][:1]],
                    model_metadata={**meta, "prompt_version": VERSION}, needs_review=False))
    job.message = ("Insights summary written" if chk["ok"]
                   else "The model's summary failed the checks; the template stands")
