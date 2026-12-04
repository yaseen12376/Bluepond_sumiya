"""Grouped AI Insights (services/insights.py): one ranked card per stage and rule family with its count and the money at
stake, short headlines, each review note once, and a Bottom line the fast model writes from the cards' facts only (a
number the facts do not hold, or a forbidden claim, keeps the template)."""
from __future__ import annotations

from decimal import Decimal as D

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import AIOutput, Claim, Job
from app.services import insights as ins
from app.vision.providers import ollama
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build3 import build_claim


@pytest.fixture(autouse=True, scope="module")
def _demo_claims():
    """These claims are built from the demo's ground truth (build_claim), so the made-up demo price list checks them
    as it checks the seeded demo claim (settings.demo_claims; on any other claim only public records check a price)."""
    from app.config import settings

    old = settings.demo_claims
    settings.demo_claims = old | {"CLM-INS1", "CLM-INS2", "CLM-INS3"}
    yield
    settings.demo_claims = old


def _answer(text: str, calls: list):
    def chat_json(self, *, model, system, prompt, schema, images=None, **kw):
        calls.append(prompt)
        return {"bottom_line": text}, {"model": model, "latency_s": 0.1, "prompt_tokens": 10, "output_tokens": 10}
    return chat_json


def test_cards_group_rank_and_total_the_demo_claim(client):  # noqa: F811
    build_claim(client, "CLM-INS1")
    cards = client.get("/api/claims/CLM-INS1/insights").json()
    assert isinstance(cards, list) and cards
    by = {c["code"]: c for c in cards}
    # one card per rule family, the planted leakage exact, money summed on the server as Decimal strings
    assert {k: by[k]["amount"] for k in ("FIN.quantity", "FIN.price", "FIN.duplicate", "FIN.out_of_scope")} == {
        "FIN.quantity": "5000.00", "FIN.price": "3500.00", "FIN.duplicate": "2000.00", "FIN.out_of_scope": "2000.00"}
    assert by["EST.price"]["amount"] == "1350.00" and by["EST.out_of_scope"]["amount"] == "3500.00"
    assert len({c["id"] for c in cards}) == len(cards)
    # ranked by severity, then money at stake
    ranks = [ins.RANK[c["severity"]] for c in cards]
    assert ranks == sorted(ranks)
    for a, b in zip(cards, cards[1:]):
        if a["severity"] == b["severity"]:
            assert abs(D(a["amount"] or 0)) >= abs(D(b["amount"] or 0))
    # short headlines, one evidence line, one next step, sources
    for c in cards:
        assert len(c["headline"].rstrip("…").split()) <= ins.HEADLINE_WORDS, c["headline"]
        assert c["evidence"] and "\n" not in c["evidence"] and len(c["evidence"]) <= ins.EVIDENCE_CHARS + 60
        assert c["next_step"].endswith(".") and c["count"] >= 1
        assert "not a saving" not in c["evidence"] and "not a finding of" not in c["evidence"]  # notes are listed once
        # the lead item's status, so a one-item card decided on the Brief can be put back as it was (calm review)
        assert c["kind"] == "photo" or c["status"] in ("open", "under_review")
    assert sum(c["top"] for c in cards) == min(len(cards), ins.TOP_MAX) or sum(c["top"] for c in cards) >= ins.TOP_MIN
    s = client.get("/api/claims/CLM-INS1/insights/summary").json()
    assert s["total_groups"] == len(cards) and s["raw"] >= len(cards) and s["shown"] == sum(c["top"] for c in cards)
    assert len(s["notes"]) == len(set(s["notes"])) and any("not a saving" in n for n in s["notes"])


def test_bottom_line_template_then_model_then_cache(client, monkeypatch):  # noqa: F811
    build_claim(client, "CLM-INS2")
    s = client.get("/api/claims/CLM-INS2/insights/summary").json()["bottom_line"]
    assert s["source"] == "template" and s["pending"] and s["job"] == "queued" and 1 <= s["text"].count(".")
    assert "up for review" in s["text"] and "saving" not in s["text"]  # the leakage note is listed once, under the cards
    with SessionLocal() as db:
        jobs = db.scalars(select(Job).where(Job.claim_id == "CLM-INS2", Job.kind == ins.KIND)).all()
        assert len(jobs) == 1 and jobs[0].lane == "gpu" and jobs[0].priority == ins.PRIORITY
    # asking again does not queue a second job
    client.get("/api/claims/CLM-INS2/insights/summary")
    with SessionLocal() as db:
        assert len(db.scalars(select(Job).where(Job.claim_id == "CLM-INS2", Job.kind == ins.KIND)).all()) == 1
        b = ins.build(db, db.get(Claim, "CLM-INS2"))
        f = b["facts"]
    good = (f"Invoice flags put {f['invoice_flags_total']} up for review across {f['groups_open']} open groups. "
            f"Start with the {f['top'][0]['headline'][:1].lower()}{f['top'][0]['headline'][1:]}.")
    calls: list = []
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _answer(good, calls))
    with SessionLocal() as db:
        job = db.scalars(select(Job).where(Job.claim_id == "CLM-INS2", Job.kind == ins.KIND)).one()
        ins.bottom_line_job(db, job)
        db.commit()
        ins.bottom_line_job(db, job)  # same facts: the stored answer is reused, the model is not asked again
        db.commit()
    assert len(calls) == 1 and '"invoice_flags_total"' in calls[0]
    s = client.get("/api/claims/CLM-INS2/insights/summary").json()["bottom_line"]
    assert s["source"] == "ai" and s["text"] == good and not s["pending"] and s["template"]
    with SessionLocal() as db:
        o = db.get(AIOutput, s["output_id"])
        assert o.output_type == "summary" and o.content["check"]["ok"] and o.model_metadata["prompt_version"] == ins.VERSION
        assert o.source_refs and o.review_status == "unreviewed"


