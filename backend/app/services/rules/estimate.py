"""Estimate analysis (PRD 5.7, EST-01..08, AC-036..041): header reconciliation, version delta, duplicates and
quantity, unit-price and scope checks.

Deterministic, Decimal-only and cited: every flag carries the rule, the comparison source, the submitted value, the
reference value and the potential impact (AC-037). A flag is a potential variance for review. Nothing here calls an
item inflated or changes an amount: a flag becomes a settlement adjustment only when a reviewer confirms it.

Fewer false flags (B4, 14 Nov 2026):
- duplicates are looked for within a room: the rows' `room` cell when the table has one, otherwise the sections the
  page text shows (estimating software prints the table header again for each room; a short all-capitals heading row
  between rows also starts a section). With neither, every line is compared with every other, as before;
- two lines that each name a building part the other does not ("paint walls", "paint ceiling") are different work,
  not a duplicate. On a real 320-row estimate this was 60 of the 105 flags left within sections;
- a line is out of scope only when no damage item matches it by id, description or words, and then not by meaning
  either (rules/semantic.py: bge-m3 on the CPU, when it can run without disturbing the GPU model).

Per-room repeats (21 Nov 2026): a long Xactimate estimate repeats one line item in every room it applies to ("Seal/prime
then paint the walls" in five rooms). On a real 319-line estimate read by the model, with no room cells, that was 270
duplicate and 211 out-of-scope findings (82 distinct descriptions over 319 lines):
- a room also ends at its totals line ("Totals: Kitchen") and starts at its measurements ("Height: 8'", "352.00 SF
  Walls"), wherever they fall on the page, so the rooms are sections even when no row carries a room cell;
- a row is placed on the printed line that reads as its description. Headers, room totals and measurements a model's
  row cites by mistake (112 of those 319 rows cite one) are never taken for part of a row;
- the lines of one item that no damage item supports are one out-of-scope flag: the first line carries it, with the
  others as `repeats` and the amounts of all of them. One decision covers the item in every room.

What each line bills for (bills-v1, 1 Dec 2026): the word test above (two shared words, an overlap of 0.6) let generic
words carry a match, so a dryer and a washing machine reset in one room, or carpet and its pad removed, were "billed
twice". A duplicate is now two lines that do some of the same work to some of the same item (services/billing.py:
painting the walls and ceiling covers painting the walls) with no qualifier that tells them apart, or a word-for-word
copy with the same quantity and price, in the same room or section as before. The pairs the word test flagged and this
does not are listed as checked (`checked`, with why they differ), never raised. Every line's view says what it bills for.
"""
from __future__ import annotations

import collections
import functools
import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim
from app.money import fmt, q, usd
from app.modules.payments import estsummary
from app.services import billing, disc, facts, pricing
from app.services.docs import pages_of
from app.services.rules import adjuster as adj
from app.services.rules import semantic
from app.services.rules import finding_id
from app.vision import grounding as g

D0 = Decimal("0")
TOLERANCE = Decimal("1.00")  # RS-DEMO-1: printed totals reconcile with the lines within $1
QTY_TOLERANCE_PCT = Decimal("2")  # waste allowance before a quantity is flagged against the measured scope
PRICE_TOLERANCE_PCT = Decimal("5")
# Service lines a water loss supports without a matching damaged component (mitigation, general conditions).
GENERAL = r"extract|air mover|dehumid|antimicrob|moisture|mitigat|dumpster|debris|clean|protect|contain|permit|supervis|monitor"
STOP = {"and", "the", "per", "for", "with", "lump", "sum", "each", "period", "grade", "commercial", "large", "small", "new"}
REMOVE = r"remov|dispos|tear|demo"
INSTALL = r"install|replac|\bnew\b|finish"
HEADER = [("rcv", "RCV"), ("depreciation", "Depreciation"), ("acv", "ACV"), ("overhead_profit", "Overhead & profit")]
CATEGORY = {"quantity": "Quantity", "price": "Unit price", "duplicate": "Duplicate", "out_of_scope": "Scope"}
# rooms and sections (B4)
COLW = re.compile(r"\b(description|qty|quantity|unit|price|total|rcv|acv|deprec\w*|tax|o&p|remove|replace|age|life|cond)\b", re.I)
MONEY = re.compile(r"\d[\d,]*\.\d{2}\b")
EDGE_TOP, EDGE_BOTTOM = 4, 3  # page headers and footers sit in these lines of a page
TOPN = 8  # a table header this far down a page opens a new room; nearer the top it carries on the page before
SECTION_MIN_MEDIAN = 3  # median rows per section: a finer split is noise, and the lines are compared as before
SAME = {"room": "in the same room", "section": "in the same section of the estimate"}
# a room's edges: its totals line after its last row ("Totals: Kitchen", "Area Totals: Main Level", not a page total),
# and its measurements before its first ("Height: 8'", "352.00 SF Walls", a roof's "23.46 Number of Squares")
TOTALS = re.compile(r"(?i)\s*(?!page\b)(?:[a-z][\w.&'/-]*\s+){0,3}(?:sub-?)?totals?\s*:")
DIMS = re.compile(r"(?i)\bheight\s*:|\d[\d,]*(?:\.\d+)?\s*(?:sf|lf|sy)\s+(?:walls?\b|ceil|floor|perim)"
                  r"|\d[\d,]*(?:\.\d+)?\s+(?:surface area|number of squares|total perimeter length)\b")
REPEATS_IN_DETAIL = 8  # line codes a grouped scope finding names in its detail
# building parts a line can name: two lines that each name one the other does not are different work
PART = re.compile(r"\b(wall|ceiling|floor|door|window|trim|baseboard|casing|cabinet|countertop|counter|vanit(?:y|ies)|"
                  r"toilet|tub|shower|sink|roof|shingle|gutter|downspout|fascia|soffit|siding|insulation|carpet|pad|tile|"
                  r"stair|rail|closet|shel(?:f|ves|ving)|outlet|switch|fixture|light|fan|vent|duct|pipe|heater|furnace|"
                  r"drywall|plaster|panel|molding|crown|jamb|frame|sill|hinge|knob|lock|blind|mirror)(?:s|es|ing)?\b", re.I)
MATCHED_BY = {"code": "the damage id it cites", "description": "its description", "words": "shared words",
              "meaning": "meaning"}


def money(x: Decimal | None) -> str | None:
    return fmt(x)


def plain(x: Decimal | None) -> str | None:
    return None if x is None else format(x.normalize(), "f")


def words(text: str | None) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in STOP}


def action(text: str | None) -> str | None:
    t = (text or "").lower()
    return "remove" if re.search(REMOVE, t) else "install" if re.search(INSTALL, t) else None


def overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def parts(text: str | None) -> set[str]:
    """The building parts a line names, one form each ("walls" and "wall", "shelving" and "shelf")."""
    return {re.sub(r"^vanit\w*", "vanity", re.sub(r"^shel\w*", "shelf", m.lower())) for m in PART.findall(text or "")}


def other_parts(a: str | None, b: str | None) -> bool:
    """Each line names a building part the other does not: walls and ceiling are different work."""
    pa, pb = parts(a), parts(b)
    return bool(pa - pb) and bool(pb - pa)


def to_line(r: dict) -> dict:
    c = {k: ((v or {}).get("value") if isinstance(v, dict) else v) for k, v in (r.get("cells") or {}).items()}
    d = {k: g.to_decimal(c.get(k)) for k in ("qty", "unit_price", "total", "dep_pct", "depreciation", "acv", "tax", "op")}
    acv = d["acv"] if d["acv"] is not None else (d["total"] - d["depreciation"]
                                                 if d["total"] is not None and d["depreciation"] is not None else None)
    return {"output_id": r["output_id"], "document_id": r["document_id"], "row": r["row"], "refs": r["refs"],
            "code": c.get("code"), "description": c.get("description"), "unit": (c.get("unit") or "").upper() or None,
            "room": c.get("room") or None, "cond": c.get("cond") or None, "age_life": c.get("age_life") or None,
            "dep_kind": c.get("dep_kind") or None,  # recoverable | non_recoverable (rows.py, PRD v2.1 §11.8)
            **{k: d[k] for k in ("qty", "unit_price", "total", "dep_pct", "depreciation", "tax", "op")}, "acv": acv,
            "arith_ok": (r.get("arith") or {}).get("ok"), "method": r.get("method", "model"),
            "needs_review": r.get("needs_review"), "review_status": r.get("review_status"),
            # which of the amounts the page prints where the row points (the cell checks), for the side-by-side
            # sources: True printed, False not found there, None not checked (lines-v1)
            "printed": {k: printed_cell((r.get("cell_checks") or {}).get(k)) for k in ("qty", "unit_price", "total")}}


PRINTED = {"verified", "cited", "relocated"}


def printed_cell(chk) -> bool | None:
    s = chk.get("status") if isinstance(chk, dict) else chk
    return None if not s else s in PRINTED


def line_view(l: dict) -> dict:
    return {**{k: l[k] for k in ("output_id", "document_id", "row", "refs", "code", "description", "unit", "arith_ok",
                                 "method", "needs_review", "review_status")},
            "qty": plain(l["qty"]), "unit_price": money(l["unit_price"]), "total": money(l["total"]),
            "dep_pct": plain(l["dep_pct"]), "depreciation": money(l["depreciation"]), "acv": money(l["acv"]),
            "room": l.get("room"), "tax": money(l.get("tax")), "op": money(l.get("op")), "cond": l.get("cond"),
            "dep_kind": l.get("dep_kind"), "bills": billing.bills_for(l["description"], l["code"])}


CHECKED_MAX = 60  # look-alike pairs listed as checked (the count says how many there were)


def b4_alike(a: str | None, b: str | None) -> bool:
    """The B4 near-duplicate test (two shared words, an overlap of 0.6, the same kind of work, no building part only one
    of them names): what flagged a duplicate until bills-v1. Kept only to list the pairs it flags and bills-v1 does not.
    The drywall layers bills-v2 keeps apart are listed as well (`compare()["layers"]`): bills-v1 flagged them."""
    return billing.alike(a, b) and action(a) == action(b) and not other_parts(a, b)


def pair_names(a: dict, b: dict) -> str:
    """"lines 12 and 31", else each line's name ("F1 and F4", "“Paint walls” and Row 7")."""
    ca, cb = str(a.get("code") or "").strip(), str(b.get("code") or "").strip()
    return f"lines {ca} and {cb}" if ca.isdigit() and cb.isdigit() else f"{line_name(a)} and {line_name(b)}"


def _qty(l: dict) -> str:
    return f"{plain(l['qty'])} {l.get('unit') or ''}".strip() if l.get("qty") is not None else "not read"


_MEASURE = re.compile(r"[\d\s'\"′″’”“./x×X-]+")


def room_label(room: str | None) -> str | None:
    """The room as a reader would name it. Some estimates print each room's size under its name (6' 9" x 6' 8"), and
    the reader can take that line, or a pipe size (2"), as the heading: a measurement is no room name. The raw value
    still groups the lines (it does separate the sections); only the words shown leave it out."""
    r = (room or "").strip()
    return None if not r or (_MEASURE.fullmatch(r) and re.search(r"\d", r)) else r


def why_chips(a: dict, b: dict, m: dict, ba: dict, within: str | None) -> list[dict]:
    """Why two lines read as one charge billed twice, as the chips between them: the same work, the same item (or a
    word-for-word copy), the same room or section, the same quantity. ok None: not shown on the estimate."""
    same_qty = a.get("qty") is not None and a.get("qty") == b.get("qty") and (a.get("unit") or "") == (b.get("unit") or "")
    chips = ([{"label": "Same work", "ok": True, "detail": billing.verb(m["work"], m["items"], gerund=True)},
              {"label": "Same item", "ok": True, "detail": billing.items_phrase(m["items"], ba["qualifiers"])}]
             if m["kind"] == "work" else [{"label": "Word for word", "ok": True, "detail": "the same description, quantity and price"}])
    name = room_label(b.get("room")) or room_label(a.get("room"))
    as_room = within == "room" and bool(name)  # a measurement under the heading: the same section, not a named room
    place = name if as_room else "the same section" if within else None
    return chips + [{"label": "Same room" if as_room or not within else "Same section", "ok": True if within else None,
                     "detail": place or "not shown on the estimate"},
                    {"label": "Same quantity", "ok": same_qty, "detail": _qty(b) if same_qty else f"{_qty(a)} and {_qty(b)}"}]


def dup_title(a: dict, b: dict, m: dict, ba: dict, within: str | None) -> str:
    if m["kind"] != "work":
        return f"{line_name(b)} repeats {line_name(a)} word for word, with the same quantity and price"
    room = room_label(b.get("room")) or room_label(a.get("room"))
    place = f" in {room}" if within == "room" and room else " in the same section" if within else ""
    return f"{billing.shared_phrase(m, ba)} may be billed twice{place} ({pair_names(a, b)})"


