"""Damage descriptions compared across the claim's documents (plan step 3d, 19 Nov 2026; desc-v1).

Every statement the file makes about damage becomes a mention: where (area, and the side of a wall), what (component),
which damage, how much of it (extent), how bad (severity), how big (quantity) and what is to be done (action).
Sources:
- damage_item: the adjuster's damage inventory rows (location, component, damage, severity, measured quantity);
- estimate_line: the estimate's line items, with the room heading printed above the row as their area;
- report: the sentences of adjuster and engineering reports, FNOL narratives and correspondence that name damage. A
  sentence that names no area takes the one the sentence before it named, in the same paragraph;
- caption: the captions printed with photos;
- and what the photo check saw (photo-v4's verdict on each claim a text makes about its photo), shown on the row of the
  text that made the claim.

Mentions are grouped by area, component and wall side (rules; no model). A mention that names no area joins its
component's group when the claim has only one area with that component; otherwise it stays in a group of its own and is
compared only with the texts about the same photo. The texts about one photo describe one thing, so they are also
compared with one another whatever areas they name.

Differences, between mentions of different documents (code only; review signals with no money effect):
- extent: the bins the two accept are two or more steps apart ("the entire wall" against "a small area");
- severity: two or more steps apart (minor against severe);
- presence: one document says the damage is there, another that it is not ("no mould was observed"). Wetness and
  standing water are left out: drying makes them change between visits;
- action: one document says it can be repaired, cleaned or dried in place, another replaces it (R&R, tear out);
- quantity: two measurements of the same thing in the same unit, more than 20% apart. The estimate against the
  adjuster's measured scope is rule EST-03's (rules/estimate.py), so estimate lines are never compared on quantity;
- photo: the photo check does not support (or only partly supports) a claim the row's text makes.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AIOutput, Document, Page
from app.services import evidence as ev
from app.services import facts
from app.vision import photo_claims as pc
from app.vision.schemas import DOC_LABELS

VERSION = "desc-v1"
TEXT_TYPES = ("adjuster_report", "engineering_report", "fnol", "correspondence", "other")  # sentences are read here
QTY_GAP = Decimal("0.20")  # two measurements further apart than this differ
EXTENT_STEPS = 2  # bins
SEVERITY_STEPS = 2  # points on the 0-4 scale
TRANSIENT = {"standing_water", "wet_saturated_material"}  # drying changes these between visits: no presence check
OUTSIDE = ("exterior", "roof")  # parts with no room: their area is the outside
MAX_QUOTE = 240
NEWLINE = chr(10)  # between two sentences: a new paragraph

# ---------------------------------------------------------------- areas
# longest first; each spelling maps to one key ("stock room" and "stockroom" are one room)
AREA_WORDS: list[tuple[str, str | None]] = [
    (r"sales floor|retail floor|shop floor|showroom", None),
    (r"stock ?rooms?|store ?rooms?|storage rooms?|back ?rooms?|warehouse", None),
    (r"utility rooms?|mechanical rooms?|boiler rooms?|electrical rooms?|server rooms?|janitor(?:'s)? closet", None),
    (r"break ?rooms?|conference rooms?|meeting rooms?|lobby|reception(?: area)?|vestibule|front of (?:the )?store|"
     r"checkout area|back of house|mezzanine|loading dock", None),
    (r"rest ?rooms?|wash ?rooms?|men'?s room|women'?s room", None),
    (r"living rooms?|family rooms?|great rooms?|dining rooms?|kitchens?|pantry|laundry(?: room)?|mud ?rooms?|dens?", None),
    (r"(?:master |primary |guest |front |back )?bed ?rooms?(?: ?#?\d+)?", None),
    (r"(?:master |primary |guest |half |full |hall )?bath ?rooms?(?: ?#?\d+)?|powder rooms?|half bath", None),
    (r"hall ?ways?|corridors?|foyer|entry ?ways?|stair ?(?:ways?|wells?|case)", None),
    (r"basement|cellar|crawl ?space|attic|garage|porch|patio|sun ?rooms?|closets?", None),
    (r"offices?(?: ?#?\d+)?", None),
    (r"(?:unit|suite|apt\.?|apartment) ?#?[a-z]?\d{1,4}[a-z]?\b", None),
    (r"(?:first|second|third|ground|upper|lower|top|1st|2nd|3rd) floor|second story|upstairs|downstairs", None),
]
_AREA = [re.compile(r"\b(?:" + rx + r")\b", re.I) for rx, _ in AREA_WORDS]
SIDE = re.compile(r"\b(north|south|east|west|front|rear|back|left|right)(?:ern)?\s+(?:side\s+)?(?:walls?|elevations?|"
                  r"exterior|side|facade)\b|\b(?:walls?|elevation|side)\s+(?:on|at|along)\s+the\s+(north|south|east|west|"
                  r"front|rear|back|left|right)\b", re.I)
_SPELL = [(r"\bstock ?rooms?\b", "stockroom"), (r"\bstore ?rooms?\b", "storeroom"), (r"\bback ?rooms?\b", "backroom"),
          (r"\brest ?rooms?\b", "restroom"), (r"\bwash ?rooms?\b", "washroom"), (r"\bbed ?rooms?\b", "bedroom"),
          (r"\bbath ?rooms?\b", "bathroom"), (r"\bhall ?ways?\b", "hallway"), (r"\bbreak ?rooms?\b", "break room"),
          (r"\bmud ?rooms?\b", "mudroom"), (r"\bcrawl ?space\b", "crawlspace"), (r"\bentry ?ways?\b", "entryway"),
          (r"\bsun ?rooms?\b", "sunroom"), (r"\bfront of the store\b", "front of store"), (r"\bapt\.? ?", "apartment "),
          (r"#", ""), (r"\b1st floor\b", "first floor"), (r"\b2nd floor\b", "second floor"), (r"\b3rd floor\b", "third floor")]
_PLURAL = re.compile(r"\b(rooms|offices|closets|kitchens|dens|corridors|foyers|stairways|stairwells|patios|porches)\b")
_FILLER = re.compile(r"\b(the|a|an|of|in|at|on|area|perimeter|entire|whole|all|lower|upper)\b")


def area_key(phrase: str) -> str:
    s = (phrase or "").lower().strip()
    for rx, to in _SPELL:
        s = re.sub(rx, to, s)
    s = _PLURAL.sub(lambda m: m.group(1)[:-1] if not m.group(1).endswith("ches") else m.group(1)[:-2], s)
    return re.sub(r"\s+", " ", s).strip()


def areas_in(text: str) -> list[tuple[int, int, str, str]]:
    """The areas a text names: (start, end, key, as printed), in order; the first (longest) spelling wins a span."""
    out: list[tuple[int, int, str, str]] = []
    for rx in _AREA:
        for m in rx.finditer(text or ""):
            if not any(a < m.end() and m.start() < b for a, b, _, _ in out):
                out.append((m.start(), m.end(), area_key(m.group(0)), m.group(0)))
    return sorted(out)


def area_of_location(text: str) -> tuple[str | None, str | None]:
    """An inventory row's location column: the area it names, else the location itself up to the first dash or comma
    ("Mezzanine - north end" is the mezzanine)."""
    hits = areas_in(text)
    if hits:
        return hits[0][2], hits[0][3]
    head = re.split(r"\s+[-–—]\s+|,|\(|;", text or "")[0]
    key = area_key(_FILLER.sub(" ", head.lower()))
    return (key, head.strip()) if key and not re.fullmatch(r"[\d\s.]+", key) else (None, None)


_SIDES = r"(?:north|south|east|west|front|rear|back|left|right)(?:ern)?"
_TWO_SIDES = re.compile(rf"\b{_SIDES}\s*(?:,|and|&|or|/)\s*{_SIDES}\b", re.I)


def side_of(text: str) -> str | None:
    """The one wall side a text names ("Sales floor - east wall"); none for "the east and west walls"."""
    if _TWO_SIDES.search(text or ""):
        return None
    sides = {(m.group(1) or m.group(2)).lower().replace("back", "rear") for m in SIDE.finditer(text or "")}
    return sides.pop() if len(sides) == 1 else None


def _mask(text: str, spans) -> str:
    """The text with the areas blanked out, so "sales floor" is no floor and "first floor" no component."""
    chars = list(text)
    for a, b, *_ in spans:
        chars[a:b] = " " * (b - a)
    return "".join(chars)


# ---------------------------------------------------------------- actions and quantities
REPLACE = re.compile(r"\b(?:r\s?&\s?r|r and r|remove (?:and|&) replace|tear[- ]?(?:out|off)|torn out|replace(?:d|s|ment)?|"
                     r"must be replaced|needs? (?:to be )?replac\w+|demo(?:lish|lition)?|discard(?:ed)?|dispose(?:d)? of)\b",
                     re.I)
REPAIR_ONLY = re.compile(r"\b(?:repairable|can be (?:repaired|dried|cleaned|saved|restored)|(?:dry|dried|drying) in place|"
                         r"clean(?:ed|ing)? only|patch(?:ed|ing)?|spot repair|no replacement (?:is )?(?:needed|required|"
                         r"necessary)|(?:do|does|did|will|would)(?:n't| not) (?:need|require) (?:to be )?replac\w+|"
                         r"need not be replaced|no need to replace|salvageable|restorable)\b", re.I)
QTY = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(sq\.?\s?ft\.?|square (?:feet|foot)|sqft|sf|lin\.?\s?ft\.?|linear (?:feet|foot)|lf|"
                 r"sq\.?\s?yds?\.?|square yards?|sy|squares?|sq|ea|each|units?|tiles?|panels?|boards?)\b", re.I)
_UNIT = [(r"sq\.?\s?ft\.?|square (?:feet|foot)|sqft|sf", "SF", 1), (r"lin\.?\s?ft\.?|linear (?:feet|foot)|lf", "LF", 1),
         (r"sq\.?\s?yds?\.?|square yards?|sy", "SF", 9), (r"squares?|sq", "SF", 100),
         (r"ea|each|units?", "EA", 1), (r"tiles?", "TILES", 1), (r"panels?", "PANELS", 1), (r"boards?", "BOARDS", 1)]


def quantity(text: str, near: int | None = None, limit: int = 60) -> tuple[Decimal, str] | None:
    """The quantity a text gives (the one nearest `near` within `limit` characters, when given), in SF, LF, EA or a
    count of tiles, panels or boards; square yards and roofing squares are read as SF."""
    ms = list(QTY.finditer(text or ""))
    if near is not None:
        ms = sorted((m for m in ms if min(abs(near - m.start()), abs(near - m.end())) <= limit),
                    key=lambda m: min(abs(near - m.start()), abs(near - m.end())))
    m = ms[0] if ms else None
    if not m:
        return None
    try:
        v = Decimal(m.group(1).replace(",", ""))
    except InvalidOperation:
        return None
    u = m.group(2).lower()
    for rx, unit, k in _UNIT:
        if re.fullmatch(rx, u, re.I):
            return v * k, unit
    return None


def action_of(text: str) -> str | None:
    if REPAIR_ONLY.search(text or ""):
        return "repair"  # "can be dried in place, no replacement needed": the explicit word wins over "replacement"
    return "replace" if REPLACE.search(text or "") else None


# ---------------------------------------------------------------- mentions
@dataclass
class Mention:
    kind: str  # damage_item | estimate_line | report | caption
    document_id: str | None
    doc_type: str | None
    text: str
    page: int | None = None
    lines: list[str] = field(default_factory=list)
    bbox: list | None = None
    area: str | None = None
    area_label: str | None = None
    component: str | None = None
    side: str | None = None
    damage: tuple[str, ...] = ()
    present: bool = True
    extent: tuple[str, ...] = ()
    severity: int | None = None
    quantity: tuple[Decimal, str] | None = None
    action: str | None = None
    photos: list[str] = field(default_factory=list)  # photo groups (their checked copy's id) the text describes
    output_id: str | None = None
    label: str | None = None  # the inventory id, the estimate line code, or the photo numbers a sentence cites
    area_from: str = "own"  # own | sentence before | only area | none

    @property
    def topic(self) -> tuple:
        return self.area, self.component, self.side

    def refs(self) -> list[dict]:
        r = {"document_id": self.document_id, "page": self.page, "bbox": self.bbox, "lines": self.lines,
             "output_id": self.output_id}
        return [{k: v for k, v in r.items() if v not in (None, [], "")}] if self.document_id else []


def _claims_by_damage(claims: list[pc.Claim]) -> dict[tuple, dict]:
    """claims_from_text's claims, gathered per (component, damage): the extent, severity and count said about it."""
    out: dict[tuple, dict] = {}
    for c in claims:
        if c.attribute == "damage":
            out.setdefault((c.component, c.damage), {"quote": c.quote})
    for c in claims:
        k = (c.component, c.damage)
        if k in out and c.attribute == "extent":
            out[k]["extent"] = tuple(c.asserted.split("|"))
        elif k in out and c.attribute == "severity":
            out[k]["severity"] = int(c.asserted)
    return out


