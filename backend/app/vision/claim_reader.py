"""claims-v2, step 1 (28 Nov 2026): what a claim file's text says about the photos it cites, read in context.

photo-v4's rules (photo_claims.claims_from_text) split a text by its words alone. On a real claim file they took page
headings, file names and two captions run together by a two-column page for statements about a photo, and missed
every negation they had no pattern for ("YA was unable to document physical evidence of water intrusion"). Here the
text model reads each unit (one caption, one report sentence, one damage-table row) once, with the sentences around
it, as a reader would: what it says the cited photos show or do not show, about which photo, and what it says that no
photo can show (a cause, a date, who did what, a measurement, whether a board was energized). The reading follows
Claimify (ACL 2025: keep only what can be checked, resolve references, then split) and VeriScore (the unit between
markers, its context outside them), with "can be checked" meaning "a photo could show it".

Code then checks the reading (`settle`); a reading can only lose by it:
- every statement quotes the unit: its quote must be found in it, word for word up to spacing, case and
  punctuation, or the statement is dropped (this also drops words copied from the prompt's examples);
- the photos a statement is about are the unit's own references, expanded by the index's rules, never the model's;
- a negation in the quote's own clause ("no", "not evidenced", "free of", "unable to document", "did not show",
  "appears normal", "dry") must agree with the assertion read; when it does not, the statement is `doubtful` and is
  not checked against the photo (a doubtful reading confirming a photo would show a mismatch as agreement);
- hedged words make a statement `possible`: it may be shown to fit a photo, never flagged;
- "unable to document" / "could not confirm" says what the inspector could document: kept as a note, not checked;
- the visual subject used to ask about the photo holds no damage word, negation, number, date, cause or name;
- a part the unit itself does not name ("this cavity", "it") came from the context: it may fit, never flag;
- elevator and machinery words mark a statement `domain`: it may fit, never flag, until the domain gate passes.
Only the text is read here. The check against the photo is claim_check.py.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata

from app.config import settings
from app.vision.schemas import COMPONENTS_V5, DAMAGE_TYPES

VERSION = "claims-v2"
# reader-2 (29 Nov review): a damage row that cites several photos is told so; the stored reading keeps the model's raw
# answers (settle_raw), so a later change to the code checks reaches it without a model call
READER_PROMPT_VERSION = "reader-2"
READ_PREDICT = 1400
MAX_CLAIMS = 6

ASSERTIONS = ["present", "absent", "possible", "planned", "reported", "past_action"]
SCOPES = ["one", "together", "each", "comparison"]
EXTENTS = ["not stated", "under 10%", "10-50%", "50-90%", "all visible"]
EXTENT_CODE = {"under 10%": "lt10", "10-50%": "10_50", "50-90%": "50_90", "all visible": "all"}
SEVERITIES = ["not stated", "minor", "moderate", "severe"]
SEVERITY_CODE = {"minor": 1, "moderate": 2, "severe": 3}
NOT_VISUAL_WHY = ["cause", "date", "who", "measurement", "expectation", "state", "coverage", "statement", "planned",
                  "identity", "other"]

READ_SCHEMA = {"type": "object", "properties": {
    "notes": {"type": "string"},
    "claims": {"type": "array", "maxItems": MAX_CLAIMS, "items": {"type": "object", "properties": {
        "quote": {"type": "string"},
        "assertion": {"type": "string", "enum": ASSERTIONS},
        "about": {"type": "string"},
        "scope": {"type": "string", "enum": SCOPES},
        "visual_subject": {"type": "string"},
        "part": {"type": "string", "enum": COMPONENTS_V5},
        "conditions": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {
            "words": {"type": "string"},
            "damage": {"type": "array", "maxItems": 3, "items": {"type": "string", "enum": DAMAGE_TYPES}}},
            "required": ["words", "damage"]}},
        "extent": {"type": "string", "enum": EXTENTS},
        "severity": {"type": "string", "enum": SEVERITIES},
        "count": {"type": "integer"}},
        "required": ["quote", "assertion", "about", "scope", "visual_subject", "part", "conditions", "extent",
                     "severity", "count"]}},
    "not_visual": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {
        "words": {"type": "string"}, "why": {"type": "string", "enum": NOT_VISUAL_WHY}},
        "required": ["words", "why"]}}},
    "required": ["notes", "claims", "not_visual"]}

SYSTEM = """You read texts from property insurance claim files for a claim examiner: figure captions, sentences of an
inspection report that cite photos, and rows of a damage table. The examiner checks each statement a text makes about
a photo against the photo itself, so you list only statements a photo could show, each with the exact words of the
text that make it. You never add anything the text does not say, and you never judge whether it is true."""

PART_GUIDE = ("Part names: ceiling, wall (drywall, plaster, wall panels), floor (carpet, tiles, subfloor), "
              "baseboard_trim, door (a door, its frame, sill or threshold), window, cabinet_counter, fixture (lights, "
              "sinks, toilets), shelving, equipment (machines, motors, sheaves, ropes, governors, controllers, control "
              "and circuit boards, wiring harnesses, tanks), inventory_contents (stock, boxes, goods), roof, plumbing "
              "(pipes, supply lines, drains), electrical (electrical panels, breakers, outlets, switches, conduit), "
              "hvac, signage (signs, exit signs; not 'signs of'), exterior (the outside of a building: facade, "
              "elevation, siding), elevator (an elevator car, its walls, floor, ceiling, top or pit; elevator doors, "
              "door hangers and operators), appliance, furniture, other.")
DAMAGE_GUIDE = ("Damage types: water_staining (stains, spotting, streaking, tide marks, rings, discolouring); "
                "standing_water (pooled or standing water, puddles, ponding, water accumulation); "
                "wet_saturated_material (wet, damp, saturated, soaked, moisture); swelling_warping; "
                "delamination_peeling (peeling, flaking, blistering); possible_microbial_growth (mould, mildew, "
                "microbial growth); cracking; sagging_collapse (sagging, collapsed, fallen in); rust_corrosion (rust, "
                "corrosion, oxidation, rouging, corrosion residue); burn_char (burnt, charred, scorched); "
                "soot_smoke_staining (soot, smoke residue); broken_shattered; missing_material (removed, cut out, "
                "missing, a hole); debris; other. Words that name a cause or a substance and no look ('water damage', "
                "'water intrusion', 'signs of water', 'water impact', 'fire damage') get every type they could look "
                "like: water -> water_staining, standing_water, wet_saturated_material; fire -> burn_char, "
                "soot_smoke_staining.")

PROMPT = """{kind_line}
{context_block}The text to read is between <<< and >>>:
<<<{text}>>>
{photos_line}
First write notes (at most 40 words): what the text is about, whether it says something is not there or hedges,
which photos it cites. Then list each statement the text makes about what the photo(s) show:
- quote: the exact words of the text that make the statement, copied from between <<< and >>>;
- assertion: present = the text says the photo shows it; absent = the text says it is not there ("no evidence of",
  "not evidenced", "no visible", "free of", "appears normal", "dry", "did not show", "unable to document");
  possible = hedged ("possible", "suspected", "may", "appears to be"); planned = work to be done or recommended;
  reported = what a person said or reported; past_action = something done earlier that a photo cannot show.
  A past action that left something visible ("drywall was removed") is a present statement of what is visible;
- about: the words of the text that cite the photo(s) the statement is about ("Image 24", "Images 17-20"); "" when
  the text cites one photo;
- scope: one = one photo; together = said of several photos together (a range or a list); each = only when the text
  says each, all, every or both; comparison = compares photos, an expectation or an earlier time;
- visual_subject: the part or object and where it is, in plain visual words, at most 8 words, with no damage words,
  no "no", no numbers, names, dates or causes (e.g. "the floor of the elevator car");
- part: the closest part name;
- conditions: each damage or condition the statement names, one entry each: words = the text's words for it,
  damage = the damage types that fit those words; [] when it names a part or object and no damage;
