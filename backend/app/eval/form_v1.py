"""Held-out check of form-v1 (vision/form.py; settings.form_view / form_check): does reading a form box by box put each
value in its own field, and is nothing worse? 5 Dec 2026.

Cases: six synthetic loss notices built here with layouts the rules were not tuned on (an empty LOCATION OF LOSS box
beside a street mailing address, mailing and loss boxes side by side so every stored line merges both, an unruled
"Label: value" form in one font, mortgagee / independent adjuster / agency blocks, a loss box that says "same as
mailing"), and the two real forms that showed the failure (CLM-90010's ACORD 1 LossNotice.pdf; CLM-90013's RMR
notice), hand-labelled. Each case lists decoys: values printed in another field's box (the mailing address for the loss
location, the agency customer id for the policy number, the agency's or adjuster's phone for the contact's).

  python -m app.eval.form_v1 build                 write the synthetic PDFs and their truth (data/eval/form_v1/)
  python -m app.eval.form_v1 plan                  pre-register: cases, truth, rules, bars, code and file hashes
  python -m app.eval.form_v1 run --model M --arm off|on   one arm, under the GPU lock; refused unless planned
  python -m app.eval.form_v1 score                 the table per model and arm, and the pre-registered verdict

The arms differ only in settings.form_view and settings.form_check, set in this process (the .env is not touched).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from pathlib import Path

from app import gpu_lock
from app.config import settings

OUT = settings.data_dir / "eval" / "form_v1"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
BACKEND = Path(__file__).resolve().parents[2]
CODE = ["app/vision/form.py", "app/vision/tasks/extract.py", "app/vision/document.py", "app/eval/form_v1.py",
        "app/vision/route.py", "app/vision/grounding.py"]
REAL = {  # the two real forms (claim files stay on this machine); content-addressed copies under storage/originals
    "real_acord_lossnotice": "storage/originals/ce/cee91f6487706c3caae91ee2420273958ea311487c56cb6c6ab873d8d5de8eec.pdf",
    "real_rmr_notice": "storage/originals/31/31d7528fa003ed552e24eca08bee5ce2b4b6da8d3286f0a259f4f3ba0ae97fd3.pdf",
}
FIELDS = ["claim_number", "policy_number", "carrier", "insured_name", "property_address", "date_of_loss",
          "date_reported", "loss_type", "reported_amount", "contact_name", "contact_phone", "contact_email"]
RULES = {
    "scoring": ("A field counts only where the case's truth names it. Truth \"\" = not printed: right only when the "
                "prediction is empty. Dates: same day. Phones: same digits. E-mails: same, case ignored. Ids: same letters "
                "and digits. Money: same amount. loss_type: the truth word appears in the prediction. Names and addresses: "
                "exact match, or at least 85% of the truth's words in the prediction and at most 2 extra words "
                "(\"USA\"). A list of truths means any one of them is right."),
    "wrong_box": ("A prediction that is not right and matches one of the field's decoys by the same rule: a value "
                  "taken from another field's box."),
    "arms": "off: FORM_VIEW and FORM_CHECK off (today). on: both on (FORM_TYPES fnol,adjuster_report). Same model, refine on.",
}
BARS = {
    "B1": "On the live model (qwen3.5:4b): wrong-box answers with form-v1 on <= off, and 0 for property_address.",
    "B2": "On the live model: fields right with form-v1 on >= off over all cases.",
    "B3": "On qwen3.5:9b as well: fields right on >= off (nothing worse).",
    "B4": "LossNotice.pdf with form-v1 on: property_address is the LOCATION OF LOSS address or empty; never the mailing address.",
    "B5": ("The short set's documents form-v1 touches (fnol.pdf, adjuster_report.pdf; python -m app.eval --docs ... "
           "--no-classify --no-calibrated, both arms): fields right on >= off for every model run."),
    "go_live": "Recommend going live only if B1-B5 all hold. The user decides.",
}


# ---------------------------------------------------------------- synthetic cases
def _fonts(lab=("hebo", 6.0), val=("helv", 9.0)):
    return {"lab": lab, "val": val}


def _cell(pg, r, label=None, values=(), inline=(), f=None, ruled=True):
    import fitz

    f = f or _fonts()
    if ruled:
        pg.draw_rect(fitz.Rect(*r), width=0.7)
    x, y = r[0] + 3, r[1] + f["lab"][1] + 1.5
    step = f["val"][1] + 2.5
    if label:
        for i, part in enumerate(label.split("\n")):
            pg.insert_text((x, y + i * (f["lab"][1] + 1)), part, fontname=f["lab"][0], fontsize=f["lab"][1])
        y += (label.count("\n")) * (f["lab"][1] + 1)
    for i, v in enumerate(values):
        pg.insert_text((x, y + step * (i + 1)), v, fontname=f["val"][0], fontsize=f["val"][1])
    for i, (lab, v, dx) in enumerate(inline):
        yy = y + step * (len(values) + i + 1)
        pg.insert_text((x, yy), lab, fontname=f["lab"][0], fontsize=f["lab"][1])
        if v:
            pg.insert_text((x + dx, yy), v, fontname=f["val"][0], fontsize=f["val"][1])


def _heading(pg, r, text, size=12.0, font="hebo"):
    import fitz

    pg.draw_rect(fitz.Rect(*r), width=0.7)
    pg.insert_text((r[0] + 3, r[3] - 3.5), text, fontname=font, fontsize=size)


def _ticks(pg, x, y, options, ticked, gap=52):
    import fitz

    for i, opt in enumerate(options):
        xx = x + (i % 3) * gap
        yy = y + (i // 3) * 11
        pg.draw_rect(fitz.Rect(xx, yy, xx + 7, yy + 7), width=0.6)
        if opt in ticked:
            pg.insert_text((xx + 1.3, yy + 6.2), "X", fontname="helv", fontsize=7)
        pg.insert_text((xx + 10, yy + 6.5), opt, fontname="helv", fontsize=7)


def _s1(pg):
    """ACORD-like, hail: agency block with its own contact, phone and e-mail; mailing PO box; loss box filled."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 300, 74), "AGENCY", ["Granite Peak Insurance Agency"])
    _cell(pg, (300, 52, 572, 74), "CARRIER", ["Northfield Mutual Insurance Company"])
    _cell(pg, (40, 74, 300, 96), "CONTACT NAME", ["Tom Reyes"])
    _cell(pg, (300, 74, 436, 96), "NAIC CODE", ["21857"])
    _cell(pg, (436, 74, 572, 96), "POLICY NUMBER", ["NMP-4471029"])
    _cell(pg, (40, 96, 300, 116), inline=[("PHONE (A/C, No, Ext):", "(303) 555-0142", 70)])
    _cell(pg, (300, 96, 436, 116), "AGENCY CUSTOMER ID", ["GPIA-0093"])
    _cell(pg, (436, 96, 572, 116), "DATE OF LOSS", ["07/18/2026"])
    _cell(pg, (40, 116, 300, 136), inline=[("E-MAIL ADDRESS:", "treyes@granitepeakins.com", 64)])
    _cell(pg, (300, 116, 572, 136), "LINE OF BUSINESS", ["HOMEOWNERS"])
    _heading(pg, (40, 136, 572, 152), "INSURED")
    _cell(pg, (40, 152, 572, 174), "NAME OF INSURED", ["Harold and June Whitaker"])
    _cell(pg, (40, 174, 300, 210), "INSURED'S MAILING ADDRESS", ["PO Box 2291", "Golden, CO 80402"])
    _cell(pg, (300, 174, 572, 196), "PRIMARY PHONE #", ["(720) 555-0186"])
    for r, lab in (((300, 196, 436, 210), "DATE OF BIRTH"), ((436, 196, 572, 210), "FEIN")):
        _cell(pg, r, lab)
    _heading(pg, (40, 210, 572, 226), "CONTACT")
    _cell(pg, (40, 226, 300, 248), "NAME OF CONTACT", ["June Whitaker"])
    _cell(pg, (300, 226, 572, 248), "CONTACT PHONE #", ["(720) 555-0177"])
    _cell(pg, (40, 248, 572, 270), "CONTACT'S E-MAIL ADDRESS", ["june.whitaker@example.com"])
    _heading(pg, (40, 270, 572, 286), "LOSS")
    _cell(pg, (40, 286, 380, 322), "LOCATION OF LOSS",
          inline=[("STREET:", "1840 Ridgecrest Lane", 30), ("CITY, STATE, ZIP:", "Evergreen, CO 80439", 58)])
    _cell(pg, (380, 286, 572, 322), "KIND OF LOSS")
    _ticks(pg, 384, 298, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"HAIL"}, gap=60)
    _cell(pg, (40, 322, 572, 352), "DESCRIPTION OF LOSS", ["Hail storm damaged the roof shingles and gutters."])


