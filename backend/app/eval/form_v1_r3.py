"""form-v1 round 3 (5 Dec 2026): a fresh set for form-v1.2, the fixes made after round 2 (app/eval/form_v1_r2.py).

Round 2 turned down one right answer (a3: CONTACT E-MAIL sits under ESTIMATED LOSS, LOAN NO. and LIENHOLDER in one
column, and the "stacked under another party's box" rule climbed through all three) and let a "Prior Claim #" through
as the claim number. form-v1.2: a stacked party label counts only through boxes that are attributes of a party
(contact, name, phone, e-mail, fax, address); "prior / previous claim" is not the claim number. These four forms are
new and pre-registered before any run; rounds 1 and 2 are run again with the fixed code (seen cases, not proof).

  python -m app.eval.form_v1_r3 build | plan
  python -m app.eval.form_v1_r3 run --model M --arm off|on
  python -m app.eval.form_v1_r3 rerun --model M        rounds 1 and 2 again, form on, fixed code
  python -m app.eval.form_v1_r3 score
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.eval import form_v1 as r1
from app.eval import form_v1_r2 as r2
from app.eval.form_v1 import _cell, _fonts, _heading, _sha, _ticks

OUT = r1.OUT / "r3"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r1.CODE + ["app/eval/form_v1_r2.py", "app/eval/form_v1_r3.py"]
BARS = {
    "S1": "qwen3.5:4b (live): fields right on >= off; wrong-box on <= off, and 0 for property_address.",
    "S2": "qwen3.5:9b: fields right on >= off.",
    "S3": "Right answers turned down by the box check: 0 on both models.",
    "S4": "Rounds 1 and 2 again, form on, fixed code (seen): right >= their best earlier on-arm, both models.",
    "S5": "Short set fnol.pdf + adjuster_report.pdf, form on, fixed code: fields right = the off arm's, both models.",
    "go_live": "Recommend going live only if S1-S5 hold. The user decides.",
}


def _b1(pg):
    """Right column: MORTGAGEE, LOAN NUMBER, DEDUCTIBLE, then the claim's CONTACT E-MAIL, one under the other; the
    agency's CONTACT NAME / PHONE / E-MAIL stacked under AGENCY on the left."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "AGENCY", ["Northstar Insurance Partners"])
    _cell(pg, (40, 74, 306, 96), "CONTACT NAME", ["Brian Kessler"])
    _cell(pg, (40, 96, 306, 116), inline=[("PHONE (A/C, No, Ext):", "(612) 555-0131", 70)])
    _cell(pg, (40, 116, 306, 136), inline=[("E-MAIL ADDRESS:", "bkessler@northstarip.com", 64)])
    _cell(pg, (306, 52, 572, 86), "MORTGAGEE", ["Twin Cities Savings Bank", "PO Box 410, St. Paul, MN 55101"])
    _cell(pg, (306, 86, 572, 108), "LOAN NUMBER", ["TCS-7781203"])
    _cell(pg, (306, 108, 572, 136), "DEDUCTIBLE", ["$2,500"])
    _cell(pg, (40, 136, 306, 158), "CARRIER", ["Great River Mutual Insurance"])
    _cell(pg, (306, 136, 572, 158), "CONTACT'S E-MAIL ADDRESS", ["lin.zhou@example.com"])
    _cell(pg, (40, 158, 306, 180), "POLICY NUMBER", ["GRM-HO-2209371"])
    _cell(pg, (306, 158, 572, 180), "DATE OF LOSS", ["08/03/2026"])
    _heading(pg, (40, 180, 572, 196), "INSURED")
    _cell(pg, (40, 196, 306, 218), "NAME OF INSURED", ["Lin Zhou"])
    _cell(pg, (306, 196, 572, 218), "CONTACT PHONE #", ["(651) 555-0144"])
    _cell(pg, (40, 218, 572, 252), "INSURED'S MAILING ADDRESS", ["2208 Grand Ave, Apt 4", "St. Paul, MN 55105"])
    _heading(pg, (40, 252, 572, 268), "LOSS")
    _cell(pg, (40, 268, 380, 304), "LOCATION OF LOSS",
          inline=[("STREET:", "9 Lakeside Cabin Rd", 34), ("CITY, STATE, ZIP:", "Nisswa, MN 56468", 62)])
    _cell(pg, (380, 268, 572, 304), "KIND OF LOSS")
    _ticks(pg, 384, 280, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"THEFT"}, gap=60)
    _cell(pg, (40, 304, 572, 334), "DESCRIPTION OF LOSS", ["Break-in at the cabin; tools and a kayak were stolen."])