- extent, severity, count: only when the text states them ("not stated", count 0 otherwise).
Things no photo can show go in not_visual with a reason (cause, date, who, measurement, expectation, state such as
working or energized, coverage, statement of a person, planned, identity such as a unit or serial number).
A heading, title, name, address, phone number, bare label ("Image 12") or a line about who took the photos or when
describes nothing: no statements. One statement per part and assertion: "stains on the walls and the ceiling" is two
statements, one for the walls and one for the ceiling; "rust and peeling paint on the door" is one statement with
two conditions. A sentence about an action can still state what was seen: "the contractor photographed the cracked
tiles" states cracked tiles (present).
{part_guide}
{damage_guide}"""

KIND_LINE = {"caption": "A figure caption, printed with its photo.",
             "report": "A sentence of an inspection or adjuster report that cites photos.",
             "damage_item": "A row of the damage table, linked to its photo."}

# ---------------------------------------------------------------- code checks (no model)
# negation cues: words that say the thing is NOT there (NegEx-style, 28 Nov 2026); their reach ends at a clause break
_NEG_CUE = re.compile(r"n't\b|\b(?:no(?!\.?\s*\d)|not|none|nothing|nowhere|never|neither|nor|without|nil|absent|free (?:of|from)|"
                      r"lack of|unable to (?:document|find|locate|confirm|observe|identify|see)|"
                      r"could not (?:document|find|locate|confirm|observe|identify|see)|"
                      r"did not (?:show|reveal|find|observe|indicate|have)|does not (?:show|reveal|indicate|have)|"
                      r"(?:were|was|is|are) not)\b", re.I)
# NegEx's pseudo-negations: a cue that negates nothing a photo could show ("there is no doubt that mould is on the wall",
# "damage includes but is not limited to staining", "no one disputes the staining"); an absence needs a real cue
# (29 Nov round 4: an absent first reading of such a text was checked, and flagged the damage it states)
_PSEUDO_NEG = re.compile(r"\b(?:no doubt|without (?:a |any )?doubt|no question|not (?:limited|restricted|confined) to|"
                         r"not (?:only|just|merely|simply)|no one (?:disputes|denies|doubts|questions)|nothing but|"
                         r"not (?:uncommon|unusual)|(?:no|not) (?:less|fewer|more) than)\b|"
                         r"(?:\bnot|n't)\s+(?:be\s+|been\s+)?ruled out\b", re.I)
# a sound state says the same ("appears normal", "dry", "intact"), but only in the quote's own words and only when they
# name no damage beside it (29 Nov review: "water stains on the dry wall", "dry rot", "has yet to dry", "the wall is
# intact and the baseboard is swollen" and "intact but stained" are no negations)
# "dry" after "to" or a modal is a process, not a state: "has yet to dry", "should dry within 72 hours", "will be dry by
# Monday", "left to air dry" (29 Nov review); the wet thing is still wet. So is "dry" as a need or a time to come, with an
# adverb between too ("needs to fully dry", "left to air-dry", "has to be completely dry", "until the carpet is dry":
# 29 Nov round 2). A lookbehind cannot hold the adverb, so such a "dry" is masked before a sound state is read
# (_no_process); "found to be dry" and "appears to be dry" stay states
_DRY_PROCESS = re.compile(
    r"(?:\b(?:to|will|would|should|shall|can|could|must|may|might|air)"
    r"|\b(?:will|would|should|shall|must)\s+(?:\w+ly\s+)?be"
    r"|\b(?:needs?|needed|has|have|had|ought|expected|required|supposed|going|meant|yet)\s+to\s+(?:\w+ly\s+)?be)"
    r"[\s-]+(?:\w+ly[\s-]+)?dry\b"
    r"|\b(?:until|till|once|unless|if|before|whether)\b(?:(?!\b(?:but|however|whereas|although|though|while)\b)[^.;:])*?"
    r"\bdry\b", re.I)


def _no_process(s: str) -> str:
    """`s` with each "dry" that names a process, a need or a time to come masked (_DRY_PROCESS); same length, so every
    offset into `s` still holds."""
    return _DRY_PROCESS.sub(lambda m: m.group(0)[:-3] + "d#y", s or "")


_NEG_SOUND = re.compile(r"\b(?:appears? (?:normal|clean)|appeared (?:normal|clean)|(?:were|was|is|are) clean|"
                        r"dry(?!\s*-?\s*(?:rot\w*|wall|walls|ice|clean\w*|out)\b)|undamaged|intact|"
                        r"unaffected|unremarkable)\b", re.I)
# "unable to document" and the like say what the inspector could document: a note, never a check; any verb of finding
# out after "unable to" / "could not" ("we were unable to determine whether the ceiling is intact", "could not verify":
# 29 Nov round 2); "did not" keeps its own few ("did not see mould" is a plain negation)
_NOT_DOCUMENTED = re.compile(r"\b(?:(?:unable to|could not|couldn't|cannot|can not|can't|(?:was|were|is|are) not able to) "
                             r"(?:document|find|locate|confirm|observe|identify|determine|verify|establish|access|inspect|"
                             r"assess|evaluate|see|view|tell)|did not (?:document|find|locate|confirm|observe|identify))\b",
                             re.I)
# hedges, and uncertainty, which says nothing is there or not ("it is not clear whether mould is present", "not known if
# staining is present": NegEx read them as negations; 29 Nov round 2)
_HEDGE = re.compile(r"\b(?:possible|possibly|suspected|suspect|may|might|could be|appears? to be|appeared to be|likely|"
                    r"probable|probably|potential(?:ly)?|presumed|whether|not (?:clear(?! of)|known|certain|sure|determined)|"
                    r"(?:unclear|uncertain|unknown|undetermined) (?:whether|if))\b", re.I)
_CLAUSE = re.compile(r"[;:]|\b(?:but|however|whereas|although|though|while)\b|\.\s", re.I)
# words that never belong in a question about the photo (G14): conditions, negations, causes, attribution, numbers
_CAUSE = re.compile(r"\b(?:due to|caused by|because|consistent with|result(?:ed|ing)? from|from the|leak\w*|failed|"
                    r"failure|reported|stated|said|according|insured|tenant|adjuster|inspector|storm|hail|wind|flood\w*|"
                    r"fire|burst)\b", re.I)
_NUMBERS = re.compile(r"[#\d]+\S*")
_DOMAIN = re.compile(r"\b(?:car|cab|cars|hoistway|shaft|pit|machine room|elevators?|lifts?|hangers?|operators?|sills?|"
                     r"thresholds?|controllers?|cop|governors?|sheaves?|ropes?|car[- ]top|buffers?|rails?|motors?|"
                     r"drives?|wiring|harness\w*|circuit boards?|control boards?|boards?|relays?|enclosures?|"
                     r"escalators?|outlets?|receptacles?|breakers?|panelboards?|electrical panels?|breaker panels?|"
                     r"switchgear|switchboards?|bus ?bars?|junction box(?:es)?|disconnects?|transformers?|contactors?|"
                     r"fuses?|furnaces?|boilers?|pumps?|compressors?|"
                     # the rest of PART_GUIDE's electrical part ("burn marks around the light switch" read on the wall
                     # was not locked: 29 Nov round 4)
                     r"switch(?:es)?|conduits?)\b", re.I)
_SIGN_NOUN = re.compile(r"\b(?:signs?|signage|placards?|exit signs?)\b(?!\s+of\b)", re.I)
_CAR_WORDS = re.compile(r"\b(?:car|cab|elevator|lift)\b", re.I)
_WINDOW_WORDS = re.compile(r"\b(?:window|glass|glazing|pane|windows)\b", re.I)
_SPACE = re.compile(r"\s+")
PART_TEXT = {"ceiling": "the ceiling", "wall": "the wall", "floor": "the floor", "baseboard_trim": "the baseboard",
             "door": "the door", "window": "the window", "cabinet_counter": "the cabinets", "fixture": "the fixture",
             "shelving": "the shelving", "equipment": "the equipment", "inventory_contents": "the stock or boxes",
             "roof": "the roof", "plumbing": "the pipes", "electrical": "the electrical panel or wiring",
             "hvac": "the heating or air-conditioning unit", "signage": "the sign", "exterior": "the outside of the building",
             "elevator": "the elevator", "appliance": "the appliance", "furniture": "the furniture", "other": "the area shown"}
# substance words with no look of their own: "no water" can be checked only against what water itself looks like
WATER_LOOKS = ["standing_water", "wet_saturated_material"]
FIRE_LOOKS = ["burn_char", "soot_smoke_staining"]
# words for what damage looks like (whole words: "wiring", "flooring" and "stainless" are not damage words)
_DESCRIPTOR = re.compile(r"\b(?:stain(?:s|ed|ing)?|spot(?:s|ted|ting|ty)?|streak(?:s|ed|ing)?|rings?|tide ?marks?|"
                         r"water ?marks?|marks?|discolou?r\w*|rust(?:ed|y|ing)?|corro\w*|oxid\w*|roug(?:e|ing)|"
                         r"crack(?:s|ed|ing)?|fractur\w*|peel\w*|flak\w*|blister\w*|bubbl\w*|delamin\w*|"
                         r"mou?ld(?!ings?\b)\w*|"
                         r"mildew\w*|microb\w*|fung\w*|rot(?:ted|ten|ting)?|char(?:red|ring)?|burn\w*|scorch\w*|"
                         r"soot\w*|sag(?:s|ged|ging)?|collaps\w*|fallen|warp\w*|swell\w*|swollen|buckl\w*|cupp(?:ed|ing)|"
                         r"pool(?:ed|ing|s)?|puddl\w*|pond(?:ed|ing)|standing|accumul\w*|wet\w*|damp\w*|satur\w*|"
                         r"soak\w*|moist\w*|debris|rubble|missing|removed|holes?|gaps?|exposed|broken|shatter\w*|"
                         r"smash\w*|residue|dry|dried)\b", re.I)
_WATER_WORD = re.compile(r"\bwater|\bleak|\bintrusion|\bflood|\bmoisture", re.I)
_FIRE_WORD = re.compile(r"\bfire|\bsmoke", re.I)


def default_model() -> str:
    return getattr(settings, "model_claims", None) or settings.model_fast


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    for a, b in (("’", "'"), ("‘", "'"), ("“", '"'), ("”", '"'), ("–", "-"), ("—", "-")):
        s = s.replace(a, b)
    return _SPACE.sub(" ", re.sub(r"[^\w%#'\- ]+", " ", s)).strip()


def _norm_map(text: str) -> tuple[str, list[int]]:
    """The normalized text and, for each of its characters, the index in `text` it came from."""
    out, idx = [], []
    last_space = True
    for i, ch in enumerate(unicodedata.normalize("NFKC", text or "")):
        c = ch.lower()
        c = {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"}.get(c, c)
        if not re.match(r"[\w%#'\-]", c):
            c = " "
        if c == " ":
            if last_space:
                continue
            last_space = True
        else:
            last_space = False
        out.append(c)
        idx.append(i)
    while out and out[-1] == " ":
        out.pop()
        idx.pop()
    return "".join(out), idx


def find_quote(quote: str, text: str) -> tuple[int, int] | None:
    """Where the quote stands in the text (start, end), or None. Matched word for word up to spacing, case and
    punctuation; an ellipsis ("water ... ceiling") matches its pieces in order. Never a guess: no match, no span."""
    pieces = [p for p in re.split(r"\.\.\.|…", quote or "") if _norm(p)]
    if not pieces:
        return None
    nt, idx = _norm_map(text)
    if len(nt) != len(idx):
        return None
    spans, pos = [], 0
    for p in pieces:
        nq = _norm(p)
        i = nt.find(nq, pos)
        if i < 0:
            return None
        spans.append((idx[i], idx[i + len(nq) - 1] + 1))
        pos = i + len(nq)
    return spans[0][0], spans[-1][1]


def clause_of(text: str, start: int, end: int) -> str:
    """The quote with the words before it back to the last clause break: a negation reaches no further."""
    head = text[:start]
    cut = max((m.end() for m in _CLAUSE.finditer(head)), default=0)
    return text[cut:end]


def negated(s: str, own_from: int = 0) -> bool:
    """Does a quote's clause `s` say the thing is not there? A negation cue anywhere in it, or a sound word ("dry",
    "intact") in the quote's own words (s[own_from:]) when they name no damage of their own beside it."""
    s = _no_process(s)
    if _NEG_CUE.search(s):
        return True
    own = s[own_from:]
    return bool(_NEG_SOUND.search(own)) and not _names_damage(own)


def _names_damage(s: str) -> bool:
    """Do the words name damage once their sound words are taken out? ("intact but stained", "the dry wall")"""
    rest = _SOUND_WORD.sub(" ", _NEG_SOUND.sub(" ", s or ""))
    return bool(_DESCRIPTOR.search(rest) or _DAMAGED.search(rest))


def _states_damage(s: str) -> bool:
    """Does `s` state a damage outside its sound states and negations? ("the wall is intact and the baseboard is
    damaged", "minor smoke staining only; the room is otherwise intact"): a NegEx cue negates what follows it, up to
    the clause break."""
    t = s or ""
    for rx, _, _ in SOUND:
        t = rx.sub(lambda m: " " * len(m.group(0)), t)
    t = _SOUND_WORD.sub(lambda m: " " * len(m.group(0)), t)
    for rx in (_DESCRIPTOR, _DAMAGED):
        for m in rx.finditer(t):
            head = t[:m.start()]
            cut = max((x.end() for x in _CLAUSE.finditer(head)), default=0)
            if not _NEG_CUE.search(head[cut:]):
                return True
    return False


def _sentence(text: str, a: int, b: int) -> str:
    """The sentence of the unit that holds text[a:b]."""
    s = max((m.end() for m in re.finditer(r"[.!?]\s", text[:a])), default=0)
    m = re.search(r"[.!?](?:\s|$)", text[b:])
    return text[s:b + m.start() if m else len(text)]


