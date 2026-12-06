"""form-v1 round 7 (6 Dec 2026): form-v1.6, the loss type from the description when a form has no KIND OF LOSS box.

Round 6 found the gap: on a loss notice with no KIND / TYPE OF LOSS box at all (e1 "high wind", e2 "water stains"),
qwen3.5:4b with the form view on left loss_type empty. The form rule "own box empty -> ''" won, and the v1.4 re-ask
(form.described_kind) only fires where a KIND OF LOSS choice group exists with nothing ticked. form-v1.6
(FORM_KIND_DESC, form.described_kind_nobox) asks an empty loss type once more on such a form, naming the description
box. Ten fresh forms, never seen while designing: eight with no KIND OF LOSS box (seven whose description names a kind,
one that names none), two controls with a KIND OF LOSS box (one ticked, one not). Arms: v14 = today's live (form view
and box check on, FORM_KIND_DESC off); kd = the same with FORM_KIND_DESC on.

  python -m app.eval.form_v1_r7 build | plan
  python -m app.eval.form_v1_r7 run --model M --arm v14|kd
  python -m app.eval.form_v1_r7 score
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app.config import settings
from app.eval import form_v1 as r1
from app.eval import form_v1_r2 as r2
from app.eval import form_v1_r6 as r6
from app.eval.form_v1 import _cell, _heading, _sha, _ticks

OUT = r1.OUT / "r7"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r6.CODE + ["app/eval/form_v1_r7.py"]
DESCRIBED = ["g1_hail_no_box", "g2_fire_no_box", "g3_water_describe_label", "g4_theft_no_box", "g5_wind_loss_description",
             "g7_negation_water", "g8_vandalism_other"]
NONE_NAMED = ["g6_description_names_no_kind"]
CONTROLS = ["g9_ticked_box_control", "g10_unticked_box_control"]
BARS = {
    "K1": "qwen3.5:4b (live): loss_type right on the 7 no-box forms whose description names a kind: kd >= 6/7 and kd > v14.",
    "K2": "No false fill, both models: g6 (description names no kind) loss_type empty in kd; and over all 10 forms, kd "
          "gives a wrong (non-empty, not right) loss_type no more often than v14.",
    "K3": "qwen3.5:9b: loss_type right on the 7: kd >= v14.",
    "K4": "Every other field, both models: right in kd >= right in v14 over the 10 forms; wrong-box kd <= v14.",
    "K5": "Controls g9 (KIND OF LOSS ticked) and g10 (KIND OF LOSS box, none ticked): loss_type right in kd, both models.",
    "K6": "Trigger audit (CPU, done before this plan): form.described_kind_nobox fires on no form of rounds 1 to 5 nor the "
          "two real notices, only on round 6's e1 and e2 (the forms the gap was found on), so earlier results cannot change.",
    "go_live": "Recommend FORM_KIND_DESC=on only if K1-K6 hold. The user decides.",
}


def _top(pg, title, insurer, policy, insured, street, city, date, y=52):
    """The common top of a notice: title, insurer, policy, insured, loss location (two lines), date of loss."""
    _heading(pg, (40, 30, 572, y), title, 14)
    _cell(pg, (40, y, 306, y + 22), "INSURANCE COMPANY", [insurer])
    _cell(pg, (306, y, 572, y + 22), "POLICY NUMBER", [policy])
    _cell(pg, (40, y + 22, 306, y + 44), "NAME OF INSURED", [insured])
    _cell(pg, (306, y + 22, 572, y + 44), "DATE OF LOSS", [date])
    _cell(pg, (40, y + 44, 572, y + 78), "LOCATION OF LOSS", [street, city])
    return y + 78


def _g1(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Prairie State Mutual", "PSM-HO-448120", "Gwen Sorensen", "1408 Elm Ridge Ct",
             "Lincoln, NE 68512", "04/22/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS", ["Hail dented the metal roof panels and cracked two skylights."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Gwen Sorensen"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(402) 555-0148"])


def _g2(pg):
    y = _top(pg, "NOTICE OF PROPERTY CLAIM", "Harborline Insurance Co.", "HIC-DP-201937", "Marcus Bell", "77 Wharf St",
             "Portland, ME 04101", "01/09/2026")
    _cell(pg, (40, y, 306, y + 22), "AGENCY", ["Casco Bay Insurance Agency"])
    _cell(pg, (306, y, 572, y + 22), "AGENCY PHONE", ["(207) 555-0110"])
    _cell(pg, (40, y + 22, 572, y + 54), "DESCRIPTION OF LOSS",
          ["Grease fire on the stove spread to the kitchen cabinets;", "smoke damage throughout the first floor."])


def _g3(pg):
    y = _top(pg, "LOSS REPORT", "Copper Canyon Insurance", "CCI-CP-730055", "Saguaro Dental Group PLLC",
             "2950 E Camelback Rd, Ste 110", "Phoenix, AZ 85016", "08/14/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIBE WHAT HAPPENED",
          ["Supply line under the break-room sink burst and flooded the hallway carpet."])
    _cell(pg, (40, y + 28, 306, y + 50), "REPORTED BY", ["Nadia Flores, Office Manager"])
    _cell(pg, (306, y + 28, 572, y + 50), "PHONE", ["(602) 555-0133"])


def _g4(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Granite Peak Insurance", "GPI-BOP-115560", "Northgate Print & Copy LLC",
             "410 N 4th Ave", "Bozeman, MT 59715", "11/02/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Overnight break-in through the rear door; two laptops and a cash box were taken."])
    _cell(pg, (40, y + 28, 306, y + 50), "POLICE REPORT #", ["BPD-26-11873"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT", ["Owen Pratt"])


def _g5(pg):
    y = _top(pg, "FIRST NOTICE OF LOSS", "Tidewater Casualty", "TWC-HO-662014", "Beatrice Okafor", "19 Marsh Hen Ln",
             "Beaufort, SC 29902", "09/28/2026")
    _cell(pg, (40, y, 572, y + 28), "LOSS DESCRIPTION", ["Straight-line winds tore shingles off the north slope of the roof."])
    _cell(pg, (40, y + 28, 572, y + 50), "MAILING ADDRESS", ["PO Box 1182, Beaufort, SC 29901"])


def _g6(pg):
    y = _top(pg, "NOTICE OF LOSS", "Bluegrass Home Insurance", "BHI-HO-907341", "Travis Whitfield", "802 Paddock Way",
             "Lexington, KY 40509", "06/03/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Insured called to report damage at the property; details to follow after the inspection."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Travis Whitfield"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(859) 555-0172"])


def _g7(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Great Lakes Commercial Mutual", "GLC-CP-554208", "Lakeside Outfitters Inc",
             "3100 Harbor Dr", "Duluth, MN 55802", "02/11/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Not a fire: the sprinkler system discharged and soaked the stock room."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Erik Lindqvist"])


def _g8(pg):
    y = _top(pg, "LOSS NOTICE", "Riverbend Insurance Company", "RIC-BOP-388716", "Cafe Solana LLC", "55 Front St",
             "Hartford, CT 06103", "10/17/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Vandals spray-painted the storefront and smashed the display case."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Lucia Romero"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(860) 555-0119"])


def _g9(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "High Plains Mutual", "HPM-HO-120884", "Renee Castillo", "614 Mesa Vista Dr",
             "Amarillo, TX 79106", "05/19/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"HAIL"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Hail broke a skylight; rain came in through it."])


def _g10(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Green Mountain Insurance", "GMI-HO-339027", "Simon Achterberg",
             "28 Sugarbush Rd", "Stowe, VT 05672", "01/21/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], set(), gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS",
          ["Frozen pipe split in the attic; water came through the bedroom ceiling."])


def _t(policy, carrier, insured, address, date, loss_type, **more):
    return {"claim_number": "", "policy_number": policy, "carrier": carrier, "insured_name": insured,
            "property_address": address, "date_of_loss": date, "loss_type": loss_type, **more}


SYNTH = {
    "g1_hail_no_box": (_g1, {"truth": _t("PSM-HO-448120", "Prairie State Mutual", "Gwen Sorensen",
                                         "1408 Elm Ridge Ct, Lincoln, NE 68512", "2026-04-22", "hail",
                                         contact_name="Gwen Sorensen", contact_phone="(402) 555-0148")}),
    "g2_fire_no_box": (_g2, {"truth": _t("HIC-DP-201937", "Harborline Insurance Co.", "Marcus Bell",
                                         "77 Wharf St, Portland, ME 04101", "2026-01-09", "fire"),
                             "decoys": {"carrier": ["Casco Bay Insurance Agency"]}}),
    "g3_water_describe_label": (_g3, {"truth": _t("CCI-CP-730055", "Copper Canyon Insurance", "Saguaro Dental Group PLLC",
                                                  "2950 E Camelback Rd, Ste 110, Phoenix, AZ 85016", "2026-08-14",
                                                  "water")}),
    "g4_theft_no_box": (_g4, {"truth": _t("GPI-BOP-115560", "Granite Peak Insurance", "Northgate Print & Copy LLC",
                                          "410 N 4th Ave, Bozeman, MT 59715", "2026-11-02", "theft",
                                          contact_name="Owen Pratt"),
                              "decoys": {"claim_number": ["BPD-26-11873"]}}),
    "g5_wind_loss_description": (_g5, {"truth": _t("TWC-HO-662014", "Tidewater Casualty", "Beatrice Okafor",
                                                   "19 Marsh Hen Ln, Beaufort, SC 29902", "2026-09-28", "wind"),
                                       "decoys": {"property_address": ["PO Box 1182, Beaufort, SC 29901"]}}),
    "g6_description_names_no_kind": (_g6, {"truth": _t("BHI-HO-907341", "Bluegrass Home Insurance", "Travis Whitfield",
                                                       "802 Paddock Way, Lexington, KY 40509", "2026-06-03", "",
                                                       contact_name="Travis Whitfield", contact_phone="(859) 555-0172")}),
    "g7_negation_water": (_g7, {"truth": _t("GLC-CP-554208", "Great Lakes Commercial Mutual", "Lakeside Outfitters Inc",
                                            "3100 Harbor Dr, Duluth, MN 55802", "2026-02-11", "water",
                                            contact_name="Erik Lindqvist")}),
    "g8_vandalism_other": (_g8, {"truth": _t("RIC-BOP-388716", "Riverbend Insurance Company", "Cafe Solana LLC",
                                             "55 Front St, Hartford, CT 06103", "2026-10-17", ["other", "vandal"],
                                             contact_name="Lucia Romero", contact_phone="(860) 555-0119")}),
    "g9_ticked_box_control": (_g9, {"truth": _t("HPM-HO-120884", "High Plains Mutual", "Renee Castillo",
                                                "614 Mesa Vista Dr, Amarillo, TX 79106", "2026-05-19", "hail")}),
    "g10_unticked_box_control": (_g10, {"truth": _t("GMI-HO-339027", "Green Mountain Insurance", "Simon Achterberg",
                                                    "28 Sugarbush Rd, Stowe, VT 05672", "2026-01-21", "water")}),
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


def triggers() -> dict[str, dict]:
    """Per case: which loss-type re-ask trigger its form gives (CPU): v1.4 (an unticked KIND OF LOSS box) or v1.6 (no
    KIND OF LOSS box at all)."""
    from app.vision import document
    from app.vision import form as formmod

    out = {}
    for name in SYNTH:
        doc = document.load(CASES_DIR / f"{name}.pdf")
        pages = [p.number for p in doc.pages][:6]
        out[name] = {"v14": formmod.described_kind(doc, pages), "v16": formmod.described_kind_nobox(doc, pages)}
    return out


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": {
            **r1.RULES, "arms": "v14: FORM_VIEW and FORM_CHECK on (FORM_TYPES fnol,adjuster_report), FORM_NAME_BOXES "
            "off, FORM_KIND_DESC off (today's live). kd: the same with FORM_KIND_DESC on. Same model, refine on."},
        "design_note": "Found on CPU while building, before this plan and before any model read a round-7 form: g7's "
                       "description has a colon (\"Not a fire: the sprinkler ...\"), which the form reader takes as an "
                       "inline label, so described_kind_nobox looks at the box label as well as the nearest label.",
        "bars": BARS, "fields": r1.FIELDS, "groups": {"described": DESCRIBED, "none_named": NONE_NAMED,
                                                       "controls": CONTROLS},
        "triggers": {n: {k: list(v) if v else None for k, v in t.items()} for n, t in triggers().items()},
        "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(r1.BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}")


def _check_code() -> dict:
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = [c for c, h in planned["code"].items() if _sha(r1.BACKEND / c) != h]
    if changed:
        sys.exit(f"code changed since the round-7 plan: {changed}")
    return planned


def run(model: str, arm: str) -> None:
    planned = _check_code()
    settings.form_name_boxes = False
    settings.form_kind_desc = arm == "kd"
    r2._run(planned["cases"], model, "on", OUT / f"{r1._tag(model, arm)}.json", f"r7-{arm}")


def _lt(case: dict | None) -> dict | None:
    return next((r for r in (case or {}).get("rows", []) if r["field"] == "loss_type"), None)


def score() -> None:
    sys.stdout.reconfigure(encoding="utf-8")

    def load(p: Path) -> dict | None:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None

    verdict = {}
    for model in ("qwen3.5:4b", "qwen3.5:9b"):
        runs = {a: load(OUT / f"{r1._tag(model, a)}.json") for a in ("v14", "kd")}
        if not all(runs.values()):
            print(f"\n{model}: " + ", ".join(f"{a} {'done' if r else 'not run'}" for a, r in runs.items()))
            continue
        print(f"\n{model} — round 7 (fresh), v14 -> kd")
        for name in SYNTH:
            cells = [runs[a]["cases"].get(name) for a in ("v14", "kd")]
            lts = [_lt(c) for c in cells]
            print(f"  {name:32s} " + "  ".join(f"{a} {c['right']}/{c['fields']} wb {c['wrong_box']} "
                                                f"loss_type={(lt or {}).get('pred')!r}{'' if (lt or {}).get('ok') else ' x'}"
                                                for a, c, lt in zip(("v14", "kd"), cells, lts)))
            for a, c in zip(("v14", "kd"), cells):
                for row in c.get("rows", []):
                    if not row["ok"] and row["field"] != "loss_type":
                        print(f"      {a} x {row['field']}: truth={row['truth']!r} pred={row['pred']!r}"
                              + (" WRONG BOX" if row["wrong_box"] else ""))

        def lt_right(a, names):
            return sum(1 for n in names if (_lt(runs[a]["cases"].get(n)) or {}).get("ok"))

        def lt_wrong(a):
            return sum(1 for n in SYNTH if (r := _lt(runs[a]["cases"].get(n))) and not r["ok"] and r["pred"])

        def others(a):
            cs = runs[a]["cases"].values()
            return (sum(1 for c in cs for r in c["rows"] if r["field"] != "loss_type" and r["ok"]),
                    sum(1 for c in cs for r in c["rows"] if r["field"] != "loss_type" and r["wrong_box"]))

        d = {a: lt_right(a, DESCRIBED) for a in ("v14", "kd")}
        g6 = _lt(runs["kd"]["cases"].get(NONE_NAMED[0]))
        o = {a: others(a) for a in ("v14", "kd")}
        v = {"described_right": d, "g6_kd_pred": (g6 or {}).get("pred"), "wrong_loss_type": {a: lt_wrong(a) for a in d},
             "other_fields_right_wrongbox": o, "controls_kd": {n: (_lt(runs["kd"]["cases"].get(n)) or {}).get("ok")
                                                               for n in CONTROLS}}
        if model == "qwen3.5:4b":
            v["K1"] = d["kd"] >= 6 and d["kd"] > d["v14"]
        else:
            v["K3"] = d["kd"] >= d["v14"]
        v["K2"] = not (g6 or {}).get("pred") and v["wrong_loss_type"]["kd"] <= v["wrong_loss_type"]["v14"]
        v["K4"] = o["kd"][0] >= o["v14"][0] and o["kd"][1] <= o["v14"][1]
        v["K5"] = all(v["controls_kd"].values())
        verdict[model] = v
        print("  " + json.dumps(v))
    (OUT / "score.json").write_text(json.dumps(verdict, indent=1), encoding="utf-8")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["build", "plan", "run", "score", "triggers"])
    ap.add_argument("--model")
    ap.add_argument("--arm", choices=["v14", "kd"])
    a = ap.parse_args(argv)
    if a.cmd == "run":
        run(a.model, a.arm)
    elif a.cmd == "triggers":
        print(json.dumps(triggers(), indent=1, default=str))
    else:
        {"build": build, "plan": plan, "score": score}[a.cmd]()


if __name__ == "__main__":
    main()
