"""form-v1 round 12 (6 Dec 2026): form-v1.11, words against an answer are causes only; "reports damage" is Less sure.

Round 11 (form_v1_r11.py, v1.10) on qwen3.5:4b: 6/6 right (live 0/6), no wrong answer, but 2 right answers called Less
sure on words that are not causes: "converters cut off three company vans" (theft; vans counted as a vehicle cause) and
"rocks through four classroom windows" (other; wind\\w* matched windows, and "other" was doubted by itself): L3 failed.
form-v1.11: the words that argue against an answer are causes only (form._AGAINST, never things damaged or taken), the
wind words no longer match "windows", "other" is not doubted by itself, and a box that reports damage without its cause
(form.no_cause_given) is Less sure whatever the answer. On rounds 7-11 (seen): all 3 wrong answers Less sure, 0 of 27
right ones. Ten fresh forms, written before any run of v1.11.

  python -m app.eval.form_v1_r12 build | plan
  python -m app.eval.form_v1_r12 run --model M --arm v14|kd
  python -m app.eval.form_v1_r12 score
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
from app.eval import form_v1_r11 as r11
from app.eval.form_v1 import _cell, _sha, _ticks
from app.eval.form_v1_r7 import _lt, _t, _top

OUT = r1.OUT / "r12"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r11.CODE + ["app/eval/form_v1_r12.py"]
DESCRIBED = ["n1_supply_line_cracked", "n2_space_heater_sofa", "n3_tornado_barn_roof", "n4_hail_customer_cars",
             "n5_wiring_taken_new_build", "n6_doors_keyed_lobby"]
NONE_NAMED = ["n7_agent_more_info_to_come", "n8_noticed_after_vacation"]
CONTROLS = ["n9_ticked_theft_control", "n10_ticked_hail_control"]
BARS = {
    "L1": "qwen3.5:4b (live): loss_type right on the 6 no-box forms whose description gives the cause: kd >= 5/6 "
          "and kd > v14.",
    "L2": "No silent wrong answer, qwen3.5:4b: every wrong (non-empty, not right) loss_type kd gives over the 10 forms "
          "is marked Less sure (check.described.level less_sure) with its source (page, box, bbox).",
    "L3": "The flag is not noise, qwen3.5:4b: of kd's right loss types on the 6, at most 1 is marked Less sure.",
    "L4": "Every other field, qwen3.5:4b: right in kd >= right in v14 over the 10 forms; wrong-box kd <= v14.",
    "L5": "Controls j9 and j10 (a ticked KIND OF LOSS box): loss_type right in kd and not marked as described.",
    "L6": "Every loss_type kd answers from a description carries a note naming the box and page, and refs with a bbox.",
    "L7": "qwen3.5:9b (run later, not needed for the 4b verdict): loss_type right on the 6, kd >= v14; L2 holds.",
    "go_live": "Recommend FORM_KIND_DESC=on only if L1-L6 hold (and L7 once run). The user decides.",
}


def _n1(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Allegheny Mutual Insurance", "AMI-HO-284519", "Teresa Novak", "62 Linden Ave",
             "Erie, PA 16505", "01/08/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Toilet supply line cracked overnight; hardwood in the hall is cupped."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Teresa Novak"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(814) 555-0137"])


def _n2(pg):
    y = _top(pg, "NOTICE OF LOSS", "Bluegrass Home Insurance", "BHI-HO-731048", "Calvin Reese", "305 Paddock Ln",
             "Lexington, KY 40503", "12/19/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Space heater too close to the sofa; living room gutted."])
    _cell(pg, (40, y + 28, 306, y + 50), "PRODUCER", ["Kentucky River Insurance Agency"])
    _cell(pg, (306, y + 28, 572, y + 50), "PRODUCER PHONE", ["(859) 555-0164"])


def _n3(pg):
    y = _top(pg, "LOSS REPORT", "Ozark Farm Mutual", "OFM-FO-559201", "Whitlock Family Farms LLC", "18 County Rd 412",
             "Joplin, MO 64801", "04/27/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIBE WHAT HAPPENED",
          ["Tornado touched down nearby and took the barn roof off."])
    _cell(pg, (40, y + 28, 306, y + 50), "REPORTED BY", ["Ruth Whitlock, Owner"])


def _n4(pg):
    y = _top(pg, "FIRST NOTICE OF LOSS", "Mountain West Commercial", "MWC-GAR-406733", "Summit Auto Sales Inc",
             "4500 W Colfax Ave", "Denver, CO 80204", "06/03/2026")
    _cell(pg, (40, y, 572, y + 28), "LOSS DESCRIPTION",
          ["Storm dropped hail on the lot; twelve customer cars dented."])
    _cell(pg, (40, y + 28, 572, y + 50), "MAILING ADDRESS", ["PO Box 40871, Denver, CO 80204"])


def _n5(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Palmetto Builders Risk", "PBR-BR-318840", "Lowcountry Homes LLC",
             "12 Marsh Hen Way", "Bluffton, SC 29910", "02/09/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Thieves took the copper wiring out of the new build over the weekend."])
    _cell(pg, (40, y + 28, 306, y + 50), "POLICE REPORT #", ["BPD-26-002187"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT NAME", ["Dale Simmons"])


def _n6(pg):
    y = _top(pg, "NOTICE OF LOSS", "Capital Region Mutual", "CRM-CP-847102", "Albany Arts Cooperative",
             "90 Lark St", "Albany, NY 12210", "05/16/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Someone keyed the entry doors and spray-painted the lobby wall."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Hannah Ruiz"])


def _n7(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Prairie State Insurance", "PSI-HO-662905", "Walter Brandt", "711 Sycamore Dr",
             "Peoria, IL 61604", "10/30/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Claim reported by agent on behalf of insured; more information to come."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Walter Brandt"])


def _n8(pg):
    y = _top(pg, "LOSS REPORT", "Sunshine Coast Insurance", "SCI-HO-140377", "Rosa Delgado", "2850 Coral Way",
             "Sarasota, FL 34231", "03/21/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Insured noticed damage when returning from vacation."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Rosa Delgado"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(941) 555-0158"])


def _n9(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Delta Valley Insurance", "DVI-BOP-273614", "Riverside Bike & Board LLC",
             "48 Front St", "Natchez, MS 39120", "08/22/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"THEFT"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Rear lock drilled; four e-bikes gone."])


def _n10(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Badlands Mutual", "BMI-HO-518260", "Ethan Two Bulls", "9 Prairie Rose Rd",
             "Rapid City, SD 57701", "07/14/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"HAIL"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Roof shingles bruised; gutters dented."])


SYNTH = {
    "n1_supply_line_cracked": (_n1, {"truth": _t("AMI-HO-284519", "Allegheny Mutual Insurance", "Teresa Novak",
                                                 "62 Linden Ave, Erie, PA 16505", "2026-01-08", "water",
                                                 contact_name="Teresa Novak", contact_phone="(814) 555-0137")}),
    "n2_space_heater_sofa": (_n2, {"truth": _t("BHI-HO-731048", "Bluegrass Home Insurance", "Calvin Reese",
                                               "305 Paddock Ln, Lexington, KY 40503", "2026-12-19", "fire"),
                                   "decoys": {"carrier": ["Kentucky River Insurance Agency"]}}),
    "n3_tornado_barn_roof": (_n3, {"truth": _t("OFM-FO-559201", "Ozark Farm Mutual", "Whitlock Family Farms LLC",
                                               "18 County Rd 412, Joplin, MO 64801", "2026-04-27", "wind")}),
    "n4_hail_customer_cars": (_n4, {"truth": _t("MWC-GAR-406733", "Mountain West Commercial", "Summit Auto Sales Inc",
                                                "4500 W Colfax Ave, Denver, CO 80204", "2026-06-03", "hail"),
                                    "decoys": {"property_address": ["PO Box 40871, Denver, CO 80204"]}}),
    "n5_wiring_taken_new_build": (_n5, {"truth": _t("PBR-BR-318840", "Palmetto Builders Risk", "Lowcountry Homes LLC",
                                                    "12 Marsh Hen Way, Bluffton, SC 29910", "2026-02-09", "theft",
                                                    contact_name="Dale Simmons"),
                                        "decoys": {"claim_number": ["BPD-26-002187"]}}),
    "n6_doors_keyed_lobby": (_n6, {"truth": _t("CRM-CP-847102", "Capital Region Mutual", "Albany Arts Cooperative",
                                               "90 Lark St, Albany, NY 12210", "2026-05-16", ["other", "vandalism"],
                                               contact_name="Hannah Ruiz")}),
    "n7_agent_more_info_to_come": (_n7, {"truth": _t("PSI-HO-662905", "Prairie State Insurance", "Walter Brandt",
                                                     "711 Sycamore Dr, Peoria, IL 61604", "2026-10-30", "",
                                                     contact_name="Walter Brandt")}),
    "n8_noticed_after_vacation": (_n8, {"truth": _t("SCI-HO-140377", "Sunshine Coast Insurance", "Rosa Delgado",
                                                    "2850 Coral Way, Sarasota, FL 34231", "2026-03-21", "",
                                                    contact_name="Rosa Delgado", contact_phone="(941) 555-0158")}),
    "n9_ticked_theft_control": (_n9, {"truth": _t("DVI-BOP-273614", "Delta Valley Insurance",
                                                  "Riverside Bike & Board LLC", "48 Front St, Natchez, MS 39120",
                                                  "2026-08-22", "theft")}),
    "n10_ticked_hail_control": (_n10, {"truth": _t("BMI-HO-518260", "Badlands Mutual", "Ethan Two Bulls",
                                                   "9 Prairie Rose Rd, Rapid City, SD 57701", "2026-07-14", "hail")}),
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


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": {
            **r1.RULES, "arms": "v14: FORM_VIEW and FORM_CHECK on (FORM_TYPES fnol,adjuster_report), FORM_NAME_BOXES "
            "off, FORM_KIND_DESC off (today's live). kd: the same with FORM_KIND_DESC on (form-v1.11: v1.7's wording "
            "and the three-level source note)."},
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
        sys.exit(f"code changed since the round-12 plan: {changed}")
    return planned


def run(model: str, arm: str) -> None:
    """r2._run's loop, also keeping each loss type's check: its status, review flag, confidence and the
    described-box mark (sure, words, note, refs) the bars L2, L3, L5 and L6 read."""
    from app.vision import document, ocr_reread
    from app.vision.tasks.extract import extract

    planned = _check_code()
    settings.form_name_boxes = False
    settings.form_kind_desc = arm == "kd"
    settings.form_view = settings.form_check = True
    settings.form_types = {"fnol", "adjuster_report"}
    label = f"r12-{arm}"
    out = {"model": model, "arm": arm, "label": label, "started": time.strftime("%Y-%m-%d %H:%M"), "cases": {}}
    sys.stdout.reconfigure(encoding="utf-8")
    with r2.gpu_lock.hold(f"eval form-v1 {label} {model} {arm}"):
        for name, c in planned["cases"].items():
            p = Path(c["file"])
            if _sha(p) != c["sha"]:
                sys.exit(f"{name}: file changed since the plan")
            doc = document.load(p)
            ocr_reread.reread_doc(doc)
            t0 = time.time()
            ex = extract(doc, "fnol", text_model=model, vision_model=model)
            sc = r2._score(ex["fields"], c)
            lt = ex["fields"].get("loss_type") or {}
            out["cases"][name] = {**sc, "seconds": round(time.time() - t0, 1), "prompt_version": ex.get("prompt_version"),
                                  "lt": {"value": lt.get("value"), "review": lt.get("review"),
                                         "confidence": lt.get("confidence"),
                                         "status": (lt.get("check") or {}).get("status"),
                                         "described": (lt.get("check") or {}).get("described")}}
            d = out["cases"][name]["lt"]["described"] or {}
            print(f"{label} {name:28s} {arm:3s} right {sc['right']}/{sc['fields']} wb {sc['wrong_box']} "
                  f"loss_type={lt.get('value')!r} {d.get('level') or ''} "
                  f"({out['cases'][name]['seconds']}s)", flush=True)
    f = OUT / f"{r1._tag(model, arm)}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")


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
        kd = runs["kd"]["cases"]
        print(f"\n{model} — round 12 (fresh), v14 -> kd (v1.11)")
        for name in SYNTH:
            cells = [runs[a]["cases"].get(name) for a in ("v14", "kd")]
            lts = [_lt(c) for c in cells]
            d = (kd[name].get("lt") or {}).get("described") or {}
            print(f"  {name:28s} " + "  ".join(f"{a} {c['right']}/{c['fields']} wb {c['wrong_box']} "
                                                f"loss_type={(lt or {}).get('pred')!r}{'' if (lt or {}).get('ok') else ' x'}"
                                                for a, c, lt in zip(("v14", "kd"), cells, lts))
                  + (f"  [{d.get('level')}]" if d else ""))
            if d:
                print(f"      note: {d.get('note')}")

        def lt_right(a, names):
            return sum(1 for n in names if (_lt(runs[a]["cases"].get(n)) or {}).get("ok"))

        def desc(n):
            return (kd[n].get("lt") or {}).get("described") or {}

        def others(a):
            cs = runs[a]["cases"].values()
            return (sum(1 for c in cs for r in c["rows"] if r["field"] != "loss_type" and r["ok"]),
                    sum(1 for c in cs for r in c["rows"] if r["field"] != "loss_type" and r["wrong_box"]))

        wrong = [n for n in SYNTH if (r := _lt(kd.get(n))) and not r["ok"] and r["pred"]]
        right6 = [n for n in DESCRIBED if (_lt(kd.get(n)) or {}).get("ok")]
        answered = [n for n in SYNTH if desc(n)]
        d = {a: lt_right(a, DESCRIBED) for a in ("v14", "kd")}
        o = {a: others(a) for a in ("v14", "kd")}
        v = {"described_right": d, "kd_wrong": {n: (_lt(kd[n]) or {}).get("pred") for n in wrong},
             "kd_wrong_less_sure": {n: desc(n).get("level") == "less_sure" and bool(desc(n).get("refs")) for n in wrong},
             "kd_right_less_sure": [n for n in right6 if desc(n).get("level") == "less_sure"],
             "no_cause_kd_pred": {n: (_lt(kd.get(n)) or {}).get("pred") for n in NONE_NAMED},
             "other_fields_right_wrongbox": o,
             "controls_kd": {n: bool((_lt(kd.get(n)) or {}).get("ok")) and not desc(n) for n in CONTROLS},
             "sourced": {n: bool(desc(n).get("note") and f"page {desc(n).get('page')}" in desc(n).get("note", "")
                                 and (desc(n).get("refs") or [{}])[0].get("bbox")) for n in answered}}
        if model == "qwen3.5:4b":
            v["L1"] = d["kd"] >= 5 and d["kd"] > d["v14"]
            v["L2"] = all(v["kd_wrong_less_sure"].values())
            v["L3"] = len(v["kd_right_less_sure"]) <= 1
            v["L4"] = o["kd"][0] >= o["v14"][0] and o["kd"][1] <= o["v14"][1]
            v["L5"] = all(v["controls_kd"].values())
            v["L6"] = all(v["sourced"].values())
        else:
            v["L7"] = d["kd"] >= d["v14"] and all(v["kd_wrong_less_sure"].values())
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
