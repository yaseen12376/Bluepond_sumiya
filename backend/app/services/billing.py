"""What an estimate or invoice line bills for (bills-v1, 1 Dec 2026).

The duplicate checks compared descriptions word by word: two lines sharing two words, with an overlap of 0.6, were
"near-duplicates". Generic words carried the match ("paint", "finish", "coats"), so painting a countertop and painting
the cabinets could read as one charge billed twice, and a dryer and a washing machine reset in one room did. Estimating
review tools pair specific items in the same room instead (XactAnalysis overlap rules: an R&R of an item with its
detach and reset, a pocket door with its hardware), and duplicate-invoice tools drop a pair whose identifying attributes
differ, because similar wording alone over-flags.

Each line is read into what it bills for:
- the work, as atomic activities: an R&R is removing and installing, "seal/prime then paint" is sealing and painting,
  and a line that names only an item installs it, as estimating software prints it ("Baseboard - 3 1/4in MDF");
- the items the work is done to, the more specific names first: a carpet pad is not carpet, a door casing is not a
  door, ceiling tiles are not the ceiling. Words that describe the item and not the work are not read as work
  ("Drywall - hung, taped, floated, ready for paint"), nor is what follows "including";
- the qualifiers that make two items different: interior or exterior; upper, base or tall cabinets; the layer of a
  drywall wall (bills-v2);
- a plain sentence for the screens ("Seals and paints the walls").

Two lines bill for the same thing when they share some of the work on some of the same items and no qualifier differs
(painting the walls and ceiling covers painting the walls; an R&R covers a removal of the same item), or when one is a
word-for-word copy of the other with the same quantity, unit and price. A line whose item or work is not read matches
another only as such a copy. Where the lines are (the room or section) is the caller's part. Rules only: no model.

bills-v2 (1 Dec 2026): a fire-rated wall is two or more layers of drywall, billed as one line each. The face layer is
taped and finished; a base layer behind it is hung and fire taped only ("5/8" drywall - hung & fire taped only Layer 2
- Fire Tape Only"). bills-v1 read both as installing the drywall and flagged 21 such pairs on a real estimate. The
finish words say which layer a line is, as do "front", "face", "back" or "base layer". Two finished lines are one face,
whatever their labels say, so they still match. Layer numbers tell two base layers apart (a three-layer wall).
"""
from __future__ import annotations

import functools
import re

VERSION = "bills-v2"
_I = re.I

# words that describe an item, not work done to it
NOT_WORK = re.compile(r"\bready for (?:paint|texture)\b|\bpaint[- ]grade\b|\bpre-?(?:painted|finished|primed)\b|\bhung\b"
                      r"|\btaped\b|\bfloated\b|\btape (?:and|&) finish\w*|\bsmooth finish\b|\bfinished size\b", _I)
# what follows "including" belongs to the line's own item ("Carpet - including tack strip, seaming and stretching"),
# and a purpose is not the work billed ("Repairs of drywall to reinstall water heater" repairs drywall)
INCLUDING = re.compile(r"[,;(]?\s*\b(?:including|includes|incl\.?|(?:in order )?to (?:allow|permit|access|re-?install|install|"
                       r"reset|replace|set))(?=\W|$).*$", _I)

