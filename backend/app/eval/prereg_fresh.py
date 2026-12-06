"""Pre-registration of the fresh photo set's one score (app/eval/rooms_fresh.py, 4 Dec 2026).

`plan` is written before any fresh photo is fetched: the bars, what decides, the models (with Ollama's digests), the
prompts' hashes and the code's. `freeze` is written after the blind labels and before any score: the same again plus
the photo list and its labels; code that changed between plan and freeze is listed there, in the open. `score` in
rooms_fresh is refused unless frozen, unchanged since, and not scored before.

  python -m app.eval.prereg_fresh plan | freeze | verify
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

from app.config import settings

ROOT = Path(__file__).resolve().parents[2]  # backend/
EVAL = settings.data_dir / "eval"
PLAN = EVAL / "prereg_fresh_plan.json"
FREEZE = EVAL / "prereg_fresh.json"
SCORED = EVAL / "rooms_fresh" / "scored.json"
CODE = ["app/eval/rooms_fresh.py", "app/eval/prereg_fresh.py", "app/eval/photo_probe.py", "app/eval/rooms_photo.py",
        "app/eval/prereg_rooms.py", "app/vision/tasks/room_photo.py", "app/vision/tasks/photo.py",
        "app/vision/providers/__init__.py", "app/vision/providers/ollama.py", "app/services/rooms/photo_room.py",
        "seed/fetch_photos.py"]
DATA = ["seed/photos_rooms_fresh/sources.json", "data/eval/rooms_fresh/photo_manifest.json",
        "data/eval/rooms_fresh/photo_labels.json"]
# combo-v1 decides on Track A's own bars for a photo path (prereg_rooms.BARS, applied by rooms_photo._gate)
COMBO_BARS = {"precision": 0.90, "wilson_low": 0.80, "fits_flagged_max": 0.02, "unseen_flagged_max_share": 0.05,
              "unseen_flagged_max_n": 1}
# words-v1: few false alarms on true sentences, and the clear false ones caught
WORDS_BARS = {"true_disagreed_max": 0.05, "clear_false_caught_min": 0.90, "clear_false_caught_wilson_low_min": 0.80}
RULES = {
    "combo_v1": ("Decides: the condition path of the two models combined (both reads of each, merged as room_photo "
                 "merges; then across models by photo_probe.combine_reads: the heavier grade, so a surface is flagged "
                 "only when both models grade it light at most), scored by rooms_photo.score on the usable fresh "
                 "photos. Passes if precision >= 0.90, Wilson low >= 0.80, fits flagged <= 2%, unseen flagged <= "
                 "max(1, 5%). Too few flags for the bound: stays shadow. Each model alone is reported beside it, "
                 "not gated."),
    "words_v1": ("Decides: gemma4:e4b's agree/disagree answer to one adjuster sentence per usable fresh photo, said "
                 "three ways (true; clearly false; subtly false, one step across the light-at-most line). Passes if "
                 "true sentences disagreed <= 5%, clear false caught (disagree) >= 90% with Wilson low >= 0.80. "
                 "Subtle false caught is reported, not gated. A cannot_tell is not a catch and not a false alarm."),
    "photos": ("Wikimedia Commons, condition photos only, licence/size/type checked by seed/fetch_photos.py's own "
               "rules, none taken before by any earlier set (title or Commons SHA-1); screened and labelled blind by "
               "Sonnet agents with Track A's own instructions (rooms_photo.screen_prompt and label_prompt); labels "
               "never see a model's read."),
}


def sha(rel: str) -> str:
    p = ROOT / rel
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "missing"


def _text_sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def digests() -> dict[str, str | None]:
    from app.eval import rooms_fresh as rf

    want = {rf.READER, rf.SECOND, rf.WORDS_MODEL}
    try:
        with urllib.request.urlopen(settings.ollama_url + "/api/tags", timeout=10) as r:
            tags = {m["name"]: m["digest"] for m in json.load(r)["models"]}
    except OSError:
        tags = {}
    return {m: tags.get(m) for m in sorted(want)}


def protocol() -> dict:
    from app.eval import photo_probe as pp
    from app.eval import rooms_fresh as rf
    from app.vision.tasks import room_photo as rp

    with rf.fresh() as rph:
        label, screen = rph.label_prompt(), rph.screen_prompt()
    return {"reader_prompt_sha": rp.prompt_sha(rf.READER), "second_prompt_sha": pp.rp3_sha(rf.SECOND),
            "words_prompt_sha": _text_sha(json.dumps([rp.SYSTEM, pp.prompt_doc("{say}", "carpet"), pp.schema_doc(),
                                                      pp.SAY_TRUE, pp.SAY_FALSE, pp.WORDS], sort_keys=True)),
            "label_protocol_sha": _text_sha(label), "screen_protocol_sha": _text_sha(screen),
            "sources": rf.SOURCES, "split": rf.SPLIT}


def _state(with_data: bool) -> dict:
    """As stored: through JSON, so tuples compare equal to the lists a file gives back."""
    d = {"code": {f: sha(f) for f in CODE}, **({"data": {f: sha(f) for f in DATA}} if with_data else {}),
         "models": digests(), "protocol": protocol(), "bars": {"combo_v1": COMBO_BARS, "words_v1": WORDS_BARS},
         "rules": RULES}
    return json.loads(json.dumps(d, default=str))


def plan() -> dict:
    from app.eval import rooms_fresh as rf

    if PLAN.exists():
        sys.exit(f"{PLAN} exists: the plan is written once")
    d = {"written_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
         "fresh_photos_present": (rf.SRC / "candidates.json").exists(), **_state(False)}
    PLAN.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    return d


def freeze() -> dict:
    if not PLAN.exists():
        sys.exit("no plan: run python -m app.eval.prereg_fresh plan first")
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
    """What differs from the freeze (None: not frozen yet)."""
    if not FREEZE.exists():
        return None
    d = json.loads(FREEZE.read_text(encoding="utf-8"))
    now = json.loads(json.dumps(_state(True), default=str))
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
        sys.exit("not frozen: run python -m app.eval.prereg_fresh freeze first")
    if bad:
        sys.exit("changed since the freeze: " + "; ".join(bad))
    if scored():
        sys.exit(f"the fresh set was already scored at {scored()} (scored once)")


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
        print(f"plan written {d['written_at']} (fresh photos present: {d['fresh_photos_present']}) -> {PLAN}")
        print("models:", d["models"])
    elif a.what == "freeze":
        d = freeze()
        print(f"frozen {d['frozen_at']} -> {FREEZE}; changed since the plan: {d['changed_since_plan'] or 'nothing'}")
    else:
        bad = verify()
        print("fresh: " + ("not frozen yet" if bad is None else "unchanged" if not bad else "; ".join(bad))
              + (f" (scored {scored()})" if scored() else ""))


if __name__ == "__main__":
    main()
