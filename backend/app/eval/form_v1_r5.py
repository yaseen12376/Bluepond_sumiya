"""form-v1 round 5 (5 Dec 2026): a fresh set for form-v1.4, the fixes made after round 4 (app/eval/form_v1_r4.py).

Round 4 passed on the fresh forms, but the rerun of round 1 on qwen3.5:4b took the insured's mailing address for an
empty LOCATION OF LOSS box (s2): the box check turned it down, the re-ask gave it again citing the loss box's label
line, and with no piece there holding it the check had nothing to judge. And qwen3.5:4b still left the real
LossNotice's loss location and loss type empty: neither field is "critical", so nothing asked again.
form-v1.4: an answer the box check turned down is not taken when a later read gives it again outside the field's own
box; an empty loss location whose own box on a form page is filled, and an empty loss type where no KIND OF LOSS box is
ticked and the loss is described, are asked once more, told which box to read; checkbox options in a titled box take
that title. These four forms are new and pre-registered before any run; rounds 1 to 4 are run again with v1.4.

  python -m app.eval.form_v1_r5 build | plan
  python -m app.eval.form_v1_r5 run --model M --arm off|on
  python -m app.eval.form_v1_r5 rerun --model M        rounds 1 to 4 again, form on, v1.4
  python -m app.eval.form_v1_r5 score
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.eval import form_v1 as r1
from app.eval import form_v1_r2 as r2
from app.eval import form_v1_r4 as r4
from app.eval.form_v1 import _cell, _heading, _sha, _ticks

OUT = r1.OUT / "r5"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r4.CODE + ["app/eval/form_v1_r5.py"]
BEST = {  # best earlier on-arm, fields right (rounds 1-4, any form-v1 version)
    "qwen3.5:4b": {"r1": 77, "r2": 51, "r3": 37, "r4": 39},
    "qwen3.5:9b": {"r1": 79, "r2": 51, "r3": 37, "r4": 39},
}
BARS = {
    "U1": "qwen3.5:4b (live): round 5 fields right on >= off; wrong-box on <= off, and 0 for property_address.",
    "U2": "qwen3.5:9b: round 5 fields right on >= off.",
    "U3": "Right answers turned down by the box check: 0 on both models (round 5 and the reruns).",
    "U4": "Rounds 1 to 4 again, form on, v1.4 (seen): right >= their best earlier on-arm, both models "
          "(4b: 77/79, 51/51, 37/37, 39/39; 9b: 79/79, 51/51, 37/37, 39/39).",
    "U5": "Short set fnol.pdf + adjuster_report.pdf, form on, v1.4: fields right = the off arm's (11/11, 7/8), both models.",
    "U6": "The real LossNotice.pdf, form on, v1.4: loss location right or not found, never the mailing address, both models.",
    "go_live": "Recommend going live only if U1-U6 hold. The user decides.",
}


def _d1(pg):
    """An empty LOCATION OF LOSS box (the loss is described in words only) beside a filled mailing address; no KIND
    OF LOSS box ticked and the description names a theft; the agency's e-mail stacked under the agency."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "AGENCY", ["Riverside Insurance Brokers"])
    _cell(pg, (306, 52, 572, 74), "CARRIER", ["Heartland Mutual Insurance"])
    _cell(pg, (40, 74, 306, 96), inline=[("E-MAIL ADDRESS:", "desk@riversideib.com", 64)])
    _cell(pg, (306, 74, 572, 96), "POLICY NUMBER", ["HMI-HO-6650127"])
    _heading(pg, (40, 96, 572, 112), "INSURED")
    _cell(pg, (40, 112, 306, 134), "NAME OF INSURED", ["Jonah Whitfield"])
    _cell(pg, (306, 112, 572, 134), "DATE OF LOSS", ["09/22/2026"])
    _cell(pg, (40, 134, 572, 168), "INSURED'S MAILING ADDRESS", ["815 Locust St", "Des Moines, IA 50309"])
    _heading(pg, (40, 168, 572, 184), "LOSS")
    _cell(pg, (40, 184, 306, 220), "LOCATION OF LOSS", inline=[("STREET:", "", 34), ("CITY, STATE, ZIP:", "", 62)])
    _cell(pg, (306, 184, 572, 220), "KIND OF LOSS")
    _ticks(pg, 330, 200, ["FIRE", "THEFT", "WATER"], set(), gap=60)
    _cell(pg, (40, 220, 572, 250), "DESCRIPTION OF LOSS",
          ["Trailer with landscaping tools stolen from a job site off Highway 65; police report filed."])
    _heading(pg, (40, 250, 572, 266), "CONTACT")
    _cell(pg, (40, 266, 306, 288), "NAME OF CONTACT", ["Jonah Whitfield"])
    _cell(pg, (306, 266, 572, 288), "CONTACT E-MAIL", ["jwhitfield@example.com"])


