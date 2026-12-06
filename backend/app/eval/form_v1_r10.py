"""form-v1 round 10 (6 Dec 2026): form-v1.9, round 8's question plus a "Less sure" flag for the reviewer.

Rounds 7-9 (FORM_KIND_DESC, a loss type asked from the description box on forms with no KIND OF LOSS box) failed on
qwen3.5:4b: v1.7 (round 8) was right on 7/7 but said "other" for a box that gives no cause; v1.8 (round 9) stopped that
but left "burst" and "snow load" empty (4/6). The user (6 Dec, 13:48): "take round 8 and when the model is less
confident inform the reviewer with sources". form-v1.9 asks with v1.7's wording and checks every answer against the
description box's own words (form.cause_words): a word naming the answer's kind -> the note quotes it; none -> "Less
sure", lower confidence. Every such answer is reviewed, with the description box (page, box, lines) as its source.
Ten fresh forms, written after v1.9's word lists and never run before this plan: six with no KIND OF LOSS box whose
description gives the cause, two that give no cause, two controls with a ticked KIND OF LOSS box.

  python -m app.eval.form_v1_r10 build | plan
  python -m app.eval.form_v1_r10 run --model M --arm v14|kd
  python -m app.eval.form_v1_r10 score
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
from app.eval import form_v1_r9 as r9
from app.eval.form_v1 import _cell, _sha, _ticks
from app.eval.form_v1_r7 import _lt, _t, _top

OUT = r1.OUT / "r10"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r9.CODE + ["app/eval/form_v1_r10.py", "app/vision/confidence.py"]
DESCRIBED = ["j1_water_heater_split", "j2_candle_curtains", "j3_microburst_fence", "j4_hail_skylights",
             "j5_burglars_back_door", "j6_van_storefront"]
NONE_NAMED = ["j7_rear_deck_no_cause", "j8_extent_not_known"]
CONTROLS = ["j9_ticked_hail_control", "j10_ticked_fire_control"]
BARS = {
    "L1": "qwen3.5:4b (live): loss_type right on the 6 no-box forms whose description gives the cause: kd >= 5/6 "
          "and kd > v14.",
    "L2": "No silent wrong answer, qwen3.5:4b: every wrong (non-empty, not right) loss_type kd gives over the 10 forms "
          "is marked Less sure (check.described.sure false) with its source (page, box, bbox); none is marked sure.",
    "L3": "The flag is not noise, qwen3.5:4b: of kd's right loss types on the 6, at most 1 is marked Less sure.",
    "L4": "Every other field, qwen3.5:4b: right in kd >= right in v14 over the 10 forms; wrong-box kd <= v14.",
    "L5": "Controls j9 and j10 (a ticked KIND OF LOSS box): loss_type right in kd and not marked as described.",
    "L6": "Every loss_type kd answers from a description carries a note naming the box and page, and refs with a bbox.",
    "L7": "qwen3.5:9b (run later, not needed for the 4b verdict): loss_type right on the 6, kd >= v14; L2 holds.",
    "go_live": "Recommend FORM_KIND_DESC=on only if L1-L6 hold (and L7 once run). The user decides.",
}


def _j1(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Lakeshore Mutual Insurance", "LMI-HO-610284", "Priya Raman", "3901 Elm Terrace",
             "Madison, WI 53711", "12/02/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Water heater in the basement split open; carpet and lower drywall soaked."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Priya Raman"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(608) 555-0141"])


def _j2(pg):
    y = _top(pg, "NOTICE OF LOSS", "Granite State Insurance", "GSI-HO-224870", "Owen Gallagher", "15 Birch Meadow Rd",
             "Concord, NH 03301", "10/18/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["A candle left unattended caught the den curtains; walls and ceiling blackened."])
    _cell(pg, (40, y + 28, 306, y + 50), "PRODUCER", ["Merrimack Insurance Agency"])
    _cell(pg, (306, y + 28, 572, y + 50), "PRODUCER PHONE", ["(603) 555-0188"])


def _j3(pg):
    y = _top(pg, "LOSS REPORT", "Plains Commercial Insurance", "PCI-BOP-735102", "Red River Feed & Supply LLC",
             "2200 Industrial Pkwy", "Fargo, ND 58102", "06/14/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIBE WHAT HAPPENED",
          ["A microburst flattened the back fence and lifted shingles off the warehouse."])
    _cell(pg, (40, y + 28, 306, y + 50), "REPORTED BY", ["Carl Jensen, Owner"])


def _j4(pg):
    y = _top(pg, "FIRST NOTICE OF LOSS", "Front Range Insurance", "FRI-HO-559013", "Alicia Moreno", "740 Aspen Ct",
             "Fort Collins, CO 80521", "07/08/2026")
    _cell(pg, (40, y, 572, y + 28), "LOSS DESCRIPTION",
          ["Golf-ball sized hail cracked two skylights and dented the gutters."])
    _cell(pg, (40, y + 28, 572, y + 50), "MAILING ADDRESS", ["PO Box 2216, Fort Collins, CO 80522"])


def _j5(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Bayou State Insurance", "BSI-HO-418562", "Nathan Broussard", "88 Magnolia St",
             "Lafayette, LA 70501", "04/25/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Someone forced the back door and left with two televisions and a laptop."])
    _cell(pg, (40, y + 28, 306, y + 50), "POLICE REPORT #", ["LPD-26-04471"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT NAME", ["Nathan Broussard"])


def _j6(pg):
    y = _top(pg, "NOTICE OF LOSS", "Keystone Commercial Mutual", "KCM-CP-902317", "Lehigh Corner Pharmacy Inc",
             "501 Hamilton St", "Allentown, PA 18101", "09/09/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["A delivery van backed into the storefront and bent the door frame."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Marisa Klein"])


def _j7(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Cascade Home Insurance", "CHI-HO-671430", "Yuki Tanaka", "2307 Fir Crest Ln",
             "Bellevue, WA 98004", "11/27/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Insured called to report damage to the rear deck; adjuster to schedule a visit."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Yuki Tanaka"])


def _j8(pg):
    y = _top(pg, "LOSS REPORT", "Sun Belt Property Insurance", "SBP-DP-384219", "Harold Pierce", "16 Palmetto Way",
             "Tampa, FL 33606", "08/03/2026")
    _cell(pg, (40, y, 572, y + 28), "DESCRIPTION OF LOSS",
          ["Reported by the property manager. Extent of the damage not known at this time."])
    _cell(pg, (40, y + 28, 306, y + 50), "CONTACT NAME", ["Harold Pierce"])
    _cell(pg, (306, y + 28, 572, y + 50), "CONTACT PHONE", ["(813) 555-0126"])


def _j9(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Big Sky Mutual", "BSM-HO-127745", "Laura Whitfield", "45 Ridgeview Dr",
             "Billings, MT 59102", "06/21/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"HAIL"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Dented roof vents and split vinyl siding, west side."])


def _j10(pg):
    y = _top(pg, "PROPERTY LOSS NOTICE", "Lone Star Commercial", "LSC-BOP-560981", "Pecos Auto Glass LLC",
             "902 E 2nd St", "Odessa, TX 79761", "02/12/2026")
    _cell(pg, (40, y, 572, y + 34), "KIND OF LOSS")
    _ticks(pg, 60, y + 14, ["FIRE", "HAIL", "WATER", "WIND", "THEFT", "OTHER"], {"FIRE"}, gap=60)
    _cell(pg, (40, y + 34, 572, y + 62), "DESCRIPTION OF LOSS", ["Electrical short in the back office."])


SYNTH = {
    "j1_water_heater_split": (_j1, {"truth": _t("LMI-HO-610284", "Lakeshore Mutual Insurance", "Priya Raman",
                                                "3901 Elm Terrace, Madison, WI 53711", "2026-12-02", "water",
                                                contact_name="Priya Raman", contact_phone="(608) 555-0141")}),
    "j2_candle_curtains": (_j2, {"truth": _t("GSI-HO-224870", "Granite State Insurance", "Owen Gallagher",
                                             "15 Birch Meadow Rd, Concord, NH 03301", "2026-10-18", "fire"),
                                 "decoys": {"carrier": ["Merrimack Insurance Agency"]}}),
    "j3_microburst_fence": (_j3, {"truth": _t("PCI-BOP-735102", "Plains Commercial Insurance",
                                              "Red River Feed & Supply LLC", "2200 Industrial Pkwy, Fargo, ND 58102",
                                              "2026-06-14", "wind")}),
    "j4_hail_skylights": (_j4, {"truth": _t("FRI-HO-559013", "Front Range Insurance", "Alicia Moreno",
                                            "740 Aspen Ct, Fort Collins, CO 80521", "2026-07-08", "hail"),
                                "decoys": {"property_address": ["PO Box 2216, Fort Collins, CO 80522"]}}),
    "j5_burglars_back_door": (_j5, {"truth": _t("BSI-HO-418562", "Bayou State Insurance", "Nathan Broussard",
                                                "88 Magnolia St, Lafayette, LA 70501", "2026-04-25", "theft",
                                                contact_name="Nathan Broussard"),
                                    "decoys": {"claim_number": ["LPD-26-04471"]}}),
    "j6_van_storefront": (_j6, {"truth": _t("KCM-CP-902317", "Keystone Commercial Mutual", "Lehigh Corner Pharmacy Inc",
                                            "501 Hamilton St, Allentown, PA 18101", "2026-09-09",
                                            ["other", "vehicle", "impact", "collision"], contact_name="Marisa Klein")}),
    "j7_rear_deck_no_cause": (_j7, {"truth": _t("CHI-HO-671430", "Cascade Home Insurance", "Yuki Tanaka",
                                                "2307 Fir Crest Ln, Bellevue, WA 98004", "2026-11-27", "",
                                                contact_name="Yuki Tanaka")}),
    "j8_extent_not_known": (_j8, {"truth": _t("SBP-DP-384219", "Sun Belt Property Insurance", "Harold Pierce",
                                              "16 Palmetto Way, Tampa, FL 33606", "2026-08-03", "",
                                              contact_name="Harold Pierce", contact_phone="(813) 555-0126")}),
    "j9_ticked_hail_control": (_j9, {"truth": _t("BSM-HO-127745", "Big Sky Mutual", "Laura Whitfield",
                                                 "45 Ridgeview Dr, Billings, MT 59102", "2026-06-21", "hail")}),
    "j10_ticked_fire_control": (_j10, {"truth": _t("LSC-BOP-560981", "Lone Star Commercial", "Pecos Auto Glass LLC",
                                                   "902 E 2nd St, Odessa, TX 79761", "2026-02-12", "fire")}),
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
            "off, FORM_KIND_DESC off (today's live). kd: the same with FORM_KIND_DESC on (form-v1.9: v1.7's wording "
            "and the Less sure flag)."},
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
        sys.exit(f"code changed since the round-10 plan: {changed}")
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
    label = f"r10-{arm}"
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
                  f"loss_type={lt.get('value')!r} {'sure' if d.get('sure') else 'LESS SURE' if d else ''} "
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
        print(f"\n{model} — round 10 (fresh), v14 -> kd (v1.9)")
        for name in SYNTH:
            cells = [runs[a]["cases"].get(name) for a in ("v14", "kd")]
            lts = [_lt(c) for c in cells]
            d = (kd[name].get("lt") or {}).get("described") or {}
            print(f"  {name:28s} " + "  ".join(f"{a} {c['right']}/{c['fields']} wb {c['wrong_box']} "
                                                f"loss_type={(lt or {}).get('pred')!r}{'' if (lt or {}).get('ok') else ' x'}"
                                                for a, c, lt in zip(("v14", "kd"), cells, lts))
                  + (f"  [{'sure' if d.get('sure') else 'LESS SURE'}]" if d else ""))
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
             "kd_wrong_less_sure": {n: desc(n).get("sure") is False and bool(desc(n).get("refs")) for n in wrong},
             "kd_right_less_sure": [n for n in right6 if desc(n).get("sure") is False],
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