def _negated(sent: str) -> list[tuple[int, tuple[str, ...]]]:
    """The damage a sentence says is not there ("no visible mould", "free of cracks"): (position, damage types)."""
    out = []
    for a, _, dtypes in pc._hits(pc._DMG, sent):
        if pc._negated(sent, a):
            out.append((a, tuple(dtypes)))
    return out


_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])|\n+")  # ";" keeps "...stained; they can be cleaned" one sentence
PRONOUN = re.compile(r"^\s*(?:it|they|them|these|those|this|both|each|all|most|some|several|many|none|one)\b(?:\s+of"
                     r"\s+(?:them|these|those|it))?", re.I)


def sentences(text: str) -> list[tuple[int, int]]:
    out, start = [], 0
    for m in _SENT.finditer(text or ""):
        if m.start() > start:
            out.append((start, m.start()))
        start = m.end()
    if start < len(text or ""):
        out.append((start, len(text)))
    return out


@dataclass
class Context:
    """What a sentence leaves for the next one in its paragraph: the area it named, and its one component."""
    area: tuple[str, str] | None = None
    component: str | None = None
    side: str | None = None


def sentence_mentions(sent: str, base: dict, ctx: Context | None = None) -> tuple[list[Mention], Context]:
    """The mentions one sentence makes, and the context it leaves for the next sentence of its paragraph. A sentence
    that names no area takes the one before; one that starts "They…" or "Most of them…" takes the component before."""
    ctx = ctx or Context()
    spans = areas_in(sent)
    masked = _mask(sent, spans)
    claims = pc.claims_from_text(masked)
    by_dmg = _claims_by_damage(claims)
    comps = [c for c in claims if c.attribute == "component"]
    neg = _negated(masked)
    act = action_of(sent)
    side = side_of(sent)
    quote = sent.strip()[:MAX_QUOTE]
    back = bool(PRONOUN.match(masked)) and ctx.component is not None
    named = list(dict.fromkeys(c.component for c in claims if c.component))
    nxt = Context((spans[-1][2], spans[-1][3]) if spans else ctx.area,
                  named[0] if len(named) == 1 else (ctx.component if back and not named else None),
                  side or (ctx.side if back and not named else None))
    if not by_dmg and not neg and not pc._hits(pc._SEV, masked) and not (act and (comps or back)):
        return [], nxt
    carried = ctx.area

    def where(pos: int) -> tuple[str | None, str | None, str]:
        if spans:
            s = min(spans, key=lambda h: min(abs(pos - h[0]), abs(pos - h[1])))
            return s[2], s[3], "own"
        if carried:
            return carried[0], carried[1], "sentence before"
        return None, None, "none"

    def part(comp: str | None) -> tuple[str | None, str | None]:
        """The component, or the one of the sentence before for "They…"; and its wall side."""
        if comp is None and back:
            return ctx.component, ctx.side if ctx.component in ("wall", "exterior") else None
        return comp, (side or (ctx.side if back else None)) if comp in ("wall", "exterior") else None

    out: list[Mention] = []
    comp_hits = pc._hits(pc._COMP, masked)
    parts = [h for h in comp_hits if h[2] != pc.MATERIAL]
    comp_hits = parts if parts else [(a, b, "wall") for a, b, _ in comp_hits]  # drywall alone: the wall
    dmg_hits = [h for h in pc._hits(pc._DMG, masked) if not pc._negated(masked, h[0])]
    made: set[tuple] = set()
    for i, (a, b, dtypes) in enumerate(dmg_hits):
        said = next((v for (c, d), v in by_dmg.items() if d == tuple(dtypes)), {})
        nxt_dmg = dmg_hits[i + 1][0] if i + 1 < len(dmg_hits) else len(masked)
        prev_dmg = dmg_hits[i - 1][1] if i else 0
        listed = _listed(masked, b, nxt_dmg, after=True) or _listed(masked, prev_dmg, a, after=False)
        if not listed:
            near = pc._nearest(comp_hits, a, 80)
            q = _quantity_of(masked, near, comp_hits) if near else quantity(sent, a)
            listed = [(near, q)]
        area, label, how = where(a)
        for comp, q in listed:
            comp, sd = part(comp)
            if (comp, tuple(dtypes)) in made:
                continue
            made.add((comp, tuple(dtypes)))
            out.append(Mention(**base, text=quote, area=area, area_label=label, component=comp, side=sd,
                               damage=tuple(dtypes), extent=said.get("extent", ()), severity=said.get("severity"),
                               quantity=q, action=act, area_from=how))
    if not dmg_hits:  # "The cabinets were destroyed": how bad, with no damage word (any damage type)
        for a, _, sev in pc._hits(pc._SEV, masked):
            area, label, how = where(a)
            comp, sd = part(pc._nearest(comp_hits, a, 80))
            if comp and (comp, ()) not in made:
                made.add((comp, ()))
                out.append(Mention(**base, text=quote, area=area, area_label=label, component=comp, side=sd,
                                   severity=sev, action=act, area_from=how))
    for pos, dtypes in neg:
        area, label, how = where(pos)
        comp, sd = part(pc._nearest(comp_hits, pos, 80))
        out.append(Mention(**base, text=quote, area=area, area_label=label, component=comp, side=sd, damage=dtypes,
                           present=False, area_from=how))
    if act and not by_dmg:  # "Replace the stockroom ceiling tiles." says what is to be done, with no damage word
        for comp in dict.fromkeys([c.component for c in comps] or [None]):
            area, label, how = where(0)
            comp, sd = part(comp)
            if comp:
                out.append(Mention(**base, text=quote, area=area, area_label=label, component=comp, side=sd,
                                   action=act, area_from=how))
    return out, nxt


