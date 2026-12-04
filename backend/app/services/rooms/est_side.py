"""rooms-v1, the estimate read on its own: each line's room, work, items, quantity, coats and amount, and each room's
printed size. Nothing here reads the adjuster report or asks a model.

A line's room, in this order:
1. its room cell, when that names a room (align.is_room): CLM-78500 prints one on every line. Where the estimate prints
   each room in the cell before its height (Xactimate), that printed room wins over a cell naming another room: the
   model that reads the rows can take a floor-plan sketch's label for a row's room ("Hall" beside the Master Bedroom,
   "Mech CLST" in Hall 2's sketch, CLM-90010). A cell naming a subroom printed under the room keeps the cell;
2. the room printed above it, read in page order. Some estimates fill the room cell with the trade section
   ("ROUGH ITEMS") or a fragment ("hour"), and print the room as a heading (CLM-90009, CLM-90013). Xactimate prints
   the room in the cell before its height ("... | Entry/Foyer | Height: 8' 9\""), carries it on with
   "CONTINUED - Entry/Foyer" and closes it with "Totals: Entry/Foyer". A room also ends at the next room, a section
   heading that is no room ("WATER MITIGATION"), a level ("Main Level") or a group ("Unit 602 - Source Unit");
3. the room a totals line names ("Totals: Kitchen") for the lines above it that had none.
Otherwise the line has no room, and the room checks leave it out (they say how many).

Rooms in two units or groups of one estimate are two rooms ("Unit 602" and "Unit 502" each have an Entry/Foyer): the
group heading Xactimate prints above a level ("Unit 602 - Source Unit" / "Main Level") qualifies the rooms under it."""
from __future__ import annotations

import collections
import dataclasses
import re
from decimal import Decimal, InvalidOperation

from app.services import billing
from app.services.rooms import align
from app.services.rules import estimate as est

VERSION = "rooms-est-4"  # 2: a printed "Room | Height:" heading wins over a room cell naming another room
# 3: "no primer" seals nothing; a carpet's underlay is its pad; steam or hot-water extraction is cleaning; a coats count
# written on the paint ("3 coats paint", "paint w/ 3 coats", "sealer plus 3 coats") is the finish coats
# 4: the pad under a carpet is its pad ("R&R Pad for carpet"); a vanity light is no vanity cabinet (PAD_AND_VANITY);
# paint a line leaves out ("no finish coat", "seal only") is no paint
FAMILY_ORDER = ("replace", "reset", "remove", "install", "repair", "clean", "paint", "seal", "finish", "move", "service",
                "labour", "fee")
SERVICE = frozenset({"treat", "extract", "monitor", "dry", "protect", "haul", "prep"})
_N = r"(\d|one|two|three|four|five|single|double|triple)"
COATS = re.compile(rf"\b{_N}[\s-]*coats?\b|\bcoats?\s*[:=]\s*(\d)\b", re.I)
PER_ACT = re.compile(rf"\b(seal\w*|prime\w*|primer|paint\w*)(?:\s*/\s*prime\w*)?\s*\(\s*{_N}\s*coats?\s*\)", re.I)
# a count written on the paint says the finish coats, on a seal-and-paint line too: "Prime + 3 coats paint",
# "three coats of paint", "3 finish coats", "paint - 3 coats", "paint w/ 3 coats", "sealer plus 3 coats". A count set
# apart at the end of such a line is Xactimate's total, the seal coat included ("Seal/prime then paint (3 coats)")
FINISH_N = re.compile(rf"\b{_N}[\s-]*(?:finish\s+)?coats?\s+(?:of\s+)?(?:finish\s+)?(?:re)?paint\b|"
                      rf"\b{_N}[\s-]*finish\s+coats?\b|"
                      rf"\b(?:re)?paint(?:ed|ing)?\s*(?:[-–:]\s*|w/\s*|with\s+)?{_N}[\s-]*coats?\b", re.I)