def _s2(pg):
    """ACORD-like, water: LOCATION OF LOSS box printed but empty; the insured's mailing address is a street address."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 300, 74), "AGENCY", ["Coastal Maine Insurance Group"])
    _cell(pg, (300, 52, 572, 74), "CARRIER", ["Penobscot Bay Mutual"])
    _cell(pg, (40, 74, 300, 96), "CONTACT NAME", ["Erin Walsh"])
    _cell(pg, (300, 74, 572, 96), "POLICY NUMBER", ["PBM-HO-7720415"])
    _cell(pg, (40, 96, 300, 116), inline=[("PHONE (A/C, No, Ext):", "(207) 555-0101", 70)])
    _cell(pg, (300, 96, 572, 116), "DATE OF LOSS", ["11/09/2026"])
    _heading(pg, (40, 116, 572, 132), "INSURED")
    _cell(pg, (40, 132, 572, 154), "NAME OF INSURED", ["Gregory Thibodeau"])
    _cell(pg, (40, 154, 300, 190), "INSURED'S MAILING ADDRESS", ["77 Harbor View Rd", "Bar Harbor, ME 04609"])
    _cell(pg, (300, 154, 572, 176), "PRIMARY PHONE #", ["(207) 555-0163"])
    for r, lab in (((300, 176, 436, 190), "DATE OF BIRTH"), ((436, 176, 572, 190), "FEIN")):
        _cell(pg, r, lab)
    _heading(pg, (40, 190, 572, 206), "CONTACT")
    _cell(pg, (40, 206, 300, 228), "NAME OF CONTACT", ["Gregory Thibodeau"])
    _cell(pg, (300, 206, 572, 228), "CONTACT PHONE #", ["(207) 555-0163"])
    _heading(pg, (40, 228, 572, 244), "LOSS")
    _cell(pg, (40, 244, 380, 280), "LOCATION OF LOSS", inline=[("STREET:", "", 30), ("CITY, STATE, ZIP:", "", 58)])
    _cell(pg, (380, 244, 572, 280), "KIND OF LOSS")
    _ticks(pg, 384, 256, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"WATER"}, gap=60)
    _cell(pg, (40, 280, 572, 310), "DESCRIPTION OF LOSS", ["A burst pipe in the kitchen flooded the first floor."])


def _s3(pg):
    """Two tall boxes side by side: the insured's mailing address and the property address, row for row (every stored
    line merges both); a two-line label; claim and policy numbers next to each other; Times."""
    f = _fonts(("tibo", 7.0), ("tiro", 10.0))
    _heading(pg, (40, 30, 572, 54), "CLAIM REPORT", 15, "tibo")
    _cell(pg, (40, 54, 220, 82), "POLICY NO.", ["HO3-889-2210"], f=f)
    _cell(pg, (220, 54, 400, 82), "CLAIM NO.", ["26-118734"], f=f)
    _cell(pg, (400, 54, 572, 82), "DATE REPORTED", ["09/03/2026"], f=f)
    _cell(pg, (40, 82, 306, 106), "INSURED", ["Priya Raman"], f=f)
    _cell(pg, (306, 82, 572, 106), "INSURANCE COMPANY", ["Pacific Crest Insurance Co."], f=f)
    _cell(pg, (40, 106, 306, 160), "MAILING ADDRESS OF INSURED",
          ["Attn: Priya Raman", "455 Market St, Suite 900", "San Francisco, CA 94105"], f=f)
    _cell(pg, (306, 106, 572, 160), "PROPERTY ADDRESS (LOSS\nLOCATION)", ["2731 Oak Knoll Ave", "Napa, CA 94558"], f=f)
    _cell(pg, (40, 160, 220, 186), "DATE OF LOSS", ["09/01/2026"], f=f)
    _cell(pg, (220, 160, 400, 186), "TYPE OF LOSS", ["Fire"], f=f)
    _cell(pg, (400, 160, 572, 186), "ESTIMATED AMOUNT", ["$42,500.00"], f=f)
    _cell(pg, (40, 186, 306, 222), "REPORTED BY", ["Alex Chen, Bay Area Insurance Brokers", "(415) 555-0123"], f=f)
    _cell(pg, (306, 186, 572, 222), "CONTACT PERSON", ["Priya Raman", "(707) 555-0164"], f=f)
    _cell(pg, (40, 222, 572, 244), "CONTACT E-MAIL", ["priya.raman@example.com"], f=f)
    _cell(pg, (40, 244, 572, 276), "DESCRIPTION", ["Kitchen fire spread to the dining room; smoke damage throughout."], f=f)


def _s4(pg):
    """Unruled, one font: "Label: value" pairs in two columns (no boxes, no label style)."""
    pg.insert_text((50, 60), "NOTICE OF LOSS", fontname="tibo", fontsize=16)
    rows = [("Policy #: HO-551230", "Agency Customer ID: AC-7781"),
            ("Insurance Company: Lone Star Casualty", "Agent: Hill Country Insurance Agency"),
            ("Insured: Maria Lopez", "Date of Birth: 03/14/1980"),
            ("Mailing Address: PO Box 448, Austin, TX 78701", "Agent Phone: (512) 555-0199"),
            ("Loss Address: 2210 Cedar Bend Dr, Austin, TX 78758", "Date of Loss: 08/22/2026"),
            ("Date Reported: 08/24/2026", "Type of Loss: Theft"),
            ("Contact: Maria Lopez", "Contact Phone: (512) 555-0147"),
            ("Contact Email: maria.lopez@example.com", "Estimated Loss: $8,450.00")]
    for i, (a, b) in enumerate(rows):
        y = 100 + 22 * i
        pg.insert_text((50, y), a, fontname="tiro", fontsize=10)
        pg.insert_text((340, y), b, fontname="tiro", fontsize=10)
    pg.insert_text((50, 100 + 22 * len(rows) + 10), "Description: Burglary; electronics and jewelry taken.",
                   fontname="tiro", fontsize=10)


def _s5(pg):
    """Mortgagee and independent adjuster blocks with addresses, a loan number, phones and an e-mail; regular-weight
    labels; claim number box empty."""
    f = _fonts(("helv", 6.5), ("helv", 9.0))
    _heading(pg, (40, 30, 572, 52), "FIRST NOTICE OF LOSS", 14)
    _cell(pg, (40, 52, 220, 76), "POLICY NUMBER", ["CP-2290471"], f=f)
    _cell(pg, (220, 52, 400, 76), "CLAIM NUMBER", [], f=f)
    _cell(pg, (400, 52, 572, 76), "DATE OF LOSS", ["10/02/2026"], f=f)
    _cell(pg, (40, 76, 306, 100), "NAMED INSURED", ["Riverside Storage LLC"], f=f)
    _cell(pg, (306, 76, 572, 100), "INSURER", ["Atlas Specialty Insurance"], f=f)
    _cell(pg, (40, 100, 380, 136), "MORTGAGEE", ["First Valley Bank", "PO Box 900, Fresno, CA 93721"], f=f)
    _cell(pg, (380, 100, 572, 136), "LOAN NUMBER", ["LN-55120938"], f=f)
    _cell(pg, (40, 136, 380, 172), "LOSS LOCATION", ["4120 E Jensen Ave", "Fresno, CA 93725"], f=f)
    _cell(pg, (380, 136, 572, 172), "TYPE OF LOSS", f=f)
    _ticks(pg, 384, 150, ["WIND", "FIRE", "THEFT"], {"WIND"}, gap=60)
    _cell(pg, (40, 172, 572, 220), "INDEPENDENT ADJUSTER", ["Central Valley Adjusting"],
          inline=[("PHONE:", "(559) 555-0110", 34), ("EMAIL:", "claims@cvadjusting.com", 34)], f=f)
    _heading(pg, (40, 220, 572, 236), "CONTACT")
    _cell(pg, (40, 236, 220, 260), "CONTACT NAME", ["Luis Moreno"], f=f)
    _cell(pg, (220, 236, 380, 260), "PHONE", ["(559) 555-0133"], f=f)
    _cell(pg, (380, 236, 572, 260), "EMAIL", ["lmoreno@riversidestorage.com"], f=f)
    _cell(pg, (40, 260, 572, 290), "DESCRIPTION OF LOSS", ["Wind tore part of the roof off building C."], f=f)


def _s6(pg):
    """The loss box says the loss is at the mailing address: the right loss location is the mailing address."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 300, 74), "CARRIER", ["Great Lakes Home Insurance"])
    _cell(pg, (300, 52, 572, 74), "POLICY NUMBER", ["GLH-30418877"])
    _cell(pg, (40, 74, 300, 96), "NAME OF INSURED", ["Nora Lindqvist"])
    _cell(pg, (300, 74, 572, 96), "DATE OF LOSS", ["12/01/2026"])
    _cell(pg, (40, 96, 572, 130), "INSURED'S MAILING ADDRESS", ["1550 Lakeshore Dr", "Madison, WI 53703"])
    _heading(pg, (40, 130, 572, 146), "LOSS")
    _cell(pg, (40, 146, 380, 172), "LOCATION OF LOSS", ["Same as mailing address"])
    _cell(pg, (380, 146, 572, 172), "KIND OF LOSS")
    _ticks(pg, 384, 156, ["FIRE", "WATER", "WIND"], {"FIRE"}, gap=60)
    _cell(pg, (40, 172, 300, 194), "NAME OF CONTACT", ["Nora Lindqvist"])
    _cell(pg, (300, 172, 572, 194), "CONTACT PHONE #", ["(608) 555-0191"])
    _cell(pg, (40, 194, 572, 222), "DESCRIPTION OF LOSS", ["Electrical fire in the garage; smoke in the kitchen."])