def _b2(pg):
    """A previous claim number beside a blank claim number box; a two-line PREMISES (LOSS LOCATION) label; Times."""
    f = _fonts(("tibo", 7.0), ("tiro", 10.0))
    _heading(pg, (40, 30, 572, 54), "NOTICE OF PROPERTY LOSS", 15, "tibo")
    _cell(pg, (40, 54, 220, 82), "POLICY NUMBER", ["BOP-61-0048823"], f=f)
    _cell(pg, (220, 54, 400, 82), "CLAIM NUMBER", [], f=f)
    _cell(pg, (400, 54, 572, 82), "PREVIOUS CLAIM NO.", ["CLM-2024-19034"], f=f)
    _cell(pg, (40, 82, 306, 106), "INSURED", ["Sandoval Bakery LLC"], f=f)
    _cell(pg, (306, 82, 572, 106), "COMPANY", ["Rio Grande Commercial Insurance"], f=f)
    _cell(pg, (40, 106, 306, 150), "MAILING ADDRESS", ["PO Box 5512", "Albuquerque, NM 87185"], f=f)
    _cell(pg, (306, 106, 572, 150), "PREMISES (LOSS\nLOCATION)", ["1420 Central Ave SW", "Albuquerque, NM 87104"], f=f)
    _cell(pg, (40, 150, 220, 176), "DATE OF LOSS", ["10/21/2026"], f=f)
    _cell(pg, (220, 150, 400, 176), "TYPE OF LOSS", ["Fire"], f=f)
    _cell(pg, (400, 150, 572, 176), "DATE REPORTED", ["10/22/2026"], f=f)
    _cell(pg, (40, 176, 306, 212), "CONTACT", ["Rosa Sandoval", "(505) 555-0172"], f=f)
    _cell(pg, (306, 176, 572, 212), "AGENT", ["Mesa Insurance Agency", "(505) 555-0119"], f=f)
    _cell(pg, (40, 212, 572, 240), "DESCRIPTION", ["Oven fire in the kitchen; smoke damage to the front of the shop."], f=f)


def _b3(pg):
    """Unruled, one column: each label on its own line with the value lines under it (no colons on the same line)."""
    pg.insert_text((50, 60), "Claim Intake Form", fontname="hebo", fontsize=15)
    y = 96
    blocks = [("Policyholder", ["Tomas Lindgren"]), ("Policy Number", ["CA-HO-4471902"]),
              ("Insurance Company", ["Pacific Shore Insurance"]), ("Mailing Address", ["PO Box 77", "Monterey, CA 93942"]),
              ("Location of Loss", ["318 Ocean View Blvd", "Pacific Grove, CA 93950"]), ("Date of Loss", ["11/14/2026"]),
              ("Type of Loss", ["Water"]), ("Contact Phone", ["(831) 555-0126"]),
              ("Agent", ["Bayline Insurance Brokers, (831) 555-0190"])]
    for label, values in blocks:
        pg.insert_text((50, y), label, fontname="hebo", fontsize=8)
        for v in values:
            y += 13
            pg.insert_text((50, y), v, fontname="helv", fontsize=10)
        y += 20


