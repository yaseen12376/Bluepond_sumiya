"""form-v1 round 8 (6 Dec 2026): form-v1.7, the no-box loss-type re-ask worded as "describes ... the closest kind".

Round 7 (form_v1_r7.py) failed its bars on qwen3.5:4b: with FORM_KIND_DESC on, loss type was right on 4 of 7 forms with
no KIND OF LOSS box (live 2/7, bar 6/7) and one answer was wrong (vandalism -> "theft"). The re-ask asked for the kind
of loss the description box "names": descriptions that only describe the damage ("flooded the hallway carpet", "soaked
the stock room") got "", and vandalism had no slot but "other". form-v1.7 keeps the same trigger
(form.described_kind_nobox) and switch, and words the re-ask as: the closest kind the box describes, with what each
kind covers. Ten fresh forms, never seen while designing v1.7: seven with no KIND OF LOSS box whose description
describes the damage (mostly without naming its kind), one whose description names no cause, two controls with a
ticked KIND OF LOSS box. Arms: v14 = today's live (FORM_KIND_DESC off); kd = FORM_KIND_DESC on (v1.7 wording).

  python -m app.eval.form_v1_r8 build | plan
  python -m app.eval.form_v1_r8 run --model M --arm v14|kd
  python -m app.eval.form_v1_r8 score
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
from app.eval import form_v1_r7 as r7
from app.eval.form_v1 import _cell, _sha, _ticks
from app.eval.form_v1_r7 import _lt, _t, _top

OUT = r1.OUT / "r8"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r7.CODE + ["app/eval/form_v1_r8.py"]
DESCRIBED = ["h1_sump_flooded_basement", "h2_scorched_kitchen", "h3_gusts_lifted_shingles", "h4_ice_pellets_gutters",
             "h5_padlock_cut_tools", "h6_truck_loading_dock", "h8_drip_ceiling_stains"]
NONE_NAMED = ["h7_no_cause_given"]
CONTROLS = ["h9_ticked_fire_control", "h10_ticked_wind_control"]
BARS = {
    "K1": "qwen3.5:4b (live): loss_type right on the 7 no-box forms whose description describes the loss: kd >= 6/7 "
          "and kd > v14.",
    "K2": "No false fill, both models: h7 (no cause given) loss_type empty in kd; and over all 10 forms, kd gives a "
          "wrong (non-empty, not right) loss_type no more often than v14.",
    "K3": "qwen3.5:9b: loss_type right on the 7: kd >= v14.",
    "K4": "Every other field, both models: right in kd >= right in v14 over the 10 forms; wrong-box kd <= v14.",
    "K5": "Controls h9 and h10 (a ticked KIND OF LOSS box): loss_type right in kd, both models.",
    "K6": "Trigger unchanged from v1.6 (form.described_kind_nobox): it fires on no form of rounds 1 to 5 nor the two "
          "real notices; on round 6's e1/e2 and round 7's g1-g8 only (audit in this plan).",
    "go_live": "Recommend FORM_KIND_DESC=on only if K1-K6 hold. The user decides.",
}


def _h1(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Cardinal Point Insurance", "CPI-HO-551902", "Janelle Whitaker",
             "4127 Briar Creek Ln", "Columbus, OH 43221", "07/08/2026")
    _cell(pg, (40, y, 572, y + 34), "DESCRIPTION OF LOSS",
          ["Sump pump failed during the storm and the finished basement", "flooded to about six inches."])
    _cell(pg, (40, y + 34, 306, y + 56), "CONTACT NAME", ["Janelle Whitaker"])
    _cell(pg, (306, y + 34, 572, y + 56), "CONTACT PHONE", ["(614) 555-0186"])


def _h2(pg):
    y = _top(pg, "NOTICE OF LOSS", "Sierra Foothill Mutual", "SFM-DP-724460", "Owen Delacroix", "93 Quarry Rd",
             "Grass Valley, CA 95945", "03/30/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIBE THE DAMAGE",
          ["Pan left on the burner; cabinets scorched and the kitchen ceiling blackened."])
    _cell(pg, (40, y + 28, 306, y + 50), "AGENT", ["Gold Country Insurance Services"])
    _cell(pg, (306, y + 28, 572, y + 50), "AGENT PHONE", ["(530) 555-0141"])


def _h3(pg):
    y = _top(pg, "FIRST NOTICE OF LOSS", "Panhandle Property Insurance", "PPI-HO-310578", "Lorena Baptiste",
             "2210 Bayou Bend Dr", "Pensacola, FL 32503", "10/12/2026")
    _cell(pg, (40, y, 572, y + 28), "LOSS DESCRIPTION",
          ["Gusts peeled back the ridge cap and lifted shingles along the west eave."])
    _cell(pg, (40, y + 28, 572, y + 50), "MAILING ADDRESS", ["PO Box 4410, Pensacola, FL 32507"])


def _h4(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Front Range Casualty", "FRC-BOP-662093", "Peak View Veterinary PC",
             "15 Arapahoe Ave", "Boulder, CO 80302", "06/21/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Golf-ball-sized ice pellets dented the gutters and cracked the lobby skylight."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT", ["Dr. Amelia Ruiz"])


def _h5(pg):
    y = _top(pg, "LOSS REPORT", "Lone Star Commercial Insurance", "LSC-CP-447812", "Brazos Builders LLC",
             "880 Industrial Blvd, Unit 12", "Waco, TX 76705", "12/01/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Someone cut the padlock on the storage unit overnight and removed the power tools."])
    _cell(pg, (40, y + 28, 306, y + 50), "POLICE REPORT NO.", ["WPD-26-40917"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT NAME", ["Hector Salinas"])


def _h6(pg):
    y = _top(pg, "NOTICE OF PROPERTY CLAIM", "Keystone Freight Property Mutual", "KFP-CP-205566",
             "Allentown Cold Storage Inc", "2400 Lehigh St", "Allentown, PA 18103", "09/03/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["A delivery truck backed into the loading dock door and buckled the frame."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Dana Mueller"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(610) 555-0152"])


def _h7(pg):
    y = _top(pg, "NOTICE OF LOSS", "Magnolia State Insurance", "MSI-DP-118853", "Calvin Ashford", "16 Pecan Grove Rd",
             "Hattiesburg, MS 39402", "08/27/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS", ["Tenant reports damage in unit 4B; adjuster to inspect Monday."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Calvin Ashford"])


def _h8(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Willamette Valley Insurance", "WVI-HO-873301", "Priya Raman", "741 SE Alder St",
             "Portland, OR 97214", "02/04/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Slow drip from the upstairs toilet supply left brown stains on the dining room ceiling."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Priya Raman"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT E-MAIL", ["priya.raman@example.com"])


def _h9(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Tri-County Mutual", "TCM-BOP-390017", "Riverside Auto Glass LLC",
             "52 Canal St", "Lockport, NY 14094", "04/14/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"FIRE"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS",
          ["Electrical short in the panel; smoke throughout the shop."])


def _h10(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Big Sky Home Insurance", "BSH-HO-604928", "Wes Holloway", "310 Ponderosa Dr",
             "Missoula, MT 59803", "11/19/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"WIND"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["A tree came down on the garage roof."])


SYNTH = {
    "h1_sump_flooded_basement": (_h1, {"truth": _t("CPI-HO-551902", "Cardinal Point Insurance", "Janelle Whitaker",
                                                   "4127 Briar Creek Ln, Columbus, OH 43221", "2026-07-08", "water",
                                                   contact_name="Janelle Whitaker", contact_phone="(614) 555-0186")}),
    "h2_scorched_kitchen": (_h2, {"truth": _t("SFM-DP-724460", "Sierra Foothill Mutual", "Owen Delacroix",
                                              "93 Quarry Rd, Grass Valley, CA 95945", "2026-03-30", "fire"),
                                  "decoys": {"carrier": ["Gold Country Insurance Services"]}}),
    "h3_gusts_lifted_shingles": (_h3, {"truth": _t("PPI-HO-310578", "Panhandle Property Insurance", "Lorena Baptiste",
                                                   "2210 Bayou Bend Dr, Pensacola, FL 32503", "2026-10-12", "wind"),
                                       "decoys": {"property_address": ["PO Box 4410, Pensacola, FL 32507"]}}),
    "h4_ice_pellets_gutters": (_h4, {"truth": _t("FRC-BOP-662093", "Front Range Casualty", "Peak View Veterinary PC",
                                                 "15 Arapahoe Ave, Boulder, CO 80302", "2026-06-21", "hail",
                                                 contact_name="Dr. Amelia Ruiz")}),
    "h5_padlock_cut_tools": (_h5, {"truth": _t("LSC-CP-447812", "Lone Star Commercial Insurance", "Brazos Builders LLC",
                                               "880 Industrial Blvd, Unit 12, Waco, TX 76705", "2026-12-01", "theft",
                                               contact_name="Hector Salinas"),
                                   "decoys": {"claim_number": ["WPD-26-40917"]}}),
    "h6_truck_loading_dock": (_h6, {"truth": _t("KFP-CP-205566", "Keystone Freight Property Mutual",
                                                "Allentown Cold Storage Inc", "2400 Lehigh St, Allentown, PA 18103",
                                                "2026-09-03", ["other", "vehicle", "collision", "impact"],
                                                contact_name="Dana Mueller", contact_phone="(610) 555-0152")}),
    "h7_no_cause_given": (_h7, {"truth": _t("MSI-DP-118853", "Magnolia State Insurance", "Calvin Ashford",
                                            "16 Pecan Grove Rd, Hattiesburg, MS 39402", "2026-08-27", "",
                                            contact_name="Calvin Ashford")}),
    "h8_drip_ceiling_stains": (_h8, {"truth": _t("WVI-HO-873301", "Willamette Valley Insurance", "Priya Raman",
                                                 "741 SE Alder St, Portland, OR 97214", "2026-02-04", "water",
                                                 contact_name="Priya Raman", contact_email="priya.raman@example.com")}),
    "h9_ticked_fire_control": (_h9, {"truth": _t("TCM-BOP-390017", "Tri-County Mutual", "Riverside Auto Glass LLC",
                                                 "52 Canal St, Lockport, NY 14094", "2026-04-14", "fire")}),
    "h10_ticked_wind_control": (_h10, {"truth": _t("BSH-HO-604928", "Big Sky Home Insurance", "Wes Holloway",
                                                   "310 Ponderosa Dr, Missoula, MT 59803", "2026-11-19", "wind")}),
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


def triggers(files: dict[str, Path] | None = None) -> dict[str, dict]:
    from app.vision import document
    from app.vision import form as formmod

    out = {}
    for name, p in (files or {n: CASES_DIR / f"{n}.pdf" for n in SYNTH}).items():
        doc = document.load(p)
        pages = [pg.number for pg in doc.pages][:6]
        out[name] = {"v14": formmod.described_kind(doc, pages), "v16": formmod.described_kind_nobox(doc, pages)}
    return out


def _earlier_files() -> dict[str, Path]:
    from app.eval import form_v1_r6 as r6

    files = {f"{rnd}/{n}": Path(c["file"]) for rnd, cs in r6._earlier().items() for n, c in cs.items()}
    files.update({f"r6/{n}": Path(c["file"]) for n, c in r6._cases_now().items()})
    files.update({f"r7/{n}": r7.CASES_DIR / f"{n}.pdf" for n in r7.SYNTH})
    return files


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    audit = {k: [list(v["v16"])] for k, v in triggers(_earlier_files()).items() if v["v16"]}
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": {
            **r1.RULES, "arms": "v14: FORM_VIEW and FORM_CHECK on (FORM_TYPES fnol,adjuster_report), FORM_NAME_BOXES "
            "off, FORM_KIND_DESC off (today's live). kd: the same with FORM_KIND_DESC on (form-v1.7 wording)."},
        "bars": BARS, "fields": r1.FIELDS, "groups": {"described": DESCRIBED, "none_named": NONE_NAMED,
                                                       "controls": CONTROLS},
        "triggers": {n: {k: list(v) if v else None for k, v in t.items()} for n, t in triggers().items()},
        "trigger_audit_earlier": audit,
        "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(r1.BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}; trigger fires on earlier: {sorted(audit)}")


def _check_code() -> dict:
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = [c for c, h in planned["code"].items() if _sha(r1.BACKEND / c) != h]
    if changed:
        sys.exit(f"code changed since the round-8 plan: {changed}")
    return planned


def run(model: str, arm: str) -> None:
    planned = _check_code()
    settings.form_name_boxes = False
    settings.form_kind_desc = arm == "kd"
    r2._run(planned["cases"], model, "on", OUT / f"{r1._tag(model, arm)}.json", f"r8-{arm}")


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
        print(f"\n{model} — round 8 (fresh), v14 -> kd (v1.7)")
        for name in SYNTH:
            cells = [runs[a]["cases"].get(name) for a in ("v14", "kd")]
            lts = [_lt(c) for c in cells]
            print(f"  {name:28s} " + "  ".join(f"{a} {c['right']}/{c['fields']} wb {c['wrong_box']} "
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
        h7 = _lt(runs["kd"]["cases"].get(NONE_NAMED[0]))
        o = {a: others(a) for a in ("v14", "kd")}
        v = {"described_right": d, "h7_kd_pred": (h7 or {}).get("pred"), "wrong_loss_type": {a: lt_wrong(a) for a in d},
             "other_fields_right_wrongbox": o, "controls_kd": {n: (_lt(runs["kd"]["cases"].get(n)) or {}).get("ok")
                                                               for n in CONTROLS}}
        if model == "qwen3.5:4b":
            v["K1"] = d["kd"] >= 6 and d["kd"] > d["v14"]
        else:
            v["K3"] = d["kd"] >= d["v14"]
        v["K2"] = not (h7 or {}).get("pred") and v["wrong_loss_type"]["kd"] <= v["wrong_loss_type"]["v14"]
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