# look words -> the damage types they name (29 Nov review: a statement whose reading gave its look word no type, "no
# mould" with damage [], was asked about damage of any kind, or about the part alone)
_LOOKS = [(re.compile(p, re.I), t) for p, t in [
    # whole words, as in _DESCRIPTOR: "stainless steel" is no stain
    (r"\bstain(?:s|ed|ing)?\b|\bspot(?:s|ted|ting|ty)?\b|\bstreak\w*|\brings?\b|\btide ?marks?\b|\bwater ?marks?\b|"
     r"\bdiscolou?r\w*", ["water_staining"]),
    (r"\bmarks?\b", ["water_staining", "soot_smoke_staining"]),
    (r"\brust(?:s|ed|y|ing)?\b|\bcorro\w*|\boxid\w*|\broug(?:e|ing)\b", ["rust_corrosion"]),
    (r"\bcrack\w*|\bfractur\w*", ["cracking"]),
    (r"\bpeel\w*|\bflak\w*|\bblister\w*|\bbubbl\w*|\bdelamin\w*", ["delamination_peeling"]),
    (r"\bmou?ld(?!ings?\b)\w*|\bmildew\w*|\bmicrob\w*|\bfung\w*|\brot(?:s|ted|ten|ting)?\b", ["possible_microbial_growth"]),
    (r"\bchar(?:red|ring)?\b|\bburn\w*|\bscorch\w*", ["burn_char"]),
    (r"\bsoot\w*", ["soot_smoke_staining"]),
    (r"\bresidue\b", ["soot_smoke_staining", "rust_corrosion"]),
    (r"\bsag(?:s|ged|ging)?\b|\bcollaps\w*|\bfallen\b", ["sagging_collapse"]),
    (r"\bwarp\w*|\bswell\w*|\bswollen\b|\bbuckl\w*|\bcupp(?:ed|ing)\b", ["swelling_warping"]),
    (r"\bpool(?:ed|ing|s)?\b|\bpuddl\w*|\bpond(?:ed|ing)\b|\bstanding\b|\baccumul\w*", ["standing_water"]),
    (r"\bwet(?:s|ted|ting|ness)?\b|\bdamp\w*|\bsatur\w*|\bsoak\w*|\bmoist\w*", ["wet_saturated_material"]),
    (r"\bdebris\b|\brubble\b", ["debris"]),
    (r"\bmissing\b|\bremoved\b|\bholes?\b|\bgaps?\b|\bexposed\b(?!\s+to\b)", ["missing_material"]),
    (r"\bbroken\b|\bshatter\w*|\bsmash\w*", ["broken_shattered"]),
]]


def look_types(words: str) -> tuple[list[str], str]:
    """(the damage types the look words name, those words): "no mould" -> possible_microbial_growth."""
    types, said = [], []
    for rx, t in _LOOKS:
        m = rx.search(words or "")
        if m:
            types += t
            said.append(m.group(0))
    return list(dict.fromkeys(types)), ", ".join(dict.fromkeys(said))


def clean_subject(subject: str, part: str) -> tuple[str, bool]:
    """The visual subject a photo question may carry (G14): no damage word, negation, cause, attribution or number.
    Returns (subject, cleaned): cleaned = something had to go; an empty result falls back to the part's own words."""
    orig = _SPACE.sub(" ", subject or "").strip(" .,;:")
    s = _NUMBERS.sub("", orig)
    s = _CAUSE.sub("", s)
    s = re.sub(r"\b(?:no|not|without|free of|any|signs? of|evidence of)\b", "", s, flags=re.I)
    s = _DESCRIPTOR.sub("", s)
    s = re.sub(r"\bwater\b|\bdamaged?\b|\bdamage\b", "", s, flags=re.I)
    s = _SPACE.sub(" ", s).strip(" .,;:-")
    for _ in range(3):
        s = re.sub(r"^(?:of|on|in|at|to|and|with|by|inside|within|around|near|along|under|underneath|above|below|"
                   r"behind|beneath|across|over|throughout)\s+|\s+(?:of|on|in|at|to|and|with|by|the|a)$", "", s,
                   flags=re.I).strip(" .,;:-")
    words = s.split()
    if len(words) > 8:
        s = " ".join(words[:8])
    if len(re.sub(r"\b(?:the|a|an|of|on|in|at|to|and)\b", "", s, flags=re.I).strip()) < 3:
        return PART_TEXT.get(part, "the area shown"), True
    if not re.match(r"(?i)^(?:the|a|an)\b", s):
        s = "the " + s
    base = orig if re.match(r"(?i)^(?:the|a|an)\b", orig) else "the " + orig
    return s, _norm(s) != _norm(base)


def condition_damage(words: str, damage: list[str], assertion: str) -> tuple[list[str], str]:
    """The damage types a condition can be checked against, and its kind: "look" (words for what can be seen:
    stains, rust, dry) or "substance" (water, fire, smoke with no word for a look). For an absent statement a
    substance is checked only against what it itself looks like: no water = no pooling and no wet material (stains
    alone never prove water: 28 Nov owner choice)."""
    dmg = [d for d in dict.fromkeys(damage or []) if d in DAMAGE_TYPES]
    if _DESCRIPTOR.search(words or ""):
        return (dmg or look_types(words)[0]), "look"  # look words the reader gave no type: the types they name
    if _WATER_WORD.search(words or ""):
        return (WATER_LOOKS if assertion == "absent" else list(dict.fromkeys(dmg + ["water_staining"] + WATER_LOOKS))), \
            "substance"
    if _FIRE_WORD.search(words or ""):
        return FIRE_LOOKS, "substance"
    return dmg, "look"


# parts a claim's part may stand for (a car floor is a floor and part of an elevator): used to accept a model's part
# when the glossary names a related one, and to match photo-v5's boxes
COMPAT = {"elevator": {"elevator", "door", "floor", "wall", "ceiling", "equipment", "electrical", "fixture", "other"},
          "door": {"door", "elevator", "wall"}, "equipment": {"equipment", "electrical", "elevator", "hvac", "appliance",
                                                             "plumbing", "other"},
          "electrical": {"electrical", "equipment", "elevator"}, "exterior": {"exterior", "wall", "window", "roof", "door"},
          "floor": {"floor", "elevator"}, "wall": {"wall", "elevator", "exterior"}, "ceiling": {"ceiling", "elevator"},
          "other": set(COMPONENTS_V5)}
# words -> the part they name and the parts a reading may give them (first match in the subject, then in the quote);
# a part outside that set is replaced ("jamb" read as baseboard, "circuit board" as a cabinet, "top of the car" as a
# ceiling, "this cavity" as a cabinet: 28 Nov reader eval)
GLOSSARY: list[tuple[re.Pattern, str, set[str]]] = [(re.compile(p, re.I), part, ok) for p, part, ok in [
    (r"\b(?:car|cab)[- ]?tops?\b|\btop of (?:the |an? )?(?:elevator |lift )?(?:car|cab)\b|\broof of (?:the |an? )?"
     r"(?:elevator |lift )?(?:car|cab)\b|\b(?:hoistway|shaft|pit)\b|\binterstitial\b", "elevator",
     {"elevator", "equipment"}),
    (r"\b(?:circuit|control|controller|main|logic|relay|drive) boards?\b|\bcontrollers?\b|\brelays?\b|"
     r"\bwiring harness\w*\b|\bharness\w*\b|\bgovernors?\b|\bsheaves?\b|\bropes?\b|\bhoist motors?\b|\bmachines?\b|"
     r"\bdrives?\b|\bbrakes?\b|\bencoders?\b|\b(?:control |controller )?enclosures?\b|\bCOP\b|\bcar operating panel\b|"
     r"\bcontrol (?:panel|cabinet)s?\b|\bsolder\b", "equipment", {"equipment", "electrical", "elevator"}),
    (r"\bjambs?\b|\bsills?\b|\bthresholds?\b|\bdoor (?:hangers?|operators?|tracks?|frames?)\b|\bhangers?\b|"
     r"\bcar operator\b|\bdoor operator\b|\bdoors?\b", "door", {"door", "elevator"}),
    (r"\bcavity\b|\bcavities\b", "other", {"other", "elevator", "equipment", "wall"}),
]]


# a part's own nouns: a subject that names the part read keeps it ("the ceiling near the front door" is a ceiling)
_PART_NOUNS = {k: re.compile(rf"\b(?:{v})\b", re.I) for k, v in {
    "ceiling": r"ceilings?", "wall": r"walls?|drywall|plaster|partitions?",
    "floor": r"floors?|flooring|carpet\w*|subfloor\w*|floor tiles?", "baseboard_trim": r"baseboards?|trim|skirting",
    "door": r"doors?|jambs?|thresholds?", "window": r"windows?|glass|glazing|panes?",
    "cabinet_counter": r"cabinets?|counters?|countertops?|vanit(?:y|ies)",
    "fixture": r"fixtures?|lights?|lamps?|sinks?|toilets?|faucets?", "shelving": r"shel(?:f|ves|ving)|racks?|racking",
    "roof": r"roofs?|roofing|shingles?", "plumbing": r"pipes?|piping|plumbing|drains?|supply lines?",
    "electrical": r"electrical|outlets?|receptacles?|breakers?|switch(?:es)?|conduits?|wiring",
    "hvac": r"hvac|ducts?|ductwork|vents?|air handlers?|furnaces?|condensers?", "signage": r"signs?|signage",
    "exterior": r"exterior|facade|siding|elevation", "elevator": r"elevators?|lifts?|cars?|cabs?",
    "appliance": r"appliances?|refrigerators?|fridges?|washers?|dryers?|ovens?|stoves?|dishwashers?",
    "furniture": r"furniture|chairs?|tables?|desks?|sofas?|couch(?:es)?",
    "inventory_contents": r"stock|boxes|goods|inventory|contents|merchandise"}.items()}
# where a place word starts ("near the front door", "around the ice machine"): the head of a subject comes before it
_LOCATIVE = re.compile(r"\b(?:near|around|behind|beside|next to|by|under|underneath|below|beneath|above|over|along|at|"
                       r"in front of|adjacent to|close to|across from|outside of)\b", re.I)
# ... and where the head noun of a subject ends for the part's own nouns: at any preposition ("the door near the ceiling",
# "the controller on the wall" name no ceiling or wall: 29 Nov review)
_HEAD_END = re.compile(rf"\b(?:of|on|in|inside|within|into|onto|with|from|for)\b|{_LOCATIVE.pattern}", re.I)


def _part_checks(part: str, quote: str, subject: str) -> tuple[str, str | None]:
    """Word-sense traps (the rules a reader would apply): "signs of water" is not a sign, "the roof of the car" is
    not a roof, a window needs a window word; then the glossary of parts a claim file names (elevator parts above
    all, which a general reader files under room parts). The glossary reads the head of the subject (then of the
    quote), never a place word after it: "the ceiling near the front door" stays a ceiling (29 Nov review)."""
    words = f"{quote} {subject}"
    if part == "signage" and not _SIGN_NOUN.search(words):
        part = "other"
    if part == "roof" and _CAR_WORDS.search(words):
        return "elevator", "the roof of a car or cab"
    if part == "window" and not _WINDOW_WORDS.search(words):
        part = "other"
    own = _PART_NOUNS.get(part)
    if (own is not None and own.search(_HEAD_END.split(subject or "", maxsplit=1)[0])
            and own.search(_LOCATIVE.split(quote or "", maxsplit=1)[0])):
        # the subject's own head names the part ("the window sill"; not "the controller on the wall"), and so do the
        # text's own words before any place word: "Rust on the brake drum" read as "the floor by the brake drum" is
        # the brake's (29 Nov round 4: the model's subject alone unlocked a machinery statement)
        return part, None
    for src in (subject, quote):
        head = _LOCATIVE.split(src or "", maxsplit=1)[0]
        for rx, p, ok in GLOSSARY:
            m = rx.search(head)
            if m:
                return (p, f"'{m.group(0)}' names {p}") if part not in ok else (part, None)
    return part, None


