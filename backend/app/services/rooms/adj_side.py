"""rooms-v1, the adjuster report read on its own: each statement it makes about a room (its damage-inventory rows, the
rows of its printed tables, the sentences that name one room, its photo captions), the items each names, the
condition each describes, the counts each states; and the water category the claim's documents give. Nothing here
reads the estimate or asks a model.

A statement's room is the one it names itself: a table row's room cell, a damage row's location, the one room a
sentence or caption names. A sentence that names two rooms, or none, is no room's statement, and nothing carries over
from the sentence before (descriptions.collect carries context: "No prior leak history ..." became the reception's on
CLM-78500, and a merged photo-log line the corridor's).

Condition grades, per item: "none" (the words say it is not damaged), "light" (minimal, minor, slight, light staining;
a small or localised area; repairable, can be cleaned or dried in place), "moderate", "heavy" (saturated, submerged,
fallen, swollen, delaminated, mould, odour ...; heavy words always win over light ones), "damaged" (damage words with
no grade: "wet", "stained") and "mentioned" (no damage words)."""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document
from app.services import billing, facts
from app.services import descriptions as dsc
from app.services import evidence as ev
from app.services.docs import pages_of
from app.services.rooms import align
from app.services.rooms.est_side import PAD_AND_VANITY
from app.vision import photo_claims as pc

VERSION = "rooms-adj-4"  # 2: a size before an item ("50 gallon") is no count
# 3: abbreviations ("lt staining", "mod. staining", "1 ea."); "small stain"; "free of stains"; a negated severity
# ("nothing major") grades nothing; a large stain or patch is moderate, and a stain "patch" is no repair; a backing
# coming apart is delamination; counts after the item ("Light fixtures: 2", "Toilet - qty 1", "Count of toilets: one")
# 4: a fixture kind in the plural ("Vanity lights: 1"); a vanity light is no vanity cabinet; the pad under a carpet
# is its pad (est_side.PAD_AND_VANITY); a stated damage size up to 2 ft x 2 ft is small (SIZED)
GRADES = ("none", "light", "moderate", "heavy", "damaged", "mentioned")
RANK = {"heavy": 5, "moderate": 4, "light": 3, "damaged": 2, "none": 1, "mentioned": 0}
_I = re.I

_NOUN = (r"stain\w*|soil\w*|damage\w*|discolou?r\w*|water|moisture|mark\w*|spot\w*|wetting|wet|smoke|soot|wear|dust|"
         r"residue|odou?r|crack\w*|peel\w*|bubbl\w*|blister\w*|sagging|warping|swelling|rings?|tide ?marks?|watermarks?")
HEAVY = re.compile(r"\b(?:saturat\w*|soak(?:ed|ing)?|submerged|sodden|delaminat\w*|mou?ld\w*|mildew\w*|microbial|"
                   r"fung(?:us|al|i)\b|odou?rs?|smell\w*|musty|collaps\w*|sagg\w*|fallen|caved|buckl\w*|warp(?:ed|ing)|"
                   r"swell\w*|swollen|disintegrat\w*|rot(?:ted|ten|ting)?|standing water|pooled water|flooded|ruined|"
                   r"destroyed|beyond repair|total loss|black water|sewage|contaminat\w*|category 3|cat\.? ?3)\b", _I)
MINIMAL = re.compile(r"\b(?:(?:minimal(?:ly)?|minor|slight(?:ly)?|faint(?:ly)?|superficial|cosmetic|barely (?:visible|"
                     rf"noticeable)|hairline|light(?:ly)?(?=\s+(?:{_NOUN})\b))\b|lt\.?(?=\s+(?:{_NOUN})\b))", _I)
SMALL = re.compile(r"\b(?:small (?:area|spot|patch|section|portion|amount)s?|a (?:few|couple of) spots|isolated|"
                   r"locali[sz]ed|spot(?:s|ty)?(?! repair)|in (?:one|a single) (?:spot|corner|area)|limited to|"
                   rf"small\s+(?:\w+\s+){{0,2}}?(?:{_NOUN}))\b", _I)
# a stated size of the damage up to 2 ft x 2 ft (4 SF) is one small stain, light by the rubric ("approx. 2 ft x 2 ft",
# "about 1 sq ft", "12 in. x 18 in."); a larger size grades nothing on its own (a room's size is no damage size)
_FT, _IN = r"(?:ft\b\.?|feet\b|foot\b|')", r"(?:in\b\.?|inch(?:es)?\b|\")"
SIZED = re.compile(rf"(?<![\d.])(\d+(?:\.\d+)?)\s*(?:({_FT})|({_IN}))?\s*(?:x|×|by)\s*(\d+(?:\.\d+)?)\s*(?:({_FT})|({_IN}))"
                   r"|(?<![\d.])(\d+(?:\.\d+)?)\s*(?:sq\.?\s*(?:ft\b\.?|feet\b)|square\s+(?:feet|foot)\b|sf\b)", _I)