def brief(l: dict, bills: dict) -> dict:
    """A line in the look-alike list: enough to name it, say what it bills for and open its source."""
    return {"output_id": l["output_id"], "document_id": l["document_id"], "row": l["row"], "code": l["code"],
            "description": l["description"], "room": room_label(l.get("room")), "total": money(l["total"]), "what": bills["what"],
            "refs": (l["refs"] or [])[:3]}


def line_name(l: dict) -> str:
    """How a title names an estimate line: its code, "Line 6" for a bare line number, else its description in quotes,
    else its row. A line the reader found no code for was titled "None …" (and the viewer "null on the estimate")."""
    code = str(l.get("code") or "").strip()
    if code:
        return f"Line {code}" if code.isdigit() else code
    desc = re.sub(r"\s+", " ", str(l.get("description") or "")).strip()
    if desc:
        return f"“{desc[:57]}…”" if len(desc) > 60 else f"“{desc}”"
    return f"Row {l.get('row')}"


def acv_share(l: dict, rcv_amount: Decimal) -> Decimal:
    """ACV part of an RCV amount on this line: the settlement is paid on ACV."""
    pct = l["dep_pct"] if l["dep_pct"] is not None else (
        (l["depreciation"] / l["total"] * 100) if l["depreciation"] is not None and l["total"] else D0)
    return q(rcv_amount * (Decimal(100) - pct) / Decimal(100))


# ---------------------------------------------------------------- versions (EST-01/02, AC-036/039)
def total_depreciation(f: dict) -> dict:
    """An estimate that prints recoverable `( )` and non-recoverable `< >` depreciation separately (PRD v2.1 §11.8) and
    no single total: the total is their sum. A reader that took one of the two as "depreciation" (CLM-78500's estimate
    v2: 8,890.50 of 22,430.58) is not trusted for the total; the field it read is kept under `depreciation_read`."""
    rec, non = (g.to_decimal((f.get(k) or {}).get("value")) for k in ("rec_depreciation", "nonrec_depreciation"))
    if rec is None or non is None:
        return f
    total = abs(rec) + abs(non)
    read = g.to_decimal((f.get("depreciation") or {}).get("value"))
    if read is not None and abs(abs(read) - total) <= TOLERANCE:
        return f
    refs = [r for k in ("rec_depreciation", "nonrec_depreciation") for r in (f.get(k) or {}).get("refs") or []]
    return {**f, "depreciation_read": f.get("depreciation"),
            "depreciation": {"value": money(total), "refs": refs, "from": "recoverable + non-recoverable as printed"}}


def versions(db: Session, claim: Claim) -> list[dict]:
    rows = facts.rows(db, claim.id, "estimate")
    out = []
    for d in facts.docs_of(db, claim.id, "estimate"):
        f = total_depreciation(facts.doc_fields(db, d))
        ver = g.to_decimal((f.get("version") or {}).get("value"))
        out.append({"document": d, "fields": f, "version": int(ver) if ver is not None else None,
                    "lines": [to_line(r) for r in rows if r["document_id"] == d.id]})
    out.sort(key=lambda v: (v["version"] if v["version"] is not None else 0, v["document"].uploaded_at))
    for i, v in enumerate(out):
        v["label"] = f"v{v['version']}" if v["version"] is not None else f"Estimate {i + 1}"
    return out


def current_version(db: Session, claim: Claim) -> dict | None:
    """The estimate every check runs on (build()'s `current`: the last of versions()), for a caller that needs only it
    and not the checks. The settlement and the Supporting page ran all of build() for it: 0.9 s on CLM-90009."""
    vs = versions(db, claim)
    return vs[-1] if vs else None


def _version_confirmed(f: dict | None) -> bool:
    """A version number the order may rest on: a person corrected or accepted it, or it was found on the page."""
    f = f or {}
    if f.get("corrected_value") not in (None, "") or f.get("review_status") == "accepted":
        return True
    return f.get("value") not in (None, "") and ((f.get("check") or {}).get("status") in ("verified", "relocated")
                                                 or bool((f.get("calibrated") or {}).get("verified")))


def version_order(vs: list[dict]) -> dict | None:
    """Every estimate check runs on the current estimate: the highest version number, then the latest upload. With two
    or more estimates, the ones whose number is not confirmed and the pairs that share a number, for a person to settle;
    None when the order rests on confirmed, distinct numbers. On the CLM-90009 replay (19 Nov 2026) no version number
    was read, the upload order picked the other estimate, and every estimate check ran on that one."""
    if len(vs) < 2:
        return None
    unsure = [v for v in vs if not _version_confirmed(v["fields"].get("version"))]
    first: dict[int, dict] = {}
    same = []
    for v in vs:
        if v["version"] is not None:
            if v["version"] in first:
                same.append((first[v["version"]], v))
            first.setdefault(v["version"], v)
    return {"unsure": unsure, "same": same} if unsure or same else None


def hval(v: dict, key: str) -> Decimal | None:
    return g.to_decimal((v["fields"].get(key) or {}).get("value"))


def hrefs(v: dict, *keys: str) -> list:
    return [r for k in keys for r in (v["fields"].get(k) or {}).get("refs") or []]


def reconcile(v: dict) -> list[dict]:
    """AC-038: line items reconcile to the printed header totals within the configured tolerance."""
    lines = v["lines"]
    lt = sum((l["total"] for l in lines if l["total"] is not None), D0)
    rcv, dep, acv, op = (hval(v, k) for k in ("rcv", "depreciation", "acv", "overhead_profit"))
    checks = []

    def add(code: str, label: str, computed: Decimal | None, printed: Decimal | None, refs: list, basis: str):
        if computed is None or printed is None:
            checks.append({"code": code, "label": label, "ok": None, "computed": money(computed), "printed": money(printed),
                           "difference": None, "basis": "Not enough values read to check", "refs": refs})
            return
        diff = printed - computed
        checks.append({"code": code, "label": label, "ok": abs(diff) <= TOLERANCE, "computed": money(computed),
                       "printed": money(printed), "difference": money(diff), "basis": basis, "refs": refs})

    # lines that print their own O&P (and tax) carry them in the line total: adding the summary O&P again counts it twice
    plus = lt + (op or D0) if lines else None
    inclusive = bool(lines) and any(l.get("op") for l in lines) and rcv is not None and (plus is None or abs(rcv - plus) > TOLERANCE)
    if inclusive:
        add("rcv", "Line items (with their tax and O&P) = RCV", lt, rcv, hrefs(v, "rcv"),
            f"{len(lines)} line totals, each including its own tax and O&P, total {usd(lt)}")
    else:
        add("rcv", "Line items + overhead & profit = RCV", plus, rcv, hrefs(v, "rcv", "overhead_profit"),
            f"{len(lines)} line items total {usd(lt)}" + (f" + overhead & profit {usd(op)}" if op is not None else ""))
    add("acv", "RCV − depreciation = ACV", rcv - dep if rcv is not None and dep is not None else None, acv,
        hrefs(v, "rcv", "depreciation", "acv"), "Printed RCV less printed depreciation")
    line_dep = [l["depreciation"] for l in lines]
    if lines and all(x is not None for x in line_dep):
        add("depreciation", "Line depreciation = total depreciation", sum(line_dep, D0), dep, hrefs(v, "depreciation"),
            f"Sum of depreciation on {len(lines)} lines")
    bad = [l for l in lines if l["arith_ok"] is False]
    checks.append({"code": "lines", "label": "Each line: quantity × unit price = total", "ok": not bad if lines else None,
                   "computed": None, "printed": None, "difference": None,
                   "basis": f"{len(lines) - len(bad)} of {len(lines)} lines check out" + (f"; check {', '.join(str(l['code'] or l['row']) for l in bad)}" if bad else ""),
                   "refs": [r for l in bad for r in l["refs"]][:6]})
    return checks


def _key(l: dict) -> str:
    return l.get("align") or l["code"] or g.norm(l["description"] or "")  # `align`: set by align_versions (PRD v2.1 §11.6)


# fields a version difference compares (PRD v2.1 §11.6: description, operation, quantity, rate, room, tax/O&P/depreciation)
DIFF_FIELDS = ("qty", "unit", "unit_price", "total", "description", "room", "tax", "op", "dep_pct", "depreciation")


def _same(f: str, a, b) -> bool:
    if f in ("description", "room", "unit"):
        return g.norm(a or "") == g.norm(b or "")
    return a == b


def delta(a: dict, b: dict) -> dict:
    """EST-02 / AC-039: align equivalent lines across two versions; prior values stay visible."""
    A, B = {_key(l): l for l in a["lines"]}, {_key(l): l for l in b["lines"]}
    changes = []
    for k, lb in B.items():
        la = A.get(k)
        if la is None:
            changes.append({"kind": "added", "code": lb["code"], "description": lb["description"], "before": None,
                            "after": line_view(lb), "fields": [], "delta": money(lb["total"] or D0)})
            continue
        fields = [f for f in DIFF_FIELDS if f in la and f in lb and not _same(f, la[f], lb[f])]
        if fields:
            kind = "quantity" if "qty" in fields else "rate" if "unit_price" in fields else "changed"
            changes.append({"kind": kind, "code": lb["code"], "description": lb["description"], "before": line_view(la),
                            "after": line_view(lb), "fields": fields, "delta": money((lb["total"] or D0) - (la["total"] or D0))})
    for k, la in A.items():
        if k not in B:
            changes.append({"kind": "removed", "code": la["code"], "description": la["description"], "before": line_view(la),
                            "after": None, "fields": [], "delta": money(-(la["total"] or D0))})
    order = {"added": 0, "removed": 1, "quantity": 2, "rate": 3, "changed": 4}
    changes.sort(key=lambda c: (order[c["kind"]], c["code"] or ""))
    header = []
    for k, label in HEADER:
        x, y = hval(a, k), hval(b, k)
        header.append({"key": k, "label": label, "before": money(x), "after": money(y),
                       "delta": money(y - x) if x is not None and y is not None else None})
    return {"from": a["label"], "to": b["label"], "from_document": a["document"].id, "to_document": b["document"].id,
            "changes": changes, "header": header,
            "lines_delta": money(sum((Decimal(c["delta"]) for c in changes), D0))}


# ---------------------------------------------------------------- rooms and sections (B4: duplicates within a room)
def colhdr(text: str | None) -> bool:
    """A table's column header: three or more different column words on one printed line."""
    return len({w.lower() for w in COLW.findall(text or "")}) >= 3


def heading(text: str | None) -> bool:
    """A short all-capitals heading row between line items ("C | FLOORING", "KITCHEN"): not a column header, a total,
    a page number or a note, and carrying no amount."""
    t = (text or "").replace(" | ", " ").strip()
    if not t or len(t.split()) > 7 or t.upper() != t or not re.search(r"[A-Z]{3}", t) or colhdr(t) or MONEY.search(t):
        return False
    # a room carried on to the next page ("KITCHEN (CONTINUED)") is not a new one
    return not (re.match(r"(?i)\s*(page\b|totals?\b|sub-?totals?\b|notes?\b)", t) or re.search(r"(?i)\bcont(inued|'d|\.|\b)", t))


def room_edge(text: str | None) -> bool:
    """A room's totals line or its measurements ("Totals: Kitchen", "Height: 8'  352.00 SF Walls"): one room ends or
    the next starts there. No line item reads like either."""
    t = text or ""
    return bool(TOTALS.match(t) or DIMS.search(t))


def _shape(text: str | None) -> str:
    return re.sub(r"\d+", "#", (text or "").strip().lower())


def _anchor(desc: str | None, cited: list[int], flat: list) -> int:
    """A row's own printed line among the ones it cites: the one sharing most words with its description, the first on
    a tie. A model's row can also cite a header, a room total or a neighbour's number."""
    w = words(desc)
    return max(cited, key=lambda i: (len(w & words(flat[i][2].get("text"))), -i))


