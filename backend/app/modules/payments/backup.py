"""context-v1 (6 Dec 2026): what an invoice's lines and its backup really are, read from the printed pages (rules only).

CLM-90010's invoice 134281 ($47,653.74) carries its backup in the same file: a repair scope, job 671281, whose pages
print DESCRIPTION and QTY and no price. The reader wrote an amount on 24 of the 63 lines it read, made from the
quantities (2.00 DA -> 4.00, 8.00 EA -> 64.00); the total check added those up to $2,074.32 and flagged a $45,579.42
mismatch. The scope's last page prints "Grand Total $47,653.74", the invoice's own total. And the one priced estimate on
file is another job (00671198_MIT, the dry-out), so the "not in the estimate" and quantity flags compared the repairs
with the drying.

- `Pages`: a file's printed lines, its table header rows ("DESCRIPTION | QTY | REMOVE | REPLACE | TAX | TOTAL") and its
  printed totals ("Grand Total", "Total Bill Amount", "Line Item Totals", ...).
- `priced(line)`: whether the table a line was read from prints a money column. A line under "DESCRIPTION | QTY" has
  no printed amount, so whatever amount was read for it is not money (the stored reading is kept as read).
- `total_check`: the invoice total against, in order, the lines on the pages that print it, all its priced lines, and
  its backup's printed total (equal, or equal after the invoice page's own printed adjustments: a discount, a tax, a
  retainage). A quantity-only backup is tied to its printed grand total. A mismatch is raised only when the lines are
  money, all read and found where they are printed; otherwise the check says plainly that it can't add them up.
- `job_ids` / `same_job`: the job an invoice and an estimate print (job number, estimate name, project, contract), and
  whether they are the same work: an id in common, else the share of the invoice's lines the estimate prints word for
  word.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from decimal import Decimal
from itertools import combinations

from sqlalchemy.orm import Session

from app.models import Document

VERSION = "context-v1.1"
TOL = Decimal("1.00")
D0 = Decimal("0")


def on() -> bool:
    """INVOICE_CONTEXT=on (backend/.env): the invoice checks use this module. Off by default, so a restart of the
    live server does not change its checks before the user says so."""
    return os.environ.get("INVOICE_CONTEXT", "off").strip().lower() in ("on", "1", "true", "yes")

# ---------------------------------------------------------------- printed amounts
_AMOUNT = re.compile(r"(\()?\s*(-)?\s*\$?\s*(-)?(\d{1,3}(?:,\d{3})+(?:\.\d{2})?|\d+\.\d{2})(?!\d)\s*(\))?")


def amounts(text: str | None) -> list[Decimal]:
    """The money amounts a printed line carries, signed: "(10,162.45)" and "-52,937.07" are negative. Plain integers
    ("12", "2026") are not amounts; "1,800" is (it has a thousands comma)."""
    out = []
    for m in _AMOUNT.finditer(text or ""):
        v = Decimal(m.group(4).replace(",", ""))
        neg = bool(m.group(2) or m.group(3) or (m.group(1) and m.group(5)))
        out.append(-v if neg else v)
    return out


# ---------------------------------------------------------------- table headers
_DESC = re.compile(r"^(?:item\s+)?description(?:\s+of\s+work)?$|^item(?:\s+description)?$|^description$|^work\s+description$", re.I)
_QTY = re.compile(r"^(?:qty|quantity|quan\.?|units?|hours|hrs|qty\.?)$", re.I)
_MONEY = re.compile(r"price|rate|amount|total|cost|replace|remove|\brcv\b|\bacv\b|value|ext\.?$|extension|subtotal|"
                    r"deprec|gross\s+loss|\btax\b|o\s*&\s*p", re.I)


def head_cells(text: str | None) -> list[str] | None:
    """The cells of a table header row, or None: every cell is a short word with no digit, one names the description
    and another a quantity or an amount."""
    cells = [c.strip() for c in (text or "").split("|") if c.strip()]
    if len(cells) < 2 or any(len(c) > 40 or re.search(r"\d", c) for c in cells):
        return None
    desc = [i for i, c in enumerate(cells) if _DESC.search(c)]
    if not desc:
        return None
    rest = [c for i, c in enumerate(cells) if i not in desc]
    if not any(_QTY.search(c) or _MONEY.search(c) for c in rest):
        return None
    return cells


def head_priced(cells: list[str]) -> bool:
    return any(_MONEY.search(c) and not _DESC.search(c) for c in cells)


# ---------------------------------------------------------------- printed totals
_TOTAL = [  # (rank, label): the lower the rank, the more it is the whole document's total
    (0, re.compile(r"\bgrand\s+totals?\b", re.I)),
    (1, re.compile(r"\btotal\s+bill(?:ed)?\s+amount\b|\binvoice\s+total\b|\btotal\s+invoice\b", re.I)),
    (2, re.compile(r"\bline\s+item\s+totals?\b", re.I)),
    (3, re.compile(r"\b(?:total|amount|balance|current\s+payment)\s+due\b|\btotal\s+completed\b|\bcontract\s+sum\b", re.I)),
    (4, re.compile(r"\bnet\s+claim\b|\breplacement\s+cost\s+value\b", re.I)),
    (5, re.compile(r"\btotals?\b", re.I)),
]


@dataclass
class Printed:
    page: int
    line: str  # line id
    label: str
    rank: int
    values: list[Decimal]
    text: str
    bbox: list | None = None

    def ref(self, doc_id: str) -> dict:
        r = {"document_id": doc_id, "page": self.page, "lines": [self.line]}
        if self.bbox:
            r["bbox"] = self.bbox
        return r


def _total_label(text: str) -> tuple[int, str] | None:
    for rank, rx in _TOTAL:
        m = rx.search(text)
        if m:
            return rank, m.group(0)
    return None


# ---------------------------------------------------------------- a file's printed pages
@dataclass
class Pages:
    """A document's printed lines (a segment's pages from its parent, by their real numbers), read once."""
    doc: Document
    lines: dict[int, list[dict]] = field(default_factory=dict)  # page -> lines in order
    where: dict[str, tuple[int, int]] = field(default_factory=dict)  # line id -> (page, index)
    heads: dict[int, list[tuple[int, bool]]] = field(default_factory=dict)  # page -> [(index, priced)]

    @classmethod
    def of(cls, db: Session, doc: Document) -> "Pages":
        from app.services.docs import pages_of

        return cls.from_lines(doc, {pg.number: pg.lines or [] for pg in pages_of(db, doc)})

    @classmethod
    def from_lines(cls, doc: Document | None, pages: dict[int, list]) -> "Pages":
        """From each page's stored lines ({id, text, ...}), in page order."""
        p = cls(doc)
        for number, raw in pages.items():
            ls = [ln for ln in raw if isinstance(ln, dict)]
            p.lines[number] = ls
            for i, ln in enumerate(ls):
                if ln.get("id"):
                    p.where[ln["id"]] = (number, i)
                cells = head_cells(ln.get("text"))
                if cells:
                    p.heads.setdefault(number, []).append((i, head_priced(cells)))
        return p

    def text(self, page: int) -> str:
        return "\n".join(ln.get("text") or "" for ln in self.lines.get(page, []))

    def head_for(self, page: int, index: int) -> bool | None:
        """Whether the table a line on `page` at `index` sits in prints a money column: the last header above it on
        the page, else the last header of an earlier page (a table runs on). None: no header found."""
        hs = [pr for i, pr in self.heads.get(page, []) if i <= index]
        if hs:
            return hs[-1]
        for pg in sorted((n for n in self.heads if n < page), reverse=True):
            return self.heads[pg][-1][1]
        return None

    def priced(self, refs: list | None) -> bool | None:
        """Whether a read line's own table prints a money column, from the first printed line it cites."""
        for r in refs or []:
            if not isinstance(r, dict):
                continue
            for lid in r.get("lines") or []:
                w = self.where.get(lid)
                if w:
                    return self.head_for(*w)
            pg = r.get("page")
            if pg in self.lines and self.heads.get(pg):
                return self.heads[pg][0][1]
        return None

    def totals(self) -> list[Printed]:
        """Every printed total line with its amounts ("Total Bill Amount" whose amount sits on the next line counts)."""
        out = []
        for pg, ls in self.lines.items():
            for i, ln in enumerate(ls):
                t = ln.get("text") or ""
                lab = _total_label(t)
                if not lab:
                    continue
                vals = amounts(t)
                if not vals and i + 1 < len(ls):
                    nxt = ls[i + 1].get("text") or ""
                    if re.fullmatch(r"\s*\(?-?\$?\s*[\d,]+\.\d{2}\)?\s*", nxt):
                        vals = amounts(nxt)
                if vals:
                    out.append(Printed(pg, ln.get("id") or "", lab[1], lab[0], vals, t, ln.get("bbox")))
        return out

    def pages_printing(self, value: Decimal) -> set[int]:
        return {pg for pg, ls in self.lines.items() if any(abs(abs(a) - value) <= Decimal("0.005")
                                                          for ln in ls for a in amounts(ln.get("text")))}

    def amounts_on(self, pages: set[int]) -> list[Decimal]:
        return [a for pg in pages for ln in self.lines.get(pg, []) for a in amounts(ln.get("text"))]

    def unread_on(self, pages: set[int], carried: list[Decimal], total: Decimal) -> list[tuple[Decimal, str]]:
        """Positive amounts printed on these pages in a labelled row ("Overhead | 48,721.32") that no read line carries
        and that are not the total itself: (amount, the row's label). Each amount once."""
        out: dict[Decimal, str] = {}
        for pg in sorted(pages):
            for ln in self.lines.get(pg, []):
                t = ln.get("text") or ""
                label = re.split(r"\s*\|\s*|\$|\d", t, maxsplit=1)[0].strip(" :-")
                if not re.search(r"[A-Za-z]{3}", label):
                    continue
                for a in amounts(t):
                    if a <= 0 or abs(a - abs(total)) <= TOL or any(abs(a - abs(c)) <= TOL for c in carried if c is not None):
                        continue
                    out.setdefault(a, label[:40])
        return list(out.items())

    def numbered(self) -> set[int]:
        """The line numbers a numbered scope prints ("300. Negative air fan ...") on its table pages."""
        out = set()
        for pg, ls in self.lines.items():
            if not self.heads.get(pg) and not any(n < pg for n in self.heads):
                continue
            for ln in ls:
                m = re.match(r"\s*(\d{1,4})\.\s+[A-Za-z]", ln.get("text") or "")
                if m:
                    out.add(int(m.group(1)))
        return out