def _d2(pg):
    """A dense ACORD-like page: many empty boxes (spouse, date of birth, FEIN, secondary phone), the loss location over
    STREET / CITY, STATE, ZIP / COUNTRY boxes, no KIND OF LOSS box ticked, a kitchen fire in the description."""
    _heading(pg, (40, 24, 572, 44), "PROPERTY LOSS NOTICE", 13)
    _cell(pg, (40, 44, 220, 64), "DATE (MM/DD/YYYY)", ["11/02/2026"])
    _cell(pg, (220, 44, 400, 64), "CARRIER", ["Old Dominion Fire Insurance"])
    _cell(pg, (400, 44, 572, 64), "NAIC CODE", ["24518"])
    _cell(pg, (40, 64, 220, 84), "AGENCY", ["Tidewater Agency LLC"])
    _cell(pg, (220, 64, 400, 84), "POLICY NUMBER", ["ODF-HO-9902114"])
    _cell(pg, (400, 64, 572, 84), "LINE OF BUSINESS", ["HOMEOWNERS"])
    _cell(pg, (40, 84, 220, 104), "CONTACT NAME", ["Glen Avery"])
    _cell(pg, (40, 104, 220, 124), inline=[("PHONE (A/C, No, Ext):", "(757) 555-0108", 70)])
    _cell(pg, (220, 84, 400, 124), "DATE OF LOSS AND TIME", ["10/31/2026  9:40 PM"])
    _cell(pg, (400, 84, 572, 124), "AGENCY CUSTOMER ID", ["TIDE-4471"])
    _heading(pg, (40, 124, 572, 140), "INSURED")
    _cell(pg, (40, 140, 306, 160), "NAME OF INSURED (First, Middle, Last)", ["Lakshmi Rao"])
    _cell(pg, (306, 140, 572, 160), "NAME OF SPOUSE (if applicable)", [])
    _cell(pg, (40, 160, 306, 194), "INSURED'S MAILING ADDRESS", ["PO Box 6120", "Norfolk, VA 23508"])
    _cell(pg, (306, 160, 572, 194), "SPOUSE'S MAILING ADDRESS (if applicable)", [])
    _cell(pg, (40, 194, 160, 214), "DATE OF BIRTH", [])
    _cell(pg, (160, 194, 306, 214), "FEIN (if applicable)", [])
    _cell(pg, (306, 194, 440, 214), "PRIMARY PHONE #", ["(757) 555-0142"])
    _cell(pg, (440, 194, 572, 214), "SECONDARY PHONE #", [])
    _heading(pg, (40, 214, 572, 230), "CONTACT")
    _cell(pg, (40, 230, 306, 250), "NAME OF CONTACT", ["Lakshmi Rao"])
    _cell(pg, (306, 230, 572, 250), "CONTACT'S PRIMARY PHONE #", ["(757) 555-0142"])
    _heading(pg, (40, 250, 572, 266), "LOSS")
    _cell(pg, (40, 266, 306, 288), "LOCATION OF LOSS", inline=[("STREET:", "4127 Granby St", 34)])
    _cell(pg, (306, 266, 572, 288), "POLICE OR FIRE DEPARTMENT CONTACTED", ["Norfolk Fire-Rescue"])
    _cell(pg, (40, 288, 306, 308), inline=[("CITY, STATE, ZIP:", "Norfolk, VA 23505", 62)])
    _cell(pg, (306, 288, 572, 308), "REPORT NUMBER", ["NFR-26-20931"])
    _cell(pg, (40, 308, 306, 328), inline=[("COUNTRY:", "USA", 40)])
    _cell(pg, (306, 308, 572, 328), "DESCRIBE LOCATION OF LOSS IF NOT AT SPECIFIC STREET ADDRESS", [])
    _cell(pg, (40, 328, 400, 362), "KIND OF LOSS")
    _ticks(pg, 120, 338, ["FIRE", "LIGHTNING", "FLOOD", "THEFT", "HAIL", "WIND"], set(), gap=70)
    _cell(pg, (400, 328, 572, 362), "PROBABLE AMOUNT ENTIRE LOSS", [])
    _cell(pg, (40, 362, 572, 392), "DESCRIPTION OF LOSS & DAMAGE",
          ["Grease fire on the stove spread to the cabinets; smoke through the first floor."])
    _cell(pg, (40, 392, 306, 412), "REPORTED BY", ["Insured"])
    _cell(pg, (306, 392, 572, 412), "REPORTED TO", ["Agency"])


