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
from app.services import facts, pricing
from app.services.docs import pages_of
from app.services.rules import adjuster as adj
from app.services.rules import semantic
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
    d = {k: g.to_decimal(c.get(k)) for k in ("qty", "unit_price", "total", "dep_pct", "depreciation", "acv")}
    acv = d["acv"] if d["acv"] is not None else (d["total"] - d["depreciation"]
                                                 if d["total"] is not None and d["depreciation"] is not None else None)
    return {"output_id": r["output_id"], "document_id": r["document_id"], "row": r["row"], "refs": r["refs"],
            "code": c.get("code"), "description": c.get("description"), "unit": (c.get("unit") or "").upper() or None,
            "room": c.get("room") or None,
            **{k: d[k] for k in ("qty", "unit_price", "total", "dep_pct", "depreciation")}, "acv": acv,
            "arith_ok": (r.get("arith") or {}).get("ok"), "method": r.get("method", "model"),
            "needs_review": r.get("needs_review"), "review_status": r.get("review_status")}


def line_view(l: dict) -> dict:
    return {**{k: l[k] for k in ("output_id", "document_id", "row", "refs", "code", "description", "unit", "arith_ok",
                                 "method", "needs_review", "review_status")},
            "qty": plain(l["qty"]), "unit_price": money(l["unit_price"]), "total": money(l["total"]),
            "dep_pct": plain(l["dep_pct"]), "depreciation": money(l["depreciation"]), "acv": money(l["acv"])}


def acv_share(l: dict, rcv_amount: Decimal) -> Decimal:
    """ACV part of an RCV amount on this line: the settlement is paid on ACV."""
    pct = l["dep_pct"] if l["dep_pct"] is not None else (
        (l["depreciation"] / l["total"] * 100) if l["depreciation"] is not None and l["total"] else D0)
    return q(rcv_amount * (Decimal(100) - pct) / Decimal(100))