def unit_hash(text: str, kind: str, refs: list[str], context: str = "") -> str:
    req = {"text": text, "kind": kind, "refs": sorted(refs), "context": context, "v": READER_PROMPT_VERSION}
    return hashlib.sha256(json.dumps(req, sort_keys=True).encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------- the reading
def _photos_line(kind: str, refs: list[str], target: str | None, cite: str) -> str:
    if kind == "damage_item":
        return "The row is linked to one photo." if len(refs) <= 1 else f"The row is linked to {len(refs)} photos."
    if kind == "caption":
        lab = cite or (f"photo {re.sub(r'^[A-Z]+', '', target)}" if target else "its photo")
        return (f"This caption belongs to the photo labelled \"{lab}\". If two captions run together (\"Image 3: ... "
                f"Image 4: ...\" from a two-column page), use only the words that belong to \"{lab}\", even when they "
                "are split by the other caption.")
    if len(refs) <= 1:
        return "The text cites one photo."
    return f"The text cites {len(refs)} photos."


def build_prompt(text: str, *, kind: str, refs: list[str], target: str | None = None, context: str = "") -> str:
    from app.services.evidence import refs_in

    cite = next((text[a:b].strip() for k, a, b in refs_in(text) if k == target), "") if target else ""
    ctx = f"Context (the sentences around it, not to be read):\n{context.strip()}\n" if context.strip() else ""
    return PROMPT.format(kind_line=KIND_LINE.get(kind, "A text from the claim file."), context_block=ctx,
                         text=text.strip(), photos_line=_photos_line(kind, refs, target, cite), part_guide=PART_GUIDE,
                         damage_guide=DAMAGE_GUIDE)


def read_unit(text: str, *, kind: str, refs: list[str] | None = None, target: str | None = None, context: str = "",
              model: str | None = None, think: bool = False) -> dict:
    """The statements one unit makes about the photos it cites (`refs`, photo keys such as "P18"; a caption's or a
    row's own photo is `target`), checked by `settle`."""
    from app.vision.providers.ollama import OllamaProvider

    refs = list(dict.fromkeys(refs or ([target] if target else [])))
    model = model or default_model()
    prompt = build_prompt(text, kind=kind, refs=refs, target=target, context=context)
    prov = OllamaProvider()
    data, meta = prov.chat_json(model=model, system=SYSTEM, prompt=prompt, schema=READ_SCHEMA, task="claims_read",
                                num_predict=READ_PREDICT, think=think)
    calls, data2 = [meta], None
    notes = repair_notes(settle(text, kind=kind, refs=refs, target=target, data=data))
    if notes:
        # one repair (Decomposition Dilemmas, 2024: feeding the checks' messages back raised F1 from 24.9 to 67.7);
        # the second reading is kept only when it has fewer problems (settle_raw)
        again = (prompt + "\n\nA first reading of this text had these problems:\n" + "\n".join(f"- {n}" for n in notes)
                 + "\nRead the text again and give the whole answer.")
        data2, meta2 = prov.chat_json(model=model, system=SYSTEM, prompt=again, schema=READ_SCHEMA,
                                      task="claims_repair", num_predict=READ_PREDICT, think=think)
        calls.append(meta2)
    raw = {"first": data, "repair": data2}
    out = settle_raw(text, kind=kind, refs=refs, target=target, raw=raw) or settle(text, kind=kind, refs=refs,
                                                                                    target=target, data=data)
    out["raw"] = raw  # the model's own answers: today's code settles them again when the code checks change
    out["meta"] = {**meta, "prompt_version": READER_PROMPT_VERSION, "claims_version": VERSION, "calls": len(calls),
                   "latency_s": round(sum(m.get("latency_s") or 0 for m in calls), 2)}
    out["hash"] = unit_hash(text, kind, refs, context)
    return out


def repair_notes(read: dict) -> list[str]:
    """What the code checks found wrong in a reading, in words the reader can act on."""
    notes = []
    for c in read.get("claims") or []:
        if c.get("doubtful") and c["assertion"] in ("present", "possible"):
            notes.append(f"\"{c['quote']}\": its words say the thing is NOT there, but it was read as {c['assertion']}.")
        elif c.get("doubtful"):
            notes.append(f"\"{c['quote']}\": it was read as absent, but its words do not say anything is missing.")
    for d in read.get("dropped") or []:
        if d.get("why") == "the quote is not in the text":
            notes.append(f"\"{d['quote']}\" is not word for word in the text: copy the quote exactly.")
    return notes


def _merged_captions(text: str) -> bool:
    return len(re.findall(r"\b(?:photo(?:graph)?|picture|pic|image|figure|fig\.?)\s*#?\s*\d{1,3}\s*[:.\-–]", text,
                          re.I)) >= 2


def settle(text: str, *, kind: str, refs: list[str], target: str | None, data: dict) -> dict:
    """The code checks on a model reading (the module docstring). Pure: unit-tested without a model.
    Returns {claims, dropped, not_visual, notes, describes}; each claim carries `photos` (keys), `scope`, and
    `checkable` (False with `why_not` for a statement that is kept but not checked against a photo)."""
    from app.services.evidence import refs_in

    refs = [r for r in dict.fromkeys(refs) if r]
    merged = kind == "caption" and _merged_captions(text)
    claims, dropped, seen = [], [], set()
    for s in (data.get("claims") or [])[:MAX_CLAIMS]:
        quote = (s.get("quote") or "").strip()
        span = find_quote(quote, text)
        if span is None:
            dropped.append({"quote": quote[:200], "why": "the quote is not in the text"})
            continue
        q = text[span[0]:span[1]]
        if not _content_left(q):
            dropped.append({"quote": quote[:200], "why": "the quote is only a photo reference"})
            continue
        assertion = s.get("assertion") if s.get("assertion") in ASSERTIONS else "present"
        clause = clause_of(text, span[0], span[1])
        own = len(clause) - (span[1] - span[0])  # where the quote's own words start in its clause
        at = span[1] - len(clause)  # where the clause starts in the text
        rm = _REMOVAL.search(clause)
        removed = None  # where the removal verb ends: what it removed is now missing
        if rm and (assertion == "past_action" or (assertion in ("present", "possible") and rm.start() >= own)) \
                and _removal_stated(text, span[0], at + rm.start()):
            head, after = _removed_head(text, at + rm.start(), at + rm.end())
            if _SUBSTANCE.fullmatch(head) or _PRONOUN.fullmatch(head) or _put_back(text, at + rm.end()):
                # "standing water was removed", "mould was removed from the wall": the thing removed is gone, and
                # nothing of it is left for a photo to show (29 Nov review); nor of "drywall was removed and replaced",
                # and "crews removed it" names nothing (29 Nov round 2)
                assertion = "past_action"
            else:
                assertion, removed = "present", after  # "drywall was removed" leaves drywall missing
        elif assertion == "past_action" and _DOC_VERB.search(clause) and not _REPAIR.search(clause):
            # "the adjuster measured 14 LF of damaged baseboard" saw damaged baseboard: a state a photo can show; "it
            # was noted that the damaged drywall had been replaced" did not
            assertion = "present"
        elif assertion in ("present", "possible") and _PAST_REPAIR.search(q):
            assertion = "past_action"  # "the damaged drywall had been replaced": the damage is gone
        # photos: the unit's own references; the model only says which of them the statement is about (a damage row
        # that cites several photos is a statement about them together, like a report sentence: 29 Nov review)
        if kind == "caption" or len(refs) <= 1:
            photos, scope = ([target] if target else refs[:1]), "one"
        else:
            about = [k for k, _, _ in refs_in(s.get("about") or "") if k in refs]
            photos = list(dict.fromkeys(about)) or refs
            scope = s.get("scope") if s.get("scope") in SCOPES else "together"
            if len(photos) == 1 and scope in ("together", "each"):
                scope = "one"
            if len(photos) > 1 and scope == "one":
                scope = "together"
            if scope == "each" and not re.search(r"\b(?:each|all|every|both)\b", text, re.I):
                scope = "together"  # the each-photo reading needs the text's own word for it
        part = s.get("part") if s.get("part") in COMPONENTS_V5 else "other"
        subject_raw = (s.get("visual_subject") or "").strip()
        part, trap = _part_checks(part, q, subject_raw)
        subject, cleaned = clean_subject(subject_raw, part)
        # conditions, each with the damage types it can be checked against
        conds = []
        for c in (s.get("conditions") or [])[:4]:
            words = (c.get("words") or "").strip()
            if words and find_quote(words, text) is None:
                words = ""  # not the text's words: keep the types, not the words
            # an absence typed "other" names no type of what is not there; its words do ("the ceiling shows no mould"
            # typed "other" was asked about any visible damage: 29 Nov round 2)
            damage = [d for d in c.get("damage") or [] if not (assertion == "absent" and d == "other")]
            if assertion == "absent" and not words and not set(damage) & set(DAMAGE_TYPES):
                # no words and no types of its own: what the absence says is not there comes from its own negated
                # words (_absent_conditions), never from every look word of the quote ("the stained ceiling shows no
                # mould" is no statement about stains: 29 Nov review)
                continue
            dmg, kind_c = condition_damage(words or q, damage, assertion)
            if set(dmg) <= {"other"} and _DAMAGED.search(words or q):
                dmg, kind_c = list(ANY_DAMAGE), "any"  # "damaged baseboard": damage of any kind
            if dmg:
                conds.append({"words": words[:80], "damage": dmg, "kind": kind_c})
        if not conds and assertion in ("present", "possible") and _DAMAGED.search(q):
            conds = [{"words": _DAMAGED.search(q).group(0), "damage": list(ANY_DAMAGE), "kind": "any"}]
        if removed is not None:
            # a removal names what is now missing; a condition before it, or in the object of an active one, was the
            # removed material's old state ("wet drywall was removed", "crews removed the wet drywall": the cut-out is
            # seen, the wet drywall is gone), one after it is seen now ("..., exposing wet studs")
            conds = [c for c in conds if c["words"] and "missing_material" not in c["damage"]
                     and (find_quote(c["words"], text) or (0, 0))[0] >= removed]
            conds.append({"words": rm.group(0), "damage": ["missing_material"], "kind": "look"})
        no_condition = False
        if assertion == "absent" and not conds:
            conds = _absent_conditions(text, span)
            no_condition = not conds
        # assertion against the words (NegEx-style cues in the quote's own clause, and one right after a short quote;
        # hedges)
        neg = negated(clause, own) or bool(_POST_NEG.match(_no_process(text)[span[1]:]))
        hedge = bool(_HEDGE.search(clause))
        why_not, doubtful = None, False
        if assertion in ("present", "possible") and neg and conds:
            doubtful, why_not = True, "the words say it is not there, the reading says it is"
        elif assertion == "absent" and not neg:
            doubtful, why_not = True, "the reading says it is not there, the words do not"
        if assertion == "present" and hedge:
            assertion = "possible"
        if no_condition and not why_not:
            why_not = "the reading names no condition"
        if (not conds and assertion in ("present", "possible") and not neg and not why_not
                and look_types(_SOUND_WORD.sub(" ", q))[0]):
            # "Brown water stains on the ceiling" read with no condition is never a statement of the part alone; and
            # code never makes the condition up, which would flag a true "stainless steel sink" or "standing seam
            # roof" caption: a reading only loses by the checks (29 Nov review)
            why_not = "the words name a damage the reading does not"
        why_not, not_documented = _why_not(assertion, clause, q, conds, scope, why_not)
        in_unit = bool(_head_in(subject_raw or PART_TEXT.get(part, ""), text)) and not _demonstrative(subject_raw, q)
        count = s.get("count") if isinstance(s.get("count"), int) and 0 < s.get("count") < 100 else None
        if count is not None and not re.search(rf"\b{count}\b|\b{_NUM_WORDS.get(count, '@@')}\b", q, re.I):
            count = None  # a number the quote does not state
        claim = {"quote": q.strip(), "span": list(span), "assertion": assertion, "photos": photos, "scope": scope,
                 "visual_subject": subject, "subject_cleaned": cleaned, "part": part, "part_note": trap,
                 "conditions": conds, "extent": EXTENT_CODE.get(s.get("extent")),
                 "severity": SEVERITY_CODE.get(s.get("severity")), "count": count,
                 "doubtful": doubtful, "from_context": not in_unit, "merged_caption": merged,
                 "domain": bool(_DOMAIN.search(f"{q} {subject_raw}")), "not_documented": not_documented,
                 "hedged": hedge, "checkable": not (doubtful or why_not), "why_not": why_not}
        claim = amend(text, claim, kind=kind)
        for cl in [claim] + _coordinated(claim, q):
            key = (cl["assertion"], cl["part"], cl["visual_subject"].lower(),
                   tuple(sorted(d for c in cl["conditions"] for d in c["damage"])), tuple(cl["photos"]))
            if key in seen:
                continue
            seen.add(key)
            claims.append(cl)
    claims = _unit_pass(claims, text)
    nv = [{"words": str((x or {}).get("words") or "")[:120], "why": (x or {}).get("why") or "other"}
          for x in (data.get("not_visual") or [])[:4]]
    return {"claims": claims, "dropped": dropped, "not_visual": nv, "notes": (data.get("notes") or "")[:300],
            "describes": any(c["assertion"] in ("present", "absent", "possible") for c in claims), "version": VERSION}


ANY_DAMAGE = tuple(d for d in DAMAGE_TYPES if d != "other")
_DAMAGED = re.compile(r"\bdamaged?\b|\bdamage to\b|\bimpact(?:ed)?\b", re.I)
_REMOVAL = re.compile(r"\b(?:removed|cut out|cut away|torn out|taken out|demolished|stripped|pulled (?:up|out)|"
                      r"gutted)\b", re.I)
_DOC_VERB = re.compile(r"\b(?:measured|photographed|documented|observed|noted|inspected|found|recorded|saw|seen|"
                       r"identified|confirmed)\b", re.I)
_COMPARATIVE = re.compile(r"\b(?:lesser|greater|more|less|worse|better|smaller|larger|than|compared|comparison|"
                          r"as would be expected|similar to)\b", re.I)
_COMPARE_STRONG = re.compile(r"\bcompared (?:to|with)\b|\bas (?:would be |was |is )?expected\b|\bin comparison\b|"
                             r"\bfor comparison\b|\bsimilar to\b|\bthan (?:in |at |on |for )?(?:the )?(?:car|cab|photo|"
                             r"image|picture|other|before|previous|earlier|last)\b", re.I)
_CAUSE_ONLY = re.compile(r"\b(?:caused by|due to|because of|consistent with|result(?:ed|ing)? from|attributed to|"
                         r"originat\w+|started|began)\b", re.I)
_PART_WORD = r"(ceilings?|walls?|floors?|doors?|windows?|cabinets?|roofs?)"
_COORD = re.compile(rf"\b{_PART_WORD}\b(?:\s*,\s*(?:the\s+)?{_PART_WORD})*\s*,?\s*(?:and|or|&|nor)\s+(?:the\s+|its\s+)?"
                    rf"{_PART_WORD}\b", re.I)
_PART_OF_WORD = {"ceiling": "ceiling", "wall": "wall", "floor": "floor", "door": "door", "window": "window",
                 "cabinet": "cabinet_counter", "roof": "roof"}
# repairs and removals (29 Nov review): "the damaged drywall had been replaced" and "standing water was removed" say
# the damage is gone; "drywall was removed" leaves drywall missing
_REPAIR_WORDS = (r"(?:replaced|repaired|reinstalled|re-installed|patched|painted|repainted|extracted|cleaned|dried|"
                 r"remediated|treated|restored|refinished|resurfaced)")
_REPAIR = re.compile(rf"\b{_REPAIR_WORDS}\b", re.I)
_PAST_REPAIR = re.compile(rf"\b(?:was|were|is|are|been)\s+(?:\w+ly\s+|since\s+|already\s+|then\s+|later\s+)?"
                          rf"{_REPAIR_WORDS}\b", re.I)
_SUBSTANCE = re.compile(r"water|moisture|mou?ld|mildew|growth|debris|rubble|soot|smoke|residue|sludge|mud|silt|"
                        r"sediment|fluids?|liquids?|stains?|staining|odou?rs?|contamina\w*|sewage|ash|dust|puddles?|"
                        r"pooling|condensation|rust|corrosion", re.I)
_BE_END = re.compile(r"(?:\s*\b(?:was|were|is|are|been|being|be|has|have|had|get|got|gets|then|since|already|also|"
                     r"subsequently|previously|later|all|completely|fully|partially|properly)\b)+\s*$", re.I)
# "otherwise intact", "intact apart from ...": a sound state relative to a damage the unit states
# the same without "but" and "only" (they split clauses more often than they name an exception): a specific absence said
# with an exception ("the room is otherwise dry", "no staining, apart from the ceiling tile") allows what it excepts
_EXCEPT_NAMED = re.compile(r"\b(?:otherwise|apart from|aside from|except(?: for)?|other than|besides|save for)\b", re.I)
_EXCEPT = re.compile(r"\b(?:otherwise|apart from|aside from|except|other than|besides|save for|but|only)\b", re.I)
# a removal named as a place or a time of something else (_removal_stated)
_SUBORDINATE = re.compile(r"\b(?:where|wherever|after|when|whenever|once|since|before|until|while|because|if|though|"
                          r"although|now that)\b", re.I)
_DETERMINER_END = re.compile(r"\b(?:the|a|an|this|that|these|those|its|their|our|his|her|any|some|each|every)\s+$", re.I)
_RELATIVE_END = re.compile(r"\b(?:that|which|who)\s+(?:(?:was|were|is|are|has|have|had|been|being|be)\s+)+(?:\w+ly\s+)?$",
                           re.I)
# a removal still to come ("the wet drywall will be removed", "needs to be removed"): nothing is missing yet; with any
# one adverb between ("must first be removed", "will then be removed", "should still be removed": 29 Nov round 4)
_FUTURE_END = re.compile(r"\b(?:will|shall|would|should|must|to|can|could|may|might)\s+(?:\w+\s+)?(?:be|have been)\s+"
                         r"(?:\w+\s+)?$", re.I)
# what a removal took out put back or replaced later in its sentence ("drywall was removed and replaced", "carpet was
# removed, dried and reinstalled", "... and new drywall was installed"): nothing of the removal is left to show
_PUT_BACK = re.compile(r"\b(?:replaced|reinstalled|re-installed|installed|put back|reattached|re-attached|rehung|"
                       r"re-hung|reset|restored|reinstated|repaired|patched|rebuilt)\b", re.I)
# a removed thing named only by a pronoun ("crews removed it", "they were removed") is named elsewhere
_PRONOUN = re.compile(r"it|its|they|them|this|that|these|those|everything|all|some|both|one|ones|which|what|something|"
                      r"anything", re.I)


def _put_back(text: str, b: int) -> bool:
    """Is what the removal verb ending at text[b] took out put back later in its sentence (_PUT_BACK)?"""
    m = re.search(r"[.!?](?:\s|$)", text[b:])
    return bool(_PUT_BACK.search(text[b:b + m.start()] if m else text[b:]))


def _removed_head(text: str, a: int, b: int) -> tuple[str, int]:
    """(the word naming what a removal verb (text[a:b]) removed, where the words about the removed thing end): the
    last word before it ("standing water was removed", "drywall removed to the studs"), or, in the active voice, the
    last word of its object ("crews removed the standing water from the floor"), whose words are the removed thing's
    too ("crews removed the wet drywall": its old state)."""
    pre = text[:a]
    passive = bool(re.search(r"\b(?:was|were|is|are|been|being|be|got|get|gets)\s+(?:\w+ly\s+)?$", pre, re.I))
    seg = re.split(r"[.;:,(]|\b(?:from|in|on|at|to|along|throughout|within|under|behind|near|and|after|before|during|"
                   r"by|with|for|prior|due|because|so|which|that|exposing|revealing|leaving|showing)\b", text[b:],
                   maxsplit=1, flags=re.I)[0]
    obj = re.findall(r"[A-Za-z]+", seg)
    if obj and not passive:
        return obj[-1], b + len(seg)
    before = re.findall(r"[A-Za-z]+", _BE_END.sub("", pre))
    return (before[-1] if before else (obj[-1] if obj else "")), b


def _removal_stated(text: str, qa: int, a: int) -> bool:
    """Is the removal verb at text[a:] what the present statement quoted from text[qa:] says ("wet drywall was
    removed", "crews removed the wet drywall"), not a place or a time it names for another damage ("mould remains on
    the wall where the wallpaper was removed", "rust behind the removed panel", "rust on the frame that was removed")?
    (29 Nov review: the other damage was dropped for missing material). Nor one denied or still to come ("the drywall
    was not removed", "has yet to be removed", "will be removed": 29 Nov round 2)."""
    pre = text[qa:a]
    seg = re.split(r"[,;:]", pre)[-1]
    if (_DETERMINER_END.search(pre) or _RELATIVE_END.search(pre) or _NEGATOR.search(seg) or _NEGATOR_FAR.search(seg)
            or _FUTURE_END.search(seg)):
        return False
    return not _SUBORDINATE.search(_BE_END.sub("", seg))


_LITTLE = re.compile(r"\b(?:hardly|barely|scarcely) any\b|\b(?:little|next|close) to no\b|\b(?:virtually|almost|practically|"
                     r"nearly) no\b", re.I)
_NEG_ACTION = re.compile(rf"(?:\b(?:not|never|yet to)|n't)\s+(?:\w+\s+){{0,2}}?(?:been\s+)?(?:{_REPAIR_WORDS}|"
                         r"removed|cut out|cut away|torn out|taken out|demolished|stripped|pulled (?:up|out)|gutted|"
                         r"fixed|mitigated|addressed)\b", re.I)


def _why_not(assertion: str, clause: str, q: str, conds: list[dict], scope: str | None,
             why_not: str | None) -> tuple[str | None, bool]:
    """(why a statement is kept but not checked, does it say what the inspector could document): settle's rules, shared
    with amend so a statement amend turns into an absence gets them too (29 Nov review)."""
    if assertion in ("planned", "reported", "past_action"):
        why_not = {"planned": "planned or recommended work", "reported": "what a person said or reported",
                   "past_action": "something done earlier"}[assertion]
    not_documented = assertion == "absent" and bool(_NOT_DOCUMENTED.search(clause))
    if not_documented and not why_not:
        why_not = "says what the inspector could document"
    if not why_not and _LITTLE.search(clause):
        why_not = "says a little is there, not none"  # "hardly any staining": neither a presence nor an absence
    if not why_not and assertion == "absent" and _NEG_ACTION.search(clause):
        why_not = "the negation is about work not done"  # "the water was not removed": the water is still there
    if scope == "comparison" and not why_not:
        why_not = "a comparison"
    if not why_not and (_COMPARE_STRONG.search(q) or (not conds and assertion in ("present", "possible")
                                                     and _COMPARATIVE.search(q))):
        # "albeit to a lesser degree than car #1"; "as would be expected compared to the space in car #1": a negation
        # elsewhere in the sentence is not about the thing compared with (28 Nov reader eval)
        why_not = "a comparison"
    if _CAUSE_ONLY.search(q) and not any(_DESCRIPTOR.search(c["words"] or "") for c in conds) and not why_not:
        why_not = "a cause"  # "the loss was caused by a failed supply line"
    return why_not, not_documented


def _absent_conditions(text: str, span: tuple[int, int] | list[int]) -> list[dict]:
    """What an absence statement whose reading named no condition says is not there, from its own words (29 Nov review:
    "the ceiling shows no mould" was asked as no damage of any kind): the look words its negation governs ("no mould",
    "free of debris"), else a substance ("no water damage": what water itself looks like), else a sound state ("is
    intact", "appears dry"), and any damage only for "no damage" itself. [] when the words name nothing to ask."""
    whole = clause_around(text, span[0], span[1])  # the quote's clause, on to the next clause break
    at = span[1] - len(clause_of(text, span[0], span[1]))  # where that clause starts in the text
    own = text[span[0]:at + len(whole)]  # the quote's own words and the words after it in the clause
    m = _NEG_CUE.search(own)
    scope = own[m.end():] if m else own
    # the negation reaches no further than its own noun phrase ("no mould on the ceiling, which shows staining")
    scope = re.split(r"\b(?:which|that|where|while|whereas|and|with|but|although|though)\b", scope, maxsplit=1,
                     flags=re.I)[0]
    # nor does it reach an exception ("intact apart from a small stain": the stain is no thing the text says is absent;
    # 29 Nov round 3)
    scope = _EXCEPT.split(scope, maxsplit=1)[0]
    types, said = look_types(scope)
    if types:
        return [{"words": said[:80], "damage": types, "kind": "look"}]
    for rx, dmg in ((_WATER_WORD, WATER_LOOKS), (_FIRE_WORD, FIRE_LOOKS)):
        w = rx.search(scope)
        if w:
            return [{"words": w.group(0)[:80], "damage": list(dmg), "kind": "substance"}]
    sound = sound_conditions(whole, span[0] - at)
    if sound:
        return sound
    if _DAMAGED.search(scope):
        return [{"words": _DAMAGED.search(scope).group(0), "damage": list(ANY_DAMAGE), "kind": "any"}]
    return []


def _any_condition(c: dict) -> bool:
    """Does an absence say "no damage" of any kind, or "undamaged by water" (a sound state narrowed to what water or
    fire looks like: sound_conditions)?"""
    return any(x.get("kind") == "any" or len(set(x.get("damage") or [])) >= 8
               or (x.get("kind") == "substance" and SOUND[0][0].search(x.get("words") or ""))
               for x in c.get("conditions") or [])


def _unit_pass(claims: list[dict], text: str) -> list[dict]:
    """Unit-wide rules, once each statement is settled: "intact" or "no damage" said beside a damage the same unit
    states ("minor smoke staining only; the room is otherwise intact", "ceiling tiles stained but intact") is relative
    to that damage, not a check of its own (29 Nov review)."""
    stated = any(c["assertion"] in ("present", "possible") and c.get("conditions") for c in claims)
    out = []
    for c in claims:
        if c["assertion"] == "absent" and c.get("checkable") and _any_condition(c):
            span = c.get("span") or find_quote(c.get("quote") or "", text) or (0, len(text))
            if stated or _EXCEPT.search(text) or _states_damage(_sentence(text, span[0], span[1])):
                c = {**c, "checkable": False, "why_not": "intact apart from the damage the text names"}
        elif c["assertion"] == "absent" and c.get("checkable"):
            span = c.get("span") or find_quote(c.get("quote") or "", text) or (0, len(text))
            if _EXCEPT_NAMED.search(_sentence(text, span[0], span[1])):
                c = {**c, "checkable": False, "why_not": "said apart from something the text names"}
        out.append(c)
    return out


def _content_left(quote: str) -> bool:
    """Is there more to the quote than photo references and filler? ("Photo 3" alone is not a statement)"""
    from app.services.evidence import refs_in

    q = quote
    for _, a, b in sorted(refs_in(quote), key=lambda r: -r[1]):
        q = q[:a] + " " + q[b:]
    words = [w for w in re.findall(r"[a-z]+", _norm(q)) if w not in _STOP and len(w) > 2]
    return bool(words)


def _coordinated(claim: dict, quote: str) -> list[dict]:
    """"No visible mould on the walls or the ceiling": one statement per part named, as the prompt asks; the reader
    sometimes gives the first part only. The other parts get a copy of the statement with their own subject."""
    m = _COORD.search(quote)
    if not m:
        return []
    named = [_PART_OF_WORD[w.lower().rstrip("s")] for w in re.findall(_PART_WORD, m.group(0), re.I)
             if w.lower().rstrip("s") in _PART_OF_WORD]
    named = list(dict.fromkeys(named))
    if len(named) < 2 or claim["part"] not in named:
        return []
    return [{**claim, "part": p, "visual_subject": PART_TEXT[p], "subject_cleaned": True,
             "part_note": "split from a statement naming several parts"} for p in named if p != claim["part"]]


_NUM_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine",
              10: "ten", 11: "eleven", 12: "twelve"}
