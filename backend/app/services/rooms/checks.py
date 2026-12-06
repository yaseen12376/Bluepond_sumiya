"""rooms-v1 room checks: rules over the ledger (ledger.py), never a model. Each room and item gets one verdict:
consistent, potential additional scope, count differs, overlapping work, paint vs damage, or cannot tell.

| Check | Flags when all hold |
|---|---|
| D1 `ROOM.scope` | a line replaces carpet, flooring, walls or a ceiling, and every report note on that item in that room says light damage or none |
| D2 `ROOM.count` | the estimate's EA of an item in a room is above the count the report states for that same room |
| D3 `ROOM.overlap` | two lines of one room group overlap (R&R + D&R; a removal and an R&R of the same quantity; a cleaning and a replacement of the same quantity; an attached part detached with its item), or a removal is larger than the room |
| D4 `ROOM.paint` | 3 or more finish coats (or 2 seal and 2 paint) on a surface the report calls lightly damaged, or a paint line larger than the room |
| D5 `ROOM.not_described` | an estimate item in a room the report never describes: a chip on the room card and an "unable" row in the check ledger, never a flag |

Each check also has exceptions that stop it flagging (category 3 water, odour, microbial growth, a colour change, new
drywall and so on): every exception is listed in the flag's data with whether it applied.

"Cannot tell" never becomes a flag. A flag is a review prompt: its amount is the questioned line's money at stake, not
a saving (data.not_savings), and its words never name a cause, coverage or fraud. Line pairs that bills-v2
(EST.duplicate) or EST.X01 already flag, and the dishwasher pair PHO.scope.dishwasher_overlap raises, are left to
them. Photos (step 5) add notes only, until their held-out gate passes."""
from __future__ import annotations

import re
from decimal import Decimal

from app.money import q, usd
from app.services import billing, disc
from app.services.rooms import VERSION as ROOMS_VERSION, adj_side, est_side
from app.services.rooms.ledger import jsonable, same_item
from app.services.rules import estimate as est
from app.services.rules import finding_id

VERSION = "rooms-checks-4"  # 2: no area limit on a "more than the ..." line; drywall naming no surface is walls + ceiling
# 3: a mitigation tear-out and a repair replacement of another quantity are normal (plan D3); drywall replaced (R&R)
# takes its wallpaper off too; "dark walls going to a light colour" is a colour change
# 4: fixture kinds compare singular ("Vanity lights" = "vanity light"); D4 weighs a repeated paint line on the room
# reader's own reading ("no primer" seals nothing)
D0 = Decimal("0")
CATEGORY = "room"  # never a leakage category (api/settlement.py LEAKAGE): a room flag is at stake, not savings
SCOPE, COUNT, OVERLAP, PAINT, NOT_DESCRIBED = ("ROOM.scope", "ROOM.count", "ROOM.overlap", "ROOM.paint",
                                               "ROOM.not_described")
FLAG_CODES = (SCOPE, COUNT, OVERLAP, PAINT)
LABELS = {SCOPE: "Replacement against the adjuster report's words, room by room",
          COUNT: "Item counts against the adjuster report, room by room",
          OVERLAP: "Overlapping work on one item in one room",
          PAINT: "Paint coats and painted area against the room",
          NOT_DESCRIBED: "Estimate items the adjuster report does not describe"}
VERDICT = {SCOPE: "additional_scope", COUNT: "count_differs", OVERLAP: "overlap", PAINT: "paint_vs_damage"}
VERDICT_LABEL = {"additional_scope": "Potential additional scope", "count_differs": "Count differs",
                 "overlap": "Overlapping work", "paint_vs_damage": "Paint vs damage", "consistent": "Consistent",
                 "cannot_tell": "Cannot tell"}
_RANK = {"cannot_tell": 0, "consistent": 1, "additional_scope": 2, "count_differs": 2, "overlap": 2,
         "paint_vs_damage": 2}
AREA_TOLERANCE = Decimal("1.05")  # a quantity over a room's printed size by more than 5% is questioned
# Xactimate words a line whose quantity was set above the surface it names "... more than the ceiling" ("Apply
# anti-microbial agent to more than the walls and ceiling": the walls, the ceiling and the floor, CLM-90010): the
# printed surface is then no limit on the line
BEYOND = re.compile(r"\bmore\s+than\s+the\b", re.I)
WALL_WORD = re.compile(r"\bwalls?\b", re.I)  # "Drywall - walls" (billing reads drywall alone; "drywall" never matches)
WHERE = {"floor": "floor", "walls": "walls", "ceiling": "ceiling", "walls_ceiling": "walls and ceiling"}

FLOOR = frozenset({"carpet", "floor", "wood_floor", "vinyl_floor", "laminate_floor", "floor_tile", "hard_floor"})
FLOOR_AREA = FLOOR | {"carpet_pad", "underlayment"}  # what is laid over the floor's area
WALL = frozenset({"drywall", "wall", "wallpaper", "wainscot"})
CEILING = frozenset({"ceiling", "ceiling_tile"})
SCOPE_ITEMS = FLOOR | WALL | CEILING  # D1: a pad, tack strip or underlayment line never (a pad goes with wetness)
REPLACING = frozenset({"replace", "install"})  # R&R, or new ("Carpet - replace" is Xactimate's install-new)
COUNT_OPS = frozenset({"replace", "install", "reset", "remove", "repair", "clean"})
DAMAGE_GRADES = frozenset({"moderate", "heavy", "damaged"})
EA = frozenset({"EA", "EACH", "UNIT", "UNITS"})
SF = frozenset({"SF", "SQFT", "FT2"})
# an attached part and the item it comes off with: detaching or removing the item takes the part with it
PARTS = {"supply_line": "water_heater", "valve": "water_heater", "p_trap": "sink", "door_hardware": "door"}
NOT_COUNTED = re.compile(r"\b(?:recessed|can|pot)\b(?:\s+light)?", re.I)  # recessed cans: never counted from words
SCOPE_SIGNALS = frozenset({"odour", "microbial", "delamination", "prolonged", "seam", "matching"})
PAINT_SIGNALS = frozenset({"colour_change", "matching", "smoke", "odour", "bleed"})
SIGNAL_WORDS = {"odour": "an odour", "microbial": "microbial growth", "delamination": "delamination or peeling",
                "prolonged": "wetness lasting 48 hours or more", "seam": "seams", "matching": "matching",
                "smoke": "smoke", "bleed": "bleed-through", "colour_change": "a colour change", "pad": "the pad",
                "biocide": "an antimicrobial treatment"}
COLOUR = re.compile(r"\bdark\w*\s+(?:\w+\s+){0,3}?to\s+(?:an?\s+)?light\w*|"
                    r"\blight\w*\s+(?:\w+\s+){0,3}?to\s+(?:an?\s+)?dark\w*|\bcolou?r\s+change|\bnew\s+colou?r|"
                    r"\bdeep(?:er)?\s+(?:base|colou?r|tone)", re.I)
# a water-mitigation tear-out ("Tear out wet drywall", "Flood cut 2'"): the repair that follows replaces the room's
# material on its own line, which is normal unless the same quantity is demolished twice (plan D3)
TEAR_OUT = re.compile(r"\btear[- ]?(?:out|off)\b|\btorn out\b|\bflood[- ]?cut\w*|\bcut (?:out|back)\b|\bmitigat\w*|"
                      r"\bwet\b|\b(?:to|for) (?:allow |aid |promote |help )?(?:the )?(?:\w+ )?dry(?:ing|-?out)?\b", re.I)