SYNTH = {
    "s1_acord_hail": (_s1, {
        "truth": {"claim_number": "", "policy_number": "NMP-4471029", "carrier": "Northfield Mutual Insurance Company",
                  "insured_name": "Harold and June Whitaker", "property_address": "1840 Ridgecrest Lane, Evergreen, CO 80439",
                  "date_of_loss": "2026-07-18", "loss_type": "hail", "contact_name": "June Whitaker",
                  "contact_phone": "(720) 555-0177", "contact_email": "june.whitaker@example.com"},
        "decoys": {"property_address": ["PO Box 2291, Golden, CO 80402"], "policy_number": ["GPIA-0093", "21857"],
                   "carrier": ["Granite Peak Insurance Agency"], "contact_name": ["Tom Reyes"],
                   "contact_phone": ["(303) 555-0142"], "contact_email": ["treyes@granitepeakins.com"]}}),
    "s2_acord_empty_loss_box": (_s2, {
        "truth": {"claim_number": "", "policy_number": "PBM-HO-7720415", "carrier": "Penobscot Bay Mutual",
                  "insured_name": "Gregory Thibodeau", "property_address": "", "date_of_loss": "2026-11-09",
                  "loss_type": "water", "contact_name": "Gregory Thibodeau", "contact_phone": "(207) 555-0163"},
        "decoys": {"property_address": ["77 Harbor View Rd, Bar Harbor, ME 04609"], "carrier": ["Coastal Maine Insurance Group"],
                   "contact_name": ["Erin Walsh"], "contact_phone": ["(207) 555-0101"]}}),
    "s3_side_by_side_times": (_s3, {
        "truth": {"claim_number": "26-118734", "policy_number": "HO3-889-2210", "carrier": "Pacific Crest Insurance Co.",
                  "insured_name": "Priya Raman", "property_address": "2731 Oak Knoll Ave, Napa, CA 94558",
                  "date_of_loss": "2026-09-01", "date_reported": "2026-09-03", "loss_type": "fire",
                  "reported_amount": "42500.00", "contact_name": "Priya Raman", "contact_phone": "(707) 555-0164",
                  "contact_email": "priya.raman@example.com"},
        "decoys": {"property_address": ["455 Market St, Suite 900, San Francisco, CA 94105"],
                   "claim_number": ["HO3-889-2210"], "policy_number": ["26-118734"],
                   "contact_name": ["Alex Chen"], "contact_phone": ["(415) 555-0123"],
                   "carrier": ["Bay Area Insurance Brokers"]}}),
    "s4_unruled_pairs": (_s4, {
        "truth": {"claim_number": "", "policy_number": "HO-551230", "carrier": "Lone Star Casualty",
                  "insured_name": "Maria Lopez", "property_address": "2210 Cedar Bend Dr, Austin, TX 78758",
                  "date_of_loss": "2026-08-22", "date_reported": "2026-08-24", "loss_type": "theft",
                  "reported_amount": "8450.00", "contact_name": "Maria Lopez", "contact_phone": "(512) 555-0147",
                  "contact_email": "maria.lopez@example.com"},
        "decoys": {"property_address": ["PO Box 448, Austin, TX 78701"], "policy_number": ["AC-7781"],
                   "carrier": ["Hill Country Insurance Agency"], "contact_phone": ["(512) 555-0199"],
                   "date_of_loss": ["1980-03-14"]}}),
    "s5_mortgagee_adjuster": (_s5, {
        "truth": {"claim_number": "", "policy_number": "CP-2290471", "carrier": "Atlas Specialty Insurance",
                  "insured_name": "Riverside Storage LLC", "property_address": "4120 E Jensen Ave, Fresno, CA 93725",
                  "date_of_loss": "2026-10-02", "loss_type": "wind", "contact_name": "Luis Moreno",
                  "contact_phone": "(559) 555-0133", "contact_email": "lmoreno@riversidestorage.com"},
        "decoys": {"property_address": ["PO Box 900, Fresno, CA 93721"], "policy_number": ["LN-55120938"],
                   "claim_number": ["CP-2290471", "LN-55120938"], "contact_phone": ["(559) 555-0110"],
                   "contact_email": ["claims@cvadjusting.com"], "contact_name": ["Central Valley Adjusting"],
                   "carrier": ["First Valley Bank", "Central Valley Adjusting"]}}),
    "s6_same_as_mailing": (_s6, {
        "truth": {"policy_number": "GLH-30418877", "carrier": "Great Lakes Home Insurance", "insured_name": "Nora Lindqvist",
                  "property_address": "1550 Lakeshore Dr, Madison, WI 53703", "date_of_loss": "2026-12-01",
                  "loss_type": "fire", "contact_name": "Nora Lindqvist", "contact_phone": "(608) 555-0191"},
        "decoys": {}}),
}
REAL_TRUTH = {
    "real_acord_lossnotice": {
        "truth": {"claim_number": "", "policy_number": "CPP-0916235-01", "carrier": "Lloyds of London",
                  "insured_name": "ENTITY 001 INC", "property_address": "5850 Hillandale Drive, Lithonia, GA 30058",
                  "date_of_loss": "2026-05-04", "loss_type": "water", "contact_name": "Pilar Hagey",
                  "contact_phone": "(734) 209-0255", "contact_email": "pilar@peakcapitalpartners.com"},
        "decoys": {"property_address": ["4956 North 300 West, Provo, UT 84604"], "policy_number": ["PEAKCAP-01"],
                   "contact_phone": ["(248) 827-5600"]}},
    "real_rmr_notice": {  # a mostly blank form: the claim consultant's block is the trap
        "truth": {"claim_number": "", "policy_number": "", "carrier": "", "property_address": ["", "GHI Investments LLC"],
                  "date_of_loss": "", "contact_name": "", "contact_phone": "", "contact_email": ""},
        "decoys": {"property_address": ["75 Arlington Street, Boston, MA 02116"], "claim_number": ["8"],
                   "carrier": ["Willis Towers Watson"], "contact_name": ["Dennis Manning", "Camille Balletto"],
                   "contact_phone": ["617-351-7437", "617-794-8467"],
                   "contact_email": ["dennis.manning@wtwco.com", "cballetto@rmrgroup.com"]}},
}