SEAL_PLUS = re.compile(rf"\b(?:seal\w*|prime[rd]?|priming)\s+(?:\w+\s+)?(?:plus|\+|and|then|&)\s+{_N}[\s-]*coats?\b",
                       re.I)
COAT_WORDS = {"one": 1, "single": 1, "two": 2, "double": 2, "three": 3, "triple": 3, "four": 4, "five": 5}
TWICE = re.compile(r"\btwice\b|\b2x\b", re.I)
SIZE = re.compile(r"([\d,]+(?:\.\d+)?)\s*SF\s+(Walls\s*(?:&|and)\s*Ceiling|Walls?|Ceiling|Floor)\b", re.I)
TOTALS_NAME = re.compile(r"(?i)^\s*(?:sub-?)?totals?\s*:\s*(?P<name>.*?)(?:\s+\(?-?\$?[\d,]+\.\d{2}\)?)*\s*$")
BEFORE_HEIGHT = re.compile(r"([^|]+?)\s*\|\s*(?:ceiling\s+)?height\s*:", re.I)
LEVEL_LINE = re.compile(r"^\s*(?:continued\s*[-–—:]\s*)?(?:(?:main|upper|lower|ground|basement|first|second|third|top|"
                        r"\d{1,2}(?:st|nd|rd|th))\s+(?:level|floor|stor(?:y|ey))|level\s*#?\s*\d+)\s*$", re.I)
UNIT_LINE = re.compile(r"^\s*(?:unit|suite|apt\.?|apartment|building|bldg\.?)\s*#?\s*[a-z]?\d{1,4}[a-z]?\b.{0,40}$", re.I)
SINGLE_TOTAL = re.compile(r"(?i)^\s*total\s*:")  # a group's or a level's total; a room's is "Totals:"
SUBROOM = re.compile(r"(?i)^\s*sub-?room\b")
CONTINUED_LINE = re.compile(r"(?i)^\s*continued\b|\bcontinued\s*\)?\s*$|^\s*(?:room|area|location)\s*[:#-]")
PROJECT_LEVEL = re.compile(r"(?i)^\s*(?:[a-z]\s*\|\s*)?(?:general conditions|general requirements|project[- ]level\b.*|"
                           r"overhead\b.*|project management|supervision|permits?(?: (?:and|&) fees)?|summary|recap\b.*|"
                           r"administrative\b.*)\s*$")
DIMENSION = re.compile(r"\d+\s*['′’]\s*(?:\d+\s*[\"″”])?\s*[x×]\s*\d+\s*['′’]\s*(?:\d+\s*[\"″”])?"
                       r"|\b\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?\b")
_MONEY = re.compile(r"\$?\d[\d,]*\.\d{2}\b")
# item words both readers mask (adj_side.ITEM_MASK too): the pad under a carpet is the carpet's pad ("R&R Pad for
# carpet", "pad (cushion) under carpet"), and a carpet with its pad is both ("Remove carpet and pad"); a vanity light or
# light bar is a light fixture, no vanity cabinet ("R&R Vanity light fixture", "Vanity lights: 1")
PAD_AND_VANITY = [
    (re.compile(r"\b(?:pad(?:ding)?|cushion)(?:\s*\(\s*(?:pad(?:ding)?|cushion)\s*\))?\s+(?:for|under|beneath|below)\s+"
                r"(?:the\s+)?(?:new\s+)?carpet(?:ing)?\b", re.I), "carpet pad"),
    (re.compile(r"\bcarpet(?:ing)?\s+(?:and|&|\+|w/|with|plus)\s+(?:the\s+)?pad(?:ding)?\b", re.I),
     "carpet and carpet pad"),
    (re.compile(r"\bvanity\s+(?:light\s+)?bars?\b", re.I), "light"),
    (re.compile(r"\bvanity(?=\s+(?:lights?|lighting)\b)", re.I), "")]
