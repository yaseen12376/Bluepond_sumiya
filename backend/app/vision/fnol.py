"""FNOL detection (fnol-v1): scores a document's first pages, or an email's own body, for the wording of a first notice
of loss. No model call; only the page text is read.

Real claim files carry the first notice in four forms, and the scorer looks for each:
- a property loss notice form (ACORD 1 and the like): its title, and its boxes (DATE OF LOSS AND TIME, KIND OF LOSS,
  DESCRIPTION OF LOSS & DAMAGE, REPORTED BY / REPORTED TO, LOCATION OF LOSS);
- a carrier's or TPA's FNOL or loss report: "First Notice of Loss", "Loss Report", "New Claim", with fields such as
  Date Reported, Reported By, Loss Description, Cause of Loss and Loss Location;
- an email or letter reporting the loss: "we would like to report a new claim", "please open a claim";
- FNOL pages inside a bigger PDF (`candidates()` scores the pages that open with a first-notice title).

Headings of other documents (estimate, invoice, inspection or adjuster report, declarations, engineering report, proof
of loss, acknowledgement, reservation of rights) pull the score down. A title counts in full only on a title-like line:
short or in capitals, and not a "label: value" row ("FNOL date: 03/06/2026" is a field of another document) - or an
email subject. Reporting wording counts only in the first person or as a request, never as instructions ("to report a
claim, call ..." on a policy page).

The score decides nothing alone: classify.py takes a STRONG score as the type over the model's answer and sends the
disagreement to review, and a LIKELY score as a keyword prior; rules/initial.py proposes the best candidate of the claim
as "Likely FNOL" for a person to confirm when no document is typed FNOL."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

VERSION = "fnol-v1"
HEAD_LINES = 12  # a page's title area
OPEN_LINES = 4  # a page "opens" with a title in its first lines
FIRST_PAGES = 2  # a document's first notice is on its first pages
STRONG = 4.0  # the page wording names a first notice: overrides the model's type
LIKELY = 2.5  # a keyword prior for the classifier, and the bar for the claim-level proposal
INSIDE_FIELDS = 4  # pages inside another document need a title and at least this many loss-notice fields

# titles that name a first notice of loss: (pattern, weight, name); the best one counts
TITLES = [(re.compile(p, re.I), w, n) for p, w, n in [
    (r"property\s+loss\s+notice", 3.0, "property loss notice"),
    (r"\bacord\s*(?:form\s*)?1\b(?![\d/])", 3.0, "ACORD 1"),
    (r"first\s+notice\s+of\s+(?:loss|claim)|\bfnol\b", 3.0, "first notice of loss"),
    (r"\bnotice\s+of\s+(?:loss|claim|occurrence)\b|\bloss\s+notice\b|\bclaim\s+notice\b", 2.0, "notice of loss"),
    (r"\b(?:loss|claim|incident)\s+(?:report|notification|intake|submission)\b(?!\s*(?:number|no\b|#))", 1.5, "loss report"),
    (r"\bnew\s+(?:property\s+)?(?:loss|claim)\b", 1.5, "new claim"),
]]
# fields of a loss notice; each distinct one counts once, wherever it is on the pages read
FIELDS = [(re.compile(p, re.I), n) for p, n in [
    (r"date\s+(?:and\s+time\s+)?of\s+(?:the\s+)?loss|loss\s+date", "date of loss"),
    (r"time\s+of\s+(?:the\s+)?loss|date\s+of\s+loss\s+(?:and|&)\s+time|loss\s+time", "time of loss"),
    (r"kind\s+of\s+loss|type\s+of\s+(?:loss|claim)|loss\s+type", "kind of loss"),
    (r"description\s+of\s+(?:the\s+)?(?:loss|damage|occurrence|incident)|loss\s+description|describe\s+(?:the\s+)?(?:loss|damage|incident)",
     "loss description"),
    (r"cause\s+of\s+(?:the\s+)?loss|loss\s+cause", "cause of loss"),
    (r"location\s+of\s+(?:the\s+)?(?:loss|damage|occurrence)|loss\s+(?:location|address)", "loss location"),
    (r"reported\s+by|caller\s+name|reporter\s+name", "reported by"),
    (r"date\s+reported|reported\s+(?:to|on|date)|report\s+date|date\s+of\s+report", "date reported"),
    (r"police\s+or\s+fire|authorit(?:y|ies)\s+contacted|police\s+report\s+(?:number|no|#)", "authorities"),
    (r"contact\s+(?:person|name|phone)|insured'?s?\s+contact|best\s+(?:time|number)\s+to\s+(?:call|contact|reach)", "contact"),
]]
FIELD_WEIGHT, FIELD_CAP = 0.5, 3.0
# an email or letter that reports the loss: the first person, or a request (never "to report a claim, call ...")
REPORTING = [re.compile(p, re.I) for p in [
    r"\b(?:i|we)(?:'d|'re|'m|\s+would|\s+wish|\s+want|\s+need|\s+are|\s+am)?\s+(?:like\s+to\s+|writing\s+to\s+|calling\s+to\s+)?"
    r"(?:report|reporting|submit|submitting|file|filing|open|opening)\s+(?:a\s+|an\s+|the\s+|this\s+|our\s+)?(?:new\s+)?"
    r"(?:property\s+)?(?:claim|loss)\b",
    r"\bplease\s+(?:open|set\s+up|create|start|file)\s+(?:a\s+|an\s+)?(?:new\s+)?claim\b",
    r"\b(?:this\s+(?:email|e-mail|letter|message)\s+is|we\s+are|i\s+am)\s+(?:to\s+)?(?:notify|notifying|inform|informing|advise|advising)\s+"
    r"(?:you\s+)?(?:of|about|that)\b",
    r"\bfirst\s+notice\s+of\s+(?:a|the|this|our)\s+(?:loss|claim)\b",
]]
REPORTING_WEIGHT, REPORTING_CAP = 1.5, 3.0
# headings of other documents
NEGATIVE = [(re.compile(p, re.I), n) for p, n in [
    (r"\bestimate\b|\bquotation\b|\bproposal\b|scope\s+of\s+(?:work|repairs?)", "estimate"),
    (r"\binvoice\b|\bbill\s+to\b|amount\s+due|balance\s+due", "invoice"),
    (r"inspection\s+report|field\s+inspection|adjuster'?s?\s+report|(?:status|preliminary|interim|final)\s+report|"
     r"report\s+of\s+(?:findings|inspection)", "report"),
    (r"declarations|policy\s+(?:form|jacket|conditions)|coverage\s+form|\bendorsement\b|commercial\s+property\s+policy|"
     r"loss\s+conditions", "policy"),
    (r"engineer|structural\s+(?:assessment|evaluation|report)", "engineering"),
    (r"proof\s+of\s+loss|loss\s+runs?\b|reservation\s+of\s+rights|acknowledg(?:e|ement|ment|ing)\b|payment\s+advice|"
     r"remittance|statement\s+of\s+values|certificate\s+of\s+(?:insurance|completion)", "other document"),
]]
NEGATIVE_WEIGHT = 3.0
SUBJECT = re.compile(r"^\s*(?:(?:subject|re|fwd?|fw)\s*:|email\s+-)\s*", re.I)
SKIP = re.compile(r"^\s*(?:attachments?\s*\(\d+\)\s*:|inline images not filed)", re.I)  # an email copy's attachment list
FIELD_ROW = re.compile(r"^[^:]{1,60}:\s*\S")  # "label: value"
DATE = re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+\d{1,2},?\s+\d{4}\b",
                  re.I)


@dataclass
class Score:
    score: float
    level: str | None  # "strong" | "likely" | None
    title: str | None = None
    title_page: int | None = None
    fields: list[str] = field(default_factory=list)
    reporting: int = 0
    negative: list[str] = field(default_factory=list)
    pages: list[int] = field(default_factory=list)  # the pages that carry the cues (real page numbers)
    lines: list[str] = field(default_factory=list)  # line ids of the title and field cues, for citations
    opens: bool = False  # the title is in the first lines of its page

    def reason(self) -> str:
        parts = []
        if self.title:
            parts.append(f'the title "{self.title}"')
        if self.reporting:
            parts.append("wording that reports a new loss")
        if self.fields:
            parts.append(f"{len(self.fields)} loss-notice field(s) ({', '.join(self.fields[:4])})")
        if self.negative:
            parts.append(f"but a {self.negative[0]} heading")
        return ", ".join(parts) or "no first-notice wording"

    def view(self) -> dict:
        return {"version": VERSION, "score": round(self.score, 2), "level": self.level, "title": self.title,
                "fields": self.fields, "reporting": self.reporting, "negative": self.negative, "pages": self.pages,
                "lines": self.lines[:12], "reason": self.reason()}


def _words(s: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]+", s))


def title_like(text: str) -> tuple[bool, str]:
    """(the line can be a title, its text without an email subject prefix). Short lines and lines in capitals, but not
    "label: value" rows or dated lines; an email subject always can."""
    if SUBJECT.match(text):
        t = text
        while SUBJECT.match(t):
            t = SUBJECT.sub("", t, count=1)
        return _words(t) <= 16, t
    if FIELD_ROW.match(text) or DATE.search(text):
        return False, text
    letters = re.sub(r"[^A-Za-z]", "", text)
    upper = bool(letters) and sum(c.isupper() for c in letters) / len(letters) >= 0.7
    return _words(text) <= 8 or (upper and _words(text) <= 14), text


def score_pages(pages: list) -> Score:
    """Score the given pages together (a document's first pages, an email's body, or a page range)."""
    best_title, best_w, title_page, title_line, opens = None, 0.0, None, None, False
    fields: dict[str, tuple[int, str]] = {}
    negative: list[str] = []
    reporting, rep_pages = 0, set()
    for p in pages:
        k = 0  # the line's position among the page's lines that count (an email copy's attachment list does not)
        for line in getattr(p, "lines", None) or []:
            text = line.text or ""
            if SKIP.match(text):
                continue
            is_title, t = title_like(text) if k < HEAD_LINES else (False, text)
            for rx, w, name in TITLES:
                if rx.search(t):
                    w = w if is_title else 0.5  # named in a sentence or a field row: a hint, not a title
                    if w > best_w:
                        best_title, best_w, title_page, title_line = name, w, p.number, line.id
                        opens = is_title and k < OPEN_LINES
                    break
            if is_title:
                for rx, name in NEGATIVE:
                    if rx.search(t) and name not in negative:
                        negative.append(name)
            for rx, name in FIELDS:
                if name not in fields and rx.search(text):
                    fields[name] = (p.number, line.id)
            if any(rx.search(text) for rx in REPORTING):
                reporting += 1
                rep_pages.add(p.number)
            k += 1
    f_score = min(len(fields) * FIELD_WEIGHT, FIELD_CAP)
    r_score = min(reporting * REPORTING_WEIGHT, REPORTING_CAP)
    neg = NEGATIVE_WEIGHT + (len(negative) - 1) if negative else 0.0
    total = best_w + f_score + r_score - neg
    level = "strong" if total >= STRONG else "likely" if total >= LIKELY else None
    if level == "strong" and best_w < 1.5 and not reporting:  # fields alone never make a first notice certain
        level = "likely"
    if level == "likely" and negative:  # another document's heading: a report's section about the notice, not the notice
        level = None
    used = sorted(({title_page} if best_w >= 1.5 and title_page else set()) | rep_pages | {n for n, _ in fields.values()})
    lines = ([title_line] if best_w >= 1.5 and title_line else []) + [lid for _, lid in fields.values()]
    return Score(total, level, best_title if best_w >= 1.5 else None, title_page if best_w >= 1.5 else None,
                 list(fields), reporting, negative, used, lines, opens and best_w >= 1.5)


def opens_with_title(page) -> bool:
    """A first-notice title on a title-like line among the page's first OPEN_LINES lines."""
    k = 0
    for line in getattr(page, "lines", None) or []:
        text = line.text or ""
        if SKIP.match(text):
            continue
        if k >= OPEN_LINES:
            return False
        ok, t = title_like(text)
        if ok and any(w >= 1.5 and rx.search(t) for rx, w, _ in TITLES):
            return True
        k += 1
    return False


