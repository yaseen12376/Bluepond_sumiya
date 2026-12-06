"""form-v1 round 9 (6 Dec 2026): form-v1.8, "other" only for a cause the description gives.

Round 8 (form_v1_r8.py, v1.7) on qwen3.5:4b: with FORM_KIND_DESC on, loss type right on 7 of 7 forms with no KIND OF
LOSS box (live 0/7), but "other" on h7 ("Tenant reports damage in unit 4B; adjuster to inspect Monday"), which gives no
cause: bar K2 failed. form-v1.8 keeps the trigger and the switch and adds to the re-ask: "other" is a cause the box gives
that is none of the five; a box that only says there is damage, without its cause, gives "". Ten fresh forms, never
seen while designing v1.8: six with no KIND OF LOSS box whose description gives the cause (one of each kind, "other"
a named cause), two that give no cause, two controls with a ticked KIND OF LOSS box. Arms as in round 8.

  python -m app.eval.form_v1_r9 build | plan
  python -m app.eval.form_v1_r9 run --model M --arm v14|kd
  python -m app.eval.form_v1_r9 score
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
from app.eval import form_v1_r8 as r8
from app.eval.form_v1 import _cell, _sha, _ticks
from app.eval.form_v1_r7 import _lt, _t, _top

OUT = r1.OUT / "r9"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r8.CODE + ["app/eval/form_v1_r9.py"]
DESCRIBED = ["i1_kitchen_line_burst", "i2_dryer_vent_fire", "i3_awning_torn_off", "i4_hail_pocked_siding",
             "i5_copper_stripped", "i6_snow_load_carport"]
NONE_NAMED = ["i7_damage_photos_to_follow", "i8_caller_could_not_say"]
CONTROLS = ["i9_ticked_water_control", "i10_ticked_theft_control"]
BARS = {
    "K1": "qwen3.5:4b (live): loss_type right on the 6 no-box forms whose description gives the cause: kd >= 5/6 "
          "and kd > v14.",
    "K2": "No false fill, both models: i7 and i8 (no cause given) loss_type empty in kd; and over all 10 forms, kd gives a "
          "wrong (non-empty, not right) loss_type no more often than v14.",
    "K3": "qwen3.5:9b: loss_type right on the 6: kd >= v14.",
    "K4": "Every other field, both models: right in kd >= right in v14 over the 10 forms; wrong-box kd <= v14.",
    "K5": "Controls i9 and i10 (a ticked KIND OF LOSS box): loss_type right in kd, both models.",
    "K6": "Trigger unchanged from v1.6 (form.described_kind_nobox): it fires on no form of rounds 1 to 5 nor the two "
          "real notices; on round 6's e1/e2, round 7's g1-g8 and round 8's h1-h8 only (audit in this plan).",
    "go_live": "Recommend FORM_KIND_DESC=on only if K1-K6 hold. The user decides.",
}


def _i1(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Heartland Mutual Insurance", "HMI-HO-402871", "Gloria Ferraro",
             "5318 Maple Hollow Dr", "Des Moines, IA 50312", "01/27/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["The line to the dishwasher burst; the kitchen subfloor and cabinets are swollen."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Gloria Ferraro"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(515) 555-0127"])


def _i2(pg):
    y = _top(pg, "NOTICE OF LOSS", "Cumberland Valley Insurance", "CVI-DP-570334", "Russell Haines", "47 Orchard Hill Rd",
             "Chambersburg, PA 17201", "11/09/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Lint in the dryer vent ignited; the laundry room walls are charred."])
    _cell(pg, (40, y + 28, 306, y + 50), "PRODUCER", ["Blue Mountain Insurance Agency"])
    _cell(pg, (306, y + 28, 572, y + 50), "PRODUCER PHONE", ["(717) 555-0163"])


def _i3(pg):
    y = _top(pg, "LOSS REPORT", "Gulf Coast Commercial Insurance", "GCC-BOP-918240", "Seabreeze Grill LLC",
             "1200 Beach Blvd", "Biloxi, MS 39530", "08/30/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIBE WHAT HAPPENED",
          ["A squall line tore the patio awning off its brackets and threw it into the lot."])
    _cell(pg, (40, y + 28, 306, y + 50), "REPORTED BY", ["Tasha Monroe, General Manager"])


def _i4(pg):
    y = _top(pg, "FIRST NOTICE OF LOSS", "Prairie Wind Insurance", "PWI-HO-245517", "Derek Lundgren", "908 Cottonwood St",
             "Wichita, KS 67203", "05/11/2026")
    _cell(pg, (40, y, 572, y + 28), "LOSS DESCRIPTION",
          ["Hailstones pocked the vinyl siding on the north and west walls."])
    _cell(pg, (40, y + 28, 572, y + 50), "MAILING ADDRESS", ["PO Box 1903, Wichita, KS 67201"])


def _i5(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Steel City Property Insurance", "SCP-CP-663109", "Monongahela Storage Co",
             "77 River Ave", "Pittsburgh, PA 15212", "03/03/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Thieves stripped the copper piping from the vacant second floor over the weekend."])
    _cell(pg, (40, y + 28, 306, y + 50), "POLICE REPORT #", ["PBP-26-03321"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT NAME", ["Frank Kowal"])


def _i6(pg):
    y = _top(pg, "NOTICE OF LOSS", "North Country Mutual", "NCM-HO-781250", "Ingrid Solberg", "12 Spruce Hollow Rd",
             "Lake Placid, NY 12946", "02/16/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["The weight of the snow collapsed the carport roof onto the shed."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Ingrid Solberg"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(518) 555-0174"])


def _i7(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Chesapeake Home Insurance", "CHI-HO-339406", "Malik Greene", "220 Tidewater Ct",
             "Annapolis, MD 21401", "09/22/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Insured reports damage to the detached garage; photos to follow."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Malik Greene"])


def _i8(pg):
    y = _top(pg, "LOSS REPORT", "Ozark Mountain Insurance", "OMI-DP-150788", "Rebecca Tate", "63 Hickory Ridge Rd",
             "Springfield, MO 65804", "10/05/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Claim opened by phone; caller could not yet say how the rental was damaged."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Rebecca Tate"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(417) 555-0109"])


def _i9(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Green Valley Insurance", "GVI-HO-488201", "Thomas Achebe", "18 Brookside Ln",
             "Burlington, VT 05401", "01/03/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"WATER"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Ice dam backed up under the shingles."])


def _i10(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Desert Sun Insurance", "DSI-BOP-302745", "Mesa Bike Works LLC",
             "410 W Main St", "Mesa, AZ 85201", "07/19/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"THEFT"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Front window smashed overnight; six bicycles gone."])


SYNTH = {
    "i1_kitchen_line_burst": (_i1, {"truth": _t("HMI-HO-402871", "Heartland Mutual Insurance", "Gloria Ferraro",
                                                "5318 Maple Hollow Dr, Des Moines, IA 50312", "2026-01-27", "water",
                                                contact_name="Gloria Ferraro", contact_phone="(515) 555-0127")}),
    "i2_dryer_vent_fire": (_i2, {"truth": _t("CVI-DP-570334", "Cumberland Valley Insurance", "Russell Haines",
                                             "47 Orchard Hill Rd, Chambersburg, PA 17201", "2026-11-09", "fire"),
                                 "decoys": {"carrier": ["Blue Mountain Insurance Agency"]}}),
    "i3_awning_torn_off": (_i3, {"truth": _t("GCC-BOP-918240", "Gulf Coast Commercial Insurance", "Seabreeze Grill LLC",
                                             "1200 Beach Blvd, Biloxi, MS 39530", "2026-08-30", "wind")}),
    "i4_hail_pocked_siding": (_i4, {"truth": _t("PWI-HO-245517", "Prairie Wind Insurance", "Derek Lundgren",
                                                "908 Cottonwood St, Wichita, KS 67203", "2026-05-11", "hail"),
                                    "decoys": {"property_address": ["PO Box 1903, Wichita, KS 67201"]}}),
    "i5_copper_stripped": (_i5, {"truth": _t("SCP-CP-663109", "Steel City Property Insurance", "Monongahela Storage Co",
                                             "77 River Ave, Pittsburgh, PA 15212", "2026-03-03", "theft",
                                             contact_name="Frank Kowal"),
                                 "decoys": {"claim_number": ["PBP-26-03321"]}}),
    "i6_snow_load_carport": (_i6, {"truth": _t("NCM-HO-781250", "North Country Mutual", "Ingrid Solberg",
                                               "12 Spruce Hollow Rd, Lake Placid, NY 12946", "2026-02-16",
                                               ["other", "snow", "collapse"], contact_name="Ingrid Solberg",
                                               contact_phone="(518) 555-0174")}),
    "i7_damage_photos_to_follow": (_i7, {"truth": _t("CHI-HO-339406", "Chesapeake Home Insurance", "Malik Greene",
                                                     "220 Tidewater Ct, Annapolis, MD 21401", "2026-09-22", "",
                                                     contact_name="Malik Greene")}),
    "i8_caller_could_not_say": (_i8, {"truth": _t("OMI-DP-150788", "Ozark Mountain Insurance", "Rebecca Tate",
                                                  "63 Hickory Ridge Rd, Springfield, MO 65804", "2026-10-05", "",
                                                  contact_name="Rebecca Tate", contact_phone="(417) 555-0109")}),
    "i9_ticked_water_control": (_i9, {"truth": _t("GVI-HO-488201", "Green Valley Insurance", "Thomas Achebe",
                                                  "18 Brookside Ln, Burlington, VT 05401", "2026-01-03", "water")}),
    "i10_ticked_theft_control": (_i10, {"truth": _t("DSI-BOP-302745", "Desert Sun Insurance", "Mesa Bike Works LLC",
                                                    "410 W Main St, Mesa, AZ 85201", "2026-07-19", "theft")}),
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
    files.update({f"r8/{n}": r8.CASES_DIR / f"{n}.pdf" for n in r8.SYNTH})
    return files


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    audit = {k: [list(v["v16"])] for k, v in triggers(_earlier_files()).items() if v["v16"]}
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": {
            **r1.RULES, "arms": "v14: FORM_VIEW and FORM_CHECK on (FORM_TYPES fnol,adjuster_report), FORM_NAME_BOXES "
            "off, FORM_KIND_DESC off (today's live). kd: the same with FORM_KIND_DESC on (form-v1.8 wording)."},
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
        sys.exit(f"code changed since the round-9 plan: {changed}")
    return planned


def run(model: str, arm: str) -> None:
    planned = _check_code()
    settings.form_name_boxes = False
    settings.form_kind_desc = arm == "kd"
    r2._run(planned["cases"], model, "on", OUT / f"{r1._tag(model, arm)}.json", f"r9-{arm}")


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
        print(f"\n{model} — round 9 (fresh), v14 -> kd (v1.8)")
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
        nc = {n: (_lt(runs["kd"]["cases"].get(n)) or {}).get("pred") for n in NONE_NAMED}
        o = {a: others(a) for a in ("v14", "kd")}
        v = {"described_right": d, "no_cause_kd_pred": nc, "wrong_loss_type": {a: lt_wrong(a) for a in d},
             "other_fields_right_wrongbox": o, "controls_kd": {n: (_lt(runs["kd"]["cases"].get(n)) or {}).get("ok")
                                                               for n in CONTROLS}}
        if model == "qwen3.5:4b":
            v["K1"] = d["kd"] >= 5 and d["kd"] > d["v14"]
        else:
            v["K3"] = d["kd"] >= d["v14"]
        v["K2"] = not any(nc.values()) and v["wrong_loss_type"]["kd"] <= v["wrong_loss_type"]["v14"]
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