CONTINUITY = re.compile(r"\bcorner to corner\b|\bto the (?:nearest )?(?:corner|break)\b|\bcontinuity\b|"
                        r"\b(?:blend|feather)\w*", re.I)
BY_WHY = {"EST.X01": "Replaced and also detached and reset, on two lines: the estimate's replace-and-reset check raises it",
          "EST.duplicate": "Billed on two lines: the estimate's duplicate check raises it",
          "PHO.scope.dishwasher_overlap": "Replaced and also detached and reset, on two lines: the dishwasher prompt "
                                          "raises it"}
REPLACE_WORD = re.compile(r"\breplac\w*|\br\s*&\s*r\b", re.I)
GENERIC_NONE = re.compile(r"(?i)^(?:no (?:visible |apparent |obvious )?damage|undamaged|unaffected|not damaged|no issues?)$")
MINIMAL_WORDS = {"minimal", "minimally", "minor", "slight", "slightly", "faint", "faintly", "superficial", "cosmetic",
                 "hairline", "light", "lightly"}


# ---------------------------------------------------------------- small helpers
def _acv(l: dict) -> Decimal:
    v = l.get("acv") if l.get("acv") is not None else l.get("total")
    return v if isinstance(v, Decimal) else D0


def _unit(l: dict) -> str:
    return re.sub(r"[.\s]", "", str(l.get("unit") or "")).upper()


def _main(l: dict) -> str | None:
    """The item a line is about: the first, most specific item billing reads ("Water heater supply line": the line)."""
    return next((k for k in l["items"] if k not in adj_side.NOT_ITEMS), None)


def _scope_item(l: dict) -> str | None:
    """D1's item: the floor covering, wall or ceiling a line replaces. Ceiling drywall is judged as the ceiling."""
    xs = [k for k in l["items"] if k in SCOPE_ITEMS]
    return next((k for k in xs if k in CEILING), xs[0] if xs else None)


def _raw_bills(ctx: dict, l: dict) -> dict:
    """What bills-v2 (EST.duplicate) reads the line as: its own words, unmasked (est_side masks "light texture")."""
    raw = ctx.setdefault("raw", {})
    if l["i"] not in raw:
        raw[l["i"]] = billing.bills_for(l.get("description"), l.get("code"))
    return raw[l["i"]]


def _name(k: str) -> str:
    return billing.NAME.get(k) or k.replace("_", " ")


def _bare(k: str) -> str:
    n = _name(k)
    return n[4:] if n.startswith("the ") else n


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _num(x) -> str:
    if isinstance(x, Decimal):
        return est.plain(x) or str(x)
    return str(x)


def _qty(l: dict) -> str:
    return f"{_num(l['qty'])} {l.get('unit') or ''}".strip() if l.get("qty") is not None else "no quantity"


def _lname(l: dict) -> str:
    return f"line {l['code']}" if l.get("code") else f"row {l['row']}"


def _lnames(ls: list[dict]) -> str:
    names = [_lname(l) for l in ls]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _sref(s: dict) -> dict:
    return {"document_id": s.get("document_id"), "page": s.get("page"), "lines": s.get("lines") or [],
            "bbox": s.get("bbox")}


def _where(s: dict, labels: dict) -> str:
    lab = labels.get(s.get("document_id")) or "The adjuster report"
    return f"{lab} (page {s['page']})" if s.get("page") else lab


def _line_view(l: dict) -> dict:
    return {"i": l["i"], "key": l["key"], "output_id": l["output_id"], "code": l.get("code"), "row": l.get("row"),
            "description": l.get("description"), "qty": l.get("qty"), "unit": l.get("unit"), "acv": _acv(l),
            "op": l.get("op"), "coats": l.get("coats"), "group": l.get("group"), "refs": l.get("refs") or []}


def _stmt_view(s: dict) -> dict:
    return {"i": s["i"], "kind": s["kind"], "text": s["text"], "room": s["room"].label if s.get("room") else None,
            "document_id": s.get("document_id"), "page": s.get("page"), "lines": s.get("lines") or [],
            "bbox": s.get("bbox"), "figure_id": s.get("figure_id"), "photo": s.get("photo")}


def _notes(stmts: list[dict], item: str, exact: bool = False) -> list[tuple[dict, dict]]:
    return [(s, n) for s in stmts for n in s["notes"] if (n["item"] == item if exact else same_item(item, n["item"]))]


def _negated_only(n: dict) -> bool:
    """A "no damage" note whose clause names no damage outside its negation: "Carpet not wet", not "Carpet not wet
    but stained"."""
    rest = adj_side.NEGATED.sub(" ", n.get("quote") or "")
    return not any(rx.search(rest) for rx, _ in adj_side.DAMAGE)


def _condition(notes: list[tuple[dict, dict]]) -> str:
    """What the report's notes on one item say together: "damaged" when any says moderate, heavy or plain damage;
    "light" when every graded note is light or no damage, and one is light; "none" when they all say no damage; else
    "cannot_tell". A "no damage" clause that also names damage ("not wet but stained") counts as neither."""
    grades = set()
    for _, n in notes:
        grades.add("mentioned" if n["grade"] == "none" and not _negated_only(n) else n["grade"])
    if grades & DAMAGE_GRADES:
        return "damaged"
    if "light" in grades:
        return "light"
    return "none" if "none" in grades else "cannot_tell"


def _lead(notes: list[tuple[dict, dict]], cond: str) -> tuple[dict, dict]:
    """The note to quote: the first light one (or no-damage one, when that is what they say)."""
    return next(((s, n) for s, n in notes if n["grade"] == cond), notes[0])


def _light_phrase(n: dict) -> str:
    """"minimal staining", "light staining", "staining (localised)", "repairable damage", "no visible damage",
    'no damage ("not wet")'."""
    if n["grade"] == "none":
        why = (n.get("why") or "").strip()
        return "no visible damage" if not why or GENERIC_NONE.match(why) else f'no damage ("{why}")'
    dmg = next((d for d in n["damage"] if not adj_side.WET.fullmatch(d)), None) or (
        n["damage"][0] if n["damage"] else "damage")
    why = (n.get("why") or "").strip().lower()
    if why in MINIMAL_WORDS:
        return f"{'light' if why in ('light', 'lightly') else why} {dmg}"
    if why == "repairable":
        return f"repairable {dmg}"
    if why == "can be cleaned":
        return f"{dmg} that can be cleaned"
    if why == "under 10%":
        return f"{dmg} on under 10% of it"
    return f"{dmg} ({why})" if why else f"light {dmg}"


def _cell(r: dict, item: str, verdict: str, why: str, code: str, *, lines=(), statements=(), key: str | None = None,
          label: str | None = None, by: str | None = None) -> None:
    """One check's verdict on one item of one room. `key`: the room flag it raised; `by`: the existing rule that raises
    it instead (EST.X01, EST.duplicate, PHO.scope.dishwasher_overlap), so the room card shows it with no second flag."""
    c = r["cells"].setdefault(item, {"item": item, "name": label or _bare(item), "verdict": "cannot_tell",
                                     "why": None, "checks": [], "lines": [], "statements": []})
    c["checks"].append({"code": code, "verdict": verdict, "why": why, "key": key, "by": by})
    if c["why"] is None or _RANK[verdict] > _RANK[c["verdict"]]:
        c["verdict"], c["why"] = verdict, why
    for i in lines:
        if i not in c["lines"]:
            c["lines"].append(i)
    for i in statements:
        if i not in c["statements"]:
            c["statements"].append(i)