_STOP = {"the", "a", "an", "of", "on", "in", "at", "to", "and", "or", "with", "its", "this", "that", "these", "those",
         "area", "side", "part", "surface", "top", "bottom", "inside", "outside", "upper", "lower", "left", "right"}


def _head_in(subject: str, text: str) -> bool:
    """Does the unit itself name the subject? (a content word of it, or its stem, appears in the unit)"""
    t = _norm(text)
    words = [w for w in re.findall(r"[a-z]+", _norm(subject)) if w not in _STOP and len(w) > 2]
    return any(re.search(rf"\b{re.escape(w[:max(4, len(w) - 2)])}", t) for w in words) if words else False


def _demonstrative(subject: str, quote: str) -> bool:
    """"This cavity", "the same area", "it": the unit points at something named elsewhere."""
    heads = [w for w in re.findall(r"[a-z]+", _norm(subject)) if w not in _STOP and len(w) > 2]
    nq = _norm(quote)
    if re.match(r"^(?:it|they|these|those)\b", nq):
        return True
    return any(re.search(rf"\b(?:this|that|these|those|same|said)\s+(?:\w+\s+)?{re.escape(w[:max(4, len(w) - 2)])}", nq)
               for w in heads)


# ---------------------------------------------------------------- amendments (code readings the small reader misses)
# 28 Nov dev error analysis: qwen3.5:4b read four of five "sound state" texts ("the window glass is intact", "the floor is
# clean and clear") as a present statement naming no damage, which a photo of broken glass then "showed" by showing
# the glass; and it left extent and severity "not stated" on every amount text ("the entire ceiling", "a small spot",
# "..., Minor"), so the amount was never asked. Code reads both from the words; a reading only loses by it (a sound
# state becomes the absence statement it is; an amount adds a question whose answer can only make a "Partly" note).
# amend-2 (29 Nov review): a sound state converts only when it is the quote's own and its clause names no other damage;
# the converted absence gets settle's absence rules (could not document, a comparison, hedged); amounts come from the
# quote, the words right after it, or a damage row's severity column, never from another part's words
# amend-3 (29 Nov round 2): "dry" as a need or a time to come is no state ("needs to fully dry", "until it is dry"); a
# removal denied, still to come, put back or named by a pronoun leaves nothing missing; an absence typed "other" is read
# from its words; uncertainty ("not clear whether") is a hedge; any "could not determine/verify" is a note; a repaired
# flip needs its cue right before the quote, with only its noun phrase between
# amend-4 (29 Nov round 3): "intact apart from a small stain" names no stain as absent; "hardly any" and "almost no" say a
# little is there; "was not removed / repaired" negates work, not the thing
# amend-5 (29 Nov round 4): an absence whose only cue is a pseudo-negation ("no doubt that", "not limited to"), or whose
# words deny a sound state ("not yet dry", "none of the tiles are intact"), is not checked; a removal still to come
# with any adverb ("must first be removed") leaves nothing missing; a part kept from the model's subject must be named
# by the text's own words too; "switch" and "conduit" lock a statement like the other electrical parts
AMEND_VERSION = "amend-5"
_COPULA = (r"(?:is|are|was|were|be|been|being|appears?|appeared|looks?|looked|seems?|seemed|remains?|remained|stays?|"
           r"stayed|left)")