# the work a line does, looked for in this order; a match is blanked so a later pattern does not read it again
# ("remove & reset" is not a removal). Each pattern stands for one or more atomic activities.
ACTS: list[tuple[re.Pattern, frozenset[str]]] = [(re.compile(p, _I), frozenset(w)) for p, w in (
    (r"\br\s*&\s*r\b|\bremove\s*(?:&|and|then)\s*replace\w*|\btear[- ]?out\s*(?:&|and)\s*replace\w*", ("remove", "install")),
    (r"\bmove[- ]?out\b(?:\s*(?:&|and|then)\s*(?:reset|back|move[- ]?in)\w*)?|\brelocat\w*|\bcontents? manipulat\w*", ("move",)),
    (r"\bd\s*&\s*r\b|\b(?:detach|remove)\w*\s*(?:&|and|then)\s*(?:reset|reinstall)\w*|\breset\w*|\breinstall\w*",
     ("detach", "reset")),
    (r"\banti-?microbial\w*|\bbiocid\w*|\bfungicid\w*|\bmou?ld (?:remediat|treat)\w*|\bdisinfect\w*|\bsaniti[sz]\w*", ("treat",)),
    (r"\bextract\w*", ("extract",)),
    (r"\bmonitor\w*|\bmoisture (?:map|reading|check|meter)\w*", ("monitor",)),
    (r"\b(?:seal|prime)\w*(?:\s*/\s*prime\w*)?\s*(?:&|and|then|/)\s*(?:re)?paint\w*", ("seal", "paint")),
    (r"\bdumpsters?\b|\bdebris\b|\bhaul\w*|\btrash\b|\bdump (?:fee|charge)s?\b|\blandfill\w*", ("haul",)),
    (r"\bremov\w*|\btear[- ]?(?:out|off)\b|\bdemo(?:lish\w*|lition)?\b|\bdispos\w*|\bflood cut\b", ("remove",)),
    (r"\breplac\w*|\binstall\w*|\bnew\b", ("install",)),
    (r"\b(?:re)?paint\w*", ("paint",)),
    (r"\bseal\w*|\bprime[rds]?\b|\bpriming\b|\bstain[- ]?block\w*", ("seal",)),
    (r"\brefinish\w*|\bsand\w*\s*(?:&|and)\s*finish\w*|\bvarnish\w*|\bpolyurethan\w*|\bstain\s*(?:&|and)\s*finish\w*"
     r"|\btextur\w*|\bfinish\w*", ("finish",)),
    (r"\brepair\w*|\bpatch\w*|\btouch[- ]?up\w*|\bre-?glue\w*|\bre-?secure\w*|\bre-?nail\w*", ("repair",)),
    (r"\bclean\w*|\bwash(?!ing machine|ers?\b)\w*|\bdeodori[sz]\w*|\bvacuum\w*", ("clean",)),
    (r"\bprotect\w*|\bmask\w*|\bcontainment\b|\bzip ?walls?\b", ("protect",)),
    (r"\bair movers?\b|\bdehumidif\w*|\bair scrubbers?\b|\bnegative air\b|\bdrying\b", ("dry",)),
    (r"\bprep\b|\bprepar\w*|\blevel(?:l?ing)\b", ("prep",)),
    (r"\blabou?r\w*|\bper hour\b|\bhourly\b|\btechnician\w*|\bsupervis\w*|\bcarpenter\w*|\bplumber\w*|\belectrician\w*",
     ("labour",)),
    (r"\bfees?\b|\bpermits?\b|\bmobili[sz]ation\b|\btrip charge\b", ("fee",)),
)]
ORDER = ["remove", "detach", "move", "install", "reset", "repair", "prep", "seal", "paint", "finish", "clean", "treat",
         "extract", "dry", "monitor", "protect", "haul", "labour", "fee"]
# work done to a room rather than to an item: with no item named, the item is the area itself
AREA = frozenset({"clean", "protect", "treat", "extract", "monitor", "dry", "haul", "move", "prep"})

