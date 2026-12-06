"""Calibrated field confidence (confidence-v1, A4, 14 Nov 2026).

Today a field is "verified" when its value is found on the line the model cited (grounding.verify). That check says
the text is printed; it does not say the model picked the right printed text, and on scans it trusts whatever OCR
made of the page. This module turns the evidence about one extracted value into a probability that it is right, fitted
on answer keys, and calls the value Verified only above a threshold whose held-out precision is >= 0.99.

The evidence (signals), each a number per field:
  grounding       status verified / relocated (else partial, unverified or conflict) and the match score;
  second reader   the value printed after the field's label, read by rules (vision/kv.py): agree / disagree. Cross-
                  reader disagreement is the strongest error signal for extraction (ExtractConf, arXiv 2606.24420);
                  token log-probabilities and the model's own rating are weak, so the rating is kept at a low weight;
  rows            the table's printed grand total read by rules (vision/rows.py) equals the value (one-sided: a total
                  the field defines differently, with O&P or tax, is no evidence against it);
  checks          arithmetic and order between fields (RCV - depreciation = ACV, policy period about a year, the loss
                  before its report and inspection, the deductible under the limit) and the value's format;
  other documents the same claim, policy, date of loss, insured or address printed in the claim's other documents;
  OCR             the lowest RapidOCR score of the words the value was read from, the page's sharpness (variance of
                  the Laplacian on the ink edges) and contrast (background against ink), all only on scanned pages;
  re-read         the cited region read again at 300 DPI (vision/reread.py), when a value was disputed.

The model is a logistic regression in numpy with sign constraints (agreement can only raise the score, disagreement
only lower it), fitted on standardised signals with an L2 penalty; app/eval/calibrate.py fits it with leave-one-
family-out cross-validation and picks the threshold. A field below the threshold names the signals that failed.

Counterfactual wrong values (14 Nov). On the synthetic answer keys the extraction is almost never wrong (the first
276 values held 4 "errors", all one adjuster-report cause of loss that prints more than its key), so a fit on real
outcomes alone has nothing to learn from. For every money, date, id and phone value the fit also sees the wrong
answers a reader typically gives, each with the check grounding gives it: another value of the same kind printed on
the cited page, nearest first (the model picked the wrong printed text: grounding still verifies it), and the value
with one digit misread (grounding does not find it on the cited line). The threshold must keep precision >= 0.99 on
held-out families with these in, a harsher test than the real error rate; coverage is reported on real values.
Reviewer corrections can be added to the fit later: `x` (the signal numbers stored with each scored field) and
whether the value was right; no document text is needed.

signals-v2 (27 Nov). On the first real claim (CLM-90009, 191 scored values) the signals fired on things that are not
errors, because the fit had only seen synthetic forms with one clean value per label:
  - a "conflict" (two different values printed for one field, both found where they were cited) counted as "not found
    on the line the model cited", which 52 of its 67 conflicts were. A conflict's value is grounded; the conflict is
    its own reason ("Also printed on p. 6: ...") and is never Verified (HOLD), unless the field's label settles it: the
    label confirms this value and none of the others (kv.label_settles);
  - the second reader and the re-read compare in three ways (kv.relation): a model text that goes on after the
    printed one is "partial", no evidence either way (a value cut short still disagrees); a cause code that the
    printed cause names first agrees; phones ignore extension and country code;
  - a closer re-read that misreads a digital page (one letter off, and not printed anywhere in its crop) is no
    disagreement: the text layer is exact, and the model's value is on it;
  - a re-read whose model says "not legible" but returns a value is compared like any other (48 of 80 did that).
A value that fails its format says why ("“Per Attached Schedule” is placeholder text, not a policy number").

API:
  context(doc, doc_type, fields, peers=None, reread=None) -> Context   per document (second reader, rows, quality)
  field_signals(name, field, doc, doc_type, ctx=None) -> dict          the signals of one extracted field
  features(sig) -> dict                                                its numbers, FEATURES order
  score(sig, model=None) -> {"p", "verified", "threshold", "failed", "x", "version"} | None (no weights file)
  annotate(result, doc, doc_type, peers=None, reread=None) -> result   adds field["calibrated"]; values untouched
  assess(doc, doc_type, fields, peers=None, rows_result=None, reread=True) -> {field: {"calibrated", "reread"}}
                                       the extract job's re-read of disputed values and verdict (app.eval measures it)
  calibrate(examples, target=0.99, l2=1.0) -> report;  save_weights(report);  load_weights()
  load_weights() is None without a weights file, and with one fitted under other signals or another verdict rule
  (mismatch: the versions and VETO saved with the weights): its threshold would not mean what it meant in the fit.
"""
from __future__ import annotations

import json
import logging
import math
import re
import time
from dataclasses import dataclass, replace
from dataclasses import field as dfield
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.vision import grounding as g
from app.vision import kv as kvmod
from app.vision import labels as lab
from app.vision.document import DocContent, Line

log = logging.getLogger(__name__)

VERSION = "confidence-v1"
SIGNALS_VERSION = "signals-v2"
WEIGHTS = Path(__file__).with_name("confidence_v1.json")
NARRATIVE = {"summary", "loss_description", "notes", "findings"}  # as tasks/extract.py: paraphrase, cited only

# (feature, sign, what it says when it pulls a value below the threshold). Sign +1: may only raise the score,
# -1: may only lower it, 0: free.
FEATURES: list[tuple[str, int, str]] = [
    ("ground_verified", +1, "Not found on the line the model cited"),
    ("ground_relocated", +1, "Found on another line than the one the model cited"),
    ("ground_match", +1, "The printed text matches only in part"),
    ("kv_agree", +1, "No printed label confirms it"),
    ("kv_disagree", -1, "The value printed after its label reads “{kv_raw}”"),
    ("rows_agree", +1, "The table's printed total was not read"),
    ("check_ok", +1, "No arithmetic or date check confirms it"),
    ("check_bad", -1, "{check_note}"),
    ("format_bad", -1, "{format_note}"),
    ("xdoc_agree", +1, "No other document of the claim confirms it"),
    ("xdoc_disagree", -1, "Another document of this claim prints “{xdoc_peer}”"),
    ("ocr", -1, "Read from a scanned image"),
    ("ocr_doubt", -1, "OCR is unsure of the characters (score {ocr_min})"),
    ("blur", -1, "The scan is blurred"),
    ("low_contrast", -1, "The scan has low contrast"),
    ("model_doubt", -1, "The model rated its answer “{model_confidence}”"),
    ("kind_text", -1, "Free text, matched by its wording"),
    ("reread_agree", +1, "A closer re-read did not confirm it"),
    ("reread_disagree", -1, "A closer re-read of the cited region gives “{reread_value}”"),
]
NAMES = [n for n, _, _ in FEATURES]
SIGNS = np.array([s for _, s, _ in FEATURES], dtype=float)
TEXTS = {n: t for n, _, t in FEATURES}
MODEL_DOUBT = {"high": 0.0, "medium": 0.5, "low": 1.0}
# page quality at a 1,275 px page width (letter at 150 DPI), measured 14 Nov on the synthetic sets: digital renders
# 20,000-27,000 (variance of the Laplacian on the ink edges) and contrast 0.49-0.76; the 200 DPI scans about 7,000
# and 0.44-0.46; the photographed invoice 3,100 and 0.40; fax copies 3,900-5,300 and 0.41-0.53; phone photos 50-240
# and 0.11-0.30. A good scan scores 0; blur grows on a log scale to 1 at SHARP_FLOOR, low contrast linearly to 1 at
# CONTRAST_FLOOR
SHARP_REF, SHARP_FLOOR = 7000.0, 50.0
CONTRAST_REF, CONTRAST_FLOOR = 0.45, 0.10
# fields printed in several documents of one claim, with the names they go by
XDOC = [{"claim_number"}, {"policy_number"}, {"date_of_loss"}, {"insured_name", "named_insured"},
        {"property_address", "loss_location"}]
