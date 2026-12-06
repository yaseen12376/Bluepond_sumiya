"""form-v1 round 6 (5 Dec 2026): form-v1.5, the re-ask names the field's own box (FORM_NAME_BOXES).

Round 5's rerun of round 3 on qwen3.5:9b left b1's contact phone empty: its first read gave the agency's phone, the box
check turned it down, and the re-ask (told only "not the «AGENCY» box") did not find the contact's own phone. It did not
happen again in two later tries (9b runs partly on the CPU here, so its answers wobble), so this round measures the
re-ask itself. The replay hands each case a wrong first answer (a decoy printed in another field's box), lets the box
check turn it down, and runs the re-ask: arm A as in form-v1.4, arm B with the field's own box(es) named
("the «CONTACT PHONE #» box"). Then, as before, four new forms off / on (v1.5) and rounds 1 to 5 again with v1.5.

  python -m app.eval.form_v1_r6 build | plan
  python -m app.eval.form_v1_r6 replay --model M --arm A|B [--set all|contact_fresh]
  python -m app.eval.form_v1_r6 run --model M --arm off|on
  python -m app.eval.form_v1_r6 rerun --model M        rounds 1 to 5 again, form on, v1.5
  python -m app.eval.form_v1_r6 score
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

from app.config import settings
from app.eval import form_v1 as r1
from app.eval import form_v1_r2 as r2
from app.eval import form_v1_r5 as r5
from app.eval.form_v1 import _cell, _heading, _sha, _ticks

OUT = r1.OUT / "r6"
CASES_DIR = OUT / "cases"
PLAN = OUT / "prereg.json"
CODE = r5.CODE + ["app/eval/form_v1_r6.py", "app/config.py"]
BEST = {  # best earlier on-arm, fields right (rounds 1-5, any form-v1 version)
    "qwen3.5:4b": {"r1": 79, "r2": 51, "r3": 37, "r4": 39, "r5": 39},
    "qwen3.5:9b": {"r1": 79, "r2": 51, "r3": 37, "r4": 39, "r5": 39},
}
REPLAY_FIELDS = {"property_address", "policy_number", "carrier", "contact_name", "contact_phone", "contact_email",
                 "claim_number", "insured_name"}
BARS = {
    "V1": "Replay (a wrong first answer the box check turned down, then the re-ask): with the own box named (B), the "
          "re-ask ends right at least as often as without (A), on both models; and B ends with a wrong value no more "
          "often than A.",
    "V2": "qwen3.5:4b (live): round 6 fields right on (v1.5) >= off; wrong-box on <= off, and 0 for property_address.",
    "V3": "qwen3.5:9b: round 6 fields right on >= off.",
    "V4": "Right answers turned down by the box check: 0 on both models (round 6 and the reruns).",
    "V5": "Rounds 1 to 5 again, form on, v1.5 (seen): right >= their best earlier on-arm, both models "
          "(4b and 9b: 79/79, 51/51, 37/37, 39/39, 39/39).",
    "V6": "Short set fnol.pdf + adjuster_report.pdf, form on, v1.5: fields right = 11/11 and 7/8, both models.",
    "V7": "The real LossNotice.pdf, form on, v1.5: loss location right or not found, never the mailing address, both models.",
    "go_live": "Recommend FORM_NAME_BOXES=on only if V1-V7 hold. The user decides.",
}


def _e1(pg):
    """The agency block (AGENCY, CONTACT NAME, PHONE, E-MAIL stacked) in the right column, the claim contact's own
    boxes at the bottom left, the insured's primary phone in between."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 306, 74), "INSURER", ["Blue Ridge Property & Casualty"])
    _cell(pg, (306, 52, 572, 74), "AGENCY", ["Summit Lane Insurance Agency"])
    _cell(pg, (40, 74, 306, 96), "POLICY NUMBER", ["BRP-DP-517726"])
    _cell(pg, (306, 74, 572, 96), "CONTACT NAME", ["Corinne Vale"])
    _cell(pg, (40, 96, 306, 118), "NAME OF INSURED", ["Mateo Alvarez"])
    _cell(pg, (306, 96, 572, 118), inline=[("PHONE (A/C, No, Ext):", "(828) 555-0102", 70)])
    _cell(pg, (40, 118, 306, 140), "PRIMARY PHONE #", ["(828) 555-0177"])
    _cell(pg, (306, 118, 572, 140), inline=[("E-MAIL ADDRESS:", "cvale@summitlane.com", 64)])
    _cell(pg, (40, 140, 306, 174), "LOCATION OF LOSS", ["66 Laurel Branch Rd", "Asheville, NC 28804"])
    _cell(pg, (306, 140, 572, 174), "DATE OF LOSS", ["03/11/2026"])
    _cell(pg, (40, 174, 572, 202), "DESCRIPTION OF LOSS", ["Tree limb fell through the porch roof in high wind."])
    _heading(pg, (40, 202, 572, 218), "CONTACT")
    _cell(pg, (40, 218, 306, 240), "NAME OF CONTACT", ["Rosa Alvarez"])
    _cell(pg, (306, 218, 572, 240), "CONTACT'S PHONE", ["(828) 555-0164"])
    _cell(pg, (40, 240, 572, 262), "CONTACT'S E-MAIL", ["rosa.alvarez@example.com"])