SMALL_SF = 4.0


def _sized_small(c: str) -> re.Match | None:
    for m in SIZED.finditer(c):
        if m.group(7):
            area = float(m.group(7))
        else:
            inch_b = bool(m.group(6))
            inch_a = bool(m.group(3)) or (not m.group(2) and inch_b)  # "12 x 18 in.": the unit written once
            area = float(m.group(1)) / (12 if inch_a else 1) * float(m.group(4)) / (12 if inch_b else 1)
        if 0 < area <= SMALL_SF:
            return m
    return None


NEGATED =re.compile(r"\b(?:no (?:visible |apparent |obvious |signs? of )?(?:damage|staining|stains?|water|moisture|"
                     r"wetness|leaks?|marks?|discolou?ration)|not (?:affected|damaged|wet|impacted|stained)|unaffected|"
                     r"undamaged|unstained|no issues?|free (?:of|from) (?:any |all )?(?:visible )?(?:damage|stain\w*|"
                     r"water|moisture|marks?|defects?)|(?:stain|damage)[- ]free|in good (?:condition|shape|repair))\b", _I)
EXCEPT = re.compile(r"\b(?:except|other than|apart from|aside from|besides|save for|but|however)\b", _I)
# a severity word the clause negates says how bad it is not ("light staining, nothing major"; "no significant damage")
NOT_SEVERE = re.compile(r"\b(?:nothing|not|no|none|never|without(?: any)?)\s+(?:\w+\s+){0,2}?(?:major|severe(?:ly)?|"
                        r"serious(?:ly)?|significant(?:ly)?|extensive(?:ly)?|heavy|heavily|badly|widespread)\b", _I)
# moderate beyond pc.SEVERITY_WORDS: "mod. staining", a large or extensive stain, patch or area ("large dark patch")
MODERATE = re.compile(rf"\bmod\.?(?=\s+(?:{_NOUN})\b)|\b(?:large|big|sizable|sizeable|wide|broad|extensive)\s+"
                      rf"(?:\w+\s+){{0,2}}?(?:{_NOUN}|patch(?:es)?|areas?|sections?|portions?)\b", _I)
# a stain "patch" is no patch repair (descriptions.REPAIR_ONLY reads "patch" as one): "a large dark patch at center"
PATCH_NOUN = re.compile(r"\b(?:(?:a|the|one|large|small|big|dark|wet|damp|brown|yellow\w*|black|grey|gray|stained|water|"
                        r"discolou?red)\s+patch(?:es)?|patches)\b", _I)
# the carpet's backing parting from its face is delamination, in the words of a report that never says the word
DELAM = (r"\b(?:backing|face (?:fibers?|fibres?|yarns?))\b[^.;,]{0,40}?\b(?:separat\w*|coming (?:apart|loose|away|off|"
         r"undone)|detach\w*|loose|lifting|pulling (?:away|apart))|\b(?:separat\w*|coming (?:apart|loose|away))\b"
         r"[^.;,]{0,30}?\b(?:backing|face (?:fibers?|fibres?))\b")
DELAM_RX = re.compile(DELAM, _I)
CLEAN = re.compile(r"\b(?:clean(?:ed|ing|able)?|deodori[sz]\w*|sanitiz\w*|shampoo\w*|steam[- ]clean\w*|hot water "
                   r"extraction)\b", _I)
WET = re.compile(r"\b(?:wet(?:ness|ting)?|damp(?:ness)?|moist(?:ure)?|saturat\w*|soak\w*|wicking|water[- ]?logged)\b",
                 _I)
REMOVED = re.compile(r"\b(?:already|previously|has been|have been|had been|was|were)\s+(?:\w+\s+){0,2}?(?:removed|torn "
                     r"out|discarded|disposed of|taken out|demolished)\b", _I)