def sections(pages: dict[int, list[dict]], lines: list[dict], headings: bool = True) -> dict[int, int]:
    """Section number per row, from the printed page lines between consecutive rows: a room's totals line or its
    measurements (room_edge), a table header printed again lower on a page (not the one a page opens with to carry its
    table on) or (headings=True) an all-capitals heading row starts a section. Each row sits on the line that reads as
    its description (_anchor), and the headers, room totals and measurements a row cites are never taken for part of
    it. Lines repeated at the page edges (headers, footers) are ignored. {} when the rows carry no line ids, nothing
    starts a section, or the split is finer than SECTION_MIN_MEDIAN rows per section."""
    flat = [(pn, k, ln) for pn in sorted(pages) for k, ln in enumerate(pages[pn])]
    pos = {ln.get("id"): i for i, (_, _, ln) in enumerate(flat)}
    marks = {i for i, (_, _, ln) in enumerate(flat) if colhdr(ln.get("text")) or room_edge(ln.get("text"))}
    at: dict[int, int] = {}
    own: set[int] = set()  # the printed lines that are part of a row
    for l in lines:
        cited = sorted({pos[i] for r in l["refs"] or [] for i in r.get("lines") or [] if i in pos})
        mine = [i for i in cited if i not in marks] or cited
        if mine and l["row"] is not None:
            at[l["row"]] = _anchor(l["description"], mine, flat)
            own.update(mine)
    if len(at) < 2:
        return {}
    row_ids = {flat[i][2].get("id") for i in own}
    edge_of = {pn: ls[:EDGE_TOP] + ls[-EDGE_BOTTOM:] for pn, ls in pages.items()}
    edge = {x.get("id") for ls in edge_of.values() for x in ls}
    seen = collections.Counter(t for ls in edge_of.values() for t in {_shape(x.get("text")) for x in ls})
    furniture = {t for t, n in seen.items() if n >= max(3, 0.3 * len(pages))}
    opens = {}  # the header a page opens with, before any row: its table carries on from the page before
    for pn, ls in pages.items():
        k = next((k for k, x in enumerate(ls) if colhdr(x.get("text"))), None)
        if k is not None and not any(x.get("id") in row_ids for x in ls[:k]):
            opens[pn] = k
    order = sorted(at, key=lambda r: (at[r], r))
    out, n = {}, 0
    for prev, row in zip([None] + order, order):
        if prev is not None:
            for i in range(at[prev] + 1, at[row]):
                pn, k, ln = flat[i]
                t = (ln.get("text") or "").strip()
                if not t or i in own or (ln.get("id") in edge and _shape(t) in furniture):
                    continue
                if room_edge(t) or (colhdr(t) and k >= TOPN and opens.get(pn) != k) or (headings and heading(t)):
                    n += 1
                    break
        out[row] = n
    sizes = sorted(collections.Counter(out.values()).values())
    return out if n and sizes[len(sizes) // 2] >= SECTION_MIN_MEDIAN else {}


def grouping(db: Session | None, v: dict, pages: dict[int, list[dict]] | None = None) -> tuple[dict, str | None]:
    """({row: group}, "room" | "section" | None). Rows without one are compared with every line.

    The group is the row's room cell, and when the printed pages also split into sections, the room within its
    section: a room printed again further on (a second copy or a supplement in the same file, or two rooms with one
    name) is another group. The room name alone joined 11 of 22 rooms printed apart on a real estimate (CLM-90009
    replay, 19 Nov 2026): 222 duplicate flags, 44 by room and section, 74 by section on the first run's reading.
    `pages` ({page number: printed lines}) is read from the document when not given."""
    rooms = {l["row"]: g.norm(l["room"]) for l in v["lines"] if l.get("room") and g.norm(l["room"])}
    if pages is None and db is not None and v.get("document") is not None:
        pages = {p.number: p.lines or [] for p in pages_of(db, v["document"])}
    sec = (sections(pages, v["lines"]) or sections(pages, v["lines"], headings=False)) if pages else {}
    if rooms and sec:
        return {r: (rooms.get(r), sec.get(r)) for r in rooms.keys() | sec.keys()}, "room"
    if rooms:
        return rooms, "room"
    return (sec, "section") if sec else ({}, None)


# ---------------------------------------------------------------- the total and its breakdown (lines-v1, 30 Nov 2026)
ROOM_TOTAL = re.compile(r"(?i)^\s*totals\s*:\s*(?P<name>.*?)\s+(?P<nums>(?:\(?-?\$?[\d,]+\.\d{2}\)?\s*)+)$")
AREA_TOTAL = re.compile(r"(?i)^\s*total\s*:\s*(?P<name>.*?)\s+(?P<nums>(?:\(?-?\$?[\d,]+\.\d{2}\)?\s*)+)$")
AMOUNT = re.compile(r"\(?-?\$?[\d,]+\.\d{2}\)?")
CENT = Decimal("0.02")


def tie_out(v: dict) -> dict | None:
    """The proof the page leads with: the lines add up to one of the estimate's printed totals (the line item total,
    it plus tax, the RCV, or the RCV less O&P: which one a report's TOTAL column matches varies), and which one.
    {lines, sum, ok, basis, printed, difference, share, refs}; None without lines."""
    from app.services import linekinds

    lines = [l for l in v["lines"] if not l.get("excluded")]
    if not lines:
        return None
    s = sum((l["total"] or D0 for l in lines), D0)
    lit, tax, rcv, op = (hval(v, k) for k in ("line_item_total", "sales_tax", "rcv", "overhead_profit"))
    cands = []
    if lit is not None:
        cands.append(("the line item total", lit, hrefs(v, "line_item_total")))
        if tax is not None:
            cands.append(("the line item total plus tax", lit + tax, hrefs(v, "line_item_total", "sales_tax")))
    if rcv is not None:
        cands.append(("the RCV", rcv, hrefs(v, "rcv")))
        if op is not None:
            cands.append(("the RCV less overhead and profit", rcv - op, hrefs(v, "rcv", "overhead_profit")))
    hits = [c for c in cands if linekinds.close(s, c[1])]  # the nearest of the totals it agrees with names the basis
    hit = min(hits, key=lambda c: abs(s - c[1])) if hits else None
    best = hit or (min(cands, key=lambda c: abs(s - c[1])) if cands else None)
    return {"lines": len(lines), "sum": money(s), "ok": bool(hit) if cands else None,
            "basis": best[0] if best else None, "printed": money(best[1]) if best else None,
            "difference": money(s - best[1]) if best else None,
            "share": round(float(s / best[1] * 100), 1) if best and best[1] else None, "refs": best[2] if best else []}


def _amounts(text: str) -> list[Decimal]:
    out = []
    for a in AMOUNT.findall(text or ""):
        d = g.to_decimal(a.strip("()$").replace("$", ""))
        if d is not None:
            out.append(-d if a.startswith("(") else d)
    return out


def breakdown(db: Session | None, v: dict, pages: dict[int, list[dict]] | None = None) -> dict | None:
    """The estimate by area and room, as its own pages print it: a room ends at its totals line ("Totals: Kitchen
    0.37 281.68") and an area at its total ("Total: Unit 12 1.55 3,811.67"). Each line belongs to the first room
    totals line after the printed line it sits on (_anchor), and that room to the first area total after it. A room's
    lines add up to one of the amounts its totals line prints, or the room shows they do not ("ok"). Rooms printed
    with one name in two areas stay two rooms.

    The model's room cell is not used: on CLM-90010 it named 14 rooms, 2 of them as the recap prints them. Without any
    room totals line: the room cells (est.grouping), else None.
    {"basis": "printed" | "room cells", "areas": [{name, total, printed, ok, share, ref, rooms: [{name, total,
    printed, ok, share, ref, lines: [output ids]}]}]}"""
    from app.services import linekinds

    lines = [l for l in v["lines"] if not l.get("excluded")]
    if not lines:
        return None
    if pages is None and db is not None and v.get("document") is not None:
        pages = {p.number: p.lines or [] for p in pages_of(db, v["document"])}
    pages = pages or {}
    flat = [(pn, k, ln) for pn in sorted(pages) for k, ln in enumerate(pages[pn])]
    pos = {ln.get("id"): i for i, (_, _, ln) in enumerate(flat)}
    doc_id = v["document"].id if v.get("document") is not None else None
    marks = []  # (flat index, "room" | "area", name, amounts, ref)
    for i, (pn, _, ln) in enumerate(flat):
        t = linekinds.flat(ln.get("text"))
        m = ROOM_TOTAL.match(t)
        kind = "room" if m else None
        if not m:
            m = AREA_TOTAL.match(t)
            kind = "area" if m else None
        if m:
            marks.append((i, kind, m.group("name").strip(" :-") or None, _amounts(m.group("nums")),
                          {"document_id": doc_id, "page": pn, "lines": [ln.get("id")]}))
    total_all = sum((l["total"] or D0 for l in lines), D0)

    def share(x: Decimal) -> float | None:
        return round(float(x / total_all * 100), 1) if total_all else None

    def proof(s: Decimal, amounts: list[Decimal]) -> tuple[bool | None, str | None]:
        if not amounts:
            return None, None
        hit = next((a for a in amounts if abs(a - s) <= CENT), None)
        return (True, money(hit)) if hit is not None else (False, money(amounts[-1]))

    rooms_m = [m for m in marks if m[1] == "room"]
    if not rooms_m:
        grp, how = grouping(db, v, pages) if pages else ({}, None)
        if how != "room":
            return None
        by: dict = {}
        for l in lines:
            by.setdefault(grp.get(l["row"]), []).append(l)
        rooms = []
        for key, ls in by.items():
            name = next((l.get("room") for l in ls if l.get("room")), None)
            s = sum((l["total"] or D0 for l in ls), D0)
            rooms.append({"name": name, "total": money(s), "printed": None, "ok": None, "share": share(s), "ref": None,
                          "lines": [l["output_id"] for l in ls]})
        return {"basis": "room cells", "areas": [{"name": None, "total": money(total_all), "printed": None, "ok": None,
                                                  "share": 100.0 if total_all else None, "ref": None, "rooms": rooms}]}
    at = {}
    for l in lines:
        cited = sorted({pos[i] for r in l["refs"] or [] for i in r.get("lines") or [] if i in pos})
        mine = [i for i in cited if not any(m[0] == i for m in marks)] or cited
        if mine:
            at[l["output_id"]] = _anchor(l["description"], mine, flat)
    room_of, area_of = {}, {}
    for oid, i in at.items():
        rm = next((m for m in rooms_m if m[0] >= i), None)
        room_of[oid] = rm
        start = rm[0] if rm else i
        area_of[oid] = next((m for m in marks if m[1] == "area" and m[0] > start), None)
    areas: dict = {}
    for l in lines:
        oid = l["output_id"]
        am, rm = area_of.get(oid), room_of.get(oid)
        a = areas.setdefault(am[0] if am else None, {"mark": am, "rooms": {}})
        a["rooms"].setdefault(rm[0] if rm else None, {"mark": rm, "lines": []})["lines"].append(l)
    out = []
    for akey in sorted(areas, key=lambda k: (k is None, k or 0)):
        a = areas[akey]
        rooms, asum = [], D0
        for rkey in sorted(a["rooms"], key=lambda k: (k is None, k or 0)):
            r = a["rooms"][rkey]
            s = sum((l["total"] or D0 for l in r["lines"]), D0)
            asum += s
            ok, printed = proof(s, r["mark"][3]) if r["mark"] else (None, None)
            rooms.append({"name": r["mark"][2] if r["mark"] else None, "total": money(s), "printed": printed, "ok": ok,
                          "share": share(s), "ref": r["mark"][4] if r["mark"] else None,
                          "lines": [l["output_id"] for l in r["lines"]]})
        ok, printed = proof(asum, a["mark"][3]) if a["mark"] else (None, None)
        if ok is False:  # an area total's columns vary by report (CLM-90011's run 11 to 19 % under its rooms, which all
            ok, printed = None, None  # match): the rooms and the estimate's tie-out carry the proof, not the area
        out.append({"name": a["mark"][2] if a["mark"] else None, "total": money(asum), "printed": printed, "ok": ok,
                    "share": share(asum), "ref": a["mark"][4] if a["mark"] else None, "rooms": rooms})
    return {"basis": "printed", "areas": out}


# ---------------------------------------------------------------- scope matching (EST-06; B4 tiers)
def component(i: dict) -> str:
    return str(i["values"].get("component") or "")


@functools.lru_cache(maxsize=8192)
def _id_key(ident: str) -> str | None:
    """A damage id as a normalized text names it (" dmg 03 "), or None: a bare number is not an id."""
    n = g.norm(ident)
    return f" {n} " if re.search(r"[a-z]", n) and re.search(r"\d", n) else None


@functools.lru_cache(maxsize=8192)
def _padded(text: str) -> str:
    return f" {g.norm(text)} "


def _cites(text: str | None, ident: str | None) -> bool:
    """The text names a damage id such as DMG-03. Bare numbers are not ids: "3" would match "3 coats". Each text and id
    is normalized once (lexical() checks every line against every damage item: 58,000 pairs on CLM-90009)."""
    k = _id_key(str(ident or ""))
    return bool(k) and k in _padded(str(text or ""))


@functools.lru_cache(maxsize=8192)
def _text_keys(text: str) -> tuple[str, frozenset, frozenset]:
    return g.norm(text), frozenset(adj.terms(text)), frozenset(words(text))


def lexical(l: dict, inventory: list[dict]) -> tuple[list[dict], str | None]:
    """Damage items a line matches by the damage id it cites, its normalized description or its words (all of them),
    and the strongest way it matched."""
    desc = l["description"] or ""
    nd, lt, lw = _text_keys(desc)
    hits, how = [], None
    for i in inventory:
        nc, ct, cw = _text_keys(component(i))
        if _cites(desc, i.get("item_id")):  # (a line's own code is the estimate's, never a damage id)
            way = "code"
        elif len(nc) >= 3 and len(nd) >= 3 and (f" {nc} " in f" {nd} " or f" {nd} " in f" {nc} "):
            way = "description"
        elif (lt & ct) or overlap(lw, cw) >= 0.5:
            way = "words"
        else:
            continue
        hits.append(i)
        how = way if how is None or list(MATCHED_BY).index(way) < list(MATCHED_BY).index(how) else how
    return hits, how


def scope_vectors(db: Session | None, lines: list[dict], inventory: list[dict], compute: bool) -> semantic.Vectors | None:
    """Vectors for the lines no damage item matches by id, description or words, and for the items' components."""
    if not inventory or semantic.mode() == "off":
        return None
    need = [l["description"] for l in lines
            if l["description"] and not re.search(GENERAL, l["description"], re.I) and not lexical(l, inventory)[0]]
    return semantic.Vectors(db, need + [component(i) for i in inventory], compute=compute) if need else None


# ---------------------------------------------------------------- flags on the current version (EST-03..06)
def measured(text: str | None) -> tuple[Decimal, str] | None:
    m = re.fullmatch(r"\s*(\d[\d,]*(?:\.\d+)?)\s*([A-Za-z]{1,4})\s*", text or "")
    return (g.to_decimal(m.group(1)), m.group(2).upper()) if m else None


def flags(v: dict, inventory: list[dict], cov_decisions: dict[str, dict], where: dict | None = None, *,
          groups: dict | None = None, basis: str | None = None, vectors: semantic.Vectors | None = None,
          excluded: set[str] | frozenset[str] = frozenset(), checked: list | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """(flags, benchmarked lines, scope rows) for one estimate version. `where`: the loss's {"state", "loss_date"},
    which decide the public price records that may flag a line (pricing.REGION_POLICY). `groups`: {row: room or
    section} (grouping(); `basis` says which), duplicates are looked for within one. `vectors`: matching by meaning
    for the lines no damage item matches otherwise (scope_vectors()). `excluded`: the output ids of the lines a
    reviewer set aside (excluded_ids()). No check looks at them, as none of the ten legacy rules does (effective()),
    and they get no bench or scope row. An item whose first line is set aside keeps that line's finding key
    (`finding_key`, flag_key()), so a decision on the item is not lost. `checked`: a list the pairs that look alike but
    bill for different things are added to (bills-v1), with why they differ."""
    out, bench, scope = [], [], []
    lines = [l for l in v["lines"] if l["output_id"] not in excluded]  # the lines the checks look at
    groups = groups or {}

    def flag(category: str, l: dict, title: str, rule: str, source: str, submitted: str, reference: str | None,
             rcv_impact: Decimal, refs: list, extra: dict | None = None):
        out.append({"category": category, "category_label": CATEGORY[category], "code": l["code"], "line": line_view(l),
                    "title": title, "rule": rule, "source": source, "submitted": submitted, "reference": reference,
                    "rcv_impact": money(rcv_impact), "acv_impact": money(acv_share(l, rcv_impact)),
                    "refs": l["refs"] + refs, **(extra or {})})

    # duplicates within the version (EST-05; bills-v1): the same work on the same item, or a word-for-word copy, in the
    # same room or section when the estimate shows them (a line without one is compared with every line, as before B4)
    bl = [billing.bills_for(l["description"], l["code"]) for l in lines]
    for j, b in enumerate(lines):
        gb = groups.get(b["row"])
        for i, a in enumerate(lines[:j]):
            ga = groups.get(a["row"])
            if ga is not None and gb is not None and ga != gb:
                continue
            m = billing.compare(a, bl[i], b, bl[j])
            same = SAME.get(basis) if ga is not None and gb is not None else None
            within = basis if same else None
            if within == "room" and not (room_label(a.get("room")) or room_label(b.get("room"))):
                same = SAME["section"]  # a measurement read as the heading: the same section, not a named room
            if m["kind"]:
                flag("duplicate", b, dup_title(a, b, m, bl[i], within),
                     ("The same work on the same item" if m["kind"] == "work" else "The same description, quantity and price")
                     + (f", {same}" if same else ""),
                     f"Line {a['code'] or a['row']} of this estimate",
                     f"{b['description']} · {usd(b['total'])}", f"{a['description']} · {usd(a['total'])}",
                     b["total"] or D0, a["refs"],
                     {"other": line_view(a), "within": within, "match": m["kind"], "why": why_chips(a, b, m, bl[i], within),
                      "shared": billing.shared_phrase(m, bl[i]) if m["kind"] == "work" else None})
                break
            if checked is not None and (b4_alike(a["description"], b["description"]) or m["layers"]):
                checked.append({"line": brief(b, bl[j]), "other": brief(a, bl[i]), "reason": m["reason"], "within": within})

    # quantities against the adjuster's measured scope (EST-03)
    items = [i for i in inventory if not i.get("pre_existing")]
    # each item's terms and measurement, read once rather than once per line (36,000 reads on CLM-90009)
    read = [(i, adj.terms(i["values"].get("component")), measured(i["values"].get("measured"))) for i in items]
    for l in lines:
        if l["qty"] is None or not l["unit"] or l["unit_price"] is None:
            continue
        lt = adj.terms(l["description"])
        hits = [(i, m) for i, it, m in read if lt & it and m and m[1] == l["unit"]]
        if not hits:
            continue
        meas = sum((m[0] for _, m in hits), D0)
        if l["qty"] > meas * (1 + QTY_TOLERANCE_PCT / 100):
            over = l["qty"] - meas
            ids = ", ".join(str(i["item_id"] or i["values"].get("component")) for i, _ in hits)
            flag("quantity", l, f"{line_name(l)} quantity is above the adjuster's measured scope",
                 f"Estimate quantity vs measured quantity (+{QTY_TOLERANCE_PCT}% allowance)", f"Adjuster inventory {ids}",
                 f"{plain(l['qty'])} {l['unit']}", f"{plain(meas)} {l['unit']} measured", over * l["unit_price"],
                 [r for i, _ in hits for r in i.get("refs") or []], {"variance_qty": plain(over)})

    # unit prices against public records, or the demo reference on the seeded demo claim only (EST-04, AC-040; the
    # region policy and the demo scope are in pricing.py). Every priced line gets a row: a line nothing covers reads
    # "No public record" (basis "none") and is never flagged
    where = where or {}
    demo_list = bool(where.get("demo_list"))
    for l in lines:
        if l["unit_price"] is None or l["qty"] is None:
            continue
        ref = pricing.reference_for(l["description"], l["unit"], where.get("state"), where.get("loss_date"), demo_list)
        if not ref:
            bench.append({"code": l["code"], "description": l["description"], "unit": l["unit"],
                          "unit_price": money(l["unit_price"]), "reference": None, "reference_label": None,
                          "basis": "none", "within": None, "refs": l["refs"], "pricing_version": pricing.VERSION,
                          "policy": pricing.REGION_POLICY, "public": None})
            continue
        row = {"code": l["code"], "description": l["description"], "unit": l["unit"], "unit_price": money(l["unit_price"]),
               "reference": money(ref["unit_price"]), "reference_label": ref["label"], "basis": ref["basis"],
               "within": None, "refs": l["refs"], "pricing_version": pricing.VERSION, "policy": pricing.REGION_POLICY,
               "public": ref["public"]}
        bench.append(row)
        if ref["unit_price"] is None:  # public records shown as context only: nothing to check against
            continue
        above = l["unit_price"] > ref["unit_price"] * (1 + PRICE_TOLERANCE_PCT / 100)
        row["within"] = not above
        if above:
            public = ref["basis"] == "public"
            flag("price", l, f"{line_name(l)} unit price is above the {'public records' if public else 'reference'}",
                 f"Unit price vs {'the highest applicable public record' if public else 'reference'} "
                 f"(+{PRICE_TOLERANCE_PCT}% tolerance)", pricing.source_text(ref),
                 f"{usd(l['unit_price'])} / {l['unit']}", f"{usd(ref['unit_price'])} / {ref['unit']} ({ref['label']})",
                 (l["unit_price"] - ref["unit_price"]) * l["qty"], [],
                 {"pricing_version": pricing.VERSION, "pricing_basis": ref["basis"]})

    # with no damage item in the file, every line would read "not in the adjuster's damage inventory" (CLM-90010: no
    # adjuster report, 26 flags; CLM-90011: none of its report's items read, 30). The check waits for the inventory
    # instead (30 Nov 2026, the user's choice), as the reconciliation waits for a supported scope (PRD v2.1 §12.2): no
    # scope rows and no flags here; build() says why ("scope_waits")
    if not inventory:
        return out, bench, scope

    # scope against the adjuster inventory and coverage decisions (EST-06): by the damage id a line cites, its
    # description or its words, and only then by meaning (B4). The lines of one item (its description) share their
    # outcome: one flag on the first line covers the repeats in the other rooms
    comps = [component(i) for i in inventory]
    outside: dict[tuple[str, str], list[tuple[dict, list[dict], list[dict], bool]]] = {}
    # each item's first line, set aside or not: while that line is set aside, the item's flag keeps its finding key.
    # So every line is matched, but only the lines not set aside are listed and flagged
    first: dict[tuple[str, str], dict] = {}
    for l in v["lines"]:
        aside = l["output_id"] in excluded
        desc = l["description"] or ""
        row = {"code": l["code"], "description": desc, "total": money(l["total"]), "refs": l["refs"], "items": []}
        if not aside:
            scope.append(row)
        if re.search(GENERAL, desc, re.I):
            row.update(status="general", note="Mitigation or general conditions: supported by the loss without a damage item")
            continue
        hits, how = lexical(l, inventory)
        sim, tried = None, bool(vectors) and vectors.has(desc)
        if not hits and tried:
            best = vectors.best(desc, comps)
            if best and best[1] >= semantic.THRESHOLD:
                hits, how, sim = [inventory[best[0]]], "meaning", round(best[1], 3)
        current = [i for i in hits if not i.get("pre_existing")]
        nc = [i for i in current if (cov_decisions.get(i["subject"]) or {}).get("decision") == "not_covered"]
        row["items"] = [{"item_id": i["item_id"], "component": i["values"].get("component"), "pre_existing": bool(i.get("pre_existing")),
                         "coverage": (cov_decisions.get(i["subject"]) or {}).get("decision"), "refs": i.get("refs") or []} for i in hits]
        row.update(status="no_match" if not hits else "pre_existing_only" if not current
                   else "not_covered" if nc and len(nc) == len(current) else "in_scope",
                   note=f"Matched by meaning (similarity {sim:.2f}), not by its words: check the link" if how == "meaning" else None,
                   match=how, similarity=sim)
        if row["status"] in ("no_match", "pre_existing_only", "not_covered"):
            item = (row["status"], g.norm(desc) or f"row {l['row']}")
            first.setdefault(item, l)
            if not aside:
                outside.setdefault(item, []).append((l, hits, nc, tried))
    for item, members in outside.items():
        status, (l, hits, nc, tried) = item[0], members[0]
        more = [m[0] for m in members[1:]]
        k = len(more)
        also, plural = (f" and {k} more line{'s' if k > 1 else ''} of the same item", True) if k else ("", False)
        rcv = sum((m[0]["total"] or D0 for m in members), D0)
        group = {"repeats": [line_view(x) for x in more], "lines": k + 1,
                 "acv_impact": money(sum((acv_share(m[0], m[0]["total"] or D0) for m in members), D0))} if k else {}
        if first[item] is not l:  # the item's first line is set aside: the flag on its other lines keeps its finding
            group["finding_key"] = lkey(first[item])
        desc = l["description"] or ""
        if status == "no_match":
            flag("out_of_scope", l, f"{line_name(l)}{also} {'are' if plural else 'is'} not in the adjuster's damage inventory",
                 "Estimate line without a matching damage item (by damage id, description or words"
                 + (", or by meaning)" if tried else ")"), "Adjuster inventory", desc, "No matching damage item",
                 rcv, [], group)
        elif status == "pre_existing_only":
            flag("out_of_scope", l, f"{line_name(l)}{also} {'match' if plural else 'matches'} only damage noted as pre-existing",
                 "Estimate line linked only to pre-existing damage", "Adjuster inventory",
                 desc, ", ".join(str(i["item_id"]) for i in hits), rcv, [r for i in hits for r in i.get("refs") or []], group)
        else:
            flag("out_of_scope", l, f"{line_name(l)}{also} {'are' if plural else 'is'} linked to an item decided not covered",
                 "Estimate line vs coverage decision", "Coverage review", desc,
                 ", ".join(f"{i['item_id']}: not covered" for i in nc), rcv, [r for i in nc for r in i.get("refs") or []], group)
    return out, bench, scope


def build(db: Session, claim: Claim, embed: str = "cached") -> dict:
    """The estimate checks. embed="compute" (the rule run) may ask the embedding model for the vectors it lacks; the
    screens use "cached", so they show what the rule run decided and never call a model. The lines a reviewer set
    aside are left out of the checks (30 Nov 2026: they kept their scope, price, quantity and duplicate flags, which
    "Needs you" counted, though the line list says set-aside lines are left out of the rule checks). They stay in
    `current`, so the version's totals, reconciliation and changes do not move; saving a set-aside re-runs the rules
    (api/estimate.py save_changes), which resolves their flags' open findings and reopens them when a line is put back."""
    from app.api.stages import decisions_for  # local import: the API module imports the rules

    vs = versions(db, claim)
    current = vs[-1] if vs else None
    inventory = adj.build(db, claim)["inventory"] if current else []
    loss = loss_state(db, claim)
    where = {"state": loss["state"], "loss_date": claim.loss_date, "demo_list": pricing.demo_list_for(claim.id)}
    groups, basis = grouping(db, current) if current else ({}, None)
    # every line's vectors, a set-aside one's too: a line put back is matched by meaning on the screens at once
    vec = scope_vectors(db, current["lines"], inventory, embed == "compute") if current else None
    out = excluded_ids(db, claim.id) if current else set()
    checked: list[dict] = []
    fl, bench, scope = flags(current, inventory, decisions_for(db, claim.id, "initial_review"), where, groups=groups,
                             basis=basis, vectors=vec, excluded=out, checked=checked) if current else ([], [], [])
    return {"versions": vs, "current": current, "reconciliation": reconcile(current) if current else [],
            "deltas": [delta(a, b) for a, b in zip(vs, vs[1:])], "flags": fl, "benchmarks": bench, "scope": scope,
            "checked": checked[:CHECKED_MAX], "checked_count": len(checked), "bills_version": billing.VERSION,
            "grouping": {"basis": basis, "groups": len(set(groups.values()))},
            "meaning": vec.info() if vec else {"version": semantic.VERSION, "mode": semantic.mode(), "texts": 0},
            "price_coverage": price_coverage(current, bench, where["demo_list"], out) if current else None,
            "scope_waits": scope_waits(db, claim.id) if current and not inventory else None,
            "loss_state": loss, "rule_version": settings.ruleset}


SCOPE_WAITS = "Scope check waits for the adjuster's damage inventory"


def scope_waits(db: Session, claim_id: str) -> dict:
    """Why the scope check waits (flags() skips it while no damage item is in the file): no adjuster report yet, or
    none of its damage items was read. A note for the screens, not a finding: nothing for a reviewer to decide."""
    from sqlalchemy import select

    from app.models import Document

    # the documents facts.py reads the inventory from: the effective type (a reviewer's correction first), active only
    report = any(d.effective_type == "adjuster_report" and d.active
                 for d in db.scalars(select(Document).where(Document.claim_id == claim_id)))
    why = "No damage item was read from the adjuster's report" if report else "No adjuster report is in the file yet"
    return {"title": SCOPE_WAITS, "report": report,
            "detail": f"{why}. Estimate lines are checked against its damage inventory once one is in the file; "
                      "the price and duplicate checks still run."}


STATE_FROM = (("fnol", "property_address"), ("adjuster_report", "loss_location"))


def loss_state(db: Session, claim: Claim) -> dict:
    """The loss's state for the region policy (pricing.REGION_POLICY) and where it was read: the claim's property
    address, else the FNOL's property address, else the adjuster report's loss location (effective values, so a
    person's correction wins), with the refs of the words it was read from."""
    st = None if settings.ctx_compare else pricing.state_of(claim.property_address)  # ctx-compare-v1: documents first
    if st:
        return {"state": st, "from": "claim", "refs": []}
    for doc_type, name in STATE_FROM:
        f = facts.fields(db, claim.id, doc_type).get(name)
        st = pricing.state_of(f["value"] if f else None)
        if st:
            return {"state": st, "from": doc_type, "refs": f.get("refs") or []}
    st = pricing.state_of(claim.property_address) if settings.ctx_compare else None  # the record last
    if st:
        return {"state": st, "from": "claim", "refs": []}
    return {"state": None, "from": None, "refs": []}


def price_coverage(v: dict, bench: list[dict], demo_list: bool, excluded: set[str] | frozenset[str] = frozenset()) -> dict:
    """How many of an estimate version's lines have an applicable public record (counts only, plan step 4): priced
    lines checked against an applicable record, shown with context records only, checked against the demo list (the
    demo claim only), and with no record. `lines` counts every line; `set_aside` the ones a reviewer set aside
    (`excluded`), which are not checked and so not in `priced`."""
    n = {k: sum(1 for r in bench if r["basis"] == b) for k, b in
         (("applicable", "public"), ("context", "context"), ("demo", "demo"), ("none", "none"))}
    aside = sum(1 for l in v["lines"] if l["output_id"] in excluded)
    return {"lines": len(v["lines"]), "priced": len(bench), **n, "set_aside": aside, "demo_list": demo_list,
            "version": pricing.VERSION}


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    b = build(db, claim, embed="compute")
    if not b["current"]:
        return
    cur = b["current"]
    order = version_order(b["versions"])
    if order:
        why = [f"{v['label']} ({v['document'].filename}): version number "
               + ("not read" if (v["fields"].get("version") or {}).get("value") in (None, "") else "not found on the page")
               for v in order["unsure"]]
        why += [f"{x['label']} and {y['label']} carry the same version number" for x, y in order["same"]]
        refs, seen = [], set()
        for v in order["unsure"] + [v for pair in order["same"] for v in pair]:
            for r in (v["fields"].get("version") or {}).get("refs") or [{"document_id": v["document"].id,
                                                                          "page": v["document"].page_from or 1}]:
                if (r.get("document_id"), r.get("page")) not in seen:
                    seen.add((r.get("document_id"), r.get("page")))
                    refs.append(r)
        sink.add("estimate", "EST.version_order", "Current estimate not confirmed", severity="high", category="reconciliation",
                 detail=(f"Every estimate check uses {cur['label']} ({cur['document'].filename}) as the current estimate, "
                         f"chosen by version number, then by upload time. {'; '.join(why)}. A person confirms or corrects "
                         "the version number on each estimate's document page."),
                 refs=refs, data={"current": cur["document"].id, "unsure": [v["document"].id for v in order["unsure"]]})
    for c in b["reconciliation"]:
        if c["ok"] is False:
            sink.add("estimate", f"EST.reconcile.{c['code']}", f"Estimate {cur['label']}: {c['label'].lower()} does not reconcile",
                     severity="high", category="reconciliation", key=cur["document"].id,
                     detail=f"Computed {c['computed'] or '—'}, printed {c['printed'] or '—'} (difference {c['difference'] or '—'}). "
                            f"{c['basis']}." if c["computed"] else c["basis"], refs=c["refs"])
    for f in b["flags"]:
        more = f.get("repeats") or []
        codes = [f["code"]] + [x["code"] for x in more]
        shown = ", ".join(str(c) for c in codes[:REPEATS_IN_DETAIL]) + (
            f" and {len(codes) - REPEATS_IN_DETAIL} more" if len(codes) > REPEATS_IN_DETAIL else "")
        sink.add("estimate", f"EST.{f['category']}", f["title"], severity="medium", category=f["category"],
                 key=flag_key(f), amount=Decimal(f["acv_impact"]),
                 detail=f"{f['rule']}. Submitted {f['submitted']}; reference {f['reference'] or '—'} ({f['source']}). "
                        + (f"The same line item is on {len(codes)} lines ({shown}); one decision covers them. " if more else "")
                        + f"Potential impact {f['rcv_impact']} RCV / {f['acv_impact']} ACV. A potential variance for review, "
                        "not a finding of overcharging.",
                 refs=f["refs"] + [r for x in more for r in x["refs"]],
                 data={**{k: f[k] for k in ("code", "rule", "source", "submitted", "reference", "rcv_impact",
                                            "acv_impact", "category_label")},
                       **{k: f[k] for k in ("pricing_version", "pricing_basis") if k in f},
                       **({"lines": len(codes), "codes": codes} if more else {})})
    legacy_run(db, claim, cur, sink)  # PRD v2.1 §11.4, §11.5, §11.7, §11.8


# ======================================================================================================================
# PRD v2.1 §11: the ten legacy estimate rules, R&R vs D&R, depreciation kinds, Estimate of Loss, version changes, edits
# ======================================================================================================================
CONFIG_VERSION = "est-legacy-1"  # the thresholds below; stored on every finding, check row and export (PRD v2.1 §11.4)
LARGE_LINE = Decimal("10000")  # rule 1: attention threshold on a line's RCV / ACV / total
LABOUR_HOURS = Decimal("60")  # rule 3: hours on one labour line
OP_LEGACY_PCT = Decimal("20")  # rule 8: the legacy O&P baseline, never a universal limit
EOL_TOLERANCE = Decimal("1.00")  # Estimate of Loss vs an estimate total on the same basis
# Rule 9 baseline when no `jurisdictions` row covers the state: is repair labour to real property taxed? A starting
# configuration to validate against state and local rules (PRD v2.1 §11.4), not tax advice; unknown states are "unable".
LABOUR_TAXABLE = {"IL": "no", "CA": "no", "FL": "no", "TX": "yes", "WA": "yes"}
EXCLUDE_FIELD = "excluded"  # Correction.field of a line set aside; other fields are the corrected cells
CORR_ENTITY = "estimate_line"
EDITABLE = ("description", "qty", "unit", "unit_price", "total", "room", "dep_pct", "depreciation")
NUMERIC = {"qty", "unit_price", "total", "dep_pct", "depreciation"}
HOUR_UNITS = {"HR", "HRS", "HOUR", "HOURS"}
LABOUR_RE = re.compile(r"\b(?:labou?r(?:er)?|carpenter|plumber|electrician|technician|foreman|helper|per hour|hourly)\b", re.I)
OPEN_RE = re.compile(r"\bopen item\b|\btbd\b|\bpending\b|\bunpriced\b|to be determined|price to be", re.I)
ADMIN_RE = re.compile(r"administrat|office expense|vendor office|admin(?:istrative)? fee|project management fee", re.I)
POOR_RE = re.compile(r"\b(?:poor|sub-?par)\b", re.I)
SPECIALIST_RE = re.compile(r"\bspecialist\b|(?:assigned|retained).{0,40}(?:engineer|consultant|architect|hygienist)"
                           r"|(?:engineer|consultant|architect|hygienist).{0,40}(?:assigned|retained)", re.I)
CARPET_RE = re.compile(r"\bcarpet\b", re.I)
NOT_CARPET_REPLACE = re.compile(r"\b(?:remov\w*|detach\w*|clean\w*|dispos\w*|haul\w*|pad only)\b", re.I)
REPLACE_RE = re.compile(r"\br\s*&\s*r\b|\breplace\w*|\binstall\w*", re.I)
DETACH_RE = re.compile(r"\bdetach\w*|\bd\s*&\s*r\b|\breset\b", re.I)
OP_WORDS = {"remove", "replace", "replaced", "detach", "reset", "install", "installed", "and", "incl", "including", "new"}

RULES = [  # (no, id, name, legacy trigger as the PRD words it)
    (1, "EST.L01", "Large exposure line items", "RCV, ACV or total on a line above the configured threshold"),
    (2, "EST.L02", "Manual bid / asterisk items", "A manual-bid (asterisk) line carries O&P"),
    (3, "EST.L03", "Labour hour thresholds", "Labour hours on a line above the configured threshold"),
    (4, "EST.L04", "Open items", "Open or unpriced scope in the estimate"),
    (5, "EST.L05", "Vendor administrative expense", "Vendor administration or office expense without support"),
    (6, "EST.L06", "Condition check", "Item condition poor or subpar while the line is replaced at full value"),
    (7, "EST.L07", "Specialist assignment", "A specialist trade or consultant is assigned"),
    (8, "EST.L08", "O&P application", "O&P above the legacy baseline"),
    (9, "EST.L09", "Tax on labour", "Sales tax charged on a labour line where labour is not taxable"),
    (10, "EST.L10", "Carpet replacement", "Carpet replacement identified"),
]
SEVERITY = {1: "medium", 2: "medium", 3: "medium", 4: "medium", 5: "medium", 6: "medium", 7: "low", 8: "medium",
            9: "medium", 10: "low"}


def lid(l: dict) -> str:
    """The line as the estimate prints it: its row number, else our row count."""
    return str(l["code"] or f"row {l['row']}")


def lkey(l: dict) -> str:
    return f"{l['document_id']}:{l['code'] or l['row']}"


def flag_key(f: dict) -> str:
    """The finding key of one of flags()' flags: its line's key (code, else row). For an item whose first line is set
    aside, the key of that first line (`finding_key`): the flag on the item's other lines keeps the item's finding, and
    any decision on it, and the finding does not fork when the line is put back. The rule run and the screens that join
    flags to findings both use it. It was "{document}:{code}", so every line without a code shared one finding and
    each overwrote the last one's title (30 Nov 2026: 5 open findings on 3 claims). Coded lines keep their ids."""
    return f.get("finding_key") or lkey(f["line"])


def is_labour(l: dict) -> bool:
    return (l.get("unit") or "") in HOUR_UNITS or bool(LABOUR_RE.search(l.get("description") or ""))


def hours_of(l: dict) -> Decimal | None:
    return l["qty"] if (l.get("unit") or "") in HOUR_UNITS else None


def _usd(x: Decimal | None) -> str:
    return usd(x) if x is not None else "-"


def totals(v: dict, lines: list[dict] | None = None) -> dict:
    """The headline totals of one estimate version (PRD v2.1 §11.2, §11.8): the printed summary values, with
    recoverable and non-recoverable depreciation kept apart (from the printed summary, else the sum of the lines whose
    kind the estimate printed). Every value is a money string; the browser never adds them."""
    lines = v["lines"] if lines is None else lines
    live = [l for l in lines if not l.get("excluded")]
    rec = sum((l["depreciation"] for l in live if l["depreciation"] is not None and l.get("dep_kind") == "recoverable"), D0)
    non = sum((l["depreciation"] for l in live if l["depreciation"] is not None and l.get("dep_kind") == "non_recoverable"), D0)
    unk = sum((abs(l["depreciation"]) for l in live if l["depreciation"] and not l.get("dep_kind")), D0)
    kinds = any(l.get("dep_kind") for l in live)

    def put(key: str, *alts: str) -> dict:
        for k in (key, *alts):
            x = hval(v, k)
            if x is not None:
                return {"value": money(abs(x) if k.endswith("depreciation") else x), "refs": hrefs(v, k), "from": "printed"}
        return {"value": None, "refs": [], "from": None}

    out = {k: put(k) for k in ("rcv", "acv", "overhead", "profit", "sales_tax", "line_item_total", "deductible", "net_claim")}
    out["depreciation"] = put("depreciation")
    out["rec_depreciation"] = put("rec_depreciation")
    out["nonrec_depreciation"] = put("nonrec_depreciation")
    out["op"] = put("overhead_profit")
    if out["op"]["value"] is None and hval(v, "overhead") is not None and hval(v, "profit") is not None:
        out["op"] = {"value": money(hval(v, "overhead") + hval(v, "profit")), "refs": hrefs(v, "overhead", "profit"), "from": "printed"}
    if kinds:  # the kinds the lines print fill what the summary does not show
        if out["rec_depreciation"]["value"] is None:
            out["rec_depreciation"] = {"value": money(rec), "refs": [r for l in live if l.get("dep_kind") == "recoverable" for r in l["refs"]][:6], "from": "lines"}
        if out["nonrec_depreciation"]["value"] is None:
            out["nonrec_depreciation"] = {"value": money(non), "refs": [r for l in live if l.get("dep_kind") == "non_recoverable" for r in l["refs"]][:6], "from": "lines"}
    out["lines_total"] = {"value": money(sum((l["total"] for l in live if l["total"] is not None), D0)), "refs": [], "from": "lines"}
    out["dep_type_verified"] = bool(kinds and unk == 0) or (out["rec_depreciation"]["from"] == "printed" and out["nonrec_depreciation"]["from"] == "printed")
    out["dep_unlabelled"] = money(unk) if unk else None
    return out


def depreciation_kinds(v: dict, lines: list[dict]) -> dict:
    """§11.8: recoverable `( )` and non-recoverable `< >` depreciation, each reconciled to the printed summary when it is
    printed, and "Depreciation type not verified" when the estimate shows no kind."""
    live = [l for l in lines if not l.get("excluded")]
    t = totals(v, lines)
    sums = {k: sum((l["depreciation"] for l in live if l["depreciation"] is not None and l.get("dep_kind") == k), D0)
            for k in ("recoverable", "non_recoverable")}
    checks = []
    for kind, key, label in (("recoverable", "rec_depreciation", "Recoverable depreciation"),
                             ("non_recoverable", "nonrec_depreciation", "Non-recoverable depreciation")):
        printed = hval(v, key)
        printed = abs(printed) if printed is not None else None
        has = any(l.get("dep_kind") == kind for l in live)
        if printed is not None and not any(l.get("dep_kind") for l in live):
            checks.append({"kind": kind, "label": label, "ok": None, "lines": None, "printed": money(printed), "difference": None,
                           "reason": "Unable to verify: the summary prints this amount but no line was read with its ( ) or < > mark",
                           "refs": t[key]["refs"]})
            continue
        if printed is None and not has:
            checks.append({"kind": kind, "label": label, "ok": None, "lines": None, "printed": None, "difference": None,
                           "reason": "Depreciation type not verified: the estimate shows no such amount or mark", "refs": []})
            continue
        got = sums[kind]
        ok = None if printed is None else abs(printed - got) <= TOLERANCE
        checks.append({"kind": kind, "label": label, "ok": ok, "lines": money(got), "printed": money(printed),
                       "difference": money(printed - got) if printed is not None else None,
                       "reason": ("Lines marked this way add up to the printed summary" if ok else
                                  "Printed summary differs from the lines marked this way" if ok is False else
                                  "No printed summary to compare; the lines' marks are the source"),
                       "refs": t[key]["refs"] or [r for l in live if l.get("dep_kind") == kind for r in l["refs"]][:6]})
    return {"checks": checks, "verified": t["dep_type_verified"], "unlabelled": t["dep_unlabelled"],
            "recoverable": money(sums["recoverable"]), "non_recoverable": money(sums["non_recoverable"])}


def _plain_words(text: str | None) -> set[str]:
    return {w for w in words(text) if w not in OP_WORDS}


def rr_dr_pairs(lines: list[dict]) -> list[tuple[dict, dict]]:
    """§11.5: a replace (or R&R) and a detach-and-reset of the same item in the same room."""
    live = [l for l in lines if not l.get("excluded")]
    out = []
    for i, a in enumerate(live):
        ta = a.get("description") or ""
        if not (REPLACE_RE.search(ta) and not DETACH_RE.search(ta)):
            continue
        for b in live:
            tb = b.get("description") or ""
            if b is a or not (DETACH_RE.search(tb) and not REPLACE_RE.search(tb)):
                continue
            if g.norm(a.get("room") or "") != g.norm(b.get("room") or ""):
                continue
            if overlap(_plain_words(ta), _plain_words(tb)) >= 0.6:
                out.append((a, b))
    return out


def _hit(no: int, l: dict | None, title: str, detail: str, *, value=None, reference=None, refs=None, key: str | None = None,
         severity: str | None = None, extra: dict | None = None) -> dict:
    return {"no": no, "code": RULES[no - 1][1], "title": title, "detail": detail, "severity": severity or SEVERITY[no],
            "value": value, "reference": reference, "refs": refs if refs is not None else (l["refs"] if l else []),
            "key": key or (lkey(l) if l else "header"), "line": lid(l) if l else None,
            "output_id": l["output_id"] if l else None, "data": extra or {}}


def _op_step(label: str, value: Decimal | str | None, op: str | None = None, printed: bool | None = None,
             result: bool = False, pct: bool = False) -> dict:
    """One step of the O&P percent, in rules/financial.step's shape (a percent carries unit "%")."""
    v = money(value) if isinstance(value, Decimal) and not pct else (str(value) if value is not None else None)
    return {"label": label, "value": v, "unit": "%" if pct else None, "qty": pct, "op": op, "printed": printed,
            "result": result}


def op_percent(header: dict, lines: list[dict]) -> dict:
    """Combined O&P as a percentage of the amount the estimate prints it on (PRD v2.1 §11.5): the printed overhead and
    profit (or O&P) over the printed line item total, else from the lines' own O&P column over the lines before O&P and
    tax. Inputs and ordered steps are returned so the calculation can be shown.

    op-base-v1 (7 Dec 2026): when the estimate's summary block prints its O&P after a Subtotal that is the line item
    total plus the tax (`header["op_base"]`, modules/payments/estsummary.op_base), that subtotal is the base. CLM-90013
    prints 10 % + 10 % on Line Item Total + Material Sales Tax: 20.0 % of its base, 20.4 % of the line items alone, and
    the 20.4 % raised EST.L08 when SUMMARY_BLOCK went live. Without a printed base (no summary block, SUMMARY_BLOCK off,
    O&P printed straight after the line item total, a subtotal that does not tie out, or a line item total a person
    corrected) the base is the line item total, as before."""
    ov, pr, base = header.get("overhead"), header.get("profit"), header.get("line_item_total")
    op = header.get("op")
    ob = header.get("op_base") or None
    src = "the printed summary"
    if op is None and ov is not None and pr is not None:
        op = ov + pr
    lit, label, note = base, None, None
    if op is None or base is None:
        live = [l for l in lines if not l.get("excluded")]
        ops = [l["op"] for l in live if l.get("op") is not None]
        if not ops:
            return {"pct": None, "inputs": {}, "source": None}
        op = sum(ops, D0)
        base = lit = sum((l["total"] or D0) - (l.get("op") or D0) - (l.get("tax") or D0) for l in live)
        src = "the lines' O&P column"
    elif ob:
        if not ob["ok"]:
            note = f"{ob['note']}: the line item total is the base"
        elif ob["key"] == "subtotal" and abs(ob["line_item_total"] - base) > Decimal("0.01"):
            note = (f"the line item total used here ({money(base)}) is not the {money(ob['line_item_total'])} the summary "
                    f"prints before “{ob['label']}”: the line item total is the base")
        elif ob["key"] == "subtotal":
            base, label = ob["value"], ob["label"]
    if not base:
        return {"pct": None, "inputs": {}, "source": src}
    pct = (op / base * 100).quantize(Decimal("0.1"))
    inputs = {"op": money(op), "base": money(base)}
    steps = []
    if ov is not None and pr is not None and src == "the printed summary":
        inputs.update(overhead=money(ov), profit=money(pr), overhead_pct=str((ov / base * 100).quantize(Decimal("0.1"))),
                      profit_pct=str((pr / base * 100).quantize(Decimal("0.1"))))
        steps += [_op_step("Overhead", ov, printed=True), _op_step("Profit", pr, "+", printed=True), _op_step("O&P", op, "=")]
    else:
        steps.append(_op_step("O&P" if src == "the printed summary" else "O&P on the lines", op, printed=src == "the printed summary"))
    if label:  # the printed subtotal the O&P is applied on
        added = [{"label": a["label"], "value": money(a["value"])} for a in ob["added"]]
        inputs.update(base_label=label, line_item_total=money(lit), added_to_base=added,
                      pct_of_line_items=str((op / lit * 100).quantize(Decimal("0.1"))) if lit else None)
        steps += [_op_step("Line item total", lit, printed=True),
                  *[_op_step(a["label"], a["value"], "+", printed=True) for a in ob["added"]],
                  _op_step(label, base, "=", printed=True)]
    else:
        steps.append(_op_step("Line item total" if src == "the printed summary" else "Lines before O&P and tax", base,
                              printed=src == "the printed summary"))
    steps.append(_op_step(f"O&P ÷ {label or 'line item total'} × 100", pct, "=", result=True, pct=True))
    inputs["steps"] = steps
    if ob is not None or label:
        inputs["op_base_version"] = estsummary.OP_BASE_VERSION
    if note:
        inputs["base_note"] = note
    return {"pct": pct, "inputs": inputs, "source": src, "base_label": label}


def labour_taxability(db: Session | None, claim: Claim | None, state: str | None) -> dict | None:
    """Is repair labour taxed here? A `jurisdictions` row with labor_taxable wins; else the built-in baseline table."""
    if state and db is not None:
        from app.models import Jurisdiction
        from sqlalchemy import select

        rows = db.scalars(select(Jurisdiction).where(Jurisdiction.state == state, Jurisdiction.labor_taxable.is_not(None))).all()
        if claim and settings.ctx_compare:  # ctx-compare-v1: the loss location's city, not a mailing address's
            from app.services.rules.record_check import loss_address
            addr = (loss_address(db, claim) or "").lower()
        else:
            addr = (claim.property_address or "").lower() if claim else ""
        row = next((r for r in rows if r.city and r.city.lower() in addr), None) or (rows[0] if rows else None)
        if row:
            return {"labor_taxable": row.labor_taxable, "source": f"jurisdiction {row.id}", "note": row.tax_note}
    if state and state in LABOUR_TAXABLE:
        return {"labor_taxable": LABOUR_TAXABLE[state], "source": f"built-in baseline table ({CONFIG_VERSION})", "note": None}
    return None


def legacy_rules(lines: list[dict], *, header: dict | None = None, state: str | None = None,
                 tax_rule: dict | None = None, doc_ref: list | None = None) -> list[dict]:
    """The ten legacy estimate rules (PRD v2.1 §11.4) on one version's lines. Pure: no database. Each result is
    {no, id, name, trigger, outcome (pass|flag|review|unable), reason, value, reference, hits}; a hit is one line (or the
    summary) that fired, with its refs. Excluded lines are not checked."""
    header = header or {}
    live = [l for l in lines if not l.get("excluded")]
    res: dict[int, dict] = {}

    def done(no: int, hits: list[dict], ok_reason: str, *, value=None, reference=None, outcome: str | None = None,
             reason: str | None = None, data: dict | None = None) -> None:
        n, rid, name, trig = RULES[no - 1]
        if outcome is None:
            outcome = "pass" if not hits else ("flag" if any(h["severity"] != "low" for h in hits) else "review")
        res[no] = {"no": no, "id": rid, "name": name, "trigger": trig, "outcome": outcome,
                   "reason": reason or (ok_reason if not hits else f"{len(hits)} {'line' if len(hits) == 1 else 'lines'} to review"),
                   "value": value, "reference": reference, "hits": hits, "config_version": CONFIG_VERSION,
                   **({"data": data} if data else {})}

    # 1 large exposure
    hits, top = [], D0
    for l in live:
        vals = [x for x in (l["total"], l["acv"]) if x is not None]
        m = max(vals, default=None)
        top = max(top, m or D0)
        if m is not None and m > LARGE_LINE:
            hits.append(_hit(1, l, f"Line {lid(l)} is over {usd(LARGE_LINE)}",
                             f"Line {lid(l)} ({l['description']}): total {_usd(l['total'])}, ACV {_usd(l['acv'])}, above the "
                             f"{usd(LARGE_LINE)} attention threshold (config {CONFIG_VERSION}). An attention threshold, not proof of leakage.",
                             value=format(m, "f"), reference=format(LARGE_LINE, "f")))
    done(1, hits, f"No line above {usd(LARGE_LINE)}; the largest is {usd(top)}", value=format(top, "f"), reference=format(LARGE_LINE, "f"))

    # 2 manual bid with O&P
    hits, manual = [], 0
    for l in live:
        t = l.get("description") or ""
        if t.lstrip().startswith("*") or re.search(r"manual bid", t, re.I):
            manual += 1
            if (l.get("op") or D0) > 0:
                hits.append(_hit(2, l, f"Manual-bid line {lid(l)} carries O&P",
                                 f"Line {lid(l)} ({t}) is a manual bid and carries O&P of {_usd(l['op'])}. Review the justification, the "
                                 "trades it includes and whether O&P applies to it.", value=format(l["op"], "f"), reference="0"))
    done(2, hits, f"{manual} manual-bid line(s), none carrying O&P" if manual else "No manual-bid lines")

    # 3 labour hours
    hits, most = [], D0
    for l in live:
        h = hours_of(l)
        if h is None:
            continue
        most = max(most, h)
        if h > LABOUR_HOURS:
            hits.append(_hit(3, l, f"Line {lid(l)}: {plain(h)} labour hours",
                             f"Line {lid(l)} ({l['description']}): {plain(h)} {l.get('unit')} at {_usd(l['unit_price'])}, above the "
                             f"{plain(LABOUR_HOURS)}-hour threshold (configurable by trade).", value=plain(h), reference=plain(LABOUR_HOURS)))
    done(3, hits, f"No labour line above {plain(LABOUR_HOURS)} hours" + (f"; the most is {plain(most)}" if most else ""),
         value=plain(most), reference=plain(LABOUR_HOURS))

    # 4 open items
    hits = []
    for l in live:
        t = l.get("description") or ""
        unpriced = (l["total"] in (None, D0)) and (l["unit_price"] in (None, D0))
        if OPEN_RE.search(t) or (unpriced and l["qty"] and re.search(r"\b(?:allowance|tbd)\b", t, re.I)):
            hits.append(_hit(4, l, f"Open item on line {lid(l)}",
                             f"Line {lid(l)} ({t}) is open or unpriced scope; its amount is {_usd(l['total'])} and may be unknown.",
                             value=format(l["total"], "f") if l["total"] is not None else None))
    done(4, hits, "No open or unpriced scope")

    # 5 vendor administrative expense
    hits = []
    for l in live:
        if ADMIN_RE.search(l.get("description") or ""):
            hits.append(_hit(5, l, f"Administrative expense on line {lid(l)}",
                             f"Line {lid(l)} ({l['description']}): {_usd(l['total'])}. Request the invoice, contract or scope that supports it.",
                             value=format(l["total"], "f") if l["total"] is not None else None))
    done(5, hits, "No vendor administration or office expense")

    # 6 condition
    hits = []
    for l in live:
        txt = " ".join(x for x in (l.get("cond"), l.get("description")) if x)
        if POOR_RE.search(txt) and (l["dep_pct"] in (None, D0)) and not NOT_CARPET_REPLACE.search(l.get("description") or "x") \
                and (l["total"] or D0) > 0:
            hits.append(_hit(6, l, f"Line {lid(l)}: poor condition, no depreciation",
                             f"Line {lid(l)} ({l['description']}) says the existing item is in poor condition, yet it is priced at "
                             f"{plain(l['dep_pct'] or D0)}% depreciation ({_usd(l['total'])}). Does the condition support the value basis? A reviewer decides.",
                             value=f"{plain(l['dep_pct'] or D0)}%", reference="depreciated for condition"))
    done(6, hits, "No line combines poor condition with full value")

    # 7 specialist
    hits = []
    for l in live:
        if SPECIALIST_RE.search(l.get("description") or ""):
            hits.append(_hit(7, l, f"Specialist assigned: line {lid(l)}",
                             f"Line {lid(l)} ({l['description']}), {_usd(l['total'])}. Surfaced for review; no leakage amount is calculated.",
                             value=format(l["total"], "f") if l["total"] is not None else None))
    done(7, hits, "No specialist assignment")

    # 8 O&P above the legacy baseline
    opp = op_percent(header, live)
    if opp["pct"] is None:
        done(8, [], "", outcome="unable", reason="Overhead and profit could not be read from the estimate", reference=plain(OP_LEGACY_PCT))
    else:
        hits = []
        i = opp["inputs"]
        bl = opp.get("base_label")  # op-base-v1: the printed subtotal the O&P is applied on (line items + tax)
        on_what = (f"the {usd(Decimal(i['base']))} “{bl}” it is printed on (line items {usd(Decimal(i['line_item_total']))}"
                   + "".join(f" + {a['label']} {usd(Decimal(a['value']))}" for a in i["added_to_base"]) + ")") if bl else None
        if opp["pct"] > OP_LEGACY_PCT:
            split = f" (overhead {i['overhead_pct']}% + profit {i['profit_pct']}%)" if "overhead_pct" in i else ""
            hits.append(_hit(8, None, f"O&P is {opp['pct']}% of the {bl.lower() if bl else 'line items'}",
                             f"O&P {usd(Decimal(i['op']))} on {on_what or usd(Decimal(i['base'])) + ' of line items'} is {opp['pct']}%{split}, from {opp['source']}. "
                             f"The legacy baseline is {plain(OP_LEGACY_PCT)}%; it is a configured baseline, not a universal legal maximum: apply the "
                             "carrier's and the contract's O&P rule.", value=str(opp["pct"]), reference=plain(OP_LEGACY_PCT),
                             refs=(header.get("refs") or doc_ref or []) + ((header.get("op_base") or {}).get("refs") or [] if bl else []),
                             extra=i))
        ok = (f"O&P is {opp['pct']}% of {on_what}, within the legacy {plain(OP_LEGACY_PCT)}% baseline"
              + (f"; it is {i['pct_of_line_items']}% of the line items alone" if i.get("pct_of_line_items") else "") if bl else
              f"O&P is {opp['pct']}%, within the legacy {plain(OP_LEGACY_PCT)}% baseline")
        done(8, hits, ok, value=str(opp["pct"]), reference=plain(OP_LEGACY_PCT), data=i)

    # 9 tax on labour
    taxed = [l for l in live if is_labour(l) and (l.get("tax") or D0) > 0]
    if not taxed:
        done(9, [], "No tax on any labour line")
    else:
        tx = (tax_rule or {}).get("labor_taxable")
        src = (tax_rule or {}).get("source") or "no taxability rule"
        if tx == "yes":
            done(9, [], f"Labour is taxable in {state} ({src}); {len(taxed)} taxed labour line(s) fit that")
        else:
            hits = []
            for l in taxed:
                if tx == "no":
                    t9, sev = (f"Tax on labour line {lid(l)}", "medium")
                    why = f"Labour is not taxed in {state} under {src}."
                else:
                    t9, sev = (f"Tax on labour line {lid(l)}: taxability not confirmed", "low")
                    why = (f"Whether repair labour is taxed in {state or 'this state'} depends on work type and locality "
                           f"({src}); validate before treating it as an error.")
                hits.append(_hit(9, l, t9, f"Line {lid(l)} ({l['description']}) carries tax of {_usd(l['tax'])}. {why}",
                                 value=format(l["tax"], "f"), reference=tx or "not configured", severity=sev))
            done(9, hits, "")

    # 10 carpet replacement
    hits = []
    for l in live:
        t = l.get("description") or ""
        if CARPET_RE.search(t) and REPLACE_RE.search(t) and not NOT_CARPET_REPLACE.search(t.split(",")[0]):
            hits.append(_hit(10, l, f"Carpet replacement on line {lid(l)}",
                             f"Line {lid(l)} ({t}): {plain(l['qty'])} {l.get('unit') or ''}, {_usd(l['total'])}. Compare the visible damage, area, "
                             "contamination evidence and cleaning or repair alternatives; replace versus clean is a reviewer decision.",
                             value=format(l["total"], "f") if l["total"] is not None else None))
    done(10, hits, "No carpet replacement")
    return [res[n] for n in sorted(res)]


def eol_check(db: Session, claim: Claim, t: dict) -> dict:
    """§11.7: the adjuster's Estimate of Loss against the estimate totals, on a matching basis only. A figure with no
    stated basis that equals no estimate total stays "Unable to Verify": no arithmetic mismatch is raised."""
    f = facts.fields(db, claim.id, "adjuster_report").get("estimate_of_loss")
    val = g.to_decimal(f["value"]) if f and f.get("value") not in (None, "") else None
    if val is None:
        return {"status": "missing", "value": None, "basis": None, "reason": "The adjuster report states no Estimate of Loss", "compare": [], "refs": []}
    raw = f"{f.get('raw_value') or ''} {f.get('value') or ''}"
    basis = ("rcv" if re.search(r"\brcv\b|replacement cost", raw, re.I) else "acv" if re.search(r"\bacv\b|actual cash", raw, re.I)
             else "net_claim" if re.search(r"net claim", raw, re.I) else "line_item_total" if re.search(r"line item", raw, re.I) else None)
    labels = {"rcv": "RCV", "acv": "ACV", "net_claim": "Net claim", "line_item_total": "Line item total"}
    compare = []
    for k, label in labels.items():
        x = g.to_decimal(t[k]["value"])
        if x is not None:
            compare.append({"basis": k, "label": label, "value": money(x), "difference": money(val - x), "match": abs(val - x) <= EOL_TOLERANCE})
    out = {"value": money(val), "basis": basis, "compare": compare, "refs": f.get("refs") or []}
    hit = next((c for c in compare if c["match"]), None)
    if basis:
        c = next((c for c in compare if c["basis"] == basis), None)
        if c is None:
            return {**out, "status": "unable", "reason": f"The Estimate of Loss is stated on an {labels[basis]} basis, but the estimate prints no {labels[basis]}"}
        return {**out, "status": "match" if c["match"] else "mismatch",
                "reason": f"Estimate of Loss {usd(val)} against the estimate's {c['label']} {usd(Decimal(c['value']))} (same basis)"
                          + ("" if c["match"] else f": difference {usd(Decimal(c['difference']))}")}
    if hit:
        return {**out, "status": "match", "basis": hit["basis"], "reason": f"Estimate of Loss {usd(val)} equals the estimate's {hit['label']}"}
    return {**out, "status": "unable",
            "reason": f"Unable to Verify: the Estimate of Loss {usd(val)} states no basis and equals none of the estimate's totals "
                      f"({', '.join(c['label'] + ' ' + usd(Decimal(c['value'])) for c in compare) or 'none printed'}). It is a different source concept "
                      "from the estimate summary, so no mismatch is raised."}


# ---------------------------------------------------------------- the reviewer's edits (PRD v2.1 §11.9)
def line_corrections(db: Session, claim_id: str) -> dict[str, dict]:
    """{output_id: {field: Correction}}: the latest correction per field; the machine value is never overwritten."""
    from sqlalchemy import select

    from app.models import Correction

    out: dict[str, dict] = {}
    for c in db.scalars(select(Correction).where(Correction.claim_id == claim_id, Correction.entity == CORR_ENTITY).order_by(Correction.id)):
        out.setdefault(c.ai_output_id, {})[c.field] = c
    return out


def excluded_ids(db: Session, claim_id: str) -> set[str]:
    """The output ids of the lines a reviewer set aside: each one's latest `excluded` correction reads "1" (a line put
    back reads "0"). The estimate checks leave them out (build()), as the ten legacy rules do (effective())."""
    return {o for o, fs in line_corrections(db, claim_id).items()
            if (c := fs.get(EXCLUDE_FIELD)) is not None and c.corrected_value == "1"}


def effective(db: Session, claim_id: str, v: dict) -> dict:
    """A copy of a version with the reviewer's corrections applied and excluded lines marked. Each corrected line keeps
    the machine value under `machine` and the corrected cell names under `corrected`."""
    corr = line_corrections(db, claim_id)
    lines = []
    for l in v["lines"]:
        n = dict(l)
        n["machine"], n["corrected"], n["excluded"] = {}, [], False
        for f, c in corr.get(l["output_id"], {}).items():
            if f == EXCLUDE_FIELD:
                n["excluded"] = c.corrected_value == "1"
                continue
            if f not in EDITABLE:
                continue
            n["machine"][f] = l.get(f)
            n["corrected"].append(f)
            n[f] = g.to_decimal(c.corrected_value) if f in NUMERIC else c.corrected_value
        if n["corrected"]:
            if "acv" not in n["corrected"] and n["total"] is not None and n["depreciation"] is not None:
                n["acv"] = n["total"] - n["depreciation"]
            n["arith_ok"] = None
        lines.append(n)
    return {**v, "lines": lines}


# ---------------------------------------------------------------- version changes (PRD v2.1 §11.6)
EVIDENCE_TYPES = {"adjuster_report", "supporting_report", "invoice", "photo", "drying_log", "report"}


def align_versions(la: list[dict], lb: list[dict]) -> tuple[list[dict], list[dict]]:
    """Copies of both versions' lines with `align` keys that pair the same work across versions. Printed row numbers
    shift when lines are added, so lines pair by room and description words (the same kind of work: a removal never
    pairs with an install), best pairs first; the rest stay unpaired (added or removed)."""
    cand = []
    for i, a in enumerate(la):
        for j, b in enumerate(lb):
            wa, wb = words(a.get("description")), words(b.get("description"))
            base = overlap(wa, wb)
            if base < 0.5:
                continue
            xa, xb = action(a.get("description")), action(b.get("description"))
            if xa and xb and xa != xb:
                continue
            ra, rb = g.norm(a.get("room") or ""), g.norm(b.get("room") or "")
            score = base + (0.2 if ra == rb else -0.3 if ra and rb else 0) + (0.05 if a["code"] and a["code"] == b["code"] else 0)
            if score >= 0.6:
                cand.append((score, -abs(i - j), i, j))
    cand.sort(reverse=True)
    ua, ub, pair = set(), set(), {}
    for _, _, i, j in cand:
        if i not in ua and j not in ub:
            ua.add(i), ub.add(j)
            pair[j] = i
    A = [{**a, "align": f"a{i}"} for i, a in enumerate(la)]
    B = []
    for j, b in enumerate(lb):
        B.append({**b, "align": f"a{pair[j]}" if j in pair else f"b{j}"})
    return A, B


def version_diff(db: Session, claim_id: str, a: dict, b: dict) -> dict:
    """Changes only between two estimate versions (PRD v2.1 §11.6): added, removed and modified lines with before and
    after values, the header deltas, the net effect, and a review rationale. Built on `delta`."""
    from sqlalchemy import select

    from app.models import Document

    la, lb = align_versions([l for l in a["lines"] if not l.get("excluded")], [l for l in b["lines"] if not l.get("excluded")])
    d = delta({**a, "lines": la}, {**b, "lines": lb})
    amounts = {"added": D0, "removed": D0, "modified": D0}
    counts = {"added": 0, "removed": 0, "modified": 0}
    for c in d["changes"]:
        k = "modified" if c["kind"] not in ("added", "removed") else c["kind"]
        amounts[k] += Decimal(c["delta"])
        counts[k] += 1
    since = a["document"].uploaded_at
    docs = [x for x in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.uploaded_at > since)) if x.active
            and (x.effective_type in EVIDENCE_TYPES or x.kind == "image") and x.id not in (a["document"].id, b["document"].id)]
    d["net"] = {"added": money(amounts["added"]), "removed": money(amounts["removed"]), "modified": money(amounts["modified"]),
                "net": money(sum(amounts.values(), D0)), "counts": counts}
    up = [c for c in d["changes"] if Decimal(c["delta"]) > 0]
    d["rationale"] = {
        "new_evidence": [{"id": x.id, "name": x.filename, "type": x.effective_type} for x in docs][:12],
        "unsupported": not docs and bool(up),
        "text": (f"No adjuster report, supporting report, invoice or photo was added after {a['label']}, so the {len(up)} increase(s) are not supported by new evidence."
                 if not docs and up else
                 f"{len(docs)} newer document(s) on file since {a['label']}. A reviewer confirms they cover each increase." if docs else
                 "No increases between these versions."),
    }
    for c in d["changes"]:
        c["unsupported"] = bool(d["rationale"]["unsupported"] and Decimal(c["delta"]) > 0)
    d["from_date"] = (a["fields"].get("estimate_date") or {}).get("value")
    d["to_date"] = (b["fields"].get("estimate_date") or {}).get("value")
    d["from_estimate_id"] = (a["fields"].get("estimate_id") or {}).get("value")
    d["to_estimate_id"] = (b["fields"].get("estimate_id") or {}).get("value")
    return d


