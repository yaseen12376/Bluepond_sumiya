"""Pre-registration of the 1 Dec held-out scoring (docs/scope_v1/prereg.md).

Before the 1 Dec photos were downloaded, this froze what decides a held-out score: the code files (by SHA-256), the
model settings, the thresholds of claims-v2 rung C4 exactly as scored on 30 Nov, and scope-v1's fitting grid and bars.
A held-out score (claims-v2 on the scope or held split; scope-v1 on its held-out photos) is refused while anything
frozen differs, so nothing can be tuned after the new photos are seen. scope-v1's eval reads its grid and bars from the
frozen file, not from its own code.

  python -m app.eval.prereg freeze     write data/eval/prereg_1dec.json (refuses to overwrite one)
  python -m app.eval.prereg verify     what changed since, per group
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
OUT = settings.data_dir / "eval" / "prereg_1dec.json"
C4 = "C4 + second model"
PHOTO_READ = ["app/vision/tasks/photo_v5.py", "app/vision/panels.py", "app/vision/tasks/photo.py", "app/vision/document.py",
              "app/vision/providers/ollama.py"]
FILES = {
    # rung C4 of the claims-v2 ladder, as scored on 30 Nov (eval/claim_check.py with thresholds_fit.json)
    "claims_v2_c4": ["app/vision/claim_check.py", "app/vision/claim_reader.py", "app/eval/claim_check.py",
                     "app/services/evidence.py", "data/eval/claim_check/thresholds_fit.json", *PHOTO_READ,
                     "app/eval/prereg.py"],
    # scope-v1 (EVD.scope_photo): the rule, the item box read, the text side, the photo reading whose boxes it measures
    "scope_v1": ["app/services/scope_photo.py", "app/vision/tasks/item_box.py", "app/services/descriptions.py",
                 "app/vision/photo_claims.py", *PHOTO_READ, "app/eval/prereg.py"],
}
SETTINGS = ("model_photo", "photo_quick_model", "photo_second_model", "model_claims", "model_claims_second", "model_seed",
            "photo_panels", "photo_water_check")
# scope-v1's fit on dev photos: each key lists its strictest value first (a lower SCOPE_SMALL or a higher SCOPE_BIG
# raises fewer flags), so ties keep the stricter setting. PRIOR: the values scope-v1 was built with, scored when no grid
# setting passes on dev.
SCOPE_GRID = {"small": [0.05, 0.10, 0.15, 0.20, 0.25], "big": [0.7, 0.6, 0.5, 0.4]}
SCOPE_PRIOR = {"small": 0.15, "big": 0.5}
LABELS = {"smaller": "the photo shows the whole item, and clearly less damage on it than the text asks for",
          "larger": "the photo shows the whole item, and clearly more damage on it than the text says",
          "fits": "the photo shows the whole item, and its damage agrees with the amount the text states",
          "unseen": "the photo cannot settle it: the item is not in frame, only part of it is, or it is too small to judge"}
BARS = {"precision": 0.9, "wilson_low": 0.8, "fits_flagged_max": 0.02, "unseen_flagged_max_share": 0.05}


def sha(rel: str) -> str:
    p = ROOT / rel
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "missing"


def snapshot() -> dict:
    from app.eval import claim_check as e
    from app.services import scope_photo as sp
    from app.vision.tasks import item_box as ib

    th, rungs = e.load_th(ROOT / "data/eval/claim_check/thresholds_fit.json")
    over = e.LADDER[C4][1]
    new = ROOT / "seed" / "photos_scope"
    return {
        "files": {g: {f: sha(f) for f in fs} for g, fs in FILES.items()},
        "settings": {k: getattr(settings, k) for k in SETTINGS},
        "claims_v2_c4": {
            "rung": C4, "layers": over, "thresholds": {**th, **over, **rungs[C4]}, "code_versions": e.code_versions(),
            "passes_if": "C4 flag precision >= 0.90 on the new photos alone (split scope), and gates_pass on the 30 Nov "
                         "test photos and the new photos pooled (split held): precision >= 0.90, Wilson low >= 0.80, "
                         "true texts flagged <= 2%, not-checkable texts never flagged, unseen texts flagged <= 5%"},
        "scope_v1": {
            "version": sp.VERSION, "item_prompt": ib.PROMPT_VERSION, "needs_a_box": sp.NEEDS_A_BOX, "grid": SCOPE_GRID,
            "prior": SCOPE_PRIOR, "labels": LABELS, "bars": BARS,
            "dev": "app.eval.photo_texts.PHOTOS (the photos claims-v2 was tuned on)",
            "held_out": "app.eval.photo_texts_test.PHOTOS (30 Nov) and app.eval.photo_texts_scope.PHOTOS (1 Dec)",
            "fit": "on dev: among the grid settings that pass the bars, the most right flags; ties: fewer wrong flags, "
                   "then the stricter setting (earlier in the grid). None passing: the prior. Held-out scored once.",
            "photo_readings": "photo-v5 readings cached in data/eval/claim_check/v5.json (dev and 30 Nov photos read on "
                              "28 Nov; the 1 Dec photos read by today's code); a cached photo that today's panel step "
                              "would split is read again first"},
        "new_photos_on_disk": sorted(p.name for p in new.glob("*.jpg")) if new.exists() else [],
    }


def freeze() -> dict:
    if OUT.exists():
        sys.exit(f"{OUT} exists: a pre-registration is written once")
    d = {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), **snapshot()}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    return d


def frozen() -> dict:
    if not OUT.exists():
        sys.exit(f"no pre-registration at {OUT}: run python -m app.eval.prereg freeze before any new photo is seen")
    return json.loads(OUT.read_text(encoding="utf-8"))


def verify(group: str) -> list[str]:
    """What differs from the frozen state for one group: its files, and the model settings."""
    d = frozen()
    bad = [f"{f} changed" for f, h in d["files"][group].items() if sha(f) != h]
    bad += [f"setting {k}: {v!r}, frozen {d['settings'][k]!r}" for k in SETTINGS
            if (v := getattr(settings, k)) != d["settings"].get(k)]
    if group == "claims_v2_c4":
        from app.eval import claim_check as e

        th, rungs = e.load_th(ROOT / "data/eval/claim_check/thresholds_fit.json")
        now = json.loads(json.dumps({**th, **e.LADDER[C4][1], **rungs[C4]}, default=str))
        if now != d["claims_v2_c4"]["thresholds"]:
            bad.append("C4 thresholds differ")
    return bad


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["freeze", "verify"])
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "freeze":
        d = freeze()
        print(f"frozen {d['frozen_at']} -> {OUT}")
        print("C4 thresholds:", json.dumps({k: d["claims_v2_c4"]["thresholds"][k] for k in
                                            ("vis", "flag_v3", "flag_v2", "abs_flag_v3", "crop_flag_v3", "second_flag_v3")}))
        print("new photos on disk at freeze:", len(d["new_photos_on_disk"]))
        return
    for g in FILES:
        bad = verify(g)
        print(f"{g}: {'unchanged' if not bad else '; '.join(bad)}")


if __name__ == "__main__":
    main()
