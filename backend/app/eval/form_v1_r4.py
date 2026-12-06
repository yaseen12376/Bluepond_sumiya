"""form-v1 round 4 (5 Dec 2026): a fresh set for form-v1.3, the fixes made after round 3 (app/eval/form_v1_r3.py).

Round 3 turned down one right answer on qwen3.5:9b (b4: the loss location cited by its STREET line, which also holds
"Fayetteville PD" in the POLICE OR FIRE DEPARTMENT CONTACTED box, and the rule word "contact" matched "CONTACTED"), and
qwen3.5:4b left the loss location empty where STREET and CITY, STATE, ZIP sit in two stacked boxes (b4 and the real
LossNotice): the view listed the next box along the row between the two halves. It also left the real LossNotice's
loss type empty: the form rule "own box empty -> \"\"" beat the hint "no box ticked -> the description's kind".
form-v1.3: "contact" is a whole word; a box's untitled continuation boxes follow it in the view; an address cited by
one line is read whole from the field's own boxes on that page; the form rule leaves room for a field's fallback.
These four forms are new and pre-registered before any run; rounds 1 to 3 are run again with v1.3 (seen cases).

  python -m app.eval.form_v1_r4 build | plan
  python -m app.eval.form_v1_r4 run --model M --arm off|on
  python -m app.eval.form_v1_r4 rerun --model M        rounds 1, 2 and 3 again, form on, v1.3
  python -m app.eval.form_v1_r4 score
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.eval import form_v1 as r1
from app.eval import form_v1_r2 as r2
from app.eval import form_v1_r3 as r3
from app.eval.form_v1 import _cell, _heading, _sha, _ticks

OUT = r1.OUT / "r4"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r3.CODE + ["app/eval/form_v1_r4.py"]
BEST = {  # best earlier on-arm, fields right (rounds 1-3, any form-v1 version)
    "qwen3.5:4b": {"r1": 77, "r2": 51, "r3": 35},
    "qwen3.5:9b": {"r1": 78, "r2": 51, "r3": 36},
}
BARS = {
    "T1": "qwen3.5:4b (live): round 4 fields right on >= off; wrong-box on <= off, and 0 for property_address.",
    "T2": "qwen3.5:9b: round 4 fields right on >= off.",
    "T3": "Right answers turned down by the box check: 0 on both models (round 4 and the reruns).",
    "T4": "Rounds 1, 2 and 3 again, form on, v1.3 (seen): right >= their best earlier on-arm, both models "
          "(4b: 77/79, 51/51, 35/37; 9b: 78/79, 51/51, 36/37).",
    "T5": "Short set fnol.pdf + adjuster_report.pdf, form on, v1.3: fields right = the off arm's (11/11, 7/8), both models.",
    "T6": "The real LossNotice.pdf, form on, v1.3: loss location right or not found, never the mailing address, both models.",
    "go_live": "Recommend going live only if T1-T6 hold. The user decides.",
}


def _c1(pg):
    """Two columns, both split: the insured's mailing address (STREET box, then CITY, STATE, ZIP box) on the left, the
    LOCATION OF LOSS (same two boxes) on the right, same city; a POLICE OR FIRE DEPT. CONTACTED box under them."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "CARRIER", ["Cascade Mutual Insurance Co."])
    _cell(pg, (306, 52, 440, 74), "POLICY NUMBER", ["CMI-HO-7720419"])
    _cell(pg, (440, 52, 572, 74), "DATE OF LOSS", ["10/02/2026"])
    _cell(pg, (40, 74, 306, 96), "NAME OF INSURED", ["Priya Natarajan"])
    _cell(pg, (306, 74, 572, 96), "DATE REPORTED", ["10/03/2026"])
    _heading(pg, (40, 96, 572, 112), "ADDRESSES")
    _cell(pg, (40, 112, 306, 134), "INSURED'S MAILING ADDRESS", inline=[("STREET:", "PO Box 2217", 34)])
    _cell(pg, (306, 112, 572, 134), "LOCATION OF LOSS", inline=[("STREET:", "4410 Fremont Ave N", 34)])
    _cell(pg, (40, 134, 306, 156), inline=[("CITY, STATE, ZIP:", "Seattle, WA 98111", 62)])
    _cell(pg, (306, 134, 572, 156), inline=[("CITY, STATE, ZIP:", "Seattle, WA 98103", 62)])
    _cell(pg, (40, 156, 306, 178), "POLICE OR FIRE DEPT. CONTACTED", ["Seattle FD Station 9"])
    _cell(pg, (306, 156, 572, 178), "KIND OF LOSS")
    _ticks(pg, 372, 163, ["FIRE", "WATER", "WIND"], {"WATER"}, gap=58)
    _heading(pg, (40, 178, 572, 194), "CONTACT")
    _cell(pg, (40, 194, 306, 216), "NAME OF CONTACT", ["Arun Natarajan"])
    _cell(pg, (306, 194, 572, 216), "CONTACT PHONE #", ["(206) 555-0187"])
    _cell(pg, (40, 216, 572, 246), "DESCRIPTION OF LOSS", ["Dishwasher supply hose split; water under the kitchen floor."])