def line_page(l: dict) -> int | None:
    for r in l.get("refs") or []:
        if isinstance(r, dict) and r.get("page") is not None:
            return r["page"]
    return None


def line_number(l: dict) -> int | None:
    m = re.match(r"\s*(\d{1,4})\.\s", l.get("description") or "") or re.fullmatch(r"\s*(\d{1,4})\s*", l.get("code") or "")
    return int(m.group(1)) if m else None


RELIABLE = {"verified", "cited"}  # an amount found where its line points; "relocated" is a number found elsewhere


# ---------------------------------------------------------------- the invoice total check
def _signed_combo(target: Decimal, pool: list[Decimal]) -> tuple[Decimal, ...] | None:
    """One or two printed amounts that, with a sign each, make `target`: the invoice page's own adjustments between
    its backup's total and the invoice total (a discount and a tax; a retainage)."""
    pool = [a for a in dict.fromkeys(abs(x) for x in pool) if a > 0][:40]
    for a in pool:
        for s in (a, -a):
            if abs(s - target) <= TOL:
                return (s,)
    for a, b in combinations(pool, 2):
        for s1 in (a, -a):
            for s2 in (b, -b):
                if abs(s1 + s2 - target) <= TOL:
                    return (s1, s2)
    return None


def total_check(pages: Pages | None, total: Decimal | None, lines: list[dict], total_refs: list | None = None) -> dict:
    """The invoice total against its lines and its backup. `lines`: the invoice's lines as financial.invoices() gives
    them, each with "priced" (False: read under a quantity-only header, its amount set aside) and "total_status".

    Returns {"ok": True | False | None, "basis", "label" (what the total was compared with), "compared" (that figure),
    "lines_total" (the priced lines' sum), "reason", "backup" ({page, label, value, refs} or None), "adjustments",
    "unpriced", "unreliable", "printed_lines", "read_lines"}. ok None: it can't be checked, and `reason` says why."""
    priced = [l for l in lines if l.get("total") is not None]
    unpriced = [l for l in lines if l.get("priced") is False]
    lt = sum((l["total"] for l in priced), D0)
    out = {"ok": None, "basis": None, "label": None, "compared": None, "lines_total": lt, "reason": None, "backup": None,
           "adjustments": [], "unpriced": len(unpriced), "unreliable": 0, "printed_lines": None, "read_lines": len(lines),
           "version": VERSION}
    if total is None:
        out["reason"] = "No printed invoice total was read."
        return out
    if not lines and pages is None:
        out["reason"] = "No line was read."
        return out
    # the invoice's own page: where its total was read (else the first page printing it). A backup's grand total may
    # print the same figure further on (CLM-90010 p21), so pages printing it are not all the invoice's own
    tpages = {r.get("page") for r in total_refs or [] if isinstance(r, dict) and r.get("page") is not None}
    if not tpages and pages is not None:
        tpages = set(sorted(pages.pages_printing(abs(total)))[:1])

    def done(ok, basis, label, compared, reason=None, backup=None, adj=()):
        out.update(ok=ok, basis=basis, label=label, compared=compared, reason=reason, backup=backup,
                   adjustments=[str(a) for a in adj])
        return out

    # the total's own printed row read as a line ("TOTAL | $245,229.30", invoice 35081 row 20) is not a charge
    tlines = {x for r in total_refs or [] if isinstance(r, dict) for x in r.get("lines") or []}
    if tlines:
        priced = [l for l in priced if not tlines & {x for r in l.get("refs") or [] for x in r.get("lines") or []}]
        lt = sum((l["total"] for l in priced), D0)
        out["lines_total"] = lt
    # a) the lines on the page(s) that print the total; b) every priced line
    own = [l for l in priced if line_page(l) in tpages]
    own_sum = sum((l["total"] for l in own), D0)
    if own and abs(own_sum - total) <= TOL and len(own) < len(priced):
        return done(True, "lines_on_page", f"The {len(own)} lines on the invoice page add up to", own_sum)
    if priced and abs(lt - total) <= TOL:
        return done(True, "lines", f"{len(priced)} lines add up to", lt)
    # a') the invoice page's lines plus one amount it prints that no read line carries (an Overhead row the line
    # filter set aside, 35081 p38): the printed page adds up, the reading left a row out (context-v1.1)
    if own and pages is not None:
        gap = total - own_sum
        for v, text in pages.unread_on(tpages, [l["total"] for l in own], total):
            if gap > 0 and abs(v - gap) <= TOL:
                return done(True, "lines_on_page_plus_printed",
                            f"The {len(own)} lines on the invoice page and its printed {text} ({v:,.2f}) add up to",
                            own_sum + v)
    # c) the backup's own printed total: equal, or equal after the invoice page's printed adjustments
    if pages is not None:
        backups = sorted((t for t in pages.totals() if t.page not in tpages), key=lambda t: (t.rank, -t.page))
        for t in backups:
            for v in t.values:
                if v > 0 and abs(v - total) <= TOL:
                    return done(True, "backup", f"{t.label.strip().capitalize()} on its backup, page {t.page}", v,
                                backup={"page": t.page, "label": t.label, "value": str(v), "refs": [t.ref(pages.doc.id)]})
        on_page = pages.amounts_on(tpages)
        for t in backups:
            if t.rank > 4:
                continue
            for v in t.values:
                if not (v > 0 and total / 2 <= v <= total * 2) or not any(abs(abs(a) - v) <= TOL for a in on_page):
                    continue
                pool = [a for a in on_page if abs(abs(a) - v) > TOL and abs(abs(a) - abs(total)) > TOL]
                combo = _signed_combo(total - v, pool)
                if combo:
                    return done(True, "backup_adjusted", f"{t.label.strip().capitalize()} on its backup, page {t.page}", v,
                                backup={"page": t.page, "label": t.label, "value": str(v), "refs": [t.ref(pages.doc.id)]},
                                adj=combo)
    # d) a quantity-only backup: its printed grand total is what the invoice bills
    if unpriced and not priced:
        last = max((line_page(l) or 0 for l in unpriced), default=0)
        cands = sorted((t for t in (pages.totals() if pages else []) if t.page >= last and t.rank <= 4 and t.page not in tpages),
                       key=lambda t: (t.rank, t.page))
        if cands:
            t = cands[0]
            v = max(t.values, key=abs)
            return done(False, "backup_differs", f"{t.label.strip().capitalize()} on its backup, page {t.page}", v,
                        reason=f"Its lines print quantities only; their backup's {t.label.strip().lower()} differs from the invoice total.",
                        backup={"page": t.page, "label": t.label, "value": str(v), "refs": [t.ref(pages.doc.id)]})
        return done(None, "unpriced", None, None,
                    reason=f"Its {len(unpriced)} lines print quantities only, with no price, and no printed total of "
                           f"theirs was found, so they can't be added up against the invoice total.")
    # e) lines that are not all money, not all read, or not found where they are printed: no mismatch can be shown
    unreliable = [l for l in priced if l.get("total_status") not in RELIABLE]
    out["unreliable"] = len(unreliable)
    printed = pages.numbered() if pages else set()
    read = {n for n in (line_number(l) for l in lines) if n is not None}
    if len(printed) >= 5:
        out["printed_lines"] = len(printed)
    why = []
    if unpriced:
        why.append(f"{len(unpriced)} of its lines print quantities only")
    if len(printed) >= 5 and len(read & printed) < 0.95 * len(printed):
        why.append(f"only {len(read & printed)} of its {len(printed)} numbered lines were read")
    if priced and len(unreliable) > 0.1 * len(priced):
        why.append(f"{len(unreliable)} of its {len(priced)} line amounts were not found where the lines are printed")
    if not priced:
        why.append("no line amount was read")
    if why:
        return done(None, "incomplete", f"{len(priced)} lines add up to" if priced else None, lt if priced else None,
                    reason="Its lines can't be added up against the invoice total: " + "; ".join(why) + ".")
    return done(False, "lines", f"{len(priced)} lines add up to", lt)


