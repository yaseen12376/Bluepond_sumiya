"""rooms-v1 room names: which printed names are rooms, the key a room is matched by, and the ladder that pairs a report
room with an estimate room.

The ladder, strongest first: a reviewer's alias; the same name ("Mech Rm" = "Mechanical Room", "Bedroom #2" =
"Bedroom 2"); the report's room is part of a combined estimate room ("Reception" in "Reception & Waiting Room"); the
estimate's room is part of a combined report room. Two estimate rooms on one rung make the pair ambiguous: it is only
suggested. A name that shares only its family word ("Bedroom" vs "Bedroom 2") is suggested too, and no check uses a
suggested pair until a reviewer confirms it."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.services import descriptions as dsc

VERSION = "rooms-align-1"

# room words descriptions.AREA_WORDS does not list (dental and medical suites, offices, homes)
EXTRA = re.compile(r"\b(?:" + "|".join((
    r"operator(?:y|ies)", r"waiting (?:rooms?|areas?)", r"exam(?:ination)?(?: rooms?)?", r"treatment rooms?",
    r"consult(?:ation)? rooms?", r"procedure rooms?", r"sterili[sz]ation(?: rooms?| areas?)?", r"lab(?:oratory|oratories)?",
    r"x-?ray(?: rooms?)?", r"records? rooms?", r"file rooms?", r"copy rooms?", r"mail ?rooms?", r"work ?rooms?",
    r"break areas?", r"lounges?", r"cafeteria", r"locker rooms?", r"changing rooms?", r"dressing rooms?", r"fitting rooms?",
    r"class ?rooms?", r"nurser(?:y|ies)", r"play ?rooms?", r"media rooms?", r"game rooms?", r"bonus rooms?",
    r"rec(?:reation)? rooms?", r"great rooms?", r"sitting rooms?", r"tv rooms?", r"computer rooms?", r"sewing rooms?",
    r"craft rooms?", r"guest rooms?", r"server rooms?", r"data rooms?", r"kitchenettes?", r"wet bar", r"gym", r"workshop",
    r"studio", r"library", r"study", r"loft", r"nook", r"landing", r"atrium", r"vestibule", r"entry", r"entrance",
    r"living(?: areas?)?", r"dining(?: areas?)?", r"storage(?: areas?)?", r"utility", r"mechanical", r"laundry",
    r"walk-?in closets?", r"wic", r"bath", r"bth", r"bdrm", r"bedrm", r"powder", r"hall", r"stairs?", r"foyer",
    r"sales areas?", r"retail areas?", r"private offices?", r"open offices?", r"cubicles?", r"mech", r"clst",
    r"rooms? ?#?\d{1,4}[a-z]?",
)) + r")\b", re.I)
# the room words that are safe in running text: "entry", "study", "utility", "mechanical", "living" and the like
# mean other things in a sentence ("Entry was made through the rear door"), so a sentence or caption names a room
# only with descriptions.AREA_WORDS or these
PROSE_EXTRA = re.compile(r"\b(?:" + "|".join((
    r"operator(?:y|ies)", r"waiting (?:rooms?|areas?)", r"exam(?:ination)? rooms?", r"treatment rooms?",
    r"consult(?:ation)? rooms?", r"procedure rooms?", r"sterili[sz]ation (?:rooms?|areas?)", r"x-?ray rooms?",
    r"records? rooms?", r"file rooms?", r"copy rooms?", r"mail ?rooms?", r"work ?rooms?", r"break areas?",
    r"locker rooms?", r"changing rooms?", r"dressing rooms?", r"fitting rooms?", r"class ?rooms?", r"nurser(?:y|ies)",
    r"play ?rooms?", r"media rooms?", r"game rooms?", r"bonus rooms?", r"rec(?:reation)? rooms?", r"great rooms?",
    r"sitting rooms?", r"tv rooms?", r"guest rooms?", r"kitchenettes?", r"walk-?in closets?", r"living (?:rooms?|areas?)",
    r"dining (?:rooms?|areas?)", r"storage (?:rooms?|areas?)", r"utility (?:rooms?|closets?)", r"mechanical (?:rooms?|closets?)",
    r"entry ?ways?", r"bdrm", r"(?:master |guest |hall |half |full )?bath(?: ?#?\d+)?(?= (?:ceiling|floor|wall|vanity|tub|toilet|sink))",
)) + r")\b", re.I)
UNIT = re.compile(r"\b(?:unit|suite|ste\.?|apt\.?|apartment)\s*#?\s*([a-z]?\d{1,4}[a-z]?)\b", re.I)
LEVEL = re.compile(r"\b(?:(?:main|upper|lower|ground|basement|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|"
                   r"tenth|top|\d{1,2}(?:st|nd|rd|th))\s+(?:level|floor|stor(?:y|ey))|level\s*#?\s*\d+|upstairs|"
                   r"downstairs)\b", re.I)
SKETCH = re.compile(r"\b(\w{3,})\s+\1\b", re.I)  # "Bedroom Bedroom": a floor-plan sketch's label, printed twice
CONTINUED = re.compile(r"\(?\s*\bcont(?:inued|'d|\.|\b)\s*\)?|^\s*(?:room|area|location)\s*[:#-]\s*", re.I)
# words that may stand beside a room word in its name without making it something else
MODIFIER = re.compile(r"\b(?:master|primary|guest|main|front|back|rear|north|south|east|west|left|right|upper|lower|"
                      r"small|large|kids?|children'?s?|boys?|girls?|first|second|third|1st|2nd|3rd|the|a|an|of|off|and|"
                      r"to|at|in|rooms?|areas?|rm|no|number|side|both|all|entire|whole|half|full|common|shared|"
                      r"open|private|new|old)\b", re.I)
NUMBER = re.compile(r"\b\d{1,4}(?:\s*[-–]\s*\d{1,4})?[a-z]?\b|\b(?:one|two|three|four|five|six|seven|eight|nine|ten)\b",
                    re.I)
NUMWORD = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
           "nine": "9", "ten": "10"}
SYN = {"bath": "bathroom", "bth": "bathroom", "bathrm": "bathroom", "bdrm": "bedroom", "bedrm": "bedroom",
       "mstr": "master", "primary": "master", "rm": "room", "clst": "closet", "clos": "closet", "mech": "mechanical",
       "hall": "hallway", "entryway": "entry", "lavatory": "restroom", "operatories": "operatory"}
DROP = {"the", "a", "an", "of", "off", "and", "to", "at", "in", "room", "area", "no", "number", "side"}
_SPLIT = re.compile(r"\s*(?:,|/|&|\+|\band\b)\s*", re.I)
_MONEY = re.compile(r"\$?\d[\d,]*\.\d{2}\b")


@dataclass(frozen=True)
class RoomName:
    label: str  # as printed
    key: str  # the parts' keys, sorted and joined: what two names are compared by
    parts: frozenset[str]  # "reception", "waiting": a combined room's rooms
    unit: str | None = None  # "unit 602", or the estimate's group ("6th hallway"): rooms in two units are two rooms
    level: str | None = None

    @property
    def id(self) -> str:
        """The room within one document: the key, in its unit when it has one ("unit 602 / kitchen")."""
        return f"{self.unit} / {self.key}" if self.unit else self.key

    def view(self) -> dict:
        return {"label": self.label, "key": self.key, "id": self.id, "parts": sorted(self.parts), "unit": self.unit,
                "level": self.level}


def unit_of(label: str | None) -> str | None:
    """The unit a heading names ("Unit 602 - Source Unit" -> "unit 602"), else its words ("6th Hallway")."""
    t = re.sub(r"\s+", " ", str(label or "")).strip()
    u = UNIT.search(t)
    if u:
        return f"unit {u.group(1).lower()}"
    if re.fullmatch(r"#?\s*[a-z]?\d{1,4}[a-z]?", t, re.I):  # an apartment's number alone ("Total: 606")
        return f"unit {t.lstrip('#').strip().lower()}"
    return t.lower() or None


SIDE_PART = re.compile(r"\s*[-–—,]\s*(?:the\s+)?(?:north|south|east|west|front|rear|back|left|right)(?:ern)?"
                       r"(?:\s+(?:wall|side|end|corner|half|portion|section))?\s*$", re.I)


def _clean(label: str) -> str:
    s = SIDE_PART.sub("", CONTINUED.sub(" ", str(label or "")))  # "Sales floor - east wall" is the sales floor
    s = re.sub(r"\s+[-–—]\s*$|^\s*[-–—]\s+|:\s*$", " ", s)
    return re.sub(r"\s+", " ", s).strip(" -–—:")


def _split(s: str) -> list[str]:
    return [p.strip(" -–—.") for p in _SPLIT.split(s) if p.strip(" -–—.")]


def _covered(part: str) -> bool:
    """Every word of the part is a room word, a number or a word that may stand beside one, and it names a room."""
    spans = [(a, b) for a, b, *_ in dsc.areas_in(part)] + [m.span() for m in EXTRA.finditer(part)]
    if not spans:
        return False
    chars = list(part)
    for a, b in spans:
        chars[a:b] = " " * (b - a)
    rest = NUMBER.sub(" ", MODIFIER.sub(" ", "".join(chars)))
    return not re.search(r"[a-z]{2,}", rest, re.I)


def _strip_qualifiers(s: str) -> tuple[str, str | None, str | None]:
    u = UNIT.search(s)
    unit = f"unit {u.group(1).lower()}" if u else None
    lv = LEVEL.search(s)
    level = re.sub(r"\s+", " ", lv.group(0).lower()) if lv else None
    s = LEVEL.sub(" ", UNIT.sub(" ", s))
    return re.sub(r"\s+", " ", s).strip(" -–—,:"), unit, level


def is_room(label: str | None) -> bool:
    """A name made only of room words ("Reception & Waiting Room", "Operatories 1-2 & Corridor", "Mech Rm"), never a
    trade section ("WATER MITIGATION", "Structural / Ceiling Framing"), a unit or level alone ("Unit 2", "Main Level"),
    a measurement or a line item ("Floor protection - plastic and tape")."""
    t = _clean(label or "")
    if (not t or len(t) > 60 or len(t.split()) > 8 or _MONEY.search(t) or not re.search(r"[a-z]", t, re.I)
            or "%" in t or SKETCH.search(t)):
        return False
    s, _, _ = _strip_qualifiers(t)
    parts = _split(s)
    # a bare number after a room ("Bedrooms 2 & 3") is that room's next number
    return bool(parts) and _covered(parts[0]) and all(_covered(p) or NUMBER.fullmatch(p) for p in parts[1:])


def _singular(t: str) -> str:
    if len(t) > 4 and t.endswith("ies"):
        return t[:-3] + "y"
    if len(t) > 3 and t.endswith("s") and not t.endswith(("ss", "us", "is")):
        return t[:-1]
    return t


def _tokens(part: str) -> list[str]:
    s = dsc.area_key(part)  # "bed rooms" -> "bedroom", "#2" -> "2", "1st floor" -> "first floor"
    out = []
    for t in re.findall(r"[a-z]+'?s?|\d{1,4}(?:-\d{1,4})?[a-z]?", s):
        t = t.replace("'", "")
        t = SYN.get(t, t)
        t = NUMWORD.get(t, t)
        t = SYN.get(_singular(t), _singular(t)) if not t[0].isdigit() else t
        out.append(t)
    kept = [t for t in out if t not in DROP]
    if not [t for t in kept if not t[0].isdigit()]:  # "Room 101": the word stays when only a number is left
        kept = [t for t in out if t not in DROP - {"room", "area"}]
    return kept


def _part_keys(s: str) -> list[str]:
    """The keys of a combined name's rooms: "Operatories 1-2 & Corridor" -> operatory 1, operatory 2, corridor;
    "Bedrooms 2 & 3" -> bedroom 2, bedroom 3 (a bare number takes the room word before it)."""
    keys: list[str] = []
    prev_words: list[str] = []
    for p in _split(s):
        toks = _tokens(p)
        words = [t for t in toks if not t[0].isdigit()]
        nums = [t for t in toks if t[0].isdigit()]
        if not words and nums and prev_words:
            words = prev_words
        if not words:
            continue
        prev_words = words
        expanded: list[str] = []
        for n in nums or [None]:
            m = re.fullmatch(r"(\d{1,4})-(\d{1,4})", n or "")
            if m and 0 < int(m.group(2)) - int(m.group(1)) <= 6:
                expanded += [str(i) for i in range(int(m.group(1)), int(m.group(2)) + 1)]
            elif n:
                expanded.append(n)
        for n in expanded or [None]:
            keys.append(" ".join(sorted(words + ([n] if n else []))))
    return keys


def name_of(label: str | None) -> RoomName | None:
    """The room a printed name names, or None when it names none (is_room)."""
    if not is_room(label):
        return None
    t = _clean(label or "")
    s, unit, level = _strip_qualifiers(t.lower().replace("&", " & "))
    keys = _part_keys(s)
    if not keys:
        return None
    return RoomName(label=t, key=" + ".join(sorted(set(keys))), parts=frozenset(keys), unit=unit, level=level)


def rooms_named(text: str | None) -> list[tuple[int, int, RoomName]]:
    """The rooms a sentence or caption names, in order: (start, end, room). Running text names a room only with the
    curated words (descriptions.AREA_WORDS, PROSE_EXTRA); a unit or a level alone is no room."""
    t = text or ""
    spans = [(a, b, printed) for a, b, _, printed in dsc.areas_in(t)] + [(m.start(), m.end(), m.group(0))
                                                                         for m in PROSE_EXTRA.finditer(t)]
    taken: list[tuple[int, int]] = []
    out: list[tuple[int, int, RoomName]] = []
    for a, b, printed in sorted(spans, key=lambda s: (s[0], -(s[1] - s[0]))):
        if any(a < y and x < b for x, y in taken):
            continue
        taken.append((a, b))
        n = name_of(printed)
        if n is not None:
            out.append((a, b, n))
    return out


def family(n: RoomName) -> frozenset[str]:
    """The name's room words without numbers or modifiers: what a suggested pair shares."""
    return frozenset(w for k in n.parts for w in k.split() if not w[0].isdigit() and not MODIFIER.fullmatch(w))


