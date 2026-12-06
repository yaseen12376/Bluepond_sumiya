"""form-v1 round 2 (5 Dec 2026): a fresh set for the fixes made after round 1 (app/eval/form_v1.py).

Round 1 passed its bars, but the box check turned down right answers (a LOSS LOCATION box stacked under a MORTGAGEE
box, NAME OF INSURED under CARRIER, PROPERTY ADDRESS beside a mailing box) and qwen3.5:4b answered "" for filled loss
boxes. form-v1.1 fixed those after seeing round-1 cases, so round 1 cannot prove the fixes: these five forms are new
(layouts and values not used before) and pre-registered before any run. Round 1's cases are run again with the fixed
code as a check that nothing got worse there (seen cases, not proof).

  python -m app.eval.form_v1_r2 build | plan
  python -m app.eval.form_v1_r2 run --model M --arm off|on         the fresh set
  python -m app.eval.form_v1_r2 rerun --model M                    round 1's cases, form on, fixed code
  python -m app.eval.form_v1_r2 score
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app import gpu_lock
from app.config import settings
from app.eval import form_v1 as r1
from app.eval.form_v1 import _cell, _fonts, _heading, _sha, _ticks, right

OUT = r1.OUT / "r2"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r1.CODE + ["app/eval/form_v1_r2.py"]
BARS = {
    "R1": "qwen3.5:4b (live): fields right on >= off; wrong-box on <= off, and 0 for property_address.",
    "R2": "qwen3.5:9b: fields right on >= off.",
    "R3": "Right answers turned down by the box check (a rejected value that equals the truth, field left empty): 0 on both models.",
    "R4": "Round 1's 8 cases again, form on, fixed code (seen cases): right >= round 1's on-arm for both models.",
    "R5": "Short set fnol.pdf + adjuster_report.pdf, form on, fixed code: fields right = the off arm's for both models.",
    "go_live": "Recommend going live only if R1-R5 hold (and round 1's B1-B5 held). The user decides.",
}


def _a1(pg):
    """Agency block on the right; the spouse's mailing address is a street address; insured's is a PO box."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "CARRIER", ["Summit Ridge Insurance Company"])
    _cell(pg, (306, 52, 572, 74), "AGENCY", ["Blue Spruce Insurance Agency"])
    _cell(pg, (40, 74, 306, 96), "POLICY NUMBER", ["SRI-HO-5521873"])
    _cell(pg, (306, 74, 572, 96), "CONTACT NAME", ["Kara Doyle"])
    _cell(pg, (40, 96, 306, 116), "DATE OF LOSS", ["06/14/2026"])
    _cell(pg, (306, 96, 572, 116), inline=[("PHONE (A/C, No, Ext):", "(970) 555-0122", 70)])
    _cell(pg, (40, 116, 306, 136), "AGENCY CUSTOMER ID", ["BSIA-4410"])
    _cell(pg, (306, 116, 572, 136), inline=[("E-MAIL ADDRESS:", "kdoyle@bluespruceins.com", 64)])
    _heading(pg, (40, 136, 572, 152), "INSURED")
    _cell(pg, (40, 152, 306, 174), "NAME OF INSURED", ["Marcus Bell"])
    _cell(pg, (306, 152, 572, 174), "NAME OF SPOUSE", ["Elena Bell"])
    _cell(pg, (40, 174, 306, 208), "INSURED'S MAILING ADDRESS", ["PO Box 87", "Durango, CO 81302"])
    _cell(pg, (306, 174, 572, 208), "SPOUSE'S MAILING ADDRESS", ["1102 Pine Hollow Rd", "Bayfield, CO 81122"])
    _heading(pg, (40, 208, 572, 224), "CONTACT")
    _cell(pg, (40, 224, 306, 246), "NAME OF CONTACT", ["Marcus Bell"])
    _cell(pg, (306, 224, 572, 246), "CONTACT PHONE #", ["(970) 555-0168"])
    _cell(pg, (40, 246, 572, 268), "CONTACT'S E-MAIL ADDRESS", ["mbell@example.com"])
    _heading(pg, (40, 268, 572, 284), "LOSS")
    _cell(pg, (40, 284, 380, 320), "LOCATION OF LOSS",
          inline=[("STREET:", "455 Animas View Dr", 34), ("CITY, STATE, ZIP:", "Durango, CO 81301", 62)])
    _cell(pg, (380, 284, 572, 320), "KIND OF LOSS")
    _ticks(pg, 384, 296, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"WIND"}, gap=60)
    _cell(pg, (40, 320, 572, 350), "DESCRIPTION OF LOSS", ["High winds blew a tree down onto the garage roof."])