DAMAGE = [(re.compile(rf"\b(?:{p})\b", _I), v) for p, v in pc.DAMAGE_WORDS]
SEVERITY = [(re.compile(rf"\b(?:{p})\b", _I), v) for p, v in pc.SEVERITY_WORDS]
EXTENT = [(re.compile(rf"\b(?:{p})\b", _I), v) for p, v in pc.EXTENT_WORDS]
SIGNALS = {
    "odour": r"\bodou?rs?\b|\bsmell\w*|\bmust(?:y|iness)\b",
    "microbial": r"\bmou?ld\w*|\bmildew\w*|\bmicrobial\b|\bfung(?:us|al|i)\b|\bspores?\b",
    "delamination": r"\bdelaminat\w*|\bpeel\w*|\bblister\w*|\bbubbl\w*|" + DELAM,
    "prolonged": r"\b(?:4[89]|72|96)\s*\+?\s*(?:hours?|hrs?)\b|\b(?:several|multiple|\d+)\s+days\b|\bweeks?\b|"
                 r"\blong[- ]term\b|\bongoing\b|\bfor some time\b|\brepeated(?:ly)?\b|\bdeveloping\b",
    "seam": r"\bseams?\b",
    "matching": r"\bmatch(?:ing|ed)?\b|\buniform\w*|\bcontinuous\b|\bline of sight\b",
    "bleed": r"\bbleed[- ]?through\b|\bbleeding\b|\btannin\b",
    "smoke": r"\bsmoke\b|\bsoot\b|\bnicotine\b",
    "colour_change": r"\bcolou?r change\b|\bnew colou?r\b|\bdifferent colou?r\b|\bdark(?:er)? colou?r\b",
    "pad": r"\bpad\b|\bcushion\b",
    "biocide": r"\bbiocid\w*|\banti-?microbial\w*|\bdisinfect\w*|\bsaniti[sz]\w*",
}
_SIGNALS = {k: re.compile(v, _I) for k, v in SIGNALS.items()}
COUNTABLE = frozenset({"light", "fan", "water_heater", "toilet", "sink", "faucet", "dishwasher", "washer", "dryer",
                       "refrigerator", "range", "microwave", "range_hood", "disposal", "door", "garage_door", "window",
                       "smoke_detector", "outlet", "vanity", "tub", "shower", "mirror", "shower_door", "air_mover",
                       "dehumidifier", "air_scrubber", "toilet_seat", "window_covering"})
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "eleven": 11, "twelve": 12, "both": 2, "a pair of": 2, "single": 1, "a single": 1}
_NUM = r"(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|both(?: of the)?|a pair of|a single|single)"
# a count written after the item ends its clause ("Light fixtures: 2.", "Toilet (1)", "Ceiling fan x2"): a number
# followed by more words is something else ("Toilet - 1.6 gpf", "Light fixture 2 of 3")
_NUM12 = r"(1[0-2]|[1-9]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
COUNT_END = r"\s*(?:\)|\bea\b\.?|\beach\b|\bunits?\b|\btotal\b|\bin (?:the |this )?room\b)?\s*[.;)]?\s*$"
QTY_ONLY = re.compile(rf"^\(?\s*(?:(?:qty|quantity|count|total|no)\.?\s*[:=#]?\s*{_NUM12}|{_NUM12}\s*(?:ea\b\.?|each\b|"
                      rf"units?\b|pcs?\b\.?|total\b)|x\s*{_NUM12})\s*\)?\s*[.;]?\s*$", _I)
_PATTERN = {k: p.pattern for k, p, *_ in billing.ITEMS}
# a number before a unit is the item's size, not how many there are ("One 50 gallon water heater": one): it is read as a
# word, so the count before it still reaches the item
SIZE = re.compile(r"\b\d+(?:\.\d+)?\s*-?\s*(?:gallons?\b|gal\b\.?|inch(?:es)?\b|in\.|\"|feet\b|foot\b|ft\b\.?|lbs?\b\.?|"
                  r"pounds?\b|amps?\b|volts?\b|watts?\b|btus?\b|tons?\b|mm\b|cm\b|years?\b|yrs?\b|%)", _I)
MEASURED_COUNT = re.compile(r"\b(\d{1,3})\s*(units?|ea\b|each|appliances?|fixtures?|pcs?|pieces?|heaters?|lights?)\b", _I)
FIXTURE_KIND = re.compile(r"\b(recessed|can|pot|down ?lights?|track|pendants?|chandeliers?|vanity (?:lights?|bars?)|"
                          r"sconces?|flush[- ]mounts?|fluorescents?|troffers?|ceiling fans?)\b", _I)


def kind_name(m: re.Match) -> str:
    """The fixture kind a FIXTURE_KIND match names, singular, the same on both sides ("Vanity lights", "vanity bar":
    "vanity light"; "flush-mount": "flush mount")."""
    k = re.sub(r"[\s-]+", " ", m.group(1).lower())
    k = k[:-1] if k.endswith("s") else k
    return {"vanity bar": "vanity light", "down light": "downlight"}.get(k, k)