# ---------------------------------------------------------------- which job a document is for
_ID_LABEL = re.compile(
    r"\b(?:job(?:\s*(?:number|no\.?|#))?|estimate(?:\s*(?:name|number|no\.?|#))?|project(?:\s*(?:number|no\.?|#))?|"
    r"contract(?:\s*(?:number|no\.?|#))?)\s*(?::|#)\s*\|?\s*([A-Za-z0-9][^|]{1,70})", re.I)
_ID_BARE = re.compile(r"\b(?:job|project|contract)\s*(?:no\.?|number|#)?\s*(\d{5,})\b", re.I)
_FOOTER = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9_\-]{3,40})\s*\|\s*\d{1,2}/\d{1,2}/\d{2,4}\s*\|\s*Page:?\s*\d+\s*$", re.I)
_DATEISH = re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$|^(19|20)\d{2}$")


def norm_id(s: str | None) -> str | None:
    t = re.sub(r"[^A-Z0-9]", "", (s or "").upper()).lstrip("0")
    if len(t) < 4 or _DATEISH.match(s or "") or not re.search(r"\d", t) and len(t) < 6:
        return None
    return t


def _ids_in(text: str) -> list[str]:
    out = []
    for m in _ID_LABEL.finditer(text):
        val = m.group(1).strip()
        toks = [val] + val.split()  # "4220114803 FreeholdRacewayMall-AzariaBridal(9/9/25)IR": the number and the name
        for t in toks[:3]:
            t = re.split(r"\(|\s{2,}", t)[0]
            n = norm_id(t)
            if n:
                out.append(n)
    for m in _ID_BARE.finditer(text):
        n = norm_id(m.group(1))
        if n:
            out.append(n)
    return out