# ---------------------------------------------------------------- the rule run (called from run())
def header_values(v: dict, db: Session | None = None) -> dict:
    """The summary values rule 8 reads; with a database and SUMMARY_BLOCK on, also what the summary block prints its
    O&P on (`op_base`, op-base-v1)."""
    h = {k: hval(v, k) for k in ("overhead", "profit", "line_item_total", "rcv")}
    h["op"] = hval(v, "overhead_profit")
    h["refs"] = hrefs(v, "overhead", "profit", "overhead_profit")
    summary = estsummary.summary_of(db, v.get("document")) if db is not None else None
    h["op_base"] = estsummary.op_base(summary, v["document"].id) if summary is not None else None
    return h


def review(db: Session, claim: Claim, v: dict) -> dict:
    """Everything the Estimate screen and the export need for one version: effective lines, totals, the legacy rule
    results, the extra controls (R&R vs D&R, depreciation kinds, Estimate of Loss). Deterministic; no model."""
    ev = effective(db, claim.id, v)
    st = loss_state(db, claim)["state"]
    tax = labour_taxability(db, claim, st)
    rules = legacy_rules(ev["lines"], header=header_values(v, db), state=st, tax_rule=tax,
                         doc_ref=[{"document_id": v["document"].id, "page": v["document"].page_from or 1}])
    t = totals(v, ev["lines"])
    pairs = rr_dr_pairs(ev["lines"])
    dep = depreciation_kinds(v, ev["lines"])
    eol = eol_check(db, claim, t)
    return {"version": ev, "totals": t, "rules": rules, "rr_dr": pairs, "depreciation": dep, "eol": eol,
            "state": st, "tax_rule": tax}