# a light grade before a damage word is no light fixture ("light staining"); a wall base is a baseboard
ITEM_MASK = [(re.compile(rf"\blight(?:ly)?(?=\s+(?:{_NOUN})\b)", _I), "lite"),
             (re.compile(r"\bwall base\b", _I), "baseboard"),
             (re.compile(r"\bcarpet\s+underlay\w*", _I), "carpet pad"),  # a carpet's underlay is its pad
             *PAD_AND_VANITY,
             (re.compile(r"\btoilet (?:paper|tissue) holders?|\btowel (?:bars?|rings?|racks?)|\bgrab bars?", _I),
              "bath accessory")]
NOT_ITEMS = frozenset({"area", "surface_area", "debris"})


def _items(clause: str) -> list[str]:
    t = clause
    for a, b, _ in align.rooms_named(t):  # "Sales floor", "Break room": a room, no floor and no break
        t = t[:a] + " " * (b - a) + t[b:]
    for rx, to in ITEM_MASK:
        t = rx.sub(to, t)
    return [k for k in billing.bills_for(t)["items"] if k not in NOT_ITEMS]


# a clause ends at a comma, a semicolon, a dash between spaces or a full stop, but not the stop of an abbreviation
# ("1 ea. light fixture", "lt. staining", "approx. 3 sq. ft.")
CLAUSE = re.compile(r"(?<!\d),(?!\d)|;|(?<!\bea)(?<!\bqty)(?<!\bapprox)(?<!\blt)(?<!\bmod)(?<!\bsq)(?<!\bft)(?<!\bin)\.\s+|"
                    r"\s+[-–—]\s+|\n", _I)


def _clauses(text: str) -> list[str]:
    return [c.strip() for c in CLAUSE.split(text or "") if c and c.strip()]


def _count(clause: str, item: str) -> int | None:
    """How many of the item the clause says there are: "2 light fixtures", "1 ea. toilet", "Light fixtures: 2",
    "Toilet (1)", "Count of toilets: one". A size is no count ("50 gallon"), nor a room's number ("Bedroom 2")."""
    p = _PATTERN.get(item)
    if not p:
        return None
    t = clause
    for a, b, _ in align.rooms_named(t):
        t = t[:a] + " " * (b - a) + t[b:]
    t = SIZE.sub("size", t)
    m = (re.search(rf"\b{_NUM}(?:\s*[x×])?\s+(?:(?:ea|each|pcs?|units?)\b\.?\s+)?(?:[a-z-]+\s+){{0,2}}?(?:{p})", t, _I)
         or re.search(rf"\b(?:count|number|no\.?|qty|quantity|total) of (?:the )?(?:{p})\w*\s*[:=]?\s*[-–—]?\s*"
                      rf"{_NUM12}{COUNT_END}", t, _I)
         or re.search(rf"(?:{p})\w*\s*(?:[:=(]|[-–—]|\bx(?=\s*\d)|×)?\s*(?:(?:qty|quantity|count|total|no)\.?\s*[:=#]?\s*)?"
                      rf"{_NUM12}{COUNT_END}", t, _I))
    if not m:
        return None
    w = re.sub(r"\s+of the$", "", m.group(1).lower())
    return int(w) if w.isdigit() else NUMBERS.get(w)


def grade_of(clause: str, carried: bool = False) -> dict:
    """The condition one clause describes: {grade, severity, extent, action, damage, why}. `why` says what made it
    light ("minimal", "localised", "repairable") or heavy (the heavy word). A stated size is the damage's size only
    where damage is described: in this clause, or `carried` from the clause before ("Stain on the ceiling, approx.
    2 ft x 2 ft"); "Water heater is 2 ft x 2 ft" grades nothing."""
    c = NOT_SEVERE.sub(lambda m: " " * len(m.group(0)), clause)
    damage = sorted({m.group(0).lower() for rx, _ in DAMAGE for m in rx.finditer(c)})
    sev = max((v for rx, v in SEVERITY if rx.search(c)), default=None)
    if MODERATE.search(c):
        sev = max(sev or 0, 2)
    heavy = HEAVY.search(c) or DELAM_RX.search(c)
    minimal = MINIMAL.search(c)
    small = SMALL.search(c) or (_sized_small(c) if damage or carried else None)
    bins = sorted({b for rx, v in EXTENT if rx.search(c) for b in v}, key=pc.EXTENT_BINS.index)
    action = dsc.action_of(PATCH_NOUN.sub("area", c)) or ("clean" if CLEAN.search(c) else None)
    negated = NEGATED.search(c)
    if negated and EXCEPT.search(c[negated.end():]):  # "no damage except a small stain by the door"
        negated = None
    if negated and not heavy:
        grade, why = "none", negated.group(0)
    elif heavy or (sev is not None and sev >= 3):
        grade, why = "heavy", heavy.group(0) if heavy else "severe"
    elif sev == 2:
        grade, why = "moderate", "moderate"
    elif sev == 1 or minimal or small or action in ("repair", "clean") or (bins and set(bins) <= {"lt10"}):
        why = (minimal.group(0) if minimal else small.group(0) if small else
               "minor" if sev == 1 else "under 10%" if bins and set(bins) <= {"lt10"} else
               "repairable" if action == "repair" else "can be cleaned")
        grade = "light"
    elif damage:
        grade, why = "damaged", None
    else:
        grade, why = "mentioned", None
    return {"grade": grade, "severity": sev, "extent": bins, "action": action, "damage": damage, "why": why,
            "small": bool(small)}