def job_ids(pages: Pages | None, fields: dict | None = None, skip: set[str] | None = None) -> list[str]:
    """The job numbers, estimate names, project and contract numbers a document prints, normalized (upper case,
    letters and digits, no leading zeros), plus a field the reader read (an invoice's `reference`, an estimate's
    `estimate_id`). `skip`: ids that say nothing about the job (the invoice's own number, the claim number)."""
    out: list[str] = []
    for k in ("reference", "estimate_id", "job_number"):
        v = ((fields or {}).get(k) or {}).get("value")
        n = norm_id(str(v)) if v else None
        if n:
            out.append(n)
    if pages is not None:
        for ls in pages.lines.values():
            for ln in ls:
                t = ln.get("text") or ""
                out += _ids_in(t)
                m = _FOOTER.match(t)
                if m:
                    n = norm_id(m.group(1))
                    if n:
                        out.append(n)
    skip = {s for s in (norm_id(x) for x in skip or ()) if s}
    # a claim or policy number is printed on every document of the claim, so it never tells two jobs apart; nor does a
    # reference that carries it ("CLM-78452 / Policy PN-456721", context-v1.1)
    return [x for x in dict.fromkeys(out) if not any(x == k or (len(k) >= 6 and k in x) for k in skip)]


def ids_match(a: str, b: str) -> bool:
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short) >= 6 and long_.startswith(short)