# (key, pattern, how a sentence names it, the photo component it shows as, family). More specific names first: a
# match is blanked, so "carpet pad" is never also "carpet". A family's general name ("floor") is dropped when a
# specific one of the family is read ("Flooring - LVP install" installs vinyl flooring).
ITEMS: list[tuple[str, re.Pattern, str, str | None, str]] = [(k, re.compile(p, _I), name, comp, fam) for k, p, name, comp, fam in (
    # compound names whose head is another item: a sink faucet is a faucet, a cove base in vinyl is base trim
    ("faucet", r"(?:sink |kitchen |lavatory |bath(?:room)? |tub |shower )?faucets?", "the faucet", "plumbing", "plumbing"),
    ("drain", r"(?:sink |basket )?strainers?(?: (?:and|&) drain(?: assembly)?)?|drain assembl\w*|floor drains?",
     "the drain assembly", "plumbing", "plumbing"),
    ("supply_line", r"(?:fixture |water |ice maker )?supply lines?", "the supply line", "plumbing", "plumbing"),
    ("p_trap", r"p-?traps?(?: assembl\w*)?", "the P-trap", "plumbing", "plumbing"),
    ("valve", r"angle stops?(?: valves?)?|shut-?off valves?|\bvalves?\b", "the valve", "plumbing", "plumbing"),
    ("toilet_seat", r"toilet seats?", "the toilet seat", "plumbing", "plumbing"),
    ("shower_door", r"(?:shower|tub) (?:doors?|enclosures?)", "the shower door", "plumbing", "plumbing"),
    ("range_hood", r"(?:range|vent|exhaust) hoods?|built-?in hood", "the range hood", "appliance", "appliance"),
    ("microwave", r"microwaves?(?: ovens?)?(?:\s*-\s*over (?:the )?range)?", "the microwave", "appliance", "appliance"),
    ("cabinet_hardware", r"cabinet (?:knob|pull|hardware|hinge)s?", "the cabinet hardware", "cabinet_counter", "cabinet"),
    ("baseboard", r"cove base\w*(?: mou?lding)?(?:\s*-\s*rubber(?: or vinyl)?)?|(?:rubber|vinyl) base\b(?: mou?lding)?",
     "the baseboard", "baseboard_trim", "trim"),
    ("drywall_joint", r"tape joints?(?: for new to existing (?:drywall|plaster))?|joint tape", "the drywall joints", "wall", "wall"),
    ("accent_wall", r"accent walls?", "the accent wall", "wall", "wall"),
    ("smoke_detector", r"smoke (?:detector|alarm)s?|co detectors?", "the smoke detector", "electrical", "electrical"),
    ("window_screen", r"window screens?|\bscreens?\b", "the window screen", "window", "window"),
    ("carpet_pad", r"carpet pad\w*|carpet cushion\w*|\brebond\b|^\W*pad\b", "the carpet pad", "floor", "floor"),
    ("tack_strip", r"(?:tack|tackless) ?strip\w*", "the tack strip", "floor", "floor"),
    ("toe_kick", r"toe ?kicks?", "the toe kick", "cabinet_counter", "cabinet"),
    ("wainscot", r"bead ?board\w*|wainscot\w*", "the bead board", "wall", "wall"),
    ("framing", r"\bstud(?:s|ding)?\b|\bframing\b|\bjoists?\b", "the framing", "wall", "wall"),
    # Xactimate's "Seal/prime then paint the surface area": the surface named on the line, not a room service
    ("surface_area", r"(?:the )?surface area", "the surface area", None, "area"),
    ("carpet", r"carpet\w*", "the carpet", "floor", "floor"),
    ("ceiling_tile", r"ceiling tiles?|acoustic(?:al)? (?:ceiling )?tiles?|drop ceiling\w*|suspended ceiling\w*|ceiling grid",
     "the ceiling tiles", "ceiling", "ceiling"),
    ("wall_tile", r"wall tiles?|tile (?:wall|surround|backsplash)\w*|(?:shower|tub) surround\w*", "the wall tile", "wall", "wall"),
    ("floor_tile", r"(?:tile|ceramic|porcelain|stone|marble) (?:floor\w*|tiles?)(?: covering)?|floor tiles?|\btile floor\w*",
     "the floor tile", "floor", "floor"),
    ("vinyl_floor", r"luxury vinyl\w*|\bvinyl\b(?: (?:floor\w*|plank\w*|tiles?|sheet\w*))?(?: covering)?|\blv[pt]\b"
                    r"|sheet goods|linoleum|resilient floor\w*", "the vinyl flooring", "floor", "floor"),
    ("wood_floor", r"hardwood\w*(?: floor\w*)?|(?:wood|engineered|oak|maple) floor\w*|wood plank\w*", "the wood flooring",
     "floor", "floor"),
    ("laminate_floor", r"laminate (?:floor\w*|plank\w*)", "the laminate flooring", "floor", "floor"),
    ("underlayment", r"underlay\w*|moisture barrier|vapou?r barrier|sub-?floor\w*", "the underlayment", "floor", "floor"),
    ("hard_floor", r"hard surface\w*", "the hard floors", "floor", "floor"),
    ("countertop", r"counter ?tops?|vanity tops?|\bcounters?\b|\bworktops?\b", "the countertop", "cabinet_counter", "counter"),
    ("backsplash", r"back ?splash\w*", "the backsplash", "cabinet_counter", "counter"),
    ("cabinet", r"(?:(?:upper|lower|base|wall|tall|pantry|sink|kitchen|bath(?:room)?|vanity)\s*(?:\(\w+\)\s*)?)*cabinet\w*",
     "the cabinets", "cabinet_counter", "cabinet"),
    ("vanity", r"\bvanit(?:y|ies)\b", "the vanity", "cabinet_counter", "cabinet"),
    ("store_fixture", r"display fixture\w*|store fixture\w*|gondola\w*(?: shel(?:f|ves|ving))?|\bracking\b|\bracks?\b",
     "the store fixtures", "fixture", "fixture"),
    ("shelving", r"shel(?:f|ves|ving)\b|closet (?:rod|organi[sz]er)\w*", "the shelving", "shelving", "shelving"),
    ("door_hardware", r"door (?:knob|lever|hardware|lock|handle|closer|stop)\w*|\block ?sets?\b|\bdeadbolts?\b|\bhinges?\b",
     "the door hardware", "door", "door"),
    ("door_frame", r"door ?jambs?|\bjambs?\b|door ?frames?", "the door frame", "door", "door"),
    ("casing", r"(?:door |window )?casings?|door trim", "the casing", "baseboard_trim", "trim"),
    ("garage_door", r"garage doors?|overhead doors?|roll[- ]?up doors?", "the garage door", "door", "door"),
    ("door", r"\bdoors?\b|pre-?hung\w*|\bbi-?folds?\b", "the door", "door", "door"),
    ("window_sill", r"window ?sills?|\bsills?\b|window stools?", "the window sill", "window", "window"),
    ("window_covering", r"\bblinds?\b|\bshades?\b|\bdrape\w*|\bcurtain\w*", "the window coverings", "window", "window"),
    ("window", r"\bwindows?\b|\bglazing\b|\bglass\b|\bsash\w*|\bstorefront\b", "the window", "window", "window"),
    ("crown", r"crown(?: mou?lding)?", "the crown molding", "baseboard_trim", "trim"),
    ("baseboard", r"base ?boards?|base (?:mou?lding|trim|shoe)|quarter ?round|\bshoe mou?ld\w*", "the baseboard",
     "baseboard_trim", "trim"),
    ("trim", r"\btrim\b|\bmou?lding\w*|\bchair rails?\b", "the trim", "baseboard_trim", "trim"),
    ("insulation", r"insulat\w*|\bbatts?\b", "the insulation", "wall", "wall"),
    ("wallpaper", r"wall ?paper\w*|wall ?covering\w*", "the wallpaper", "wall", "wall"),
    ("drywall", r"drywall|sheet ?rock|gypsum(?: board)?|wall ?board|\bplaster\b|\bgwb\b", "the drywall", "wall", "wall"),
    ("air_mover", r"air movers?|\bblowers?\b", "an air mover", "equipment", "drying"),
    ("dehumidifier", r"dehumidif\w*", "a dehumidifier", "equipment", "drying"),
    ("air_scrubber", r"air scrubbers?|negative air\w*", "an air scrubber", "equipment", "drying"),
    ("fan", r"(?:ceiling|exhaust|bath) fans?|\bfans?\b", "the fan", "electrical", "electrical"),
    ("light", r"light fixtures?|\blights?\b|\blighting\b|\blamps?\b|\bluminaires?\b", "the light fixtures", "electrical",
     "electrical"),
    ("outlet", r"\boutlets?\b|\breceptacles?\b|\bswitch(?:es)?\b|cover plates?", "the outlets and switches", "electrical",
     "electrical"),
    ("electrical", r"\bwiring\b|\belectrical\b|\bbreakers?\b", "the wiring", "electrical", "electrical"),
    ("hvac", r"\bfurnaces?\b|\bhvac\b|\bduct\w*|\bregisters?\b|air handlers?|\bvents?\b|\bcondensers?\b|\bthermostats?\b",
     "the HVAC", "hvac", "hvac"),
    ("wall", r"\bwalls?\b", "the walls", "wall", "wall"),
    ("ceiling", r"\bceilings?\b", "the ceiling", "ceiling", "ceiling"),
    ("floor", r"\bfloor(?:s|ing)?\b", "the floor", "floor", "floor"),
    ("toilet", r"\btoilets?\b|\bcommodes?\b|\bwater closets?\b", "the toilet", "plumbing", "plumbing"),
    ("sink", r"\bsinks?\b|\blavator(?:y|ies)\b|\bbasins?\b", "the sink", "plumbing", "plumbing"),
    ("faucet", r"\bfaucets?\b|\btaps?\b", "the faucet", "plumbing", "plumbing"),
    ("tub", r"\bbath ?tubs?\b|\btubs?\b", "the tub", "plumbing", "plumbing"),
    ("shower", r"\bshowers?\b", "the shower", "plumbing", "plumbing"),
    ("water_heater", r"water ?heaters?|hot water (?:tank|heater)s?", "the water heater", "plumbing", "plumbing"),
    ("plumbing", r"\bpip(?:e|es|ing)\b|\bplumbing\b|supply lines?|drain lines?|p-?traps?", "the plumbing", "plumbing", "plumbing"),
    ("dishwasher", r"dish ?washers?", "the dishwasher", "appliance", "appliance"),
    ("washer", r"washing machines?|\bwashers?\b", "the washing machine", "appliance", "appliance"),
    ("dryer", r"\bdryers?\b", "the dryer", "appliance", "appliance"),
    ("refrigerator", r"refrigerat\w*|\bfridges?\b|\bfreezers?\b", "the refrigerator", "appliance", "appliance"),
    ("range", r"\branges?\b|\bstoves?\b|\bovens?\b|\bcooktops?\b", "the range", "appliance", "appliance"),
    ("disposal", r"garbage disposal\w*|\bdisposers?\b", "the garbage disposal", "appliance", "appliance"),
    ("shingles", r"shingles?|roof covering\w*|composition roof\w*", "the shingles", "roof", "roof"),
    ("roof_felt", r"roofing felt|\bfelt\b|ice (?:and|&) water shield|synthetic underlayment", "the roofing felt", "roof", "roof"),
    ("roof", r"\broof(?:s|ing)?\b|\bdecking\b|\bsheathing\b", "the roof", "roof", "roof"),
    ("gutter", r"\bgutters?\b|\bdownspouts?\b", "the gutters", "exterior", "exterior"),
    ("fascia", r"\bfascia\b", "the fascia", "exterior", "exterior"),
    ("soffit", r"\bsoffits?\b", "the soffit", "exterior", "exterior"),
    ("siding", r"\bsiding\b|\bstucco\b|\bcladding\b", "the siding", "exterior", "exterior"),
    ("fence", r"\bfenc\w*", "the fence", "exterior", "exterior"),
    ("stairs", r"\bstair\w*|\btreads?\b|\brisers?\b|\bhand ?rails?\b|\brailing\w*|\bbalust\w*|\bnewels?\b", "the stairs",
     "floor", "stairs"),
    ("mirror", r"\bmirrors?\b", "the mirror", "fixture", "fixture"),
    ("sign", r"\bsign(?:s|age)?\b", "the sign", "signage", "signage"),
    ("equipment", r"\bequipment\b|\bterminals?\b|\bpos\b|\bcomputers?\b|\bmachine(?:s|ry)?\b|\bservers?\b|\bprinters?\b",
     "the equipment", "equipment", "equipment"),
    ("contents", r"\bcontents\b|\binventory\b|personal property|\bstock\b|\bmerchandise\b|\bfurniture\b", "the contents",
     "inventory_contents", "contents"),
    ("debris", r"\bdebris\b|\bdumpsters?\b|\btrash\b|\bwaste\b", "debris", None, "debris"),
)]
NAME = {k: name for k, _, name, _, _ in ITEMS} | {"area": "the area"}
COMPONENT = {k: comp for k, _, _, comp, _ in ITEMS}
FAMILY = {k: fam for k, *_, fam in ITEMS}
GENERAL = {"floor": "floor", "wall": "wall", "ceiling": "ceiling", "door": "door", "window": "window", "trim": "trim",
           "roof": "roof", "plumbing": "plumbing", "electrical": "electrical"}  # a family's general name

