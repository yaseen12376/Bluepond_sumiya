"""Pre-registration of the second fresh photo set's one score (app/eval/fresh2.py, 5 Dec 2026).

`plan` is written before any photo of the set is fetched (its candidates list does not exist yet): the bars, the
arms that decide, the models (Ollama digests), the prompts' and the code's hashes. `freeze` is written after both blind
labels and before any read: the same again plus the photo list and both labels files; what changed between plan and
freeze is listed in the open. `fresh2 score` is refused unless frozen, unchanged since, and not scored before.

  python -m app.eval.prereg_fresh2 plan | freeze | verify
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from app.config import settings
from app.eval import prereg_fresh as pf0

EVAL = settings.data_dir / "eval"
PLAN = EVAL / "prereg_fresh2_plan.json"
FREEZE = EVAL / "prereg_fresh2.json"
SCORED = EVAL / "rooms_fresh2" / "scored.json"
CODE = ["app/eval/fresh2.py", "app/eval/prereg_fresh2.py", "app/eval/photo_round2.py", "app/eval/rooms_fresh.py",
        "app/eval/rooms_photo.py", "app/eval/photo_probe.py", "app/eval/prereg_rooms.py",
        "app/vision/tasks/room_photo.py", "app/vision/tasks/photo.py", "app/vision/providers/__init__.py",
        "app/vision/providers/ollama.py", "app/services/rooms/photo_room.py", "seed/fetch_photos.py"]
DATA = ["seed/photos_rooms_fresh2/sources.json", "data/eval/rooms_fresh2/photo_manifest.json",
        "data/eval/rooms_fresh2/photo_labels.json", "data/eval/rooms_fresh2/photo_labels_second.json"]
# the damage arms decide on Track A's own bars for a photo path (prereg_rooms.BARS, as photo_round2.damage_metrics
# applies them); the words arm on words-v1's bars (prereg_fresh.WORDS_BARS)
DAMAGE_BARS = {"precision": 0.90, "wilson_low": 0.80, "fits_flagged_max": 0.02, "unseen_flagged_max_share": 0.05,
               "unseen_flagged_max_n": 1}
WORDS_BARS = dict(pf0.WORDS_BARS)
MIN_FLAGS = 30  # fewer flags than this on the primary view: "too few to tell", whatever the gate says
RULES = {
    "primary_view": ("Every arm is scored on the surfaces where the two blind labels put a flag on the same side "
                     "(photo_round2.label_pair agrees: right flag / wrong flag / labeller could not judge); a photo "
                     "the second labeller left out is left out. The first labels alone are reported beside it."),
    "A_strict_v1": ("Decides A. Today's combination (photo_probe.combine_reads of the reader's rp-1 reads and "
                    "gemma4:e4b's rp3 reads; a flag when both say light at most), and a flag only where both models' "
                    "p(yes) to photo_round2.exists_prompt is >= 0.9. Passes on DAMAGE_BARS with >= MIN_FLAGS flags."),
    "AB_indicators_strict": ("Decides B on the damage path. The grade from photo_round2's six yes/no indicators "
                             "(p(yes) >= 0.5; an indicator counts when either model says yes: fresh2.B_MODE_DAMAGE; photo_round2.grade_from), a "
                             "flag when it is light at most, and only where A's existence check passes. Passes on "
                             "DAMAGE_BARS with >= MIN_FLAGS flags."),
    "B_words": ("Decides B on the words check: the sentence (rooms_fresh.words_items: true, clearly false, subtly "
                "false) never shown to a model; a disagreement when the indicator grade and the sentence's grade fall "
                "on opposite sides of the light-at-most line (photo_round2.w1_answer); here an indicator counts when "
                "both models say yes (fresh2.B_MODE_WORDS). Passes on WORDS_BARS. The "
                "client's case (replace said of light damage) is reported, not gated."),
    "reported_only": "today (combo-v1), B indicators without A, today's words-v1 (gemma reads the sentence).",
    "photos": ("Wikimedia Commons condition photos, seed/fetch_photos.py's licence/size/type rules, none in any "
               "earlier set (title or Commons SHA-1: Track A, the fixed lists, the 4 Dec fresh set); sources aimed "
               "at light damage on purpose (fresh2.SOURCES); screened and labelled blind twice by separate Sonnet "
               "agents with Track A's own instructions; labels never see a model's read."),
}


def protocol() -> dict:
    from app.eval import fresh2 as f2
    from app.eval import photo_probe as pp
    from app.eval import photo_round2 as r2
    from app.vision.tasks import room_photo as rp

    with f2.patched() as rf, rf.fresh() as rph:
        label, screen = rph.label_prompt(), rph.screen_prompt()
    qs = [r2.exists_prompt(s) for s in r2.WORDS] + [r2.ind_prompt(s, k) for s in r2.WORDS for k in r2.INDICATORS]
    return {"reader_prompt_sha": rp.prompt_sha(f2.READER), "second_prompt_sha": pp.rp3_sha(f2.SECOND),
            "words_v1_prompt_sha": pf0._text_sha(json.dumps([rp.SYSTEM, pp.prompt_doc("{say}", "carpet"), pp.schema_doc(),
                                                             pp.SAY_TRUE, pp.SAY_FALSE, pp.WORDS], sort_keys=True)),
            "round2_questions_sha": pf0._text_sha(json.dumps([rp.SYSTEM, qs], sort_keys=True)),
            "indicator_rule": {"heavy_if": r2.HEAVY_IF, "moderate_if": r2.MODERATE_IF, "bar": 0.5, "strict_bar": 0.9},
            "b_mode_damage": f2.B_MODE_DAMAGE, "b_mode_words": f2.B_MODE_WORDS, "label_protocol_sha": pf0._text_sha(label), "screen_protocol_sha": pf0._text_sha(screen),
            "sources": f2.SOURCES, "split": f2.SPLIT}


def _state(with_data: bool) -> dict:
    d = {"code": {f: pf0.sha(f) for f in CODE}, **({"data": {f: pf0.sha(f) for f in DATA}} if with_data else {}),
         "models": pf0.digests(), "protocol": protocol(),
         "bars": {"damage": DAMAGE_BARS, "words": WORDS_BARS, "min_flags": MIN_FLAGS}, "rules": RULES}
    return json.loads(json.dumps(d, default=str))


def plan() -> dict:
    from app.eval import fresh2 as f2

    if PLAN.exists():
        sys.exit(f"{PLAN} exists: the plan is written once")
    if (f2.SRC / "candidates.json").exists():
        sys.exit("candidates exist already: the plan must come before any fetch")
    d = {"written_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "fresh2_photos_present": False, **_state(False)}
    PLAN.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    return d


def freeze() -> dict:
    if not PLAN.exists():
        sys.exit("no plan: run python -m app.eval.prereg_fresh2 plan first")
    if FREEZE.exists():
        sys.exit(f"{FREEZE} exists: the freeze is written once")
    p = json.loads(PLAN.read_text(encoding="utf-8"))
    d = {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "plan_written_at": p["written_at"], **_state(True)}
    d["changed_since_plan"] = ([f for f, h in p["code"].items() if d["code"].get(f) != h]
                               + [f"protocol.{k}" for k, v in p["protocol"].items() if d["protocol"].get(k) != v]
                               + (["bars"] if p["bars"] != d["bars"] else []) + (["models"] if p["models"] != d["models"] else []))
    FREEZE.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    return d


def verify() -> list[str] | None:
    if not FREEZE.exists():
        return None
    d = json.loads(FREEZE.read_text(encoding="utf-8"))
    now = _state(True)
    bad = [f"{f} changed" for f, h in {**d["code"], **d["data"]}.items() if {**now["code"], **now["data"]}.get(f) != h]
    bad += [f"protocol.{k} differs" for k, v in d["protocol"].items() if now["protocol"].get(k) != v]
    bad += [f"model {m}: {now['models'].get(m)}, frozen {v}" for m, v in d["models"].items() if now["models"].get(m) != v]
    bad += ["bars differ"] if now["bars"] != d["bars"] else []
    return bad


def scored() -> str | None:
    return json.loads(SCORED.read_text(encoding="utf-8")).get("scored_at") if SCORED.exists() else None


def guard() -> None:
    bad = verify()
    if bad is None:
        sys.exit("not frozen: run python -m app.eval.prereg_fresh2 freeze first")
    if bad:
        sys.exit("changed since the freeze: " + "; ".join(bad))
    if scored():
        sys.exit(f"the second fresh set was already scored at {scored()} (scored once)")


def mark_scored() -> None:
    SCORED.parent.mkdir(parents=True, exist_ok=True)
    SCORED.write_text(json.dumps({"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z")}), encoding="utf-8")


def words_gate(x: dict) -> bool:
    tn, fn, low = x["true_n"], x["clear_n"], x["clear_wilson_low"]
    return bool(tn and fn and x["true_disagreed"] / tn <= WORDS_BARS["true_disagreed_max"]
                and x["clear_caught"] / fn >= WORDS_BARS["clear_false_caught_min"]
                and (low or 0) >= WORDS_BARS["clear_false_caught_wilson_low_min"])


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["plan", "freeze", "verify"])
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "plan":
        d = plan()
        print(f"plan written {d['written_at']} -> {PLAN}; b modes {d['protocol']['b_mode_damage']}/{d['protocol']['b_mode_words']}; "
              f"models {d['models']}")
    elif a.what == "freeze":
        d = freeze()
        print(f"frozen {d['frozen_at']} -> {FREEZE}; changed since the plan: {d['changed_since_plan'] or 'nothing'}")
    else:
        bad = verify()
        print("fresh2: " + ("not frozen yet" if bad is None else "unchanged" if not bad else "; ".join(bad))
              + (f" (scored {scored()})" if scored() else ""))


if __name__ == "__main__":
    main()
