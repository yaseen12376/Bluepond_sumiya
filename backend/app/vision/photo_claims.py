"""What the claim file's text says a photo shows, split into checkable claims, and the verdict on each (photo-v4).

A caption ("Photo 3: north wall, paint peeling over the entire wall"), an adjuster's sentence that cites the photo, or a
damage-item row with the photo in its photo column each assert several separate things: which part of the building
is shown, what damage, how much of it, how bad, how many. A small vision model asked "does the photo match the
caption?" tends to agree with whatever it reads (small VLM judges score text without visual evidence 6-22% of the
time), so photo-v4 never shows it the text first:

1. claims_from_text(): rules split the text into atomic claims, one attribute each (component, damage, extent,
   severity, count). Word lists map the text's words onto the photo schema's components and damage types, extent words
   onto coarse bins (none, under 10%, 10-50%, 50-90%, all visible) and severity words onto 0-4.
2. tasks/photo.py describes the photo blind (image only, no caption): components with whether each is fully in the
   frame, and conditions with their extent in the frame, count, visual severity and a box.
3. settle(): the code compares each claim with the description. Claims the description cannot settle become neutral
   questions that do not reveal the asserted value ("what share of the visible wall shows peeling?"), asked in one
   call; settle() then decides again with the answers.
4. Every not_supported claim also gets the opposite question ("does peeling cover the entire visible wall?"). When
   the two answers disagree, the verdict is cannot_tell.

Verdicts: supported, partly_supported, not_supported, cannot_tell. A partly or not supported claim is a review signal
("Text says ... · Photo shows ..."), never a finding about anyone: the photo may simply show another part of the room.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

VERSION = "claims-v1"
VERDICTS = ("supported", "partly_supported", "not_supported", "cannot_tell")

# ---------------------------------------------------------------- vocabularies
EXTENT_BINS = ("none", "lt10", "10_50", "50_90", "all")  # ordered; "unclear" sits outside the order
EXTENT_ANSWERS = {"none": "none", "under 10%": "lt10", "10-50%": "10_50", "50-90%": "50_90", "all visible": "all",
                  "unclear": "unclear"}
EXTENT_TEXT = {"none": "none of it", "lt10": "under 10%", "10_50": "10-50%", "50_90": "50-90%", "all": "all of it",
               "unclear": "unclear"}
SEVERITY_ANSWERS = {"none": 0, "minor": 1, "moderate": 2, "severe": 3}
SEVERITY_TEXT = {0: "no damage", 1: "minor", 2: "moderate", 3: "severe", 4: "destroyed"}

# words -> photo schema components (schemas.COMPONENTS). Longer phrases first, so "ceiling tile" wins over "tile".
MATERIAL = "material:wall"
COMPONENT_WORDS: list[tuple[str, str]] = [
    (r"ceiling tiles?|ceilings?|drop ceiling|soffits?", "ceiling"),
    (r"baseboards?|base ?boards?|base trim|trim|mouldings?|moldings?|casings?|quarter ?round", "baseboard_trim"),
    (r"walls?|partitions?|paneling", "wall"),
    # a material, not a part: drywall makes ceilings too ("ceiling, paint peeling from the drywall"). It means the
    # wall only when its sentence names no other part (claims_from_text)
    (r"drywall|dry wall|sheetrock|gypsum board|plaster(?:board)?|wallboard", MATERIAL),
    (r"floors?|flooring|carpet(?:ing)?|carpet pad|vinyl(?: plank)?|lvp|laminate floor(?:ing)?|hardwood|subfloor|"
     r"floor tiles?|tile floor|linoleum|concrete slab|slab", "floor"),
    (r"doors?|door frames?|jambs?", "door"),
    (r"windows?|window sills?|sills?|glazing|panes?", "window"),
    (r"cabinets?|cabinetry|vanity|vanities|counter ?tops?|counters?", "cabinet_counter"),
    (r"shelv(?:es|ing)|shelf|racks?|racking|gondolas?", "shelving"),
    (r"roof(?:ing)?|shingles?|roof deck(?:ing)?|flashing", "roof"),
    (r"pipes?|piping|plumbing|water heater|supply lines?|drain lines?|toilets?|sinks?", "plumbing"),
    (r"hvac|ducts?|ductwork|vents?|air handler|furnace|condenser", "hvac"),
    (r"outlets?|electrical|wiring|panel box|breaker panel|switch(?:es)?", "electrical"),
    (r"light fixtures?|fixtures?", "fixture"),
    (r"inventory|contents|stock|merchandise|goods|boxes|furniture|sofas?|couch(?:es)?|armchairs?|recliners?|chairs?",
     "inventory_contents"),
    (r"equipment|machinery|machines?|appliances?", "equipment"),
    (r"signs?|signage", "signage"),
    (r"exterior|siding|facade|façade|gutters?|downspouts?|stucco|brick veneer", "exterior"),
]
COMPONENT_LABEL = {"ceiling": "ceiling", "wall": "wall", "floor": "floor", "baseboard_trim": "baseboard or trim",
                   "door": "door", "window": "window", "cabinet_counter": "cabinet or counter", "fixture": "fixture",
                   "shelving": "shelving", "equipment": "equipment", "inventory_contents": "stock or contents",
                   "roof": "roof", "plumbing": "plumbing", "electrical": "electrical part", "hvac": "HVAC part",
                   "signage": "sign", "exterior": "exterior surface", "other": "surface"}

WATER = ("water_staining", "standing_water", "wet_saturated_material", "swelling_warping", "delamination_peeling",
         "possible_microbial_growth")
# words -> the damage types (schemas.DAMAGE_TYPES) that count as what the words say
DAMAGE_WORDS: list[tuple[str, tuple[str, ...]]] = [
    (r"peel(?:s|ed|ing)?|flak(?:e|es|ed|ing)|blister(?:s|ed|ing)?|bubbl(?:e|es|ed|ing)|delaminat\w*|lifting paint|"
     r"paint (?:is )?(?:coming|falling) off", ("delamination_peeling",)),
    (r"stain(?:s|ed|ing)?|discolou?r\w*|tide ?marks?|water ?marks?|water spots?|rings?", ("water_staining",
                                                                                         "soot_smoke_staining")),
    (r"standing water|pooled water|pooling|puddl\w*|flooded|flooding|ponding", ("standing_water",)),
    (r"wet|saturated|damp|soak(?:ed|ing|s)?|sodden|moist(?:ure)?", ("wet_saturated_material", "standing_water")),
    (r"swell(?:s|ed|ing)?|swollen|warp(?:s|ed|ing)?|buckl\w*|cupp(?:ed|ing)|bow(?:ed|ing)", ("swelling_warping",)),
    (r"mou?ld|mildew|microbial|fung\w*|spores?", ("possible_microbial_growth",)),
    (r"crack(?:s|ed|ing)?|fractur\w*|split(?:s|ting)?", ("cracking", "broken_shattered")),
    (r"sag(?:s|ged|ging)?|collaps\w*|fallen|caved in|droop\w*", ("sagging_collapse",)),
    (r"rust(?:ed|ing|y)?|corro\w*", ("rust_corrosion",)),
    (r"burn(?:t|ed|ing)?|char(?:red|ring)?|scorch\w*|fire damage", ("burn_char",)),
    (r"soot|smoke", ("soot_smoke_staining",)),
    (r"broken|shatter\w*|smashed", ("broken_shattered",)),
    (r"missing|removed|torn (?:out|off)|holes?|gaps?|exposed", ("missing_material",)),
    (r"debris|rubble", ("debris",)),
    (r"water damage(?:d)?|water[- ]affected|water intrusion|leak(?:s|ed|ing)?", WATER),
]
DAMAGE_LABEL = {"water_staining": "staining", "standing_water": "standing water", "wet_saturated_material": "wetness",
                "swelling_warping": "swelling or warping", "delamination_peeling": "peeling",
                "possible_microbial_growth": "possible mould", "cracking": "cracking", "sagging_collapse": "sagging",
                "rust_corrosion": "rust", "burn_char": "burning", "soot_smoke_staining": "soot", "broken_shattered":
                "breakage", "missing_material": "missing material", "debris": "debris", "other": "damage"}

# extent words -> the bins they accept (a claim of "the whole wall" accepts only "all")
EXTENT_WORDS: list[tuple[str, tuple[str, ...]]] = [
    (r"(?:the )?(?:whole|entire|entirety of the|all of the|full)|throughout|completely|fully|totally|wall[- ]to[- ]wall|"
     r"floor[- ]to[- ]ceiling|everywhere|100 ?%|all (?:the )?\w+ (?:are|is)", ("all",)),
    (r"most(?: of)?|majority|nearly all|almost all|almost (?:the )?(?:whole|entire)|largely|extensive(?:ly)?|"
     r"widespread|large (?:area|portion|section|part)s?", ("50_90", "all")),
    # "mould spots across most of the ceiling": spots alone say what the damage looks like, not how much of it
    (r"(?:a |one )?(?:small|minor|slight) (?:area|spot|patch|section|portion)s?(?: of)?|a (?:few|couple of) spots|"
     r"(?:a|one|isolated) spots?(?: of)?", ("lt10",)),
    (r"(?:a |the )?(?:portion|section|part|area|patch|strip|band)s? of|partial(?:ly)?|parts? of|in places|some|"
     r"localized|localised|isolated", ("lt10", "10_50")),
]
PERCENT = re.compile(r"(\d{1,3})\s?%")
_DAMAGE_NOUN = (r"(?:damage|stain\w*|soil\w*|smoke|soot|wear|water|mou?ld|mildew|discolou?r\w*|peel\w*|crack\w*|"
                r"rust\w*|moisture|corrosion|charring|scorch\w*|wetting|flooding|debris|sagging|warping|swelling)")
SEVERITY_WORDS: list[tuple[str, int]] = [
    (r"destroyed|total loss|totall?ed|beyond repair|completely ruined", 4),
    (r"severe(?:ly)?|heavily|heavy(?=\s+" + _DAMAGE_NOUN + r")|major|significant(?:ly)?|badly", 3),  # "extensive"
    # says how much, not how bad; "heavy equipment" says nothing
    (r"moderate(?:ly)?|noticeable", 2),
    # "light fixture" says nothing; "small" is an extent word ("small area")
    (r"minor|slight(?:ly)?|lightly|light(?=\s+" + _DAMAGE_NOUN + r")|superficial|cosmetic", 1),
]
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
           "eleven": 11, "twelve": 12, "a couple of": 2, "several": None, "multiple": None}
COUNT = re.compile(r"\b(\d{1,2}|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+(?:separate\s+|"
                   r"distinct\s+|different\s+|individual\s+)?(?:\w+\s+){0,2}?(stains?|spots?|holes?|cracks?|tiles?|"
                   r"areas?|patches|marks?|panels?|boards?|sections?|leaks?)\b", re.I)
# "photo shows" and "no damage" phrasings that negate a damage word ("no visible mould")
NEGATION = re.compile(r"\b(no|not|without|free of|none|never)\b(?:\s+\w+){0,2}\s*$", re.I)


def _rx(pairs):
    return [(re.compile(rf"\b(?:{p})\b", re.I), v) for p, v in pairs]


_COMP = _rx(COMPONENT_WORDS)
_DMG = _rx(DAMAGE_WORDS)
_EXT = _rx(EXTENT_WORDS)
_SEV = _rx(SEVERITY_WORDS)


@dataclass
class Claim:
    """One thing the text asserts about the photo. `asserted` is a code value: a component, a damage type list joined
    by "|", an extent bin set joined by "|", a severity 0-4, or a count."""
    attribute: str  # component | damage | extent | severity | count
    asserted: str
    quote: str  # the words that assert it, as printed
    component: str | None = None
    damage: tuple[str, ...] = ()
    source: dict = field(default_factory=dict)  # kind (caption | report | damage_item), doc, page, line ids

    def key(self) -> tuple:
        return self.attribute, self.asserted, self.component, self.damage

    def to_dict(self) -> dict:
        d = asdict(self)
        d["damage"] = list(self.damage)
        return d


def _hits(rxs, text: str) -> list[tuple[int, int, object]]:
    out: list[tuple[int, int, object]] = []
    for rx, v in rxs:
        for m in rx.finditer(text):
            if not any(a <= m.start() < b or m.start() <= a < m.end() for a, b, _ in out):  # first (longest) list wins
                out.append((m.start(), m.end(), v))
    return sorted(out, key=lambda h: h[0])


def _negated(text: str, start: int) -> bool:
    return bool(NEGATION.search(text[max(0, start - 30):start]))


def _nearest(hits, pos: int, limit: int = 60):
    best = None
    for a, b, v in hits:
        d = min(abs(pos - a), abs(pos - b))
        if d <= limit and (best is None or d < best[0]):
            best = (d, v)
    return best[1] if best else None


def _sentences(text: str) -> list[tuple[int, str]]:
    out, pos = [], 0
    for part in re.split(r"(?<=[.;!?])\s+|\s+[-–—]\s+|\n+", text or ""):
        i = text.find(part, pos)
        if part.strip():
            out.append((max(i, 0), part))
        pos = max(i, 0) + len(part)
    return out


def claims_from_text(text: str, source: dict | None = None) -> list[Claim]:
    """The claims a caption, sentence or damage row makes about its photo. Pure rules; no model.

    Each damage word becomes a damage claim on the nearest component word of its sentence (or none, when the sentence
    names no component). Extent, severity and count words attach to the nearest damage word. A component named with no
    damage word in its sentence is a component claim (the photo shows that part). Negated damage ("no visible mould")
    is not a claim."""
    src = dict(source or {})
    out: list[Claim] = []
    seen: set[tuple] = set()

    def add(c: Claim) -> None:
        if c.key() not in seen:
            seen.add(c.key())
            out.append(c)

    for base, sent in _sentences(text or ""):
        comps = _hits(_COMP, sent)
        parts = [h for h in comps if h[2] != MATERIAL]
        comps = parts if parts else [(a, b, "wall") for a, b, _ in comps]  # drywall alone: the wall
        dmgs = [h for h in _hits(_DMG, sent) if not _negated(sent, h[0])]
        exts = _hits(_EXT, sent)
        sevs = _hits(_SEV, sent)
        pcts = [(m.start(), m.end(), int(m.group(1))) for m in PERCENT.finditer(sent) if int(m.group(1)) <= 100]
        if not dmgs:
            for a, b, comp in comps:
                add(Claim("component", comp, sent[a:b], comp, (), src))
            continue
        for a, b, dtypes in dmgs:
            comp = _nearest(comps, a, 80)
            quote = sent.strip()[:200]
            add(Claim("damage", "|".join(dtypes), sent[a:b], comp, dtypes, src))
            if comp:
                add(Claim("component", comp, quote, comp, (), src))
            ext = _nearest(exts, a, 50)
            pct = _nearest(pcts, a, 40)
            if pct is not None:
                ext = (extent_bin(pct / 100),)
            if ext:
                add(Claim("extent", "|".join(ext), quote, comp, dtypes, src))
            sev = _nearest(sevs, a, 40)
            if sev is not None:
                add(Claim("severity", str(sev), quote, comp, dtypes, src))
        for m in COUNT.finditer(sent):
            n = m.group(1).lower()
            n = int(n) if n.isdigit() else NUMBERS.get(n)
            if n:
                dtypes = _nearest(dmgs, m.start(), 60) or ()
                comp = _nearest(comps, m.start(), 80)
                add(Claim("count", str(n), m.group(0), comp, tuple(dtypes), src))
    return out


def extent_bin(share: float) -> str:
    if share <= 0:
        return "none"
    if share < 0.10:
        return "lt10"
    if share < 0.50:
        return "10_50"
    if share < 0.90:
        return "50_90"
    return "all"


# ---------------------------------------------------------------- the verdict
def _conditions(desc: dict, comp: str | None, dtypes: tuple[str, ...]) -> list[dict]:
    conds = desc.get("conditions") or []
    return [c for c in conds if (not comp or c.get("component") == comp) and (not dtypes or c.get("type") in dtypes)]


def _component(desc: dict, comp: str | None) -> dict | None:
    return next((c for c in desc.get("components") or [] if c.get("name") == comp), None) if comp else None


def _dist(observed: str, accepted: tuple[str, ...]) -> int:
    o = EXTENT_BINS.index(observed)
    return min(abs(o - EXTENT_BINS.index(a)) for a in accepted)


def _q(kind: str, claim: Claim, **extra) -> dict:
    return {"kind": kind, "component": claim.component, "damage": list(claim.damage), **extra}


def settle(claim: Claim, desc: dict, answers: dict | None = None) -> dict:
    """The verdict on one claim: {verdict, observed, why, box, ask}. `desc` is the blind description; `answers`, when
    given, the verify answers for this claim ({"extent", "in_frame", "present", "damage", "count", "box", "opposite"}).
    `ask` is set (and the verdict is None) when the claim needs a neutral question first."""
    a = answers or {}
    comp, dtypes = claim.component, claim.damage
    clabel = COMPONENT_LABEL.get(comp or "", "surface")
    dlabel = DAMAGE_LABEL.get(dtypes[0], "damage") if dtypes else "damage"
    conds = _conditions(desc, comp, dtypes)
    box = next((c.get("box") for c in conds if c.get("box")), None) or a.get("box")

    def done(v: str, observed: str, why: str) -> dict:
        if v == "not_supported" and a.get("opposite") is None and _opposite_needed(claim):
            return {"verdict": None, "observed": observed, "why": why, "box": box,
                    "ask": _q("opposite", claim, of=claim.attribute, asserted=claim.asserted)}
        if v == "not_supported" and a.get("opposite") is not None and _opposite_disagrees(claim, a["opposite"]):
            return {"verdict": "cannot_tell", "observed": observed, "box": box,
                    "why": why + " Asked the other way round, the model gave the opposite answer.", "ask": None}
        return {"verdict": v, "observed": observed, "why": why, "box": box, "ask": None}

    if desc.get("image_kind") not in (None, "damage_photo") or desc.get("image_quality") == "poor":
        if claim.attribute != "component":
            return done("cannot_tell", "", "The photo is not a clear damage photo.")

    if claim.attribute == "component":
        if _component(desc, comp) or _conditions(desc, comp, ()):
            return done("supported", f"{clabel} visible", f"The photo shows the {clabel}.")
        if "present" not in a:
            return {"verdict": None, "observed": "", "why": "", "box": None, "ask": _q("present", claim)}
        if a["present"] == "yes":
            return done("supported", f"{clabel} visible", f"The photo shows the {clabel}.")
        if a["present"] == "no":
            return done("not_supported", f"no {clabel} visible", f"No {clabel} is visible in the photo.")
        return done("cannot_tell", "", f"Whether a {clabel} is visible cannot be told from the photo.")

    if claim.attribute == "damage":
        if conds:
            return done("supported", f"{dlabel} on the {clabel}" if comp else dlabel,
                        f"The photo shows {dlabel}" + (f" on the {clabel}." if comp else "."))
        if "damage" not in a:
            return {"verdict": None, "observed": "", "why": "", "box": None, "ask": _q("damage", claim)}
        seen = a["damage"] or []
        if any(t in dtypes for t in seen):
            return done("supported", f"{dlabel} on the {clabel}" if comp else dlabel, f"The photo shows {dlabel}.")
        if seen == ["unclear"] or not seen:
            return done("cannot_tell", "", f"Whether there is {dlabel} cannot be told from the photo.")
        other = ", ".join(DAMAGE_LABEL.get(t, t) for t in seen if t != "none") or f"no {dlabel}"
        return done("not_supported", other, f"The photo shows {other} on the {clabel}, not {dlabel}.")

    if claim.attribute == "extent":
        accepted = tuple(claim.asserted.split("|"))
        observed = next((c.get("extent") for c in conds if c.get("extent") not in (None, "unclear")), None)
        in_frame = (_component(desc, comp) or {}).get("fully_in_frame")
        if observed is None:
            if "extent" not in a:
                return {"verdict": None, "observed": "", "why": "", "box": None, "ask": _q("extent", claim)}
            observed, in_frame = a["extent"], a.get("in_frame", in_frame)
        if observed in (None, "unclear"):
            return done("cannot_tell", "", f"How much of the {clabel} shows {dlabel} cannot be told from the photo.")
        said = " or ".join(EXTENT_TEXT[x] for x in accepted)
        seen_txt = f"{EXTENT_TEXT[observed]} of the visible {clabel}"
        d = _dist(observed, accepted)
        if d == 0:
            if "all" in accepted and len(accepted) == 1 and in_frame in (False, "no"):
                return done("partly_supported", seen_txt + ", but the photo shows only part of it",
                            f"The text says {said}; the visible part matches, but the whole {clabel} is not in the photo.")
            return done("supported", seen_txt, f"The text says {said}; the photo shows {seen_txt}.")
        if d == 1:
            return done("partly_supported", seen_txt, f"The text says {said}; the photo shows {seen_txt}.")
        return done("not_supported", seen_txt, f"The text says {said}; the photo shows {seen_txt}.")

    if claim.attribute == "severity":
        said = int(claim.asserted)
        sev = [SEVERITY_ANSWERS.get(c.get("severity"), None) for c in conds]
        sev = [s for s in sev if s is not None]
        if not sev:
            return done("cannot_tell", "", f"How bad the {dlabel} is cannot be told from the photo.")
        seen_s = max(sev)
        d = abs(seen_s - said)
        verdict = "supported" if d == 0 else "partly_supported" if d == 1 else "not_supported"
        return done(verdict, SEVERITY_TEXT[seen_s], f"The text says {SEVERITY_TEXT[said]}; the photo looks "
                                                    f"{SEVERITY_TEXT[seen_s]}.")

    if claim.attribute == "count":
        said = int(claim.asserted)
        n = sum(int(c.get("count") or 1) for c in conds) if conds else None
        if n is None:
            if "count" not in a:
                return {"verdict": None, "observed": "", "why": "", "box": None, "ask": _q("count", claim)}
            n = a["count"]
        if n is None or n == "unclear":
            return done("cannot_tell", "", "How many there are cannot be told from the photo.")
        n = int(n)
        verdict = "supported" if n == said else "not_supported" if n == 0 else "partly_supported"
        return done(verdict, f"{n} visible", f"The text says {said}; {n} can be seen in the photo.")
    return done("cannot_tell", "", "")


def _opposite_needed(claim: Claim) -> bool:
    return claim.attribute in ("component", "damage", "extent")


def _opposite_disagrees(claim: Claim, answer: str) -> bool:
    """The opposite question restates the text's claim as a yes/no question ("does peeling cover the entire visible
    wall?"). A not_supported verdict stands only if the model answers "no" (or "unclear") to it as well."""
    return answer == "yes"