def _d3(pg):
    """HAIL ticked while the description also names wind-driven rain; the loss location in one ADDRESS OF LOSS box
    over three lines; a claim number box and the agency's claim reference."""
    _heading(pg, (40, 30, 572, 52), "LOSS NOTICE", 14)
    _cell(pg, (40, 52, 220, 74), "CLAIM NUMBER", ["SPI-CL-77031"])
    _cell(pg, (220, 52, 400, 74), "AGENCY CLAIM REF.", ["RRA-2026-118"])
    _cell(pg, (400, 52, 572, 74), "POLICY NUMBER", ["SPI-FO-401228"])
    _cell(pg, (40, 74, 306, 96), "INSURANCE COMPANY", ["Sooner Plains Insurance"])
    _cell(pg, (306, 74, 572, 96), "AGENT", ["Red River Agency"])
    _cell(pg, (40, 96, 306, 118), "NAME OF INSURED", ["Two Creeks Farm LLC"])
    _cell(pg, (306, 96, 572, 118), "DATE OF LOSS", ["05/16/2026"])
    _cell(pg, (40, 118, 306, 162), "ADDRESS OF LOSS", ["Barn 2", "18700 County Road 1340", "Chickasha, OK 73018"])
    _cell(pg, (306, 118, 572, 162), "MAILING ADDRESS", ["PO Box 33", "Chickasha, OK 73023"])
    _cell(pg, (40, 162, 572, 192), "KIND OF LOSS")
    _ticks(pg, 120, 172, ["FIRE", "HAIL", "WIND", "WATER", "THEFT", "OTHER"], {"HAIL"}, gap=70)
    _cell(pg, (40, 192, 572, 220), "DESCRIPTION OF LOSS",
          ["Hail punched holes in the barn roof; wind-driven rain then soaked the stored hay."])
    _cell(pg, (40, 220, 306, 242), "CONTACT", ["Della Brooks"])
    _cell(pg, (306, 220, 572, 242), "CONTACT PHONE", ["(405) 555-0191"])


def _d4(pdf):
    """Two pages: the policy, insured and contact on page 1, the LOSS section on page 2 (loss location over two
    stacked boxes beside the insured's location number, no KIND OF LOSS box ticked, a burst pipe described)."""
    pg = pdf.new_page(width=612, height=792)
    _heading(pg, (40, 30, 572, 52), "FIRST REPORT OF PROPERTY LOSS", 14)
    _cell(pg, (40, 52, 306, 74), "COMPANY", ["Granite State Mutual"])
    _cell(pg, (306, 52, 572, 74), "POLICY NUMBER", ["GSM-BP-230087"])
    _cell(pg, (40, 74, 306, 96), "NAME OF INSURED", ["Copper Kettle Bistro Inc"])
    _cell(pg, (306, 74, 572, 96), "DATE REPORTED", ["01/09/2026"])
    _cell(pg, (40, 96, 572, 130), "MAILING ADDRESS", ["120 Elm St, Suite 4", "Manchester, NH 03101"])
    _heading(pg, (40, 130, 572, 146), "CONTACT")
    _cell(pg, (40, 146, 306, 168), "NAME OF CONTACT", ["Owen Mercer"])
    _cell(pg, (306, 146, 572, 168), "CONTACT PHONE", ["(603) 555-0170"])
    _cell(pg, (40, 168, 572, 190), "CONTACT E-MAIL", ["owen@copperkettle.example"])
    pg2 = pdf.new_page(width=612, height=792)
    _heading(pg2, (40, 30, 572, 46), "LOSS")
    _cell(pg2, (40, 46, 306, 68), "DATE OF LOSS", ["01/07/2026"])
    _cell(pg2, (306, 46, 572, 68), "INSURED LOCATION #", ["LOC-03"])
    _cell(pg2, (40, 68, 306, 90), "LOCATION OF LOSS", inline=[("STREET:", "77 Canal St", 34)])
    _cell(pg2, (306, 68, 572, 90), "BUILDING #", ["2"])
    _cell(pg2, (40, 90, 306, 112), inline=[("CITY, STATE, ZIP:", "Manchester, NH 03102", 62)])
    _cell(pg2, (306, 90, 572, 112), "ESTIMATED AMOUNT", ["$18,900"])
    _cell(pg2, (40, 112, 572, 142), "KIND OF LOSS")
    _ticks(pg2, 120, 122, ["FIRE", "WATER", "WIND", "THEFT", "HAIL", "OTHER"], set(), gap=70)
    _cell(pg2, (40, 142, 572, 170), "DESCRIPTION OF LOSS",
          ["Frozen sprinkler pipe burst over the dining room overnight; ceiling and floor flooded."])


