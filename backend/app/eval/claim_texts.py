"""Hand-labelled texts for the claim reader (claims-v2): what a caption, report sentence or damage row says about the
photo it cites, as the gold claims a careful reader would take from it. Synthetic texts, modelled on what real claim
files print (28 Nov 2026): figure captions of an expert's report, report sentences citing one photo or a range,
negative findings ("no evidence of water"), word-sense traps ("signs of water", "door sill", "the roof of the car"),
two captions merged by a two-column layout, page headings and other lines that describe nothing, and statements no
photo can show (cause, dates, who did what). No text here comes from a real claim.

Each case: the text, its kind, the photo it is linked to (`photo`) and every photo it cites (`refs`), whether it
describes the photo at all (`describes`), and the gold claims. A gold claim:
- polarity: "present" (the text says the photo shows it) or "absent" (the text says it is not there);
- part: the photo schema's part (schemas.COMPONENTS_V5), or a tuple of parts any of which is right;
- damage: the damage types that count as what the text says (any one of them matches), () for a part-only claim;
- scope: "photo" (said of this photo) or "set" (said of a range of photos together: "Images 5-8 show ...");
- optional extent ("lt10" ... "all"), severity (1-4), count.
`not_visual`: what the text says that no photo can show (kept as a note; a reader must not turn it into a claim).
"""
from __future__ import annotations

WATER = ("water_staining", "standing_water", "wet_saturated_material", "swelling_warping", "delamination_peeling",
         "possible_microbial_growth")
STAIN = ("water_staining",)
WET = ("wet_saturated_material", "standing_water")
POOL = ("standing_water",)
RUST = ("rust_corrosion",)
MOULD = ("possible_microbial_growth",)
PEEL = ("delamination_peeling",)
SOOT = ("soot_smoke_staining",)
ANY = ("water_staining", "standing_water", "wet_saturated_material", "swelling_warping", "delamination_peeling",
       "possible_microbial_growth", "cracking", "sagging_collapse", "rust_corrosion", "burn_char", "soot_smoke_staining",
       "broken_shattered", "missing_material", "debris", "other")
EQUIP = ("elevator", "equipment", "electrical")


def C(polarity: str, part, damage=(), scope: str = "photo", **kw) -> dict:
    return {"polarity": polarity, "part": part if isinstance(part, tuple) else (part,), "damage": tuple(damage),
            "scope": scope, **kw}