_XDOC = {n: grp for grp in XDOC for n in grp}


# ---------------------------------------------------------------- per-document context
@dataclass
class Context:
    doc: DocContent
    doc_type: str
    fields: dict
    kv: dict
    rows: object | None
    peers: dict  # field -> [(value, verified, where)] from the claim's other documents
    reread: dict  # field -> re-read result (vision/reread.py)
    lmap: dict
    words: dict  # line id -> [(x0, x1, text, score)]
    checks: dict  # field -> [(ok, note)]
    _quality: dict = dfield(default_factory=dict)

    def quality(self, page_no: int) -> dict | None:
        if page_no not in self._quality:
            p = next((p for p in self.doc.pages if p.number == page_no), None)
            self._quality[page_no] = page_quality(p) if p is not None else None
        return self._quality[page_no]


def context(doc: DocContent, doc_type: str, fields: dict | None = None, *, peers: dict | None = None,
            reread: dict | None = None, rows_result=None) -> Context:
    fields = fields or {}
    try:
        kvs = kvmod.read(doc, doc_type)
    except Exception:  # noqa: BLE001  (a rules reader must never stop an extraction)
        kvs = {}
    rr = rows_result
    if rr is None and doc_type in ROWS_COL:
        try:
            from app.vision import rows as tablerows

            rr = tablerows.read(doc, doc_type)
        except Exception:  # noqa: BLE001
            rr = None
    return Context(doc=doc, doc_type=doc_type, fields=fields, kv=kvs, rows=rr, peers=peers or {}, reread=reread or {},
                   lmap=doc.line_map(), words=_words(doc), checks=_field_checks(doc_type, fields))


def _words(doc: DocContent) -> dict[str, list]:
    """Line id -> its OCR words (x0, x1, text, score): the live `_words` of a freshly read page, else the page meta."""
    out: dict[str, list] = {}
    for p in doc.pages:
        meta_words = (p.meta or {}).get("words") or []
        by_idx: dict[int, list] = {}
        for w in meta_words:
            by_idx.setdefault(int(w[0]), []).append((w[1], w[2], w[3], w[4]))
        for i, ln in enumerate(p.lines):
            ws = getattr(ln, "_words", None)
            if ws:
                out[ln.id] = list(ws)
            elif i in by_idx:
                out[ln.id] = by_idx[i]
    return out