SYNTH = {
    "d1_empty_loss_box_theft": (_d1, {
        "truth": {"claim_number": "", "policy_number": "HMI-HO-6650127", "carrier": "Heartland Mutual Insurance",
                  "insured_name": "Jonah Whitfield", "property_address": "", "date_of_loss": "2026-09-22",
                  "loss_type": "theft", "contact_name": "Jonah Whitfield", "contact_email": "jwhitfield@example.com"},
        "decoys": {"property_address": ["815 Locust St, Des Moines, IA 50309"], "carrier": ["Riverside Insurance Brokers"],
                   "contact_email": ["desk@riversideib.com"]}}),
    "d2_dense_acord_split_fire": (_d2, {
        "truth": {"claim_number": "", "policy_number": "ODF-HO-9902114", "carrier": "Old Dominion Fire Insurance",
                  "insured_name": "Lakshmi Rao", "property_address": "4127 Granby St, Norfolk, VA 23505",
                  "date_of_loss": "2026-10-31", "loss_type": "fire", "contact_name": "Lakshmi Rao",
                  "contact_phone": "(757) 555-0142"},
        "decoys": {"property_address": ["PO Box 6120, Norfolk, VA 23508"], "policy_number": ["TIDE-4471", "24518"],
                   "claim_number": ["NFR-26-20931", "ODF-HO-9902114"], "contact_name": ["Glen Avery"],
                   "contact_phone": ["(757) 555-0108"], "carrier": ["Tidewater Agency LLC"]}}),
    "d3_ticked_hail_three_line_address": (_d3, {
        "truth": {"claim_number": "SPI-CL-77031", "policy_number": "SPI-FO-401228", "carrier": "Sooner Plains Insurance",
                  "insured_name": "Two Creeks Farm LLC",
                  "property_address": ["Barn 2, 18700 County Road 1340, Chickasha, OK 73018",
                                       "18700 County Road 1340, Chickasha, OK 73018"],
                  "date_of_loss": "2026-05-16", "loss_type": "hail", "contact_name": "Della Brooks",
                  "contact_phone": "(405) 555-0191"},
        "decoys": {"claim_number": ["RRA-2026-118", "SPI-FO-401228"], "property_address": ["PO Box 33, Chickasha, OK 73023"],
                   "carrier": ["Red River Agency"], "loss_type": ["wind"]}}),
    "d4_loss_section_on_page_two": (_d4, {
        "truth": {"claim_number": "", "policy_number": "GSM-BP-230087", "carrier": "Granite State Mutual",
                  "insured_name": "Copper Kettle Bistro Inc", "property_address": "77 Canal St, Manchester, NH 03102",
                  "date_of_loss": "2026-01-07", "date_reported": "2026-01-09", "loss_type": "water",
                  "reported_amount": "18900.00", "contact_name": "Owen Mercer", "contact_phone": "(603) 555-0170",
                  "contact_email": "owen@copperkettle.example"},
        "decoys": {"property_address": ["120 Elm St, Suite 4, Manchester, NH 03101"], "date_of_loss": ["2026-01-09"],
                   "claim_number": ["LOC-03", "GSM-BP-230087"]}}),
}


def build() -> None:
    import fitz

    CASES_DIR.mkdir(parents=True, exist_ok=True)
    for name, (fn, _) in SYNTH.items():
        pdf = fitz.open()
        if fn is _d4:
            fn(pdf)
        else:
            fn(pdf.new_page(width=612, height=792))
        pdf.save(CASES_DIR / f"{name}.pdf")
        pdf.close()
    print(f"built {len(SYNTH)} cases in {CASES_DIR}")


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": r1.RULES, "bars": BARS, "best_earlier": BEST,
        "fields": r1.FIELDS, "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(r1.BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}")


