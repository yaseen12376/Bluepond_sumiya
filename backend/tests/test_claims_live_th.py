"""The app's claims-v2 thresholds are rung C4's, exactly as pre-registered on 1 Dec 2026 and passed on the held-out
photos (HANDOFF 47: 30 of 31 flags right on the 30 Nov and 1 Dec photos, Wilson low 0.838)."""
import json
from pathlib import Path

import pytest

from app.services import claims_check as ccs
from app.vision import claim_check as cc

PREREG = Path(__file__).resolve().parents[1] / "data" / "eval" / "prereg_1dec.json"
META = ("version", "layers", "fitted_with")  # what a thresholds file records about its fit; settle_claim never reads it


def test_the_app_runs_c4_exactly_as_it_was_scored():
    if not PREREG.exists():
        pytest.skip("no pre-registration record on this machine (data/eval is not in git)")
    c4 = json.loads(PREREG.read_text(encoding="utf-8"))["claims_v2_c4"]
    assert c4["rung"] == "C4 + second model"
    want = {k: v for k, v in c4["thresholds"].items() if k not in META}
    assert {k: v for k, v in ccs.TH.items() if k not in META} == want


def test_c4_layers_and_its_own_version():
    th = ccs.TH
    assert th["require_crop"] is True and th["require_second"] is True and th["use_v5"] is False
    assert th["abs_require_second"] is True and th["collect_second"] is True  # never turned off by a fit
    assert th["version"] == "t2-c4" != cc.TH["version"]  # stored with every verdict, so the re-check is told apart
    assert cc.TH["use_v5"] is True  # the tested check module itself is unchanged