# ---------------------------------------------------------------- page quality
def page_quality(page) -> dict | None:
    """Sharpness and contrast of a page image, at a 1,275 px width: the variance of the Laplacian over the ink and
    the pixels next to it (after a 3x3 median, so sensor noise and speckle do not pass for sharp edges), and the gap
    between the median paper and the median ink grey (Otsu split), 0-1."""
    import cv2

    data = page.image if page is not None else b""
    if not data:
        return None
    arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if arr is None or arr.size == 0:
        return None
    h, w = arr.shape
    if abs(w - 1275) > 40:
        arr = cv2.resize(arr, (1275, max(1, round(h * 1275 / w))), interpolation=cv2.INTER_AREA if w > 1275 else cv2.INTER_CUBIC)
    med = cv2.medianBlur(arr, 3)
    _, ink = cv2.threshold(med, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink_b = ink > 0
    frac = float(ink_b.mean())
    if frac < 0.002 or frac > 0.6:
        return {"sharpness": None, "contrast": None, "ink": round(frac, 4)}
    near = cv2.dilate(ink, np.ones((3, 3), np.uint8)) > 0
    lap = cv2.Laplacian(med, cv2.CV_64F)
    sharp = float(lap[near].var())
    contrast = float(np.median(med[~near]) - np.median(med[ink_b])) / 255.0
    return {"sharpness": round(sharp, 1), "contrast": round(contrast, 4), "ink": round(frac, 4)}


def quality_blur(sharpness: float) -> float:
    """0 for a good scan (>= SHARP_REF), 1 at SHARP_FLOOR and below, on a log scale between."""
    if sharpness is None:
        return 0.0
    s = max(float(sharpness), 1e-6)
    return round(min(1.0, max(0.0, math.log(SHARP_REF / s) / math.log(SHARP_REF / SHARP_FLOOR))), 4)


def quality_low_contrast(contrast: float) -> float:
    if contrast is None:
        return 0.0
    return round(min(1.0, max(0.0, (CONTRAST_REF - float(contrast)) / (CONTRAST_REF - CONTRAST_FLOOR))), 4)


# ---------------------------------------------------------------- checks between fields
ROWS_COL = {"estimate": {"rcv": "total", "depreciation": "depreciation", "acv": "acv", "overhead_profit": "op"},
            "invoice": {"total": "total"}}


def _money(fields: dict, name: str) -> Decimal | None:
    f = fields.get(name)
    return g.to_decimal(f.get("value")) if f and f.get("value") not in (None, "") else None


def _date(fields: dict, name: str) -> date | None:
    f = fields.get(name)
    return g.parse_date(f.get("value")) if f and f.get("value") not in (None, "") else None


def _field_checks(doc_type: str, fields: dict) -> dict[str, list[tuple[bool, str]]]:
    """Consistency rules between the fields of one document: {field: [(ok, note)]}. They never change a value."""
    out: dict[str, list[tuple[bool, str]]] = {}

    def add(names, ok: bool, note: str) -> None:
        for n in names:
            out.setdefault(n, []).append((ok, note))

    if doc_type == "estimate":
        rcv, dep, acv = _money(fields, "rcv"), _money(fields, "depreciation"), _money(fields, "acv")
        if rcv is not None and dep is not None and acv is not None:
            ok = abs(rcv - abs(dep) - acv) <= Decimal("0.02")
            add(("rcv", "depreciation", "acv"), ok, f"RCV {rcv:,.2f} - depreciation {abs(dep):,.2f} is not the ACV {acv:,.2f}")
        op = _money(fields, "overhead_profit")
        if op is not None and rcv is not None:
            add(("overhead_profit",), Decimal(0) <= op < rcv, f"Overhead and profit {op:,.2f} is not below the RCV {rcv:,.2f}")
    if doc_type == "policy":
        a, b = _date(fields, "period_start"), _date(fields, "period_end")
        if a and b:
            days = (b - a).days
            add(("period_start", "period_end"), 300 <= days <= 400, f"The policy period runs {days} days")
        ded, lim = _money(fields, "deductible"), _money(fields, "limit_building")
        if ded is not None and lim is not None:
            add(("deductible",), Decimal(0) <= ded < lim, f"The deductible {ded:,.2f} is not below the building limit")
    order = {"fnol": ("date_of_loss", "date_reported"), "adjuster_report": ("date_of_loss", "inspection_date")}
    if doc_type in order:
        n1, n2 = order[doc_type]
        a, b = _date(fields, n1), _date(fields, n2)
        if a and b:
            days = (b - a).days
            add((n1, n2), 0 <= days <= 365, f"{n2.replace('_', ' ').capitalize()} is {days} days after the date of loss")
    return out


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
LOSS_TYPES = {"water", "fire", "wind", "hail", "theft", "other", "smoke", "flood", "vandalism", "collapse", "mold"}


def format_ok(name: str, kind: str, value) -> bool:
    v = str(value or "").strip()
    if not v:
        return True
    if name == "loss_type":
        return g.norm(v) in LOSS_TYPES
    if kind == "money":
        d = g.to_decimal(v)
        return d is not None and abs(d) < Decimal("1e9")
    if kind == "number":
        return g.to_decimal(v) is not None
    if kind == "date":
        d = g.parse_date(v)
        return d is not None and 1990 <= d.year <= 2040
    if kind == "phone":
        return len(g.phone_digits(v)) in (10, 11)
    if kind == "email":
        return bool(_EMAIL.match(v))
    if kind == "id":
        return bool(re.search(r"\d", v)) or name == "version"
    return len(re.findall(r"[A-Za-z]", v)) >= 2


# words a form prints in an identifier's box when the number is somewhere else
_PLACEHOLDER = re.compile(r"(?i)\b(?:per|see|attached|schedule|tbd|tba|pending|various|unknown|n/?a|none|applied\s+for|"
                          r"to\s+follow|on\s+file|refer)\b")


def format_note(name: str, kind: str, value) -> str:
    """Why a value fails its format, in words a reviewer can act on."""
    v = str(value or "").strip()
    what = name.replace("_", " ")
    if name == "loss_type":
        return f"“{v}” is not one of the loss types ({', '.join(sorted(LOSS_TYPES))})"
    if kind == "id":
        if _PLACEHOLDER.search(v):
            return f"“{v}” is placeholder text, not a {what}"
        return f"“{v}” has no digits, so it is not a {what}"
    if kind == "phone":
        return f"“{v}” is not a 10-digit phone number"
    if kind == "email":
        return f"“{v}” is not an email address"
    if kind == "date":
        return f"“{v}” is not a date between 1990 and 2040"
    if kind in ("money", "number"):
        return f"“{v}” is not an amount"
    return f"“{v}” has no words in it"


# ---------------------------------------------------------------- OCR words of a value
def _digit_variants(value, raw, kind: str) -> set[str]:
    out = {re.sub(r"\D", "", str(x)) for x in (value, raw) if x not in (None, "")}
    if kind == "date":
        d = g.parse_date(value)
        if d:
            out |= {f"{d.month:02d}{d.day:02d}{d.year}", f"{d.month}{d.day}{d.year}", f"{d.day:02d}{d.month:02d}{d.year}",
                    f"{d.year}{d.month:02d}{d.day:02d}", f"{d.day}{d.year}", f"{d.month:02d}{d.day:02d}{d.year % 100:02d}"}
    if kind == "money":
        dv = g.to_decimal(value)
        if dv is not None:
            out.add(re.sub(r"\D", "", f"{abs(dv):.2f}"))
    return {x for x in out if x}


def value_words(value, raw, kind: str, line_ids: list[str], words: dict) -> list[tuple[str, float | None]]:
    """The OCR words (text, score) on the evidence lines that make up the value: words whose digits are part of the
    value's digits (numbers, dates, ids, phones), or that share a word with it (text)."""
    cand = [w for i in line_ids for w in words.get(i, [])]
    if not cand:
        return []
    if kind in ("money", "number", "date", "phone", "id"):
        variants = _digit_variants(value, raw, kind)
        out = []
        for _, _, t, s in cand:
            wd = re.sub(r"\D", "", str(t))
            if len(wd) >= 2 and any(wd in v or (len(v) >= 3 and v in wd) for v in variants):
                out.append((t, s))
        return out
    toks = {t for t in g.norm(value).split() if len(t) >= 3}
    return [(t, s) for _, _, t, s in cand if toks & set(g.norm(t).split())]


# ---------------------------------------------------------------- signals
def field_signals(name: str, f: dict, doc: DocContent, doc_type: str, ctx: Context | None = None) -> dict:
    """Everything known about one extracted value, as named signals (numbers, plus the texts the review shows)."""
    if ctx is None:
        ctx = context(doc, doc_type, {name: f})
    value = f.get("value")
    kind = f.get("kind") or g.kind_of(name)
    chk = f.get("check") or {}
    status = chk.get("status") or ("missing" if value in (None, "") else "unverified")
    sig: dict = {"field": name, "kind": kind, "value": value, "status": status, "narrative": name in NARRATIVE,
                 "model_confidence": f.get("model_confidence")}
    # form-v1.9: a loss type read from a description box (no KIND OF LOSS box) is never Verified; its note, with the
    # box and page, is the first reason the review shows (tasks/extract._mark_described)
    if (chk.get("described") or {}).get("note"):
        sig["described_note"] = chk["described"]["note"]
    # a conflict's value was found where it was cited (tasks/extract._pick only lets verified values conflict); the
    # conflict is a separate question, which printed value is the field's
    grounded = status in ("verified", "conflict")
    sig["ground_verified"] = float(grounded)
    sig["ground_relocated"] = float(status == "relocated")
    sig["ground_match"] = float(chk.get("match") or 0.0) if grounded or status == "relocated" else 0.0

    k = ctx.kv.get(name)
    cmp = kvmod.compare(value, k, name)
    sig["kv"] = cmp
    sig["kv_agree"], sig["kv_disagree"] = float(cmp == "agree"), float(cmp == "disagree")
    if k is not None:
        sig.update({"kv_value": k.value, "kv_raw": k.raw, "kv_label": k.label, "kv_lines": k.lines, "kv_how": k.how, "kv_page": k.page,
                    "kv_bbox": k.bbox})

    alts = [a for a in chk.get("alternatives") or [] if isinstance(a, dict) and a.get("value") not in (None, "")]
    sig["alternatives"] = alts
    settled = status == "conflict" and bool(alts) and kvmod.label_settles(name, value, [a["value"] for a in alts], k)
    sig["settled_by_label"] = settled
    sig["conflict"] = float(status == "conflict" and not settled)
    if sig["conflict"]:
        sig["conflict_note"] = conflict_note(chk, alts)

    sig["rows_agree"] = float(_rows_agree(ctx, name, value))

    checks = ctx.checks.get(name) or []
    bad = [n for ok, n in checks if not ok]
    sig["check_ok"] = float(bool(checks) and not bad)
    sig["check_bad"] = float(bool(bad))
    if bad:
        sig["check_note"] = bad[0]
    sig["format_bad"] = float(not format_ok(name, kind, value))
    if sig["format_bad"]:
        sig["format_note"] = format_note(name, kind, value)

    agree, peer = _xdoc(ctx, name, value, kind)
    sig["xdoc_agree"], sig["xdoc_disagree"] = float(agree is True), float(agree is False)
    if peer is not None:
        sig["xdoc_peer"] = peer

    line_ids = [i for i in (chk.get("lines") or f.get("model_lines") or []) if i in ctx.lmap]
    lines: list[Line] = [ctx.lmap[i] for i in line_ids]
    pages = {ln.page: next((p for p in ctx.doc.pages if p.number == ln.page), None) for ln in lines}
    is_ocr = any(ln.conf is not None for ln in lines) or any(p is not None and p.source in ("ocr", "none")
                                                             for p in pages.values())
    sig["ocr"] = float(is_ocr)
    ocr_min = None
    if is_ocr:
        ws = value_words(value, f.get("raw_value"), kind, line_ids, ctx.words)
        scores = [s for _, s in ws if s is not None]
        if scores:
            ocr_min = min(scores)
        else:
            confs = [ln.conf for ln in lines if ln.conf is not None]
            ocr_min = min(confs) if confs else None
        sig["ocr_words"] = [t for t, _ in ws][:6]
    sig["ocr_min"] = None if ocr_min is None else round(float(ocr_min), 3)
    sig["ocr_doubt"] = float(max(0.0, 1.0 - ocr_min)) if ocr_min is not None else 0.0
    blur = low = 0.0
    if is_ocr:
        qs = [ctx.quality(n) for n in pages]
        qs = [q for q in qs if q and q.get("sharpness") is not None]
        if qs:
            sharp = min(q["sharpness"] for q in qs)
            con = min(q["contrast"] for q in qs)
            sig["sharpness"], sig["contrast"] = sharp, con
            blur = quality_blur(sharp)
            low = quality_low_contrast(con)
    sig["blur"], sig["low_contrast"] = round(blur, 4), round(low, 4)
    sig["model_doubt"] = MODEL_DOUBT.get(f.get("model_confidence") or "", 0.5)
    sig["kind_text"] = float(kind == "text" and name != "loss_type")

    rr = ctx.reread.get(name)
    ra = rd = 0.0
    sig["reread"] = None
    if rr and rr.get("value") not in (None, ""):
        rel = kvmod.relation(value, rr["value"], kind, name)
        if rel == "disagree" and not is_ocr and grounded and float(chk.get("match") or 0) >= 0.999 \
                and not _printed_in(rr["value"], kind, line_ids + [i for i in sig.get("kv_lines") or []], ctx):
            rel = "misread"  # a digital page's text is exact; a crop read that is printed nowhere in it is a slip
        sig["reread"] = rel
        if rel == "agree":
            ra = 1.0
        elif rel == "disagree":
            rd = 1.0
            sig["reread_value"] = rr.get("raw") or rr["value"]
    sig["reread_agree"], sig["reread_disagree"] = ra, rd
    sig["has_region"] = bool(chk.get("refs") or line_ids or k is not None)
    return sig


def _printed_in(value, kind: str, line_ids: list[str], ctx: Context) -> bool:
    """Whether exactly this value is printed on one of these lines: a crop read that is printed nowhere in its crop's
    text layer is a slip, not another value (grounding's fuzzy match would find a one-letter slip "printed")."""
    lines = [ctx.lmap[i] for i in dict.fromkeys(line_ids) if i in ctx.lmap]
    if kind in ("email", "id"):
        clean = lambda s: re.sub(r"[^a-z0-9@.]", "", str(s).lower())  # noqa: E731
        return bool(clean(value)) and any(clean(value) in clean(ln.text) for ln in lines)
    if kind == "text":
        return bool(g.norm(value)) and any(f" {g.norm(value)} " in f" {g.norm(ln.text)} " for ln in lines)
    return any(g.score(value, ln.text, kind) >= 1.0 for ln in lines)


def conflict_note(chk: dict, alts: list[dict]) -> str:
    """The reason a conflict gives: the other printed value and its page, or the rule's own note."""
    if alts:
        a = alts[0]
        pages = sorted({r.get("page") for r in a.get("refs") or [] if r.get("page") is not None})
        where = f"p. {', '.join(str(p) for p in pages)}" if pages else "another page"
        more = f" (and {len(alts) - 1} more)" if len(alts) > 1 else ""
        return f"Also printed on {where}: “{a['value']}”{more}; a person picks the right one"
    return chk.get("note") or "Different values are printed for this field; a person picks the right one"


def _rows_agree(ctx: Context, name: str, value) -> bool:
    col = ROWS_COL.get(ctx.doc_type, {}).get(name)
    rr = ctx.rows
    if not col or rr is None or value in (None, ""):
        return False
    v = g.to_decimal(value)
    if v is None:
        return False
    cands = []
    tot = getattr(rr, "totals", None) or {}
    if (tot.get("values") or {}).get(col) is not None:
        cands.append(tot["values"][col])
    for s in getattr(rr, "subtotals", None) or []:
        if s.get("ok") and s.get("scope") == "all" and (s.get("values") or {}).get(col) is not None:
            cands.append(s["values"][col])
    for c in cands:
        d = g.to_decimal(c)
        if d is not None and abs(abs(d) - abs(v)) < Decimal("0.005"):
            return True
    return False


def _xdoc(ctx: Context, name: str, value, kind: str) -> tuple[bool | None, str | None]:
    """True: another document of the claim prints the same value; False: none does and a verified one differs."""
    grp = _XDOC.get(name)
    if not grp or value in (None, ""):
        return None, None
    peers = [p for n in grp for p in ctx.peers.get(n, [])]
    if not peers:
        return None, None
    for v, _, _ in peers:
        if kvmod._same(value, v, kind, name):
            return True, None
    differ = [v for v, verified, _ in peers if verified]
    if differ:
        return False, str(differ[0])
    return None, None


def features(sig: dict) -> dict[str, float]:
    return {n: float(sig.get(n) or 0.0) for n in NAMES}


# ---------------------------------------------------------------- the fitted model
@dataclass
class Model:
    names: list[str]
    w: np.ndarray
    b: float
    threshold: float
    version: str = VERSION
    meta: dict = dfield(default_factory=dict)

    def prob(self, x: dict[str, float]) -> float:
        z = self.b + sum(float(self.w[i]) * float(x.get(n, 0.0)) for i, n in enumerate(self.names))
        return 1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, z))))

    def contributions(self, x: dict[str, float]) -> dict[str, float]:
        return {n: float(self.w[i]) * float(x.get(n, 0.0)) for i, n in enumerate(self.names)}