def _exceptions() -> tuple[list[dict], list[str], callable]:
    checked: list[dict] = []
    held: list[str] = []

    def exc(name: str, applies: bool, why: str) -> None:
        checked.append({"exception": name, "applies": bool(applies), "why": why})
        if applies:
            held.append(why)
    return checked, held, exc


def _signals_of_lines(ls: list[dict]) -> set[str]:
    out: set[str] = set()
    for l in ls:
        out |= set(adj_side.signals_of(l.get("description") or ""))
    return out


def _size(sizes: dict, surface: str) -> Decimal | None:
    if surface == "walls_ceiling":
        if sizes.get("walls_ceiling"):
            return sizes["walls_ceiling"]
        return sizes["walls"] + sizes["ceiling"] if sizes.get("walls") and sizes.get("ceiling") else None
    return sizes.get(surface) or None


def _beyond(l: dict) -> bool:
    """The line says it covers more than the surface it names (BEYOND): no printed size limits it."""
    return bool(BEYOND.search(l.get("description") or ""))


def _area_of(l: dict) -> str | None:
    """The room surface a removal line's quantity is laid over. Drywall that names neither the walls nor the ceiling
    may be either ("Tear out wet drywall" of 167.53 SF was a bedroom's ceiling, its walls cut by the foot on another
    line, CLM-90010): it is weighed against the walls and ceiling together."""
    items = set(l["items"])
    if items & CEILING:
        return "ceiling"
    if items & FLOOR_AREA:
        return "floor"
    if items & WALL:
        named = items & (WALL - {"drywall"}) or WALL_WORD.search(l.get("description") or "")
        return "walls" if named else "walls_ceiling"
    return None


def _paint_surface(l: dict) -> str | None:
    s = set(l.get("surfaces") or ())
    if "accent_wall" in s:
        return None
    if {"wall", "ceiling"} <= s:
        return "walls_ceiling"
    return "walls" if "wall" in s else "ceiling" if "ceiling" in s else None


def _seal(l: dict) -> int:
    c = l.get("coats") or {}
    if c.get("seal_coats") is not None:
        return int(c["seal_coats"])
    return 1 if c.get("seal") else 0


def _note_surface(n: dict) -> str | None:
    return {"wall": "walls", "ceiling": "ceiling"}.get(est_side.SURFACE.get(n["item"]) or "")


# ---------------------------------------------------------------- one room
def _ctx(ledger: dict, room: dict) -> dict:
    cov = {p["report"]: p["coverage"] for p in room["matched"]}
    stmts = [ledger["statements"][i] for i in room["statements"]]
    words = [s for s in stmts if s.get("room") is not None and cov.get(s["room"].id) in ("full", "estimate_part")]
    counts = [s for s in stmts if s.get("room") is not None and cov.get(s["room"].id) == "full"]
    sig: set[str] = set()
    for s in words:
        sig |= set(s.get("signals") or [])
    return {"room": room, "id": room["id"], "label": room["name"].label, "lines": [ledger["lines"][i] for i in room["lines"]],
            "words": words, "counts": counts, "signals": sig, "sizes": room.get("sizes") or {},
            "subrooms": bool(room.get("subrooms")), "coverage": sorted(set(cov.values())), "cells": {}, "flags": [],
            "notes": []}


def _finding(r: dict, ctx: dict, code: str, key: str, title: str, detail: str, *, severity: str, amount: Decimal,
             lines: list[dict], notes: list[tuple[dict, dict]] = (), values: dict | None = None,
             checked: list | None = None, supersedes: list | None = None, compare: dict | None = None,
             item: str | None = None, check: str | None = None) -> dict:
    """`check`: the plain "what to check" advice on its own (the Rooms tab shows it under the two sides; the detail
    repeats it with the line and the quote). A text model may later phrase it per room (MODEL_BRIEF); this template
    stands until that line passes its checks."""
    stmts = list(dict((s["i"], s) for s, _ in notes).values())
    refs = [x for l in lines for x in (l.get("refs") or [])] + [_sref(s) for s in stmts[:3]]
    data = {"version": VERSION, "rooms_version": ROOMS_VERSION, "verdict": VERDICT[code],
            "verdict_label": VERDICT_LABEL[VERDICT[code]], "room": r["room"]["name"], "room_id": r["id"], "item": item,
            "lines": [_line_view(l) for l in lines],
            "statements": [_stmt_view(s) for s in stmts],
            "values": values or {}, "exceptions_checked": checked or [], "supersedes": supersedes or [],
            "water": {"category": ctx["water"].get("category")}, "not_savings": True,
            "amount_label": "at stake, not savings", "check": " ".join((check or "").split()) or None, **(compare or {})}
    f = {"code": code, "key": key, "title": title, "detail": detail, "severity": severity, "category": CATEGORY,
         "amount": q(amount) if amount is not None else None, "refs": refs, "data": jsonable(data),
         "room": r["id"], "item": item}
    r["flags"].append(key)
    ctx["findings"].append(f)
    return f


def _estimate_side(lines: list[dict], note: str | None = None) -> dict:
    l0 = lines[0]
    vals = [disc.value("Quantity", " + ".join(_qty(l) for l in lines)),
            disc.value("ACV", q(sum((_acv(l) for l in lines), D0)), money=True)]
    text = l0.get("description") if len(lines) == 1 else "; ".join(str(l.get("description") or "") for l in lines)
    return disc.side("Estimate", _cap(_lnames(lines)), text=text, refs=[x for l in lines for x in l.get("refs") or []],
                     values=vals, note=note)


def _report_side(s: dict, n: dict | None, labels: dict, note: str | None = None) -> dict:
    lab = labels.get(s.get("document_id")) or "Adjuster report"
    return disc.side("Adjuster report" if lab == "The adjuster report" else lab,
                     f"Page {s['page']}" if s.get("page") else None,
                     text=(n or {}).get("quote") or s["text"], refs=[_sref(s)], note=note)