# qualifiers: two lines whose tags of one group differ are about different items
QUALIFIERS = [(t, re.compile(p, _I)) for t, p in (
    ("interior", r"\binterior\b|\binside\b"), ("exterior", r"\bexterior\b|\boutside\b|\boutdoor\b"),
    ("upper", r"\bupper\b|\bwall (?:cabinet|unit)\w*|\(wall\)"),
    ("base", r"\bbase (?:cabinet|unit)\w*|\blower\b|\(base\)|\bsink base\b"),
    ("tall", r"\btall\b|\bfull[- ]height\b|\bpantry\b"),
)]
CLASHES = ({"interior", "exterior"}, {"upper", "base", "tall"})
CABINET_TIERS = {"upper", "base", "tall"}  # only said of cabinets: "lower 4 ft" of drywall is not a base cabinet
ADJECTIVE = ("interior", "exterior", "upper", "base", "tall")

# drywall layers (bills-v2), read on drywall lines only and before NOT_WORK drops the finish words: the face layer is
# finished, a base layer is fire taped or hung only. A line that reads as both says neither.
FACE = re.compile(r"\bready for (?:paint|texture)\b|\bfloated\b|\b(?:front|face|outer) layer\b", _I)
BASE = re.compile(r"\bfire[- ]?tap\w*|\bhung only\b|\bno tape\b|\b(?:back|base|inner) layer\b", _I)
LAYER_NO = re.compile(r"\blayer\s*#?\s*([1-4])\b|\b(first|second|third|fourth|1st|2nd|3rd|4th)\s+layer\b", _I)
ORDINAL = {"first": "1", "1st": "1", "second": "2", "2nd": "2", "third": "3", "3rd": "3", "fourth": "4", "4th": "4"}
LAYER_ROLES = frozenset({"face layer", "base layer"})
NUMBERED = frozenset(f"layer {n}" for n in "1234")