def mismatch(data: dict) -> str | None:
    """Why a weights file does not fit this code, or None. Its threshold was picked for one set of signals and under
    one verdict rule (VETO): applied under others it means something else. 14 Nov: weights fitted minutes before the
    veto kept the threshold the vetoed wrong values had forced up (0.942 instead of 0.840), and a right, grounded
    carrier name went to review."""
    want = {"version": VERSION, "signals_version": SIGNALS_VERSION, "kv_version": kvmod.VERSION,
            "labels_version": lab.VERSION, "veto": list(VETO), "hold": list(HOLD)}
    for k, v in want.items():
        if data.get(k) != v:
            return f"fitted with {k} {data.get(k)!r}, this code has {v!r}"
    unknown = sorted(set(data.get("features") or []) - set(NAMES))
    return f"fitted on unknown signals {unknown}" if unknown else None


@lru_cache(maxsize=4)
def _load(path: str, mtime: float) -> Model | None:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    why = mismatch(data)
    if why:  # the grounding check decides review, as without a weights file, until the model is fitted again
        log.warning("confidence weights %s not used: %s (refit: python -m app.eval.calibrate fit --write)", path, why)
        return None
    names = data["features"]
    return Model(names=names, w=np.array([data["weights"][n] for n in names], dtype=float), b=float(data["bias"]),
                 threshold=float(data["threshold"]), version=data.get("version", VERSION), meta=data)