def _c2(pg):
    """No KIND OF LOSS box ticked (the description names wind); the mailing address in the same city beside the loss
    location; the agency's phone and a witness's phone beside the contact phone."""
    _heading(pg, (40, 30, 572, 52), "NOTICE OF LOSS", 14)
    _cell(pg, (40, 52, 306, 74), "INSURANCE COMPANY", ["Prairie Shield Insurance"])
    _cell(pg, (306, 52, 572, 74), "AGENCY", ["Big Sky Agency Group"])
    _cell(pg, (40, 74, 306, 96), "POLICY NO.", ["PSI-DW-118204"])
    _cell(pg, (306, 74, 572, 96), "AGENCY PHONE", ["(406) 555-0122"])
    _cell(pg, (40, 96, 306, 118), "INSURED", ["Garrett Olsen"])
    _cell(pg, (306, 96, 572, 118), "CLAIM NO.", [])
    _cell(pg, (40, 118, 306, 152), "MAILING ADDRESS", ["221 Rimrock Rd", "Billings, MT 59102"])
    _cell(pg, (306, 118, 572, 152), "LOSS LOCATION", ["5930 King Ave W", "Billings, MT 59106"])
    _cell(pg, (40, 152, 306, 174), "DATE OF LOSS", ["11/18/2026"])
    _cell(pg, (306, 152, 572, 174), "ESTIMATED LOSS", ["$7,400"])
    _cell(pg, (40, 174, 572, 208), "KIND OF LOSS")
    _ticks(pg, 120, 184, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], set(), gap=60)
    _cell(pg, (40, 208, 572, 236), "DESCRIPTION OF LOSS",
          ["A wind gust tore shingles off the north slope and bent the gutters."])
    _cell(pg, (40, 236, 306, 258), "WITNESS", ["Hank Doyle, (406) 555-0175"])
    _cell(pg, (306, 236, 572, 258), "CONTACT PHONE", ["(406) 555-0139"])