def _layers(text: str) -> set[str]:
    """A drywall line's layer: {"face layer"} or {"base layer"}, plus "layer 2" when it is numbered."""
    face, base = bool(FACE.search(text)), bool(BASE.search(text))
    tags = {"face layer"} if face and not base else {"base layer"} if base and not face else set()
    for m in LAYER_NO.finditer(text):
        tags.add(f"layer {m.group(1) or ORDINAL[m.group(2).lower()]}")
    return tags

# Xactimate category codes ("CAB", "DRY 1/2"), read only when the description names no item or no work
CODE_ITEM = {"CAB": "cabinet", "CNT": "countertop", "DOR": "door", "DRY": "drywall", "FCC": "carpet", "FCV": "vinyl_floor",
             "FCT": "floor_tile", "FCW": "wood_floor", "FNC": "trim", "INS": "insulation", "PLM": "plumbing",
             "RFG": "shingles", "SDG": "siding", "WDW": "window", "WDR": "window"}
CODE_WORK = {"PNT": frozenset({"paint"}), "CLN": frozenset({"clean"}), "DMO": frozenset({"remove"}),
             "WTR": frozenset({"extract"})}

THIRD = {"remove": "removes", "install": "installs", "detach": "detaches", "reset": "resets", "repair": "repairs",
         "prep": "prepares", "seal": "seals", "paint": "paints", "finish": "finishes", "clean": "cleans",
         "treat": "applies antimicrobial to", "extract": "extracts water from", "dry": "runs", "monitor": "monitors moisture in",
         "protect": "protects", "haul": "hauls away", "move": "moves out and resets", "labour": "labour on",
         "fee": "a fee for"}