# a negation right after a short quote is the quote's own ("Mould growth" | "was not observed on the walls"; "The
# floor" | "appeared dry"); never across "and", "or", "but" or a relative clause
_POST_NEG = re.compile(r"^[\s,]*(?:(?!(?:and|or|but|with|while|whereas|which|that|who|where)\b)[\w'-]+[\s,]+){0,5}?"
                       r"(?:(?:(?:was|were|is|are|has been|have been|had been)\s+(?:not|never)|wasn't|weren't|isn't|"
                       r"aren't|hasn't|haven't|hadn't)\s+(?:\w+\s+)?(?:observed|seen|found|noted|noticed|visible|present|"
                       r"evident|apparent|detected|identified|documented|located)\b|"
                       rf"{_COPULA}\s+(?:\w+\s+)?(?:dry|intact|undamaged|unaffected|unremarkable|clean|normal)\b)", re.I)
_NOT_NEG_WORD = r"(?:(?!(?:not|never|no|hardly|barely)\b)\w+\s+)?"  # one adverb ("appears completely dry"), never a negator
# a sound state and what it says is not there: "intact" = no damage of any kind; "clean" = no stains, soot or debris;
# "clear" = no debris or standing water; "dry" = no wet material or standing water (the owner's 28 Nov rule for "no
# water": checked only against what water itself looks like)
SOUND = [
    (re.compile(r"\b(?:intact|undamaged|unaffected|unharmed|unremarkable|unscathed|unblemished|"
                r"in (?:good|sound|fair|normal|excellent) (?:condition|repair|shape|order)|structurally sound|"
                rf"{_COPULA}\s+{_NOT_NEG_WORD}(?:normal|sound|fine|good)\b|not damaged|"
                r"no (?:visible |apparent |obvious |observable |noticeable )?damage|"
                r"free (?:of|from) (?:any |visible )?damage)\b", re.I), list(ANY_DAMAGE), "any"),
    (re.compile(r"\bclean\b(?!\s*-?\s*(?:up|out|rooms?|ed|ing)\b)", re.I),
     ["water_staining", "soot_smoke_staining", "debris"], "look"),
    (re.compile(rf"\b{_COPULA}\s+{_NOT_NEG_WORD}(?:clean (?:and|&) )?clear\b(?!\s+(?:that|view|photo|image|picture|shot|"
                r"sign|evidence|indication|plastic|glass|coat\w*|seal\w*|tape|lens\w*|cover\w*)\b)|\bclear of\b", re.I),
     ["debris", "standing_water"], "look"),
    # not "dry rot", "dry-rotted", "dry wall", and not a process ("has yet to dry", "left to dry", "will dry out",
    # "should dry within 72 hours": sound_conditions masks those, _no_process)
    (re.compile(r"\bdry\b(?!\s*-?\s*(?:rot\w*|wall|walls|ice|clean\w*|out)\b)", re.I), list(WATER_LOOKS), "look"),
]
_SOUND_WORD = re.compile(r"\b(?:intact|undamaged|unaffected|unharmed|unremarkable|unscathed|unblemished|normal|sound|fine|"
                         r"good|clean|clear|dry|condition)\b", re.I)