# words billing.bills_for reads as an item that are something else on an estimate line: a cleaning or texture grade
# ("Clean floor - Light", "light hand texture") is no light fixture, a toilet paper holder no toilet (CLM-90013)
NOT_ITEM = [(re.compile(r"\blight(?=\s+(?:hand|texture|duty|weight|clean\w*|soil\w*|traffic|use)\b)|(?<=[-–] )light\s*$"
                        r"|\blight\s*(?:/|-|or)\s*heavy\b", re.I), "lite"),
            (re.compile(r"\btoilet (?:paper|tissue) holders?|\btowel (?:bars?|rings?|racks?|hooks?)|\brobe hooks?"
                        r"|\bsoap dish\w*|\bgrab bars?", re.I), "bath accessory"),
            # work the line says it leaves out is no work of the line ("Walls - 3 coats paint, no primer")
            (re.compile(r"\b(?:no|without|w/o|not|excl(?:uding|\.)?)\s+(?:a\s+|any\s+)?(?:primer|priming|prime|sealer|"
                        r"sealant|seal(?:ing|ed)?|stain[- ]?block\w*)\b", re.I), " "),
            # and paint it leaves out: "Apply one coat of primer, no finish coat"; "Paint wall - seal only, 1 coat"
            (re.compile(r"\b(?:no|without|w/o|not|excl(?:uding|\.)?)\s+(?:a\s+|any\s+)?(?:finish\s+)?(?:(?:re)?paint\w*|"
                        r"top\s*-?coats?|finish\s+coats?|colou?r\s+coats?)\b", re.I), " "),
            (re.compile(r"\b(?:re)?paint\w*\b(?=[^.;]*\b(?:seal\w*|prim(?:e|er|ing)|stain[- ]?block\w*)\s+(?:coat\s+)?"
                        r"only\b)", re.I), " "),
            (re.compile(r"\bcarpet\s+underlay\w*", re.I), "carpet pad"),  # a carpet's underlay is its pad
            *PAD_AND_VANITY,
            # steam or hot-water extraction is how a carpet is cleaned; a water extraction is mitigation (a service)
            (re.compile(r"\b(?:steam|hot[- ]water)\s+(?:clean(?:ing)?\s+(?:and\s+|&\s+)?)?extract\w*|\bHWE\b", re.I),
             "steam clean")]


# on a line that seals or paints, a number of finish coats is paint ("primer and 3 finish coats"); a drywall line's
# finish coat is its last coat of mud, and stays the drywall's finish
FINISH_COATS = re.compile(rf"\b{_N}([\s-]*)finish(\s+coats?)\b", re.I)
SEAL_OR_PAINT = re.compile(r"\b(?:seal\w*|prime[rds]?|priming|stain[- ]?block\w*|(?:re)?paint\w*)\b", re.I)


def for_items(description: str | None) -> str:
    """The description as billing should read its items and work (NOT_ITEM); the line keeps its own words."""
    t = str(description or "")
    for rx, to in NOT_ITEM:
        t = rx.sub(to, t)
    if SEAL_OR_PAINT.search(t):
        t = FINISH_COATS.sub(r"\1\2paint\3", t)
    return t


# a paint line's surface, for the coats check: drywall and wallpaper are painted as wall
SURFACE = {"wall": "wall", "drywall": "wall", "wainscot": "wall", "wallpaper": "wall", "drywall_joint": "wall",
           "accent_wall": "accent_wall", "ceiling": "ceiling", "ceiling_tile": "ceiling"}


def op_family(work) -> tuple[str | None, frozenset[str]]:
    """(main family, every family) of a line's work (billing.bills_for): remove + install is "replace" (R&R),
    detach + reset is "reset" (D&R, "Remove and Reset"), install alone (a bare item line, "new") is "install"."""
    w = set(work or ())
    fams: set[str] = set()
    if {"remove", "install"} <= w:
        fams.add("replace")
        w -= {"remove", "install"}
    if w & {"detach", "reset"}:
        fams.add("reset")
        w -= {"detach", "reset"}
    for x in ("remove", "install", "repair", "clean", "paint", "seal", "finish", "move", "labour", "fee"):
        if x in w:
            fams.add(x)
    if w & SERVICE:
        fams.add("service")
    return next((f for f in FAMILY_ORDER if f in fams), None), frozenset(fams)