GERUND = {"remove": "removing", "install": "installing", "detach": "detaching", "reset": "resetting", "repair": "repairing",
          "prep": "preparing", "seal": "sealing", "paint": "painting", "finish": "finishing", "clean": "cleaning",
          "treat": "antimicrobial on", "extract": "water extraction from", "dry": "running", "monitor": "moisture monitoring in",
          "protect": "protecting", "haul": "hauling away", "move": "moving out and resetting", "labour": "labour on",
          "fee": "a fee for"}
PAIRS = ((frozenset({"remove", "install"}), "removes and replaces", "removing and replacing"),
         (frozenset({"detach", "reset"}), "detaches and resets", "detaching and resetting"),
         (frozenset({"seal", "paint"}), "seals and paints", "sealing and painting"))
STOP = {"and", "the", "per", "for", "with", "lump", "sum", "each", "period", "grade", "commercial", "large", "small", "new"}


@functools.lru_cache(maxsize=8192)
def _read(description: str, code: str) -> tuple[frozenset, tuple, frozenset, bool, bool]:
    """(work, items, qualifiers, bare, says replace) of one description. Cached: estimates repeat their lines."""
    raw = INCLUDING.sub("", description)
    text = NOT_WORK.sub(" ", raw)
    work: set[str] = set()
    t = text
    for pat, acts in ACTS:
        if pat.search(t):
            work |= acts
            t = pat.sub(" ", t)
    if "treat" in work:  # "Seal the walls w/anti-microbial coating" treats them; it does not prime them for paint
        work -= {"seal", "paint", "finish"}
    if "haul" in work:  # "Debris removal" hauls debris away
        work.discard("remove")
    if "move" in work:
        work -= {"remove", "detach", "reset"}
    items: list[str] = []
    t = re.sub(r"\(\s*(?:wall|base|upper|lower|tall)\s*\)", " ", text, flags=_I)  # "upper (wall) units": not a wall
    for key, pat, *_ in ITEMS:
        if pat.search(t):
            if key not in items:
                items.append(key)
            t = pat.sub(" ", t)
    fams = {FAMILY[k] for k in items if k not in GENERAL}
    items = [k for k in items if not (k in GENERAL and GENERAL[k] in fams)]
    cat = re.match(r"\s*([A-Z]{3})\b", code or "")
    if cat:
        if not items and CODE_ITEM.get(cat.group(1)):
            items = [CODE_ITEM[cat.group(1)]]
        if not work and CODE_WORK.get(cat.group(1)):
            work = set(CODE_WORK[cat.group(1)])
    bare = not work and bool(items)
    if bare:  # a line that names only an item installs it ("Baseboard - 3 1/4in MDF")
        work = {"install"}
    if not items and work and work <= AREA:
        items = ["debris"] if "haul" in work else ["area"]
    quals = {tag for tag, pat in QUALIFIERS if pat.search(text)}
    if not any(FAMILY.get(k) == "cabinet" for k in items):
        quals -= CABINET_TIERS
    if "drywall" in items:
        quals |= _layers(raw)
    says_replace = bool(re.search(r"\breplac\w*", text, _I))
    return frozenset(work), tuple(items), frozenset(quals), bare, says_replace