def _units_ok(a: RoomName, b: RoomName) -> bool:
    return not (a.unit and b.unit and a.unit != b.unit) and not (a.level and b.level and a.level != b.level)


HOW_TEXT = {"reviewer": "a reviewer matched them", "same name": "same room name",
            "part of": "the report's room is part of the estimate's combined room",
            "contains": "the estimate's room is part of the report's combined room"}


def match(est: list[RoomName], rep: list[RoomName], aliases: dict[str, str] | None = None) -> dict:
    """Pairs report rooms with estimate rooms.

    {"pairs": [{"estimate": key, "report": key, "how", "coverage": "full" | "report_part" | "estimate_part"}],
     "suggested": [{"estimate", "report", "why"}], "estimate_only": [keys], "report_only": [keys]}

    coverage: "full" when both name the same rooms; "report_part" when the report's room is one part of a combined
    estimate room (the estimate room's other parts have no statement from it); "estimate_part" when the estimate's
    room is one part of a combined report room (the statement covers more than the estimate room)."""
    aliases = aliases or {}
    est_by = {e.id: e for e in est}
    pairs: list[dict] = []
    suggested: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def pair(e: RoomName, r: RoomName, how: str, coverage: str) -> None:
        if (e.id, r.id) not in seen:
            seen.add((e.id, r.id))
            pairs.append({"estimate": e.id, "report": r.id, "how": how, "coverage": coverage})

    def suggest(e: RoomName, r: RoomName, why: str) -> None:
        if (e.id, r.id) not in seen:
            seen.add((e.id, r.id))
            suggested.append({"estimate": e.id, "report": r.id, "why": why})

    for r in rep:
        target = aliases.get(r.id)
        if target and target in est_by:
            pair(est_by[target], r, "reviewer", "full")
            continue
        same = [e for e in est if e.key == r.key and _units_ok(e, r)]
        if len(same) == 1:
            pair(same[0], r, "same name", "full")
            continue
        if len(same) > 1:
            for e in same:
                suggest(e, r, f"{len(same)} estimate rooms have this name (different units or levels)")
            continue
        within = [e for e in est if r.parts < e.parts and _units_ok(e, r)]
        if len(within) == 1:
            pair(within[0], r, "part of", "report_part")
            continue
        if len(within) > 1:
            for e in within:
                suggest(e, r, f"{len(within)} combined estimate rooms include it")
            continue
        holds = [e for e in est if e.parts < r.parts and _units_ok(e, r)]
        if holds:
            for e in holds:
                pair(e, r, "contains", "estimate_part")
            continue
        fam = family(r)
        for e in est:
            shared = fam & family(e)
            if shared and _units_ok(e, r):
                suggest(e, r, f"both name a {' / '.join(sorted(shared))}, numbered or qualified differently")
    paired_est = {p["estimate"] for p in pairs}
    paired_rep = {p["report"] for p in pairs}
    return {"pairs": pairs, "suggested": [s for s in suggested if (s["estimate"], s["report"]) not in
                                          {(p["estimate"], p["report"]) for p in pairs}],
            "estimate_only": [e.id for e in est if e.id not in paired_est],
            "report_only": [r.id for r in rep if r.id not in paired_rep]}
