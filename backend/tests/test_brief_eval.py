"""A1 test 4's synthetic claims and code checks (app/eval/brief.py): no model is called."""
from __future__ import annotations

import json
from collections import Counter

from app.eval import brief
from app.services import insights as ins


def test_the_claims_cover_each_lead_and_strip_the_incomplete_arm():
    s = brief.make_sets()
    assert brief.make_sets() == s  # seeded
    assert Counter(x["facts"]["complete"]["top"][0]["severity"] for x in s) == {"blocker": 10, "high": 10, "medium": 10}
    for x in s:
        f = x["facts"]["incomplete"]
        assert f["low_or_info"] == 0 and not any(f[k] for k in ("estimate_flags_total", "invoice_flags_total",
                                                                 "unverified_payments_total"))
        assert all(t["next_step"] is None and t["amount"] is None for t in f["top"])


def test_the_apps_own_template_passes_the_code_checks():
    for x in brief.make_sets():
        f = x["facts"]["complete"]
        c = brief.code_checks(ins.template(f), f)
        assert c["check_ok"] and c["count_ok"] and c["money_ok"], (x["id"], ins.template(f))


def test_code_checks_catch_a_wrong_count_a_missing_total_and_an_invented_number():
    f = {"groups_open": 3, "blockers": 2, "high": 1, "medium": 0, "low_or_info": 0,
         "estimate_flags_total": "$5,848.68", "invoice_flags_total": None, "unverified_payments_total": None,
         "top": [{"severity": "blocker", "stage": "Initial Claim Review", "headline": "4 required documents are missing",
                  "items": 4, "amount": None, "next_step": "Request the missing documents."}]}
    good = "2 blockers stop this claim, led by 4 required documents missing. Flags put $5,848.68 up for review."
    assert brief.code_checks(good, f)["count_ok"] and brief.code_checks(good, f)["money_ok"]
    assert not brief.code_checks(good.replace("2 blockers", "5 blockers"), f)["hard_ok"]  # 5 is no fact
    assert not brief.code_checks(good.replace("2 blockers", "One blocker"), f)["count_ok"]
    assert not brief.code_checks(good.replace(" Flags put $5,848.68 up for review.", " Review the estimate."), f)["money_ok"]
    # a count is not required (the app's prompt never asks for it); a wrong one, in digits or words, is caught
    assert brief.code_checks("Missing documents stop this claim. Request them.", f)["count_ok"]
    assert not brief.code_checks("Two blockers and 2 high groups remain. Request the documents.", f)["count_ok"]
    assert brief.code_checks("Someone must act: two blockers remain. Request the documents.", f)["count_ok"]


def test_the_second_look_keeps_only_confirmed_findings(tmp_path, monkeypatch):
    monkeypatch.setattr(brief, "OUT", tmp_path)
    first = [{"id": "J0000", "lead_named": True, "next_step": True, "invented": ["a", "b"], "promoted": True},
             {"id": "J0001", "lead_named": True, "next_step": None, "invented": ["c"], "promoted": False}]
    (tmp_path / "judge_1200_1of1.jsonl").write_text("".join(json.dumps(x) + "\n" for x in first), encoding="utf-8")
    (tmp_path / "verify_1210.jsonl").write_text(
        json.dumps({"id": "J0000", "invented_confirmed": ["b"], "promoted_confirmed": False}) + "\n", encoding="utf-8")
    j = brief._judged()
    assert j["J0000"]["invented"] == ["b"] and j["J0000"]["invented_first"] == ["a", "b"] and not j["J0000"]["promoted"]
    assert j["J0001"]["invented"] == ["c"]  # not checked yet: the first judge's finding stands
    assert brief._judged(raw=True)["J0000"]["invented"] == ["a", "b"]
    p = brief.judge_prompt("verify_in_1210.json")
    assert "invented_confirmed" in p and "verify_1210.jsonl" in p and "judge_1200" not in p
    assert "judge_1200_1of1.jsonl" in brief.judge_prompt("judge_in_1200_1of1.json")
