"""Deterministic evidence check: does a value the model reports appear in the lines it cites?

The model proposes (value + cited line ids); this module verifies against the page text, relocates the
citation when the model pointed at the wrong line, and returns the bbox used for click-to-highlight.
Values that cannot be grounded are marked for human review (PRD 6.2: no invented facts).
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher

from app.vision.document import Line

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
_NUM = re.compile(r"\(?-?\$?\s?\d[\d,]*(?:\.\d+)?\)?")
_D_ISO = re.compile(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b")
_D_US = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})\b")
_D_MDY = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b")
_D_DMY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s-]+([A-Za-z]{3,9})\.?[\s,-]+(\d{4})\b")

MONEY_HINTS = ("amount", "total", "limit", "deductible", "rcv", "acv", "depreciation", "reserve", "sublimit",
               "price", "overhead", "subtotal", "tax", "paid", "balance")
# Amounts that are always taken off: printed as "($15,270.00)", "-15,270.00" or "15,270.00" depending on the form.
# They are compared and stored as magnitudes (the raw text is kept), so a sign the model copies or drops cannot flip
# the settlement arithmetic (qwen3.5:9b returned -15270.00 for the estimate's depreciation, which passed the old check).
DEDUCTIONS = {"depreciation", "deductible", "amount", "prior_payments", "amount_paid", "rec_depreciation",
              "nonrec_depreciation", "deductible_water", "deductible_wind_hail"}


MONEY_NAMES = {"building_value", "contents_value", "bi_value", "other_value", "tiv",  # statement-of-values columns
               "op", "remove", "replace",  # estimate columns: O&P, and Xactimate's remove / replace prices
               "profit", "net_claim", "net_payable", "estimate_of_loss", "prior_payments", "estimate_basis_amount"}


def kind_of(name: str) -> str:
    n = name.lower()
    if n in ("qty", "quantity", "hours", "dep_pct", "report_sequence") or n.endswith("_pct"):
        return "number"
    if n in MONEY_NAMES:
        return "money"
    if any(h in n for h in MONEY_HINTS):
        return "money"
    if "date" in n or n in ("period_start", "period_end"):
        return "date"
    if "phone" in n:
        return "phone"
    if "email" in n:
        return "email"
    if n.endswith(("_number", "_id", "_ref")) or n in ("code", "version"):
        return "id"
    return "text"


def norm(s: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(s).lower()).split())


def is_deduction(name: str | None) -> bool:
    return bool(name) and str(name).lower() in DEDUCTIONS


def canonical(value, kind: str, chk: dict, name: str | None = None):
    """Display form of a verified value. Small VLMs sometimes garble the symbols around a correct number
    (qwen3.5:9b wrote "She3500000.00" for "$3,500,000.00"); the digits were checked against the page, so the
    canonical form comes from them. A deduction is kept as its magnitude. Callers keep the raw model text next to it,
    so nothing is overwritten."""
    if kind == "money" and value is not None and (chk or {}).get("status") in ("verified", "relocated", "conflict"):
        d = to_decimal(value)
        if d is not None:
            return f"{abs(d) if is_deduction(name) else d:.2f}"
    return value


def to_decimal(s) -> Decimal | None:
    if s is None:
        return None
    t = str(s).strip()
    neg = t.startswith("(") and t.endswith(")") or t.startswith("-")
    t = re.sub(r"[^\d.]", "", t)
    if not t or t.count(".") > 1:
        return None
    try:
        d = Decimal(t)
    except InvalidOperation:
        return None
    return -d if neg else d


def numbers_in(text: str) -> list[Decimal]:
    return [abs(d) for d in signed_numbers_in(text)]


def signed_numbers_in(text: str) -> list[Decimal]:
    """Printed numbers with their sign: "(1,200.00)" and "-1,200.00" are negative. A hyphen joined to a word or a
    number before it ("PN-456721", "2026-03-05", "$1,000-$2,000") is a separator, not a minus."""
    out = []
    for m in _NUM.finditer(text):
        tok = m.group()
        if tok.startswith("-") and m.start() > 0 and (text[m.start() - 1].isalnum() or text[m.start() - 1] in "$/.-"):
            tok = tok[1:]
        d = to_decimal(tok)
        if d is not None:
            out.append(d)
    return out


def _mk(y: int, m: int, d: int) -> date | None:
    if y < 100:
        y += 2000
    try:
        return date(y, m, d)
    except ValueError:
        return None


def dates_in(text: str) -> list[date]:
    out = []
    for y, m, d in _D_ISO.findall(text):
        out.append(_mk(int(y), int(m), int(d)))
    for m, d, y in _D_US.findall(text):
        out.append(_mk(int(y), int(m), int(d)))
    for mon, d, y in _D_MDY.findall(text):
        if mon[:3].lower() in MONTHS:
            out.append(_mk(int(y), MONTHS[mon[:3].lower()], int(d)))
    for d, mon, y in _D_DMY.findall(text):
        if mon[:3].lower() in MONTHS:
            out.append(_mk(int(y), MONTHS[mon[:3].lower()], int(d)))
    return [x for x in out if x]


def parse_date(s) -> date | None:
    ds = dates_in(str(s or ""))
    return ds[0] if ds else None


def fuzzy_contains(needle: str, hay: str) -> float:
    a, b = norm(needle), norm(hay)
    if not a or not b:
        return 0.0
    if a in b:
        return 1.0
    at, bt = a.split(), b.split()
    best = 0.0
    for size in {max(1, len(at) - 1), len(at), len(at) + 1}:
        for i in range(0, max(1, len(bt) - size + 1)):
            best = max(best, SequenceMatcher(None, a, " ".join(bt[i:i + size])).ratio())
    return best


def _idn(s: str) -> str:
    return re.sub(r"[^a-z0-9@.]", "", str(s).lower()).strip(".")


def _id_tokens(text: str) -> list[str]:
    """Printed tokens for identifier matching. Hyphens, slashes and dots stay inside a token: PAY-77105 is one token."""
    return [t for t in (_idn(x) for x in re.split(r"[\s|,;:()\[\]{}<>\"'#]+", text)) if t]


def id_match(value, text: str) -> tuple[float, bool]:
    """(score, partial) for an identifier. A match must cover whole printed tokens (one, or 2-3 adjacent ones when the
    form prints "PN 456721"); a value that is only part of a token, like 77105 inside PAY-77105, is `partial`."""
    cv = _idn(value)
    toks = _id_tokens(text)
    if not cv or not toks:
        return 0.0, False
    joins = ["".join(toks[i:i + n]) for n in (1, 2, 3) for i in range(len(toks) - n + 1)]
    if cv in joins:
        return 1.0, False
    best = max((SequenceMatcher(None, cv, j).ratio() for j in joins if abs(len(j) - len(cv)) <= 2), default=0.0)
    partial = best < THRESH["id"] and any(cv in j for j in joins)
    return best, partial


def score(value, text: str, kind: str, signed: bool = True) -> float:
    """How well `value` is supported by `text` (0-1). Money is sign-aware unless `signed` is False (deductions)."""
    if value in (None, ""):
        return 0.0
    if kind == "money" and signed:
        v = to_decimal(value)
        return 1.0 if v is not None and any(abs(v - n) < Decimal("0.005") for n in signed_numbers_in(text)) else 0.0
    if kind in ("money", "number"):
        v = to_decimal(value)
        return 1.0 if v is not None and any(abs(abs(v) - n) < Decimal("0.005") for n in numbers_in(text)) else 0.0
    if kind == "date":
        v = parse_date(value)
        if not v:
            return 0.0
        if v in dates_in(text):
            return 1.0
        # OCR often reads handwritten "/" as "1", "l" or "|", or drops it: 03/05/2026 -> 0310512026
        flat = re.sub(r"\s", "", text)
        for mm, dd in ((f"{v.month:02d}", f"{v.day:02d}"), (str(v.month), str(v.day))):
            for sep in ("1", "l", "I", "|", "", "7"):
                if f"{mm}{sep}{dd}{sep}{v.year}" in flat:
                    return 0.9
        return 0.0
    if kind == "phone":
        dv, dt = phone_core(value), re.sub(r"\D", "", text)
        return 1.0 if len(dv) >= 7 and dv in dt else 0.0
    if kind in ("email", "id"):
        cv, ct = re.sub(r"[^a-z0-9@.]", "", str(value).lower()), re.sub(r"[^a-z0-9@.]", "", text.lower())
        if len(cv) <= 3:
            return 1.0 if cv and cv in norm(text).split() else 0.0
        if kind == "id":
            return id_match(value, text)[0]
        if cv in ct:
            return 1.0
        return fuzzy_contains(value, text)
    return fuzzy_contains(value, text)


THRESH = {"text": 0.85, "id": 0.9, "email": 0.9, "date": 0.9}


def _union(lines: list[Line]) -> list[dict]:
    pages: dict[int, list[Line]] = {}
    for l in lines:
        pages.setdefault(l.page, []).append(l)
    return [{"page": p, "bbox": [round(min(l.bbox[0] for l in ls), 4), round(min(l.bbox[1] for l in ls), 4),
                                 round(max(l.bbox[2] for l in ls), 4), round(max(l.bbox[3] for l in ls), 4)],
             "lines": [l.id for l in ls]} for p, ls in pages.items()]


def _tokens(s: str) -> set[str]:
    return {t for t in norm(s).split() if len(t) >= 3 or t.isdigit()}


def verify(value, kind: str, cited: list[str], lmap: dict[str, Line], ordered: list[Line], signed: bool = True) -> dict:
    """Return {status, match, lines, refs, ocr_conf}. status: verified|relocated|partial|unverified|missing.
    `partial`: an identifier that is only part of a printed token (77105 for PAY-77105), shown with its line for review."""
    if value in (None, "") or (isinstance(value, str) and value.strip().lower() in ("not found", "n/a", "none", "null")):
        return {"status": "missing", "match": 0.0, "lines": [], "refs": [], "ocr_conf": None}
    th = THRESH.get(kind, 1.0)
    cl = [lmap[i] for i in dict.fromkeys(cited) if i in lmap]

    def sc(v, text, k):  # the module score with this field's sign rule
        return score(v, text, k, signed)

    if cl and sc(value, " ".join(l.text for l in cl), kind) >= th:
        hits = [l for l in cl if sc(value, l.text, kind) >= th]
        return _result("verified", sc(value, " ".join(l.text for l in cl), kind), hits or cl)
    # relocate: search windows of 1-3 consecutive lines, prefer the ones nearest the cited lines
    pos = {l.id: i for i, l in enumerate(ordered)}
    seeds = [pos[l.id] for l in cl if l.id in pos]
    small = kind in ("money", "number") and len(re.sub(r"\D", "", str(value)).lstrip("0")) < 3
    span = 3 if kind == "text" else 1
    need = _tokens(value) if kind == "text" else set()
    best, best_ev, best_d = 0.0, None, 1e9
    for i in range(len(ordered)):
        for size in range(1, span + 1):
            win = ordered[i:i + size]
            if len(win) < size or len({l.page for l in win}) > 1:
                break
            d = min((0 if i <= j < i + size else min(abs(i - j), abs(i + size - 1 - j)) for j in seeds), default=1e6)
            if small and d > 2:
                continue
            txt = " ".join(l.text for l in win)
            if need and not (need & _tokens(txt)):
                continue
            s = sc(value, txt, kind)
            if s < th:
                continue
            d += size * 0.1
            if s > best + 1e-9 or (abs(s - best) < 1e-9 and d < best_d):
                best, best_ev, best_d = s, win, d
    if best_ev:
        return _result("verified" if cl and best_d <= 1.5 else "relocated", best, best_ev)
    if kind == "id":  # only part of a printed token: show where, never call it verified
        part = [l for l in cl if id_match(value, l.text)[1]] or [l for l in ordered if id_match(value, l.text)[1]][:1]
        if part:
            r = _result("partial", max(id_match(value, l.text)[0] for l in part), part)
            r["note"] = "Only part of a printed reference; check the full identifier"
            return r
    return {"status": "unverified", "match": round(max([sc(value, l.text, kind) for l in cl] or [0.0]), 3),
            "lines": [l.id for l in cl], "refs": _union(cl), "ocr_conf": None}


def _result(status: str, s: float, ev: list[Line]) -> dict:
    confs = [l.conf for l in ev if l.conf is not None]
    return {"status": status, "match": round(s, 3), "lines": [l.id for l in ev], "refs": _union(ev),
            "ocr_conf": round(min(confs), 3) if confs else None}


MODEL_CONF = {"high": 0.9, "medium": 0.7, "low": 0.4}
GROUND = {"verified": 1.0, "relocated": 0.85, "partial": 0.5, "conflict": 0.5, "unverified": 0.3, "missing": 0.0}


def confidence(check: dict, model_conf: str | None) -> float | None:
    if check["status"] == "missing":
        return None
    g = 0.3 if check["status"] == "unverified" else GROUND.get(check["status"], 0.3) * (check.get("match") or 0)
    ocr = check.get("ocr_conf")
    ocr_f = 1.0 if ocr is None else max(0.5, min(1.0, ocr))
    m = MODEL_CONF.get(model_conf or "", 0.6)
    return round((0.8 * g + 0.2 * m) * ocr_f, 3)


_PHONE_EXT = re.compile(r"(?i)\s*(?:x|ext\.?|extension)\s*\.?\s*\d{1,6}\s*$")


def phone_digits(s) -> str:
    """The digits of a phone number without a trailing extension ("512-555-0100 X 1512", "ext. 12")."""
    return re.sub(r"\D", "", _PHONE_EXT.sub("", str(s or "")))


def phone_core(s) -> str:
    """The number itself: its last ten digits, so "+1 512 555 0100" and "512-555-0100 X 1512" are the same phone."""
    return phone_digits(s)[-10:]


def same_value(a, b, kind: str) -> bool:
    """Semantic equality used by the second-opinion check and the eval. Phones compare without their extension and
    country code (27 Nov: the closer look read "512-555-0100 X 1512" for the contact phone 5125550100)."""
    if a in (None, "") or b in (None, ""):
        return a in (None, "") and b in (None, "")
    if kind in ("money", "number"):
        x, y = to_decimal(a), to_decimal(b)
        return x is not None and y is not None and abs(x - y) < Decimal("0.005")
    if kind == "date":
        x, y = parse_date(a), parse_date(b)
        return x is not None and x == y
    if kind == "phone":
        return phone_core(a) == phone_core(b)
    if kind in ("id", "email"):
        return re.sub(r"[^a-z0-9@.]", "", str(a).lower()) == re.sub(r"[^a-z0-9@.]", "", str(b).lower())
    x, y = norm(a), norm(b)
    return x == y or SequenceMatcher(None, x, y).ratio() >= 0.9
