"""Document classification (classify-v4): a local model reads the opening lines of pages 1-3 plus keyword counts across
the whole document, and a keyword prior from the text acts as a cheap second signal. Agreement -> high confidence;
disagreement -> needs review.

v2 (7 Nov 2026): the model call is text-only (MODEL_TEXT) unless page 1 is a scan, has no text or looks like a photo;
the prior also comes from the share of pages whose wording belongs to one type (a 40-page policy whose first page is a
cover letter is still a policy), and a long document classified "other" always goes to review.

v3 (14 Nov 2026): the FNOL scorer (vision/fnol.py) runs first, on the first pages or an email's own body. A STRONG
score is the type even when the model answers otherwise (the disagreement goes to review); a LIKELY score is the
keyword prior, ahead of the "Dear"/"Re:" correspondence rule; a "date of loss" on every page no longer makes an FNOL
prior on its own. The prompt describes each class (schemas.DOC_DESCRIPTIONS). A long document with no keyword prior
is no longer capped at 0.75 across the board: its confidence follows how many of its pages carry the wording of the
type the model chose.

v4 (16 Nov 2026): a cover letter is correspondence, not the document it encloses. A letter of at most LETTER_PAGES
pages (a "Dear ..." line among the opening lines) gets its title prior from its letterhead only: its "Re:" line and its
body name what it encloses ("Re: ... repair estimate" typed a contractor's cover letter as an estimate at 0.95). The
class descriptions say so too, for the model. Of the 27 synthetic PDFs only that letter's prior changed. qwen3.5:4b
still answers estimate for it, so the disagreement goes to review at 0.6 instead of passing at 0.95.

Photo check (photo-check-v1, 14 Nov 2026): an uploaded image first gets the test a picture found in a PDF gets
(vision/figures.py): 25 or more confident OCR words, or 5 or more on an image that looks like paper, make it a
photographed or scanned document, which the model classifies as before. Anything else is a photo, by rule and without
a model call (a damage photo was sometimes typed adjuster_report)."""
from __future__ import annotations

import re

from app.config import settings
from app.vision import figures as vfig
from app.vision import fnol
from app.vision import profile as prof
from app.vision.document import DocContent, image_for_model
from app.vision.grounding import MODEL_CONF
from app.vision.providers.ollama import provider
from app.vision.schemas import CLASSIFY_SCHEMA, DOC_DESCRIPTIONS, DOC_TYPES