def notes_of(text: str, measured: str | None = None) -> list[dict]:
    """What one statement says about each item it names: [{item, family, grade, severity, extent, action, damage, why,
    count, removed, fixture_kind, wet, quote}]. A clause naming no item describes the items of the clause before it
    ("Carpet in the bedroom, lightly stained")."""
    out: list[dict] = []
    prev: list[str] = []
    by_item: dict[str, dict] = {}
    for clause in _clauses(text):
        items = _items(clause)
        g = grade_of(clause, carried=not items and any(by_item[k]["damage"] for k in prev if k in by_item))
        targets = items or prev
        if not targets:
            continue
        prev = targets if items else prev
        for k in targets:
            n = by_item.get(k)
            if n is None:
                n = {"item": k, "family": billing.FAMILY.get(k), "grade": "mentioned", "severity": None, "extent": [],
                     "action": None, "damage": [], "why": None, "count": None, "removed": False, "fixture_kind": None,
                     "wet": False, "quote": clause[:240]}
                by_item[k] = n
                out.append(n)
            # heavy wins over everything; a grade refines plain damage words ("stained, light staining only")
            if RANK[g["grade"]] > RANK[n["grade"]]:
                n.update({x: g[x] for x in ("grade", "severity", "why")})
                n["quote"] = clause[:240]
            n["extent"] = sorted(set(n["extent"]) | set(g["extent"]), key=pc.EXTENT_BINS.index)
            n["damage"] = sorted(set(n["damage"]) | set(g["damage"]))
            n["action"] = n["action"] or g["action"]
            if k in COUNTABLE and items:
                c = _count(clause, k)
                if c is not None:
                    n["count"] = c
                if k == "light":  # the kind written just before the light word ("2 recessed lights")
                    at = re.search(_PATTERN["light"], clause, _I)
                    fk = FIXTURE_KIND.search(clause[max(0, at.start() - 25):at.end()]) if at else None
                    if fk:
                        n["fixture_kind"] = kind_name(fk)
            elif k in COUNTABLE and not items and n["count"] is None and sum(x in COUNTABLE for x in targets) == 1:
                q = QTY_ONLY.match(clause)  # "Light fixture - qty 1": the count of the one countable item before it
                if q:
                    w = next(g for g in q.groups() if g).lower()
                    n["count"] = int(w) if w.isdigit() else NUMBERS.get(w)
            if REMOVED.search(clause):
                n["removed"] = True
            if WET.search(NEGATED.sub(" ", clause)):  # any clause on it says wet ("Carpet damp, light staining"), not "not wet"
                n["wet"] = True
    if measured:  # "2 units", "1 appliance / 18 LF": a count for the one countable item it can be
        for m in MEASURED_COUNT.finditer(measured):
            word = m.group(2).lower()
            cands = [n for n in out if n["item"] in COUNTABLE and n["count"] is None]
            if word.startswith("appliance"):
                cands = [n for n in cands if billing.COMPONENT.get(n["item"]) == "appliance"]
            elif word.startswith(("fixture", "light")):
                cands = [n for n in cands if n["item"] in ("light", "fan", "sink", "toilet", "faucet", "tub", "shower")]
            elif word.startswith("heater"):
                cands = [n for n in cands if n["item"] == "water_heater"]
            if len(cands) == 1:
                cands[0]["count"] = int(m.group(1))
    return out


def signals_of(text: str) -> list[str]:
    return sorted(k for k, rx in _SIGNALS.items() if rx.search(text or ""))


