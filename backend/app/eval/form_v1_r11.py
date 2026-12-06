"""form-v1 round 11 (6 Dec 2026): form-v1.10, "Less sure" only where the description box argues against the answer.

Round 10 (form_v1_r10.py, v1.9) on qwen3.5:4b: loss type right on 6/6 forms with no KIND OF LOSS box (live 1/6); the one
wrong answer ("other" for a box giving no cause) was marked Less sure with its box (L2 held); but 3 right answers were
marked Less sure too, their causes worded outside the word lists ("caught the den curtains", "a microburst", "forced the
back door and left with"): L3 failed. form-v1.10 keeps the question and the source note and changes only when Less sure
is said: "other" with no word for any other cause, or a word naming a different kind; an answer no word names either way
is "read" (reviewed with its box, no doubt claimed). On rounds 7-10 (seen) that marks all 3 wrong answers and none of 22
right ones. Ten fresh forms, written before any run of v1.10.

  python -m app.eval.form_v1_r11 build | plan
  python -m app.eval.form_v1_r11 run --model M --arm v14|kd
  python -m app.eval.form_v1_r11 score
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
from app.eval import form_v1_r10 as r10
from app.eval.form_v1 import _cell, _sha, _ticks
from app.eval.form_v1_r7 import _lt, _t, _top

OUT = r1.OUT / "r11"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r10.CODE + ["app/eval/form_v1_r11.py"]
DESCRIBED = ["k1_washer_hose_let_go", "k2_grease_fire_range", "k3_derecho_flagpole", "k4_quarter_hail_screens",
             "k5_converters_cut_off", "k6_rocks_through_windows"]
NONE_NAMED = ["k7_voicemail_details_pending", "k8_move_out_cause_under_review"]
CONTROLS = ["k9_ticked_wind_control", "k10_ticked_water_control"]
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


def _k1(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Hudson Valley Mutual", "HVM-HO-330187", "Diane Okafor", "14 Orchard Ter",
             "Poughkeepsie, NY 12601", "11/14/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Upstairs tenant's washing machine hose let go; the ceiling below came down."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Diane Okafor"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(845) 555-0172"])


def _k2(pg):
    y = _top(pg, "NOTICE OF LOSS", "Tidewater Insurance Group", "TIG-HO-802256", "Marcus Bell", "9 Harbor View Ct",
             "Norfolk, VA 23505", "03/29/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Kitchen grease fire; cabinets and range hood destroyed."])
    _cell(pg, (40, y + 28, 306, y + 50), "PRODUCER", ["Elizabeth River Insurance Agency"])
    _cell(pg, (306, y + 28, 572, y + 50), "PRODUCER PHONE", ["(757) 555-0119"])


def _k3(pg):
    y = _top(pg, "LOSS REPORT", "Heartland Commercial Insurance", "HCI-BOP-447120", "Prairie Hardware Co",
             "310 Main St", "Ames, IA 50010", "08/10/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIBE WHAT HAPPENED",
          ["Derecho winds snapped the flagpole and ripped siding from the east wall."])
    _cell(pg, (40, y + 28, 306, y + 50), "REPORTED BY", ["Janet Vos, Manager"])


def _k4(pg):
    y = _top(pg, "FIRST NOTICE OF LOSS", "High Plains Insurance", "HPI-HO-910374", "Victor Salazar", "1207 Mesa Verde Dr",
             "Amarillo, TX 79106", "05/02/2026")
    _cell(pg, (40, y, 572, y + 28), "LOSS DESCRIPTION",
          ["Hail the size of quarters shredded the window screens and dented the AC unit."])
    _cell(pg, (40, y + 28, 572, y + 50), "MAILING ADDRESS", ["PO Box 5521, Amarillo, TX 79105"])


def _k5(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Great Lakes Commercial", "GLC-CA-275509", "Northside Plumbing LLC",
             "4410 N Lincoln Ave", "Chicago, IL 60625", "01/19/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Catalytic converters cut off three company vans in the lot overnight."])
    _cell(pg, (40, y + 28, 306, y + 50), "POLICE REPORT #", ["CPD-26-011947"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT NAME", ["Luis Ortega"])


def _k6(pg):
    y = _top(pg, "NOTICE OF LOSS", "Pioneer School Insurance Trust", "PSI-CP-618802", "Cedar Hollow Academy",
             "75 School House Rd", "Boise, ID 83702", "10/12/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Teenagers threw rocks through four classroom windows over the weekend."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Paula Greer"])


def _k7(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Evergreen Home Insurance", "EHI-HO-509931", "Samuel Ito", "88 Lakeview Rd",
             "Coeur d'Alene, ID 83814", "12/01/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Policyholder left a voicemail about damage at the cabin; details pending."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Samuel Ito"])


def _k8(pg):
    y = _top(pg, "LOSS REPORT", "Mid-South Property Insurance", "MSP-DP-226840", "Bernice Walker", "540 Cotton Row",
             "Memphis, TN 38103", "07/30/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Damage found at the move-out inspection; cause under review."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Bernice Walker"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(901) 555-0153"])


def _k9(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Coastal Carolina Mutual", "CCM-HO-391066", "Grace Holloway", "21 Dune Ridge Ln",
             "Wilmington, NC 28403", "09/17/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"WIND"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Porch screen frames bent; shutters missing."])


def _k10(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Silver State Insurance", "SSI-BOP-704218", "Reno Print & Copy LLC",
             "260 S Virginia St", "Reno, NV 89501", "02/24/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"WATER"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Roof drain clogged; ceiling tiles in the print room fell."])


SYNTH = {
    "k1_washer_hose_let_go": (_k1, {"truth": _t("HVM-HO-330187", "Hudson Valley Mutual", "Diane Okafor",
                                                "14 Orchard Ter, Poughkeepsie, NY 12601", "2026-11-14", "water",
                                                contact_name="Diane Okafor", contact_phone="(845) 555-0172")}),
    "k2_grease_fire_range": (_k2, {"truth": _t("TIG-HO-802256", "Tidewater Insurance Group", "Marcus Bell",
                                               "9 Harbor View Ct, Norfolk, VA 23505", "2026-03-29", "fire"),
                                   "decoys": {"carrier": ["Elizabeth River Insurance Agency"]}}),
    "k3_derecho_flagpole": (_k3, {"truth": _t("HCI-BOP-447120", "Heartland Commercial Insurance", "Prairie Hardware Co",
                                              "310 Main St, Ames, IA 50010", "2026-08-10", "wind")}),
    "k4_quarter_hail_screens": (_k4, {"truth": _t("HPI-HO-910374", "High Plains Insurance", "Victor Salazar",
                                                  "1207 Mesa Verde Dr, Amarillo, TX 79106", "2026-05-02", "hail"),
                                      "decoys": {"property_address": ["PO Box 5521, Amarillo, TX 79105"]}}),
    "k5_converters_cut_off": (_k5, {"truth": _t("GLC-CA-275509", "Great Lakes Commercial", "Northside Plumbing LLC",
                                                "4410 N Lincoln Ave, Chicago, IL 60625", "2026-01-19", "theft",
                                                contact_name="Luis Ortega"),
                                    "decoys": {"claim_number": ["CPD-26-011947"]}}),
    "k6_rocks_through_windows": (_k6, {"truth": _t("PSI-CP-618802", "Pioneer School Insurance Trust",
                                                   "Cedar Hollow Academy", "75 School House Rd, Boise, ID 83702",
                                                   "2026-10-12", ["other", "vandalism"], contact_name="Paula Greer")}),
    "k7_voicemail_details_pending": (_k7, {"truth": _t("EHI-HO-509931", "Evergreen Home Insurance", "Samuel Ito",
                                                       "88 Lakeview Rd, Coeur d'Alene, ID 83814", "2026-12-01", "",
                                                       contact_name="Samuel Ito")}),
    "k8_move_out_cause_under_review": (_k8, {"truth": _t("MSP-DP-226840", "Mid-South Property Insurance",
                                                         "Bernice Walker", "540 Cotton Row, Memphis, TN 38103",
                                                         "2026-07-30", "", contact_name="Bernice Walker",
                                                         contact_phone="(901) 555-0153")}),
    "k9_ticked_wind_control": (_k9, {"truth": _t("CCM-HO-391066", "Coastal Carolina Mutual", "Grace Holloway",
                                                 "21 Dune Ridge Ln, Wilmington, NC 28403", "2026-09-17", "wind")}),
    "k10_ticked_water_control": (_k10, {"truth": _t("SSI-BOP-704218", "Silver State Insurance", "Reno Print & Copy LLC",
                                                    "260 S Virginia St, Reno, NV 89501", "2026-02-24", "water")}),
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
            "off, FORM_KIND_DESC off (today's live). kd: the same with FORM_KIND_DESC on (form-v1.10: v1.7's wording "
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
        sys.exit(f"code changed since the round-11 plan: {changed}")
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
    label = f"r11-{arm}"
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
        print(f"\n{model} — round 11 (fresh), v14 -> kd (v1.10)")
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