_CLAUSE = re.compile(r"[.;:!?()]|\b(?:which|that|while|but|because|where|although|whereas)\b", re.I)
_JOIN = re.compile(r"(?<!\d),(?!\d)|\band\b|\bor\b|&|/")  # "1,200 SF" is one number


def _component_of(piece: str) -> str | None:
    hits = pc._hits(pc._COMP, piece)
    parts = [h for h in hits if h[2] != pc.MATERIAL]
    if parts:
        return parts[0][2]
    return "wall" if hits else None  # "drywall" listed on its own: the walls


def _listed(masked: str, start: int, end: int, *, after: bool) -> list[tuple[str, tuple | None]]:
    """The parts listed next to a damage word in its clause, each with its own quantity: "soaking drywall, ceiling
    tiles and 1,200 SF of LVP flooring" wets three parts, and the 1,200 SF is the flooring's. Empty unless at least
    two parts are listed (one part is the nearest-component rule's)."""
    seg = masked[start:end]
    if after:
        stop = _CLAUSE.search(seg)
        seg = seg[:stop.start()] if stop else seg
        pieces = _JOIN.split(seg[:160])
    else:
        stops = list(_CLAUSE.finditer(seg))
        seg = seg[stops[-1].end():] if stops else seg
        pieces = list(reversed(_JOIN.split(seg[-160:])))
    out: list[tuple[str, tuple | None]] = []
    for piece in pieces:
        comp = _component_of(piece)
        if comp is None:
            if out or piece.strip():
                break  # the list ended
            continue
        out.append((comp, quantity(piece)))
    return out if len(out) >= 2 else []