def _ordered(work) -> list[str]:
    return sorted(work, key=ORDER.index)


def _join(parts: list[str]) -> str:
    return parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]


def verb(work, items=(), replace: bool = False, gerund: bool = False) -> str:
    """How a sentence says the work: "removes and replaces", "seals and paints"; "removing and replacing" as a gerund."""
    left, parts = set(work), []
    for pair, third, ing in PAIRS:
        if pair <= left:
            parts.append(ing if gerund else third)
            left -= pair
    for w in _ordered(left):
        if w == "install" and (replace or (items and set(items) <= {"contents"})):
            parts.append("replacing" if gerund else "replaces")
        else:
            parts.append(GERUND[w] if gerund else THIRD[w])
    return _join(parts) if parts else ""


def items_phrase(items, quals=()) -> str:
    """"the walls and ceiling", "the base cabinets", "the interior door"."""
    if not items:
        return ""
    adj = [q for q in ADJECTIVE if q in set(quals)]
    names = [NAME.get(k, k.replace("_", " ")) for k in items]
    first = names[0]
    if adj:
        first = f"the {' '.join(adj)} {first[4:]}" if first.startswith("the ") else f"{' '.join(adj)} {first}"
    rest = [n[4:] if n.startswith("the ") else n for n in names[1:]]
    return _join([first, *rest])


def _sentence(work, items, quals, replace) -> str | None:
    if not work:
        return None
    if not items:
        return "Labour charge" if work == {"labour"} else "A fee" if work == {"fee"} else None
    s = f"{verb(work, items, replace)} {items_phrase(items, quals)}"
    return s[:1].upper() + s[1:]


def bills_for(description: str | None, code: str | None = None) -> dict:
    """What one line bills for: {work, items, qualifiers, components, what, sure, bare, version}. `sure`: both the work
    and the items were read, so the line can be matched on them; otherwise only a word-for-word copy matches it."""
    work, items, quals, bare, replace = _read(str(description or ""), str(code or ""))
    return {"work": _ordered(work), "items": list(items), "qualifiers": sorted(quals),
            "components": sorted({COMPONENT[k] for k in items if COMPONENT.get(k)}),
            "what": _sentence(work, items, quals, replace), "sure": bool(work) and bool(items), "bare": bare,
            "version": VERSION}


@functools.lru_cache(maxsize=8192)
def words(text: str) -> frozenset[str]:
    """The description's words, as the B4 near-duplicate test read them (rules/estimate.py words())."""
    return frozenset(w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOP)


def alike(a: str | None, b: str | None) -> bool:
    """The B4 word test: two or more shared words, with an overlap of 0.6. Kept only to list the pairs that look
    alike but bill for different things ("checked, not flagged")."""
    wa, wb = words(str(a or "")), words(str(b or ""))
    return len(wa & wb) >= 2 and len(wa & wb) / min(len(wa), len(wb)) >= 0.6 if wa and wb else False


