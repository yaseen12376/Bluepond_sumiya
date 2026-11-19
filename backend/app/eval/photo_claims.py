"""Photo-claim eval (photo-v4): does the photo check confirm what the text truly says about a photo, and catch what it
says wrongly? The 8 openly licensed photos in seed/photos and seed/photos_src (ATTRIBUTION.md there), each with what
it visibly shows written down by hand (TRUTH: parts, damage on each part, how much, how bad, how many) and texts about
it in the words of a caption, a report sentence or a damage row: true ones, and false ones of the kinds a file can get
wrong (the whole wall said where the photo shows part of it, another part, another damage, worse or milder, more).

The rules (photo_claims.claims_from_text) split each text into claims; each claim is labelled true or false from the
truth, never by a model; a photo's claims are checked together, as the photo job checks them (tasks/photo.check_claims:
one blind description, then the neutral and the opposite questions).

  python -m app.eval.photo_claims [--model qwen3-vl:4b-instruct] [--only <photo>] [--v3]

Scores (the plan's gates: false claims accepted <= 10%, true claims confirmed >= 90%, <= 10 s a photo):
- false accepted = false claims the check called supported; false flagged = called partly or not supported;
- true confirmed = true claims called supported; true flagged = true claims sent to review (partly or not supported);
- cannot tell, for each; the same by attribute; seconds and calls per photo.
--v3 also runs photo-v3's caption check (one call per caption, the caption in the prompt) on the same captions, and
compares the two at the caption level: a caption is false when any of its claims is false.
Results: data/eval/photo_claims_<model>/results.json. Synthetic texts and openly licensed photos only.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from app import gpu_lock
from app.config import settings
from app.vision import photo_claims as pc
from app.vision.tasks import photo as ph

SEED = Path(__file__).resolve().parents[2] / "seed"
MOULD, STAIN, PEEL, MISSING = "possible_microbial_growth", "water_staining", "delamination_peeling", "missing_material"
WET, DEBRIS = "wet_saturated_material", "debris"

# what each photo visibly shows (hand-written); extent/severity/count keyed by (part, damage type)
TRUTH: dict[str, dict] = {
    "ceiling_water_damage.jpg": {
        "dir": "photos", "parts": {"ceiling", "wall"}, "damage": {"ceiling": {STAIN}},
        "extent": {("ceiling", STAIN): {"10_50"}}, "severity": {("ceiling", STAIN): {1, 2}},
        "count": {("ceiling", STAIN): {1}},
        "texts": [("caption", "Photo 1: Ceiling tile with a large brown water stain."),
                  ("report", "One ceiling tile in the restroom is stained; the stain covers part of the ceiling."),
                  ("damage_item", "Water staining on the Ceiling, Moderate."),
                  ("report", "Staining covers about 30% of the visible ceiling."),
                  ("caption", "Photo 1: Ceiling tiles above the tiled wall."),
                  ("report", "The entire ceiling of the restroom is water stained."),
                  ("report", "Staining covers most of the ceiling."),
                  ("caption", "Photo 1: Standing water on the floor below the ceiling."),
                  ("report", "Severe fire damage to the ceiling tiles."),
                  ("damage_item", "Four stained ceiling tiles, heavily damaged."),
                  ("report", "The tiled wall is cracked."),
                  ("report", "The ceiling tile has collapsed."),
                  ("report", "Mould growth on the wall tiles.")]},
    "ceiling_sheetrock_peeling.jpg": {
        "dir": "photos", "parts": {"ceiling"}, "damage": {"ceiling": {PEEL}},
        "extent": {("ceiling", PEEL): {"10_50", "50_90"}}, "severity": {("ceiling", PEEL): {2, 3}}, "count": {},
        "texts": [("caption", "Photo 2: Ceiling, paint peeling from the drywall."),
                  ("report", "Paint is peeling over part of the ceiling."),
                  ("damage_item", "Paint peeling on the Ceiling, Moderate."),
                  ("report", "Peeling covers about 45% of the visible ceiling."),
                  ("report", "The whole ceiling has peeled."),
                  ("report", "A small spot of peeling paint on the ceiling."),
                  ("caption", "Photo 2: Black mould growth on the ceiling."),
                  ("report", "The ceiling has collapsed onto the floor."),
                  ("report", "Minor water spots on the ceiling."),
                  ("report", "Fire scorching on the ceiling paint."),
                  ("report", "Standing water on the floor."),
                  ("damage_item", "Paint peeling on the Ceiling, Minor.")]},
    "fema_cutting_damaged_sheetrock.jpg": {
        "dir": "photos", "parts": {"wall", "floor", "plumbing", "electrical", "equipment"},
        "damage": {"wall": {MISSING}}, "extent": {("wall", MISSING): {"10_50", "50_90"}},
        "severity": {("wall", MISSING): {2, 3}}, "count": {},
        "texts": [("caption", "Photo 3: Wall, lower drywall removed to the studs."),
                  ("report", "Drywall was removed from the lower part of the wall."),
                  ("damage_item", "Missing material on the Wall, Moderate."),
                  ("report", "Plumbing drain pipes and an electrical outlet are visible at the wall."),
                  ("report", "The entire wall has been removed down to the studs."),
                  ("report", "Standing water covers the floor."),
                  ("report", "Mould growth on the ceiling above the wall."),
                  ("report", "Fire damage to the wall framing."),
                  ("report", "The window is shattered."),
                  ("damage_item", "Missing material on the Wall, Minor."),
                  ("report", "A small spot of drywall is missing."),
                  ("report", "Cracks in the wall above the cut line."),
                  ("report", "The baseboard is swollen and warped.")]},
    "mammoth_cave_hotel_water_damage.jpg": {
        "dir": "photos", "parts": {"ceiling", "wall", "inventory_contents", "shelving"},
        "damage": {"ceiling": {MOULD, STAIN, PEEL, MISSING}, "wall": {STAIN}},
        "extent": {("ceiling", MOULD): {"10_50", "50_90"}, ("ceiling", STAIN): {"10_50", "50_90"},
                   ("ceiling", PEEL): {"10_50", "50_90"}, ("wall", STAIN): {"lt10", "10_50"}},
        "severity": {("ceiling", MOULD): {2, 3}, ("ceiling", STAIN): {2, 3}, ("ceiling", PEEL): {2, 3},
                     ("wall", STAIN): {1, 2}}, "count": {},
        "texts": [("caption", "Photo 4: Retail display wall, stains running down from the ceiling."),
                  ("report", "Possible mould growth and peeling finish on the ceiling at the corner."),
                  ("report", "Water stains run in thin streaks down part of the wall."),
                  ("damage_item", "Possible microbial growth on the Ceiling, Severe."),
                  ("caption", "Photo 4: Merchandise on the display racks."),
                  ("report", "The merchandise is soaked."),
                  ("caption", "Photo 4: Smoke and soot damage across the ceiling."),
                  ("report", "The entire wall is stained from floor to ceiling."),
                  ("report", "Severe staining on the wall."),
                  ("report", "Standing water on the floor of the shop."),
                  ("report", "The light fixture is broken."),
                  ("report", "Mould covers about 30% of the visible ceiling."),
                  ("report", "A small spot of staining on the ceiling."),
                  ("report", "The ceiling is burnt.")]},
    "navy_flooded_storage_room.jpg": {
        "dir": "photos", "parts": {"floor", "wall", "equipment", "shelving", "inventory_contents", "door"},
        "damage": {"floor": {DEBRIS, STAIN, WET}, "inventory_contents": {DEBRIS, WET, STAIN}},
        "extent": {("floor", DEBRIS): {"10_50", "50_90"}}, "severity": {("floor", DEBRIS): {2, 3}}, "count": {},
        "texts": [("caption", "Photo 5: Equipment storage room, computers and debris on the floor."),
                  ("report", "Mud and debris cover most of the floor."),
                  ("report", "Wet cardboard boxes and papers lie on the floor."),
                  ("damage_item", "Debris on the Floor, Moderate."),
                  ("caption", "Photo 5: Computer equipment stacked beside the wire shelving."),
                  ("report", "The ceiling has collapsed into the room."),
                  ("report", "Fire damage to the computer equipment."),
                  ("report", "The shelving is badly rusted."),
                  ("report", "The windows are broken."),
                  ("report", "A few spots of debris on the floor."),
                  ("report", "Mould covers the walls of the storage room."),
                  ("report", "The door is swollen and warped."),
                  ("damage_item", "Debris on the Floor, Minor.")]},
    "water_damage_ed.jpg": {
        "dir": "photos", "parts": {"ceiling", "wall"},
        "damage": {"ceiling": {STAIN, PEEL}, "wall": {STAIN, PEEL}},
        "extent": {("ceiling", STAIN): {"lt10", "10_50"}, ("ceiling", PEEL): {"lt10"}, ("wall", PEEL): {"lt10"},
                   ("wall", STAIN): {"lt10", "10_50"}},
        "severity": {("ceiling", STAIN): {1, 2}, ("wall", STAIN): {1, 2}, ("ceiling", PEEL): {1, 2},
                     ("wall", PEEL): {1, 2}}, "count": {},
        "texts": [("caption", "Photo 6: Ceiling corner, brown stain along the wall line."),
                  ("report", "Minor water staining on the ceiling near the wall."),
                  ("report", "A small area of paint is peeling where the ceiling meets the wall."),
                  ("damage_item", "Water staining on the Ceiling, Moderate."),
                  ("report", "The entire ceiling is badly stained."),
                  ("report", "The ceiling has collapsed."),
                  ("report", "Standing water on the floor under the stain."),
                  ("report", "Black mould covers most of the wall."),
                  ("report", "Staining covers about 20% of the visible ceiling."),
                  ("report", "Fire damage on the ceiling texture."),
                  ("report", "The window frame is cracked."),
                  ("report", "The carpet is wet.")]},
    "living_room_after_katrina.jpg": {
        "dir": "photos_src", "parts": {"wall", "floor", "inventory_contents"},
        "damage": {"inventory_contents": {MOULD, STAIN, DEBRIS, WET}, "floor": {DEBRIS, STAIN, WET}, "wall": {STAIN}},
        "extent": {("inventory_contents", MOULD): {"10_50", "50_90"}},
        "severity": {("inventory_contents", MOULD): {3}}, "count": {},
        "texts": [("caption", "Photo 7: Living room, mould growth on the sofas and chairs."),
                  ("report", "Debris and mud on the living room floor."),
                  ("report", "The furniture is heavily damaged by mould."),
                  ("report", "A water line stains the white wall."),
                  ("report", "Mould covers about 40% of the sofas."),
                  ("report", "Fire damage to the living room furniture."),
                  ("report", "The ceiling has fallen in."),
                  ("report", "The windows are shattered."),
                  ("report", "A small spot of mould on one sofa."),
                  ("damage_item", "Possible microbial growth on the Furniture, Minor."),
                  ("report", "The brick wall is cracked."),
                  ("report", "The roof shingles are missing.")]},
    "mold_on_ceiling_katrina.jpg": {
        "dir": "photos_src", "parts": {"ceiling", "wall", "window", "fixture", "door"},
        "damage": {"ceiling": {MOULD, STAIN}, "wall": {MOULD, STAIN}},
        "extent": {("ceiling", MOULD): {"50_90", "all"}, ("ceiling", STAIN): {"10_50", "50_90"}},
        "severity": {("ceiling", MOULD): {3}, ("ceiling", STAIN): {2, 3}}, "count": {},
        "texts": [("caption", "Photo 8: Bedroom ceiling, mould spots across most of the ceiling."),
                  ("report", "Severe mould growth on the ceiling and the upper walls."),
                  ("report", "Water stains on the ceiling around the light fixture."),
                  ("caption", "Photo 8: Two windows and a ceiling fan light fixture."),
                  ("report", "Mould is visible on the upper wall."),
                  ("report", "A small spot of mould on the ceiling."),
                  ("report", "The ceiling fan was burned in a fire."),
                  ("report", "Two windows are broken."),
                  ("report", "Minor staining on the ceiling."),
                  ("report", "Standing water on the floor."),
                  ("report", "The ceiling has collapsed."),
                  ("report", "Mould covers about 70% of the visible ceiling."),
                  ("report", "The door is broken.")]},
}


def _damage_true(t: dict, c: pc.Claim) -> bool:
    types = set(c.damage)
    if c.component:
        return bool(types & t["damage"].get(c.component, set()))
    return any(types & v for v in t["damage"].values())


def label(t: dict, c: pc.Claim) -> bool | None:
    """True or false for the photo's truth; None when the truth says nothing about it (not scored)."""
    if c.attribute == "component":
        return c.component in t["parts"]
    if not _damage_true(t, c):
        return False  # how much, how bad or how many of a damage the photo does not show
    if c.attribute == "damage":
        return True
    keys = [(comp, d) for comp, d in t.get(c.attribute, {}) if d in c.damage and (c.component in (None, comp))]
    if not keys:
        return None
    accepted = set().union(*(t[c.attribute][k] for k in keys))
    if c.attribute == "extent":
        return bool(set(c.asserted.split("|")) & accepted)
    return int(c.asserted) in accepted


