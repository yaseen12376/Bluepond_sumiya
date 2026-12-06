"""Form context (form-v1, 5 Dec 2026): which box of a printed form each piece of text sits in, and what that box is for.

Why. On CLM-90010's ACORD 1 loss notice the model gave the loss location as "4956 North 300 West, Provo, UT 84604",
the insured's mailing address. The real LOCATION OF LOSS box (5850 Hillandale Drive, Lithonia, GA 30058) was lower on
the page. Two causes:
- the model saw the page as rows of text, not as boxes: a form prints its label at the top of a box and the value
  under it, and the left and right columns of the form were joined into one row ("PHONE ...: (248) 827-5600 |
  CPP-0916235-01" holds the agency's phone and the policy number);
- row grouping (document.group_rows) joins everything at one height, across box edges: p1:L26 was "DATE OF BIRTH |
  FEIN (if applicable) | MARITAL STATUS ... | Provo, UT 84604", three labels of the next boxes and the last line of
  the mailing address. The same file also gave the agency customer id as the policy number, the policy number as the
  claim number, and "WIND" as the kind of loss although no box of KIND OF LOSS is ticked. The RMR notice (CLM-90013)
  gave the claim consultant's office address as the loss location and the broker as the carrier.

What this module does, by rules only (no model; nothing stored changes, line ids stay as filed):
- reads the page's ruling from the PDF (PyMuPDF get_drawings: lines and rectangle edges) and puts every word in the
  ruled box around it (the lattice approach of Camelot and PyMuPDF's find_tables, used here for form boxes);
- splits each stored line into pieces ("segments") at box edges and wide gaps, so p1:L26 becomes four pieces in four
  boxes; small square boxes are checkboxes, an "X" printed in one ticks it ("[x] BUS", "[ ] FIRE");
- tells labels from values by the form's own label style (ACORD prints labels in 5.9 pt bold, values in 8-9 pt),
  a trailing colon, or the field label vocabulary (vision/labels.py); headings ("INSURED", "LOSS") by size;
- gives every piece its context, nearest first: its own "Label: value" label, the label on its row in its box, the
  label at the top of its box, the label on its row in the box to its left, the label of the column of values it
  heads, the label printed just above it, the labels of the boxes it is stacked under (CITY, STATE, ZIP under
  LOCATION OF LOSS; the agency's PHONE under CONTACT NAME under AGENCY), and its section heading;
- `view()`: the page as the model reads it, box by box, each value line followed by «its box label · section»
  (layout handed to the model as text, as in LMDX, arXiv 2309.10952; structured input helps, LayIE-LLM, arXiv
  2502.18179; heuristic key-value links help, NORA 2026);
- `judge()` (with ROLES): whether a value's box suits a field. The loss location never comes from a mailing,
  contact, agency, spouse or consultant box; the insured is not the contact or the agency; the policy number is not
  the agency customer id; the claim number is not the policy number.

Only text-layer PDF pages whose rebuilt rows equal the stored lines are read (a scanned form has no vector ruling;
an OCR line-finder is a later step). `read()` returns None otherwise, and callers fall back to the plain lines.
"""
from __future__ import annotations

import functools
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from app.vision import labels as lab
from app.vision.document import DocContent, row_items, wide_gap
from app.vision.document import Page as VPage
from app.vision.pagetext import drop_reprints

VERSION = "form-v1.4"  # 5 Dec: v1.1 own-role boxes, "same as mailing", hint; v1.2 party block ends at a field box, prior
# claim; v1.3 "CONTACTED" is not a contact box, a box's continuation boxes follow it, a split address is read whole;
# v1.4 a filled own box / an unticked kind of loss with a description asks an empty field once more
TOL = 1.5  # points: a rule reaches a word when it passes within this of the word's centre
BOX_MIN, BOX_MAX = 4.5, 16.0  # points: a checkbox's sides
TICKS = {"x", "✓", "✔", "☒", "■", "√", "✗", "✘"}
MIN_FORM_BOXES = 6  # ruled boxes holding text, for a page to be read box by box
MIN_FORM_PAIRS = 6  # or label-value pairs (an unruled form)
ABOVE_LINES = 2.6  # a label printed just above a value (across boxes): within this many line heights
STACK_DEPTH = 3  # boxes stacked above a box whose labels still describe it
_ENUM = re.compile(r"^\s*(?:\d{1,2}|[A-Za-z]|[IVXivx]{1,4})[.)]\s+")
_PARENS = re.compile(r"\([^)]*\)?")
_INLINE = re.compile(r"^(?P<label>[^:\d@]{2,60}?):\s+(?P<value>\S.*)$")
_CHOICE = re.compile(r"^\[[x ]\]")


@dataclass
class Seg:
    line: str  # the stored line's id
    row: int  # the line's index on the page
    text: str  # the piece as the model reads it (checkboxes marked "[x] " / "[ ] ")
    x0: float  # normalised page frame (as stored line boxes)
    y0: float
    x1: float
    y1: float
    cell: int  # index into Form.cells
    size: float
    style: tuple[str, float]
    bold: bool
    kind: str = "value"  # "label" | "inline" | "heading" | "choice" | "value"
    label: str | None = None  # an inline piece's label ("STREET" of "STREET: 5850 Hillandale Drive")

    @property
    def box(self) -> list[float]:
        return [round(self.x0, 4), round(self.y0, 4), round(self.x1, 4), round(self.y1, 4)]

    @property
    def h(self) -> float:
        return max(self.y1 - self.y0, 1e-4)


@dataclass
class Cell:
    rect: tuple[float, float, float, float]  # normalised
    ruled: bool  # bounded by rules (not the open page)
    segs: list[Seg] = field(default_factory=list)