def _quantity_of(masked: str, comp: str, comp_hits) -> tuple | None:
    """The quantity whose nearest component is `comp` ("640 SF of ceiling tile and 200 LF of baseboard")."""
    for m in QTY.finditer(masked):
        follows = [h for h in comp_hits if 0 <= h[0] - m.end() <= 25]  # "200 LF of swollen baseboard"
        near = follows[0] if follows else min(comp_hits, key=lambda h: min(abs(m.start() - h[1]), abs(m.end() - h[0])),
                                               default=None)
        if near and near[2] == comp:
            return quantity(m.group(0))
    return None


def text_mentions(text: str, base: dict) -> list[Mention]:
    """Mentions of a text (a caption, or a page's text): a sentence passes its area, and its one component, to the next
    sentence of its paragraph."""
    out: list[Mention] = []
    ctx = Context()
    prev_end = 0
    for a, b in sentences(text):
        if "\n" in text[prev_end:a]:
            ctx = Context()  # a new paragraph: nothing carries over
        ms, ctx = sentence_mentions(text[a:b], base, ctx)
        out += ms
        prev_end = b
    return out


def page_mentions(lines: list[dict], base: dict, photos_of=None) -> list[Mention]:
    """The mentions of one page's lines (a report page): sentence by sentence, each sentence passing its area and its
    one component to the next sentence of its paragraph. `photos_of(line ids)`: the photos a sentence describes."""
    text, spans = ev._page_text(lines)
    out: list[Mention] = []
    ctx, prev_end = Context(), 0
    for a, b in sentences(text):
        if NEWLINE in text[prev_end:a]:
            ctx = Context()  # a new paragraph
        prev_end = b
        sent = text[a:b]
        used = [ln for s0, s1, ln in spans if s0 < b and s1 > a]
        ids = {ln["id"] for ln in used}
        full ={**base, "lines": [ln["id"] for ln in used], "bbox": ev._union([ln.get("bbox") for ln in used]),
                "photos": list(dict.fromkeys(photos_of(ids) if photos_of else [])),
                "label": ", ".join(dict.fromkeys(k for k, _, _ in ev.refs_in(sent))) or None}
        ms, ctx = sentence_mentions(sent, full, ctx)
        out += ms
    return out