def test_the_numbers_check_and_forbidden_claims_keep_the_template():
    f = {"groups_open": 3, "blockers": 0, "high": 1, "medium": 2, "low_or_info": 0, "estimate_flags_total": "$7,550.00",
         "invoice_flags_total": "$12,500.00", "unverified_payments_total": None,
         "top": [{"severity": "high", "stage": "Invoices & Financials", "headline": "INV-1002 may duplicate INV-1001",
                  "items": 1, "amount": "$2,000.00", "next_step": "Review each flagged invoice charge."}]}
    nxt = " Start with INV-1002, which may duplicate INV-1001."
    assert ins.check("Invoices put $12,500.00 up for review." + nxt, f)["ok"]
    bad = ins.check("Invoices put $13,000.00 up for review." + nxt, f)
    assert not bad["ok"] and bad["unknown_numbers"] == ["13000.00"]
    assert not ins.check("This looks like fraud by the contractor; 3 groups are open." + nxt, f)["ok"]
    assert not ins.check("The claim saved $12,500.00 so far." + nxt, f)["ok"]
    assert ins.check("None of the $12,500.00 is a saving until a reviewer confirms it." + nxt, f)["ok"]
    # 2-3 sentences
    assert not ins.check("Invoices put $12,500.00 up for review.", f)["ok"]
    assert not ins.check("One. Two. Three. Four sentences is too many for 3 groups.", f)["ok"]
    # numbers written as words are checked like digits; a magnitude word cannot be checked at all
    assert ins.check("Three groups are open for review." + nxt, f)["ok"]
    four = ins.check("Four groups are open for review." + nxt, f)
    assert not four["ok"] and four["unknown_numbers"] == ["4"]
    assert ins.check("No one has reviewed the $12,500.00 yet." + nxt, f)["ok"]  # "no one" is not a count
    assert not ins.check("About $12.5k is up for review." + nxt, f)["ok"]
    assert not ins.check("Thousands of dollars are up for review." + nxt, f)["ok"]
    # every date must be one the facts hold, in whatever format it is written
    late = ins.check("The loss on March 5, 2026 needs a look." + nxt, f)
    assert not late["ok"] and late["unknown_dates"]
    dated = {**f, "top": f["top"] + [{**f["top"][0], "headline": "Loss date 2026-03-05 is before the policy term"}]}
    for s in ("The loss on March 5, 2026 needs a look.", "The loss on 5 March needs a look.",
              "The loss on 03/05/2026 needs a look.", "The loss on 2026-03-05 needs a look."):
        assert ins.check(s + nxt, dated)["ok"], s
    assert not ins.check("The loss on April 5, 2026 needs a look." + nxt, dated)["ok"]
    assert ins.dates("Omar 5 left; the stock was summary 3 lines") == set()  # month names only as whole words
    t = ins.template(f)
    assert ins.check(t, f)["ok"] and t.startswith("No blockers; 1 high-severity group leads the review")
    assert "saving" not in t and t.count(".") >= 2


def test_a_failed_check_is_kept_for_audit_but_never_shown(client, monkeypatch):  # noqa: F811
    build_claim(client, "CLM-INS3")
    client.get("/api/claims/CLM-INS3/insights/summary")
    monkeypatch.setattr(ollama.OllamaProvider, "chat_json", _answer("Leakage of $99,999.00 was found and saved.", []))
    with SessionLocal() as db:
        job = db.scalars(select(Job).where(Job.claim_id == "CLM-INS3", Job.kind == ins.KIND)).one()
        ins.bottom_line_job(db, job)
        db.commit()
        o = db.scalars(select(AIOutput).where(AIOutput.claim_id == "CLM-INS3", AIOutput.output_type == "summary")).one()
        assert not o.content["check"]["ok"] and "99999.00" in o.content["check"]["unknown_numbers"]
    s = client.get("/api/claims/CLM-INS3/insights/summary").json()["bottom_line"]
    assert s["source"] == "template" and not s["pending"] and "99,999" not in s["text"]


def test_headlines_cap_long_titles_and_group_families():
    assert ins.family("DOC.missing.policy") == "DOC.missing" and ins.family("ADJ.contradiction.cause") == "ADJ.contradiction"
    assert ins.family("EST.duplicate") == "EST.duplicate" and ins.family("ICR.fnol_received") == "ICR.fnol_received"
    long = " ".join(f"w{i}" for i in range(20))
    assert ins.words(long).endswith("…") and len(ins.words(long).rstrip("…").split()) == ins.HEADLINE_WORDS
    assert ins.first_sentence("Lines total $1.00. Potential leakage for review; it is not a saving until a reviewer "
                              "confirms it.") == "Lines total $1.00."


def test_login_is_required(client):  # noqa: F811
    client.cookies.clear()
    assert client.get("/api/claims/CLM-INS1/insights/summary").status_code == 401
    login(client, "sam")