# ---------------------------------------------------------------- the questions
def _labels(q: dict) -> tuple[str, str]:
    dmg = q.get("damage") or []
    return COMPONENT_LABEL.get(q.get("component") or "", "surface"), DAMAGE_LABEL.get(dmg[0], "damage") if dmg else "damage"


OPPOSITE_EXTENT = {"all": "Does {d} cover the entire visible {c}?", "50_90|all": "Does {d} cover most of the visible {c}?",
                   "lt10": "Is the {d} limited to one small spot on the {c}?",
                   "lt10|10_50": "Does {d} cover only part of the visible {c}?"}


def question_text(q: dict) -> str:
    """The words of one question. Neutral kinds never carry the text's asserted value; "opposite" restates the text's
    claim as a yes/no question and is only ever asked in a later call than the neutral ones."""
    c, d = _labels(q)
    kind = q["kind"]
    if kind == "present":
        return f"Is any {c} visible in this photo? (yes / no / unclear)"
    if kind == "damage":
        return (f"What condition does the {c} show? List up to 3 damage types from the allowed values, or none, or "
                "unclear.")
    if kind == "extent":
        return (f"Look only at the {c}. What share of the {c} that is visible shows {d}: none, under 10%, 10-50%, "
                f"50-90% or all visible (unclear if it cannot be judged)? Is the whole {c} inside the frame? Box the {d}.")
    if kind == "count":
        return f"How many separate areas of {d} can you count on the {c}? Answer a number, or unclear."
    if kind == "opposite":
        if q.get("of") == "extent":
            return OPPOSITE_EXTENT.get(q.get("asserted") or "", "Does {d} cover the {c}?").format(c=c, d=d) + \
                " (yes / no / unclear)"
        if q.get("of") == "damage":
            return f"Is there any {d} visible on the {c}? (yes / no / unclear)"
        return f"Does this photo show a {c}? (yes / no / unclear)"
    raise ValueError(kind)