def load_weights(path: Path | None = None) -> Model | None:
    """The fitted model, or None without a weights file or with one fitted under other signals or another verdict
    rule (`mismatch`)."""
    p = Path(path or WEIGHTS)
    if not p.exists():
        return None
    return _load(str(p), p.stat().st_mtime)


def supports(sig: dict) -> list[str]:
    """The confirmations this field can have besides grounding: the value after its printed label (when the second
    reader has labels for it and does not already disagree), the claim's other documents, a table's printed total."""
    name = str(sig.get("field") or "")
    out = []
    if lab.labels_for(name) and sig.get("kv") != "disagree":
        out.append("kv_agree")
    if name in _XDOC:
        out.append("xdoc_agree")
    if any(name in cols for cols in ROWS_COL.values()):
        out.append("rows_agree")
    return out


def explain(sig: dict, model: Model, x: dict[str, float] | None = None, top: int = 3) -> list[dict]:
    """The signals that pull the score down: present doubts (negative weight) and a failed grounding check, largest
    first; then the confirmations the field lacks (`supports`), largest first. Without the second group a value that
    is short of the threshold only for want of a second confirmation (a carrier printed in a letterhead, with no label
    to read it from) went to review with no reason given."""
    x = x or features(sig)
    out, missing = [], []
    info = {k: v for k, v in sig.items() if isinstance(v, (str, int, float)) and v is not None}
    can = set(supports(sig))
    for i, n in enumerate(model.names):
        w = float(model.w[i])
        if abs(w) < 1e-6:
            continue
        xv = float(x.get(n, 0.0))
        into = out
        if w < 0 and xv > 0:
            c = w * xv
        elif w > 0 and n in ("ground_verified",) and xv == 0 and sig.get("status") not in ("relocated",):
            c = -w  # grounding failed: the check people know
        elif w > 0 and n in can and xv == 0:
            c, into = -w, missing
        else:
            continue
        try:
            text = TEXTS.get(n, n).format(**{**{"kv_raw": "", "check_note": "", "kind": sig.get("kind"), "xdoc_peer": "",
                                                  "ocr_min": "", "model_confidence": "", "reread_value": "",
                                                  "format_note": f"Not a valid {sig.get('kind')}"}, **info})
        except (KeyError, ValueError, IndexError):
            text = TEXTS.get(n, n)
        if n == "kv_agree" and sig.get("kv") == "partial" and sig.get("kv_raw"):
            text = f"Its label prints more than this: “{sig['kv_raw']}”"
        into.append({"signal": n, "text": text, "effect": round(c, 3)})
    out.sort(key=lambda r: r["effect"])
    missing.sort(key=lambda r: r["effect"])
    return (out + missing)[:top]


# Rules validate (PRD §6): a value its own checks reject is never Verified, whatever its score: a sum it breaks
# (RCV - depreciation != ACV), a format it fails, or a verified different value in another document of the claim.
# The score stays as fitted; only the verdict is vetoed, and app/eval/calibrate.py picks the threshold under the same
# rule. On the 14 Nov calibration these fired on 233 values, 229 of them wrong; without the veto two depreciation
# values read as the RCV (a failed sum) were Verified at p 0.995 and 0.999.
VETO = ("check_bad", "format_bad", "xdoc_disagree")
# never Verified either (signals-v2): two different values are printed for the field and its label does not settle
# which one is its; the score says how surely this value is read right, a person picks between the two
HOLD = ("conflict",)


def vetoes(x: dict) -> list[str]:
    return [n for n in VETO if float(x.get(n) or 0.0) > 0]


def holds(sig: dict) -> list[str]:
    return [n for n in HOLD if float(sig.get(n) or 0.0) > 0]


def score(sig: dict, model: Model | None = None) -> dict | None:
    model = model or load_weights()
    if model is None:
        return None
    x = features(sig)
    p = model.prob(x)
    veto = vetoes(x)
    hold = holds(sig)
    described = sig.get("described_note")
    ok = p >= model.threshold and not sig.get("narrative") and not veto and not hold and not described
    failed: list[str] = []
    if not ok:
        why = explain(sig, model, x, top=len(model.names))
        why = [r for r in why if r["signal"] in veto] + [r for r in why if r["signal"] not in veto]
        failed = [r["text"] for r in why[:max(3, len(veto))]]
        if hold:
            failed = [sig.get("conflict_note") or conflict_note({}, [])] + failed[:2]
        if described:
            failed = [described] + failed[:2]
        failed = failed or [f"Only its cited line supports it (score {p:.2f}, Verified from {model.threshold:.2f})"]
    # what the field's own label prints when that is something else: a reviewer can take it with one click (stored as a
    # correction; the AI value stays in the history). A rules reading offered to a person, never applied by itself.
    # Structured kinds only: the second reader checks an id, amount, date, phone or email by its kind, while free text
    # after a label can be any words ("At time of loss, the basis of adjustment shall be as follows:"); there the
    # label's text stays a reason.
    label_value = None
    if not ok and sig.get("kv") == "disagree" and sig.get("kv_value") not in (None, "") and sig.get("kind") != "text":
        label_value = {"value": str(sig["kv_value"]), "page": sig.get("kv_page"),
                       "bbox": list(sig["kv_bbox"]) if sig.get("kv_bbox") else None, "lines": sig.get("kv_lines") or []}
    return {"p": round(p, 4), "verified": bool(ok), "threshold": round(model.threshold, 4), "version": model.version,
            "signals": SIGNALS_VERSION, "failed": failed, "veto": veto, "conflict": bool(hold),
            "settled_by_label": bool(sig.get("settled_by_label")), "reread": sig.get("reread"),
            "label_value": label_value, "x": {k: round(v, 4) for k, v in x.items() if v}}


def annotate(result: dict, doc: DocContent, doc_type: str, *, peers: dict | None = None, reread: dict | None = None,
             rows_result=None, model: Model | None = None) -> dict:
    """Score every extracted field of one document in place: field["calibrated"] = score(...) (None without a weights
    file). The value, its check and the old confidence are left as they are."""
    model = model or load_weights()
    fields = result.get("fields") or {}
    if model is None or not fields:
        return result
    ctx = context(doc, doc_type, fields, peers=peers, reread=reread, rows_result=rows_result)
    for name, f in fields.items():
        if f.get("value") in (None, "") or name in NARRATIVE:
            continue
        f["calibrated"] = score(field_signals(name, f, doc, doc_type, ctx), model)
    return result