# ---------------------------------------------------------------- tables, sentences and captions on a page
ROLES = [("room", re.compile(r"^(?:room|location|area|space|room\s*/\s*area|level\s*/\s*room|where)$", _I)),
         ("photo", re.compile(r"^(?:photo|photograph|image|pic(?:ture)?)(?:\s*(?:#|no\.?|number))?$|^#$|^no\.?$", _I)),
         ("file", re.compile(r"^(?:file|file ?name|image file)$", _I)),
         ("item", re.compile(r"^(?:component|item|material|element|surface|part)s?$", _I)),
         ("extent", re.compile(r"extent|measure\w*|quantit\w*|^qty$|size|affected|amount", _I)),
         ("text", re.compile(r"damage|observ\w*|description|condition|finding\w*|notes?|caption|comments?|remarks?|"
                             r"severity|type|cause", _I))]
FIELD = re.compile(r"^[A-Za-z][\w /&'()-]{0,40}:$")
PHOTO_NO = re.compile(r"^\s*(?:(?:p|photo|pic|image|img)\s*[#.-]?\s*)?#?\d{1,3}[a-z]?\s*$", _I)


def header_roles(cells: list[str]) -> list[str] | None:
    """The column roles of a table's header row ("Room | Damage observed | Extent"), else None."""
    roles = []
    for c in cells:
        c = c.strip()
        if not c:
            roles.append("")
            continue
        r = next((name for name, rx in ROLES if rx.search(c)), None)
        if r is None:
            return None
        roles.append(r)
    have = set(roles)
    ok = ("room" in have and ("text" in have or "item" in have)) or ("photo" in have and "text" in have)
    return roles if ok and len([r for r in roles if r]) >= 2 else None


def _row_room(cell: str) -> align.RoomName | None:
    n = align.name_of(cell)
    if n is not None:
        return n
    named = align.rooms_named(cell)
    ids = {x.id for _, _, x in named}
    return named[0][2] if len(ids) == 1 else None


def page_statements(lines: list[dict], base: dict, skip_ids: set | None = None) -> list[dict]:
    """The statements one page makes: its tables' rows ("Room | Damage observed | Extent"; a photo log "Photo | File |
    Description" gives captions) and its sentences that name one room. `base`: document_id and page for the refs;
    `skip_ids`: line ids read elsewhere (a figure's caption)."""
    out: list[dict] = []
    roles: list[str] | None = None
    prose: list[tuple[str, dict]] = []
    last_row: dict | None = None
    for ln in lines:
        t = (ln.get("text") or "").strip()
        if not t or ln.get("id") in (skip_ids or set()):
            continue
        cells = [c.strip() for c in t.split(" | ")]
        if len(cells) >= 2:
            r = header_roles(cells)
            if r is not None:
                roles, last_row = r, None
                continue
            if roles is not None:
                last_row = _table_row(cells, roles, ln, base)
                if last_row is not None:
                    out.append(last_row)
                continue
            if FIELD.match(cells[0]):  # "Findings: | Water escaped suddenly ...": the value is running text
                prose.append((" ".join(c for c in cells[1:] if c), ln))
                continue
            prose.append((t.replace(" | ", " "), ln))
            continue
        if roles is not None and last_row is not None and len(t) <= 30 and (t[:1].islower() or t[:1].isdigit()):
            # a cell wrapped onto the next line ("... / 1,800 SF" + "floor"); a capitalised line is a new heading
            key = "measured" if last_row.get("measured") is not None else "text"
            last_row[key] = f"{last_row.get(key) or ''} {t}".strip()
            last_row["lines"].append(ln.get("id"))
            continue
        roles, last_row = None, None
        prose.append((t, ln))
    out += _sentences(prose, base)
    return out