# D1 ------------------------------------------------------------------------------------------------------------------
def _scope(r: dict, ctx: dict) -> None:
    cat = ctx["water"].get("category")
    by_item: dict[str, list[dict]] = {}
    for l in r["lines"]:
        if l["op"] in REPLACING:
            k = _scope_item(l)
            if k is not None:
                by_item.setdefault(k, []).append(l)
    for k, ls in by_item.items():
        notes = _notes(r["words"], k)
        cond = _condition(notes)
        base = {"lines": [l["i"] for l in ls], "statements": sorted({s["i"] for s, _ in notes})}
        if cond != "cannot_tell":
            ctx["evaluated"][SCOPE] += len(ls)
        if cond == "damaged":
            _cell(r, k, "consistent", "The adjuster report describes damage beyond light", SCOPE, **base)
            ctx["covered"]["scope"].update(l["output_id"] for l in ls)
            continue
        if cond == "cannot_tell":
            why = ("The adjuster report names it without saying how damaged it is" if notes else
                   "The adjuster report does not describe it in this room")
            _cell(r, k, "cannot_tell", why, SCOPE, **base)
            continue
        ctx["covered"]["scope"].update(l["output_id"] for l in ls)
        checked, held, exc = _exceptions()
        exc("category_3", cat == 3, "Category 3 water is stated in the claim documents")
        # the pad, or an antimicrobial treatment ("Apply anti-microbial agent": billing's "treat" work), in the room
        pad = bool(r["signals"] & {"pad", "biocide"}) or any(
            "carpet_pad" in x["items"] or "treat" in (x.get("bills") or {}).get("work", ())
            or "biocide" in adj_side.signals_of(x.get("description") or "") for x in r["lines"])
        exc("category_2_pad_biocide", cat == 2 and pad, "Category 2 water, with the pad or an antimicrobial treatment noted")
        sig = sorted((r["signals"] | _signals_of_lines(ls)) & SCOPE_SIGNALS)
        exc("signals", bool(sig), "The documents mention " + ", ".join(SIGNAL_WORDS[x] for x in sig) if sig else
            "No odour, microbial growth, delamination, long wetness, seam or matching wording")
        wet = any(n.get("wet") for _, n in notes)
        exc("wet", wet and cat != 1, "The adjuster report says it is wet, and no Category 1 water is stated")
        exc("report_replaces", any(n.get("action") == "replace" for _, n in notes),
            "The adjuster report itself calls for replacement")
        groups = {l["group"] for l in ls}
        cleans = [x for x in r["lines"] if x["op"] == "clean" and k in x["items"] and x["group"] in groups]
        exc("separate_clean", any(_unit(x) != _unit(ls[0]) or x["qty"] != ls[0]["qty"] for x in cleans),
            "The estimate also cleans part of it, over a different area")
        if held:
            _cell(r, k, "consistent", held[0], SCOPE, **base)
            continue
        s0, n0 = _lead(notes, cond)
        light = _light_phrase(n0)
        fam = "floor" if k in FLOOR else "walls" if k in WALL else "ceiling"
        advice = {"floor": "Light staining on a floor covering usually calls for cleaning and deodorising, not replacement.",
                  "walls": "Light staining on walls usually calls for a stain-blocking primer and paint, not new drywall.",
                  "ceiling": "Light staining on a ceiling usually calls for a stain-blocking primer and paint, not "
                             "replacement."}[fam] if cond == "light" else "The adjuster report describes no visible damage to it."
        cat_words = {None: "No water category is stated in the claim documents; Category 2 or 3 water can justify "
                           "replacement.",
                     1: "The documents state Category 1 (clean) water.",
                     2: "The documents state Category 2 water, with no note on the pad or an antimicrobial treatment."
                     }.get(cat, "")
        # Xactimate's "Carpet - replace" bills the new carpet only (its tear-out is a line of its own): still a replacement
        replaces = ls[0]["op"] == "replace" or bool(REPLACE_WORD.search(ls[0].get("description") or ""))
        verb, what = ("replaces", _name(k)) if replaces else ("installs", f"new {_bare(k)}")
        acv = sum((_acv(l) for l in ls), D0)
        sup = [finding_id(ctx["claim_id"], "EST.L10", l["key"]) for l in ls
               if est.CARPET_RE.search(l.get("description") or "") and est.REPLACE_RE.search(l.get("description") or "")
               and not est.NOT_CARPET_REPLACE.search((l.get("description") or "").split(",")[0])]
        title = (f"{r['label']}: {_bare(k)} {'replaced' if replaces else 'installed new'}; the adjuster report "
                 f"describes {light}")
        detail = (f"The estimate {verb} {what} in {r['label']} ({_lnames(ls)}: {ls[0].get('description')}; "
                  f"{' + '.join(_qty(l) for l in ls)}; {usd(acv)} ACV). {_where(s0, ctx['labels'])} says "
                  f"\"{n0.get('quote') or s0['text']}\". {advice} Check whether the replacement is supported by the photos "
                  f"and the rest of the file. {cat_words} The ACV is what these lines put at stake, not a saving: the "
                  "lighter work still costs something.").replace("  ", " ").strip()
        _finding(r, ctx, SCOPE, f"{r['id']}|{k}|{ls[0]['key']}", title, detail, severity="medium", amount=acv, lines=ls,
                 notes=notes, item=k, checked=checked, supersedes=sup,
                 check=f"{advice} Check whether the replacement is supported by the photos and the rest of the file. "
                       f"{cat_words}",
                 values={"work": ls[0]["op"], "report_says": light, "report_grade": cond, "water_category": cat},
                 compare=disc.payload("text_text", f"{_cap(_bare(k))} in {r['label']}",
                                      _estimate_side(ls, f"{_cap(verb)} {what}"),
                                      _report_side(s0, n0, ctx["labels"], f"Says {light}"),
                                      f"The estimate {verb} {what}; the adjuster report describes {light}"))
        _cell(r, k, "additional_scope", f"Replaced, while the adjuster report describes {light}", SCOPE,
              key=f"{r['id']}|{k}|{ls[0]['key']}", **base)


# D2 ------------------------------------------------------------------------------------------------------------------
def _kind(l: dict) -> str | None:
    m = adj_side.FIXTURE_KIND.search(l.get("description") or "")
    return adj_side.kind_name(m) if m else None