def assess(doc: DocContent, doc_type: str, fields: dict, *, peers: dict | None = None, rows_result=None,
           reread: bool = True, model: Model | None = None) -> dict:
    """What the extract job stores next to each extracted value (services/pipeline.py), and what app.eval measures:
    for the values the signals dispute, a closer re-read of the cited region (vision/reread.py, at most
    reread.MAX_PER_DOC short model calls; a failed call is recorded, never raised), then the calibrated verdict with
    the re-read as a signal (None without weights). {field: {"calibrated": {...}, "reread": {...}}}; values untouched."""
    from app.vision import reread as rr

    if not fields:
        return {}
    model = model or load_weights()
    ctx = context(doc, doc_type, fields, peers=peers, rows_result=rows_result)
    sigs = {n: field_signals(n, f, doc, doc_type, ctx) for n, f in fields.items()
            if f.get("value") not in (None, "") and n not in NARRATIVE}
    out: dict = {}
    if reread:
        for n in rr.plan(sigs):
            try:
                res = rr.reread_field(doc, doc_type, n, fields[n], sigs[n])
            except Exception as e:  # noqa: BLE001  (a failed re-read leaves the field as it was)
                res = {"version": rr.VERSION, "status": "failed", "value": None, "error": f"{type(e).__name__}: {e}"[:200]}
            out.setdefault(n, {})["reread"] = res
            if res.get("value") not in (None, ""):
                ctx.reread[n] = res
                sigs[n] = field_signals(n, fields[n], doc, doc_type, ctx)
    if model is not None:
        for n, sig in sigs.items():
            out.setdefault(n, {})["calibrated"] = score(sig, model)
    return out


def peers_from(docs: list[tuple[str, dict]]) -> dict[str, dict]:
    """{document key: {field: [(value, verified, other key)]}} for documents of one claim, from their fields."""
    out: dict[str, dict] = {}
    for key, fields in docs:
        mine: dict = {}
        for other, ofields in docs:
            if other == key:
                continue
            for n, f in (ofields or {}).items():
                if n in _XDOC and f.get("value") not in (None, ""):
                    mine.setdefault(n, []).append((f["value"], (f.get("check") or {}).get("status") == "verified", other))
        out[key] = mine
    return out


# ---------------------------------------------------------------- counterfactual wrong values
MISREAD = {"0": "8", "1": "7", "2": "7", "3": "8", "4": "9", "5": "6", "6": "5", "7": "1", "8": "3", "9": "4"}
_MONEY_TXT = re.compile(r"\d{1,3}(?:,\d{3})+\.\d{2}\b|\b\d+\.\d{2}\b")
_ID_TXT = re.compile(r"\b[A-Z]{1,6}(?:-[A-Z0-9]{1,8})*-?\d{3,}[A-Z0-9-]*\b")
_PHONE_TXT = re.compile(r"\(?\b\d{3}\)?[\s.-]?\d{3}[\s.-]\d{4}\b")
CF_KINDS = ("money", "date", "id", "phone")


def _values_in(text: str, kind: str) -> list[str]:
    if kind == "money":
        return [str(g.to_decimal(m.group(0))) for m in _MONEY_TXT.finditer(text) if g.to_decimal(m.group(0)) is not None]
    if kind == "date":
        return [d.isoformat() for d in g.dates_in(text)]
    if kind == "id":
        return [m.group(0) for m in _ID_TXT.finditer(text)]
    if kind == "phone":
        return [m.group(0) for m in _PHONE_TXT.finditer(text)]
    return []


def counterfactuals(name: str, f: dict, truth, doc: DocContent, ordered: list[Line] | None = None) -> list[dict]:
    """Wrong answers a reader could have given for this field, as extracted fields with the check grounding gives
    them: (1) the nearest other value of the same kind printed on the cited page, cited where it is printed;
    (2) the value with one digit misread (a middle digit, 3->8, 5->6 ...), cited where the value was."""
    kind = f.get("kind") or g.kind_of(name)
    if kind not in CF_KINDS or f.get("value") in (None, ""):
        return []
    lmap = doc.line_map()
    chk = f.get("check") or {}
    cited = [i for i in (chk.get("lines") or f.get("model_lines") or []) if i in lmap]
    if not cited:
        return []
    ordered = ordered if ordered is not None else doc.lines
    page = lmap[cited[0]].page
    pos = {ln.id: i for i, ln in enumerate(ordered)}
    c0 = pos.get(cited[0], 0)
    out: list[dict] = []
    best = None
    for ln in ordered:
        if ln.page != page:
            continue
        for v in _values_in(ln.text, kind):
            if g.same_value(v, truth, kind) or g.same_value(v, f["value"], kind):
                continue
            d = abs(pos[ln.id] - c0)
            if best is None or d < best[0]:
                best = (d, v, ln.id)
    if best is not None:
        _, v, lid = best
        out.append({"value": v, "kind": kind, "check": g.verify(v, kind, [lid], lmap, ordered),
                    "model_lines": [lid], "model_confidence": f.get("model_confidence"), "counterfactual": "other_value"})
    sv = str(f["value"])
    digits = [i for i, ch in enumerate(sv) if ch.isdigit()]
    if digits:
        i = digits[len(digits) // 2]
        v2 = sv[:i] + MISREAD[sv[i]] + sv[i + 1:]
        if not g.same_value(v2, truth, kind):
            out.append({"value": v2, "kind": kind, "check": g.verify(v2, kind, cited, lmap, ordered),
                        "model_lines": cited, "model_confidence": f.get("model_confidence"), "counterfactual": "misread"})
    return out


# ---------------------------------------------------------------- examples
@dataclass
class Example:
    x: dict[str, float]
    y: int  # 1 = the value was right
    group: str  # held out together (a document family; for corrections, the claim)
    field: str = ""
    kind: str = ""
    status: str = ""  # grounding status (today's "verified")
    key: str = ""
    set: str = ""
    sig: dict = dfield(default_factory=dict)


def label_right(value, truth, kind: str) -> bool:
    """Calibration label: would a reviewer accept the value? As the eval's same_value, except free text that contains
    its key: the adjuster report prints "Pipe burst (confirmed) - failed copper supply line fitting in utility room"
    where the key says "Pipe burst". The eval's own metric is unchanged; only the labels the fit learns from are."""
    if g.same_value(value, truth, kind):
        return True
    if kind == "text":
        a, b = g.norm(str(value or "")), g.norm(str(truth or ""))
        return len(b) >= 4 and a.startswith(b)
    return False


def examples_from_records(docs: list[tuple[dict, DocContent]], counterfactual: bool = True) -> list[Example]:
    """Calibration records (app/eval/calibrate.py) with their loaded documents -> labelled examples, with the
    counterfactual wrong values of every right money, date, id and phone value (set "counterfactual")."""
    by_claim: dict[str, list] = {}
    for d, _ in docs:
        by_claim.setdefault(str(d.get("claim") or d["key"]), []).append((d["key"], d["fields"]))
    peers: dict[str, dict] = {}
    for members in by_claim.values():
        peers.update(peers_from(members))
    out = []
    for d, doc in docs:
        ctx = context(doc, d["doc_type"], d["fields"], peers=peers.get(d["key"]), reread=d.get("reread"))
        ordered = doc.lines
        for name, f in d["fields"].items():
            if name not in d["gt"] or f.get("value") in (None, "") or name in NARRATIVE:
                continue
            sig = field_signals(name, f, doc, d["doc_type"], ctx)
            y = int(label_right(f["value"], d["gt"][name], g.kind_of(name)))
            out.append(Example(x=features(sig), y=y, group=d.get("family") or d["key"], field=name, kind=sig["kind"],
                               status=sig["status"], key=d["key"], set=d.get("set", ""),
                               sig={k: v for k, v in sig.items() if not isinstance(v, (list, dict))}))
            if not counterfactual or not y:
                continue
            for cf in counterfactuals(name, f, d["gt"][name], doc, ordered):
                # the checks between fields see the wrong value; no re-read was made for it
                cctx = replace(ctx, checks=_field_checks(d["doc_type"], {**d["fields"], name: cf}),
                               reread={k: v for k, v in ctx.reread.items() if k != name})
                cs = field_signals(name, cf, doc, d["doc_type"], cctx)
                out.append(Example(x=features(cs), y=0, group=d.get("family") or d["key"], field=name, kind=cs["kind"],
                                   status=cs["status"], key=f"{d['key']}#{cf['counterfactual']}", set="counterfactual",
                                   sig={k: v for k, v in cs.items() if not isinstance(v, (list, dict))}))
    return out


def examples_from_corrections(rows: list[dict]) -> list[Example]:
    """Reviewer outcomes as examples: [{"x": {signal: number}, "correct": bool, "group": claim, "field": name}]. The
    numbers are the `x` stored in field["calibrated"] when the value was scored, so no document text is needed."""
    return [Example(x={n: float((r.get("x") or {}).get(n, 0.0)) for n in NAMES}, y=int(bool(r["correct"])),
                    group=str(r.get("group") or "corrections"), field=r.get("field", ""), kind=r.get("kind", ""),
                    status=r.get("status", ""), key=str(r.get("key", "")), set="corrections",
                    sig={"conflict": float(bool(r.get("conflict")))}) for r in rows]


# ---------------------------------------------------------------- fitting (numpy only)
def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))