def _desc_key(s: str | None) -> str:
    s = re.sub(r"^\s*\d{1,4}\.\s+", "", s or "")
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def same_work_share(inv_lines: list[dict], est_lines: list[dict]) -> tuple[int, int]:
    """(matched, lines): how many of the invoice's lines the estimate prints word for word (description, numbering
    left out) or by the same code."""
    descs = {_desc_key(e.get("description")) for e in est_lines if e.get("description")}
    codes = {str(e["code"]).strip().upper() for e in est_lines if e.get("code")}
    lines = [l for l in inv_lines if l.get("description") or l.get("code")]
    hit = sum(1 for l in lines if _desc_key(l.get("description")) in descs
              or (l.get("code") and str(l["code"]).strip().upper() in codes))
    return hit, len(lines)


SAME_WORK = 0.5


def same_job(inv_ids: list[str], est_ids: list[str], share: tuple[int, int]) -> dict:
    """"same": an id in common; "different": both print ids, none in common, and under half the invoice's lines are in
    the estimate word for word; "same_work": ids differ but most lines are the estimate's; "unknown": a side prints no id."""
    hit = next(((a, b) for a in inv_ids for b in est_ids if ids_match(a, b)), None)
    m, n = share
    if hit:
        verdict = "same"
    elif not inv_ids or not est_ids:
        verdict = "unknown"
    elif n and m / n >= SAME_WORK:
        verdict = "same_work"
    else:
        verdict = "different"
    return {"verdict": verdict, "invoice_ids": inv_ids[:4], "estimate_ids": est_ids[:4], "matched_lines": m,
            "lines": n, "id": hit[0] if hit else None, "version": VERSION}