def _count(r: dict, ctx: dict) -> None:
    items = sorted({k for l in r["lines"] if (k := _main(l)) in adj_side.COUNTABLE})
    for k in items:
        ls = [l for l in r["lines"] if _main(l) == k and _unit(l) in EA and l.get("qty") is not None
              and l["op"] in COUNT_OPS]
        if not ls:
            continue
        base = {"lines": [l["i"] for l in ls]}
        if k == "light" and any(NOT_COUNTED.search(l.get("description") or "") for l in ls):
            _cell(r, k, "cannot_tell", "Recessed or can lights are not counted from the report's words", COUNT, **base)
            continue
        notes = _notes(r["counts"], k, exact=True)
        base["statements"] = sorted({s["i"] for s, _ in notes})
        if not notes:
            why = ("The adjuster report describes this room only together with other rooms" if r["words"] and not r["counts"]
                   else "The adjuster report does not describe it in this room")
            _cell(r, k, "cannot_tell", why, COUNT, **base)
            continue
        if any(n.get("removed") for _, n in notes):
            _cell(r, k, "cannot_tell", "The adjuster report says it was already removed", COUNT, **base)
            continue
        if k == "light" and any((n.get("fixture_kind") or "") in ("recessed", "can", "pot") for _, n in notes):
            _cell(r, k, "cannot_tell", "Recessed or can lights are not counted from the report's words", COUNT, **base)
            continue
        counted = [(s, n) for s, n in notes if n.get("count") is not None]
        if not counted:
            _cell(r, k, "cannot_tell", "The adjuster report does not say how many", COUNT, **base)
            continue
        if k == "light":
            ek = {_kind(l) for l in ls}
            rk = {n.get("fixture_kind") for _, n in counted}
            if (ek | rk) != {None} and ek != rk:
                _cell(r, k, "cannot_tell", "The estimate and the adjuster report name different fixture types", COUNT,
                      **base)
                continue
        ctx["evaluated"][COUNT] += len(ls)
        fams: dict[str, list[dict]] = {}
        for l in sorted(ls, key=lambda x: x["i"]):
            fam = fams.setdefault(l["op"], [])
            # a line bills-v2 reads as a repeat of one already here ("Detach & reset" and "Remove and reset" of one
            # water heater) is its duplicate flag (EST.duplicate), never a second item: the pair is not flagged twice
            if any(billing.compare(x, _raw_bills(ctx, x), l, _raw_bills(ctx, l))["kind"] for x in fam):
                continue
            fam.append(l)
        # one item R&R'd and D&R'd is one item: the count is the largest family's, not the sum (plan D2)
        fl = max(fams.values(), key=lambda xs: (sum((x["qty"] for x in xs), D0), -min(x["i"] for x in xs)))
        n_est = sum((x["qty"] for x in fl), D0)
        s0, n0 = max(counted, key=lambda sn: sn[1]["count"])
        n_rep = n0["count"]
        ctx["covered"]["count"].update(l["output_id"] for l in ls)
        if n_est <= n_rep:
            _cell(r, k, "consistent", f"The adjuster report states {n_rep}", COUNT, **base)
            continue
        acv = sum((_acv(l) for l in fl), D0)
        extra = n_est - n_rep
        amount = acv * extra / n_est if n_est else D0
        noun = _bare(k)
        title = f"{r['label']}: the estimate lists {_num(n_est)} EA of {noun}; the adjuster report states {n_rep}"
        detail = (f"The estimate lists {_num(n_est)} EA of {noun} in {r['label']} ({_lnames(fl)}: "
                  f"{fl[0].get('description')}). {_where(s0, ctx['labels'])} states {n_rep} (\"{n0.get('quote') or s0['text']}\"). "
                  "The report may describe only the damaged ones, or only part of the room. Verify the count on site. "
                  f"The amount is the share of these lines' ACV ({usd(acv)}) for the {_num(extra)} not described: at stake, "
                  "not a saving.")
        key = f"{r['id']}|{k}|{fl[0]['key']}"
        _finding(r, ctx, COUNT, key, title, detail, severity="medium", amount=amount, lines=fl, notes=counted, item=k,
                 check="The report may describe only the damaged ones, or only part of the room. Verify the count on "
                       "site.",
                 values={"estimate_count": n_est, "report_count": n_rep, "work": fl[0]["op"]},
                 compare=disc.payload("text_text", f"{_cap(noun)} in {r['label']}",
                                      # the quantity row already says it for one line; several lines get their total
                                      _estimate_side(fl, f"{_num(n_est)} EA in all" if len(fl) > 1 else None),
                                      _report_side(s0, n0, ctx["labels"], f"States {n_rep}"),
                                      f"The estimate lists {_num(n_est)}; the adjuster report states {n_rep}"))
        _cell(r, k, "count_differs", f"Estimate {_num(n_est)} EA, adjuster report {n_rep}", COUNT, key=key, **base)


# D3 ------------------------------------------------------------------------------------------------------------------
OVERLAP_CHECK = {  # the "what to check" advice of each D3 kind (data.check)
    "rr_dr": "Decide which line applies: replacing an item already includes taking the old one out and setting the "
             "new one, so a detach and reset of the same item is usually billed once.",
    "removed_twice": "Decide which line applies: the same item should be removed once.",
    "clean_replace": "Decide which line applies: an item that is replaced is not usually cleaned as well.",
    "attached_part": "Check whether the part needs a line of its own: resetting or removing the item it is attached to "
                     "usually covers it.",
    "removal_area": "Check the removed area against the room's size: another room may be included in the line.",
    "drywall_wallpaper": "Check the removed area against the room's walls: removing the drywall takes its wallpaper "
                         "with it.",
}


def _removes(ls: list[dict]) -> str:
    return "removes" if len(ls) == 1 else "remove"