def row_mentions(values: dict, base: dict) -> list[Mention]:
    """An inventory row: its location column gives the area, its other columns the damage."""
    text = ev._row_text(values)
    if not text:
        return []
    loc = str(values.get("location") or "")
    area, label = area_of_location(loc)
    side = side_of(loc) or side_of(str(values.get("component") or ""))
    q = quantity(str(values.get("measured") or ""))
    claims = pc.claims_from_text(text)
    by_dmg = _claims_by_damage(claims)
    shown = f"{values.get('id') or ''} {loc}: {text}".strip(" :")
    out = []
    for (comp, dtypes), v in by_dmg.items():
        out.append(Mention(**base, text=shown[:MAX_QUOTE], area=area, area_label=label or None, component=comp,
                           side=side if comp in ("wall", "exterior") else None, damage=dtypes,
                           extent=v.get("extent", ()), severity=v.get("severity"), quantity=q,
                           area_from="own" if area else "none"))
    return out


def line_mention(cells: dict, area: tuple[str, str] | None, base: dict) -> Mention | None:
    """An estimate line: the work it prices (its action) on a component, in the room printed above it."""
    desc = str(cells.get("description") or "").strip()
    if not desc:
        return None
    claims = pc.claims_from_text(desc)
    comp = next((c.component for c in claims if c.component), None)
    act = action_of(desc)
    dmg = next((c.damage for c in claims if c.attribute == "damage"), ())
    if not comp or not (act or dmg):
        return None
    shown = f"{cells.get('code') or ''} {desc}".strip()
    kw = {**base, "label": str(cells.get("code") or "") or base.get("label")}
    return Mention(**kw, text=shown[:MAX_QUOTE], area=area[0] if area else None, area_label=area[1] if area else None,
                   component=comp, side=side_of(desc) if comp in ("wall", "exterior") else None, damage=dmg,
                   action=act, area_from="own" if area else "none")


_MONEY = re.compile(r"\$?\d[\d,]*\.\d{2}\b")
_HEADING = re.compile(r"^\s*(?:room|area|location)\s*[:#-]\s*", re.I)


def heading_area(text: str) -> tuple[str, str] | None:
    """A line that is a room heading of an estimate ("Stockroom", "Room: Sales Floor", "Office  Height: 9'")."""
    t = _HEADING.sub("", text or "")
    t = re.split(r"\s{2,}|\b(?:height|ceiling height|perimeter|area|sf walls|sf floor)\b\s*[:\d]", t, flags=re.I)[0].strip()
    if not t or len(t) > 48 or _MONEY.search(text or ""):
        return None
    hits = areas_in(t)
    if hits and hits[0][0] <= 2 and hits[0][1] >= len(t) - 2:
        return hits[0][2], hits[0][3]
    return None


# ---------------------------------------------------------------- reading the claim
def _pages(db: Session, doc_ids: set[str]) -> dict[tuple[str, int], list[dict]]:
    out: dict[tuple[str, int], list[dict]] = {}
    for p in db.scalars(select(Page).where(Page.document_id.in_(doc_ids))):
        out[(p.document_id, p.number)] = [ln for ln in (p.lines or []) if ln.get("id")]
    return out