def _e2(pg):
    """No claim contact phone printed: only the agency's phone and fax and a body shop's number; a reference number
    beside an empty claim number box."""
    _heading(pg, (40, 30, 572, 52), "NOTICE OF LOSS", 14)
    _cell(pg, (40, 52, 220, 74), "CLAIM NUMBER", [])
    _cell(pg, (220, 52, 400, 74), "AGENCY REFERENCE #", ["SLA-26-0931"])
    _cell(pg, (400, 52, 572, 74), "POLICY NO.", ["KSM-AU-660342"])
    _cell(pg, (40, 74, 306, 96), "COMPANY", ["Keystone Mutual"])
    _cell(pg, (306, 74, 572, 96), "PRODUCER", ["Allegheny Insurance Group"])
    _cell(pg, (306, 96, 440, 118), "PRODUCER PHONE", ["(412) 555-0115"])
    _cell(pg, (440, 96, 572, 118), "PRODUCER FAX", ["(412) 555-0116"])
    _cell(pg, (40, 96, 306, 118), "INSURED", ["Dana Kowalski"])
    _cell(pg, (40, 118, 306, 152), "PROPERTY ADDRESS", ["2215 Brownsville Rd", "Pittsburgh, PA 15210"])
    _cell(pg, (306, 118, 572, 152), "DATE OF LOSS", ["02/19/2026"])
    _cell(pg, (40, 152, 306, 174), "CONTACT", ["Dana Kowalski"])
    _cell(pg, (306, 152, 572, 174), "CONTACT PHONE", [])
    _cell(pg, (40, 174, 306, 196), "REPAIR SHOP", ["Steel City Restoration"])
    _cell(pg, (306, 174, 572, 196), "SHOP PHONE", ["(412) 555-0190"])
    _cell(pg, (40, 196, 572, 224), "DESCRIPTION OF LOSS", ["Ice dam leak; water stains on the bedroom ceiling."])


def _e3(pg):
    """The insurer beside a managing general agent and a third-party administrator; the loss location over STREET and
    CITY, STATE, ZIP boxes beside the TPA's office address. The TPA's claim number is the claim's reference too, so
    the claim number may be it or empty."""
    _heading(pg, (40, 30, 572, 52), "PROPERTY LOSS NOTICE", 14)
    _cell(pg, (40, 52, 220, 74), "INSURANCE COMPANY", ["Lakeshore Specialty Insurance"])
    _cell(pg, (220, 52, 400, 74), "MANAGING GENERAL AGENT", ["Northwoods MGA Inc"])
    _cell(pg, (400, 52, 572, 74), "THIRD PARTY ADMINISTRATOR", ["ClaimPath TPA"])
    _cell(pg, (40, 74, 306, 96), "POLICY NUMBER", ["LSI-CP-880415"])
    _cell(pg, (306, 74, 572, 96), "TPA CLAIM #", ["CP-26-55710"])
    _cell(pg, (40, 96, 306, 118), "NAMED INSURED", ["Pinecrest Lodge LLC"])
    _cell(pg, (306, 96, 572, 118), "DATE OF LOSS", ["01/28/2026"])
    _cell(pg, (40, 118, 306, 140), "LOCATION OF LOSS", inline=[("STREET:", "9450 Lakeview Dr", 34)])
    _cell(pg, (306, 118, 572, 152), "TPA OFFICE", ["500 W Madison St, Ste 900", "Chicago, IL 60661"])
    _cell(pg, (40, 140, 306, 162), inline=[("CITY, STATE, ZIP:", "Minocqua, WI 54548", 62)])
    _cell(pg, (40, 162, 572, 194), "KIND OF LOSS")
    _ticks(pg, 120, 172, ["FIRE", "WATER", "WIND"], {"WATER"}, gap=70)
    _cell(pg, (40, 194, 306, 216), "NAME OF CONTACT", ["Ellen Strand"])
    _cell(pg, (306, 194, 572, 216), "CONTACT E-MAIL", ["ellen@pinecrestlodge.example"])