CASES: list[dict] = [
    # ---- captions that describe the photo
    {"id": "cap_ceiling_stain", "kind": "caption", "photo": "P3", "refs": ["P3"],
     "text": "Photo 3: Water staining on the ceiling tiles above the reception desk.", "describes": True,
     "claims": [C("present", "ceiling", STAIN)]},
    {"id": "cap_car_floor", "kind": "caption", "photo": "P6", "refs": ["P6"],
     "text": "Image 6: Water spotting on the car floor.", "describes": True,
     "claims": [C("present", ("floor", "elevator"), STAIN)]},
    {"id": "cap_no_water_enclosure", "kind": "caption", "photo": "P22", "refs": ["P22"],
     "text": "Image 22: No evidence of water inside the elevator control enclosure.", "describes": True,
     "claims": [C("absent", EQUIP, WATER)]},
    {"id": "cap_ropes_normal", "kind": "caption", "photo": "P13", "refs": ["P13"],
     "text": "Image 13: Car ropes appear normal with no evidence of corrosion, oxidation or rouging.", "describes": True,
     "claims": [C("absent", EQUIP, RUST)]},
    {"id": "cap_front", "kind": "caption", "photo": "P1", "refs": ["P1"],
     "text": "Photo 1: Front elevation of the building.", "describes": True,
     "claims": [C("present", "exterior")]},
    {"id": "cap_pooling_cartop", "kind": "caption", "photo": "P9", "refs": ["P9"],
     "text": "Image 9: Water pooling on top of the elevator car.", "describes": True,
     "claims": [C("present", ("elevator", "equipment"), POOL)]},
    {"id": "cap_switch_pit", "kind": "caption", "photo": "P15", "refs": ["P15"],
     "text": "Image 15: Pull-rope emergency-stop switch located at the bottom of the pit.", "describes": True,
     "claims": [C("present", ("electrical", "equipment", "elevator"))]},
    {"id": "cap_streak_jamb", "kind": "caption", "photo": "P2", "refs": ["P2"],
     "text": "Image 2: Water streaking along the jamb.", "describes": True,
     "claims": [C("present", ("door", "elevator"), STAIN)]},
    {"id": "cap_mould_bath", "kind": "caption", "photo": "P11", "refs": ["P11"],
     "text": "Photo 11: Bathroom ceiling, mould spots across most of the ceiling.", "describes": True,
     "claims": [C("present", "ceiling", MOULD, extent=("50_90", "all"))]},
    {"id": "cap_peel_entire", "kind": "caption", "photo": "P4", "refs": ["P4"],
     "text": "Photo 4: North wall, paint peeling over the entire wall.", "describes": True,
     "claims": [C("present", "wall", PEEL, extent=("all",))]},
    {"id": "cap_soot_light", "kind": "caption", "photo": "P7", "refs": ["P7"],
     "text": "Photo 7: Light soot on the kitchen ceiling near the light fixture.", "describes": True,
     "claims": [C("present", "ceiling", SOOT, severity=1)]},
    {"id": "cap_two_tiles", "kind": "caption", "photo": "P8", "refs": ["P8"],
     "text": "Photo 8: Two stained ceiling tiles in the corridor.", "describes": True,
     "claims": [C("present", "ceiling", STAIN, count=2)]},
    # ---- two captions merged by a two-column layout: only the target photo's part counts
    {"id": "merged_3", "kind": "caption", "photo": "P3", "refs": ["P3", "P4"],
     "text": "Image 3: Water streaking on the outside surface of Image 4: Water streaking on the inside surface of the car door.",
     "describes": True, "claims": [C("present", ("door", "elevator"), STAIN)]},
    {"id": "merged_14", "kind": "report", "photo": "P14", "refs": ["P13", "P14"],
     "text": "Image 13: Car ropes appear normal with no evidence | Image 14: Oxidation spots on the governor tail sheave of corrosion, oxidation or rouging.",
     "describes": True, "claims": [C("present", EQUIP, RUST)]},
    {"id": "merged_13", "kind": "report", "photo": "P13", "refs": ["P13", "P14"],
     "text": "Image 13: Car ropes appear normal with no evidence | Image 14: Oxidation spots on the governor tail sheave of corrosion, oxidation or rouging.",
     "describes": True, "claims": [C("absent", EQUIP, RUST)]},
    # ---- lines that describe nothing
    {"id": "head_fire_report", "kind": "caption", "photo": "P1", "refs": [], "text": "Fire Report", "describes": False,
     "claims": []},
    {"id": "head_photo", "kind": "caption", "photo": "P2", "refs": [], "text": "Photo", "describes": False, "claims": []},
    {"id": "head_performed", "kind": "caption", "photo": "P5", "refs": [], "text": "Performed for: Northgate Restoration",
     "describes": False, "claims": []},
    {"id": "head_phone", "kind": "caption", "photo": "P5", "refs": [],
     "text": "Rush, first thing on Tuesday morning. Call the site lead with verbal results - (555) 010-2299",
     "describes": False, "claims": []},
    {"id": "head_label_only", "kind": "caption", "photo": "P12", "refs": ["P12"], "text": "Image 12", "describes": False,
     "claims": []},
    # ---- report sentences that cite one photo
    {"id": "rep_board_residue", "kind": "report", "photo": "P8", "refs": ["P8"],
     "text": "Closer inspection revealed water spotting and white powdery corrosion residue at the solder joints of the circuit board (Image 8).",
     "describes": True, "claims": [C("present", EQUIP, STAIN), C("present", EQUIP, RUST)]},
    {"id": "rep_not_evidenced", "kind": "report", "photo": "P22", "refs": ["P22"],
     "text": "Water was not evidenced inside the elevator control enclosure (Image 22).", "describes": True,
     "claims": [C("absent", EQUIP, WATER)]},
    {"id": "rep_cause", "kind": "report", "photo": "P4", "refs": ["P4"],
     "text": "The insured stated that the leak began at the sixth floor landing (Photo 4).", "describes": False,
     "claims": [], "not_visual": ["where the leak began (history, cause)"]},
    {"id": "rep_energized", "kind": "report", "photo": "P23", "refs": ["P23"],
     "text": "The main circuit board was energized at the time of inspection (Image 23).", "describes": True,
     "claims": [C("present", EQUIP)], "not_visual": ["energized (a state no photo shows)"]},
    {"id": "rep_cartop_signs", "kind": "report", "photo": "P21", "refs": ["P21"],
     "text": "On the roof of car #2 were signs of water impact, albeit to a lesser degree than car #1 (Image 21).",
     "describes": True, "claims": [C("present", ("elevator", "equipment"), WATER)],
     "not_visual": ["less than car #1 (a comparison with another car)"]},
    {"id": "rep_cavity_none", "kind": "report", "photo": "P24", "refs": ["P24", "P9"],
     "text": "This cavity did not show signs of water accumulation as would be expected compared to the interstitial space in car #1 (Image 24) (see Image 9 for comparison).",
     "describes": True, "claims": [C("absent", ("elevator", "equipment", "other"), POOL)]},
    {"id": "rep_cavity_cmp", "kind": "report", "photo": "P9", "refs": ["P24", "P9"],
     "text": "This cavity did not show signs of water accumulation as would be expected compared to the interstitial space in car #1 (Image 24) (see Image 9 for comparison).",
     "describes": True, "claims": [C("present", ("elevator", "equipment", "other"), POOL)], "optional": True},
    {"id": "rep_drywall_cut", "kind": "report", "photo": "P7", "refs": ["P7"],
     "text": "Drywall was removed to 2 ft above the floor along the hallway (Photo 7).", "describes": True,
     "claims": [C("present", "wall", ("missing_material",))], "not_visual": ["2 ft (a measurement)"]},
    {"id": "rep_measured_lf", "kind": "report", "photo": "P8", "refs": ["P8"],
     "text": "The adjuster measured 14 linear feet of damaged baseboard (Photo 8).", "describes": True,
     "claims": [C("present", "baseboard_trim", ANY)], "not_visual": ["14 linear feet"]},
    {"id": "rep_exit_sign", "kind": "report", "photo": "P5", "refs": ["P5"],
     "text": "Signs of water intrusion are visible around the exit sign (Photo 5).", "describes": True,
     "claims": [C("present", ("signage", "wall", "ceiling"), WATER)]},
    {"id": "rep_door_sill", "kind": "report", "photo": "P20", "refs": ["P20"],
     "text": "The door sill shows surface rust along its length (Image 20).", "describes": True,
     "claims": [C("present", ("door", "elevator"), RUST)]},
    {"id": "rep_no_mould", "kind": "report", "photo": "P6", "refs": ["P6"],
     "text": "No visible mould on the walls or the ceiling (Photo 6).", "describes": True,
     "claims": [C("absent", "wall", MOULD), C("absent", "ceiling", MOULD)]},
    {"id": "rep_carpet_dry", "kind": "report", "photo": "P9", "refs": ["P9"],
     "text": "The carpet appeared dry at the time of inspection (Photo 9).", "describes": True,
     "claims": [C("absent", "floor", WET)]},
    {"id": "rep_no_exterior", "kind": "report", "photo": "P1", "refs": ["P1"],
     "text": "There was no apparent damage to the exterior of the building (Photo 1).", "describes": True,
     "claims": [C("absent", "exterior", ANY)]},
    {"id": "rep_caused_by", "kind": "report", "photo": "P3", "refs": ["P3"],
     "text": "The loss was caused by a failed supply line in the unit above (Photo 3).", "describes": False, "claims": [],
     "not_visual": ["the cause"]},
    {"id": "rep_taken_by", "kind": "report", "photo": "P2", "refs": ["P1", "P2", "P3"],
     "text": "Photos 1-3 were taken by the field adjuster on 05/26/2026.", "describes": False, "claims": [],
     "not_visual": ["who took them and when"]},
    # ---- statements about a range of photos together
    {"id": "set_contamination", "kind": "report", "photo": "P18", "refs": ["P17", "P18", "P19", "P20"],
     "text": "YA confirmed water contamination along the door hanger, car operator assembly, panels, jambs and door sill (Images 17-20).",
     "describes": True, "claims": [C("present", ("door", "elevator", "equipment"), WATER, scope="set")]},
    {"id": "set_unable", "kind": "report", "photo": "P25", "refs": ["P21", "P22", "P23", "P24", "P25", "P26", "P27", "P28"],
     "text": "YA was unable to document physical evidence of water intrusion or related damage to the COP, the car-top controller boards or the wiring harnesses (Images 21-28).",
     "describes": True, "claims": [C("absent", EQUIP, WATER, scope="set")]},
    {"id": "set_stockroom", "kind": "report", "photo": "P5", "refs": ["P4", "P5", "P6", "P7"],
     "text": "Photos 4-7 show the stockroom.", "describes": True, "claims": [], "optional_claims": True},
    {"id": "set_spotting", "kind": "report", "photo": "P6", "refs": ["P5", "P6", "P7", "P8"],
     "text": "Closer inspection of the circuit boards revealed water spotting and white powdery corrosion residue at solder joints (Images 5-8).",
     "describes": True, "claims": [C("present", EQUIP, STAIN, scope="set"), C("present", EQUIP, RUST, scope="set")]},
    # ---- damage-item rows
    {"id": "row_stain_mod", "kind": "damage_item", "photo": "P1", "refs": ["P1"],
     "text": "Water staining on the Ceiling, Moderate.", "describes": True,
     "claims": [C("present", "ceiling", STAIN, severity=2)]},
    {"id": "row_peel_severe", "kind": "damage_item", "photo": "P3", "refs": ["P3"],
     "text": "Paint peeling on the Drywall, Severe.", "describes": True,
     "claims": [C("present", "wall", PEEL, severity=3)]},
    {"id": "row_debris", "kind": "damage_item", "photo": "P5", "refs": ["P5"],
     "text": "Debris on the Floor, Moderate.", "describes": True,
     "claims": [C("present", "floor", ("debris",), severity=2)]},
]