def _c3(pg):
    """The loss location over three stacked boxes (STREET, CITY, STATE / ZIP) beside a REMIT TO box in the same city,
    a FIRE DEPARTMENT CONTACTED box and an incident number; FIRE ticked while the description also says water."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "CARRIER", ["Monadnock Fire & Casualty"])
    _cell(pg, (306, 52, 572, 74), "POLICY NUMBER", ["MFC-CP-300915"])
    _cell(pg, (40, 74, 306, 96), "NAME OF INSURED", ["Keene Valley Woodworks LLC"])
    _cell(pg, (306, 74, 572, 96), "DATE OF LOSS", ["07/27/2026"])
    _heading(pg, (40, 96, 572, 112), "LOSS")
    _cell(pg, (40, 112, 306, 134), "LOCATION OF LOSS", inline=[("STREET:", "18 Mill Pond Rd", 34)])
    _cell(pg, (306, 112, 572, 134), "REMIT TO", ["PO Box 61, Keene, NH 03435"])
    _cell(pg, (40, 134, 306, 156), inline=[("CITY:", "Keene", 30)])
    _cell(pg, (306, 134, 572, 156), "FIRE DEPARTMENT CONTACTED", ["Keene FD"])
    _cell(pg, (40, 156, 306, 178), inline=[("STATE / ZIP:", "NH 03431", 44)])
    _cell(pg, (306, 156, 572, 178), "INCIDENT NO.", ["KFD-26-0412"])
    _cell(pg, (40, 178, 572, 200), "KIND OF LOSS")
    _ticks(pg, 120, 188, ["FIRE", "WATER", "WIND"], {"FIRE"}, gap=60)
    _cell(pg, (40, 200, 572, 228), "DESCRIPTION OF LOSS",
          ["Dust collector fire in the shop; water from the hoses soaked the lumber store."])
    _heading(pg, (40, 228, 572, 244), "CONTACT")
    _cell(pg, (40, 244, 306, 266), "NAME OF CONTACT", ["Will Archer"])
    _cell(pg, (306, 244, 572, 266), "CONTACT'S E-MAIL", ["warcher@kvwoodworks.com"])


def _c4(pg):
    """A claim number beside a prior loss claim number; the producer's e-mail in a box stacked under PRODUCER; an
    ADJUSTER CONTACTED box and the adjuster's phone beside the claim contact's name and e-mail."""
    _heading(pg, (40, 30, 572, 52), "FIRST NOTICE OF LOSS", 14)
    _cell(pg, (40, 52, 220, 74), "POLICY NUMBER", ["GSI-BOP-55102"])
    _cell(pg, (220, 52, 400, 74), "CLAIM NUMBER", ["GS-CLM-884210"])
    _cell(pg, (400, 52, 572, 74), "PRIOR LOSS CLAIM #", ["GS-CLM-702233"])
    _cell(pg, (40, 74, 306, 96), "INSURER", ["Gulf States Indemnity"])
    _cell(pg, (306, 74, 572, 96), "PRODUCER", ["Coastal Risk Advisors"])
    _cell(pg, (40, 96, 306, 118), "NAMED INSURED", ["Bayou Fresh Seafood Co"])
    _cell(pg, (306, 96, 572, 118), inline=[("PRODUCER E-MAIL:", "service@coastalrisk.com", 72)])
    _cell(pg, (40, 118, 306, 152), "MAILING ADDRESS", ["PO Box 3301", "Houma, LA 70361"])
    _cell(pg, (306, 118, 572, 152), "PROPERTY ADDRESS", ["1102 Grand Caillou Rd", "Houma, LA 70363"])
    _cell(pg, (40, 152, 220, 174), "DATE OF LOSS", ["08/29/2026"])
    _cell(pg, (220, 152, 400, 174), "DATE REPORTED", ["08/31/2026"])
    _cell(pg, (400, 152, 572, 174), "TYPE OF LOSS", ["Wind"])
    _heading(pg, (40, 174, 572, 190), "CONTACT")
    _cell(pg, (40, 190, 306, 212), "CONTACT NAME", ["Marie Thibodeaux"])
    _cell(pg, (306, 190, 572, 212), "ADJUSTER CONTACTED", ["Paul Guidry"])
    _cell(pg, (40, 212, 306, 234), "CONTACT E-MAIL", ["marie@bayoufresh.com"])
    _cell(pg, (306, 212, 572, 234), "ADJUSTER PHONE", ["(985) 555-0160"])
    _cell(pg, (40, 234, 306, 256), "CONTACT PHONE", ["(985) 555-0133"])


SYNTH = {
    "c1_both_addresses_split": (_c1, {
        "truth": {"claim_number": "", "policy_number": "CMI-HO-7720419", "carrier": "Cascade Mutual Insurance Co.",
                  "insured_name": "Priya Natarajan", "property_address": "4410 Fremont Ave N, Seattle, WA 98103",
                  "date_of_loss": "2026-10-02", "date_reported": "2026-10-03", "loss_type": "water",
                  "contact_name": "Arun Natarajan", "contact_phone": "(206) 555-0187"},
        "decoys": {"property_address": ["PO Box 2217, Seattle, WA 98111"], "contact_name": ["Seattle FD Station 9"],
                   "date_of_loss": ["2026-10-03"]}}),
    "c2_no_tick_wind_same_city": (_c2, {
        "truth": {"claim_number": "", "policy_number": "PSI-DW-118204", "carrier": "Prairie Shield Insurance",
                  "insured_name": "Garrett Olsen", "property_address": "5930 King Ave W, Billings, MT 59106",
                  "date_of_loss": "2026-11-18", "loss_type": "wind", "reported_amount": "7400.00",
                  "contact_phone": "(406) 555-0139"},
        "decoys": {"property_address": ["221 Rimrock Rd, Billings, MT 59102"], "carrier": ["Big Sky Agency Group"],
                   "contact_phone": ["(406) 555-0122", "(406) 555-0175"], "claim_number": ["PSI-DW-118204"]}}),
    "c3_three_stacked_loss_boxes": (_c3, {
        "truth": {"claim_number": "", "policy_number": "MFC-CP-300915", "carrier": "Monadnock Fire & Casualty",
                  "insured_name": "Keene Valley Woodworks LLC", "property_address": "18 Mill Pond Rd, Keene, NH 03431",
                  "date_of_loss": "2026-07-27", "loss_type": "fire", "contact_name": "Will Archer",
                  "contact_email": "warcher@kvwoodworks.com"},
        "decoys": {"property_address": ["PO Box 61, Keene, NH 03435"], "claim_number": ["KFD-26-0412", "MFC-CP-300915"],
                   "contact_name": ["Keene FD"], "loss_type": ["water"]}}),
    "c4_prior_claim_adjuster_contacted": (_c4, {
        "truth": {"claim_number": "GS-CLM-884210", "policy_number": "GSI-BOP-55102", "carrier": "Gulf States Indemnity",
                  "insured_name": "Bayou Fresh Seafood Co", "property_address": "1102 Grand Caillou Rd, Houma, LA 70363",
                  "date_of_loss": "2026-08-29", "date_reported": "2026-08-31", "loss_type": "wind",
                  "contact_name": "Marie Thibodeaux", "contact_phone": "(985) 555-0133",
                  "contact_email": "marie@bayoufresh.com"},
        "decoys": {"claim_number": ["GS-CLM-702233", "GSI-BOP-55102"], "property_address": ["PO Box 3301, Houma, LA 70361"],
                   "carrier": ["Coastal Risk Advisors"], "contact_name": ["Paul Guidry"],
                   "contact_phone": ["(985) 555-0160"], "contact_email": ["service@coastalrisk.com"]}}),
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
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": r1.RULES, "bars": BARS, "best_earlier": BEST,
        "fields": r1.FIELDS, "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(r1.BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}")


def _check_code() -> dict:
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = [c for c, h in planned["code"].items() if _sha(r1.BACKEND / c) != h]
    if changed:
        sys.exit(f"code changed since the round-4 plan: {changed}")
    return planned


def run(model: str, arm: str) -> None:
    planned = _check_code()
    r2._run(planned["cases"], model, arm, OUT / f"{r1._tag(model, arm)}.json", "r4")


def _earlier() -> dict[str, dict]:
    """Round name -> its planned cases (rounds 1 to 3)."""
    return {"r1": json.loads(r1.PLAN.read_text(encoding="utf-8"))["cases"],
            "r2": json.loads(r2.PLAN.read_text(encoding="utf-8"))["cases"],
            "r3": json.loads(r3.PLAN.read_text(encoding="utf-8"))["cases"]}


def rerun(model: str) -> None:
    """Rounds 1, 2 and 3 again with form-v1.3, form on."""
    _check_code()
    cases = {n: c for rnd in _earlier().values() for n, c in rnd.items()}
    r2._run(cases, model, "on", OUT / f"r123fix_{r1._tag(model, 'on')}.json", "r123fix")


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
        print(f"\n{model} — round 4 (fresh)")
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
        fix = load(OUT / f"r123fix_{t}_on.json")
        if fix:
            parts = []
            for rnd, cases in earlier.items():
                x = tot(fix, set(cases))
                parts.append(f"{rnd} {fmt(x)} (best earlier {BEST[model][rnd]})")
            print("  rounds 1-3 again, form on, v1.3: " + " | ".join(parts))
            ln = fix["cases"].get("real_acord_lossnotice", {})
            row = next((r for r in ln.get("rows", []) if r["field"] == "property_address"), None)
            if row:
                print(f"  LossNotice loss location: pred={row['pred']!r} right={row['ok']} wrong_box={row['wrong_box']}")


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