def _table_row(cells: list[str], roles: list[str], ln: dict, base: dict) -> dict | None:
    by: dict[str, list[str]] = {}
    for i, c in enumerate(cells):
        role = roles[i] if i < len(roles) else "text"
        if c and role:
            by.setdefault(role, []).append(c)
    text = " ".join(by.get("item", []) + by.get("text", [])).strip()
    if not text and not by.get("photo"):
        return None
    # a page footer under a table ("Preliminary Report (Report 1) - | AR-1 | Page 1") is no row: a photo log's row
    # starts with the photo's number, a damage table's names a room or an item
    if "photo" in roles and not PHOTO_NO.match((by.get("photo") or [""])[0]):
        return None
    if "photo" not in roles and not by.get("room") and not _items(text):
        return None
    st = {"kind": "table_row", "text": text, "room": None, "room_text": None, "document_id": base.get("document_id"),
          "page": base.get("page"), "lines": [ln.get("id")], "bbox": ln.get("bbox"), "output_id": None, "photo": None,
          "figure_id": None, "measured": " ".join(by.get("extent", [])) or None}
    if by.get("room"):
        st["room_text"] = by["room"][0]
        st["room"] = _row_room(by["room"][0])
    if by.get("photo") or by.get("file"):
        st["kind"] = "caption" if not by.get("room") else "table_row"
        st["photo"] = {"number": (by.get("photo") or [None])[0], "file": (by.get("file") or [None])[0]}
        if st["room"] is None:
            named = align.rooms_named(text)
            if len({x.id for _, _, x in named}) == 1:
                st["room"], st["room_text"] = named[0][2], named[0][2].label
    return st


def _sentences(prose: list[tuple[str, dict]], base: dict) -> list[dict]:
    text, spans = "", []
    for t, ln in prose:
        if text:
            text += " " if not re.search(r"[.;:!?]$", text) and (t[:1].islower() or len(text) - spans[-1][0] > 60) else "\n"
        spans.append((len(text), len(text) + len(t), ln))
        text += t
    out = []
    for a, b in dsc.sentences(text):
        sent = text[a:b].strip()
        named = align.rooms_named(sent)
        if len({x.id for _, _, x in named}) != 1:
            continue
        lns = [ln for s, e, ln in spans if s < b and a < e]
        out.append({"kind": "sentence", "text": sent, "room": named[0][2], "room_text": named[0][2].label,
                    "document_id": base.get("document_id"), "page": base.get("page"),
                    "lines": [ln.get("id") for ln in lns], "bbox": ev._union([ln.get("bbox") for ln in lns]),
                    "output_id": None, "photo": None, "figure_id": None, "measured": None})
    return out


def damage_rows(rows: list[dict]) -> list[dict]:
    """The damage-inventory rows the reader extracted (facts.rows(..., "damage_items")) as statements."""
    out = []
    for r in rows:
        v = {k: (x or {}).get("value") if isinstance(x, dict) else x for k, x in (r.get("cells") or {}).items()}
        loc = str(v.get("location") or "").strip()
        text = " ".join(str(v.get(k) or "").strip() for k in ("component", "damage_type", "severity") if v.get(k))
        if not text:
            continue
        ref = (r.get("refs") or [{}])[0]
        out.append({"kind": "damage_item", "text": text, "room": _row_room(loc) if loc else None, "room_text": loc or None,
                    "document_id": r.get("document_id"), "page": ref.get("page"), "lines": ref.get("lines") or [],
                    "bbox": ref.get("bbox"), "output_id": r.get("output_id"), "photo": None, "figure_id": None,
                    "measured": str(v.get("measured") or "").strip() or None,
                    "photo_refs": str(v.get("photo_refs") or "").strip() or None})
    return out


def merge(statements: list[dict]) -> list[dict]:
    """A damage-inventory row and the printed table row it was read from are one statement: the printed row is kept
    (its words and lines are the page's own) with the row's output id."""
    rows = [s for s in statements if s["kind"] == "table_row" and s["room"] is not None]
    out = []
    for s in statements:
        if s["kind"] == "damage_item" and s["room"] is not None:
            w = billing.words(s["text"] + " " + (s.get("measured") or ""))
            twin = next((r for r in rows if r["room"].id == s["room"].id and r["output_id"] is None and w and
                         len(w & billing.words(r["text"] + " " + (r.get("measured") or ""))) / len(w) >= 0.5), None)
            if twin is not None:
                twin["output_id"] = s["output_id"]
                twin["measured"] = twin.get("measured") or s.get("measured")
                continue
        out.append(s)
    return out


def finish(statements: list[dict]) -> list[dict]:
    for i, s in enumerate(statements):
        s["i"] = i
        s["notes"] = notes_of(s["text"], s.get("measured"))
        s["signals"] = signals_of(" ".join(x for x in (s["text"], s.get("measured")) if x))
    return statements


# ---------------------------------------------------------------- water category
CATEGORY = re.compile(r"\b(?:iicrc\s+)?(?:water\s+)?(?:category|cat\.?)\s*(?:#\s*)?([123]|one|two|three|i{1,3})\b"
                      r"(?!\s*(?:%|percent))", _I)
CATEGORY_WORDS = [(3, re.compile(r"\bblack water\b|\b(?:raw )?sewage\b|\bsewer (?:back ?-?up|backup|overflow)\b", _I)),
                  (2, re.compile(r"\bgr[ae]y water\b", _I)), (1, re.compile(r"\bclean water\b", _I))]