@dataclass
class Form:
    page: int
    cells: list[Cell]
    segs: list[Seg]
    by_line: dict[str, list[Seg]]
    ruled_boxes: int  # ruled cells holding text
    pairs: int  # label-value pairs found
    checkboxes: int
    ticked: int
    hrules: list[tuple[float, float, float]] = field(default_factory=list)  # normalised (x0, x1, y)

    @property
    def is_form(self) -> bool:
        return self.ruled_boxes >= MIN_FORM_BOXES or self.pairs >= MIN_FORM_PAIRS

    # ------------------------------------------------------------ context
    def _row_left(self, s: Seg, same_cell: bool) -> str | None:
        """The label printed left of `s` on its row (the nearest piece; a value in between means none)."""
        row = [x for x in self.by_line.get(s.line, []) if x.x1 <= s.x0 + 1e-4 and (x.cell == s.cell) == same_cell]
        if not row:
            return None
        x = max(row, key=lambda x: x.x1)
        if x.kind == "heading":
            return _label_text(x)
        return self._join_up(x, self.cells[x.cell]) if x.kind == "label" else None

    def _above_in_cell(self, s: Seg) -> str | None:
        """The nearest label above `s` in its own ruled box, joined with the label rows printed right over it
        ("MARITAL STATUS /" over "CIVIL UNION (if applicable)")."""
        c = self.cells[s.cell]
        if not c.ruled:
            return None
        above = sorted((x for x in c.segs if x.y1 <= s.y0 + 0.3 * s.h and x is not s), key=lambda x: (-x.y0, x.x0))
        for x in above:
            if x.kind == "label" and _overlap(x, s) > -0.02:
                # a label that has its own value to its right on its row is that value's label, not a box header
                if any(y.kind in ("value", "inline") and y.x0 >= x.x1 - 1e-4 for y in self.by_line[x.line] if y.cell == x.cell):
                    continue
                return self._join_up(x, c)
            if x.kind == "inline":  # a value printed under a "Label: value" piece belongs to that label
                return x.label
        return None

    def _choice_group(self, s: Seg) -> str | None:
        """A checkbox option takes the label of its group: the label left of the options on its row, or of the
        options stacked above it ("KIND OF LOSS: [ ] FIRE [ ] LIGHTNING / [ ] THEFT [ ] HAIL"). form-v1.4: options in a
        ruled box with a title of its own ("KIND OF LOSS" on the row above them) take that title; a label in the next
        box along the row ("CITY, STATE, ZIP" of an empty loss box) does not."""
        c = self.cells[s.cell]
        own = self._header(c) if c.ruled else None
        cur = s
        for _ in range(4):
            row = sorted((x for x in self.by_line.get(cur.line, []) if x.x1 <= cur.x0 + 1e-4), key=lambda x: -x.x1)
            first = cur
            for x in row:
                if x.kind in ("label", "heading"):
                    if own and x.cell != s.cell:
                        return own
                    return self._join_up(x, self.cells[x.cell]) if self.cells[x.cell].ruled else _label_text(x)
                if x.kind != "choice":
                    break
                first = x
            # options in a row under their box's label: the label sits over the first option, not over this one
            head = self._above_in_cell(first) if first is not cur else None
            if head:
                return head
            up = [x for x in self.segs if x.kind == "choice" and x.row < cur.row and abs(x.x0 - cur.x0) < 0.02
                  and cur.y0 - x.y1 < 2.5 * cur.h]
            if not up:
                return own
            cur = max(up, key=lambda x: x.row)
        return own

    def _valued(self, x: Seg) -> bool:
        """A label with its own value to its right in its box ("STREET: | 5850 Hillandale Drive"): a field of its own."""
        return any(v.kind in ("value", "inline", "choice") and v.cell == x.cell and v.x0 >= x.x1 - 1e-4
                   for v in self.by_line.get(x.line, []))

    def _join_up(self, x: Seg, c: Cell) -> str:
        """A label with the label lines printed right above and below it in its box ("Property address (loss" over
        "location)"; "MARITAL STATUS /" over "CIVIL UNION (if applicable)")."""
        parts = [x]
        if c.ruled and not self._valued(x):
            while True:
                up = [y for y in c.segs if y.kind == "label" and y not in parts and y.y1 <= parts[0].y0 + 0.3 * parts[0].h
                      and parts[0].y0 - y.y1 < 1.2 * parts[0].h and _overlap(y, parts[0]) > 0 and not self._valued(y)]
                if not up:
                    break
                parts.insert(0, max(up, key=lambda y: y.y0))
            while True:
                last = parts[-1]
                dn = [y for y in c.segs if y.kind == "label" and y not in parts and y.y0 >= last.y1 - 0.3 * last.h
                      and y.y0 - last.y1 < 1.2 * last.h and _overlap(y, last) > 0 and not self._valued(y)]
                if not dn:
                    break
                y = min(dn, key=lambda y: y.y0)
                # a label line that has values under it in the same box is the next field's label, not this one's tail
                if any(v.kind in ("value", "inline") and v.y0 >= y.y1 - 0.3 * y.h and v.y0 - y.y1 < 1.5 * y.h
                       and _overlap(v, y) > 0 for v in c.segs):
                    break
                parts.append(y)
        return " ".join(_label_text(p) for p in parts)

    def _block(self, s: Seg) -> str | None:
        """A value at the head of a column of values takes the label on its row ("YOUR CLAIM CONSULTANT IS: | Dennis
        Manning" heads the consultant's name, firm, address, phone and email)."""
        top, rows = s, sorted({x.row for x in self.segs if x.row < s.row}, reverse=True)
        for r in rows:
            nxt = [x for x in self.segs if x.row == r and abs(x.x0 - top.x0) <= 0.012 and x.kind in ("value", "inline")
                   and (x.cell == top.cell or self._stacked(self.cells[x.cell], self.cells[top.cell]))]
            if not nxt or top.y0 - nxt[0].y1 > 2.2 * top.h:
                break
            top = nxt[0]
            if top.kind == "inline":
                return top.label
        if top is s:
            return None
        return self._row_left(top, True) or self._row_left(top, False)

    @staticmethod
    def _stacked(upper: Cell, lower: Cell) -> bool:
        """`upper` sits right on top of `lower` with the same left and right edges (one column of a ruled table)."""
        return (upper.ruled and lower.ruled and abs(upper.rect[0] - lower.rect[0]) < 0.006
                and abs(upper.rect[2] - lower.rect[2]) < 0.006 and abs(upper.rect[3] - lower.rect[1]) < 0.005)

    def _ruled_between(self, upper: Seg, lower: Seg) -> bool:
        """A horizontal rule printed between two pieces over their shared width: they are in different boxes."""
        a, b = max(upper.x0, lower.x0), min(upper.x1, lower.x1)
        return any(upper.y1 - 0.002 <= y <= lower.y0 + 0.002 and x0 <= a + 0.003 and x1 >= b - 0.003
                   for x0, x1, y in self.hrules)

    def _above_across(self, s: Seg) -> str | None:
        """A label printed just above the value in another box (a column header, or a box split under its label),
        with no rule printed between them."""
        cands = [x for x in self.segs if x.kind == "label" and x.y1 <= s.y0 + 0.3 * s.h
                 and s.y0 - x.y1 < ABOVE_LINES * s.h and _overlap(x, s) > 0.3 * min(x.x1 - x.x0, s.x1 - s.x0)
                 and not self._ruled_between(x, s)]
        if not cands:
            return None
        x = max(cands, key=lambda x: (x.y0, -abs(x.x0 - s.x0)))
        return self._join_up(x, self.cells[x.cell]) if self.cells[x.cell].ruled else _label_text(x)

    def _header(self, c: Cell) -> str | None:
        """A box's own label: its first row, when that row is labels only."""
        if not c.segs:
            return None
        first = min(x.row for x in c.segs)
        row = [x for x in c.segs if x.row == first]
        if any(x.kind == "heading" for x in row) or not all(x.kind == "label" for x in row):
            return None
        return self._join_up(row[0], c) if len(row) == 1 else \
            " ".join(_label_text(x) for x in sorted(row, key=lambda x: x.x0))

    def _stack(self, s: Seg) -> list[str]:
        """Labels of the ruled boxes `s`'s box is stacked under (same left and right edges, sharing an edge): through
        boxes that open with a "Label: value" or a label row, never through a box that opens with a plain value."""
        out, c = [], self.cells[s.cell]
        for _ in range(STACK_DEPTH):
            if not c.ruled:
                break
            up = [d for d in self.cells if d.ruled and d is not c and abs(d.rect[0] - c.rect[0]) < 0.006
                  and abs(d.rect[2] - c.rect[2]) < 0.006 and abs(d.rect[3] - c.rect[1]) < 0.005]
            if not up:
                break
            c = up[0]
            if not c.segs or any(x.kind == "heading" for x in c.segs):
                break
            h = self._header(c)
            if h:
                out.append(h)
                continue
            first = min(x.row for x in c.segs)
            if not any(x.kind in ("inline", "label") for x in c.segs if x.row == first):
                break
        return out

    def _section(self, s: Seg) -> str | None:
        hs = [x for x in self.segs if x.kind == "heading" and (x.y1 <= s.y0 + 0.3 * s.h or (x.row == s.row and x.x1 <= s.x0))]
        return _label_text(max(hs, key=lambda x: (x.y0, x.x0))) if hs else None

    def context(self, s: Seg) -> list[tuple[str, str]]:
        """[(kind, label)] nearest first: "inline" (its own "Label: value"), "row" (the label left of it in its box),
        "box" (the label at the top of its box, else of its column, row or the label just above), "stack" (the boxes
        it sits under), "section"."""
        out: list[tuple[str, str]] = []

        def add(kind: str, text: str | None) -> None:
            if text and not any(_same(text, t) for _, t in out):
                out.append((kind, text))

        if s.kind == "inline":
            add("inline", s.label)
        if s.kind == "choice":
            add("box", self._choice_group(s))
        row = self._row_left(s, True)
        add("row", row)
        above = self._above_in_cell(s)
        add("box", above)
        c = self.cells[s.cell]
        if above and c.ruled and s.kind != "heading":  # the box's own title too, when a nearer label came first
            add("box", self._header(c))  # ("Attn: Priya Raman" heads the lines of a MAILING ADDRESS box)
        if not row and not above and s.kind != "inline":
            add("box", self._row_left(s, False) or self._block(s) or self._above_across(s))
        for h in self._stack(s):
            add("stack", h)
        add("section", self._section(s))
        return out

    # ------------------------------------------------------------ the model's view
    def _continuations(self, i: int) -> list[int]:
        """Ruled boxes stacked right under box `i` (same left and right edges) that have no title of their own and
        open with "Label: value" ("CITY, STATE, ZIP: ..." under the LOCATION OF LOSS box's "STREET: ..."): they
        finish box `i`, so the view lists them right after it, not after the next box along the row."""
        out, c = [], self.cells[i]
        while c.ruled and len(out) < STACK_DEPTH:
            nxt = [j for j, d in enumerate(self.cells) if d is not c and d.segs and self._stacked(c, d)]
            if not nxt:
                break
            d = self.cells[nxt[0]]
            first = min(x.row for x in d.segs)
            if self._header(d) or any(x.kind == "heading" for x in d.segs) \
                    or not any(x.kind in ("inline", "label") for x in d.segs if x.row == first):
                break
            out.append(nxt[0])
            c = d
        return out

    def view(self, skip: frozenset[str] | set[str] = frozenset()) -> list[str]:
        """The page box by box: label rows with their line ids, value rows with their line ids and «context». A box's
        continuation boxes follow it without a blank line (form-v1.3)."""
        out: list[str] = []
        order = sorted(range(len(self.cells)), key=lambda i: (round(self.cells[i].rect[1], 3), self.cells[i].rect[0]))
        seq: list[tuple[int, bool]] = []
        placed: set[int] = set()
        for i in order:
            if i in placed:
                continue
            placed.add(i)
            seq.append((i, False))
            if self.cells[i].segs:
                for j in self._continuations(i):
                    if j not in placed:
                        placed.add(j)
                        seq.append((j, True))
        for i, cont in seq:
            c = self.cells[i]
            segs = [x for x in c.segs if x.line not in skip]
            if not segs:
                continue
            if c.ruled and not cont and out and out[-1] != "":
                out.append("")  # a blank line between boxes
            for r in sorted({x.row for x in segs}):
                row = sorted((x for x in segs if x.row == r), key=lambda x: x.x0)
                heads = [x for x in row if x.kind == "heading"]
                if heads:
                    out.append(f"== {' '.join(x.text for x in heads)} ==")
                    row = [x for x in row if x.kind != "heading"]
                    if not row:
                        continue
                text = " | ".join(x.text for x in row)
                vals = [x for x in row if x.kind in ("value", "inline", "choice")]
                ctx = self.context(vals[0]) if vals else []
                tag = " › ".join(t for k, t in ctx if k in ("box", "stack"))
                sec = next((t for k, t in ctx if k == "section"), None)
                tag = " · ".join(x for x in (tag, sec) if x)
                out.append(f"[{row[0].line}] {text}" + (f"  «{tag}»" if tag and vals else ""))
        while out and out[-1] == "":
            out.pop()
        return out

    def segs_for(self, line_id: str, value: str | None) -> list[Seg]:
        """The pieces of a stored line that hold (part of) `value`, values before labels; none when no piece shares a
        word with it (a check then has nothing to judge on that line)."""
        segs = self.by_line.get(line_id, [])
        vt = _tokens(value)
        vchars = sum(map(len, vt)) or 1
        hit = []
        for x in segs:
            xt = _tokens(x.text)
            common = sum(map(len, vt & xt))
            # weighed by characters: "CPP-0916235-01" and the agency id "PEAKCAP-01" share only "01"
            if x.kind != "heading" and common and (common / (sum(map(len, xt)) or 1) >= 0.5 or common / vchars >= 0.5):
                hit.append(x)
        vals = [x for x in hit if x.kind != "label"]
        return vals or hit