def collect(db: Session, claim_id: str) -> tuple[list[Mention], dict]:
    """Every mention in the claim file, with the photos each text describes (evidence.index, stored hashes only)."""
    ix = ev.index(db, claim_id)
    photo_of_text: dict[tuple, list[str]] = {}
    photo_lines: dict[tuple, list[tuple[set, str]]] = {}  # (document, page) -> (the lines of a text about a photo, photo)
    for g in ix.groups:
        for t in g.texts:
            k = (t.kind, t.output_id) if t.kind == "damage_item" else (t.kind, t.document_id, t.page, t.text)
            photo_of_text.setdefault(k, []).append(g.primary.id)
            if t.kind == "report" and t.lines:
                photo_lines.setdefault((t.document_id, t.page), []).append((set(t.lines), g.primary.id))
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == claim_id))}
    out: list[Mention] = []
    table_lines: set[tuple[str, int, str]] = set()

    # inventory rows
    for r in facts.rows(db, claim_id, "adjuster_report", "damage_items"):
        v = {k: (x or {}).get("value") if isinstance(x, dict) else x for k, x in (r.get("cells") or {}).items()}
        refs = r.get("refs") or []
        ref = refs[0] if refs else {}
        lines = [lid for x in refs for lid in x.get("lines") or []]
        for x in refs:
            for lid in x.get("lines") or []:
                table_lines.add((x.get("document_id"), x.get("page"), lid))
        base = {"kind": "damage_item", "document_id": r["document_id"], "doc_type": "adjuster_report",
                "page": ref.get("page"), "lines": lines, "bbox": ev._union([x.get("bbox") for x in refs]),
                "output_id": r["output_id"], "label": str(v.get("id") or "") or None,
                "photos": photo_of_text.get(("damage_item", r["output_id"]), [])}
        out += row_mentions(v, base)

    # estimate lines, in the room printed above each row
    rows = facts.rows(db, claim_id, "estimate", "line_items")
    ref_docs = {x.get("document_id") for r in rows for x in r.get("refs") or []} - {None}
    ref_docs |= {docs[i].parent_id for i in ref_docs if i in docs and docs[i].parent_id}
    pages = _pages(db, ref_docs) if ref_docs else {}
    heads: dict[tuple[str, int], list[tuple[float, tuple[str, str]]]] = {}
    for (did, n), lines in pages.items():
        heads[(did, n)] = sorted((float((ln.get("bbox") or [0, 0, 0, 0])[1]), h) for ln in lines
                                 for h in [heading_area(ln.get("text") or "")] if h)
    for r in rows:
        refs = r.get("refs") or []
        ref = refs[0] if refs else {}
        did, n = ref.get("document_id"), ref.get("page")
        for x in refs:
            for lid in x.get("lines") or []:
                table_lines.add((x.get("document_id"), x.get("page"), lid))
        top = float((ref.get("bbox") or [0, 0, 0, 0])[1])
        cands = heads.get((did, n)) or heads.get(((docs.get(did).parent_id if docs.get(did) else None), n)) or []
        above = [h for y, h in cands if y < top - 0.002]
        cells = {k: (x or {}).get("value") if isinstance(x, dict) else x for k, x in (r.get("cells") or {}).items()}
        m = line_mention(cells, above[-1] if above else None,
                         {"kind": "estimate_line", "document_id": r["document_id"], "doc_type": "estimate",
                          "page": n, "lines": [lid for x in refs for lid in x.get("lines") or []],
                          "bbox": ev._union([x.get("bbox") for x in refs]), "output_id": r["output_id"]})
        if m:
            out.append(m)

    # report sentences (the inventory table's own lines are read as rows above) and captions
    parts: dict[str, list[Document]] = {}
    for f in docs.values():
        if f.status in ev.INACTIVE or f.is_segment or f.kind == "image":
            continue
        for p in f.pages:
            holder = ev._holder(db, f, p.number, parts)
            if holder.effective_type not in TEXT_TYPES:
                continue
            lines = [ln for ln in (p.lines or []) if ln.get("id") and (f.id, p.number, ln["id"]) not in table_lines
                     and (holder.id, p.number, ln["id"]) not in table_lines]
            links = photo_lines.get((holder.id, p.number), [])
            out += page_mentions(lines, {"kind": "report", "document_id": holder.id, "doc_type": holder.effective_type,
                                         "page": p.number}, lambda ids, links=links: [ph for ls, ph in links if ls & ids])
    for g in ix.groups:
        for t in g.texts:
            if t.kind != "caption":
                continue
            holder = docs.get(t.document_id)
            base = {"kind": "caption", "document_id": t.document_id,
                    "doc_type": holder.effective_type if holder else None, "page": t.page, "lines": t.lines,
                    "bbox": t.bbox, "photos": photo_of_text.get(("caption", t.document_id, t.page, t.text), [])}
            out += text_mentions(t.text, base)
    return out, {"photos": ix.stats.get("distinct", 0)}


# ---------------------------------------------------------------- grouping and comparing
@dataclass
class Topic:
    key: tuple
    mentions: list[Mention] = field(default_factory=list)
    photo: str | None = None  # a photo's own group: the texts that describe that one picture

    @property
    def documents(self) -> set[str]:
        return {m.document_id for m in self.mentions if m.document_id}


def group(mentions: list[Mention]) -> list[Topic]:
    """By area, component and side. No area: the component's only area, else a group of its own. No side: the area and
    component's only side. The texts about one photo also form the photo's group."""
    sides: dict[tuple, set] = {}
    areas: dict[tuple, set] = {}
    for m in mentions:
        if m.area is None and m.component in OUTSIDE:  # the roof and the elevations are one area: the outside
            m.area, m.area_label, m.area_from = "exterior", "Exterior", "outside part"
    for m in mentions:
        if m.component and m.area:
            areas.setdefault((m.component, m.side), set()).add(m.area)
            areas.setdefault((m.component, None), set()).add(m.area)
            sides.setdefault((m.area, m.component), set()).add(m.side)
    topics: dict[tuple, Topic] = {}
    for m in mentions:
        if m.area is None and m.component:
            only = areas.get((m.component, m.side)) or set()
            if len(only) == 1:
                m.area = next(iter(only))
                m.area_from = "only area"
        if m.side is None and m.area and m.component:
            known = (sides.get((m.area, m.component)) or set()) - {None}
            if len(known) == 1:
                m.side = next(iter(known))
        key = m.topic
        topics.setdefault(key, Topic(key)).mentions.append(m)
    # "No mould was observed in the stockroom" holds for every part of the stockroom
    for m in mentions:
        if not m.present and m.component is None and m.area:
            for t in topics.values():
                if t.key[0] == m.area and t.key[1] is not None and m not in t.mentions:
                    t.mentions.append(m)
    by_photo: dict[str, Topic] = {}
    for m in mentions:
        for p in m.photos:
            by_photo.setdefault(p, Topic(("photo", p), photo=p)).mentions.append(m)
    return list(topics.values()) + [t for t in by_photo.values() if len(t.documents) > 1]