def _newton(A: np.ndarray, y: np.ndarray, pen: np.ndarray, beta0: np.ndarray, iters: int = 100) -> np.ndarray:
    """L2-penalised logistic regression by Newton steps with step halving: minimises
    sum(log(1 + e^s) - y s) + 0.5 * sum(pen * beta^2), s = A beta."""
    beta = beta0.copy()

    def obj(b):
        s = A @ b
        return float(np.sum(np.logaddexp(0.0, s) - y * s) + 0.5 * np.sum(pen * b * b))

    f0 = obj(beta)
    for _ in range(iters):
        p = _sigmoid(A @ beta)
        grad = A.T @ (p - y) + pen * beta
        H = (A * (p * (1 - p))[:, None]).T @ A + np.diag(pen + 1e-9)
        step = np.linalg.solve(H, grad)
        t, nb, f1 = 1.0, None, f0
        while t > 1e-6:
            cand = beta - t * step
            fc = obj(cand)
            if fc <= f0 + 1e-12:
                nb, f1 = cand, fc
                break
            t *= 0.5
        if nb is None:  # no step lowers the objective: at the optimum (to rounding)
            break
        done = abs(f0 - f1) < 1e-10 * max(1.0, abs(f0))
        beta, f0 = nb, f1
        if done:
            break
    return beta


def fit(X: np.ndarray, y: np.ndarray, signs: np.ndarray = SIGNS, l2: float = 1.0) -> tuple[np.ndarray, float]:
    """Sign-constrained, L2-penalised logistic regression on standardised features (active set over Newton fits).
    Returns raw-scale weights and bias. A feature constant in the data gets weight 0."""
    n, d = X.shape
    mu, sd = X.mean(0), X.std(0)
    live = sd > 1e-9
    sd = np.where(live, sd, 1.0)
    Z = (X - mu) / sd
    ybar = float(np.clip(y.mean(), 1e-3, 1 - 1e-3)) if n else 0.5
    free = [j for j in range(d) if live[j]]
    fixed = [j for j in range(d) if live[j] and j not in free]
    w = np.zeros(d)
    b = math.log(ybar / (1 - ybar))
    for _ in range(4 * d + 4):
        A = np.hstack([Z[:, free], np.ones((n, 1))])
        pen = np.r_[np.full(len(free), l2), 0.0]
        beta0 = np.r_[w[free], b]
        beta = _newton(A, y.astype(float), pen, beta0)
        w = np.zeros(d)
        w[free] = beta[:-1]
        b = float(beta[-1])
        viol = [j for j in free if signs[j] * w[j] < -1e-10]
        if viol:
            j = min(viol, key=lambda j: signs[j] * w[j])
            free.remove(j)
            fixed.append(j)
            w[j] = 0.0
            continue
        # a feature held at 0 comes back when the loss falls by moving it the allowed way
        p = _sigmoid(Z @ w + b)
        gz = Z.T @ (p - y)
        back = [j for j in fixed if signs[j] * gz[j] < -1e-6 and signs[j] != 0]
        if back:
            j = min(back, key=lambda j: signs[j] * gz[j])
            fixed.remove(j)
            free.append(j)
            continue
        break
    w_raw = w / sd
    b_raw = b - float(np.sum(w * mu / sd))
    return w_raw, b_raw


def _prob(X: np.ndarray, w: np.ndarray, b: float) -> np.ndarray:
    return _sigmoid(X @ w + b)


def wilson_low(k: int, n: int, z: float = 1.96) -> float | None:
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round((c - r) / den, 4)


def ece(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0, 1, bins + 1)
    tot = 0.0
    for i in range(bins):
        m = (p >= edges[i]) & ((p < edges[i + 1]) if i < bins - 1 else (p <= 1.0))
        if m.any():
            tot += m.sum() / len(p) * abs(y[m].mean() - p[m].mean())
    return round(float(tot), 4)


def auc(p: np.ndarray, y: np.ndarray) -> float | None:
    pos, neg = p[y == 1], p[y == 0]
    if not len(pos) or not len(neg):
        return None
    order = np.argsort(np.r_[pos, neg], kind="mergesort")
    ranks = np.empty(len(order))
    vals = np.r_[pos, neg][order]
    i = 0
    while i < len(vals):  # average ranks over ties
        j = i
        while j + 1 < len(vals) and vals[j + 1] == vals[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return round(float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))), 4)


def pick_threshold(p: np.ndarray, y: np.ndarray, target: float = 0.99, min_n: int = 20) -> float:
    """The lowest threshold t whose selection {p >= t} has precision >= target (and at least min_n values); above
    every score (nothing verified) when there is none."""
    for t in np.unique(p):
        sel = p >= t
        if sel.sum() >= min_n and y[sel].mean() >= target:
            return float(t)
    return 1.01


def _sel_stats(sel: np.ndarray, y: np.ndarray) -> dict:
    k, n = int(y[sel].sum()), int(sel.sum())
    return {"verified": n, "verified_correct": k, "precision": round(k / n, 4) if n else None,
            "coverage": round(n / len(y), 4) if len(y) else None, "wilson_low": wilson_low(k, n),
            "errors_verified": n - k, "errors_caught": int(((~sel) & (y == 0)).sum()), "errors": int((y == 0).sum())}