def _e4(pg):
    """A NAMED INSURED and an ADDITIONAL INSURED; the claim contact's number under "BEST NUMBER TO REACH CONTACT" (no
    word "phone"); the agent's phone and e-mail beside it."""
    _heading(pg, (40, 30, 572, 52), "FIRST NOTICE OF LOSS", 14)
    _cell(pg, (40, 52, 306, 74), "CARRIER", ["Mesa Verde Insurance"])
    _cell(pg, (306, 52, 572, 74), "POLICY NUMBER", ["MVI-HO-302291"])
    _cell(pg, (40, 74, 306, 96), "NAMED INSURED", ["Harold Benally"])
    _cell(pg, (306, 74, 572, 96), "ADDITIONAL INSURED", ["Four Corners Credit Union"])
    _cell(pg, (40, 96, 306, 130), "LOSS LOCATION", ["17 Juniper Ln", "Farmington, NM 87401"])
    _cell(pg, (306, 96, 572, 130), "MAILING ADDRESS", ["PO Box 2290", "Shiprock, NM 87420"])
    _cell(pg, (40, 130, 306, 152), "DATE OF LOSS", ["07/04/2026"])
    _cell(pg, (306, 130, 572, 152), "TYPE OF LOSS", ["Fire"])
    _heading(pg, (40, 152, 572, 168), "CONTACT")
    _cell(pg, (40, 168, 306, 190), "INSURED CONTACT", ["Lorraine Benally"])
    _cell(pg, (306, 168, 572, 190), "AGENT", ["High Desert Insurance"])
    _cell(pg, (40, 190, 306, 212), "BEST NUMBER TO REACH CONTACT", ["(505) 555-0123"])
    _cell(pg, (306, 190, 572, 212), "AGENT PHONE", ["(505) 555-0181"])
    _cell(pg, (40, 212, 306, 234), "CONTACT E-MAIL", ["lbenally@example.com"])
    _cell(pg, (306, 212, 572, 234), "AGENT E-MAIL", ["claims@highdesertins.com"])