_NEGATOR = re.compile(r"(?:\b(?:not|never|no longer|nor|neither|hardly|barely|isn't|aren't|wasn't|weren't)|n't)\s+"
                      r"(?:\w+\s+){0,2}$", re.I)
# ... and the ones that reach further back in the clause ("none of the ceiling tiles are intact", "the glass failed to
# remain intact", "few of the tiles remain intact")
_NEGATOR_FAR = re.compile(r"\b(?:none of|not all|not every|few|failed to|fails to|no longer|yet to|hardly any|barely any|"
                          r"scarcely any)\b", re.I)


def _governed(pre: str, notes: bool = True) -> bool:
    """Does a negation cue in `pre` reach its end, with nothing between but a noun phrase and a verb ("no tiles are" |
    "intact", "not one tile is" | "intact"; never "no stains were found and the glass is" | "intact")? notes=False
    leaves out "unable to confirm" and the like: "we were unable to confirm the ceiling is intact" is a note of what the
    inspector could document, kept with its sound state."""
    cues = [m for m in _NEG_CUE.finditer(pre or "") if notes or not _NOT_DOCUMENTED.match(pre, m.start())]
    return bool(cues) and not re.search(r"[,;]|\b(?:and|or|but|with|while|whereas|which|that|who|where)\b",
                                        pre[cues[-1].end():], re.I)


_SOUND_NAMES = ("intact", "clean", "clear", "dry")  # SOUND's states, in its order


def _denied_states(text: str, span: tuple[int, int] | list[int]) -> list[tuple[str, set[str]]]:
    """(state, the damage types it rules out) for each sound state a negation denies in a quote's clause and the words
    right after the quote ("the carpet is not yet dry", "the carpet | is no longer dry", "none of the tiles are intact",
    "the floor is not clean"). Such words say the damage IS there: no absence reading of them is checked (29 Nov round
    4: "the carpet is not yet dry" read absent was asked whether the carpet looks wet, and flagged the wet carpet)."""
    at = span[1] - len(clause_of(text, span[0], span[1]))
    region = text[at:span[1]] + _after_quote(text, span)  # unmasked: "is not expected to be dry" denies it too
    out = []
    for name, (rx, dmg, _) in zip(_SOUND_NAMES, SOUND):
        for m in rx.finditer(region):
            pre = region[:m.start()]
            if _NEGATOR.search(pre) or _NEGATOR_FAR.search(pre) or _governed(pre, notes=False):
                out.append((name, set(dmg)))
                break
    return out


def _negates(text: str, span: tuple[int, int] | list[int]) -> bool:
    """Do a quote's words say something is not there (settle's NegEx-style check) once pseudo-negations are taken out
    ("there is no doubt that" | "mould is on the wall", "is not limited to" | "staining")?"""
    clause = clause_of(text, span[0], span[1])
    own = len(clause) - (span[1] - span[0])
    masked = _PSEUDO_NEG.sub(lambda m: " " * len(m.group(0)), clause)  # same length: `own` still holds
    return negated(masked, own) or bool(_POST_NEG.match(_no_process(text)[span[1]:]))
# the bare "damaged" a sound reading may carry is sound only when the clause negates it ("not damaged", "no damage")
_NEGATED_DAMAGE = re.compile(r"(?:\b(?:not|never|no|without|free (?:of|from))|n't)\s+(?:\w+\s+){0,2}?(?:damaged?|"
                             r"impacted)\b|\b(?:undamaged|unaffected|unimpacted)\b", re.I)
# amounts: an extent (how much of the part) or a severity (how bad), as the text words it
_PHOTO_WORDS = r"(?:photo(?:graph)?s?|images?|pictures?|pics?|figures?|pages?|views?)\b"
_EXT_ALL = re.compile(rf"\b(?:entire(?:ly)?|whole)\b(?!\s+{_PHOTO_WORDS})|"
                      r"\b(?:all over|completely|fully|wall[- ]to[- ]wall|floor[- ]to[- ]ceiling)\b|"
                      rf"\bevery\b(?!\s+(?:other\b|one of\b|{_PHOTO_WORDS}))|"
                      rf"\ball (?:of )?(?:the|its|this|these)\s+(?!{_PHOTO_WORDS})", re.I)
_EXT_MOST = re.compile(r"\b(?:most of|(?:the )?majority of|much of|mostly|largely|nearly all|almost all|"
                       r"(?:almost|nearly) (?:the )?(?:entire|whole))\b", re.I)
_EXT_SMALL = re.compile(r"\b(?:small|tiny|minor|isolated|locali[sz]ed|single|lone|little)\s+(?:\w+\s+)?(?:spots?|areas?|"
                        r"patch(?:es)?|sections?|amounts?|stains?|marks?|portions?|pieces?|bits?|specks?|dots?)\b|"
                        r"\b(?:a|one) (?:spot|patch|speck|dot)\b|\b(?:a few|few|a couple of) (?:small )?(?:spots?|specks?|"
                        r"patch(?:es)?|marks|stains|dots)\b|\bisolated\b(?!\s+to\b)|\blocali[sz]ed\b(?!\s+to\b)|"
                        r"\bpinpoint\b", re.I)
_PERCENT = re.compile(r"(\d{1,3})(?:\.\d+)?\s?(?:%|percent\b)", re.I)
_MEASURE = re.compile(r"\b(?:moisture|humidity|RH|reading|readings|meter|MC|content|grade|slope|pitch|efficiency)\b", re.I)
_PCT_NOT_EXTENT = re.compile(r"\b(?:waste|replace\w*|repair\w*|overhead|profit|tax|depreciat\w*|discount)\b", re.I)
# an amount word that is about the weather, a cause, a use or an object, not the damage ("after the severe storm",
# "a major leak", "heavy-duty shelving", "near the heavy equipment")
_NOT_DAMAGE_AMOUNT = (r"(?!\s*-?\s*(?:duty|storms?|rain\w*|winds?|leaks?|equipment|machinery|traffic|use|flood\w*|"
                      r"weather|downpours?|loads?|items?)\b)")
_SEV3 = re.compile(r"\b(?:heav(?:y|ily)|sever(?:e|ely)|badly|extensive(?:ly)?|major|significant(?:ly)?|"
                   rf"substantial(?:ly)?|serious(?:ly)?|considerabl[ey]|widespread|massive(?:ly)?)\b{_NOT_DAMAGE_AMOUNT}",
                   re.I)
_SEV1 = re.compile(rf"\b(?:minor|slight(?:ly)?|minimal(?:ly)?|faint(?:ly)?|superficial(?:ly)?)\b{_NOT_DAMAGE_AMOUNT}|"
                   r"\blight(?:ly)?\b(?!\s*-?\s*(?:fixtures?|bulbs?|switch\w*|fittings?|covers?|panels?|lens\w*|poles?|"
                   r"globes?|housings?|grey|gray|brown|blue|green|yellow|tan|beige|orange|red|pink|white|black|"
                   r"colou?r\w*|wells?|duty|rain\w*|use)\b)", re.I)
_SEV2 = re.compile(r"\bmoderate(?:ly)?\b", re.I)


def clause_around(text: str, start: int, end: int) -> str:
    """The whole clause a quote stands in: back to the last clause break before it and on to the first one after it
    ("Four stained ceiling tiles, heavily damaged": the severity follows the quote)."""
    head = clause_of(text, start, end)
    m = _CLAUSE.search(text, end)
    return head + text[end:m.start() if m else len(text)]


def sound_conditions(clause: str, start: int = 0) -> list[dict]:
    """The absence conditions a sound state in the clause states ("is intact", "clean and clear", "appears dry"), one
    per state named; a negated one ("is not intact", "no longer clean", "none of the tiles are intact") states
    nothing. "Intact" covers the rest. Only a state from clause[start:] counts (the quote's own words: "the wall is
    intact and" names no state of "the baseboard is damaged")."""
    clause = _no_process(clause)  # "needs to fully dry", "until the carpet is dry": no state
    out = []
    for rx, dmg, kind in SOUND:
        for m in rx.finditer(clause or ""):
            pre = clause[:m.start()]
            if m.start() < start or _NEGATOR.search(pre) or _NEGATOR_FAR.search(pre) or _governed(pre, notes=False):
                continue
            out.append({"words": m.group(0).strip()[:80], "damage": list(dmg), "kind": kind})
            break
    anyc = [c for c in out if c["kind"] == "any"]
    if anyc and (_WATER_WORD.search(clause) or _FIRE_WORD.search(clause)):
        # "not damaged by water": checked only against what water itself looks like (the owner's 28 Nov rule)
        dmg = WATER_LOOKS if _WATER_WORD.search(clause) else FIRE_LOOKS
        anyc = [{**anyc[0], "damage": list(dmg), "kind": "substance"}]
    return anyc[:1] if anyc else out