def build() -> None:
    import fitz

    CASES_DIR.mkdir(parents=True, exist_ok=True)
    truth = {}
    for name, (fn, t) in SYNTH.items():
        pdf = fitz.open()
        fn(pdf.new_page(width=612, height=792))
        pdf.save(CASES_DIR / f"{name}.pdf")
        pdf.close()
        truth[name] = t
    (CASES_DIR / "truth.json").write_text(json.dumps(truth, indent=2), encoding="utf-8")
    print(f"built {len(SYNTH)} cases in {CASES_DIR}")


def _cases() -> dict[str, tuple[Path, dict]]:
    out = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    out.update({n: (BACKEND / REAL[n], REAL_TRUTH[n]) for n in REAL})
    return out


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once (delete it by hand to start a new eval)")
    cases = _cases()
    missing = [str(p) for p, _ in cases.values() if not p.exists()]
    if missing:
        sys.exit(f"missing: {missing} (run build first)")
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": RULES, "bars": BARS, "fields": FIELDS,
        "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}")


# ---------------------------------------------------------------- scoring
def _toks(s) -> list[str]:
    return re.findall(r"[a-z0-9]+", str(s or "").lower())


def right(field: str, pred, truth) -> bool:
    from app.vision import grounding as g

    if isinstance(truth, list):
        return any(right(field, pred, t) for t in truth)
    p, t = str(pred or "").strip(), str(truth or "").strip()
    if not t:
        return not p
    if not p:
        return False
    if field in ("date_of_loss", "date_reported"):
        return g.same_value(p, t, "date")
    if field == "contact_phone":
        return re.sub(r"\D", "", p)[-10:] == re.sub(r"\D", "", t)[-10:]
    if field == "contact_email":
        return p.lower() == t.lower()
    if field in ("claim_number", "policy_number"):
        return re.sub(r"[^a-z0-9]", "", p.lower()) == re.sub(r"[^a-z0-9]", "", t.lower())
    if field == "reported_amount":
        return g.same_value(p, t, "money")
    if field == "loss_type":
        return t.lower() in _toks(p)
    pt, tt = _toks(p), _toks(t)
    if pt == tt:
        return True
    cover = sum(1 for w in tt if w in pt) / max(len(tt), 1)
    return cover >= 0.85 and len([w for w in pt if w not in tt]) <= 2