def _ext_gap(a: tuple[str, ...], b: tuple[str, ...]) -> int | None:
    order = {k: i for i, k in enumerate(pc.EXTENT_BINS)}
    ia, ib = [order[x] for x in a if x in order], [order[x] for x in b if x in order]
    if not ia or not ib:
        return None
    return min(abs(x - y) for x in ia for y in ib)


def _ext_text(e: tuple[str, ...]) -> str:
    return " or ".join(pc.EXTENT_TEXT.get(x, x) for x in e)


def _overlap(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    return not a or not b or bool(set(a) & set(b))


def _comparable(a: Mention, b: Mention, t: Topic) -> bool:
    if a.document_id == b.document_id:
        return False
    if t.photo:  # texts about one photo: the same part of it
        return a.component == b.component or a.component is None or b.component is None
    return a.area is not None  # a group with no area is compared only through its photos


def differences(t: Topic) -> list[dict]:
    out: list[dict] = []
    ms = t.mentions
    for i, a in enumerate(ms):
        for b in ms[i + 1:]:
            if not _comparable(a, b, t):
                continue
            same_damage = _overlap(a.damage, b.damage)
            if a.present and b.present and same_damage and a.extent and b.extent:
                gap = _ext_gap(a.extent, b.extent)
                if gap is not None and gap >= EXTENT_STEPS:
                    out.append({"kind": "extent", "a": a, "b": b, "a_says": _ext_text(a.extent),
                                "b_says": _ext_text(b.extent), "steps": gap})
            if a.present and b.present and same_damage and a.severity is not None and b.severity is not None:
                if abs(a.severity - b.severity) >= SEVERITY_STEPS:
                    out.append({"kind": "severity", "a": a, "b": b, "a_says": pc.SEVERITY_TEXT[a.severity],
                                "b_says": pc.SEVERITY_TEXT[b.severity], "steps": abs(a.severity - b.severity)})
            if a.present != b.present:
                # the same damage word family on both sides: "stains" (water or soot) against "no soot" is no conflict,
                # and neither is "water damage" against "no mould"
                yes, no = (a, b) if a.present else (b, a)
                if (yes.damage and yes.damage == no.damage and not set(yes.damage) & TRANSIENT
                        and (no.component is None or yes.component == no.component)):
                    out.append({"kind": "presence", "a": yes, "b": no,
                                "a_says": "present: " + pc.asserted_text("damage", "|".join(yes.damage)),
                                "b_says": "not there"})
            if {a.action, b.action} == {"replace", "repair"} and a.present and b.present:
                rep, fix = (a, b) if a.action == "replace" else (b, a)
                out.append({"kind": "action", "a": rep, "b": fix, "a_says": "replace", "b_says": "repair, clean or dry"})
            if (a.quantity and b.quantity and a.quantity[1] == b.quantity[1] and "estimate_line" not in (a.kind, b.kind)
                    and a.present and b.present and same_damage):
                hi, lo = max(a.quantity[0], b.quantity[0]), min(a.quantity[0], b.quantity[0])
                if hi > 0 and (hi - lo) / hi > QTY_GAP:
                    out.append({"kind": "quantity", "a": a, "b": b, "a_says": f"{_num(a.quantity[0])} {a.quantity[1]}",
                                "b_says": f"{_num(b.quantity[0])} {b.quantity[1]}",
                                "gap_pct": int((hi - lo) / hi * 100)})
    return out


def _num(x: Decimal) -> str:
    s = format(x.normalize(), "f")
    return f"{int(x):,}" if x == x.to_integral_value() else s


# ---------------------------------------------------------------- the screen and the rule
def _photo_results(db: Session, claim_id: str) -> list[dict]:
    """The photo checks of the claim's statements: claims-v2 rows under PHOTO_CHECK=v5, photo-v4 rows otherwise (the
    same rows the photo panel and the EVD.text_photo rule read)."""
    from app.config import settings
    from app.vision import claim_reader as cr

    v5 = settings.photo_check == "v5"
    q = select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "photo_claim",
                               AIOutput.review_status != "superseded")
    return [{"photo": o.document_id, "id": o.id, **(o.content or {}), "review_status": o.review_status}
            for o in db.scalars(q) if ((o.content or {}).get("version") == cr.VERSION) == v5]


def _doubtful(r: dict) -> bool:
    """A photo result shown as a difference: under claims-v2 a flagged statement only ("Photo differs"; never
    "Partly", never one photo of a statement read as a set, and never a flag a reviewer marked "Not an issue", as the
    EVD.text_photo rule and the review queue)."""
    from app.vision import claim_reader as cr

    if r.get("version") == cr.VERSION:
        return bool(r.get("flag")) and r.get("review_status") != "rejected"
    return r.get("verdict") in ("not_supported", "partly_supported")


def _results_for(m: Mention, results: list[dict]) -> list[dict]:
    from app.vision import claim_reader as cr

    out = []
    for r in results:
        s = r.get("source") or {}
        if s.get("document_id") != m.document_id or s.get("page") != m.page:
            continue
        if (m.kind == "damage_item" or s.get("kind") == "damage_item") and s.get("output_id") != m.output_id:
            continue  # an inventory row's claims are that row's alone: its refs often carry no line ids
        if m.lines and s.get("lines") and not set(m.lines) & set(s.get("lines")):
            continue
        if r.get("component") and m.component and r["component"] != m.component:
            continue
        v5 = r.get("version") == cr.VERSION
        out.append({"photo": r["photo"], "output_id": r["id"], "attribute": r.get("attribute"),
                    "says": r.get("says") or pc.asserted_text(r.get("attribute") or "", str(r.get("asserted") or "")),
                    "verdict": r.get("verdict"), "observed": r.get("observed"), "doubtful": _doubtful(r),
                    # claims-v2: whether this verdict is a flag, and whether the photo is one of a set read together
                    # (its own "not_supported" then says only what it shows; the set has the verdict). None: photo-v4
                    "flag": bool(r.get("flag")) if v5 else None,
                    "in_set": (bool(r.get("set_key")) and r.get("scope") != "each") if v5 else None,
                    "review_status": r.get("review_status")})
    return out