def question_key(q: dict) -> tuple:
    return q["kind"], q.get("component"), tuple(q.get("damage") or ()), q.get("of"), q.get("asserted")


def answer_for(q: dict, raw, to_box=None) -> dict:
    """The model's raw answer to one question, as settle() reads it. `to_box` turns a raw box into page-free 0-1."""
    kind = q["kind"]
    if kind in ("present", "opposite"):
        v = raw if raw in ("yes", "no", "unclear") else "unclear"
        return {kind: v}
    if kind == "damage":
        seen = [t for t in (raw or []) if isinstance(t, str)]
        return {"damage": seen or ["unclear"]}
    if kind == "extent":
        raw = raw if isinstance(raw, dict) else {}
        frame = {"yes": True, "no": False}.get(raw.get("whole_in_frame"))
        box = to_box(raw.get("box_2d")) if to_box else None
        return {"extent": EXTENT_ANSWERS.get(raw.get("share"), "unclear"), "in_frame": frame, "box": box}
    if kind == "count":
        m = re.search(r"\d+", str(raw or ""))
        return {"count": int(m.group()) if m else "unclear"}
    return {}


def asserted_text(attribute: str, asserted: str) -> str:
    """What the text asserts, in words ("all of it", "severe", "peeling", "wall", "2")."""
    if attribute == "extent":
        return " or ".join(EXTENT_TEXT.get(x, x) for x in asserted.split("|"))
    if attribute == "severity":
        return SEVERITY_TEXT.get(int(asserted), asserted) if asserted.isdigit() else asserted
    if attribute == "damage":
        if tuple(asserted.split("|")) == WATER:
            return "water damage"
        return " or ".join(dict.fromkeys(DAMAGE_LABEL.get(x, x) for x in asserted.split("|")))
    if attribute == "component":
        return COMPONENT_LABEL.get(asserted, asserted)
    return asserted


def summary(results: list[dict]) -> dict:
    counts = {v: 0 for v in VERDICTS}
    for r in results:
        if r.get("verdict") in counts:
            counts[r["verdict"]] += 1
    return counts