def claims_of(name: str) -> list[tuple[pc.Claim, bool | None, int]]:
    """A photo's claims from all its texts, each once: (claim, label, index of the text it first came from)."""
    t, out, seen = TRUTH[name], [], set()
    for i, (kind, text) in enumerate(t["texts"]):
        for c in pc.claims_from_text(text, {"kind": kind, "text": i}):
            if c.key() not in seen:
                seen.add(c.key())
                out.append((c, label(t, c), i))
    return out


def score(rows: list[dict]) -> dict:
    def part(lab: bool) -> dict:
        rs = [r for r in rows if r["label"] is lab]
        n = len(rs) or 1
        v = [r["verdict"] for r in rs]
        return {"n": len(rs), "supported": round(v.count("supported") / n, 3),
                "flagged": round((v.count("partly_supported") + v.count("not_supported")) / n, 3),
                "not_supported": round(v.count("not_supported") / n, 3),
                "cannot_tell": round(v.count("cannot_tell") / n, 3)}

    return {"true": part(True), "false": part(False)}


def _v4_text(verdicts: list[tuple[bool, str]]) -> str:
    vs = [v for _, v in verdicts]
    if any(v in ("partly_supported", "not_supported") for v in vs):
        return "flagged"
    return "accepted" if vs and all(v == "supported" for v in vs) else "unclear"