PROMPT_VERSION = "classify-v6"  # v5: PRD v2.1 classes (sov, endorsement, supporting report, SOL, settlement letter)
SUPPORT = 0.3  # a long document whose model type has its wording on >= 30% of the pages keeps the model's confidence
OVERRULED_CONF = 0.75  # the FNOL wording overruled the model: below the review bar
RULES = [  # (pattern on the first lines of page 1, class) - first match wins
    (r"first notice of loss|\bfnol\b|notice of loss|property loss notice", "fnol"),
    (r"statement of loss|proof of loss", "statement_of_loss"),
    (r"settlement letter|settlement offer|letter of settlement|release of all claims", "settlement_letter"),
    (r"\binvoice\b", "invoice"),
    (r"statement of values|schedule of values|\bsov\b", "sov"),
    (r"this endorsement changes|policy change endorsement|\bendorsements?\s+(no\.?\s*|number\s*|#\s*)?end-?\d",
     "endorsement"),
    (r"plumbing (inspection|report)|plumber'?s? report|leak detection|drying log|moisture (map|log|report)|"
     r"fire (department|incident) report|police report|weather (report|data)|mold (assessment|report)|"
     r"technician'?s? report", "supporting_report"),
    (r"\bestimate\b", "estimate"),
    (r"adjuster|field inspection report|inspection report", "adjuster_report"),
    (r"engineer", "engineering_report"),
    # an adjusting firm's letterhead or a numbered report heading ("Supplemental Report (Report 2)"); after the engineer
    # rule, so an engineer's report addressed to an adjusting firm stays an engineering report
    (r"adjusting (group|company|services|firm|associates|bureau)|"
     r"(preliminary|supplemental|interim|status|final|first) report \(report \d", "adjuster_report"),
    (r"declarations|policy (form|jacket)|coverage form|commercial property policy", "policy"),
    (r"payment advice|remittance|\bdear\b|re:", "correspondence"),
]
# wording typical of each type, counted per page across the whole document
FAMILIES = {
    "fnol": r"first notice of loss|notice of loss|date of loss|reported by|loss description|fnol",
    "policy": r"declarations|policy period|named insured|coverage form|endorsement|exclusions?\b|limits? of insurance|"
              r"policy conditions|insuring agreement|this policy",
    "adjuster_report": r"adjuster|adjusting (group|company|services|firm)|field inspection|inspection report|site inspection|"
                       r"recommended reserve|damage inventory|estimate of loss|(preliminary|supplemental) report",
    "estimate": r"\bestimate\b|\brcv\b|\bacv\b|depreciation|overhead and profit|o&p|line item",
    "invoice": r"\binvoice\b|bill to|amount due|balance due|remit to|invoice (no|number|date)",
    "engineering_report": r"engineer|structural|p\.e\.|professional engineer|engineering",
    "correspondence": r"\bdear\b|sincerely|regards|\bre:|payment advice|remittance|letter",
    "sov": r"statement of values|schedule of values|total insured value|\btiv\b",
    "endorsement": r"this endorsement|endorsement (no|number)|effective date of (this )?endorsement",
    "supporting_report": r"plumb(er|ing)|leak detection|moisture (reading|map|log)|drying log|dehumidifier|"
                         r"fire department|police report|technician",
    "statement_of_loss": r"statement of loss|proof of loss|net (claim|payable)|less (the )?deductible|prior payments?",
    "settlement_letter": r"settlement (letter|offer|amount)|release (of|and)|net settlement",
}
FAMILY_RX = {k: re.compile(v, re.I) for k, v in FAMILIES.items()}
SHARE_PRIOR = 0.6  # one type's wording on >= 60% of the pages is a prior on its own
LONG = 5  # pages
HEAD_LINES = 15
LETTER_PAGES = 2  # a letter this short is the document itself; a longer file that opens with one is judged by its pages
SALUTATION_RX = re.compile(r"^\s*dear\b", re.I)
SUBJECT_RX = re.compile(r"^\s*(re|subject|regarding)\s*:", re.I)
SYSTEM = "You sort documents received for a property insurance claim. Answer with the single best class."


def title_prior(doc: DocContent) -> str | None:
    """The first title rule that matches the opening lines of page 1. A short letter (a "Dear ..." line among them, at
    most LETTER_PAGES pages) is correspondence unless its letterhead, above the salutation, names a type: what its
    subject line or body names ("Re: ... repair estimate", "Enclosed is our estimate") is the document it encloses or
    answers, not this one. A first notice of loss is looked for in all the opening lines, as before."""
    if not doc.pages:
        return None
    lines = [l.text for l in doc.pages[0].lines[:HEAD_LINES]]
    head = " ".join(lines).lower()
    sal = next((i for i, t in enumerate(lines) if SALUTATION_RX.match(t)), None)
    letter = sal is not None and len(doc.pages) <= LETTER_PAGES
    top = " ".join(t for t in lines[:sal] if not SUBJECT_RX.match(t)).lower() if letter else head
    for pat, cls in RULES:
        if re.search(pat, head if cls == "fnol" else top):
            return cls
    return "correspondence" if letter else None


def family_counts(doc: DocContent) -> dict[str, int]:
    """Pages whose text carries a type's wording (twice, or once in the page's title area)."""
    counts = {k: 0 for k in FAMILIES}
    for p in doc.pages:
        head = " ".join(l.text for l in p.lines[:6])
        body = " ".join(l.text for l in p.lines)
        for k, rx in FAMILY_RX.items():
            if rx.search(head) or len(rx.findall(body)) >= 2:
                counts[k] += 1
    return counts