def legacy_run(db: Session, claim: Claim, cur: dict, sink) -> None:
    """The legacy ten rules and the extra controls into the check ledger and the findings (PRD v2.1 §11.4, §11.5)."""
    from app.modules.rooms import checks as room_checks

    r = review(db, claim, cur)
    folded = room_checks.folded(db, claim, sink)  # rooms-v1: the carpet lines a room flag raises (ROOMS=on only)
    for rule in r["rules"]:
        hits, gone = rule["hits"], []
        if rule["id"] == "EST.L10" and folded:
            gone = [h for h in hits if finding_id(claim.id, rule["id"], h["key"]) in folded]
            hits = [h for h in hits if h not in gone]
            for h in gone:
                into, title = folded[finding_id(claim.id, rule["id"], h["key"])]
                sink.step_back(finding_id(claim.id, rule["id"], h["key"]), f"Raised room by room instead: {title}",
                               into=into)
        if not hits and gone:
            sink.check("estimate", rule["id"], rule["name"], "na", value=rule["value"], reference=rule["reference"],
                       reason="Raised room by room against the adjuster report: "
                              + "; ".join(folded[finding_id(claim.id, rule["id"], h["key"])][1] for h in gone),
                       data={"config_version": CONFIG_VERSION, "version": cur["label"]})
        elif not hits:
            sink.check("estimate", rule["id"], rule["name"], rule["outcome"], value=rule["value"], reference=rule["reference"],
                       reason=rule["reason"], data={"config_version": CONFIG_VERSION, "version": cur["label"],
                                                    **(rule.get("data") or {})})
        for h in hits:
            sink.add("estimate", rule["id"], h["title"], severity=h["severity"], category="legacy", detail=h["detail"],
                     refs=h["refs"], key=h["key"],
                     data={"submitted": h["value"], "reference": h["reference"], "rule_no": rule["no"], "rule": rule["name"],
                           "line": h["line"], "output_id": h["output_id"], "config_version": CONFIG_VERSION, "version": cur["label"],
                           **h["data"]})
    pairs = r["rr_dr"]
    if not pairs:
        sink.check("estimate", "EST.X01", "Replace and detach-and-reset of the same item", "pass",
                   reason="No item is both replaced and detached and reset in the same room")
    for a, b in pairs:
        sink.add("estimate", "EST.X01", f"Lines {lid(a)} and {lid(b)}: replace and detach and reset of the same item", severity="medium",
                 category="duplicate", key=f"{lkey(a)}+{lkey(b)}", refs=a["refs"] + b["refs"],
                 detail=f"Line {lid(a)} ({a['description']}) replaces the item and line {lid(b)} ({b['description']}) detaches and resets it, "
                        f"in {a.get('room') or 'the same area'}. The two scopes overlap: one of them may not apply. A reviewer decides.",
                 data={"submitted": format((a["total"] or D0) + (b["total"] or D0), "f"), "rule": "R&R vs D&R overlap",
                       "config_version": CONFIG_VERSION, "lines": [lid(a), lid(b)], "output_ids": [a["output_id"], b["output_id"]]})
    for c in r["depreciation"]["checks"]:
        cid = "EST.X02." + ("rec" if c["kind"] == "recoverable" else "nonrec")
        if c["ok"] is False:
            sink.add("estimate", cid, f"{c['label']} does not match the lines", severity="medium", category="reconciliation",
                     key=cur["document"].id, refs=c["refs"], detail=f"Printed {c['printed']}, lines marked this way {c['lines']} (difference {c['difference']}).",
                     data={"submitted": c["printed"], "reference": c["lines"]})
        else:
            sink.check("estimate", cid, c["label"], "pass" if c["ok"] else "unable", value=c["printed"] or c["lines"], reference=c["lines"],
                       reason=c["reason"], refs=c["refs"])
    e = r["eol"]
    out = {"match": "pass", "mismatch": "flag", "unable": "unable", "missing": "missing"}[e["status"]]
    if e["status"] == "mismatch":
        c = next((x for x in e["compare"] if x["basis"] == e["basis"]), None) or {"label": "Total", "value": None, "difference": None}
        trefs = (r["totals"].get(e["basis"]) or {}).get("refs") or [{"document_id": cur["document"].id, "page": cur["document"].page_from or 1}]
        sink.add("estimate", "EST.X03", "Estimate of Loss differs from the estimate total", severity="medium", category="reconciliation",
                 key=cur["document"].id, refs=e["refs"], detail=e["reason"],
                 data={"submitted": e["value"], "reference": None,
                       # disc-v1: the adjuster's figure next to the estimate's total on the same basis (Supporting page)
                       **disc.payload("text_text", "Estimate of Loss",
                                      disc.side("Adjuster report", values=[disc.value("Estimate of Loss", e["value"], True)], refs=e["refs"]),
                                      disc.side("Estimate", cur["document"].filename, values=[disc.value(c["label"], c["value"], True)],
                                                refs=trefs, document_id=cur["document"].id),
                                      e["reason"], [disc.step("Estimate of Loss", e["value"]), disc.step(c["label"], c["value"], "−"),
                                                    disc.step("Difference", c["difference"], "=", result=True)])})
    else:
        sink.check("estimate", "EST.X03", "Estimate of Loss vs estimate total (same basis)", out, value=e["value"], reason=e["reason"], refs=e["refs"])