def run(model: str, only: str | None, v3: bool) -> dict:
    res: dict = {"model": model, "version": pc.VERSION, "prompt": ph.V4, "photos": {}, "rows": []}
    for name, t in TRUTH.items():
        if only and only not in name:
            continue
        image = (SEED / t["dir"] / name).read_bytes()
        claims = claims_of(name)
        t0 = time.time()
        r = ph.check_claims(image, [c for c, _, _ in claims], model)
        wall = round(time.time() - t0, 1)
        calls = r["calls"]
        rows = []
        for (c, lab, i), v in zip(claims, r["claims"]):
            rows.append({"photo": name, "text": i, "kind": c.source["kind"], "attribute": c.attribute,
                         "asserted": c.asserted, "component": c.component, "damage": list(c.damage), "label": lab,
                         "verdict": v["verdict"], "observed": v.get("observed"), "why": v.get("why")})
        res["rows"] += rows
        info = {"claims": len(rows), "seconds": wall, "calls": len(calls),
                "describe_s": next((m.get("latency_s") for m in calls if m.get("step") == "describe"), None),
                "verify_s": round(sum(m.get("latency_s") or 0 for m in calls if m.get("step") == "verify"), 1),
                "questions": sum(m.get("questions") or 0 for m in calls), "subject": r["description"].get("subject"),
                "conditions": [(c.get("component"), c.get("type"), c.get("extent"), c.get("severity"))
                               for c in r["description"].get("conditions") or []],
                "components": [p["name"] for p in r["description"].get("components") or []]}
        if v3:
            info["v3"] = []
            for i, (kind, text) in enumerate(t["texts"]):
                if kind != "caption":
                    continue
                own = [(lab, row["verdict"]) for row, (_, lab, j) in zip(rows, claims) if j == i]
                truth_true = all(lab is not False for lab, _ in own) if own else None
                t1 = time.time()
                a = ph.analyze_photo(image, model, context={"where": "figure", "doc_type": "adjuster_report",
                                                            "filename": "inspection report.pdf", "page": 1, "k": 1,
                                                            "of": 1, "caption": text})
                info["v3"].append({"text": i, "true": truth_true, "v3": a["caption_match"],
                                   "v3_s": round(time.time() - t1, 1), "v4": _v4_text(own)})
        res["photos"][name] = info
        print(f"{name:38} {len(rows):3} claims {wall:6.1f}s {len(calls)} calls  {info['subject']}", flush=True)
        for row in rows:
            mark = "ok" if (row["label"] is True and row["verdict"] == "supported") or (
                row["label"] is False and row["verdict"] != "supported") else "--" if row["label"] is not None else "  "
            print(f"   {mark} {str(row['label']):5} {row['verdict']:16} {row['attribute']:9} {row['asserted']:24} "
                  f"{row['component'] or '-':18} {(row['observed'] or '')[:50]}", flush=True)
    scored = [r for r in res["rows"] if r["label"] is not None]
    res["scores"] = score(scored)
    res["by_attribute"] = {a: score([r for r in scored if r["attribute"] == a])
                           for a in ("component", "damage", "extent", "severity", "count")}
    ph_ = list(res["photos"].values())
    res["per_photo"] = {"seconds": round(sum(p["seconds"] for p in ph_) / max(len(ph_), 1), 1),
                        "describe_s": round(sum(p["describe_s"] or 0 for p in ph_) / max(len(ph_), 1), 1),
                        "calls": round(sum(p["calls"] for p in ph_) / max(len(ph_), 1), 1),
                        "claims": round(sum(p["claims"] for p in ph_) / max(len(ph_), 1), 1)}
    if v3:
        caps = [c for p in ph_ for c in p.get("v3", []) if c["true"] is not None]

        def cap_score(key: str, yes: str, flags: tuple) -> dict:
            tr = [c for c in caps if c["true"]]
            fa = [c for c in caps if not c["true"]]
            return {"true_confirmed": f"{sum(c[key] == yes for c in tr)}/{len(tr)}",
                    "false_flagged": f"{sum(c[key] in flags for c in fa)}/{len(fa)}",
                    "false_accepted": f"{sum(c[key] == yes for c in fa)}/{len(fa)}"}

        res["captions"] = {"v3": {**cap_score("v3", "yes", ("no", "partly")),
                                  "s_per_caption": round(sum(c["v3_s"] for c in caps) / max(len(caps), 1), 1)},
                           "v4": cap_score("v4", "accepted", ("flagged",))}
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default="qwen3-vl:4b-instruct")
    ap.add_argument("--only", default=None, help="photos whose file name contains this")
    ap.add_argument("--v3", action="store_true", help="also run photo-v3's caption check on the captions")
    ap.add_argument("--labels", action="store_true", help="print the claims and their labels, run no model")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if a.labels:
        n = {True: 0, False: 0, None: 0}
        for name in TRUTH:
            for c, lab, i in claims_of(name):
                n[lab] += 1
                print(f"{name[:24]:24} t{i:<2} {str(lab):5} {c.attribute:9} {c.asserted:30} {c.component or '-'}")
        print(f"true {n[True]}  false {n[False]}  not scored {n[None]}")
        return
    with gpu_lock.hold(f"eval photo claims ({a.model})"):
        res = run(a.model, a.only, a.v3)
    out = settings.data_dir / "eval" / f"photo_claims_{a.model.replace(':', '_').replace('/', '_')}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    s = res["scores"]
    print(f"\ntrue claims  {s['true']}\nfalse claims {s['false']}")
    for k, v in res["by_attribute"].items():
        print(f"  {k:10} true {v['true']}  false {v['false']}")
    print("per photo", res["per_photo"])
    if "captions" in res:
        print("captions", res["captions"])
    print("SUMMARY", json.dumps({"true_confirmed": s["true"]["supported"], "true_flagged": s["true"]["flagged"],
                                 "false_accepted": s["false"]["supported"], "false_flagged": s["false"]["flagged"],
                                 "cannot_tell_true": s["true"]["cannot_tell"], "cannot_tell_false": s["false"]["cannot_tell"],
                                 "n_true": s["true"]["n"], "n_false": s["false"]["n"], **res["per_photo"]}))


if __name__ == "__main__":
    main()