# ---------------------------------------------------------------- helpers
def _label_text(x: Seg) -> str:
    t = (x.label if x.kind == "inline" else x.text) or ""
    if len(t) > 40:  # "DESCRIPTION OF LOSS & DAMAGE (ACORD 101, Additional Remarks Schedule, ...)"
        t = re.sub(r"\s+", " ", _PARENS.sub(" ", t))
    return t.strip().rstrip(":").strip()


def _same(a: str, b: str) -> bool:
    return lab.norm_label(a) == lab.norm_label(b)


def _overlap(a: Seg, b: Seg) -> float:
    return min(a.x1, b.x1) - max(a.x0, b.x0)


def _tokens(s: str | None) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", str(s or "").lower()) if len(t) >= 2 or t.isdigit()}


def _words(s: str) -> int:
    return len(re.findall(r"[A-Za-z0-9#]+", s))


def _digits(s: str) -> bool:
    return bool(re.search(r"\d", _PARENS.sub(" ", s)))


# ---------------------------------------------------------------- reading the PDF
@dataclass
class _Raw:
    W: float
    H: float
    words: list[tuple]  # (x0, y0, x1, y1, text, block, line, word)
    styles: list[tuple[str, float, bool]]  # per word: font, size, bold
    hrules: list[tuple[float, float, float]]  # (x0, x1, y)
    vrules: list[tuple[float, float, float]]  # (y0, y1, x)
    boxes: list[tuple[float, float, float, float]]  # checkboxes