def _num(x: str) -> int:
    return int(x) if x.isdigit() else COAT_WORDS[x.lower()]


def coats(description: str | None, work) -> dict:
    """{"printed", "finish", "seal_coats", "seal", "paint"}: the coats a line prints and the finish (paint) coats among
    them. Three ways Xactimate words it:
    - per activity: "Seal/prime (1 coat) then paint (2 coats)", "Seal (1 coat) & paint (1 coat)": as printed;
    - one count on a combined line: "Seal/prime then paint the walls twice (3 coats)" is one seal coat and two finish
      coats, "(2 coats)" one and one (the count includes the seal coat), unless the count is written on the paint
      ("Prime + 3 coats paint", "paint w/ 3 coats", "sealer plus 3 coats": three finish coats, FINISH_N);
    - a paint line: "Paint the walls - two coats" is two finish coats.
    A paint line that prints no count has finish None (unknown), unless it says "twice"."""
    t = description or ""
    w = set(work or ())
    seal, paint = "seal" in w, "paint" in w
    per: dict[str, int] = {}
    for m in PER_ACT.finditer(t):
        kind = "paint" if m.group(1).lower().startswith("paint") else "seal"
        per[kind] = per.get(kind, 0) + _num(m.group(2))
    if per:
        finish = per["paint"] if "paint" in per else None if paint else 0 if seal else None
        return {"printed": sum(per.values()), "finish": finish, "seal_coats": per.get("seal"), "seal": seal,
                "paint": paint}
    m = COATS.search(t)
    n = _num(m.group(1) or m.group(2)) if m else None
    finish = seal_coats = None
    if paint:
        on = FINISH_N.search(t) or (SEAL_PLUS.search(t) if seal else None)
        if on is not None:
            finish, seal_coats = _num(next(g for g in on.groups() if g)), 1 if seal else None
        elif n is not None:
            finish, seal_coats = (n - 1, 1) if seal and n >= 2 else (n, None)
        elif TWICE.search(t):
            finish = 2
    elif seal:
        finish, seal_coats = 0, n or 1
    return {"printed": n, "finish": finish, "seal_coats": seal_coats, "seal": seal, "paint": paint}


def sizes_in(text: str | None) -> dict[str, Decimal]:
    """The room sizes a measurement line prints: {"walls", "ceiling", "walls_ceiling", "floor"} in SF."""
    out: dict[str, Decimal] = {}
    for m in SIZE.finditer(text or ""):
        kind = m.group(2).lower()
        key = "walls_ceiling" if "ceiling" in kind and "wall" in kind else "walls" if kind.startswith("wall") else kind
        try:
            out.setdefault(key, Decimal(m.group(1).replace(",", "")))
        except InvalidOperation:
            continue
    return out


def heading_name(text: str | None) -> align.RoomName | None:
    """The room a printed line names on its own: "Kitchen", "KITCHEN", "Room: Kitchen", "CONTINUED - Kitchen",
    "C | KITCHEN", "Bedroom 2  12' x 10'". None for anything else."""
    t = (text or "").strip()
    if not t or _MONEY.search(t) or est.colhdr(t) or est.room_edge(t) or len(t) > 80:
        return None
    t = DIMENSION.sub(" ", t)
    chunks = [c.strip() for c in re.split(r"\s{2,}|\s\|\s|\b(?:height|ceiling height|perimeter)\b\s*:", t, flags=re.I)
              if c and c.strip()]
    chunks = [c for c in chunks if not re.fullmatch(r"[A-Za-z0-9]{1,2}\.?", c)]  # a section letter or number
    return align.name_of(chunks[0]) if len(chunks) == 1 else None


def _anchor(desc: str | None, cited: list[int], flat: list) -> int:
    w = est.words(desc)
    return max(cited, key=lambda i: (len(w & est.words(flat[i][2].get("text"))), -i))