def calibrate(examples: list[Example], target: float = 0.99, l2: float = 1.0) -> dict:
    """Leave-one-group-out fit and threshold; the final weights are fitted on every example."""
    X = np.array([[e.x.get(n, 0.0) for n in NAMES] for e in examples], dtype=float)
    y = np.array([e.y for e in examples], dtype=float)
    groups = np.array([e.group for e in examples])
    oof = np.zeros(len(y))
    for gname in sorted(set(groups)):
        te = groups == gname
        w, b = fit(X[~te], y[~te], SIGNS, l2)
        oof[te] = _prob(X[te], w, b)
    veto = np.array([bool(vetoes(e.x)) or bool(holds(e.sig)) for e in examples], dtype=bool)
    t = pick_threshold(np.where(veto, -1.0, oof), y, target)  # the verdict the app gives: score, no veto, no hold
    sel = (oof >= t) & ~veto
    today = np.array([e.status == "verified" for e in examples])
    w, b = fit(X, y, SIGNS, l2)
    full = _prob(X, w, b)
    k_today = int(today.sum())
    top = np.zeros(len(y), dtype=bool)
    if k_today:
        top[np.argsort(-oof, kind="mergesort")[:k_today]] = True
    by_set: dict[str, dict] = {}
    for s in sorted({e.set for e in examples}):
        m = np.array([e.set == s for e in examples])
        by_set[s] = {"values": int(m.sum()), "errors": int((y[m] == 0).sum()),
                     "today": _sel_stats(today[m], y[m]), "calibrated": _sel_stats(sel[m], y[m])}
    real = np.array([e.set != "counterfactual" for e in examples])
    model = Model(names=NAMES, w=w, b=b, threshold=t)
    errors = []
    for i, e in enumerate(examples):
        if e.y == 0 and real[i]:
            errors.append({"key": e.key, "field": e.field, "status": e.status, "p_heldout": round(float(oof[i]), 4),
                           "verified_now": bool(sel[i]), "value": e.sig.get("value"),
                           "failed": [r["text"] for r in explain(e.sig, model, e.x)]})
    return {
        "version": VERSION, "signals_version": SIGNALS_VERSION, "kv_version": kvmod.VERSION, "labels_version": lab.VERSION,
        "fitted": time.strftime("%Y-%m-%d %H:%M:%S"), "target": target, "l2": l2,
        "examples": len(y), "errors": int((y == 0).sum()), "groups": len(set(groups)),
        "features": NAMES, "weights": {n: round(float(w[i]), 5) for i, n in enumerate(NAMES)}, "bias": round(b, 5),
        "threshold": round(t, 6),
        "held_out": {**_sel_stats(sel, y), "ece": ece(oof, y), "brier": round(float(np.mean((oof - y) ** 2)), 5),
                     "auc": auc(oof, y), "log_loss": round(float(-np.mean(y * np.log(np.clip(oof, 1e-9, 1)) +
                                                                       (1 - y) * np.log(np.clip(1 - oof, 1e-9, 1)))), 5)},
        "held_out_real": {**_sel_stats(sel[real], y[real]), "ece": ece(oof[real], y[real]) if real.any() else None},
        "counterfactual": {**_sel_stats(sel[~real], y[~real]),
                           "today_verified": int((today & ~real).sum()),
                           "by_kind": {k: {"n": int(m.sum()), "verified": int((sel & m).sum()),
                                           "today_verified": int((today & m).sum())}
                                       for k in ("other_value", "misread")
                                       for m in [np.array([e.key.endswith("#" + k) for e in examples])]}},
        "today": _sel_stats(today, y),
        "today_real": _sel_stats(today[real], y[real]),
        "same_coverage_as_today": _sel_stats(top, y),
        "in_sample": {"ece": ece(full, y), "auc": auc(full, y)},
        "by_set": by_set, "error_list": errors,
        "signal_rates": {n: {"present": int((X[:, i] > 0).sum()), "errors_with": int(((X[:, i] > 0) & (y == 0)).sum())}
                         for i, n in enumerate(NAMES)},
    }


def describe(r: dict) -> str:
    h, t, s = r["held_out"], r["today"], r["same_coverage_as_today"]
    hr, cf, tr = r.get("held_out_real") or {}, r.get("counterfactual") or {}, r.get("today_real") or {}
    lines = [f"calibration {r['version']}: {r['examples']} values ({r['errors']} wrong) in {r['groups']} families, "
             f"target precision {r['target']}, l2 {r['l2']}",
             f"  threshold {r['threshold']:.4f}: held-out precision {h['precision']} (Wilson low {h['wilson_low']}), "
             f"coverage {h['coverage']} ({h['verified']} verified), errors caught {h['errors_caught']}/{h['errors']}",
             f"  real values only: {hr.get('verified')} of {round(hr['verified'] / hr['coverage']) if hr.get('coverage') else '?'} "
             f"verified (coverage {hr.get('coverage')}), precision {hr.get('precision')} (Wilson low {hr.get('wilson_low')}), "
             f"ECE {hr.get('ece')}; today's rule there: precision {tr.get('precision')}, coverage {tr.get('coverage')}",
             f"  counterfactual wrong values: {cf.get('errors')} | verified by the calibrated threshold {cf.get('verified')}, "
             f"by today's grounding rule {cf.get('today_verified')} | " + ", ".join(
                 f"{k} {v['verified']}/{v['n']} (today {v['today_verified']})" for k, v in (cf.get("by_kind") or {}).items()),
             f"  held-out ECE {h['ece']}, Brier {h['brier']}, AUC {h['auc']}, log loss {h['log_loss']}",
             f"  today's verified: precision {t['precision']} (Wilson low {t['wilson_low']}), coverage {t['coverage']}, "
             f"errors caught {t['errors_caught']}/{t['errors']}",
             f"  calibrated at today's coverage: precision {s['precision']}, errors caught {s['errors_caught']}/{s['errors']}",
             "  weights: " + ", ".join(f"{k} {v:+.3f}" for k, v in r["weights"].items() if abs(v) > 1e-6) + f", bias {r['bias']:+.3f}"]
    for name, b in r["by_set"].items():
        lines.append(f"  {name:8s} {b['values']:4d} values {b['errors']:3d} wrong | today prec {b['today']['precision']} "
                     f"cov {b['today']['coverage']} | calibrated prec {b['calibrated']['precision']} cov {b['calibrated']['coverage']}")
    for e in r["error_list"][:40]:
        lines.append(f"  wrong {e['key'][:44]:44s} {e['field']:20s} p={e['p_heldout']:.3f} "
                     f"{'VERIFIED' if e['verified_now'] else 'review  '} {e['status']:10s} {'; '.join(e['failed'])[:110]}")
    return "\n".join(lines)


def save_weights(report: dict, path: Path | None = None) -> Path:
    p = Path(path or WEIGHTS)
    keep = {k: report[k] for k in ("version", "signals_version", "kv_version", "labels_version", "fitted", "target", "l2",
                                   "examples", "errors", "groups", "features", "weights", "bias", "threshold")}
    keep["signs"] = {n: s for n, s, _ in FEATURES}
    keep["veto"] = list(VETO)  # the verdict rule the threshold was picked under (load_weights checks it)
    keep["hold"] = list(HOLD)
    keep["held_out"] = {k: report["held_out"][k] for k in ("precision", "coverage", "wilson_low", "ece", "brier", "auc")}
    if report.get("held_out_real"):  # the values a model really read, without the made-up wrong ones
        keep["held_out_real"] = {k: report["held_out_real"].get(k) for k in ("verified", "precision", "coverage",
                                                                             "wilson_low", "errors", "errors_caught", "ece")}
    keep["today"] = {k: report["today"][k] for k in ("precision", "coverage", "wilson_low")}
    keep["page_quality_refs"] = {"sharpness": [SHARP_REF, SHARP_FLOOR], "contrast": [CONTRAST_REF, CONTRAST_FLOOR]}
    p.write_text(json.dumps(keep, indent=2), encoding="utf-8")
    return p