def share_prior(doc: DocContent, counts: dict[str, int]) -> str | None:
    n = max(len(doc.pages), 1)
    ranked = sorted(counts.items(), key=lambda kv: -kv[1])
    if ranked and ranked[0][1] >= SHARE_PRIOR * n and (len(ranked) < 2 or ranked[0][1] > ranked[1][1]):
        return ranked[0][0]
    return None


def keyword_prior(doc: DocContent, counts: dict[str, int] | None = None) -> str | None:
    """Title rules on page 1, or the type whose wording covers >= 60% of the pages. For a long document the page share
    wins over the title: page 1 of a 40-page policy is often a cover letter ("Dear ...")."""
    counts = counts if counts is not None else family_counts(doc)
    share = share_prior(doc, counts)
    if share and len(doc.pages) > LONG:
        return share
    return title_prior(doc) or share


PRICED_ROWS = 4  # PRD v2.1 §7.5: an estimate repeats priced lines (quantity / unit price / amount)
PRICE_RX = re.compile(r"(?<![\w.])\$?\d[\d,]*\.\d{2}(?!\d)")


def priced_rows(doc: DocContent) -> int:
    """Lines carrying two or more money-like numbers (a unit price and an amount, or an amount and a quantity): the
    repeated itemised structure an estimate has and a narrative report with a one-page summary does not."""
    return sum(1 for l in doc.lines if len(PRICE_RX.findall(l.text)) >= 2)


def needs_image(doc: DocContent) -> bool:
    p1 = doc.pages[0]
    return doc.kind == "image" or p1.source in ("ocr", "none") or len(p1.lines) < 6


def _opening(doc: DocContent, per_page: int = 25, max_chars: int = 3200) -> str:
    out, n = [], 0
    for p in doc.pages[:3]:
        out.append(f"--- page {p.number} ---")
        for l in p.lines[:per_page]:
            s = l.text
            n += len(s) + 1
            if n > max_chars:
                return "\n".join(out) + "\n[... truncated]"
            out.append(s)
    return "\n".join(out)


def fnol_prior(prior: str | None, fn: fnol.Score) -> str | None:
    """The keyword prior with the FNOL scorer folded in: a strong first-notice score wins over every other prior, a
    likely one over no prior and over the "Dear"/"Re:" correspondence rule (an email or letter that reports the loss),
    and an FNOL prior that only came from loss-notice words spread over the pages ("date of loss" on every page of an
    invoice) is dropped when the scorer finds no first notice."""
    if fn.level == "strong":
        return "fnol"
    if fn.level == "likely" and prior in (None, "correspondence"):
        return "fnol"
    if prior == "fnol" and fn.level is None:
        return None
    return prior


PHOTO_CHECK = "photo-check-v1"


def photo_check(doc: DocContent) -> dict | None:
    """An uploaded image: a photo, or a photographed or scanned document? The thresholds of pictures found in a PDF
    (vision/figures.py), on page 1's OCR lines. None for anything but an image."""
    if doc.kind != "image" or not doc.pages:
        return None
    p1 = doc.pages[0]
    words = sum(len(l.text.replace(" | ", " ").split()) for l in p1.lines
                if l.conf is None or l.conf >= vfig.DOC_OCR_CONF)
    paper = words >= vfig.PAPER_OCR_WORDS and prof.scan_like(p1.image)
    kind = "document" if words >= vfig.DOC_OCR_WORDS or paper else "photo"
    return {"kind": kind, "ocr_words": words, "paper": bool(paper), "rule": PHOTO_CHECK}


def photo_result(chk: dict) -> dict:
    """classify()'s answer for an image the photo check calls a photo: a rules result, no model call."""
    return {"doc_type": "photo", "confidence": 0.95, "model_confidence": None, "keyword_prior": "photo",
            "family_counts": {}, "image": True, "title": "",
            "reason": f"A photo: {chk['ocr_words']} confident OCR word(s) and {'paper-like' if chk['paper'] else 'not paper-like'}"
                      " (a document needs 25 words, or 5 on paper)",
            "review": False, "meta": {"provider": "rules", "rule": PHOTO_CHECK, "model": None, "prompt_version": PROMPT_VERSION},
            "fnol": None, "overruled": None, "photo_check": chk}