def _rules(pg) -> tuple[list, list, list]:
    H, V, boxes = [], [], []
    for d in pg.get_drawings():
        for it in d.get("items", ()):
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.y - b.y) < 1 and abs(a.x - b.x) > 4:
                    H.append((min(a.x, b.x), max(a.x, b.x), (a.y + b.y) / 2))
                elif abs(a.x - b.x) < 1 and abs(a.y - b.y) > 4:
                    V.append((min(a.y, b.y), max(a.y, b.y), (a.x + b.x) / 2))
            elif it[0] in ("re", "qu"):
                r = it[1] if it[0] == "re" else it[1].rect
                w, h = r.width, r.height
                if w <= 2.5 and h > 4:
                    V.append((r.y0, r.y1, (r.x0 + r.x1) / 2))
                elif h <= 2.5 and w > 4:
                    H.append((r.x0, r.x1, (r.y0 + r.y1) / 2))
                elif BOX_MIN <= w <= BOX_MAX and BOX_MIN <= h <= BOX_MAX and 0.6 <= w / h <= 1.7:
                    boxes.append((r.x0, r.y0, r.x1, r.y1))
                elif w > 4 and h > 4:
                    H += [(r.x0, r.x1, r.y0), (r.x0, r.x1, r.y1)]
                    V += [(r.y0, r.y1, r.x0), (r.y0, r.y1, r.x1)]
    return H, V, boxes


def _styles(pg, words: list[tuple]) -> list[tuple[str, float, bool]]:
    import fitz

    spans = []
    for b in pg.get_text("dict", flags=fitz.TEXTFLAGS_TEXT).get("blocks", []):
        for ln in b.get("lines", []):
            for sp in ln.get("spans", []):
                if sp.get("text", "").strip():
                    bold = bool(sp.get("flags", 0) & 16) or "bold" in sp.get("font", "").lower()
                    spans.append((sp["bbox"], sp.get("font", ""), round(float(sp.get("size", 0)), 1), bold))
    out = []
    for w in words:
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        best = None
        for bb, font, size, bold in spans:
            if bb[0] - 0.5 <= cx <= bb[2] + 0.5 and bb[1] - 0.5 <= cy <= bb[3] + 0.5:
                best = (font.split("+")[-1], size, bold)
                break
        out.append(best or ("", round(w[3] - w[1], 1), False))
    return out


@functools.lru_cache(maxsize=64)
def _raw(path: str, mtime: float, number: int) -> _Raw | None:
    import fitz

    with fitz.open(path) as pdf:
        if not 1 <= number <= pdf.page_count:
            return None
        pg = pdf[number - 1]
        if pg.rotation % 360:
            return None  # forms are read in their own frame only (pagetext.py handles turned pages)
        words, _ = drop_reprints(pg.get_text("words"))
        H, V, boxes = _rules(pg)
        return _Raw(pg.rect.width or 1.0, pg.rect.height or 1.0, words, _styles(pg, words), H, V, boxes)


def _edges(raw: _Raw, cx: float, cy: float) -> tuple:
    """The rules around a point (points): left, top, right, bottom; None where no rule bounds it."""
    l_ = max((x for y0, y1, x in raw.vrules if x <= cx and y0 - TOL <= cy <= y1 + TOL), default=None)
    r_ = min((x for y0, y1, x in raw.vrules if x >= cx and y0 - TOL <= cy <= y1 + TOL), default=None)
    t_ = max((y for x0, x1, y in raw.hrules if y <= cy and x0 - TOL <= cx <= x1 + TOL), default=None)
    b_ = min((y for x0, x1, y in raw.hrules if y >= cy and x0 - TOL <= cx <= x1 + TOL), default=None)
    return l_, t_, r_, b_


def _cell_of(raw: _Raw, cx: float, cy: float) -> tuple[tuple[float, float, float, float], bool]:
    l_, t_, r_, b_ = _edges(raw, cx, cy)
    ruled = (t_ is not None and b_ is not None) or (l_ is not None and r_ is not None)
    rect = (l_ if l_ is not None else 0.0, t_ if t_ is not None else 0.0,
            r_ if r_ is not None else raw.W, b_ if b_ is not None else raw.H)
    return (round(rect[0] / raw.W, 4), round(rect[1] / raw.H, 4), round(rect[2] / raw.W, 4), round(rect[3] / raw.H, 4)), ruled


def _lattice_boxes(raw: _Raw, tick_ix: set[int]) -> list[tuple[float, float, float, float]]:
    """Checkboxes drawn as small cells of the ruling (ACORD's KIND OF LOSS row): an empty cell, ruled on all four
    sides, about square, just left of a word."""
    out: list[tuple] = []
    for k, w in enumerate(raw.words):
        if k in tick_ix:
            continue
        cy = (w[1] + w[3]) / 2
        own = _edges(raw, (w[0] + w[2]) / 2, cy)[0]  # the rule left of the word's own box
        if own is None or w[0] - own > 8.0:
            continue
        l_, t_, r_, b_ = _edges(raw, own - 2.0, cy)
        if None in (l_, t_, r_, b_):
            continue
        bw, bh = r_ - l_, b_ - t_
        if not (BOX_MIN <= bw <= BOX_MAX and BOX_MIN <= bh <= 14.5 and 0.6 <= bw / bh <= 1.7):
            continue  # a full-height spacer cell of a 15 pt row is not a checkbox
        if not -0.5 <= w[0] - r_ <= 8.0:
            continue
        if any(j not in tick_ix and l_ < (v[0] + v[2]) / 2 < r_ and t_ < (v[1] + v[3]) / 2 < b_
               for j, v in enumerate(raw.words)):
            continue  # text inside: a narrow box of the form, not a checkbox
        b = (l_, t_, r_, b_)
        if b not in out:
            out.append(b)
    return out


