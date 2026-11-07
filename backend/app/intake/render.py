"""Reading copies: emails, sheets and Word files rendered to a plain PDF with a real text layer.

The copy is what the viewer shows and what citations point at (p2:L14); the original file is kept unchanged for
download. Every rendered line is one visual row, so load_pdf gives each a stable line id.

The text layer must give back exactly the characters written: a value cited from the copy is compared with the page
text. Most fonts share one glyph between several code points (space and no-break space, "-" and U+2010, "(" and
U+FD3E), and the PDF's reverse map then returns the other one. Bahnschrift and Lucida Sans Unicode share none of the
characters checked (ASCII, quotes, dashes, currency, accents), so one of them is used, with bold drawn by a thin
stroke; without either, base-14 Helvetica is used and characters outside Latin-1 are spelled in ASCII."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import fitz

LETTER = (612, 792)  # points
MARGIN = 48
TOP = 56
FOOT = 44
CONT_INDENT = 14  # a line too wide for the page continues on the next row, indented
BOLD_STROKE = 0.04  # stroke width (x font size) that draws bold with the regular font

FONT_FILES = ("bahnschrift.ttf", "l_10646.ttf")
_ASCII = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-",
                        "\u2026": "...", "\u2022": "*", "\u20ac": "EUR", "\u00a0": " ", "\u2212": "-"})


@lru_cache(maxsize=1)
def font() -> tuple[str | None, fitz.Font]:
    """(font file, or None for base-14 Helvetica; the Font used to measure text)."""
    root = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    f = next((root / n for n in FONT_FILES if (root / n).exists()), None)
    return (str(f), fitz.Font(fontfile=str(f))) if f else (None, fitz.Font("helv"))


def clean(s: str) -> str:
    s = "".join(ch for ch in str(s) if ch >= " " or ch == "\t").replace("\t", "    ")
    return s if font()[0] else s.translate(_ASCII).encode("latin-1", "replace").decode("latin-1")


class Writer:
    """Lines onto pages, with a running header and a page footer."""

    def __init__(self, header: str, font_size: float = 9.5, landscape: bool = False):
        self.doc = fitz.open()
        self.w, self.h = (LETTER[1], LETTER[0]) if landscape else LETTER
        self.header = clean(header)[:140]
        self.size = font_size
        self.page = None
        self.y = 0.0
        self.pages = 0

    def _new(self) -> None:
        self.page = self.doc.new_page(width=self.w, height=self.h)
        self.pages += 1
        if font()[0]:
            self.page.insert_font(fontname="R", fontfile=font()[0])
        self._text((MARGIN, 32), self.header, 7.5, False, (0.35, 0.38, 0.45))
        self.y = TOP

    def _text(self, at, text: str, size: float, bold: bool, color=(0, 0, 0)) -> None:
        if not font()[0]:
            self.page.insert_text(at, text, fontsize=size, fontname="hebo" if bold else "helv", color=color)
        elif bold:
            self.page.insert_text(at, text, fontsize=size, fontname="R", color=color, fill=color, render_mode=2,
                                  border_width=BOLD_STROKE)
        else:
            self.page.insert_text(at, text, fontsize=size, fontname="R", color=color)

    def width(self, text: str, size: float, bold: bool = False) -> float:
        return font()[1].text_length(text, fontsize=size) + (size * BOLD_STROKE if bold else 0)

    def _fit(self, text: str, room: float, size: float, bold: bool) -> int:
        """Characters of `text` that fit in `room` points, cut at a column bar or a space when one is near."""
        lo, hi = 1, len(text)
        while lo < hi:  # longest prefix that fits
            mid = (lo + hi + 1) // 2
            if self.width(text[:mid], size, bold) <= room:
                lo = mid
            else:
                hi = mid - 1
        if lo >= len(text):
            return lo
        for sep in (" | ", " "):
            k = text.rfind(sep, 0, lo + 1)
            if k > lo * 0.5:
                return k + (1 if sep == " " else 0)
        return lo

    def line(self, text: str, *, size: float | None = None, bold: bool = False, indent: float = 0, gap: float = 1.45) -> None:
        s = size or self.size
        text = clean(text)
        while True:
            if self.page is None or self.y + s * gap > self.h - FOOT:
                self._new()
            room = self.w - 2 * MARGIN - indent
            n = len(text) if self.width(text, s, bold) <= room else self._fit(text, room, s, bold)
            self.y += s * gap
            self._text((MARGIN + indent, self.y), text[:n].rstrip(), s, bold)
            text = text[n:].lstrip()
            if not text:
                return
            indent = max(indent, CONT_INDENT)

    def para(self, text: str, *, size: float | None = None, bold: bool = False, indent: float = 0, **kw) -> None:
        """Running text, wrapped at word boundaries to the measured page width."""
        s = size or self.size
        room = self.w - 2 * MARGIN - indent
        for raw in str(text).splitlines() or [""]:
            if not raw.strip():
                self.space(0.5)
                continue
            cur = ""
            for word in clean(raw.rstrip()).split(" "):
                cand = f"{cur} {word}" if cur else word
                if cur.strip() and self.width(cand, s, bold) > room:
                    self.line(cur, size=s, bold=bold, indent=indent, **kw)
                    cur = word
                else:
                    cur = cand
            if cur.strip():
                self.line(cur, size=s, bold=bold, indent=indent, **kw)

    def space(self, k: float = 1.0) -> None:
        if self.page is not None:
            self.y += self.size * k

    def finish(self) -> bytes:
        if self.page is None:
            self._new()
            self.line("(empty)")
        n = self.doc.page_count
        for i, pg in enumerate(self.doc, 1):
            self.page = pg
            self._text((MARGIN, self.h - 22), f"Reading copy - Page {i} of {n}", 7, False, (0.45, 0.48, 0.55))
        if font()[0]:
            self.doc.subset_fonts()
        return self.doc.tobytes(garbage=3, deflate=True)


def clip(s: str, n: int) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: n - 1] + "\u2026"