def _overlap(r: dict, ctx: dict) -> None:
    groups: dict[str, list[dict]] = {}
    for l in r["lines"]:
        groups.setdefault(l["group"], []).append(l)
    sizes = r["sizes"] if not r["subrooms"] else {}

    def flag(kind: str, k: str, ls: list[dict], title: str, detail: str, amount: Decimal, severity: str = "medium",
             values: dict | None = None, check: str | None = None) -> None:
        key = f"{r['id']}|{k}|{'+'.join(l['key'] for l in ls)}"
        _finding(r, ctx, OVERLAP, key, title, detail + " A reviewer decides which line applies; the amount is at stake, "
                 "not a saving.", severity=severity, amount=amount, lines=ls, item=k,
                 values={"kind": kind, **(values or {})}, check=check or OVERLAP_CHECK.get(kind))
        _cell(r, k, "overlap", title.split(": ", 1)[-1], OVERLAP, key=key, lines=[l["i"] for l in ls])

    for g, ls in groups.items():
        ls = sorted(ls, key=lambda x: x["i"])
        if len(ls) >= 2:
            ctx["evaluated"][OVERLAP] += len(ls)
        for ia, a in enumerate(ls):
            for b in ls[ia + 1:]:
                ka, kb = _main(a), _main(b)
                if ka is None or kb is None:
                    continue
                ops = {a["op"], b["op"]}
                # a pair an existing rule raises is shown on the room card, never flagged twice
                m = billing.compare(a, _raw_bills(ctx, a), b, _raw_bills(ctx, b))
                by = ("EST.X01" if frozenset((a["output_id"], b["output_id"])) in ctx["x01"] else
                      "EST.duplicate" if m["kind"] else
                      "PHO.scope.dishwasher_overlap" if ka == kb == "dishwasher" and ops == {"replace", "reset"}
                      and ctx["has_report"] else None)
                if by:
                    k = ka if ka == kb or not m["items"] else m["items"][0]
                    _cell(r, k, "overlap", BY_WHY[by], OVERLAP, lines=[a["i"], b["i"]], by=by)
                    continue
                if ka == kb:
                    k, what = ka, _name(ka)
                    if ops == {"replace", "reset"}:
                        rr, dr = (a, b) if a["op"] == "replace" else (b, a)
                        flag("rr_dr", k, [rr, dr], f"{r['label']}: {_bare(k)} both replaced and detached and reset",
                             f"{_cap(_lname(rr))} ({rr.get('description')}) removes and replaces {what}, and "
                             f"{_lname(dr)} ({dr.get('description')}) detaches and resets it, in {r['label']}. A replaced "
                             "item is not also reset: one of the two may not apply.",
                             min(_acv(rr), _acv(dr)))
                    elif ops == {"remove", "replace"}:
                        rm, rr = (a, b) if a["op"] == "remove" else (b, a)
                        if TEAR_OUT.search(rm.get("description") or "") and not (
                                rm.get("qty") is not None and rm.get("qty") == rr.get("qty") and _unit(rm) == _unit(rr)):
                            r["notes"].append(f"{_cap(_bare(k))}: a mitigation tear-out, then a replacement of "
                                              f"{_qty(rr)} by the repair")
                        elif rm.get("qty") and rr.get("qty") and _unit(rm) == _unit(rr):
                            both = min(rm["qty"], rr["qty"])
                            flag("removed_twice", k, [rm, rr], f"{r['label']}: {_bare(k)} removal on two lines",
                                 f"{_cap(_lname(rm))} ({rm.get('description')}; {_qty(rm)}) removes {what}, and "
                                 f"{_lname(rr)} ({rr.get('description')}; {_qty(rr)}) removes and replaces it, in "
                                 f"{r['label']}: {_num(both)} {rm.get('unit') or ''} may be removed twice. A tear-out "
                                 "followed by new material is normal; a tear-out followed by a remove-and-replace "
                                 "of the same area is not.",
                                 _acv(rm) * both / rm["qty"], values={"overlap_qty": both})
                        else:
                            r["notes"].append(f"{_cap(_bare(k))}: a removal and a remove-and-replace in different "
                                              "units; whether they overlap cannot be told")
                    elif "clean" in ops and ops & REPLACING and len(ops) == 2:
                        cl, rp = (a, b) if a["op"] == "clean" else (b, a)
                        same_q = cl.get("qty") is not None and _unit(cl) == _unit(rp) and cl["qty"] == rp.get("qty")
                        floor = sizes.get("floor") if (k in FLOOR_AREA and _unit(cl) in SF and _unit(rp) in SF
                                                       and not (_beyond(cl) or _beyond(rp))) else None
                        over = bool(floor) and cl.get("qty") is not None and rp.get("qty") is not None and \
                            cl["qty"] + rp["qty"] > floor * AREA_TOLERANCE
                        if same_q or over:
                            why = (f"the same {_qty(cl)}" if same_q else
                                   f"{_qty(cl)} cleaned and {_qty(rp)} replaced, more than the {_num(floor)} SF floor")
                            flag("clean_replace", k, [cl, rp], f"{r['label']}: {_bare(k)} both cleaned and replaced",
                                 f"{_cap(_lname(cl))} ({cl.get('description')}) cleans {what} and {_lname(rp)} "
                                 f"({rp.get('description')}) replaces it, in {r['label']}: {why}. Cleaning material "
                                 "that is then replaced is work that may not apply.",
                                 min(_acv(cl), _acv(rp)))
                        else:
                            r["notes"].append(f"{_cap(_bare(k))}: cleaned and replaced over different areas")
                    elif ops == {"clean", "reset"}:
                        r["notes"].append(f"{_cap(_bare(k))}: cleaned and detached and reset; whether these overlap "
                                          "depends on the item")
                elif PARTS.get(kb) == ka or PARTS.get(ka) == kb:
                    part, parent = (b, a) if PARTS.get(kb) == ka else (a, b)
                    if parent["op"] in ("reset", "remove") and part["op"] in ("reset", "remove"):
                        kp, kq = _main(part), _main(parent)
                        verb = {"reset": "detaches and resets", "remove": "removes"}
                        flag("attached_part", kp, [parent, part],
                             f"{r['label']}: {_bare(kp)} charged as well as the {_bare(kq)} it is attached to",
                             f"{_cap(_lname(parent))} ({parent.get('description')}) {verb[parent['op']]} {_name(kq)}, and "
                             f"{_lname(part)} ({part.get('description')}) {verb[part['op']]} {_name(kp)}, in "
                             f"{r['label']}. {_cap(_name(kq))} usually comes off with {_name(kp)}: the part may be "
                             "included in the item's line.",
                             _acv(part), severity="low")
        # removal larger than the room (a room whose closets are printed as subrooms has no complete size)
        if not sizes:
            continue
        per: dict[tuple[str, str], list[dict]] = {}
        for l in ls:
            if l["op"] != "remove" or _unit(l) not in SF or not l.get("qty") or _beyond(l):
                continue
            k, surf = _main(l), _area_of(l)
            if k is not None and surf is not None:
                per.setdefault((k, surf), []).append(l)
        for (k, surf), xs in sorted(per.items()):
            size = _size(sizes, surf)
            tot = sum((x["qty"] for x in xs), D0)
            if size and tot > size * AREA_TOLERANCE:
                over, where = tot - size, WHERE[surf]
                flag("removal_area", k, xs, f"{r['label']}: {_bare(k)} removal ({_num(tot)} SF) is more than the room's "
                     f"{where} ({_num(size)} SF)",
                     f"{_cap(_lnames(xs))} {_removes(xs)} {_num(tot)} SF of {_name(k)} in {r['label']}, whose {where} "
                     f"the estimate prints as {_num(size)} SF: {_num(over)} SF more than the room has.",
                     sum((_acv(x) for x in xs), D0) * over / tot, values={"removed": tot, "size": size, "surface": surf},
                     check=f"Check the removed area against the room's {where} ({_num(size)} SF): another room may be "
                           "included in the line.")
        # drywall replaced (R&R) is removed too, and the wallpaper on it comes off with it
        rr_dw: dict[str, list[dict]] = {}
        for l in ls:
            if l["op"] == "replace" and _main(l) == "drywall" and _unit(l) in SF and l.get("qty") and not _beyond(l):
                if (surf := _area_of(l)) in ("walls", "walls_ceiling"):
                    rr_dw.setdefault(surf, []).append(l)
        # drywall that names no surface may be the ceiling's: up to the ceiling's area of it takes no wallpaper off
        dw_any = per.get(("drywall", "walls_ceiling"), []) + rr_dw.get("walls_ceiling", [])
        dw = sorted(per.get(("drywall", "walls"), []) + rr_dw.get("walls", []) + dw_any, key=lambda x: x["i"])
        wp, walls = per.get(("wallpaper", "walls"), []), _size(sizes, "walls")
        if dw and wp and walls:
            ceiling = (sizes.get("ceiling") or D0) if dw_any else D0
            tdw, twp = sum((x["qty"] for x in dw), D0), sum((x["qty"] for x in wp), D0)
            if tdw + twp > (walls + ceiling) * AREA_TOLERANCE and tdw <= (walls + ceiling) * AREA_TOLERANCE \
                    and twp <= walls * AREA_TOLERANCE:
                both = min(twp, tdw + twp - walls - ceiling)
                printed = (f"whose walls the estimate prints as {_num(walls)} SF" if not ceiling else
                           f"whose walls and ceiling the estimate prints as {_num(walls)} SF and {_num(ceiling)} SF (the "
                           "drywall lines name neither, so the ceiling's share is left out)")
                flag("drywall_wallpaper", "wallpaper", dw + wp,
                     f"{r['label']}: drywall and wallpaper removal together are more than the walls",
                     f"{_cap(_lnames(dw))} {_removes(dw)} {_num(tdw)} SF of drywall and {_lnames(wp)} {_removes(wp)} "
                     f"{_num(twp)} SF of wallpaper in {r['label']}, {printed}. Wallpaper on drywall that is removed "
                     f"comes off with it: about {_num(both)} SF may be removed twice.",
                     sum((_acv(x) for x in wp), D0) * both / twp,
                     values={"drywall": tdw, "wallpaper": twp, "walls": walls, "ceiling": ceiling or None})