def _check_code() -> dict:
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = [c for c, h in planned["code"].items() if _sha(r1.BACKEND / c) != h]
    if changed:
        sys.exit(f"code changed since the round-5 plan: {changed}")
    return planned


def run(model: str, arm: str) -> None:
    planned = _check_code()
    r2._run(planned["cases"], model, arm, OUT / f"{r1._tag(model, arm)}.json", "r5")


def _earlier() -> dict[str, dict]:
    """Round name -> its planned cases (rounds 1 to 4)."""
    out = r4._earlier()
    out["r4"] = json.loads(r4.PLAN.read_text(encoding="utf-8"))["cases"]
    return out


def rerun(model: str) -> None:
    """Rounds 1 to 4 again with form-v1.4, form on."""
    _check_code()
    cases = {n: c for rnd in _earlier().values() for n, c in rnd.items()}
    r2._run(cases, model, "on", OUT / f"r1234fix_{r1._tag(model, 'on')}.json", "r1234fix")


def score() -> None:
    sys.stdout.reconfigure(encoding="utf-8")

    def load(p: Path) -> dict | None:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    def tot(r: dict | None, names=None) -> tuple[int, int, int, int]:
        cs = [c for n, c in (r or {}).get("cases", {}).items() if names is None or n in names]
        return (sum(c["right"] for c in cs), sum(c["fields"] for c in cs), sum(c["wrong_box"] for c in cs),
                sum(c.get("rejected_right", 0) for c in cs))

    def fmt(t) -> str:
        return f"right {t[0]}/{t[1]} wrong-box {t[2]} rejected-right {t[3]}"

    earlier = _earlier()
    for model in ("qwen3.5:4b", "qwen3.5:9b"):
        t = r1._tag(model, "x")[:-2]
        print(f"\n{model} — round 5 (fresh)")
        runs = {arm: load(OUT / f"{t}_{arm}.json") for arm in ("off", "on")}
        for name in SYNTH:
            cells = [(runs[a] or {}).get("cases", {}).get(name) for a in ("off", "on")]
            print(f"  {name:36s} " + "  ".join(
                f"{a} {c['right']}/{c['fields']} wb {c['wrong_box']} rr {c['rejected_right']}" if c else f"{a} -"
                for a, c in zip(("off", "on"), cells)))
            for a, c in zip(("off", "on"), cells):
                for row in (c or {}).get("rows", []):
                    if not row["ok"]:
                        print(f"      {a} x {row['field']}: truth={row['truth']!r} pred={row['pred']!r}"
                              + (" WRONG BOX" if row["wrong_box"] else "") + (f" rejected={row['rejected']}" if row["rejected"] else ""))
        for a, r in runs.items():
            print(f"  TOTAL {a}: {fmt(tot(r)) if r else '-'}")
        fix = load(OUT / f"r1234fix_{t}_on.json")
        if fix:
            parts = [f"{rnd} {fmt(tot(fix, set(cases)))} (best earlier {BEST[model][rnd]})" for rnd, cases in earlier.items()]
            print("  rounds 1-4 again, form on, v1.4: " + " | ".join(parts))
            for name, c in fix["cases"].items():
                for row in c.get("rows", []):
                    if not row["ok"]:
                        print(f"      rerun x {name} {row['field']}: truth={row['truth']!r} pred={row['pred']!r}"
                              + (" WRONG BOX" if row["wrong_box"] else "") + (f" rejected={row['rejected']}" if row["rejected"] else ""))
            ln = fix["cases"].get("real_acord_lossnotice", {})
            for row in ln.get("rows", []):
                if row["field"] in ("property_address", "loss_type"):
                    print(f"  LossNotice {row['field']}: pred={row['pred']!r} right={row['ok']} wrong_box={row['wrong_box']}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "plan", "run", "rerun", "score"])
    ap.add_argument("--model")
    ap.add_argument("--arm", choices=["off", "on"])
    a = ap.parse_args(argv)
    {"build": build, "plan": plan, "score": score}.get(a.cmd, lambda: None)()
    if a.cmd == "run":
        run(a.model, a.arm)
    elif a.cmd == "rerun":
        rerun(a.model)


if __name__ == "__main__":
    main()