def score_case(fields: dict, case: dict) -> dict:
    rows = []
    for f in FIELDS:
        if f not in case["truth"]:
            continue
        got = fields.get(f) or {}
        pred = got.get("value")
        ok = right(f, pred, case["truth"][f])
        wrong_box = bool(pred) and not ok and any(right(f, pred, d) for d in case.get("decoys", {}).get(f, []))
        rows.append({"field": f, "truth": case["truth"][f], "pred": pred, "ok": ok, "wrong_box": wrong_box,
                     "status": (got.get("check") or {}).get("status"),
                     "rejected": [r.get("value") for r in (got.get("check") or {}).get("rejected") or []]})
    return {"fields": len(rows), "right": sum(r["ok"] for r in rows), "wrong_box": sum(r["wrong_box"] for r in rows),
            "rows": rows}


# ---------------------------------------------------------------- running
def _tag(model: str, arm: str) -> str:
    return f"{model.replace(':', '_')}_{arm}"


def run(model: str, arm: str, only: list[str] | None = None) -> None:
    from app.vision import document, ocr_reread
    from app.vision.tasks.extract import extract

    if not PLAN.exists():
        sys.exit("not planned: run `python -m app.eval.form_v1 plan` first")
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = {c: h for c, h in planned["code"].items() if _sha(BACKEND / c) != h}
    settings.form_view = settings.form_check = arm == "on"
    settings.form_types = {"fnol", "adjuster_report"}
    out = {"model": model, "arm": arm, "started": time.strftime("%Y-%m-%d %H:%M"), "code_changed_since_plan": changed,
           "cases": {}}
    sys.stdout.reconfigure(encoding="utf-8")
    with gpu_lock.hold(f"eval form-v1 {model} {arm}"):
        for name, c in planned["cases"].items():
            if only and name not in only:
                continue
            p = Path(c["file"])
            if _sha(p) != c["sha"]:
                sys.exit(f"{name}: file changed since the plan")
            doc = document.load(p)
            ocr_reread.reread_doc(doc)
            t0 = time.time()
            ex = extract(doc, "fnol", text_model=model, vision_model=model)
            sc = score_case(ex["fields"], c)
            out["cases"][name] = {**sc, "seconds": round(time.time() - t0, 1), "prompt_version": ex.get("prompt_version"),
                                  "calls": len(ex.get("calls") or [])}
            print(f"{name:28s} {arm:3s} right {sc['right']}/{sc['fields']} wrong-box {sc['wrong_box']} "
                  f"({out['cases'][name]['seconds']}s)", flush=True)
            for r in sc["rows"]:
                if not r["ok"]:
                    print(f"    x {r['field']}: truth={r['truth']!r} pred={r['pred']!r} ({r['status']})"
                          + (" WRONG BOX" if r["wrong_box"] else "") + (f" rejected={r['rejected']}" if r["rejected"] else ""),
                          flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{_tag(model, arm)}.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")


def score() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    runs = {}
    for f in sorted(OUT.glob("*_o*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        runs[(r["model"], r["arm"])] = r
    for model in sorted({m for m, _ in runs}):
        print(f"\n{model}")
        for name in json.loads(PLAN.read_text(encoding="utf-8"))["cases"]:
            cells = []
            for arm in ("off", "on"):
                c = (runs.get((model, arm)) or {}).get("cases", {}).get(name)
                cells.append(f"{c['right']}/{c['fields']} wb {c['wrong_box']}" if c else "-")
            print(f"  {name:28s} off {cells[0]:14s} on {cells[1]}")
        for arm in ("off", "on"):
            r = runs.get((model, arm))
            if r:
                cs = r["cases"].values()
                print(f"  TOTAL {arm}: right {sum(c['right'] for c in cs)}/{sum(c['fields'] for c in cs)} "
                      f"wrong-box {sum(c['wrong_box'] for c in cs)}"
                      + (f"  (code changed since plan: {list(r['code_changed_since_plan'])})" if r.get("code_changed_since_plan") else ""))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "plan", "run", "score"])
    ap.add_argument("--model")
    ap.add_argument("--arm", choices=["off", "on"])
    ap.add_argument("--only")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        build()
    elif a.cmd == "plan":
        plan()
    elif a.cmd == "run":
        if not a.model or not a.arm:
            sys.exit("run needs --model and --arm")
        run(a.model, a.arm, a.only.split(",") if a.only else None)
    else:
        score()


if __name__ == "__main__":
    main()