def score(doc, email: bool = False) -> Score:
    """A document's first pages; an email's whole body (its reading copy holds only the email: attachments are
    documents of their own and never count here)."""
    return score_pages(list(doc.pages if email else doc.pages[:FIRST_PAGES]))


def candidates(doc, email: bool = False) -> list[tuple[int, int, Score]]:
    """Where in one document a first notice may sit: (first page, last page, score), best first. The document's
    opening (its first pages, or an email's body) when it scores LIKELY or better; and pages further in that open with
    a first-notice title and carry at least INSIDE_FIELDS loss-notice fields (a notice filed inside a bigger PDF, not a
    report's section about the notice)."""
    out = []
    ps = list(doc.pages)
    if not ps:
        return out
    s = score(doc, email)
    if s.level:
        last = max([ps[0].number, *s.pages]) if email else ps[min(FIRST_PAGES, len(ps)) - 1].number
        out.append((ps[0].number, last, s))
    if not email:
        for i in range(FIRST_PAGES, len(ps)):
            if not opens_with_title(ps[i]):  # cheap: most pages of a long file stop here
                continue
            w = score_pages(ps[i:i + FIRST_PAGES])
            if w.level and w.opens and w.title_page == ps[i].number and len(w.fields) >= INSIDE_FIELDS:
                out.append((ps[i].number, ps[min(i + FIRST_PAGES, len(ps)) - 1].number, w))
    return sorted(out, key=lambda c: (-c[2].score, c[0]))