def classify(doc: DocContent, model: str | None = None, *, text_model: str | None = None,
             vision_model: str | None = None, email: bool = False) -> dict:
    """`model` forces one model for the call (eval, CLI); otherwise text-only calls use MODEL_TEXT and image calls
    the vision-capable MODEL_FAST. `email`: the document is an email's reading copy (its whole body is scored for a
    first notice; its attachments are documents of their own). An image the photo check calls a photo is typed by
    rule (photo_result)."""
    chk = photo_check(doc)
    if chk and chk["kind"] == "photo":
        return photo_result(chk)
    p1 = doc.pages[0]
    counts = family_counts(doc)
    fn = fnol.score(doc, email=email)
    prior = fnol_prior(keyword_prior(doc, counts), fn)
    use_image = needs_image(doc)
    if doc.kind == "image" and len(p1.lines) < 6:
        prior = prior or "photo"
    n = len(doc.pages)
    text = _opening(doc) if any(p.lines for p in doc.pages[:3]) else "(no text found on the first pages)"
    hits = ", ".join(f"{k} {v}/{n}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]) if v) or "none"
    classes = "\n".join(f"- {k}: {v}" for k, v in DOC_DESCRIPTIONS.items())
    prompt = (f"Classes:\n{classes}\n\nThe document has {n} page(s). "
              + ("The first page image is attached. " if use_image else "")
              + f"Opening lines of the first pages (may be empty for photographs):\n{text}\n\n"
              f"Pages with wording typical of each class (pages/total): {hits}\n\n"
              "Return doc_type, confidence, a short title for the document and a one-line reason.")
    if use_image:
        chosen = vision_model or model or settings.model_fast
        imgs = [image_for_model(p1.image, 896)[0]]
    else:
        chosen = text_model or model or settings.model_text
        imgs = None
    out, meta = provider.chat_json(model=chosen, system=SYSTEM, prompt=prompt, schema=CLASSIFY_SCHEMA, images=imgs,
                                   task="classify", num_predict=200)
    dt = out.get("doc_type") if out.get("doc_type") in DOC_TYPES else "other"
    conf = MODEL_CONF.get(out.get("confidence"), 0.6)
    overruled = None
    if fn.level == "strong" and dt != "fnol":
        overruled, dt = dt, "fnol"  # the pages name a first notice; the model's answer is kept for the reviewer
        conf = OVERRULED_CONF
    elif prior and prior == dt:
        conf = max(conf, 0.95)
    elif prior and prior != dt:
        conf = min(conf, 0.6)
    elif n > LONG and counts.get(dt, 0) < SUPPORT * n:
        conf = min(conf, 0.7)  # a long document whose pages hardly carry the chosen type's wording: a person confirms
    review = conf < 0.8 or (dt == "other" and n > LONG) or meta.get("salvaged") is not None
    meta["prompt_version"] = PROMPT_VERSION
    reason = out.get("reason", "")
    if dt == "estimate" and not use_image and prior != "correspondence" and priced_rows(doc) < PRICED_ROWS:
        # (a short cover letter the model called an estimate is already held at 0.6 for review by the prior above)
        # PRD v2.1 §7.5: "Estimate of Loss", RCV or ACV wording is not an estimate; it needs a repeated priced schedule
        reason = (f"Called an estimate, but only {priced_rows(doc)} priced line(s) found (an estimate repeats quantity / "
                  f"unit price / amount rows); typed adjuster report for a person to confirm. {reason}").strip()
        dt, review, conf = "adjuster_report", True, min(conf, 0.6)
    if overruled:
        reason = f"The pages read as a first notice of loss ({fn.reason()}); the model answered {overruled}."
    return {"doc_type": dt, "confidence": round(conf, 3), "model_confidence": out.get("confidence"), "keyword_prior": prior,
            "family_counts": {k: v for k, v in counts.items() if v}, "image": use_image,
            "title": out.get("title", ""), "reason": reason, "review": review, "meta": meta,
            "fnol": fn.view() if (fn.level or fn.title) else None, "overruled": overruled}
