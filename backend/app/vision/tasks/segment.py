"""Split a long file into the documents it holds (segment-v1).

A claim file is often one PDF that holds several documents: a notice of loss, the policy and its forms, an estimate,
invoices, letters. Rules on the page profiles find where a new document starts; each part is labelled by the wording
on its pages or, when that cannot tell, by the classifier; neighbouring parts that belong together (a policy's forms,
pages with no type of their own such as photo sheets) are joined. The result is a proposal: the file's pages never
change, each part becomes a child document over a page range, and a reviewer can undo it ("treat as one document").
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from app.vision.document import DocContent
from app.vision.profile import PageProfile

PROMPT_VERSION = "segment-v1"
MIN_PAGES = 6  # shorter files are never split
JOIN = {"policy", "other"}  # a part of these types joins a neighbour (policy: of the same type; other: any)
FAMILY_SHARE = 0.6  # a part whose pages carry one type's wording on >= 60% of them is labelled without a model call
MAX_MODEL_LABELS = 12  # classifier calls for parts the rules cannot label; beyond that a part is "other" for review
TITLE_WORDS = 8  # a title line is short


@dataclass
class Part:
    start: int  # original page numbers, inclusive
    end: int
    reason: str  # why a new document starts here
    doc_type: str | None = None
    confidence: float = 0.0
    how: str = ""  # family | model | pages | capped
    result: dict | None = None  # the classifier's result when the model labelled this part on its own
    joined: list[str] = field(default_factory=list)  # reasons of the parts folded into this one

    @property
    def pages(self) -> int:
        return self.end - self.start + 1

    def to_dict(self) -> dict:
        return {"pages": [self.start, self.end], "reason": self.reason, "doc_type": self.doc_type,
                "confidence": round(self.confidence, 3), "how": self.how, "joined": self.joined}


def _veto(p: PageProfile) -> bool:
    """A page that says it is page 2+ of something is never the first page of a new document."""
    return bool((p.page_of and p.page_of[0] > 1) or (p.page_no and p.page_no > 1))


def _opens(p: PageProfile) -> str | None:
    """What kind of opening a part's first page has: a document title, or an email / letter."""
    if p.title_type:
        return p.title_type
    if p.email:
        return "email"
    if p.letter:
        return "letter"
    return None


def _new_id(p: PageProfile, seen: dict[str, str]) -> bool:
    """The page carries the same kind of number as the part so far, with another value (INV-C-2210 then INV-C-2216,
    version 1 then 2). A page without numbers is no evidence either way."""
    return any(label in seen and seen[label] != value for label, value in p.ids)


def boundaries(pp: list[PageProfile]) -> list[tuple[int, str]]:
    """(index of the first page of each part, reason). Only firm signals start a part."""
    if not pp:
        return []
    cuts = [(0, "start")]
    cur, first, seen = _opens(pp[0]), pp[0], dict(pp[0].ids)
    for i in range(1, len(pp)):
        p, q = pp[i], pp[i - 1]
        reason = None
        if p.page_of and p.page_of[0] == 1:
            reason = "page 1 of N"
        elif p.page_no == 1:
            reason = "page 1"
        elif p.sig and p.sig == first.sig:
            reason = "repeat"  # the part's first page again: the same document filed a second time
        elif _veto(p):
            reason = None
        elif p.email and not (q.email and p.head == q.head):
            reason = "email"
        elif p.title_type and p.title_type != cur and p.head != q.head and p.kind in ("text", "scan"):
            reason = "title"
        elif _new_id(p, seen):
            reason = "new id"
        elif p.letter and not q.letter and p.head != q.head:
            reason = "letter"
        if reason:
            cuts.append((i, reason))
            cur, first, seen = _opens(p), p, dict(p.ids)
        else:
            for label, value in p.ids:
                seen.setdefault(label, value)
    return cuts


def _family_label(pp: list[PageProfile]) -> str | None:
    counts: dict[str, int] = {}
    for p in pp:
        if p.family:
            counts[p.family] = counts.get(p.family, 0) + 1
    if not counts:
        return None
    best = max(counts, key=counts.get)
    ranked = sorted(counts.values(), reverse=True)
    if counts[best] >= FAMILY_SHARE * len(pp) and (len(ranked) < 2 or ranked[0] > ranked[1]):
        return best
    return None


def label(parts: list[Part], doc: DocContent, pp: list[PageProfile], classify_fn: Callable[[DocContent], dict]) -> int:
    """Label every part in place. Returns the number of classifier calls made."""
    calls = 0
    idx = {p.number: i for i, p in enumerate(doc.pages)}
    for part in parts:
        mine = pp[idx[part.start]: idx[part.end] + 1]
        if all(p.kind in ("photo", "blank") for p in mine):
            part.doc_type, part.confidence, part.how = "other", 0.8, "pages"
            continue
        fam = _family_label(mine)
        if fam:
            part.doc_type, part.confidence, part.how = fam, 0.8, "family"
            continue
        if calls >= MAX_MODEL_LABELS:
            part.doc_type, part.confidence, part.how = "other", 0.4, "capped"
            continue
        sub = DocContent(doc.kind, doc.pages[idx[part.start]: idx[part.end] + 1])
        r = classify_fn(sub)
        calls += 1
        t = r.get("doc_type") or "other"
        part.doc_type, part.confidence, part.how, part.result = ("other" if t == "photo" else t), float(r.get("confidence") or 0), "model", r
    return calls


def join(parts: list[Part]) -> list[Part]:
    """Fold a part with no type of its own ("other") into the one before it (a leading one into the next), and a
    policy part into a neighbouring policy part (forms and endorsements). Parts of other types stay apart."""
    out: list[Part] = []
    for p in parts:
        prev = out[-1] if out else None
        if prev and (p.doc_type == "other" or (p.doc_type in JOIN and p.doc_type == prev.doc_type)):
            prev.end = p.end
            prev.joined.append(f"{p.reason}:{p.doc_type}")
            prev.result = None if p.doc_type != "other" else prev.result
            continue
        if prev and prev.doc_type == "other" and len(out) == 1:  # a leading cover / blank part opens the next one
            p.joined = [f"{prev.reason}:other", *prev.joined]
            p.start, p.reason, p.result = prev.start, prev.reason, None
            out[-1] = p
            continue
        out.append(p)
    return out


def plan(doc: DocContent, pp: list[PageProfile], classify_fn: Callable[[DocContent], dict]) -> dict:
    """{"parts": [Part, ...], "raw": n, "calls": n}. One part means: keep the file as one document."""
    if doc.kind != "pdf" or len(doc.pages) < MIN_PAGES:
        return {"parts": [], "raw": 0, "calls": 0}
    cuts = boundaries(pp)
    nums = [p.number for p in doc.pages]
    parts = []
    for k, (i, reason) in enumerate(cuts):
        j = cuts[k + 1][0] - 1 if k + 1 < len(cuts) else len(nums) - 1
        parts.append(Part(nums[i], nums[j], reason))
    if len(parts) < 2:
        return {"parts": parts, "raw": len(parts), "calls": 0}
    calls = label(parts, doc, pp, classify_fn)
    joined = join(parts)
    return {"parts": joined, "raw": len(parts), "calls": calls}