def _only_sound(conds: list[dict], clause: str = "") -> bool:
    """Do the conditions read name no damage of their own (none; "intact" filed as a condition; the bare "damaged" of
    "not damaged", when the clause negates it)?"""
    for c in conds or []:
        w = c.get("words") or ""
        if w and _SOUND_WORD.search(w) and not _DESCRIPTOR.search(_SOUND_WORD.sub(" ", w)):
            continue  # "intact", "clean and dry": no damage word left once the sound words are taken out
        if (w and _DAMAGED.search(w) and not (_DESCRIPTOR.search(w) or _WATER_WORD.search(w) or _FIRE_WORD.search(w))
                and _NEGATED_DAMAGE.search(clause or "")):
            continue  # the bare "damaged" of "not damaged" (never the "damaged" of "the baseboard is damaged")
        if c.get("kind") == "any" and not w:
            continue
        if not w and set(c.get("damage") or []) <= {"other"}:
            continue
        return False
    return True


def amount_in(words: str) -> tuple[str | None, int | None, str]:
    """(extent code, severity code, the words that state them) from a text's own words; a contradiction ("the entire
    ceiling ... a small spot") states nothing."""
    ext, sev, said = None, None, []
    found = [(code, m) for code, rx in (("all", _EXT_ALL), ("most", _EXT_MOST), ("lt10", _EXT_SMALL))
             for m in [rx.search(words or "")] if m]
    pct = [m for m in _PERCENT.finditer(words or "")
           if not _PCT_NOT_EXTENT.search((words or "")[max(0, m.start() - 24):m.end() + 24])] \
        if not _MEASURE.search(words or "") else []  # "replace 100%" and "15% waste" are no extents
    for m in pct:
        v = int(m.group(1))
        found.append(("lt10" if v < 10 else "10_50" if v <= 50 else "50_90" if v < 90 else "all", m))
    codes = {c for c, _ in found}
    if len(codes) == 1 or codes == {"all", "most"}:
        ext = "most" if codes == {"all", "most"} else codes.pop()  # "almost the entire" reads as most
        said += [m.group(0).strip() for _, m in found]
    s3, s1, s2 = _SEV3.search(words or ""), _SEV1.search(words or ""), _SEV2.search(words or "")
    if sum(bool(x) for x in (s3, s1, s2)) == 1:
        m = s3 or s1 or s2
        sev = 3 if s3 else 1 if s1 else 2
        said.append(m.group(0).strip())
    return ext, sev, ", ".join(dict.fromkeys(said))


def amend(text: str, claim: dict, kind: str | None = None) -> dict:
    """The code readings above, on one settled statement (pure and idempotent: a stored reading is amended again when
    it is reused, so it never needs another model call)."""
    if claim.get("amended") == AMEND_VERSION:
        return claim
    c = dict(claim)
    span = c.get("span") or find_quote(c.get("quote") or "", text)
    clause = clause_of(text, span[0], span[1]) if span else (c.get("quote") or "")
    own = len(clause) - (span[1] - span[0]) if span else 0  # where the quote's own words start in its clause
    if c.get("assertion") in ("present", "possible") and _only_sound(c.get("conditions"), clause):
        sound = sound_conditions(clause, own)
        if sound and not _states_damage(clause):  # "the window glass is intact": no damage on the glass
            was = c["assertion"]
            c.update(assertion="absent", conditions=sound, sound_state=True)
            if was == "possible":
                c["hedged"] = True  # "possibly undamaged": may fit, never flag
            if c.get("doubtful") and c.get("why_not") == "the words say it is not there, the reading says it is":
                c.update(doubtful=False, why_not=None)
            # the absence rules settle gives an absent reading ("unable to confirm the ceiling is intact", "compared
            # to the kitchen, the bathroom floor appears dry")
            c["why_not"], c["not_documented"] = _why_not("absent", clause, c.get("quote") or "", sound, c.get("scope"),
                                                         c.get("why_not"))
        elif negated(clause, own) and c.get("checkable", True) and not c.get("conditions"):
            # "no rust on the rails" read as a statement naming no damage: not a statement that the part is in view
            c.update(doubtful=True, why_not="the words say something is not there, the reading names nothing")
        c["checkable"] = not (c.get("doubtful") or c.get("why_not"))
    if c.get("assertion") == "absent":
        # a stored reading from before settle kept these: a hedged absence never flags; "could not document" is a note
        c["hedged"] = bool(c.get("hedged")) or bool(_HEDGE.search(clause))
        if _NOT_DOCUMENTED.search(clause) and not c.get("not_documented"):
            c.update(not_documented=True, why_not=c.get("why_not") or "says what the inspector could document",
                     checkable=False)
        if span and c.get("checkable") and not c["hedged"]:
            # an absence the words do not state: its only cue is a pseudo-negation ("no doubt that mould is on the
            # wall"), or a negation of a sound state ("the carpet is not yet dry" says it is wet; 29 Nov round 4)
            types = {d for x in c.get("conditions") or [] for d in x.get("damage") or []}
            denied = [name for name, dmg in _denied_states(text, span) if dmg & types]
            if not _negates(text, span):
                c.update(doubtful=True, why_not="the reading says it is not there, the words do not", checkable=False)
            elif denied:
                c.update(why_not=f"the words say it is not {denied[0]}", checkable=False)
    if c.get("assertion") in ("present", "possible") and not (c.get("extent") and c.get("severity")):
        ext, sev, said = None, None, ""
        if kind == "damage_item" and "," in text:
            ext, sev, said = amount_in(text.rsplit(",", 1)[1])  # the row's severity column ("..., Moderate.")
        if ext is None and sev is None:
            ext, sev, said = amount_in(c.get("quote") or "")
        if ext is None and sev is None and span:
            ext, sev, said = amount_in(_after_quote(text, span))
        if ext and not c.get("extent"):
            c["extent"] = ext
        if sev and not c.get("severity"):
            c["severity"] = sev
        if said and (ext or sev):
            c["amount_words"] = said
    c["amended"] = AMEND_VERSION
    return c


def amend_read(read: dict, text: str, kind: str | None = None) -> dict:
    """A stored reading with its statements amended (amend); the reading itself is not changed."""
    if not read:
        return read
    claims = _unit_pass([amend(text, c, kind=kind or read.get("kind")) for c in read.get("claims") or []], text)
    return {**read, "claims": claims,
            "describes": any(c["assertion"] in ("present", "absent", "possible") for c in claims)}


def _after_quote(text: str, span: tuple[int, int] | list[int]) -> str:
    """The words right after a quote, up to the next clause break or a word that starts something else: where an amount
    that follows the quote stands ("Four stained ceiling tiles, heavily damaged"), never another part's words
    ("..., and the entire wall was repainted", "after the severe storm")."""
    rest = text[span[1]:]
    m = _CLAUSE.search(rest)
    rest = rest[:m.start()] if m else rest
    m = re.search(r"\b(?:and|after|following|from|due to|caused by|during|near|beside|while|with)\b", rest, re.I)
    return rest[:m.start()] if m else rest


def claims_for_photo(read: dict, key: str) -> list[dict]:
    """The claims of a reading that are about photo `key`."""
    return [c for c in read.get("claims") or [] if key in (c.get("photos") or [])]


# ---------------------------------------------------------------- a stored reading, settled again by today's code
# Contract for the app (services/claims_check) and the eval (eval/claim_check): a stored reading keeps the model's raw
# answers (`raw`: {"first": the first JSON answer, "repair": the repair answer or None}), so a change to settle/amend
# reaches it without a model call.
def settle_raw(text: str, *, kind: str, refs: list[str], target: str | None, raw: dict) -> dict | None:
    """The reading read_unit would keep from these raw answers under today's code (pure). None when today's checks
    want a repair that was never asked (the caller reads the unit again)."""
    out = settle(text, kind=kind, refs=refs, target=target, data=raw.get("first") or {})
    notes = repair_notes(out)
    if not notes:
        return out
    if raw.get("repair") is None:
        return None
    out2 = settle(text, kind=kind, refs=refs, target=target, data=raw["repair"])
    if len(repair_notes(out2)) < len(notes) and not _flipped_without_cue(text, out, out2):
        return {**out2, "repaired": notes}
    return {**out, "repair_failed": notes}


def _flipped_without_cue(text: str, first: dict, second: dict) -> bool:
    """Does the repaired reading turn a doubtful statement's polarity (present <-> absent) where its own quote does not
    say so? A repair note steers the reader to the opposite reading; the flip is kept only when the new statement's own
    words carry it: an absence needs a negation in its quote or right after it (29 Nov review: "Water stains on the dry
    wall" re-read as absent)."""
    def pol(a: str) -> str | None:
        return "neg" if a == "absent" else "pos" if a in ("present", "possible") else None

    for c2 in second.get("claims") or []:
        s2 = c2.get("span") or [0, 0]
        for c1 in first.get("claims") or []:
            s1 = c1.get("span") or [0, 0]
            if not c1.get("doubtful") or s1[1] <= s2[0] or s2[1] <= s1[0]:
                continue
            p1, p2 = pol(c1["assertion"]), pol(c2["assertion"])
            if p1 and p2 and p1 != p2:
                said = (negated(c2.get("quote") or "") or bool(_POST_NEG.match(_no_process(text)[s2[1]:]))
                        or _neg_before(text, s2))
                if (p2 == "neg") != said:
                    return True
    return False


# what may stand between a negation cue and the quote it negates: the filler of its noun phrase ("no visible signs of" |
# "mould", "found no" | "rust"), never a verb or a clause ("it is not clear whether" | "mould is present", "no one
# disputes" | "the staining", "is not limited to" | "staining": 29 Nov round 2)
_NP_FILLER = re.compile(r"(?:\s*\b(?:any|visible|apparent|obvious|observable|noticeable|discernible|detectable|evident|"
                        r"significant|further|additional|active|new|other|recent|more|signs?|evidence|indications?|"
                        r"traces?|of|the|a|an|some|such|clearly|readily)\b)*\s*", re.I)


def _neg_before(text: str, span: tuple[int, int] | list[int]) -> bool:
    """A negation cue just before the quote in its clause, with only its noun phrase between them ("there was no
    evidence of" | "mould on the walls", "found no" | "rust on the rails"); never across a comma, "and", "with", a
    relative clause or a verb ("there is no mould and" | "the wall is stained", "it is not clear whether" | "mould is
    present"). 29 Nov review: the repair of such a reading was refused."""
    clause = clause_of(text, span[0], span[1])
    pre = clause[:len(clause) - (span[1] - span[0])]
    cues = list(_NEG_CUE.finditer(pre))
    return bool(cues) and bool(_NP_FILLER.fullmatch(pre[cues[-1].end():]))


def reuse_read(content: dict, text: str, *, kind: str, refs: list[str], target: str | None) -> dict | None:
    """A stored reading as today's code reads it: settled again from its raw answers when it has them, else (a reading
    stored before raw answers were kept) amended again. None: read the unit again."""
    if not content:
        return None
    if content.get("raw"):
        out = settle_raw(text, kind=kind, refs=refs, target=target, raw=content["raw"])
        return None if out is None else {**out, "raw": content["raw"]}
    return amend_read(content, text, kind)