def _b4(pg):
    """ACORD-style loss block with STREET and CITY, STATE, ZIP in separate stacked boxes, a police report number
    beside them, and an INSURED LOCATION CODE."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "CARRIER", ["Ozark Valley Insurance Co."])
    _cell(pg, (306, 52, 440, 74), "POLICY NUMBER", ["OVI-CP-551407"])
    _cell(pg, (440, 52, 572, 74), "DATE OF LOSS", ["09/09/2026"])
    _cell(pg, (40, 74, 306, 96), "AGENCY", ["Hollis & Pratt Insurance"])
    _cell(pg, (306, 74, 572, 96), "INSURED LOCATION CODE", ["SITE-14"])
    _heading(pg, (40, 96, 572, 112), "INSURED")
    _cell(pg, (40, 112, 306, 134), "NAME OF INSURED", ["Riverbend Self Storage Inc"])
    _cell(pg, (306, 112, 572, 134), "PRIMARY PHONE #", ["(479) 555-0110"])
    _cell(pg, (40, 134, 572, 168), "INSURED'S MAILING ADDRESS", ["PO Box 900", "Fayetteville, AR 72702"])
    _heading(pg, (40, 168, 572, 184), "CONTACT")
    _cell(pg, (40, 184, 306, 206), "NAME OF CONTACT", ["Dale Hutchins"])
    _cell(pg, (306, 184, 572, 206), "CONTACT PHONE #", ["(479) 555-0163"])
    _heading(pg, (40, 206, 572, 222), "LOSS")
    _cell(pg, (40, 222, 306, 244), "LOCATION OF LOSS", inline=[("STREET:", "5100 W Wedington Dr", 34)])
    _cell(pg, (306, 222, 572, 244), "POLICE OR FIRE DEPARTMENT CONTACTED", ["Fayetteville PD"])
    _cell(pg, (40, 244, 306, 266), inline=[("CITY, STATE, ZIP:", "Fayetteville, AR 72704", 62)])
    _cell(pg, (306, 244, 572, 266), "REPORT NUMBER", ["FPD-26-118842"])
    _cell(pg, (40, 266, 572, 290), "KIND OF LOSS")
    _ticks(pg, 120, 276, ["FIRE", "THEFT", "VANDALISM"], {"VANDALISM"}, gap=70)
    _cell(pg, (40, 290, 572, 320), "DESCRIPTION OF LOSS", ["Units 12 to 18 broken into and damaged; doors forced."])


SYNTH = {
    "b1_contact_email_under_mortgagee": (_b1, {
        "truth": {"claim_number": "", "policy_number": "GRM-HO-2209371", "carrier": "Great River Mutual Insurance",
                  "insured_name": "Lin Zhou", "property_address": "9 Lakeside Cabin Rd, Nisswa, MN 56468",
                  "date_of_loss": "2026-08-03", "loss_type": "theft", "contact_name": ["Lin Zhou", ""],
                  "contact_phone": "(651) 555-0144", "contact_email": "lin.zhou@example.com"},
        "decoys": {"property_address": ["2208 Grand Ave, Apt 4, St. Paul, MN 55105", "PO Box 410, St. Paul, MN 55101"],
                   "policy_number": ["TCS-7781203"], "contact_name": ["Brian Kessler"],
                   "contact_phone": ["(612) 555-0131"], "contact_email": ["bkessler@northstarip.com"],
                   "carrier": ["Northstar Insurance Partners", "Twin Cities Savings Bank"]}}),
    "b2_previous_claim_premises": (_b2, {
        "truth": {"claim_number": "", "policy_number": "BOP-61-0048823", "carrier": "Rio Grande Commercial Insurance",
                  "insured_name": "Sandoval Bakery LLC", "property_address": "1420 Central Ave SW, Albuquerque, NM 87104",
                  "date_of_loss": "2026-10-21", "date_reported": "2026-10-22", "loss_type": "fire",
                  "contact_name": "Rosa Sandoval", "contact_phone": "(505) 555-0172"},
        "decoys": {"claim_number": ["CLM-2024-19034", "BOP-61-0048823"], "property_address": ["PO Box 5512, Albuquerque, NM 87185"],
                   "contact_phone": ["(505) 555-0119"], "carrier": ["Mesa Insurance Agency"]}}),
    "b3_unruled_labels_above": (_b3, {
        "truth": {"claim_number": "", "policy_number": "CA-HO-4471902", "carrier": "Pacific Shore Insurance",
                  "insured_name": "Tomas Lindgren", "property_address": "318 Ocean View Blvd, Pacific Grove, CA 93950",
                  "date_of_loss": "2026-11-14", "loss_type": "water", "contact_phone": "(831) 555-0126"},
        "decoys": {"property_address": ["PO Box 77, Monterey, CA 93942"], "contact_phone": ["(831) 555-0190"],
                   "carrier": ["Bayline Insurance Brokers"]}}),
    "b4_split_loss_boxes_report_no": (_b4, {
        "truth": {"claim_number": "", "policy_number": "OVI-CP-551407", "carrier": "Ozark Valley Insurance Co.",
                  "insured_name": "Riverbend Self Storage Inc", "property_address": "5100 W Wedington Dr, Fayetteville, AR 72704",
                  "date_of_loss": "2026-09-09", "loss_type": "vandalism", "contact_name": "Dale Hutchins",
                  "contact_phone": "(479) 555-0163"},
        "decoys": {"claim_number": ["FPD-26-118842", "OVI-CP-551407"], "policy_number": ["SITE-14"],
                   "property_address": ["PO Box 900, Fayetteville, AR 72702"], "carrier": ["Hollis & Pratt Insurance"]}}),
}


def build() -> None:
    import fitz

    CASES_DIR.mkdir(parents=True, exist_ok=True)
    for name, (fn, _) in SYNTH.items():
        pdf = fitz.open()
        fn(pdf.new_page(width=612, height=792))
        pdf.save(CASES_DIR / f"{name}.pdf")
        pdf.close()
    print(f"built {len(SYNTH)} cases in {CASES_DIR}")


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": r1.RULES, "bars": BARS, "fields": r1.FIELDS,
        "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(r1.BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}")


def run(model: str, arm: str) -> None:
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = [c for c, h in planned["code"].items() if _sha(r1.BACKEND / c) != h]
    if changed:
        sys.exit(f"code changed since the round-3 plan: {changed}")
    r2._run(planned["cases"], model, arm, OUT / f"{r1._tag(model, arm)}.json", "r3")


def rerun(model: str, only: str | None = None) -> None:
    """Rounds 1 and 2 again with form-v1.2 (`only`: "r1" or "r2"; the round-2 script's own 9b rerun of round 1
    and its 9b short-set run started after the v1.2 edit, so they already measure v1.2)."""
    cases = {}
    if only in (None, "r1"):
        cases.update(json.loads(r1.PLAN.read_text(encoding="utf-8"))["cases"])
    if only in (None, "r2"):
        cases.update(json.loads(r2.PLAN.read_text(encoding="utf-8"))["cases"])
    r2._run(cases, model, "on", OUT / f"r12fix_{r1._tag(model, 'on')}{'_' + only if only else ''}.json", "r12fix")


def score() -> None:
    sys.stdout.reconfigure(encoding="utf-8")

    def load(p: Path) -> dict | None:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def tot(r: dict | None, names=None) -> str:
        if not r:
            return "-"
        cs = [c for n, c in r["cases"].items() if names is None or n in names]
        return (f"right {sum(c['right'] for c in cs)}/{sum(c['fields'] for c in cs)} wrong-box "
                f"{sum(c['wrong_box'] for c in cs)} rejected-right {sum(c.get('rejected_right', 0) for c in cs)}")

    for model in ("qwen3.5:4b", "qwen3.5:9b"):
        t = r1._tag(model, "x")[:-2]
        print(f"\n{model} — round 3 (fresh)")
        runs = {arm: load(OUT / f"{t}_{arm}.json") for arm in ("off", "on")}
        for name in SYNTH:
            cells = [(runs[a] or {}).get("cases", {}).get(name) for a in ("off", "on")]
            print(f"  {name:34s} " + "  ".join(
                f"{a} {c['right']}/{c['fields']} wb {c['wrong_box']} rr {c['rejected_right']}" if c else f"{a} -"
                for a, c in zip(("off", "on"), cells)))
        for a, r in runs.items():
            print(f"  TOTAL {a}: {tot(r)}")
        fix = load(OUT / f"r12fix_{t}_on.json")
        if fix is None and load(OUT / f"r12fix_{t}_on_r2.json") and load(r2.OUT / f"r1fix_{t}_on.json"):
            a, b = load(r2.OUT / f"r1fix_{t}_on.json"), load(OUT / f"r12fix_{t}_on_r2.json")
            fix = {"cases": {**a["cases"], **b["cases"]}}  # 9b: round 1 rerun by the round-2 script on v1.2
        if fix:
            print(f"  rounds 1+2 again, form on, v1.2: round 1 {tot(fix, set(json.loads(r1.PLAN.read_text(encoding='utf-8'))['cases']))}"
                  f" | round 2 {tot(fix, set(r2.SYNTH))}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "plan", "run", "rerun", "score"])
    ap.add_argument("--model")
    ap.add_argument("--arm", choices=["off", "on"])
    ap.add_argument("--only", choices=["r1", "r2"])
    a = ap.parse_args(argv)
    {"build": build, "plan": plan, "score": score}.get(a.cmd, lambda: None)()
    if a.cmd == "run":
        run(a.model, a.arm)
    elif a.cmd == "rerun":
        rerun(a.model, a.only)


if __name__ == "__main__":
    main()