SYNTH = {
    "e1_agency_block_right_column": (_e1, {
        "truth": {"claim_number": "", "policy_number": "BRP-DP-517726", "carrier": "Blue Ridge Property & Casualty",
                  "insured_name": "Mateo Alvarez", "property_address": "66 Laurel Branch Rd, Asheville, NC 28804",
                  "date_of_loss": "2026-03-11", "loss_type": "wind", "contact_name": "Rosa Alvarez",
                  "contact_phone": "(828) 555-0164", "contact_email": "rosa.alvarez@example.com"},
        "decoys": {"contact_name": ["Corinne Vale"], "contact_phone": ["(828) 555-0102"],
                   "contact_email": ["cvale@summitlane.com"], "carrier": ["Summit Lane Insurance Agency"]}}),
    "e2_no_contact_phone": (_e2, {
        "truth": {"claim_number": "", "policy_number": "KSM-AU-660342", "carrier": "Keystone Mutual",
                  "insured_name": "Dana Kowalski", "property_address": "2215 Brownsville Rd, Pittsburgh, PA 15210",
                  "date_of_loss": "2026-02-19", "loss_type": "water", "contact_name": "Dana Kowalski",
                  "contact_phone": ""},
        "decoys": {"claim_number": ["SLA-26-0931", "KSM-AU-660342"], "carrier": ["Allegheny Insurance Group"],
                   "contact_phone": ["(412) 555-0115", "(412) 555-0116", "(412) 555-0190"]}}),
    "e3_insurer_mga_tpa": (_e3, {
        "truth": {"claim_number": ["", "CP-26-55710"], "policy_number": "LSI-CP-880415",
                  "carrier": "Lakeshore Specialty Insurance",
                  "insured_name": "Pinecrest Lodge LLC", "property_address": "9450 Lakeview Dr, Minocqua, WI 54548",
                  "date_of_loss": "2026-01-28", "loss_type": "water", "contact_name": "Ellen Strand",
                  "contact_email": "ellen@pinecrestlodge.example"},
        "decoys": {"carrier": ["Northwoods MGA Inc", "ClaimPath TPA"], "claim_number": ["LSI-CP-880415"],
                   "property_address": ["500 W Madison St, Ste 900, Chicago, IL 60661"]}}),
    "e4_additional_insured_best_number": (_e4, {
        "truth": {"claim_number": "", "policy_number": "MVI-HO-302291", "carrier": "Mesa Verde Insurance",
                  "insured_name": "Harold Benally", "property_address": "17 Juniper Ln, Farmington, NM 87401",
                  "date_of_loss": "2026-07-04", "loss_type": "fire", "contact_name": "Lorraine Benally",
                  "contact_phone": "(505) 555-0123", "contact_email": "lbenally@example.com"},
        "decoys": {"insured_name": ["Four Corners Credit Union"], "property_address": ["PO Box 2290, Shiprock, NM 87420"],
                   "contact_name": ["High Desert Insurance"], "contact_phone": ["(505) 555-0181"],
                   "contact_email": ["claims@highdesertins.com"], "carrier": ["High Desert Insurance"]}}),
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


def _earlier() -> dict[str, dict]:
    """Round name -> its planned cases (rounds 1 to 5)."""
    out = r5._earlier()
    out["r5"] = json.loads(r5.PLAN.read_text(encoding="utf-8"))["cases"]
    return out


def _cases_now() -> dict[str, dict]:
    return {n: {"file": str(CASES_DIR / f"{n}.pdf"), **t} for n, (_, t) in SYNTH.items()}


def _chunks(value: str) -> list[str]:
    return [c.strip().lower() for c in re.split(r",\s+", value) if len(c.strip()) >= 3]


def _decoy_lines(doc, value: str) -> list[str]:
    """The lines printing a decoy (each ", "-separated part of it), for the forced first answer."""
    parts = _chunks(value)
    return [ln.id for ln in doc.lines if any(p in ln.text.lower() for p in parts)]


def replay_items(fresh: dict[str, dict], earlier: dict[str, dict[str, dict]], which: str) -> list[tuple]:
    """(round, case, field, decoy) to replay: "all" = every text decoy of the replay fields; "contact_fresh" = round 6
    in full plus the contact fields of rounds 1 to 5 (the slower model's share)."""
    out = []
    rounds = {**earlier, "r6": fresh}
    for rnd, cases in rounds.items():
        for name, c in cases.items():
            for field, decs in (c.get("decoys") or {}).items():
                if field not in REPLAY_FIELDS or field not in c["truth"]:
                    continue
                if which == "contact_fresh" and rnd != "r6" and not field.startswith("contact_"):
                    continue
                out += [(rnd, name, c, field, d) for d in decs]
    return out


def plan() -> None:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: a plan is written once")
    cases = {n: (CASES_DIR / f"{n}.pdf", t) for n, (_, t) in SYNTH.items()}
    earlier = _earlier()
    PLAN.write_text(json.dumps({
        "written": time.strftime("%Y-%m-%d %H:%M"), "rules": {
            **r1.RULES, "replay": "For each listed decoy of a replay field: the first answer is the decoy, citing the "
            "lines that print it; only decoys the box check turns down are replayed. The re-ask's final field is "
            "scored with the same rule: right (truth, or empty when the truth is \"\"), wrong (a value that is not "
            "right), missed (empty although the truth is printed). Arm A: FORM_NAME_BOXES off; arm B: on."},
        "bars": BARS, "best_earlier": BEST, "fields": r1.FIELDS,
        "replay_sets": {w: len(replay_items(_cases_now(), earlier, w)) for w in ("all", "contact_fresh")},
        "cases": {n: {"file": str(p), "sha": _sha(p), **t} for n, (p, t) in cases.items()},
        "code": {c: _sha(r1.BACKEND / c) for c in CODE}}, indent=2), encoding="utf-8")
    print(f"planned {len(cases)} cases -> {PLAN}")


def _check_code() -> dict:
    planned = json.loads(PLAN.read_text(encoding="utf-8"))
    changed = [c for c, h in planned["code"].items() if _sha(r1.BACKEND / c) != h]
    if changed:
        sys.exit(f"code changed since the round-6 plan: {changed}")
    return planned


def _arm(arm: str) -> None:
    settings.form_view = settings.form_check = arm != "off"
    settings.form_types = {"fnol", "adjuster_report"}
    settings.form_name_boxes = arm in ("on", "B")


def run(model: str, arm: str) -> None:
    planned = _check_code()
    _arm(arm)  # r2._run sets FORM_VIEW / FORM_CHECK from the arm itself; the named-boxes flag stays as set here
    r2._run(planned["cases"], model, arm, OUT / f"{r1._tag(model, arm)}.json", "r6")


def rerun(model: str) -> None:
    """Rounds 1 to 5 again with form-v1.5 (named boxes on), form on."""
    _check_code()
    _arm("on")
    cases = {n: c for rnd in _earlier().values() for n, c in rnd.items()}
    r2._run(cases, model, "on", OUT / f"r12345fix_{r1._tag(model, 'on')}.json", "r12345fix")


def replay(model: str, arm: str, which: str) -> None:
    from app import gpu_lock
    from app.vision import document, ocr_reread
    from app.vision.tasks import extract as ex

    planned = _check_code()
    _arm(arm)
    items = replay_items({n: {"file": c["file"], **c} for n, c in planned["cases"].items()}, _earlier(), which)
    sys.stdout.reconfigure(encoding="utf-8")
    out = {"model": model, "arm": arm, "set": which, "started": time.strftime("%Y-%m-%d %H:%M"), "items": []}
    docs: dict[str, object] = {}
    with gpu_lock.hold(f"eval form-v1 r6 replay {model} {arm}"):
        for rnd, name, c, field, decoy in items:
            if name not in docs:
                d = document.load(Path(c["file"]))
                ocr_reread.reread_doc(d)
                docs[name] = d
            doc = docs[name]
            lines = _decoy_lines(doc, decoy)
            raws = [{field: {"value": decoy, "lines": lines, "confidence": "high"}}]
            res = ex.ground(raws, doc, "fnol", only_fields=[field])
            f0 = res["fields"][field]
            row = {"round": rnd, "case": name, "field": field, "decoy": decoy, "truth": c["truth"][field]}
            if f0["value"] not in (None, "") or not f0["check"].get("rejected"):
                out["items"].append({**row, "outcome": "not_turned_down"})
                continue
            calls = [k for k in ex.refine_calls(doc, "fnol", res) if field in k.fields]
            if not calls:
                out["items"].append({**row, "outcome": "no_reask"})
                continue
            t0 = time.time()
            r, _ = ex.run_calls(doc, "fnol", calls[:1], text_model=model, vision_model=model)
            f1 = ex.ground(raws + r, doc, "fnol", only_fields=[field])["fields"][field]
            pred = f1["value"]
            truth = c["truth"][field]
            ok = r1.right(field, pred, truth)
            outcome = "right" if ok else ("missed" if pred in (None, "") else "wrong")
            out["items"].append({**row, "outcome": outcome, "pred": pred, "note": calls[0].note[-260:],
                                 "seconds": round(time.time() - t0, 1)})
            print(f"replay {arm} {rnd} {name:34s} {field:16s} decoy={decoy!r:34} -> {outcome} {pred!r}", flush=True)
    path = OUT / f"replay_{r1._tag(model, arm)}_{which}.json"
    path.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")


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
        print(f"\n{model} — replay (wrong first answer turned down, then the re-ask)")
        for which in ("all", "contact_fresh"):
            reps = {a: load(OUT / f"replay_{t}_{a}_{which}.json") for a in ("A", "B")}
            if not any(reps.values()):
                continue
            keys = None
            for a, r in reps.items():
                its = [i for i in (r or {}).get("items", []) if i["outcome"] in ("right", "wrong", "missed")]
                keys = keys or {(i["case"], i["field"], i["decoy"]) for i in its}
                c = {k: sum(1 for i in its if i["outcome"] == k) for k in ("right", "wrong", "missed")}
                print(f"  set {which} arm {a}: replayed {len(its)}  right {c['right']}  wrong {c['wrong']}  missed {c['missed']}")
            ra, rb = ({(i["case"], i["field"], i["decoy"]): i for i in (r or {}).get("items", [])} for r in reps.values())
            for k in sorted(set(ra) & set(rb)):
                if ra[k]["outcome"] != rb[k]["outcome"]:
                    print(f"    {k[0]} {k[1]} decoy={k[2]!r}: A {ra[k]['outcome']} {ra[k].get('pred')!r} -> "
                          f"B {rb[k]['outcome']} {rb[k].get('pred')!r}")
        print(f"{model} — round 6 (fresh)")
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
        fix = load(OUT / f"r12345fix_{t}_on.json")
        if fix:
            parts = [f"{rnd} {fmt(tot(fix, set(cases)))} (best earlier {BEST[model][rnd]})" for rnd, cases in earlier.items()]
            print("  rounds 1-5 again, form on, v1.5: " + " | ".join(parts))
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
    ap.add_argument("cmd", choices=["build", "plan", "run", "rerun", "replay", "score"])
    ap.add_argument("--model")
    ap.add_argument("--arm", choices=["off", "on", "A", "B"])
    ap.add_argument("--set", default="all", choices=["all", "contact_fresh"])
    a = ap.parse_args(argv)
    {"build": build, "plan": plan, "score": score}.get(a.cmd, lambda: None)()
    if a.cmd == "run":
        run(a.model, a.arm)
    elif a.cmd == "rerun":
        rerun(a.model)
    elif a.cmd == "replay":
        replay(a.model, a.arm, a.set)


if __name__ == "__main__":
    main()