def _a2(pg):
    """Empty LOCATION OF LOSS box; both the insured's and the contact's mailing addresses are street addresses."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 220, 74), "CARRIER", ["Harborline Mutual"])
    _cell(pg, (220, 52, 400, 74), "POLICY NUMBER", ["HLM-882-4401"])
    _cell(pg, (400, 52, 572, 74), "DATE OF LOSS", ["02/11/2026"])
    _heading(pg, (40, 74, 572, 90), "INSURED")
    _cell(pg, (40, 90, 572, 112), "NAME OF INSURED", ["Okafor Family Trust"])
    _cell(pg, (40, 112, 306, 146), "INSURED'S MAILING ADDRESS", ["3300 Seaview Blvd", "Galveston, TX 77550"])
    _cell(pg, (306, 112, 572, 146), "PRIMARY PHONE #", ["(409) 555-0102"])
    _heading(pg, (40, 146, 572, 162), "CONTACT")
    _cell(pg, (40, 162, 306, 184), "NAME OF CONTACT", ["Chidi Okafor"])
    _cell(pg, (306, 162, 572, 184), "CONTACT PHONE #", ["(409) 555-0175"])
    _cell(pg, (40, 184, 572, 218), "CONTACT'S MAILING ADDRESS", ["18 Quarry Ln", "Houston, TX 77006"])
    _heading(pg, (40, 218, 572, 234), "LOSS")
    _cell(pg, (40, 234, 380, 270), "LOCATION OF LOSS", inline=[("STREET:", "", 34), ("CITY, STATE, ZIP:", "", 62)])
    _cell(pg, (380, 234, 572, 270), "KIND OF LOSS")
    _ticks(pg, 384, 246, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"WATER"}, gap=60)
    _cell(pg, (40, 270, 572, 300), "DESCRIPTION OF LOSS", ["Roof leak during a storm; ceiling damage in two bedrooms."])


def _a3(pg):
    """PREMISES ADDRESS stacked right under a BILLING ADDRESS box (same edges); a lienholder box with its own address
    and loan number beside them; claim and policy numbers side by side; Times."""
    f = _fonts(("tibo", 7.0), ("tiro", 10.0))
    _heading(pg, (40, 30, 572, 54), "PROPERTY CLAIM NOTICE", 15, "tibo")
    _cell(pg, (40, 54, 220, 82), "INSURANCE COMPANY", ["Cedar Point Insurance Co."], f=f)
    _cell(pg, (220, 54, 400, 82), "POLICY NO.", ["CPI-77310-PR"], f=f)
    _cell(pg, (400, 54, 572, 82), "CLAIM NO.", ["CL-2026-55817"], f=f)
    _cell(pg, (40, 82, 306, 106), "NAMED INSURED", ["Lakeview Dental Group PC"], f=f)
    _cell(pg, (306, 82, 440, 106), "DATE OF LOSS", ["03/27/2026"], f=f)
    _cell(pg, (440, 82, 572, 106), "DATE REPORTED", ["03/28/2026"], f=f)
    _cell(pg, (40, 106, 306, 160), "BILLING ADDRESS", ["Attn: Accounts Payable", "PO Box 1200", "Cleveland, OH 44101"], f=f)
    _cell(pg, (40, 160, 306, 200), "PREMISES ADDRESS", ["7710 Lakeshore Blvd", "Cleveland, OH 44108"], f=f)
    _cell(pg, (306, 106, 572, 160), "LIENHOLDER", ["Great Lakes Bank", "900 Euclid Ave, Cleveland, OH 44115"], f=f)
    _cell(pg, (306, 160, 572, 200), "LOAN NO.", ["GLB-662190"], f=f)
    _cell(pg, (40, 200, 306, 226), "TYPE OF LOSS", ["Water - sprinkler leak"], f=f)
    _cell(pg, (306, 200, 572, 226), "ESTIMATED LOSS", ["$18,200.00"], f=f)
    _cell(pg, (40, 226, 306, 262), "CONTACT", ["Dr. Amy Hsu", "(216) 555-0139"], f=f)
    _cell(pg, (306, 226, 572, 262), "CONTACT E-MAIL", ["ahsu@lakeviewdental.com"], f=f)


def _a4(pg):
    """Unruled, Courier: a producer and a "Prior Claim #" next to a blank "Claim #:"."""
    pg.insert_text((36, 60), "LOSS NOTICE", fontname="cobo", fontsize=15)
    rows = [("Insured Name: Diane Kowalski", "Policy Number: WHS-300927"),
            ("Insured Mailing Address: 61 Birch Ct, Erie, PA 16505", "Prior Claim #: PC-1122"),
            ("Property Address (location of loss):", "Date of Loss: 01/19/2026"),
            ("2405 W 26th St, Erie, PA 16506", "Claim #:"),
            ("Producer: Bayfront Insurance Agency", "Producer Phone: (814) 555-0110"),
            ("Insurer: Keystone Home Mutual", "Type of Loss: Fire"),
            ("Contact: Diane Kowalski", "Contact Phone: (814) 555-0187"),
            ("Estimated Loss: $27,600.00", "")]
    for i, (a, b) in enumerate(rows):
        y = 100 + 20 * i
        pg.insert_text((36, y), a, fontname="cour", fontsize=8)
        if b:
            pg.insert_text((372, y), b, fontname="cour", fontsize=8)
    pg.insert_text((36, 100 + 20 * len(rows) + 10), "Description: Kitchen fire; smoke damage throughout the first floor.",
                   fontname="cour", fontsize=8)


def _a5(pg):
    """A company insured; its property manager is the contact with her own street mailing address; a date of birth
    beside the date of loss; an INSURED LOCATION CODE; regular-weight labels."""
    f = _fonts(("helv", 6.5), ("helv", 9.0))
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "AGENCY", ["Prairie Wind Insurance Services"], f=f)
    _cell(pg, (306, 52, 572, 74), "CARRIER", ["Heartland Fire & Casualty"], f=f)
    _cell(pg, (40, 74, 306, 96), "CONTACT NAME", ["Joel Ames"], f=f)
    _cell(pg, (306, 74, 572, 96), "POLICY NUMBER", ["HFC-CP-118204"], f=f)
    _cell(pg, (40, 96, 306, 116), inline=[("PHONE (A/C, No, Ext):", "(402) 555-0100", 72)], f=f)
    _cell(pg, (306, 96, 440, 116), "INSURED LOCATION CODE", ["LOC-003"], f=f)
    _cell(pg, (440, 96, 572, 116), "DATE OF LOSS", ["04/30/2026"], f=f)
    _heading(pg, (40, 116, 572, 132), "INSURED")
    _cell(pg, (40, 132, 572, 154), "NAME OF INSURED", ["Platte River Apartments LLC"], f=f)
    _cell(pg, (40, 154, 306, 188), "INSURED'S MAILING ADDRESS", ["PO Box 3310", "Omaha, NE 68103"], f=f)
    _cell(pg, (306, 154, 440, 188), "PRIMARY PHONE #", ["(402) 555-0150"], f=f)
    _cell(pg, (440, 154, 572, 188), "DATE OF BIRTH", ["04/02/1975"], f=f)
    _heading(pg, (40, 188, 572, 204), "CONTACT")
    _cell(pg, (40, 204, 306, 226), "NAME OF CONTACT", ["Rita Velasquez"], f=f)
    _cell(pg, (306, 204, 572, 226), "CONTACT PHONE #", ["(402) 555-0191"], f=f)
    _cell(pg, (40, 226, 306, 260), "CONTACT'S MAILING ADDRESS", ["820 N 114th St, Suite 210", "Omaha, NE 68154"], f=f)
    _cell(pg, (306, 226, 572, 260), "CONTACT'S E-MAIL ADDRESS", ["rvelasquez@plattemgmt.com"], f=f)
    _heading(pg, (40, 260, 572, 276), "LOSS")
    _cell(pg, (40, 276, 380, 312), "LOCATION OF LOSS",
          inline=[("STREET:", "2650 S 132nd St", 34), ("CITY, STATE, ZIP:", "Omaha, NE 68144", 62)], f=f)
    _cell(pg, (380, 276, 572, 312), "KIND OF LOSS", f=f)
    _ticks(pg, 384, 288, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"HAIL"}, gap=60)
    _cell(pg, (40, 312, 572, 342), "DESCRIPTION OF LOSS", ["Hail damaged roofs and siding on buildings A to D."], f=f)


SYNTH = {
    "a1_agency_right_spouse": (_a1, {
        "truth": {"claim_number": "", "policy_number": "SRI-HO-5521873", "carrier": "Summit Ridge Insurance Company",
                  "insured_name": "Marcus Bell", "property_address": "455 Animas View Dr, Durango, CO 81301",
                  "date_of_loss": "2026-06-14", "loss_type": "wind", "contact_name": "Marcus Bell",
                  "contact_phone": "(970) 555-0168", "contact_email": "mbell@example.com"},
        "decoys": {"property_address": ["PO Box 87, Durango, CO 81302", "1102 Pine Hollow Rd, Bayfield, CO 81122"],
                   "policy_number": ["BSIA-4410"], "carrier": ["Blue Spruce Insurance Agency"],
                   "contact_name": ["Kara Doyle"], "contact_phone": ["(970) 555-0122"],
                   "contact_email": ["kdoyle@bluespruceins.com"], "insured_name": ["Elena Bell"]}}),
    "a2_empty_loss_contact_mailing": (_a2, {
        "truth": {"claim_number": "", "policy_number": "HLM-882-4401", "carrier": "Harborline Mutual",
                  "insured_name": "Okafor Family Trust", "property_address": "", "date_of_loss": "2026-02-11",
                  "loss_type": "water", "contact_name": "Chidi Okafor", "contact_phone": "(409) 555-0175"},
        "decoys": {"property_address": ["3300 Seaview Blvd, Galveston, TX 77550", "18 Quarry Ln, Houston, TX 77006"],
                   "contact_phone": ["(409) 555-0102"]}}),
    "a3_premises_under_billing": (_a3, {
        "truth": {"claim_number": "CL-2026-55817", "policy_number": "CPI-77310-PR", "carrier": "Cedar Point Insurance Co.",
                  "insured_name": "Lakeview Dental Group PC", "property_address": "7710 Lakeshore Blvd, Cleveland, OH 44108",
                  "date_of_loss": "2026-03-27", "date_reported": "2026-03-28", "loss_type": "water",
                  "reported_amount": "18200.00", "contact_name": ["Dr. Amy Hsu", "Amy Hsu"],
                  "contact_phone": "(216) 555-0139", "contact_email": "ahsu@lakeviewdental.com"},
        "decoys": {"property_address": ["PO Box 1200, Cleveland, OH 44101", "900 Euclid Ave, Cleveland, OH 44115"],
                   "policy_number": ["GLB-662190", "CL-2026-55817"], "claim_number": ["CPI-77310-PR", "GLB-662190"],
                   "carrier": ["Great Lakes Bank"]}}),
    "a4_unruled_courier_producer": (_a4, {
        "truth": {"claim_number": "", "policy_number": "WHS-300927", "carrier": "Keystone Home Mutual",
                  "insured_name": "Diane Kowalski", "property_address": "2405 W 26th St, Erie, PA 16506",
                  "date_of_loss": "2026-01-19", "loss_type": "fire", "reported_amount": "27600.00",
                  "contact_name": "Diane Kowalski", "contact_phone": "(814) 555-0187"},
        "decoys": {"property_address": ["61 Birch Ct, Erie, PA 16505"], "claim_number": ["PC-1122"],
                   "carrier": ["Bayfront Insurance Agency"], "contact_phone": ["(814) 555-0110"]}}),
    "a5_company_pm_contact": (_a5, {
        "truth": {"claim_number": "", "policy_number": "HFC-CP-118204", "carrier": "Heartland Fire & Casualty",
                  "insured_name": "Platte River Apartments LLC", "property_address": "2650 S 132nd St, Omaha, NE 68144",
                  "date_of_loss": "2026-04-30", "loss_type": "hail", "contact_name": "Rita Velasquez",
                  "contact_phone": "(402) 555-0191", "contact_email": "rvelasquez@plattemgmt.com"},
        "decoys": {"property_address": ["PO Box 3310, Omaha, NE 68103", "820 N 114th St, Suite 210, Omaha, NE 68154"],
                   "policy_number": ["LOC-003"], "date_of_loss": ["1975-04-02"], "contact_name": ["Joel Ames"],
                   "contact_phone": ["(402) 555-0100"], "carrier": ["Prairie Wind Insurance Services"]}}),
}


def build() -> None:
    import fitz

    CASES_DIR.mkdir(parents=True, exist_ok=True)
    for name, (fn, _) in SYNTH.items():
        pdf = fitz.open()
        fn(pdf.new_page(width=612, height=792))
        pdf.save(CASES_DIR / f"{name}.pdf")
        pdf.close()
    (CASES_DIR / "truth.json").write_text(json.dumps({n: t for n, (_, t) in SYNTH.items()}, indent=2), encoding="utf-8")
    print(f"built {len(SYNTH)} cases in {CASES_DIR}")


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": {**r1.RULES, "rejected_right": (
            "A field left empty whose check.rejected holds a value that is right by the scoring rule: a right answer "
            "the box check turned down.")}, "bars": BARS, "fields": r1.FIELDS,
        "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(r1.BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}")


def _score(fields: dict, case: dict) -> dict:
    sc = r1.score_case(fields, case)
    sc["rejected_right"] = sum(1 for r in sc["rows"] if not r["ok"] and not r["pred"]
                               and any(right(r["field"], v, r["truth"]) for v in r["rejected"]))
    return sc


def _run(cases: dict, model: str, arm: str, out_file: Path, label: str) -> None:
    from app.vision import document, ocr_reread
    from app.vision.tasks.extract import extract

    settings.form_view = settings.form_check = arm == "on"
    settings.form_types = {"fnol", "adjuster_report"}
    out = {"model": model, "arm": arm, "label": label, "started": time.strftime("%Y-%m-%d %H:%M"), "cases": {}}
    sys.stdout.reconfigure(encoding="utf-8")
    with gpu_lock.hold(f"eval form-v1 {label} {model} {arm}"):
        for name, c in cases.items():
            p = Path(c["file"])
            if _sha(p) != c["sha"]:
                sys.exit(f"{name}: file changed since the plan")
            doc = document.load(p)
            ocr_reread.reread_doc(doc)
            t0 = time.time()
            ex = extract(doc, "fnol", text_model=model, vision_model=model)
            sc = _score(ex["fields"], c)
            out["cases"][name] = {**sc, "seconds": round(time.time() - t0, 1), "prompt_version": ex.get("prompt_version")}
            print(f"{label} {name:30s} {arm:3s} right {sc['right']}/{sc['fields']} wrong-box {sc['wrong_box']} "
                  f"rejected-right {sc['rejected_right']} ({out['cases'][name]['seconds']}s)", flush=True)
            for r in sc["rows"]:
                if not r["ok"]:
                    print(f"    x {r['field']}: truth={r['truth']!r} pred={r['pred']!r} ({r['status']})"
                          + (" WRONG BOX" if r["wrong_box"] else "") + (f" rejected={r['rejected']}" if r["rejected"] else ""),
                          flush=True)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")


def run(model: str, arm: str) -> None:
    if not PLAN.exists():
        sys.exit("not planned")
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = [c for c, h in planned["code"].items() if _sha(r1.BACKEND / c) != h]
    if changed:
        sys.exit(f"code changed since the round-2 plan: {changed}")
    _run(planned["cases"], model, arm, OUT / f"{r1._tag(model, arm)}.json", "r2")


def rerun(model: str) -> None:
    planned = json.loads(r1.PLAN.read_text(encoding="utf-8"))
    _run(planned["cases"], model, "on", OUT / f"r1fix_{r1._tag(model, 'on')}.json", "r1fix")


def score() -> None:
    sys.stdout.reconfigure(encoding="utf-8")

    def load(p: Path) -> dict | None:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    for model in ("qwen3.5:4b", "qwen3.5:9b"):
        t = r1._tag(model, "x")[:-2]
        print(f"\n{model} — round 2 (fresh)")
        runs = {arm: load(OUT / f"{t}_{arm}.json") for arm in ("off", "on")}
        for name in SYNTH:
            cells = [(runs[a] or {}).get("cases", {}).get(name) for a in ("off", "on")]
            print(f"  {name:30s} " + "  ".join(
                f"{a} {c['right']}/{c['fields']} wb {c['wrong_box']} rr {c['rejected_right']}" if c else f"{a} -"
                for a, c in zip(("off", "on"), cells)))
        for a, r in runs.items():
            if r:
                cs = r["cases"].values()
                print(f"  TOTAL {a}: right {sum(c['right'] for c in cs)}/{sum(c['fields'] for c in cs)} "
                      f"wrong-box {sum(c['wrong_box'] for c in cs)} rejected-right {sum(c['rejected_right'] for c in cs)}")
        fix, old = load(OUT / f"r1fix_{t}_on.json"), load(r1.OUT / f"{t}_on.json")
        if fix and old:
            print(f"  round 1 again, form on: before fix {sum(c['right'] for c in old['cases'].values())}"
                  f" -> after fix {sum(c['right'] for c in fix['cases'].values())}"
                  f" of {sum(c['fields'] for c in fix['cases'].values())};"
                  f" rejected-right {sum(c['rejected_right'] for c in fix['cases'].values())}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "plan", "run", "rerun", "score"])
    ap.add_argument("--model")
    ap.add_argument("--arm", choices=["off", "on"])
    a = ap.parse_args(argv)
    if a.cmd == "build":
        build()
    elif a.cmd == "plan":
        plan()
    elif a.cmd == "run":
        run(a.model, a.arm)
    elif a.cmd == "rerun":
        rerun(a.model)
    else:
        score()


if __name__ == "__main__":
    main()