CATEGORY_CONTEXT = re.compile(r"\bwater\b|\biicrc\b|\bs500\b|\bloss\b|\bcontamina\w*|\bmitigat\w*|\bflood\w*|\bsewage\b",
                              _I)
_CAT = {"1": 1, "2": 2, "3": 3, "one": 1, "two": 2, "three": 3, "i": 1, "ii": 2, "iii": 3}


def categories_in(text: str) -> list[tuple[int, str]]:
    """The water categories a text states: (1-3, the words). "Category 3", "Cat 2 water", "black water", "sewage"."""
    out = []
    for m in CATEGORY.finditer(text or ""):
        near = text[max(0, m.start() - 50):m.end() + 50]
        if m.group(0).lower().startswith("cat") and not re.match(r"(?i)cat\.?\s*\d", m.group(0)) and not CATEGORY_CONTEXT.search(near):
            continue
        if not CATEGORY_CONTEXT.search(near):
            continue
        out.append((_CAT[m.group(1).lower()], m.group(0)))
    for cat, rx in CATEGORY_WORDS:
        out += [(cat, m.group(0)) for m in rx.finditer(text or "")]
    return out


def water(db: Session, claim_id: str) -> dict:
    """The water category the claim's documents state: {"category" (the highest stated by any document but the
    estimate), "said": [...], "estimate_said": [...], "conflict"}. A category is never inferred from the cause."""
    docs = [d for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind != "image"))
            if d.active and d.effective_type not in ("policy", "photo")]
    said, est_said = [], []
    for d in docs:
        for p in pages_of(db, d):
            for ln in p.lines or []:
                for cat, words in categories_in(ln.get("text") or ""):
                    x = {"category": cat, "words": words, "quote": (ln.get("text") or "")[:240], "document_id": d.id,
                         "doc_type": d.effective_type, "page": p.number, "lines": [ln.get("id")]}
                    (est_said if d.effective_type == "estimate" else said).append(x)
    cats = {x["category"] for x in said}
    return {"category": max(cats) if cats else None, "said": said[:20], "estimate_said": est_said[:20],
            "conflict": len(cats) > 1}


# ---------------------------------------------------------------- the report
def _figures(db: Session, claim_id: str, docs: list[Document]) -> list[tuple[Document, Document]]:
    """(photo, report) for each photo cut from a page of an adjuster report."""
    spans = []
    for d in docs:
        file_id = d.parent_id if d.is_segment and d.parent_id else d.id
        lo, hi = (d.page_from, d.page_to or d.page_from) if d.is_segment else (None, None)
        spans.append((file_id, lo, hi, d))
    out = []
    for ph in ev.photos_of(db, claim_id):
        s = ph.source or {}
        if s.get("channel") != "figure":
            continue
        for file_id, lo, hi, d in spans:
            if s.get("parent_id") == file_id and (lo is None or lo <= (s.get("page") or 0) <= hi):
                out.append((ph, d))
                break
    return out


def read(db: Session, claim_id: str) -> dict:
    """The adjuster report on its own: {"statements", "photos", "water", "documents", "version"}."""
    docs = facts.docs_of(db, claim_id, "adjuster_report")
    figures = _figures(db, claim_id, docs)
    caption_ids = {lid for ph, _ in figures for lid in ((ph.source or {}).get("caption_lines") or [])}
    statements = damage_rows(facts.rows(db, claim_id, "adjuster_report", "damage_items"))
    for d in docs:
        for p in pages_of(db, d):
            statements += page_statements(p.lines or [], {"document_id": d.id, "page": p.number}, caption_ids)
    photos = []
    for ph, d in figures:
        s = ph.source or {}
        cap = (s.get("caption") or "").strip()
        named = align.rooms_named(cap)
        room = named[0][2] if len({x.id for _, _, x in named}) == 1 else None
        photos.append({"document_id": ph.id, "parent_id": d.id, "page": s.get("page"), "caption": cap or None,
                       "room": room})
        if cap:
            statements.append({"kind": "caption", "text": cap, "room": room, "room_text": room.label if room else None,
                               "document_id": d.id, "page": s.get("page"), "lines": s.get("caption_lines") or [],
                               "bbox": s.get("bbox"), "output_id": None, "photo": None, "figure_id": ph.id,
                               "measured": None})
    return {"version": VERSION, "statements": finish(merge(statements)), "photos": photos, "water": water(db, claim_id),
            "documents": [d.id for d in docs]}