def _label(m: Mention) -> dict:
    return {"area": m.area_label or m.area, "component": pc.COMPONENT_LABEL.get(m.component or "", m.component),
            "side": m.side}


def damage_words(damage: tuple[str, ...]) -> list[str]:
    """What a statement's damage word says, for people: the first reading of its word family ("stains" are staining,
    though a photo check also accepts soot staining for them), and "water damage" for the whole water family. The
    comparisons keep every type of the family (Mention.damage)."""
    if not damage:
        return []
    if tuple(damage) == pc.WATER:
        return ["water damage"]
    return [pc.DAMAGE_LABEL.get(damage[0], damage[0])]


def statement_view(m: Mention, names: dict[str, str], results: list[dict]) -> dict:
    return {"document_id": m.document_id, "document": names.get(m.document_id or "", m.document_id),
            "doc_type": m.doc_type, "doc_type_label": DOC_LABELS.get(m.doc_type or "", m.doc_type), "kind": m.kind,
            "says": m.text, "label": m.label, "present": m.present,
            "damage": damage_words(m.damage),
            "extent": _ext_text(m.extent) if m.extent else None,
            "severity": pc.SEVERITY_TEXT.get(m.severity) if m.severity is not None else None,
            "quantity": f"{_num(m.quantity[0])} {m.quantity[1]}" if m.quantity else None, "action": m.action,
            "area_from": m.area_from, "photos": m.photos, "photo_results": _results_for(m, results), "refs": m.refs(),
            **{f"where_{k}": v for k, v in _label(m).items()}}


def _title(t: Topic, mentions: list[Mention]) -> str:
    if t.photo:
        return "Texts about one photo"
    area, comp, side = t.key
    first = next((m for m in mentions if m.area_label), None)
    a = (first.area_label if first else area) or "Area not named"
    c = pc.COMPONENT_LABEL.get(comp or "", comp or "damage")
    return f"{a[:1].upper() + a[1:]}: {(side + ' ') if side else ''}{c}"


def build(db: Session, claim_id: str) -> dict:
    """The Descriptions screen: one card per area and component (and per photo whose texts come from several files),
    with what each document says and where they differ."""
    t0 = time.time()
    mentions, info = collect(db, claim_id)
    topics = group(mentions)
    names = {d.id: d.filename for d in db.scalars(select(Document).where(Document.claim_id == claim_id))}
    results = _photo_results(db, claim_id)
    cards = []
    seen: set[tuple] = set()  # a difference shows once: on its area's card, else on its photo's
    for t in sorted(topics, key=lambda t: t.photo is not None):
        diffs = differences(t)
        doubtful = [r for m in t.mentions for r in _results_for(m, results) if r["doubtful"]]
        if len(t.documents) < 2 and not doubtful:
            continue
        idx = {id(m): i for i, m in enumerate(t.mentions)}
        rows = []
        for d in diffs:
            k = (d["kind"], *sorted((id(d["a"]), id(d["b"]))))
            if k not in seen:
                seen.add(k)
                rows.append({"kind": d["kind"], "a": idx[id(d["a"])], "b": idx[id(d["b"])], "a_says": d["a_says"],
                             "b_says": d["b_says"], **{x: d[x] for x in ("steps", "gap_pct") if x in d}})
        for r in doubtful:
            if ("photo", r["output_id"]) not in seen:
                seen.add(("photo", r["output_id"]))
                rows.append({"kind": "photo", "photo": r["photo"], "output_id": r["output_id"], "a_says": r["says"],
                             "b_says": r.get("observed") or r["verdict"], "verdict": r["verdict"]})
        cards.append({"key": "|".join(str(x or "") for x in t.key), "title": _title(t, t.mentions),
                      "area": t.key[0] if not t.photo else None, "component": t.key[1] if not t.photo else None,
                      "side": t.key[2] if not t.photo else None, "photo": t.photo,
                      "documents": len(t.documents), "statements": [statement_view(m, names, results) for m in t.mentions],
                      "differences": rows, "result": "differs" if rows else "consistent"})
    cards.sort(key=lambda c: (c["result"] != "differs", c["photo"] is not None, c["title"]))
    kinds: dict[str, int] = {}
    for c in cards:
        for d in c["differences"]:
            kinds[d["kind"]] = kinds.get(d["kind"], 0) + 1
    by_kind: dict[str, int] = {}
    for m in mentions:
        by_kind[m.kind] = by_kind.get(m.kind, 0) + 1
    return {"version": VERSION, "cards": cards,
            "stats": {"mentions": len(mentions), "mentions_by_kind": by_kind, "cards": len(cards),
                      "differing": sum(c["result"] == "differs" for c in cards), "differences": kinds,
                      "no_area": sum(m.area is None for m in mentions), "photos": info.get("photos", 0),
                      "seconds": round(time.time() - t0, 3)}}
