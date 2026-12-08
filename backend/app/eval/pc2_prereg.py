"""Pre-registration of photo-checks-v2's one fresh score (7 Dec 2026; the user: "DO research to make this feature more
accurate ... i want this feature", scope "All three", fresh set "New claims + 40 photos", GPU "Run it automatically").

`plan` is written before any photo of the set is fetched (seed/photos_pc2_fresh/candidates.json must not exist): the
bars, the arms that decide and how the set is made. `freeze` is written after both blind labels and before any read of
the fresh claims: the same again plus the code, the models' digests and the data files; what changed between plan and
freeze is listed in the open. `pc2_fresh score` is refused unless frozen, unchanged since, and not scored before.

    python -m app.eval.pc2_prereg plan | freeze | verify
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request

from app.config import settings
from app.eval import prereg_fresh as pf0

EVAL = settings.data_dir / "eval"
PLAN = EVAL / "prereg_pc2_plan.json"
FREEZE = EVAL / "prereg_pc2.json"
OUT = EVAL / "pc2_fresh"
SCORED = OUT / "scored.json"
CODE = ["app/eval/pc2_fresh.py", "app/eval/pc2_prereg.py", "app/modules/photos/photo_context.py",
        "app/vision/claim_check.py", "app/vision/claim_reader.py", "app/vision/photo_claims.py",
        "app/vision/providers/ollama.py", "app/services/photos.py", "seed/fetch_photos.py",
        # added before the freeze (7 Dec): the dev stage the fresh export reuses, and the PDF renderers
        "app/eval/pc2_dev.py", "seed/generate_docs.py", "seed/generate_rooms.py",
        "app/vision/tasks/photo_v5.py",
        # photo-context-v2 (7 Dec, before the freeze): the room question, and the whole-item check v2's dev fit
        "app/modules/photos/context_check.py", "app/eval/scope_v2.py", "app/eval/scope.py", "app/api/evidence.py"]
DATA = ["seed/photos_pc2_fresh/sources.json", "data/eval/pc2_fresh/claims_spec.json",
        "data/eval/pc2_fresh/labels_writer.json", "data/eval/pc2_fresh/labels_blind.json",
        "data/eval/pc2_fresh/label_task.json", "data/eval/scope_v2/fit.json"]
MODELS = ["qwen3-vl:4b-instruct", "qwen3.5:4b", "qwen3.5:9b", "bge-m3:latest"]

# Arm A decides photo-vs-documents (PHOTO_CONTEXT=on): rows the app labels "Matches" must be right 9 times in 10,
# the project's bar for a verdict (scope-v1, claims-v2, Track A), with enough rows to tell.
MATCH_BARS = {"precision": 0.90, "wilson_low": 0.80, "min_rows": 20}
# ... and the app must still show something: of the pairs both labels say are about the photo, at least half appear in
# some row (Matches, Fits or You decide), and the rows a reviewer is asked to weigh are right at least half the time.
SHOW_BARS = {"coverage": 0.50, "decide_precision": 0.50}
# Arm W decides the reflection check v2 (PHOTO_WATER_CHECK=on): it may never hide water a label says is real, and a
# "standing water" it keeps without a person must be right 9 times in 10 (gated only with >= 10 such boxes).
WATER_BARS = {"real_water_hidden_max": 0, "kept_precision": 0.90, "kept_min": 10}
# Arm C reports the whole-item check v2 (SAM 3 share, thresholds fitted on dev in data/eval/scope_v2/fit.json) on the
# fresh whole-item tests whose item the check covers (door, window or glass, cabinet or counter, fixture, appliance,
# plumbing, shelving, sign). Added before the freeze (7 Dec): most of the writer's tests name surfaces (roof, wall,
# floor), which the check does not cover, so too few remain to decide: C is reported here, never a go-live; going live
# needs a set of its own.
ITEM_BARS = {"precision": 0.90, "min_calls": 8, "decides": False}
RULES = {
    "gold": ("A (photo, statement) pair is gold when the writer's key and the blind labeller agree (about the damage "
             "this photo shows / not about it); a pair they disagree on, or either marks 'cannot tell', is left out and "
             "counted. The labeller never sees the writer's key or any model output."),
    "A_photo_context": ("Decides A. PHOTO_CONTEXT=on as frozen: every statement the app shows on a photo row is scored "
                        "against gold; 'Matches' rows on MATCH_BARS; coverage and the 'Fits'/'You decide' rows on "
                        "SHOW_BARS. Passing A is the condition for asking the user to turn quotes on live. Settled "
                        "before the freeze (7 Dec): the code is photo-context-v2 (rule P13 picked on the dev pairs, "
                        "with peeling paint tied-only; the room question answered for each photo no document gives a "
                        "room, after the jobs, as a page view would queue it)."),
    "W_water": ("Decides W. PHOTO_WATER_CHECK=on as frozen, on every standing_water box the photo reader draws on the "
                "fresh photos. Changed before the freeze (7 Dec): box crops exist only after a read, and the labels "
                "must come before any read, so the writer and the blind labeller each say per photo whether standing "
                "water is visible (yes / no / cannot tell); a box kept without a person on a photo gold says has no "
                "standing water is wrong, and a box on a photo gold says has real water may never be hidden."),
    "C_whole_item": ("Whole-item check v2 (segmentation) is scored here only if SAM 3 access arrives and its code is in "
                     "the freeze; otherwise it needs its own later set (this set is then spent for A and W only). "
                     "Settled before the freeze (7 Dec): SAM 3 arrived; the rule and its thresholds are fitted on the "
                     "dev texts only (scope_v2.fit_dev, frozen in fit.json) and applied once to the fresh tests whose "
                     "item the check covers; each 'small' or 'large' call is scored against gold (writer and blind "
                     "labeller agree). Reported only (ITEM_BARS decides False): too few such tests to decide."),
    "photos": ("About 40 Wikimedia Commons photos of building interiors and parts (fire, smoke, water, mould, storm, "
               "broken glass, and some with no damage), seed/fetch_photos.py's licence and size rules, none in any "
               "earlier set (title or Commons SHA-1). Screened, grouped into about 8 claims and given documents by "
               "one Sonnet agent (report, photo log, estimate by room, with statements about no photo and about other "
               "rooms on purpose); labelled blind by a second Sonnet agent."),
    "claims": ("The documents are rendered as PDFs and run through the app's own intake on a sandbox copy (reading, "
               "rooms, photo reader), so statements are read as on live; a statement is joined to its key by its "
               "words. Settled before the freeze (7 Dec): the blind labeller labels every (photo, statement) pair of "
               "each claim from the writer's texts and the photos, before any model reads the fresh claims, so "
               "the pairs labelled do not depend on what the app offers. Every third photo's caption prints no room (as many "
               "photo sheets do), so photo-context-v2's room question is tested; the labeller is told each photo's "
               "true room. A quote whose words match several statements word for word (a line repeated in two rooms) "
               "is scored when every such statement has the same gold for the photo, else left out and counted."),
    "once": "Scored once. Dev tuning uses the existing claims only; nothing is tuned on the fresh claims.",
}


def digests() -> dict[str, str | None]:
    try:
        with urllib.request.urlopen(settings.ollama_url + "/api/tags", timeout=10) as r:
            tags = {m["name"]: m["digest"] for m in json.load(r)["models"]}
    except Exception:  # noqa: BLE001
        tags = {}
    return {m: tags.get(m) for m in MODELS}


def _state(with_data: bool) -> dict:
    d = {"code": {f: pf0.sha(f) for f in CODE}, **({"data": {f: pf0.sha(f) for f in DATA}} if with_data else {}),
         "models": digests(),
         "bars": {"match": MATCH_BARS, "show": SHOW_BARS, "water": WATER_BARS, "item": ITEM_BARS}, "rules": RULES}
    return json.loads(json.dumps(d, default=str))


def plan() -> dict:
    from app.eval import pc2_fresh as f

    if PLAN.exists():
        sys.exit(f"{PLAN} exists: the plan is written once")
    if (f.SRC / "candidates.json").exists():
        sys.exit("candidates exist already: the plan must come before any fetch")
    d = {"written_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "photos_present": False, "sources": f.SOURCES,
         **_state(False)}
    PLAN.parent.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    return d


def freeze() -> dict:
    if not PLAN.exists():
        sys.exit("no plan: run python -m app.eval.pc2_prereg plan first")
    if FREEZE.exists():
        sys.exit(f"{FREEZE} exists: the freeze is written once")
    p = json.loads(PLAN.read_text(encoding="utf-8"))
    d = {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "plan_written_at": p["written_at"], **_state(True)}
    d["changed_since_plan"] = ([f for f, h in p["code"].items() if d["code"].get(f) != h]
                               + (["bars"] if p["bars"] != d["bars"] else [])
                               + (["rules"] if p["rules"] != d["rules"] else [])
                               + (["models"] if p["models"] != d["models"] else []))
    FREEZE.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    return d


def verify() -> list[str] | None:
    if not FREEZE.exists():
        return None
    d = json.loads(FREEZE.read_text(encoding="utf-8"))
    now = _state(True)
    bad = [f"{f} changed" for f, h in {**d["code"], **d["data"]}.items() if {**now["code"], **now["data"]}.get(f) != h]
    bad += [f"model {m}: {now['models'].get(m)}, frozen {v}" for m, v in d["models"].items() if now["models"].get(m) != v]
    bad += ["bars differ"] if now["bars"] != d["bars"] else []
    return bad


def scored() -> str | None:
    return json.loads(SCORED.read_text(encoding="utf-8")).get("scored_at") if SCORED.exists() else None


def guard() -> None:
    bad = verify()
    if bad is None:
        sys.exit("not frozen: run python -m app.eval.pc2_prereg freeze first")
    if bad:
        sys.exit("changed since the freeze: " + "; ".join(bad))
    if scored():
        sys.exit(f"the photo-checks-v2 fresh set was already scored at {scored()} (scored once)")


def mark_scored() -> None:
    SCORED.parent.mkdir(parents=True, exist_ok=True)
    SCORED.write_text(json.dumps({"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z")}), encoding="utf-8")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["plan", "freeze", "verify"])
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "plan":
        d = plan()
        print(f"plan written {d['written_at']} -> {PLAN}; models {d['models']}")
    elif a.what == "freeze":
        d = freeze()
        print(f"frozen {d['frozen_at']} -> {FREEZE}; changed since the plan: {d['changed_since_plan'] or 'nothing'}")
    else:
        bad = verify()
        print("pc2: " + ("not frozen yet" if bad is None else "unchanged" if not bad else "; ".join(bad))
              + (f" (scored {scored()})" if scored() else ""))


if __name__ == "__main__":
    main()