# D4 ------------------------------------------------------------------------------------------------------------------
def _paint(r: dict, ctx: dict) -> None:
    groups: dict[str, list[dict]] = {}
    for l in r["lines"]:
        groups.setdefault(l["group"], []).append(l)
    texts = [s["text"] for s in r["words"]] + [l.get("description") or "" for l in r["lines"]]
    colour = "colour_change" in r["signals"] or any(COLOUR.search(t) for t in texts)
    continuity = "matching" in r["signals"] or any(CONTINUITY.search(t) for t in texts)
    sig = sorted((r["signals"] | _signals_of_lines(r["lines"])) & {"smoke", "odour", "bleed"})
    for g, ls in groups.items():
        flagged: dict[frozenset, str] = {}  # the lines of a coats flag in this group: one line set is flagged once
        for surf, tag in (("walls", "wall"), ("ceiling", "ceiling")):
            keep: list[dict] = []
            for l in sorted(ls, key=lambda x: x["i"]):
                if not ({"paint", "seal"} & set(l.get("ops") or ())) or tag not in (l.get("surfaces") or ()):
                    continue
                # a repeated line is bills-v2's (EST.duplicate), weighed on the room reader's own reading of each line:
                # "Walls - 3 coats paint, no primer" seals nothing, so it is no repeat of "Seal walls" (bills-v2's
                # own reading takes the primer, and its duplicate flag there is its own)
                if any(billing.compare(x, x["bills"], l, l["bills"])["kind"] for x in keep):
                    continue
                keep.append(l)
            if not keep:
                continue
            known = [l for l in keep if (l.get("coats") or {}).get("finish") is not None]
            finish = sum(l["coats"]["finish"] for l in known)
            seal = sum(_seal(l) for l in keep)
            base = {"lines": [l["i"] for l in keep]}
            if known:
                ctx["evaluated"][PAINT] += len(keep)
            if not (finish >= 3 or (seal >= 2 and finish >= 2)):
                if known:
                    _cell(r, tag, "consistent", f"{finish} finish coat{'s' if finish != 1 else ''}"
                          + (f" and {seal} seal coat{'s' if seal != 1 else ''}" if seal else ""), PAINT,
                          label=surf, **base)
                continue
            # a line that paints the walls and the ceiling together is weighed against what the report says of both:
            # heavy damage on either can explain the coats
            both = any({"wall", "ceiling"} <= set(l.get("surfaces") or ()) for l in keep)
            where = "walls and ceiling" if both else surf
            notes = [(s, n) for s in r["words"] for n in s["notes"]
                     if _note_surface(n) in ({"walls", "ceiling"} if both else {surf})]
            base["statements"] = sorted({s["i"] for s, _ in notes})
            cond = _condition(notes)
            if cond == "cannot_tell":
                _cell(r, tag, "cannot_tell", "The adjuster report does not say how damaged they are" if notes else
                      "The adjuster report does not describe them in this room", PAINT, label=surf, **base)
                continue
            ctx["covered"]["paint"].update(l["output_id"] for l in keep)
            if cond == "damaged":
                _cell(r, tag, "consistent", "The adjuster report describes damage beyond light", PAINT, label=surf, **base)
                continue
            checked, held, exc = _exceptions()
            exc("colour_change", colour, "A colour change is mentioned")
            new = [x for x in r["lines"] if x["op"] in ("replace", "install", "repair")
                   and set(x["items"]) & (WALL | CEILING if both else WALL if surf == "walls" else CEILING)]
            exc("new_surface", bool(new), f"New or repaired {'drywall' if surf == 'walls' else 'ceiling'} in the room "
                f"({_lnames(new)})" if new else "No new or repaired surface in the room")
            exc("matching", continuity, "Matching or paint-to-the-corner wording")
            exc("signals", bool(sig), "The documents mention " + ", ".join(SIGNAL_WORDS[x] for x in sig) if sig else
                "No smoke, odour or bleed-through")
            if held:
                _cell(r, tag, "consistent", held[0], PAINT, label=surf, **base)
                continue
            s0, n0 = _lead(notes, cond)
            light = _light_phrase(n0)
            total = finish + seal
            normal = 3 if seal else 2
            extra = max(total - normal, 1)
            coats = f"{finish} finish coats" + (f" and {seal} seal coat{'s' if seal != 1 else ''}" if seal else "")
            same = flagged.get(frozenset(base["lines"]))
            if same is not None:  # the walls-and-ceiling lines, flagged on the walls already
                _cell(r, tag, "paint_vs_damage", f"{_cap(coats)}, while the adjuster report describes {light}", PAINT,
                      key=same, label=surf, **base)
                continue
            acv = sum((_acv(l) for l in keep), D0)
            amount = acv * extra / total if total else D0
            title = f"{r['label']}: {coats} on the {where}; the adjuster report describes {light}"
            detail = (f"The estimate puts {coats} on the {where} of {r['label']} ({_lnames(keep)}: "
                      f"{keep[0].get('description')}). {_where(s0, ctx['labels'])} says \"{n0.get('quote') or s0['text']}\". "
                      f"A primer and 2 coats is usual for {light}. Check whether the extra coat is needed: a colour change, "
                      "new drywall, smoke or bleed-through would justify it. The amount is the share of these lines' ACV "
                      f"({usd(acv)}) for the coat{'s' if extra != 1 else ''} above the usual: at stake, not a saving.")
            key = f"{r['id']}|{tag}|{keep[0]['key']}"
            flagged[frozenset(base["lines"])] = key
            _finding(r, ctx, PAINT, key, title, detail, severity="medium", amount=amount, lines=keep, notes=notes,
                     item=tag, checked=checked,
                     check=f"A primer and 2 coats is usual for {light}. Check whether the extra coat is needed: a colour "
                           "change, new drywall, smoke or bleed-through would justify it.",
                     values={"finish_coats": finish, "seal_coats": seal, "report_says": light, "surface": where},
                     compare=disc.payload("text_text", f"Paint on the {where} of {r['label']}",
                                          _estimate_side(keep, coats), _report_side(s0, n0, ctx["labels"], f"Says {light}"),
                                          f"{_cap(coats)}; the adjuster report describes {light}"))
            _cell(r, tag, "paint_vs_damage", f"{_cap(coats)}, while the adjuster report describes {light}", PAINT,
                  key=key, label=surf, **base)
        # a paint line larger than the room (closets printed as subrooms leave the size incomplete)
        if r["subrooms"] or not r["sizes"]:
            continue
        for l in ls:
            if "paint" not in (l.get("ops") or ()) or _unit(l) not in SF or not l.get("qty") or _beyond(l):
                continue
            surf = _paint_surface(l)
            size = _size(r["sizes"], surf) if surf else None
            if size:
                ctx["evaluated"][PAINT] += 1
            if size and l["qty"] > size * AREA_TOLERANCE:
                over = l["qty"] - size
                where = {"walls": "walls", "ceiling": "ceiling", "walls_ceiling": "walls and ceiling"}[surf]
                key = f"{r['id']}|{surf}|area|{l['key']}"
                title = f"{r['label']}: painted area ({_num(l['qty'])} SF) is more than the room's {where} ({_num(size)} SF)"
                _finding(r, ctx, PAINT, key, title,
                         f"{_cap(_lname(l))} ({l.get('description')}) paints {_num(l['qty'])} SF in {r['label']}, whose "
                         f"{where} the estimate prints as {_num(size)} SF: {_num(over)} SF more than the room has. The "
                         "amount is that share of the line's ACV: at stake, not a saving.",
                         severity="medium", amount=_acv(l) * over / l["qty"], lines=[l], item=surf,
                         values={"painted": l["qty"], "size": size, "surface": surf},
                         check=f"Check the painted area against the room's {where}: another room, or a closet, may be "
                               "included in the line.")
                _cell(r, "wall" if surf != "ceiling" else "ceiling", "paint_vs_damage",
                      f"Painted area over the room's {where}", PAINT, key=key, label="walls" if surf != "ceiling" else surf,
                      lines=[l["i"]])


