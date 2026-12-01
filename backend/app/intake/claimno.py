"""Claim-number detection (PRD v2.1 §7.1 / §7.2): where an email or a file names a claim.

A claim number is only trusted from a controlled pattern (CLM-12345) or a number the claims table already knows
("claim no. 78500" counts only when CLM-78500 exists): a weak text match alone never ties a document to a claim.
Sources are ranked subject > filename > body > attachment text; every candidate says where it was found."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable

RANK = {"subject": 0, "filename": 1, "body": 2, "attachment": 3}
STRONG = re.compile(r"(?<![A-Za-z0-9])CLM[-_ ]?(\d{4,6})(?!\d)", re.I)
WEAK = re.compile(r"(?:claim|clm)\s*(?:no\.?|number|num\.?|#|id)?\s*[:#]?\s*(\d{5,6})(?!\d)", re.I)
FORMAT = re.compile(r"^[A-Z0-9][A-Z0-9\-]{3,38}$")


def normalise(raw: str) -> str:
    """What a person typed in the Claim Number box, in the app's form (CLM-78452)."""
    s = re.sub(r"\s+", "", (raw or "").strip().upper())
    m = re.fullmatch(r"CLM[-_]?(\d{4,6})", s)
    return f"CLM-{m.group(1)}" if m else s


def valid_format(claim_id: str) -> bool:
    return bool(FORMAT.match(claim_id or ""))


def scan(text: str, known: Callable[[str], bool]) -> list[str]:
    """Claim numbers in one piece of text, in order of appearance, once each."""
    found: list[str] = []
    for m in STRONG.finditer(text or ""):
        cid = f"CLM-{m.group(1)}"
        if cid not in found:
            found.append(cid)
    for m in WEAK.finditer(text or ""):
        cid = f"CLM-{m.group(1)}"
        if cid not in found and known(cid):
            found.append(cid)
    return found


def find(sources: Iterable[tuple[str, str]], known: Callable[[str], bool]) -> list[dict]:
    """`sources`: (where, text) with where in RANK. One candidate per claim number:
    {claim_id, where (best-ranked place), also (other places), known}; best-ranked first."""
    places: dict[str, set[str]] = {}
    for where, text in sources:
        for cid in scan(text, known):
            places.setdefault(cid, set()).add(where)
    out = []
    for cid, w in places.items():
        first = min(w, key=RANK.__getitem__)
        out.append({"claim_id": cid, "where": first, "also": sorted(w - {first}, key=RANK.__getitem__),
                    "known": bool(known(cid))})
    return sorted(out, key=lambda c: (RANK[c["where"]], c["claim_id"]))


def decide(cands: list[dict]) -> tuple[str | None, str | None]:
    """(claim_id, None) when exactly one claim number is named and the system knows it; otherwise (None, why)."""
    if not cands:
        return None, "No claim number found"
    if len(cands) > 1:
        return None, "Several claim numbers found: " + ", ".join(c["claim_id"] for c in cands)
    c = cands[0]
    if not c["known"]:
        return None, f"{c['claim_id']} is not in the system yet"
    return c["claim_id"], None


def pdf_text(data: bytes, pages: int = 2, limit: int = 4000) -> str:
    """The text layer of the first pages of a PDF (no OCR, no model); empty for anything else."""
    if not data.startswith(b"%PDF"):
        return ""
    try:
        import fitz  # PyMuPDF

        with fitz.open(stream=data, filetype="pdf") as doc:
            return "\n".join(doc[i].get_text() for i in range(min(pages, len(doc))))[:limit]
    except Exception:  # noqa: BLE001  (unreadable PDF: the pipeline reports it)
        return ""
