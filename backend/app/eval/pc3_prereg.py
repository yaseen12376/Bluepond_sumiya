"""Pre-registration of photo-context v3's one fresh score (7 Dec 2026), on NEW real public claims.

Why: photo vs documents (photo-context-v2) failed twice on 7 Dec: on made-up claims (pc2, 13:29) and on three real public
claims (pcr, ~23:00: 8 quotes on 94 photos). The user approved a v3 (plan peppy-splashing-rossum.md) that works on both
sides (documents and photos), is tested only on real claims found online and approved by the user one by one, marks
unreadable photos, and passes the SAME bars as before. Nothing goes live on this score by itself.

`plan` is written before any web search for claims and before any file is downloaded (data/eval/real_claims2/downloads
must be empty or absent): the bars, the selection rules, the gold, what decides and what is only reported. `freeze` is
written by the main session after the v3 code is done, after both blind labels and before any read of the fresh claims:
the same again plus the code, the models' digests and every data file; what changed between plan and freeze is listed in
the open. The scorer is refused unless frozen, unchanged since, and not scored before (`guard`, `mark_scored`).

    python -m app.eval.pc3_prereg plan | freeze | verify
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from app.config import settings
from app.eval import prereg_fresh as pf0

# The bars are pc2's, imported, never copied: photo-checks-v2 and pcr were scored on them. `bars differ` at verify
# time if pc2_prereg's ever change between the plan and the score.
from app.eval.pc2_prereg import MATCH_BARS, SHOW_BARS, WATER_BARS, digests  # noqa: F401

ROOT = pf0.ROOT  # backend/
EVAL = settings.data_dir / "eval"
PLAN = EVAL / "prereg_pc3_plan.json"
FREEZE = EVAL / "prereg_pc3.json"
OUT = EVAL / "pc3"
SRC = EVAL / "real_claims2"
DL = SRC / "downloads"
SCORED = OUT / "scored.json"
FIRST_CLAIM_NUMBER = 97101  # CLM-97101 onward (pc2 used 95101-95108, pcr 96101-96103)

CODE = ["app/eval/pc3_fresh.py", "app/eval/pc3_prereg.py", "app/eval/pc2_prereg.py", "app/eval/pcr_real.py",
        "app/eval/pc2_fresh.py", "app/eval/pc2_dev.py",
        "app/modules/photos/photo_context.py", "app/modules/photos/context_check.py", "app/modules/photos/__init__.py",
        "app/vision/tasks/photo_v5.py", "app/vision/photo_claims.py", "app/vision/claim_check.py",
        "app/vision/claim_reader.py", "app/vision/schemas.py", "app/vision/imagecheck.py",
        "app/vision/providers/ollama.py", "app/vision/document.py", "app/vision/figures.py",
        "app/services/photos.py", "app/services/intake.py", "app/api/evidence.py"]
MODELS = ["qwen3-vl:4b-instruct", "qwen3.5:4b", "qwen3.5:9b", "bge-m3:latest"]

# Already used by earlier tests: never part of this set.
EXCLUDED_SOURCES = ["Elias Brookings School tornado assessment (Springfield MA, 2011)",
                    "Andersen v. Liberty Mutual (M.D. Fla. 6:25-cv-01479, Doc 1-1)",
                    "Greenwood SC Hurricane Helene homeowner's claim (davidwindham.com/wha/glenridge)",
                    "every claim and photo of pc2_fresh, pc2_dev, rooms_fresh, rooms_fresh2 and the demo data"]

SELECTION = {
    "what": ("3 to 5 real public property-damage claims nobody has tuned on, at least 80 photos in all, a mix of outdoor "
             "and indoor photos, each with COLOUR photos and an estimate (Xactimate-style with area headings preferred) "
             "or an adjuster's or engineer's report that describes the damage."),
    "where": ("Court exhibits (CourtListener / Justia / RECAP), city, county or school damage assessments, and "
              "homeowners' own claim write-ups, found with the web-search tool in standard mode."),
    "excluded": EXCLUDED_SOURCES,
    "approval": ("Each candidate is shown to the user (source URL, what it holds, size); only the ones the user approves "
                 "are downloaded, each into its own folder under data/eval/real_claims2/downloads/. C: free space is "
                 "checked in MB before any download. Downloads are untrusted: read only with `python -I` by scripts "
                 "kept outside that folder."),
    "local_only": "Local testing only: never seeded into the demo, shipped, or shared. Real names and addresses appear.",
    "photos": ("Damage and condition photos of the claimed property. Maps, diagrams, logos, repair-in-progress and "
               "after-repair photos are left out, decided from the source's own captions and sections before any model "
               "or labeller sees a photo. At most 60 photos a claim: more than that are drawn with a fixed seed "
               "(20261208) before any labeller or model sees them. No photo is dropped because a model or a labeller "
               "found it hard."),
    "claims": ("Filed as such a claim arrives: the source's own estimate or report PDF as the documents; photos as the "
               "PDF's own pictures (the app cuts them out) or as separate files, whichever the source is. Claim ids "
               f"CLM-{FIRST_CLAIM_NUMBER} onward."),
    "statements": ("Cut from the documents' own text by app/eval/pc3_fresh.py (estimate line items with the area "
                   "printed above them, report sentences that describe damage, printed photo captions), not by the "
                   "app, so the pairs labelled do not depend on what the app offers."),
}

RULES = {
    "what": ("Real accuracy of photo vs documents (photo-context v3, PHOTO_CONTEXT=on, with PHOTO_EXTERIOR=on and "
             "PHOTO_WATER_CHECK=on as built) on real public claims never seen by any rule, prompt or model choice. "
             "Nothing goes live on this score by itself: live stays 'story' unless A passes AND the user says so."),
    "gold": ("Two Sonnet labellers, blind and apart (label_brief.md, reused from pcr, with two per-photo answers added: "
             "`scene` and `readable`, below), label every (photo, statement) pair of each claim: yes / no / cannot "
             "tell. Gold is a pair both say yes or both say no; a pair they disagree on, or either marks cannot tell, "
             "is left out and counted. Agreement (kappa) is reported per claim. The labellers never see any model "
             "output, the app, or each other's answers."),
    "scene": ("Each labeller also says per photo `scene`: outdoor (the photo is taken outside: roof, walls and sides of "
              "buildings, grounds, trees, fences, outbuildings) / indoor / cannot_tell. A photo is outdoor or indoor "
              "when both agree; otherwise it counts in the pool only. This is how 'outdoor vs indoor' is reported."),
    "readable": ("Each labeller also says per photo `readable`: yes (damage could be judged on it) / no (too dark, "
                 "blurred, black-and-white scan or otherwise too degraded to judge any damage). Gold unreadable = both "
                 "say no."),
    "join": ("A quote the app shows is joined to the statements by its words (pc2_fresh.join_statement's tests: one "
             "contains the other, or 0.85 alike). When several fit equally, the ones printed in the quote's own area "
             "are kept; if several still fit, the quote is scored when they all have the same gold for the photo, "
             "else left out and counted (ambiguous). A quote no statement fits is counted (unjoined), never scored."),
    "photos": ("A labelled photo is the app's photo when it is the uploaded file of that name, or the figure the app "
               "cut from a PDF whose perceptual hash is within 12 of it. A labelled photo the app never made still "
               "counts in coverage (its gold yes pairs were not shown)."),
    "decides": ("A (photo-context on, as frozen) on ALL fresh claims pooled, on pc2's bars unchanged: MATCH_BARS for the "
                "rows labelled 'Matches' (>= 20 rows, precision 0.90, Wilson lower bound 0.80) and SHOW_BARS for "
                "coverage (>= 0.50 of the gold-yes pairs appear in some row) and 'You decide' precision (>= 0.50). "
                "Beside the pooled verdict, reported with the same measures and NOT gating: each claim on its own, and "
                "outdoor photos vs indoor photos (by the scene gold). Passing A pooled is the condition for asking the "
                "user to turn quotes on live."),
    "W": ("Reported only, never a go-live: the reflection check (PHOTO_WATER_CHECK=on) on every standing_water box the "
          "photo reader draws on the fresh photos, against gold water (both labellers say yes / no); real water hidden "
          "and kept precision shown as in pcr."),
    "unreadable": ("Reported only: the photos the app marks as too degraded to read (v3's `meta.unreadable`) against "
                   "the `readable` gold: marked and gold-unreadable (right), marked and gold-readable (wrong mark), "
                   "gold-unreadable and unmarked (missed)."),
    "once": ("Scored once, in the environment the claims were filed in, after the freeze. Nothing is tuned on these "
             "claims; if the code changes after the freeze the set is spent."),
}


def _data_files() -> list[str]:
    """Every data file of the fresh set, relative to backend/ (the freeze hashes them all)."""
    fs = [OUT / "statements.json", OUT / "sample.json", OUT / "claims.json", OUT / "label_brief.md"]
    fs += sorted(OUT.glob("label_task_*.json")) + sorted((OUT / "labels_a").glob("*.json"))
    fs += sorted((OUT / "labels_b").glob("*.json")) + sorted(f for f in (OUT / "upload").rglob("*") if f.is_file())
    fs += [SRC / "README.md"] + sorted(SRC.glob("*/photos.json")) + sorted(SRC.glob("*/pages.json"))
    return [f.resolve().relative_to(ROOT).as_posix() for f in fs]


def _state(with_data: bool) -> dict:
    d = {"code": {f: pf0.sha(f) for f in CODE},
         **({"data": {f: pf0.sha(f) for f in _data_files()}} if with_data else {}),
         "models": digests(), "bars": {"match": MATCH_BARS, "show": SHOW_BARS, "water": WATER_BARS},
         "rules": RULES, "selection": SELECTION}
    return json.loads(json.dumps(d, default=str))


def plan() -> dict:
    if PLAN.exists():
        sys.exit(f"{PLAN} exists: the plan is written once")
    if DL.exists() and any(DL.rglob("*")):
        sys.exit(f"{DL} holds files already: the plan must come before any download")
    if (OUT / "statements.json").exists():
        sys.exit("the fresh set was prepared already: the plan must come before any search or download")
    d = {"written_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "claims_present": False, **_state(False)}
    PLAN.parent.mkdir(parents=True, exist_ok=True)
    PLAN.write_text(json.dumps(d, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return d


def freeze() -> dict:
    """After the v3 code, both blind labels and the claims prepared; before any read of the fresh claims."""
    from app.eval import pc3_fresh as f

    if not PLAN.exists():
        sys.exit("no plan: run python -m app.eval.pc3_prereg plan first")
    if FREEZE.exists():
        sys.exit(f"{FREEZE} exists: the freeze is written once")
    if (OUT / "app.db").exists():
        sys.exit("the claims were filed already: the freeze must come before any read")
    bad = f.labels_complete()
    if bad:
        sys.exit("labels incomplete: " + "; ".join(bad))
    p = json.loads(PLAN.read_text(encoding="utf-8"))
    d = {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "plan_written_at": p["written_at"], **_state(True)}
    d["changed_since_plan"] = ([f_ for f_, h in p["code"].items() if d["code"].get(f_) != h]
                               + (["bars"] if p["bars"] != d["bars"] else [])
                               + (["rules"] if p["rules"] != d["rules"] else [])
                               + (["selection"] if p["selection"] != d["selection"] else [])
                               + (["models"] if p["models"] != d["models"] else []))
    FREEZE.write_text(json.dumps(d, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return d


def verify() -> list[str] | None:
    if not FREEZE.exists():
        return None
    d = json.loads(FREEZE.read_text(encoding="utf-8"))
    now = _state(True)
    bad = [f"{f} changed" for f, h in {**d["code"], **d["data"]}.items() if {**now["code"], **now["data"]}.get(f) != h]
    bad += [f"{f} added" for f in now["data"] if f not in d["data"]]
    bad += [f"model {m}: {now['models'].get(m)}, frozen {v}" for m, v in d["models"].items() if now["models"].get(m) != v]
    bad += ["bars differ"] if now["bars"] != d["bars"] else []
    return bad


def scored() -> str | None:
    return json.loads(SCORED.read_text(encoding="utf-8")).get("scored_at") if SCORED.exists() else None


def guard(scoring: bool) -> None:
    bad = verify()
    if bad is None:
        sys.exit("not frozen: run python -m app.eval.pc3_prereg freeze first")
    if bad:
        sys.exit("changed since the freeze: " + "; ".join(bad))
    if scoring and scored():
        sys.exit(f"the photo-context v3 fresh set was already scored at {scored()} (scored once)")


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
        print("pc3: " + ("not frozen yet" if bad is None else "unchanged" if not bad else "; ".join(bad))
              + (f" (scored {scored()})" if scored() else ""))


if __name__ == "__main__":
    main()