# D5 ------------------------------------------------------------------------------------------------------------------
def _described(r: dict, ctx: dict) -> list[str]:
    """The room's items the adjuster report never describes (a chip on the room card, never a flag)."""
    if not ctx["has_report"]:
        return []
    if not r["room"]["matched"]:
        sug = r["room"].get("suggested") or []
        why = ("The adjuster report may describe it as " + ", ".join(sorted({s["report"] for s in sug}))
               + "; a reviewer can pair the rooms") if sug else "The adjuster report does not describe this room"
        out = []
        for row in r["room"]["items"]:
            _cell(r, row["item"], "cannot_tell", why, NOT_DESCRIBED, lines=row["lines"])
            out.append(row["item"])
        return out
    out = []
    for row in r["room"]["items"]:
        if not row["notes"]:
            _cell(r, row["item"], "cannot_tell", "The adjuster report does not describe it in this room", NOT_DESCRIBED,
                  lines=row["lines"])
            out.append(row["item"])
    return out


# ---------------------------------------------------------------- the claim
def x01_pairs(lines: list[dict]) -> set[frozenset]:
    """The line pairs EST.X01 (estimate.rr_dr_pairs) raises, by output id: left to it."""
    rows = [{"description": l.get("description"), "room": l.get("cell"), "excluded": l.get("excluded"),
             "output_id": l.get("output_id")} for l in lines]
    return {frozenset((a["output_id"], b["output_id"])) for a, b in est.rr_dr_pairs(rows)}


def evaluate(ledger: dict, *, claim_id: str, labels: dict | None = None) -> dict:
    """The room checks over one claim's ledger. Pure: no database. {"version", "rooms": [room card], "report_only",
    "findings": [{code, key, title, detail, severity, category, amount, refs, data, room, item}], "checks": [rows for
    the check ledger], "covered": {"scope" | "count" | "paint": line output ids rooms-v1 judged}, "stats"}."""
    ctx = {"claim_id": claim_id, "water": ledger.get("water") or {}, "labels": labels or {},
           "has_report": bool(ledger.get("report_documents") or ledger.get("statements")),
           "x01": x01_pairs(ledger.get("lines") or []), "findings": [],
           "covered": {"scope": set(), "count": set(), "paint": set()},
           "evaluated": {code: 0 for code in FLAG_CODES}}  # estimate lines each check compared (the ledger's pass rows)
    cards, checks = [], []
    for room in ledger.get("rooms") or []:
        r = _ctx(ledger, room)
        _scope(r, ctx)
        _count(r, ctx)
        _overlap(r, ctx)
        _paint(r, ctx)
        undescribed = _described(r, ctx)
        if undescribed:
            checks.append({"check_id": f"{NOT_DESCRIBED}[{r['id']}]", "label": f"{r['label']}: items the adjuster report "
                           "does not describe", "outcome": "unable",
                           "reason": "Not described: " + ", ".join(_bare(k) for k in undescribed),
                           "refs": [x for l in r["lines"][:3] for x in l.get("refs") or []]})
        cells = sorted(r["cells"].values(), key=lambda c: (-_RANK[c["verdict"]], c["name"]))
        cards.append({"id": r["id"], "name": room["name"], "labels": room.get("labels") or [], "sizes": r["sizes"],
                      "subrooms": r["subrooms"], "matched": room["matched"], "suggested": room.get("suggested") or [],
                      "coverage": r["coverage"], "lines": room["lines"], "statements": room["statements"],
                      "cells": cells, "flags": r["flags"], "notes": sorted(set(r["notes"])),
                      "not_described": undescribed,
                      "counts": {v: sum(1 for c in cells if c["verdict"] == v) for v in _RANK}})
    # rooms with flags first (their own, then pairs another rule raises), then the ones with most checked
    cards.sort(key=lambda c: (-len(c["flags"]), -sum(1 for x in c["cells"] if _RANK[x["verdict"]] == 2),
                              -c["counts"]["consistent"], c["id"]))
    if not ctx["has_report"]:
        checks.append({"check_id": NOT_DESCRIBED, "label": LABELS[NOT_DESCRIBED], "outcome": "unable",
                       "reason": "The claim has no adjuster report to compare the estimate's rooms with", "refs": []})
    stats = {"rooms": len(cards), "matched": sum(1 for c in cards if c["matched"]),
             "report_only": len(ledger.get("report_only") or []), "findings": len(ctx["findings"]),
             "by_code": {code: sum(1 for f in ctx["findings"] if f["code"] == code) for code in FLAG_CODES},
             "evaluated": ctx["evaluated"], "cannot_tell": sum(c["counts"]["cannot_tell"] for c in cards),
             "no_room_lines": len(ledger.get("no_room_lines") or []), "has_report": ctx["has_report"]}
    return {"version": VERSION, "rooms": cards, "report_only": ledger.get("report_only") or [],
            "findings": ctx["findings"], "checks": checks, "covered": ctx["covered"], "stats": stats,
            "water": ctx["water"]}


def report_labels(db, ids: list[str]) -> dict[str, str]:
    """How a flag names each adjuster report: "The adjuster report", or "Adjuster report 2" when there are several."""
    if len(ids) == 1:
        return {ids[0]: "The adjuster report"}
    return {d: f"Adjuster report {n}" for n, d in enumerate(ids, 1)}


def for_claim(db, claim, sink=None) -> dict:
    """The ledger and the checks of one claim, worked out once per rules run (kept on the run's FindingSink, so the
    adjuster rules' step-back and the rooms rule module share one result)."""
    cache = sink.__dict__.setdefault("_rooms", {}) if sink is not None else {}
    if claim.id not in cache:
        from app.services.rooms import ledger as lg

        led = lg.build(db, claim)
        res = evaluate(led, claim_id=claim.id, labels=report_labels(db, led.get("report_documents") or []))
        res["ledger"] = led
        from app.services.rooms import live  # the go-live layer (5 Dec 2026): notes-only codes and photo check A

        live.apply(db, claim, res)
        cache[claim.id] = res
    return cache[claim.id]


def folded(db, claim, sink=None) -> dict[str, tuple[str, str]]:
    """{EST.L10 finding id: (the ROOM.scope finding id, its title)}: the carpet prompts a room flag names in
    `supersedes`. They step back for those lines while the flag stands (the user's choice, 2 Dec 2026: one row in the
    review list). Empty while ROOMS is off."""
    from app.config import settings

    if not getattr(settings, "rooms", False) or claim is None:
        return {}
    out: dict[str, tuple[str, str]] = {}
    for f in for_claim(db, claim, sink)["findings"]:
        for s in f["data"].get("supersedes") or []:
            out.setdefault(s, (finding_id(claim.id, f["code"], f["key"]), f["title"]))
    return out


def covered(db, claim, sink=None) -> dict[str, set]:
    """The estimate lines rooms-v1 judged, by check ("scope", "count", "paint"): the photo prompts that ask the same
    question of any photo in any room (PHO.scope.carpet, PHO.count.water_heater, PHO.scope.paint) step back for these
    lines. Empty while ROOMS is off."""
    from app.config import settings

    if not getattr(settings, "rooms", False) or claim is None:
        return {"scope": set(), "count": set(), "paint": set()}
    return for_claim(db, claim, sink)["covered"]