def _reading(ws: list) -> list:
    """A piece's words in reading order: a label printed on two lines inside one box ("MARITAL STATUS /" over
    "CIVIL UNION") falls in one row when a taller value beside it spans both; its lines are read top first."""
    if len(ws) < 2:
        return ws
    hs = sorted(w[3] - w[1] for w in ws)
    med = hs[len(hs) // 2] or 1.0
    ys = sorted((w[1] + w[3]) / 2 for w in ws)
    if ys[-1] - ys[0] < 0.5 * med:
        return ws
    bands: list[list] = []
    for w in sorted(ws, key=lambda w: (w[1] + w[3]) / 2):
        c = (w[1] + w[3]) / 2
        if bands and abs(c - (bands[-1][0][1] + bands[-1][0][3]) / 2) < 0.5 * med:
            bands[-1].append(w)
        else:
            bands.append([w])
    return [w for b in bands for w in sorted(b, key=lambda w: w[0])]


def from_words(raw: _Raw, stored: list, number: int) -> Form | None:
    """Build the page's Form, or None when the rebuilt rows differ from the stored lines."""
    items = [(w[0], w[1], w[2], w[3], w[4], None, k) for k, w in enumerate(raw.words)]
    rows = row_items(items)
    if len(rows) != len(stored):
        return None
    for its, ln in zip(rows, stored):
        txt = ""
        prev = None
        for it in its:
            if prev is not None:
                txt += " | " if wide_gap(prev, it) else " "
            txt += it[4].strip()
            prev = it
        if txt != (ln.text if hasattr(ln, "text") else ln.get("text")):
            return None
    # checkboxes and their ticks
    tick_cands = {k for k, w in enumerate(raw.words) if w[4].strip().lower() in TICKS}
    boxes = list(raw.boxes) + [b for b in _lattice_boxes(raw, tick_cands) if b not in raw.boxes]
    tick_words: set[int] = set()
    ticked: set[int] = set()
    for k in tick_cands:
        w = raw.words[k]
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        for bi, b in enumerate(boxes):
            if b[0] - 1.5 <= cx <= b[2] + 1.5 and b[1] - 1.5 <= cy <= b[3] + 1.5:
                tick_words.add(k)
                ticked.add(bi)
                break
    marks: dict[int, str] = {}  # word index -> "[x] " / "[ ] "
    for bi, b in enumerate(boxes):
        right = [(w[0] - b[2], k) for k, w in enumerate(raw.words) if k not in tick_words
                 and -1.0 <= w[0] - b[2] <= 14.0 and min(w[3], b[3] + 2) - max(w[1], b[1] - 2) > 0.4 * (w[3] - w[1])]
        if right:
            k = min(right)[1]
            marks[k] = "[x] " if bi in ticked else marks.get(k, "[ ] ")
    # cells and pieces
    cells: list[Cell] = []
    cell_ix: dict[tuple, int] = {}
    segs: list[Seg] = []
    by_line: dict[str, list[Seg]] = {}
    for r, (its, ln) in enumerate(zip(rows, stored)):
        lid = ln.id if hasattr(ln, "id") else ln.get("id")
        cur: list = []
        cur_cell = None
        pieces: list[tuple[int, list]] = []
        prev = None
        for it in its:
            if it[6] in tick_words:
                continue
            w = raw.words[it[6]]
            rect, ruled = _cell_of(raw, (w[0] + w[2]) / 2, (w[1] + w[3]) / 2)
            if rect not in cell_ix:
                cell_ix[rect] = len(cells)
                cells.append(Cell(rect, ruled))
            ci = cell_ix[rect]
            restyled = prev is not None and abs(raw.styles[prev[6]][1] - raw.styles[it[6]][1]) > 1.0
            if cur and (ci != cur_cell or (prev is not None and wide_gap(prev, it)) or it[6] in marks or restyled):
                pieces.append((cur_cell, cur))
                cur = []
            cur.append(it)
            cur_cell = ci
            prev = it
        if cur:
            pieces.append((cur_cell, cur))
        for ci, ws in pieces:
            ws = _reading(ws)
            text = " ".join(marks.get(it[6], "") + it[4].strip() for it in ws)
            st = Counter()
            for it in ws:
                st[raw.styles[it[6]]] += len(it[4])
            font, size, bold = st.most_common(1)[0][0]
            s = Seg(lid, r, text, min(i[0] for i in ws) / raw.W, min(i[1] for i in ws) / raw.H,
                    max(i[2] for i in ws) / raw.W, max(i[3] for i in ws) / raw.H, ci, size, (font, size), bold)
            segs.append(s)
            cells[ci].segs.append(s)
            by_line.setdefault(lid, []).append(s)
    _classify(segs, cells)
    pairs = sum(1 for s in segs if s.kind == "inline") + sum(
        1 for s in segs if s.kind == "label" and any(x.kind in ("value", "choice") for x in by_line[s.line] if x.x0 > s.x0))
    ruled_boxes = sum(1 for c in cells if c.ruled and c.segs)
    hr = [(x0 / raw.W, x1 / raw.W, y / raw.H) for x0, x1, y in raw.hrules]
    return Form(number, cells, segs, by_line, ruled_boxes, pairs, len(boxes), len(ticked), hr)


def _classify(segs: list[Seg], cells: list[Cell]) -> None:
    """Label, inline ("Label: value"), heading, choice (checkbox option) or value, from the page's own styles."""
    val = Counter()
    nondig = Counter()
    nseg = Counter()
    for s in segs:
        t = _CHOICE.sub("", s.text).strip()
        (val if _digits(t) or "@" in t else nondig)[s.style] += len(t)
        nseg[s.style] += 1
    vstyle = val.most_common(1)[0][0] if val else None
    lstyle = None
    total = sum(nondig.values()) or 1
    for st, n in nondig.most_common():
        # the labels' own style: not the values', not bigger than them, and a good share of the page (a 7 pt footer
        # is not the label style)
        if st != vstyle and nseg[st] >= 4 and n >= 0.15 * total and (vstyle is None or st[1] <= vstyle[1] + 0.1):
            lstyle = st
            break
    sizes = Counter()
    for s in segs:
        sizes[s.size] += len(s.text)
    base = lstyle[1] if lstyle else (sizes.most_common(1)[0][0] if sizes else 9.0)
    for s in segs:
        t = s.text.strip()
        if _CHOICE.match(t):
            s.kind = "choice"
            continue
        m = _INLINE.match(t)
        if m and _words(m.group("label")) <= 8 and m.group("value").strip():
            s.kind, s.label = "inline", m.group("label").strip()
            continue
        if _is_label(s, t, lstyle):
            s.kind = "label"
    for c in cells:
        for s in c.segs:
            if s.kind not in ("value", "label"):
                continue
            core = _ENUM.sub("", s.text).strip()
            if not core or _digits(core) or ":" in core or "@" in core or _words(core) > 7:
                continue
            big = s.size >= base + 1.5 and (s.bold or s.size >= base + 3)
            first = not any(x is not s and (x.y1 <= s.y0 + 0.3 * s.h or (x.row == s.row and x.x1 <= s.x0)) for x in c.segs)
            if big and first and not any(x is not s and x.kind == "label" for x in c.segs):
                s.kind = "heading"


def _is_label(s: Seg, t: str, lstyle) -> bool:
    if "@" in t or _digits(t):
        return False
    n = _words(_PARENS.sub(" ", t))
    if lstyle is not None:
        if s.style == lstyle or (s.style[0] == lstyle[0] and abs(s.size - lstyle[1]) <= 0.3):
            return n <= 16
        if s.size > lstyle[1] + 1 and not t.endswith(":"):
            return False
    if t.endswith(":") and n <= 10:
        return True
    letters = re.sub(r"[^A-Za-z]", "", _PARENS.sub(" ", t))
    if lstyle is None and len(letters) >= 3 and letters.isupper() and n <= 8:
        return True  # a form printed in one font: its labels are the capitals ("POLICY NUMBER", "LOCATION OF LOSS")
    return n <= 6 and lab.is_label(t)


# ---------------------------------------------------------------- public API
def read_page(doc: DocContent, p: VPage) -> Form | None:
    """The page's Form, or None (not a text-layer PDF page, or its rows do not rebuild exactly)."""
    if p.source != "text" or not p.lines or doc.path is None or str(doc.path).lower()[-4:] != ".pdf":
        return None
    path = Path(doc.path)
    try:
        raw = _raw(str(path), path.stat().st_mtime, int(p.number))
    except (OSError, RuntimeError, ValueError):
        return None
    if raw is None:
        return None
    try:
        return from_words(raw, p.lines, p.number)
    except (IndexError, KeyError, ValueError, ZeroDivisionError):
        return None


def read(doc: DocContent, number: int) -> Form | None:
    """Cached per document object (one extraction reads a page's form once)."""
    cache = doc.__dict__.setdefault("_forms", {})
    if number not in cache:
        p = next((x for x in doc.pages if x.number == number), None)
        cache[number] = read_page(doc, p) if p is not None else None
    return cache[number]


def page_view(doc: DocContent, number: int, skip: frozenset[str] = frozenset()) -> list[str] | None:
    """The page box by box for the model, when it is a form; else None."""
    f = read(doc, number)
    if f is None or not f.is_form:
        return None
    return f.view(skip)


# ---------------------------------------------------------------- whose box is it
# "any": another party named by the value's own box rules it out; named by a box it is stacked under, it does so
# unless the value's own box names the field's own role ("own"): the agency's block on ACORD 1 holds a CONTACT NAME
# and PHONE of its own (the agency's contact, not the claim's), while a LOSS LOCATION box stacked under a MORTGAGEE
# box is still the loss location. "bad" / "ok": the nearest label naming a purpose decides.
_PARTY_OTHER = (r"agency|\bagent\b|producer|broker|consultant|adjust(?:er|ing)|reported to|copies to|send copies|"
                r"mortgagee|lien ?holder|attorney|spouse")
_INSURER = r"carrier|insurer|insurance company|writing company|naic"
_CONTACT = r"\bcontacts?\b"  # form-v1.3: the word ("CONTACT'S E-MAIL"), not "POLICE OR FIRE DEPARTMENT CONTACTED"
_LOSS_PLACE = (r"location of (?:the )?loss|loss (?:location|address|site)|address of (?:the )?loss|"
               r"property (?:address|location)|premises|risk address|location address|address of (?:the )?property|"
               r"described location")
ROLES: dict[str, dict[str, str]] = {
    # the loss location: never a mailing, contact, agency, spouse or consultant's address
    "property_address": {
        "any": _PARTY_OTHER + "|" + _INSURER, "own": _LOSS_PLACE, "ok": _LOSS_PLACE,
        "bad": r"mailing|\bmail\b|" + _CONTACT + r"|\boffice\b|remit|\bbill(?:ing)?\b|reported by|sender|from address|"
               r"home address"},
    "insured_name": {"any": _PARTY_OTHER + "|" + _INSURER, "own": r"insured|policyholder|policy holder",
                     "ok": r"insured|policyholder|policy holder|owner", "bad": _CONTACT + r"|reported by"},
    "contact_name": {"any": _PARTY_OTHER + "|" + _INSURER, "ok": _CONTACT, "bad": r"reported to"},
    "contact_phone": {"any": _PARTY_OTHER + "|" + _INSURER, "ok": _CONTACT + r"|phone|cell|mobile|tel", "bad": r"\bfax\b"},
    "contact_email": {"any": _PARTY_OTHER + "|" + _INSURER, "ok": _CONTACT + r"|e-?mail", "bad": r"$^"},
    "policy_number": {"ok": r"policy", "bad": r"customer id|customer number|claim (?:number|no|#)|naic|\bcode\b|"
                                              r"report number|loan|account|invoice|estimate"},
    "claim_number": {"ok": r"claim", "bad": r"policy|customer id|naic|\bcode\b|report number|invoice|estimate|loan|"
                                            r"prior|previous|other claim"},
    "carrier": {"any": _PARTY_OTHER + r"|third party", "own": r"carrier|insurer|insurance company|writing company",
                "ok": _INSURER + r"|company", "bad": r"$^"},
    "date_of_loss": {"ok": r"loss|occurr|incident", "bad": r"birth|submitted|signed|effective|expir|inspect|"
                                                           r"date reported|report(?:ed)? date|policy period"},
    "date_reported": {"ok": r"report|notice|notif", "bad": r"birth|date of loss|loss date|effective|expir|inspect"},
}
ROLES["loss_location"] = ROLES["property_address"]  # the adjuster report's header
ROLES["named_insured"] = ROLES["insured_name"]
SHORT_ID = {"claim_number", "policy_number"}  # identifiers: never a lone page mark like "8"
SPLIT = {"property_address", "loss_location"}  # values a form may print over two stacked boxes


@dataclass
class Verdict:
    outcome: str  # "ok" | "bad" | "unknown"
    label: str | None = None  # the label that decided
    context: list[tuple[str, str]] = field(default_factory=list)
    reason: str | None = None

    def view(self) -> dict:
        return {"version": VERSION, "outcome": self.outcome, "label": self.label,
                "context": [{"kind": k, "label": t} for k, t in self.context], "reason": self.reason}


_ATTR_WORDS = {"contact", "contacts", "name", "person", "phone", "telephone", "tel", "no", "number", "ext", "cell",
               "mobile", "fax", "e", "mail", "email", "address", "mailing", "street", "city", "state", "zip", "a", "c",
               "primary", "secondary", "of", "s", "and", "first", "middle", "last", "home", "bus", "business"}


def _attribute(label: str) -> bool:
    """A box label naming only a party's contact detail ("CONTACT NAME", "PHONE (A/C, No, Ext)", "E-MAIL ADDRESS"):
    such boxes stacked under AGENCY belong to the agency; a box for a field of its own does not."""
    words = re.findall(r"[a-z]+", _PARENS.sub(" ", label.lower()))
    return bool(words) and all(w in _ATTR_WORDS for w in words)


def judge(name: str, ctx: list[tuple[str, str]]) -> Verdict:
    """Whether a value printed with context `ctx` (nearest first) suits field `name`. The value's own labels (inline,
    row, box) decide first: another party or another purpose named there rules it out, the field's own role
    ("own") settles it. Then the boxes it is stacked under: another party named there rules out a value whose own box
    only says "contact" or "phone" (the agency's contact). A section heading decides only when nothing nearer does."""
    rule = ROLES.get(name)
    if not rule or not ctx:
        return Verdict("unknown", None, ctx)
    ok, bad = re.compile(rule["ok"], re.IGNORECASE), re.compile(rule["bad"], re.IGNORECASE)
    party = re.compile(rule["any"], re.IGNORECASE) if rule.get("any") else None
    mine = re.compile(rule["own"], re.IGNORECASE) if rule.get("own") else None
    own = [t for k, t in ctx if k not in ("section", "stack")]
    stack = [t for k, t in ctx if k == "stack"]
    if party:
        for t in own:
            if party.search(t):
                return Verdict("bad", t, ctx, "printed in another party's box")
    found = None
    for t in own:
        if bad.search(t):
            return Verdict("bad", t, ctx, "printed in a box for something else")
        if mine and mine.search(t):
            return Verdict("ok", t, ctx)
        if ok.search(t):
            found = t
            break
    if party:
        for t in stack:
            if party.search(t):
                return Verdict("bad", t, ctx, "printed in another party's box")
            if not _attribute(t):  # form-v1.2: a box for another field (ESTIMATED LOSS, LOAN NO.) ends the party's block
                break
    if found:
        return Verdict("ok", found, ctx)
    for t in stack:
        if bad.search(t):
            return Verdict("bad", t, ctx, "printed in a box for something else")
        if ok.search(t):
            return Verdict("ok", t, ctx)
    for k, t in ctx:
        if k == "section":
            if bad.search(t) or (party and party.search(t)):
                return Verdict("bad", t, ctx, "printed in another section")
            if ok.search(t):
                return Verdict("ok", t, ctx)
    return Verdict("unknown", None, ctx)


def check_value(doc: DocContent, name: str, value, lines: list[str]) -> Verdict | None:
    """The verdict for one extracted value from the boxes its cited lines' pieces sit in. None when no page of the
    cited lines is a readable form, or the field has no rule. The worst piece decides (one piece of the value in a
    mailing-address box is enough to rule the value out)."""
    if name not in ROLES and name not in SHORT_ID:
        return None
    if name in SHORT_ID and value and len(re.sub(r"[^A-Za-z0-9]", "", str(value))) < 4:
        return Verdict("bad", None, [], "too short to be a " + name.replace("_", " "))
    if name not in ROLES or not value or not lines:
        return None
    lmap = doc.line_map()
    verdicts: list[Verdict] = []
    ok_words: set[str] = set()
    for lid in dict.fromkeys(lines):
        ln = lmap.get(lid)
        if ln is None:
            continue
        f = read(doc, ln.page)
        if f is None:
            continue
        for s in f.segs_for(lid, str(value)):
            v = judge(name, f.context(s))
            v.context = v.context or f.context(s)
            verdicts.append(v)
            if v.outcome == "ok":
                ok_words |= _tokens(s.text)
    if not verdicts:
        return None
    vt = _tokens(value)
    if name in SPLIT and vt and sum(map(len, vt & ok_words)) < 0.9 * sum(map(len, vt)):
        # form-v1.3: an address split over stacked boxes (STREET box, then a CITY, STATE, ZIP box under it) may be
        # cited by its first line only, beside a box that shares the city ("Fayetteville PD"): the rest of the value
        # is looked for in the field's own boxes on the cited pages. Only adds right-box words, never a ruling-out.
        for p in sorted({lmap[i].page for i in lines if i in lmap}):
            f = read(doc, p)
            for s in (f.segs if f else []):
                if s.kind in ("value", "inline") and _tokens(s.text) & vt:
                    v = judge(name, f.context(s))
                    if v.outcome == "ok":
                        ok_words |= _tokens(s.text)
                        verdicts.append(v)
    if vt and sum(map(len, vt & ok_words)) >= 0.9 * sum(map(len, vt)):
        # the whole value is printed in the field's own box: a copy elsewhere (the insured's name again as the
        # contact) does not rule it out; a value pieced together from two boxes still is
        return next(v for v in verdicts if v.outcome == "ok")
    worst = next((v for want in ("bad", "ok", "unknown") for v in verdicts if v.outcome == want), verdicts[0])
    if worst.outcome == "bad" and name in ("property_address", "loss_location") and worst.label \
            and re.search(r"mailing|home address", worst.label, re.IGNORECASE) \
            and not re.search(_CONTACT + "|" + _PARTY_OTHER, worst.label, re.IGNORECASE):
        pages = sorted({lmap[i].page for i in lines if i in lmap})
        said = next((s for p in pages for s in _same_as_mailing(read(doc, p))), None)
        if said is not None:  # the loss box itself sends the reader to the insured's mailing address
            return Verdict("ok", said.text, worst.context, "the loss location box says it is the mailing address")
    return worst


_SAME_AS = re.compile(r"\bsame\s+as\b.*\b(?:mailing|insured|above|home|residence)\b|\bsee above\b", re.IGNORECASE)


def _same_as_mailing(f: Form | None) -> list[Seg]:
    """Pieces in a loss-location box that say the loss is at the mailing address ("Same as mailing address")."""
    if f is None:
        return []
    place = re.compile(_LOSS_PLACE, re.IGNORECASE)
    return [s for s in f.segs if s.kind in ("value", "inline") and _SAME_AS.search(s.text)
            and any(place.search(t) for k, t in f.context(s) if k not in ("section", "stack"))]


def filled_own_box(doc: DocContent, name: str, pages: list[int]) -> tuple[int, str] | None:
    """form-v1.4: (page, box label) of the first value printed in the field's own box (LOCATION OF LOSS for the loss
    location) on a form page. A field the model left empty while its own box is filled is asked once more."""
    rule = ROLES.get(name)
    if name not in SPLIT or not rule or not rule.get("own"):
        return None
    mine = re.compile(rule["own"], re.IGNORECASE)
    for p in pages:
        f = read(doc, p)
        for s in (f.segs if f else []):
            if s.kind in ("value", "inline"):
                v = judge(name, f.context(s))
                if v.outcome == "ok" and v.label and mine.search(v.label):
                    return p, v.label
    return None


_FITS = {  # form-v1.5: a value of the field's kind
    "phone": re.compile(r"\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{4}"),
    "email": re.compile(r"\S+@\S+\.\w+"),
    "id": re.compile(r"(?=.*\d)[A-Za-z0-9][A-Za-z0-9-/.]{3,}"),
    "date": re.compile(r"\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}"),
    "text": re.compile(r"[A-Za-z]{2,}"),
}
_NAME = re.compile(r"^(?=.*[A-Za-z]{2})[^@\d]+$")  # a person's or company's name: no e-mail, no digits
_NAMES = {"contact_name", "insured_name", "named_insured", "carrier"}
# a box that belongs to another party on the claim (an additional insured, the TPA, the agency, a mortgagee): never named
_OTHER_PARTY = re.compile(r"additional|\btpa\b|third[- ]party|administrator|agency|\bagent\b|producer|\bmga\b|"
                          r"mortgagee|claimant|witness|other party", re.IGNORECASE)


def own_boxes(doc: DocContent, name: str, kind: str, pages: list[int], most: int = 2) -> list[tuple[int, str]]:
    """form-v1.5: (page, box label) of boxes on form pages that are the field's own (their label names the field
    itself: CONTACT for the contact's details, the policy for the policy number, LOCATION OF LOSS for the loss location)
    and hold a value of the field's kind. Named in the re-ask after the box check turns an answer down, so the second
    read is pointed at the right box, not only away from the wrong one. A box only named "PHONE" (a repair shop's) is
    not one: none named is better than the wrong one."""
    rule = ROLES.get(name)
    fits = _NAME if name in _NAMES else _FITS.get(kind, _FITS["text"])
    if not rule:
        return []
    strong = re.compile(rule.get("own") or (_CONTACT if name.startswith("contact_") else rule["ok"]), re.IGNORECASE)
    out: list[tuple[int, str]] = []
    for p in pages:
        f = read(doc, p)
        for s in (f.segs if f else []):
            if s.kind not in ("value", "inline") or not fits.search(s.text):
                continue
            v = judge(name, f.context(s))
            boxes = {t for k, t in v.context if k != "section"}  # a section heading is not a box to point at
            if (v.outcome == "ok" and v.label in boxes and strong.search(v.label) and not _OTHER_PARTY.search(v.label)
                    and (p, v.label) not in out):
                out.append((p, v.label))
                if len(out) >= most:
                    return out
    return out


_KIND = re.compile(r"kind of loss|type of loss|nature of loss", re.IGNORECASE)
_DESCRIPTION = re.compile(r"descri", re.IGNORECASE)


def described_kind(doc: DocContent, pages: list[int]) -> tuple[int, str] | None:
    """form-v1.4: (page, description box label) when a KIND OF LOSS box on a form page offers checkboxes, none is
    ticked, and a description-of-loss box holds text: an empty loss type is asked once more, from the description."""
    place = re.compile(_LOSS_PLACE, re.IGNORECASE)
    for p in pages:
        f = read(doc, p)
        if f is None:
            continue
        opts = [s for s in f.segs if s.kind == "choice"
                and any(_KIND.search(t) for k, t in f.context(s) if k in ("box", "row", "stack"))]
        if not opts or any(s.text.lower().startswith("[x]") for s in opts):
            continue
        for s in f.segs:
            if s.kind in ("value", "inline"):
                lab = next((t for k, t in f.context(s) if k in ("inline", "row", "box")), None)
                if lab and _DESCRIPTION.search(lab) and not place.search(lab):  # not "DESCRIBE LOCATION OF LOSS"
                    return p, lab
    return None


def described_kind_nobox(doc: DocContent, pages: list[int]) -> tuple[int, str] | None:
    """form-v1.6 (FORM_KIND_DESC): (page, description box label) when none of the form pages has a KIND / TYPE /
    NATURE OF LOSS box at all and a description-of-loss box holds text. Round 6 (5 Dec): on such forms (e1 "high wind",
    e2 "water stains") qwen3.5:4b left loss_type empty, because the form rule "own box empty -> ''" won and
    described_kind only looks where a KIND OF LOSS choice group exists. The re-ask then names the description box."""
    place = re.compile(_LOSS_PLACE, re.IGNORECASE)
    forms = [(p, f) for p in pages if (f := read(doc, p)) is not None]
    for _, f in forms:
        for s in f.segs:
            if _KIND.search(s.text) or any(_KIND.search(t) for _, t in f.context(s)):
                return None  # the form has its own box for the kind of loss: described_kind's case, or none
    for p, f in forms:
        for s in f.segs:
            if s.kind in ("value", "inline"):
                # the box's label too, not only the nearest: a description with a colon ("Not a fire: the sprinkler
                # system discharged") reads as an inline label "Not a fire" inside the DESCRIPTION OF LOSS box
                lab = next((t for k, t in f.context(s) if k in ("inline", "row", "box")
                            and _DESCRIPTION.search(t) and not place.search(t)), None)  # not "DESCRIBE LOCATION OF LOSS"
                if lab:
                    return p, lab
    return None


# form-v1.9 (6 Dec): the words that name each kind of loss. A loss type read from a description box (no KIND OF LOSS
# box) is checked against the box's own words: a word naming the answer's kind -> the note says which; none -> "Less
# sure" for the reviewer. Written before round 10's forms; a rules check on the AI's answer, never an answer itself.
_CAUSE = {
    "water": r"water|leak\w*|burst\w*|pipes?|plumbing|flood\w*|drip\w*|sprinklers?|sump|overflow\w*|supply lines?|"
             r"back(?:ed)? up|seep\w*|soak\w*|frozen|ice dams?|rain\w*|damp",
    "fire": r"fires?|smoke\w*|soot\w*|scorch\w*|burn\w*|flames?|charr\w*|ignit\w*|blaze|sparks?|alight",
    # "winds?|windy|windstorms?", not wind\w*: round 11 read "windows" as a word for wind; "charr\w*", not char\w*
    # ("chart", "charges"). Both fixed after round 11 and kept with its rule (user, 6 Dec 14:23: "keep 11")
    "wind": r"winds?|windy|windstorms?|gusts?|gale|storm\w*|squall|tornado|hurricane|blew|blown|tore|torn",
    "hail": r"hail\w*|ice pellets?",
    "theft": r"theft|stole\w*|steal\w*|burglar\w*|break-?in|broke in|thie\w*|stripped|pried|robb\w*|looted",
    "other": r"vandal\w*|graffiti|vehicles?|trucks?|cars?|vans?|forklift|struck|crash\w*|collid\w*|collaps\w*|snow|"
             r"trees?|impact|lightning|earthquake|sinkhole|animals?|riot",
}
LOSS_KINDS = tuple(_CAUSE)
_NOT_BEFORE = re.compile(r"\b(?:not|no|never|isn't|wasn't)\s+(?:\w+\s+){0,2}$", re.IGNORECASE)


def cause_words(text: str, kind) -> list[str]:
    """The words of `text` that name the kind of loss `kind` (water, fire, wind, hail, theft, other), lower-case, in
    order; a word right after "not" / "no" ("Not a fire") does not count."""
    pat = _CAUSE.get(str(kind or "").strip().lower())
    if not pat or not text:
        return []
    out = []
    for m in re.finditer(rf"\b(?:{pat})\b", text, re.IGNORECASE):
        if not _NOT_BEFORE.search(text[max(0, m.start() - 30):m.start()]):
            out.append(m.group(0).lower())
    return out


def described_box(doc: DocContent, page: int, label: str) -> tuple[str, list[float] | None, list[str]]:
    """What the «label» box holds on `page`: its text (an inline piece keeps its own label: "Not a fire: the sprinkler
    system discharged"), the box around those pieces (normalised, as stored line boxes) and their line ids."""
    f = read(doc, page)
    if f is None:
        return "", None, []
    segs = [s for s in f.segs if s.kind in ("value", "inline")
            and any(t == label for k, t in f.context(s) if k in ("inline", "row", "box"))]
    if not segs:
        return "", None, []
    text = " ".join((f"{s.label}: " if s.kind == "inline" and s.label and s.label != label else "") + s.text
                    for s in segs).strip()
    box = [round(min(s.x0 for s in segs), 4), round(min(s.y0 for s in segs), 4),
           round(max(s.x1 for s in segs), 4), round(max(s.y1 for s in segs), 4)]
    return text, box, list(dict.fromkeys(s.line for s in segs))


def box_text(doc: DocContent, line_id: str, value: str | None) -> tuple[str, list[float], str | None] | None:
    """For the evidence viewer: when a cited line crosses box edges, the piece(s) that hold the value, their box and
    the label of the box. None when the line is one piece (or the page is not a readable form)."""
    lmap = doc.line_map()
    ln = lmap.get(line_id)
    if ln is None:
        return None
    f = read(doc, ln.page)
    if f is None or len(f.by_line.get(line_id, [])) < 2:
        return None
    segs = f.segs_for(line_id, value)
    if not segs:
        return None
    box = [min(s.x0 for s in segs), min(s.y0 for s in segs), max(s.x1 for s in segs), max(s.y1 for s in segs)]
    ctx = f.context(segs[0])
    label = next((t for k, t in ctx if k != "section"), None)
    return " | ".join(s.text for s in segs), [round(v, 4) for v in box], label