# ---------------------------------------------------------------- versions (EST-01/02, AC-036/039)
def versions(db: Session, claim: Claim) -> list[dict]:
    rows = facts.rows(db, claim.id, "estimate")
    out = []
    for d in facts.docs_of(db, claim.id, "estimate"):
        f = facts.doc_fields(db, d)
        ver = g.to_decimal((f.get("version") or {}).get("value"))
        out.append({"document": d, "fields": f, "version": int(ver) if ver is not None else None,
                    "lines": [to_line(r) for r in rows if r["document_id"] == d.id]})
    out.sort(key=lambda v: (v["version"] if v["version"] is not None else 0, v["document"].uploaded_at))
    for i, v in enumerate(out):
        v["label"] = f"v{v['version']}" if v["version"] is not None else f"Estimate {i + 1}"
    return out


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

    add("rcv", "Line items + overhead & profit = RCV", lt + (op or D0) if lines else None, rcv, hrefs(v, "rcv", "overhead_profit"),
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
    return l["code"] or g.norm(l["description"] or "")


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
        fields = [f for f in ("qty", "unit", "unit_price", "total") if la[f] != lb[f]]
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


# ---------------------------------------------------------------- scope matching (EST-06; B4 tiers)
def component(i: dict) -> str:
    return str(i["values"].get("component") or "")


def _cites(text: str | None, ident: str | None) -> bool:
    """The text names a damage id such as DMG-03. Bare numbers are not ids: "3" would match "3 coats"."""
    n = g.norm(ident or "")
    return bool(re.search(r"[a-z]", n) and re.search(r"\d", n)) and f" {n} " in f" {g.norm(text or '')} "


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
          groups: dict | None = None, basis: str | None = None,
          vectors: semantic.Vectors | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """(flags, benchmarked lines, scope rows) for one estimate version. `where`: the loss's {"state", "loss_date"},
    which decide the public price records that may flag a line (pricing.REGION_POLICY). `groups`: {row: room or
    section} (grouping(); `basis` says which), duplicates are looked for within one. `vectors`: matching by meaning
    for the lines no damage item matches otherwise (scope_vectors())."""
    out, bench, scope = [], [], []
    lines = v["lines"]
    groups = groups or {}

    def flag(category: str, l: dict, title: str, rule: str, source: str, submitted: str, reference: str | None,
             rcv_impact: Decimal, refs: list, extra: dict | None = None):
        out.append({"category": category, "category_label": CATEGORY[category], "code": l["code"], "line": line_view(l),
                    "title": title, "rule": rule, "source": source, "submitted": submitted, "reference": reference,
                    "rcv_impact": money(rcv_impact), "acv_impact": money(acv_share(l, rcv_impact)),
                    "refs": l["refs"] + refs, **(extra or {})})

    # duplicates within the version (EST-05): near-identical work, same kind of action, on the same building parts, in
    # the same room or section when the estimate shows them (a line without one is compared with every line, as before B4)
    for j, b in enumerate(lines):
        gb = groups.get(b["row"])
        for a in lines[:j]:
            ga = groups.get(a["row"])
            if ga is not None and gb is not None and ga != gb:
                continue
            wa, wb = words(a["description"]), words(b["description"])
            if (len(wa & wb) >= 2 and overlap(wa, wb) >= 0.6 and action(a["description"]) == action(b["description"])
                    and not other_parts(a["description"], b["description"])):
                same = SAME.get(basis) if ga is not None and gb is not None else None
                flag("duplicate", b, f"{b['code'] or 'Line'} may repeat {a['code'] or 'an earlier line'}",
                     "Near-duplicate description with the same kind of work" + (f", {same}" if same else ""),
                     f"Line {a['code'] or a['row']} of this estimate",
                     f"{b['description']} · {usd(b['total'])}", f"{a['description']} · {usd(a['total'])}",
                     b["total"] or D0, a["refs"], {"other": line_view(a), "within": basis if same else None})
                break

    # quantities against the adjuster's measured scope (EST-03)
    items = [i for i in inventory if not i.get("pre_existing")]
    for l in lines:
        if l["qty"] is None or not l["unit"] or l["unit_price"] is None:
            continue
        lt = adj.terms(l["description"])
        hits = [(i, m) for i in items if lt & adj.terms(i["values"].get("component"))
                for m in [measured(i["values"].get("measured"))] if m and m[1] == l["unit"]]
        if not hits:
            continue
        meas = sum((m[0] for _, m in hits), D0)
        if l["qty"] > meas * (1 + QTY_TOLERANCE_PCT / 100):
            over = l["qty"] - meas
            ids = ", ".join(str(i["item_id"] or i["values"].get("component")) for i, _ in hits)
            flag("quantity", l, f"{l['code']} quantity is above the adjuster's measured scope",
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
            flag("price", l, f"{l['code']} unit price is above the {'public records' if public else 'reference'}",
                 f"Unit price vs {'the highest applicable public record' if public else 'reference'} "
                 f"(+{PRICE_TOLERANCE_PCT}% tolerance)", pricing.source_text(ref),
                 f"{usd(l['unit_price'])} / {l['unit']}", f"{usd(ref['unit_price'])} / {ref['unit']} ({ref['label']})",
                 (l["unit_price"] - ref["unit_price"]) * l["qty"], [],
                 {"pricing_version": pricing.VERSION, "pricing_basis": ref["basis"]})

    # scope against the adjuster inventory and coverage decisions (EST-06): by the damage id a line cites, its
    # description or its words, and only then by meaning (B4). The lines of one item (its description) share their
    # outcome: one flag on the first line covers the repeats in the other rooms
    comps = [component(i) for i in inventory]
    outside: dict[tuple[str, str], list[tuple[dict, list[dict], list[dict], bool]]] = {}
    for l in lines:
        desc = l["description"] or ""
        row = {"code": l["code"], "description": desc, "total": money(l["total"]), "refs": l["refs"], "items": []}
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
            outside.setdefault((row["status"], g.norm(desc) or f"row {l['row']}"), []).append((l, hits, nc, tried))
    for (status, _), members in outside.items():
        l, hits, nc, tried = members[0]
        more = [m[0] for m in members[1:]]
        k = len(more)
        also, plural = (f" and {k} more line{'s' if k > 1 else ''} of the same item", True) if k else ("", False)
        rcv = sum((m[0]["total"] or D0 for m in members), D0)
        group = {"repeats": [line_view(x) for x in more], "lines": k + 1,
                 "acv_impact": money(sum((acv_share(m[0], m[0]["total"] or D0) for m in members), D0))} if k else {}
        desc = l["description"] or ""
        if status == "no_match":
            flag("out_of_scope", l, f"{l['code']}{also} {'are' if plural else 'is'} not in the adjuster's damage inventory",
                 "Estimate line without a matching damage item (by damage id, description or words"
                 + (", or by meaning)" if tried else ")"), "Adjuster inventory", desc, "No matching damage item",
                 rcv, [], group)
        elif status == "pre_existing_only":
            flag("out_of_scope", l, f"{l['code']}{also} {'match' if plural else 'matches'} only damage noted as pre-existing",
                 "Estimate line linked only to pre-existing damage", "Adjuster inventory",
                 desc, ", ".join(str(i["item_id"]) for i in hits), rcv, [r for i in hits for r in i.get("refs") or []], group)
        else:
            flag("out_of_scope", l, f"{l['code']}{also} {'are' if plural else 'is'} linked to an item decided not covered",
                 "Estimate line vs coverage decision", "Coverage review", desc,
                 ", ".join(f"{i['item_id']}: not covered" for i in nc), rcv, [r for i in nc for r in i.get("refs") or []], group)
    return out, bench, scope


def build(db: Session, claim: Claim, embed: str = "cached") -> dict:
    """The estimate checks. embed="compute" (the rule run) may ask the embedding model for the vectors it lacks; the
    screens use "cached", so they show what the rule run decided and never call a model."""
    from app.api.stages import decisions_for  # local import: the API module imports the rules

    vs = versions(db, claim)
    current = vs[-1] if vs else None
    inventory = adj.build(db, claim)["inventory"] if current else []
    loss = loss_state(db, claim)
    where = {"state": loss["state"], "loss_date": claim.loss_date, "demo_list": pricing.demo_list_for(claim.id)}
    groups, basis = grouping(db, current) if current else ({}, None)
    vec = scope_vectors(db, current["lines"], inventory, embed == "compute") if current else None
    fl, bench, scope = flags(current, inventory, decisions_for(db, claim.id, "coverage"), where, groups=groups,
                             basis=basis, vectors=vec) if current else ([], [], [])
    return {"versions": vs, "current": current, "reconciliation": reconcile(current) if current else [],
            "deltas": [delta(a, b) for a, b in zip(vs, vs[1:])], "flags": fl, "benchmarks": bench, "scope": scope,
            "grouping": {"basis": basis, "groups": len(set(groups.values()))},
            "meaning": vec.info() if vec else {"version": semantic.VERSION, "mode": semantic.mode(), "texts": 0},
            "price_coverage": price_coverage(current, bench, where["demo_list"]) if current else None,
            "loss_state": loss, "rule_version": settings.ruleset}


STATE_FROM = (("fnol", "property_address"), ("adjuster_report", "loss_location"))


def loss_state(db: Session, claim: Claim) -> dict:
    """The loss's state for the region policy (pricing.REGION_POLICY) and where it was read: the claim's property
    address, else the FNOL's property address, else the adjuster report's loss location (effective values, so a
    person's correction wins), with the refs of the words it was read from."""
    st = pricing.state_of(claim.property_address)
    if st:
        return {"state": st, "from": "claim", "refs": []}
    for doc_type, name in STATE_FROM:
        f = facts.fields(db, claim.id, doc_type).get(name)
        st = pricing.state_of(f["value"] if f else None)
        if st:
            return {"state": st, "from": doc_type, "refs": f.get("refs") or []}
    return {"state": None, "from": None, "refs": []}


def price_coverage(v: dict, bench: list[dict], demo_list: bool) -> dict:
    """How many of an estimate version's lines have an applicable public record (counts only, plan step 4): priced
    lines checked against an applicable record, shown with context records only, checked against the demo list (the
    demo claim only), and with no record."""
    n = {k: sum(1 for r in bench if r["basis"] == b) for k, b in
         (("applicable", "public"), ("context", "context"), ("demo", "demo"), ("none", "none"))}
    return {"lines": len(v["lines"]), "priced": len(bench), **n, "demo_list": demo_list, "version": pricing.VERSION}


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
                 key=f"{cur['document'].id}:{f['code']}", amount=Decimal(f["acv_impact"]),
                 detail=f"{f['rule']}. Submitted {f['submitted']}; reference {f['reference'] or '—'} ({f['source']}). "
                        + (f"The same line item is on {len(codes)} lines ({shown}); one decision covers them. " if more else "")
                        + f"Potential impact {f['rcv_impact']} RCV / {f['acv_impact']} ACV. A potential variance for review, "
                        "not a finding of overcharging.",
                 refs=f["refs"] + [r for x in more for r in x["refs"]],
                 data={**{k: f[k] for k in ("code", "rule", "source", "submitted", "reference", "rcv_impact",
                                            "acv_impact", "category_label")},
                       **{k: f[k] for k in ("pricing_version", "pricing_basis") if k in f},
                       **({"lines": len(codes), "codes": codes} if more else {})})