def _norm(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def copy_of(a: dict, b: dict) -> bool:
    """`b` repeats `a` word for word, with the same quantity, unit and price (or total when no price is read)."""
    if not _norm(a.get("description")) or _norm(a.get("description")) != _norm(b.get("description")):
        return False
    if a.get("qty") is None or a.get("qty") != b.get("qty") or (a.get("unit") or "") != (b.get("unit") or ""):
        return False
    pa, pb = a.get("unit_price"), b.get("unit_price")
    return pa == pb if pa is not None and pb is not None else a.get("total") is not None and a.get("total") == b.get("total")


def _clash(qa, qb) -> tuple[set, set] | None:
    for group in CLASHES:
        ga, gb = set(qa) & group, set(qb) & group
        if ga and gb and ga != gb:
            return ga, gb
    return None


def layer_clash(qa, qb) -> tuple[set, set] | None:
    """Two drywall lines on different layers of one wall: the face and a base layer, or two numbered base layers (a
    three-layer wall). Two finished faces are one face whatever their labels say, so their numbers are not read."""
    ga, gb = set(qa) & LAYER_ROLES, set(qb) & LAYER_ROLES
    if ga and gb and ga != gb:
        return ga, gb
    if "face layer" not in ga | gb:
        na, nb = set(qa) & NUMBERED, set(qb) & NUMBERED
        if na and nb and na != nb:
            return na, nb
    return None


def layer_name(quals, numbered: bool = False) -> str:
    """How a reason names a drywall line's layer: "the face layer", "the base layer (layer 2)"; "layer 3" when only the
    numbers differ."""
    q = set(quals)
    no = ", ".join(sorted(q & NUMBERED))
    if numbered or not q & LAYER_ROLES:
        return no
    role = "the face layer" if "face layer" in q else "the base layer"
    return f"{role} ({no})" if no else role


def compare(a: dict, ba: dict, b: dict, bb: dict) -> dict:
    """Do two lines bill for the same thing? {kind: "work" | "copy" | None, work, items (what both bill for), copy,
    reason (why not, for a pair that looks alike)}. Where the lines are is the caller's part."""
    work = set(ba["work"]) & set(bb["work"])
    items = [k for k in ba["items"] if k in set(bb["items"])]
    clash = _clash(ba["qualifiers"], bb["qualifiers"])
    copy = copy_of(a, b)
    # labour hours and a fee are other kinds of charge than the work or the container they go with: a labourer
    # carrying debris out is not the dumpster load (1 Dec 2026, real estimates)
    kinds = tuple(k for k in ("labour", "fee") if (k in ba["work"]) != (k in bb["work"]))
    # two services on a room with no item named ("Heavy clean around source", "HEPA vacuuming") are the same only when
    # they also read alike ("Final cleaning" twice)
    area_only = items in (["area"], ["surface_area"]) and not alike(a.get("description"), b.get("description"))
    same = ba["sure"] and bb["sure"] and bool(work) and bool(items) and not clash and not kinds and not area_only
    # bills-v2: two layers of one drywall wall. bills-v1 matched such a pair, so it is listed as checked (`layers`)
    layers = layer_clash(ba["qualifiers"], bb["qualifiers"]) if same else None
    same = same and not layers
    kind = "work" if same else "copy" if copy else None
    reason = None
    if not kind:
        if not (ba["sure"] and bb["sure"]):
            reason = "One of them doesn't say what it bills for, and they are not word-for-word copies"
        elif kinds:
            reason = f"Different kinds of charge: one is {' and '.join(kinds).replace('labour', 'labour hours')}, the other is not"
        elif area_only:
            reason = f"Different work on the area: {verb(ba['work'])} and {verb(bb['work'])}, described differently"
        elif not items:
            reason = (f"Different items: {items_phrase(ba['items'], ba['qualifiers'])} and "
                      f"{items_phrase(bb['items'], bb['qualifiers'])}")
        elif not work:
            reason = f"Different work: {verb(ba['work'], ba['items'])} and {verb(bb['work'], bb['items'])}"
        elif layers:
            numbered = (layers[0] | layers[1]) <= NUMBERED
            reason = (f"Different drywall layers: {layer_name(ba['qualifiers'], numbered)} and "
                      f"{layer_name(bb['qualifiers'], numbered)}")
        else:
            reason = f"Different items: {' / '.join(sorted(clash[0]))} and {' / '.join(sorted(clash[1]))}"
    return {"kind": kind, "work": _ordered(work), "items": items, "copy": copy, "reason": reason, "layers": bool(layers)}


def shared_phrase(m: dict, ba: dict) -> str:
    """What both lines bill for, for a title: "Painting the walls", "Removing and replacing the base cabinets"."""
    quals = set(ba["qualifiers"])
    s = f"{verb(m['work'], m['items'], gerund=True)} {items_phrase(m['items'], quals)}".strip()
    return s[:1].upper() + s[1:]
