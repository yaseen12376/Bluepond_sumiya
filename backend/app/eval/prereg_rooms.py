"""Pre-registration of the rooms-v1 held-out scoring (plan A3 part 7), one file per group.

Freezing a group fixes what decides its held-out score: the code files (by SHA-256, the readers and checks and
everything they import that changes an answer), the settings, the photo reader's prompt for the frozen model, the
thresholds and bars, the labelling protocol (the writer's and labeller's instructions, the photo rubric) and the set
manifests (the phrase bank; the photo list with each file's SHA-256 and its labels). A held-out score is refused while
anything frozen differs, and a held-out split is scored once: the second attempt is refused.

  python -m app.eval.prereg_rooms freeze --group rooms_text|rooms_photo    (written once per group)
  python -m app.eval.prereg_rooms verify                                    what changed since, per group
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from app.config import settings

ROOT = Path(__file__).resolve().parents[2]  # backend/
EVAL = settings.data_dir / "eval"
ROOMS_DIR = EVAL / "rooms"
SCORED = ROOMS_DIR / "heldout_scored.json"
WORDS = ["app/services/rooms/__init__.py", "app/services/rooms/adj_side.py", "app/services/rooms/align.py",
         "app/services/rooms/est_side.py", "app/services/rooms/ledger.py", "app/services/rooms/checks.py",
         "app/services/billing.py", "app/services/descriptions.py", "app/services/rules/estimate.py",
         "app/services/disc.py", "app/vision/photo_claims.py", "app/money.py"]
FILES = {
    # D1-D4 word paths on the synthetic room ledgers (app/eval/rooms_text.py)
    "rooms_text": [*WORDS, "app/eval/rooms_text.py", "app/eval/prereg_rooms.py", "data/eval/rooms/text_bank.json",
                   "data/eval/rooms/keys/seen_held.json"],
    # the photo paths: the reader, its model call, the D2 count and D1/D4 condition decisions, the labelled sets
    "rooms_photo": ["app/vision/tasks/room_photo.py", "app/vision/tasks/photo.py", "app/vision/document.py",
                    "app/vision/schemas.py", "app/vision/providers/__init__.py", "app/vision/providers/llamacpp.py",
                    "app/vision/providers/ollama.py", "app/services/rooms/photo_room.py", "app/eval/rooms_photo.py",
                    "app/eval/prereg_rooms.py", "data/eval/rooms/photo_manifest.json",
                    "data/eval/rooms/photo_labels.json"],
}
SETTINGS = {"rooms_text": ("rooms",), "rooms_photo": ("rooms", "room_photo", "model_room_photo")}
# plan part 7: precision >= 0.90 with a Wilson 95% lower bound >= 0.80; "fits" flagged <= 2%; "unseen" flagged <=
# max(1, 5%); about 70 flags are needed for the bound at 0.90, and a check without enough stays shadow
BARS = {"precision": 0.90, "wilson_low": 0.80, "fits_flagged_max": 0.02, "unseen_flagged_max_share": 0.05,
        "unseen_flagged_max_n": 1}


def out(group: str) -> Path:
    return EVAL / f"prereg_rooms_{group}.json"


def sha(rel: str) -> str:
    p = ROOT / rel
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "missing"


def _text_sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def snapshot(group: str) -> dict:
    d = {"files": {f: sha(f) for f in FILES[group]}, "settings": {k: getattr(settings, k) for k in SETTINGS[group]},
         "bars": BARS}
    if group == "rooms_text":
        from app.eval import rooms_text as t

        d["rooms_text"] = {
            "protocol": {**{f"{r}_{s}": _text_sha(t.prompt(r, s)) for r in ("writer", "labeller") for s in ("E", "R")},
                         **{f"{n}_{r}_{x['side']}": _text_sha(t.prompt(r, x["side"], rnd=n, only=x["only"],
                                                                       variants=x["variants"]))
                            for n, x in t.ROUNDS.items() for r in ("writer", "labeller")}},
            "rounds": t.ROUNDS, "recipes": t.RECIPES, "seed": t.SEED,
            "flag": "the check's own finding in the target room; a pair a live rule raises (EST.X01, EST.duplicate) is "
                    "that rule's (plan D3: never flagged twice), counted beside the check",
            "passes_if": "per check: precision >= 0.90 and Wilson low >= 0.80 (the word paths go live only after the "
                         "dry run on every stored claim and the user's OK; this score is reported beside it)"}
    else:
        from app.eval import rooms_photo as rph
        from app.vision.tasks import room_photo as rp

        model = settings.model_room_photo
        d["rooms_photo"] = {
            "model": model, "prompt_sha": rp.prompt_sha(model), "version": rp.VERSION,
            "prompt_version": rp.PROMPT_VERSION, "side": rp.SIDE, "predict": rp.PREDICT,
            "same_point": rp.SAME_POINT, "same_fixture": rp.SAME_FIXTURE, "rubric": rp.RUBRIC,
            "label_protocol_sha": _text_sha(rph.label_prompt()), "pairs": rph.PAIRS,
            "passes_if": rph.PASSES_IF}
    return d


def freeze(group: str) -> dict:
    f = out(group)
    if f.exists():
        sys.exit(f"{f} exists: a pre-registration is written once")
    d = {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "group": group, **snapshot(group)}
    f.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    return d


def verify(group: str) -> list[str] | None:
    """What differs from the frozen state of one group (None: not frozen yet)."""
    f = out(group)
    if not f.exists():
        return None
    d = json.loads(f.read_text(encoding="utf-8"))
    now = json.loads(json.dumps(snapshot(group), default=str))
    bad = [f"{p} changed" for p, h in d["files"].items() if now["files"].get(p) != h]
    bad += [f"setting {k}: {now['settings'].get(k)!r}, frozen {v!r}" for k, v in d["settings"].items()
            if now["settings"].get(k) != v]
    for k, v in d.get(group, {}).items():
        if now[group].get(k) != v:
            bad.append(f"{group}.{k} differs")
    if now["bars"] != d["bars"]:
        bad.append("bars differ")
    return bad


def scored() -> dict:
    return json.loads(SCORED.read_text(encoding="utf-8")) if SCORED.exists() else {}


def guard(group: str) -> None:
    """Refuse a held-out score: not frozen, anything changed since the freeze, or already scored once."""
    bad = verify(group)
    if bad is None:
        sys.exit(f"{group}: not frozen. Run python -m app.eval.prereg_rooms freeze --group {group} first")
    if bad:
        sys.exit(f"{group}: changed since the freeze: " + "; ".join(bad))
    if group in scored():
        sys.exit(f"{group}: the held-out split was already scored at {scored()[group]} (scored once)")


def mark_scored(group: str) -> None:
    s = scored()
    s[group] = time.strftime("%Y-%m-%d %H:%M:%S %z")
    SCORED.parent.mkdir(parents=True, exist_ok=True)
    SCORED.write_text(json.dumps(s, indent=1), encoding="utf-8")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["freeze", "verify"])
    ap.add_argument("--group", choices=list(FILES))
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "freeze":
        if not a.group:
            sys.exit("--group is required")
        d = freeze(a.group)
        print(f"frozen {d['frozen_at']} -> {out(a.group)}")
        return
    for g in FILES:
        bad = verify(g)
        state = "not frozen yet" if bad is None else "unchanged" if not bad else "; ".join(bad)
        print(f"{g}: {state}" + (f" (held-out scored {scored()[g]})" if g in scored() else ""))


if __name__ == "__main__":
    main()