def _shape(text: str | None) -> str:
    return re.sub(r"\d+", "#", (text or "").strip().lower())


def _furniture(pages: dict[int, list[dict]]) -> tuple[set, set]:
    """Header and footer lines repeated across pages (est.sections' rule): never a heading."""
    edge_of = {pn: ls[:est.EDGE_TOP] + ls[-est.EDGE_BOTTOM:] for pn, ls in pages.items()}
    edge = {x.get("id") for ls in edge_of.values() for x in ls}
    seen = collections.Counter(t for ls in edge_of.values() for t in {_shape(x.get("text")) for x in ls})
    return edge, {t for t, n in seen.items() if n >= max(3, 0.3 * len(pages))}


def _short(t: str) -> bool:
    return len(t.split()) <= 8 and not _MONEY.search(t)


def read(v: dict, pages: dict[int, list[dict]] | None) -> dict:
    """The estimate on its own. `v`: a version as est.effective() returns it (corrections applied, lines set aside
    marked `excluded`); `pages`: {page number: printed lines}, or None when the pages are not at hand.

    {"lines": [line], "rooms": {room id: {"name", "labels", "lines", "groups", "sizes", "subrooms" (a subroom is
     printed under it, so its size leaves part of its lines' area out)}}, "basis": {how: n},
     "no_room": [line index], "version"}. Each line: {"i", "key", "output_id", "document_id", "row", "code",
     "description", "refs", "qty", "unit", "total", "acv", "excluded", "cell", "cell_conflict" (the room cell the
     printed heading overrode, else None), "room" (RoomName | None),
     "room_how" ("room cell" | "heading" | "room total" | None), "group", "bills", "op", "ops", "items", "coats",
     "surfaces"}. Amounts stay Decimal."""
    lines_in = v.get("lines") or []
    pages = pages or {}
    flat = [(pn, k, ln) for pn in sorted(pages) for k, ln in enumerate(pages[pn])]
    pos = {ln.get("id"): i for i, (_, _, ln) in enumerate(flat)}
    marks = {i for i, (_, _, ln) in enumerate(flat) if est.colhdr(ln.get("text")) or est.room_edge(ln.get("text"))}
    anchor: dict[int, int] = {}
    own: set[int] = set()
    for j, l in enumerate(lines_in):
        cited = sorted({pos[i] for r in l.get("refs") or [] for i in r.get("lines") or [] if i in pos})
        mine = [i for i in cited if i not in marks] or cited
        if mine:
            anchor[j] = _anchor(l.get("description"), mine, flat)
            own.update(mine)
    at_pos: dict[int, list[int]] = collections.defaultdict(list)
    for j, i in anchor.items():
        at_pos[i].append(j)
    edge, furniture = _furniture(pages) if pages else (set(), set())
    texts = [(ln.get("text") or "").strip() for _, _, ln in flat]
    skip = {i for i, (_, _, ln) in enumerate(flat) if not texts[i] or (ln.get("id") in edge and _shape(texts[i]) in furniture)}

    def next_text(i: int) -> str:
        for k in range(i + 1, min(i + 4, len(flat))):
            if k not in own and k not in skip:
                return texts[k]
        return ""

    def total_label(t: str) -> str:
        m = TOTALS_NAME.match(re.sub(r"\s*\|\s*", "  ", t))
        return (m.group("name") if m else "").strip()

    def before_height(t: str) -> str | None:
        m = BEFORE_HEIGHT.search(t)
        return m.group(1).strip() if m else None

    # Xactimate prints a room's name in the cell before its height. There, a name on a line of its own is a label of
    # the floor-plan sketch ("KITCHEN" inside the living room's sketch, CLM-90013), not a heading; only "CONTINUED -
    # Kitchen" carries a room on. Other estimates print the name on its own line (CLM-78500).
    inline = any((c := before_height(t)) and not SUBROOM.match(c) for i, t in enumerate(texts) if i not in skip)
    # a group (an apartment, a floor's hallway, a building) ends at its "Total: 606" line (a room's is "Totals:"): the
    # rooms above it, back to the previous group's total, are in that group
    group_at: list[str | None] = [None] * len(flat)
    upcoming: str | None = None
    for i in range(len(flat) - 1, -1, -1):
        t = texts[i]
        if i not in skip and SINGLE_TOTAL.match(t):
            label = total_label(t)
            if label and not LEVEL_LINE.match(label) and align.name_of(label) is None:
                upcoming = label
        group_at[i] = upcoming

    heading_room: dict[int, align.RoomName | None] = {}
    total_room: dict[int, align.RoomName] = {}
    sizes: dict[str, dict[str, Decimal]] = {}
    current: align.RoomName | None = None
    unit: tuple[str, str] | None = None  # (as printed, as compared): a unit heading above a level, when no total
    level: str | None = None
    last_name: str | None = None  # the last short line: a measurement line under it gives that room's size
    pending: list[int] = []  # lines since the last room edge with no room: a totals line may name it
    in_subroom = False
    with_subroom: set[str] = set()  # rooms with a subroom under them: their printed size leaves the subroom out
    subroom_keys: dict[str, set[str]] = collections.defaultdict(set)  # room id: the keys of the subrooms printed under it

    def placed(name: align.RoomName | None, i: int) -> align.RoomName | None:
        if name is None:
            return None
        g = align.unit_of(group_at[i]) if group_at[i] else unit[1] if unit else None
        return dataclasses.replace(name, unit=name.unit or g, level=name.level or level)

    for i, (_, _, ln) in enumerate(flat):
        if i in at_pos:
            for j in at_pos[i]:
                heading_room[j] = current
                if current is None:
                    pending.append(j)
            continue
        if i in skip:
            continue
        t = texts[i]
        # a line a row cites but does not sit on (a model's row can cite its room heading or totals line) still
        # names or closes a room; it never closes one as a section heading (it may be part of a description)
        cited = i in own
        if est.TOTALS.match(t):  # a room's totals line closes it ("Totals: Kitchen  1,234.56"); a level's or a group's too
            label = total_label(t)
            name = placed(align.name_of(label), i)
            if name is not None:
                for j in pending:
                    total_room[j] = name
            if unit and label.lower() == unit[0].lower():
                unit = None
            if level and LEVEL_LINE.match(label) and label.lower() == level:
                level = None
            pending, current, last_name = [], None, None
            continue
        if LEVEL_LINE.match(t):
            level = re.sub(r"(?i)^\s*continued\s*[-–—:]\s*", "", t).strip().lower()
            pending, current, last_name = [], None, None
            continue
        if not cited and _short(t) and (UNIT_LINE.match(t) or LEVEL_LINE.match(next_text(i))):
            unit, level = (t, align.unit_of(t) or t.lower()), None  # "Unit 602 - Source Unit", "6th Hallway"
            pending, current, last_name = [], None, None
            continue
        if est.DIMS.search(t):
            cell = before_height(t)
            if cell is not None:
                # a new area: a room, or an area that is no room ("Structural / Ceiling Framing", "Roof"); a
                # subroom ("Subroom: Pantry (3)") is part of the room it sits under, and its sizes are its own
                in_subroom = bool(SUBROOM.match(cell))
                if not in_subroom:
                    current, pending = placed(align.name_of(cell), i), []
                elif current is not None:
                    with_subroom.add(current.id)
                    sub = align.name_of(re.sub(r"\s*\(\d+\)\s*$", "", re.sub(r"(?i)^\s*sub-?room\s*[:#-]?\s*", "", cell)))
                    if sub is not None:
                        subroom_keys[current.id].add(sub.key)
            target = current or placed(align.name_of(last_name) if last_name else None, i)
            if target is not None and not in_subroom:
                for k, x in sizes_in(t).items():
                    sizes.setdefault(target.id, {}).setdefault(k, x)
            continue
        name = placed(heading_name(t), i)
        if name is not None and (not inline or CONTINUED_LINE.match(t)):
            current, pending, last_name = name, [], t
            continue
        if name is not None or cited:
            continue
        if PROJECT_LEVEL.search(t) and _short(t) or (not inline and _short(t) and est.DIMS.search(next_text(i))):
            # a section of the whole estimate ("General Conditions"), or a name line over measurements that is no
            # room: the lines under it have none until the next room. A trade heading inside a room ("ROUGH ITEMS",
            # "FLOORS & CLEANING") keeps the room
            current, pending, last_name = None, [], t
            continue
        if _short(t):
            last_name = t

    out_lines: list[dict] = []
    for j, l in enumerate(lines_in):
        cell = l.get("room")
        cell_name = align.name_of(cell) if cell else None
        printed = heading_room.get(j) if inline else None
        conflict = None
        if cell_name is not None and printed is not None and cell_name.key != printed.key \
                and cell_name.key not in subroom_keys.get(printed.id, ()):
            # the room printed before its height, and closed by its totals line, places the row; the cell was read
            # from somewhere else on the page (a sketch label). The line keeps it as `cell` and says so.
            cell_name, conflict = None, cell
        if cell_name is not None:
            # the cell names the room; the unit or level above it (when the cell has none) still places it
            above = heading_room.get(j) or total_room.get(j)
            room, how = (dataclasses.replace(cell_name, unit=cell_name.unit or above.unit, level=cell_name.level or above.level)
                         if above is not None else cell_name), "room cell"
        elif heading_room.get(j) is not None:
            room, how = heading_room[j], "heading"
        elif j in total_room:
            room, how = total_room[j], "room total"
        else:
            room, how = None, None
        bills = billing.bills_for(for_items(l.get("description")), l.get("code"))
        op, ops = op_family(bills["work"])
        out_lines.append({
            "i": j, "key": est.lkey(l), "output_id": l.get("output_id"), "document_id": l.get("document_id"),
            "row": l.get("row"), "code": l.get("code"), "description": l.get("description"), "refs": l.get("refs") or [],
            "qty": l.get("qty"), "unit": l.get("unit"), "total": l.get("total"), "acv": l.get("acv"),
            "excluded": bool(l.get("excluded")), "cell": cell, "cell_conflict": conflict, "room": room, "room_how": how,
            "group": None,
            "bills": bills, "op": op, "ops": sorted(ops), "items": list(bills["items"]),
            "coats": coats(l.get("description"), bills["work"]),
            "surfaces": sorted({SURFACE[k] for k in bills["items"] if k in SURFACE}),
            "_at": anchor.get(j, len(flat) + (l.get("row") or 0))})

    # a room printed in two places is two groups (the overlap check compares lines within one group)
    occ: collections.Counter = collections.Counter()
    last = None
    for x in sorted(out_lines, key=lambda x: (x["_at"], x["row"] or 0)):
        k = x["room"].id if x["room"] is not None else None
        if k is not None and k != last:
            occ[k] += 1
        x["group"] = f"{k}#{occ[k]}" if k is not None else None
        last = k if k is not None else last
    rooms: dict[str, dict] = {}
    basis: collections.Counter = collections.Counter()
    for x in out_lines:
        x.pop("_at", None)
        basis[x["room_how"] or "none"] += 1
        if x["room"] is None:
            continue
        r = rooms.setdefault(x["room"].id, {"name": x["room"], "labels": [], "lines": [], "groups": [],
                                            "sizes": sizes.get(x["room"].id, {}),
                                            "subrooms": x["room"].id in with_subroom})
        if x["room"].label not in r["labels"]:
            r["labels"].append(x["room"].label)
        r["lines"].append(x["i"])
        if x["group"] not in r["groups"]:
            r["groups"].append(x["group"])
    return {"version": VERSION, "lines": out_lines, "rooms": rooms, "basis": dict(basis),
            "no_room": [x["i"] for x in out_lines if x["room"] is None and not x["excluded"]]}
