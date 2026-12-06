"""PRD v2.1 §8 Initial Claim Review: the §8.2 checks, the §8.5 disposition and the disposition endpoint. Synthetic data."""
from __future__ import annotations

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AIOutput, AuditEvent, Claim, Document, Finding, RuleCheck
from app.services.rules import initial as I
from app.services.rules import run_all
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _field, _row

POLICY = {"policy_number": "PRP-1", "named_insured": "Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental", "period_start": "2025-10-01",
          "period_end": "2026-09-30", "deductible": "$5,000", "deductible_water": "$10,000", "participation_pct": "50%",
          "business_income": "Limit $1,250,000"}


def _scenario(client, cid, *, dol="2026-03-05", insured="Elmwood Medical Suites LLC", addr="455 Elm Street, Unit 2, Chicago, IL 60614",
              policy=None, sov_units=("1",), endorsement=None, cause="Escape of water: burst supply pipe above ceiling"):
    login(client, "sam")
    client.post("/api/claims", json={"id": cid, "insured_name": insured, "loss_date": dol})
    with SessionLocal() as db:
        fn, po = _doc(db, cid, "fnol", "fnol.pdf"), _doc(db, cid, "policy", "policy.pdf")
        sv = _doc(db, cid, "sov", "sov.pdf")
        en = _doc(db, cid, "endorsement", "end.pdf") if endorsement else None
        db.flush()
        for k, v, kind in [("insured_name", insured, "text"), ("date_of_loss", dol, "date"), ("property_address", addr, "text"),
                           ("cause_of_loss", cause, "text"), ("loss_type", "water", "text")]:
            _field(db, fn, "initial_review", k, v, kind)
        for k, v in (policy or POLICY).items():
            _field(db, po, "initial_review", k, v, "date" if k.startswith("period") else "text")
        _row(db, po, "initial_review", "clauses", 1, {"ref": "B.1.g", "title": "Water Exclusions",
                                                      "summary": "We will not pay for flood, surface water or water backing up from a sewer."})
        _row(db, po, "initial_review", "clauses", 2, {"ref": "WD-01", "title": "ENDORSEMENT WD-01 - WATER DAMAGE",
                                                      "summary": "Covers the sudden and accidental discharge of water from a plumbing system."})
        for n, u in enumerate(sov_units, 1):
            _row(db, sv, "initial_review", "locations", n, {"location_no": str(n), "address": f"455 Elm Street, Unit {u}", "city": "Chicago",
                                                             "state": "IL", "zip": "60614", "bi_value": "1,000"})
        if en:
            for k, v in endorsement.items():
                _field(db, en, "initial_review", k, v, "date" if k == "effective_date" else "text")
        db.commit()
    return cid


def _eval(cid):
    with SessionLocal() as db:
        return I.evaluate(db, db.get(Claim, cid))


def _by(res):
    return {(c["code"] + (f"[{c['key']}]" if c["key"] else "")): c for c in res["checks"]}


END03 = {"endorsement_number": "END-03", "effective_date": "2026-06-01", "change_summary": "Adds Location 2 to the schedule of locations",
         "location_address": "455 Elm Street, Unit 2, Chicago, IL 60614"}


def test_names_and_addresses_normalise():
    assert I.compare_names("Acme Holdings, L.L.C.", "ACME HOLDINGS LLC")["kind"] == "exact"
    assert I.compare_names("Elmwood Medical Suites LLC", "Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental")["kind"] == "dba"
    assert I.compare_names("Elmwood Dental", "Elmwood Medical Suites LLC d/b/a Elmwood Dental")["kind"] == "alias"
    assert I.compare_names("Riverside Retail LLC", "Harbor Freight Partners Inc")["kind"] == "none"
    a, b = I.addr_key("455 Elm St., Unit 2, Chicago, IL 60614"), I.addr_key("455 Elm Street #2, Chicago IL")
    assert I.loc_match(a, b) == "full" and I.loc_match(a, I.addr_key("455 Elm Street, Unit 1, Chicago")) == "unit_mismatch"
    assert I.loc_match(a, I.addr_key("455 Elm Street, Chicago")) == "unit_unspecified" and I.loc_match(a, I.addr_key("12 Oak Avenue")) == "none"


def test_alias_review_near_expiry_and_endorsement_resolves_the_sov_location(client):  # noqa: F811
    cid = _scenario(client, "CLM-ICR1", dol="2026-09-18", endorsement=END03)
    res = _eval(cid)
    ck = _by(res)
    assert ck["ICR.insured_name"]["outcome"] == "review"  # an alias / d/b/a is a Review, never a Flag
    assert ck["ICR.dol_term"]["outcome"] == "pass" and "time zone" in ck["ICR.dol_term"]["reason"]
    assert ck["ICR.timing_expiry"]["outcome"] == "review" and ck["ICR.timing_inception"]["outcome"] == "pass"
    sov = ck["ICR.sov_location"]  # Unit 2 is not on the SOV until END-03 adds it, effective before the loss
    assert sov["outcome"] == "pass" and sov["extra"]["resolved_by"] == "END-03"
    end = next(c for k, c in ck.items() if k.startswith("ICR.endorsement["))
    assert end["outcome"] == "review" and "added" in end["extra"]["after"].lower() and end["extra"]["before"]
    assert ck["ICR.deductible"]["outcome"] == "pass" and ck["ICR.deductible"]["value"] == "$10,000"  # water, not the $5,000 general
    assert ck["ICR.participation"]["value"] == "50%" and res["header"]["participation"]["percent"] == "50"
    assert ck["ICR.business_income"]["outcome"] == "na"
    assert "Business" not in str(res["header"]) and res["disposition"] == "needs_review"
    assert not any(c["outcome"] == "flag" for c in res["checks"])


def test_dol_outside_term_is_an_ineligible_candidate_and_ledger_has_every_row(client):  # noqa: F811
    cid = _scenario(client, "CLM-ICR2", dol="2026-11-02", endorsement=None)
    res = _eval(cid)
    dol = _by(res)["ICR.dol_term"]
    assert dol["outcome"] == "flag" and dol["refs"] and "2025-10-01 to 2026-09-30" in dol["reason"]
    assert res["disposition"] == "ineligible_candidate" and "outside the policy period" in res["disposition_reason"]
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
        c = db.get(Claim, cid)
        assert c.disposition == "ineligible_candidate" and c.disposition_by is None
        rows = {r.check_id: r for r in db.scalars(select(RuleCheck).where(RuleCheck.claim_id == cid))}
        f = db.scalars(select(Finding).where(Finding.claim_id == cid, Finding.code == "ICR.dol_term")).one()
        assert f.source_refs and f.data["rule_version"] == I.ICR_RULE_VERSION and f.data["config_version"] == I.CONFIG_VERSION
    assert {"ICR.insured_name", "ICR.dol_term", "ICR.sov_location", "ICR.deductible", "ICR.participation", "ICR.business_income"} <= set(rows)
    assert rows["ICR.dol_term"].outcome == "flag" and rows["ICR.timing_inception"].outcome == "na"


def test_near_inception_is_a_review_never_a_flag(client):  # noqa: F811
    cid = _scenario(client, "CLM-ICR3", dol="2025-10-20", insured="Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental",
                    addr="455 Elm Street, Unit 1, Chicago, IL 60614")
    res = _eval(cid)
    ck = _by(res)
    assert ck["ICR.timing_inception"]["outcome"] == "review" and ck["ICR.timing_expiry"]["outcome"] == "pass"
    assert ck["ICR.insured_name"]["outcome"] == "pass" and ck["ICR.sov_location"]["outcome"] == "pass"
    assert not any(c["outcome"] == "flag" for c in res["checks"]) and res["disposition"] == "needs_review"


def test_all_clear_is_eligible_and_unresolved_location_is_flagged(client):  # noqa: F811
    cid = _scenario(client, "CLM-ICR4", dol="2026-03-05", insured="Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental",
                    addr="455 Elm Street, Unit 1, Chicago, IL 60614")
    res = _eval(cid)
    assert res["disposition"] == "eligible" and all(c["outcome"] in ("pass", "na") for c in res["checks"])
    cid = _scenario(client, "CLM-ICR5", dol="2026-03-05", insured="Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental")
    res = _eval(cid)  # Unit 2 with no endorsement
    assert _by(res)["ICR.sov_location"]["outcome"] == "flag" and res["disposition"] == "ineligible_candidate"
    cid = _scenario(client, "CLM-ICR6", dol="2026-03-05", insured="Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental",
                    endorsement={**END03, "effective_date": "2026-06-01"})  # the endorsement comes after the loss
    assert _by(_eval(cid))["ICR.sov_location"]["outcome"] == "flag"


def test_unknown_deductible_is_a_review_never_assumed(client):  # noqa: F811
    pol = {k: v for k, v in POLICY.items() if not k.startswith("deductible")}
    cid = _scenario(client, "CLM-ICR7", policy=pol, insured="Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental",
                    addr="455 Elm Street, Unit 1, Chicago, IL 60614")
    ded = _by(_eval(cid))["ICR.deductible"]
    assert ded["outcome"] == "review" and ded["value"] is None and "None is assumed" in ded["reason"]


def test_disposition_endpoint_is_audited_and_the_rules_then_leave_it(client):  # noqa: F811
    cid = _scenario(client, "CLM-ICR8", dol="2026-11-02")
    with SessionLocal() as db:
        run_all(db, cid)
        db.commit()
    url = f"/api/claims/{cid}/disposition"
    assert client.post(url, json={"disposition": "ineligible_confirmed", "reason": "  "}).status_code == 400
    assert client.post(url, json={"disposition": "maybe", "reason": "x"}).status_code == 400
    assert client.post(url, json={"disposition": "eligible", "reason": "x", "hold_until": "2026-12-01"}).status_code == 400
    r = client.post(url, json={"disposition": "on_hold", "reason": "Waiting for the extension endorsement", "hold_until": "2026-12-15"})
    assert r.status_code == 200 and r.json()["hold_until"] == "2026-12-15" and r.json()["set_by_person"]
    r = client.post(url, json={"disposition": "ineligible_confirmed", "reason": "Loss is after expiry; no extension on file"})
    assert r.status_code == 200 and r.json()["hold_until"] is None
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.claim_id == cid, AuditEvent.action == "claim.disposition_set")
                        .order_by(AuditEvent.id)).all()
        assert len(ev) == 2 and ev[1].reason and ev[1].before["disposition"] == "on_hold"
        assert ev[1].after["machine_proposal"]["disposition"] == "ineligible_candidate" and ev[1].rule_version == I.ICR_RULE_VERSION
        run_all(db, cid)  # re-running the rules does not overwrite a person's decision
        db.commit()
        assert db.get(Claim, cid).disposition == "ineligible_confirmed"
    body = client.get(f"/api/claims/{cid}/icr").json()
    assert body["result"]["label"] == "Ineligible - Rule Confirmed" and body["result"]["set_by_person"] and body["result"]["flags"] >= 1
    assert body["exceptions"][0]["refs"] and "business_income" not in str(body["details"]).lower()
    r = client.post(url, json={"disposition": "auto", "reason": "Back to the rules"})
    assert r.status_code == 200 and r.json()["disposition"] == "ineligible_candidate" and not r.json()["set_by_person"]


def test_peril_flood_is_flagged_and_gradual_seepage_goes_to_review(client):  # noqa: F811
    insured, addr = "Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental", "455 Elm Street, Unit 1, Chicago, IL 60614"
    cid = _scenario(client, "CLM-ICR9", insured=insured, addr=addr, cause="Surface water flood from the street entered the basement")
    p = _by(_eval(cid))["ICR.peril"]
    assert p["outcome"] == "flag" and "B.1.g" in p["reason"] and p["extra"]["ineligible_candidate"]
    cid = _scenario(client, "CLM-ICR10", insured=insured, addr=addr, cause="Long-term leak at a supply line fitting")
    assert _by(_eval(cid))["ICR.peril"]["outcome"] in ("pass", "review")  # never a flag on ambiguous wording


# ---------------------------------------------------------------- ICR-v2.2: where the loss location comes from
MAIL = "88 Harbor Rd, Evanston, IL 60201"
NOT_TAKEN = {"value": None, "raw_value": MAIL, "kind": "text",
             "check": {"status": "missing", "match": 0.0,
                       "note": f"Not taken: \"{MAIL}\" is printed in the «INSURED'S MAILING ADDRESS» box, which is not where the "
                               "property address is printed",
                       "rejected": [{"value": MAIL, "box": "INSURED'S MAILING ADDRESS", "lines": ["p1:L26"],
                                     "refs": [{"page": 1, "bbox": [0.1, 0.3, 0.45, 0.32], "lines": ["p1:L26"]}]}]}}


def _fnol_address(cid, content, claim_addr):
    """The FNOL's loss location reading replaced (synthetic), and the claim record's address set."""
    with SessionLocal() as db:
        o = db.scalars(select(AIOutput).join(Document, Document.id == AIOutput.document_id).where(
            AIOutput.claim_id == cid, AIOutput.key == "property_address", Document.doc_type == "fnol")).one()
        o.content, o.source_refs = content, []
        db.get(Claim, cid).property_address = claim_addr
        db.commit()


def test_loss_location_from_the_claim_record_is_labelled_and_a_match_on_it_is_a_review(client):  # noqa: F811
    cid = _scenario(client, "CLM-ICR20", insured="Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental",
                    addr="455 Elm Street, Unit 1, Chicago, IL 60614")
    res = _eval(cid)
    assert res["header"]["loss_location_from"] == "fnol" and res["header"]["loss_location_note"] is None
    assert _by(res)["ICR.sov_location"]["outcome"] == "pass" and res["header"]["refs"]["loss_location"]
    # the FNOL gives no loss location: the claim record's (here kept as intake read it from the estimate) is used, said so
    _fnol_address(cid, {"value": None, "kind": "text", "check": {"status": "missing", "match": 0.0}},
                  "455 Elm Street, Unit 1, Chicago, IL 60614")
    with SessionLocal() as db:
        est = Document(id="DOC-ICR20E", claim_id=cid, filename="estimate.pdf", sha256="SHA-ICR20E", size=1, kind="pdf",
                       storage_path="x", page_count=1, doc_type="estimate", doc_type_confidence=0.99, status="processed")
        db.add(est)
        db.flush()
        db.add(AIOutput(id="OUT-ICR20P", claim_id=cid, stage_key="intake", document_id=est.id, output_type="intake_prefill",
                        key="property_address", content={"final_value": "455 Elm Street, Unit 1, Chicago, IL 60614", "outcome": "accepted"},
                        source_refs=[{"page": 1, "bbox": [0.12, 0.17, 0.33, 0.19], "lines": ["p1:L6"]}], model_metadata={"provider": "rules"}))
        db.commit()
    res = _eval(cid)
    h, sov = res["header"], _by(res)["ICR.sov_location"]
    assert h["loss_location"] == "455 Elm Street, Unit 1, Chicago, IL 60614" and h["loss_location_from"] == "claim"
    assert h["loss_location_note"] == "From the claim record, not the FNOL"
    assert h["refs"]["loss_location"][0]["document_id"] == "DOC-ICR20E"  # where intake read it
    assert sov["outcome"] == "review" and "claim record" in sov["reason"] and sov["extra"]["loss_location_from"] == "claim"
    assert res["disposition"] == "needs_review"  # no document behind the match: a person confirms it
    # a person changed the claim's address after intake: no intake evidence for it, and an SOV miss names its source
    _fnol_address(cid, {"value": None, "kind": "text", "check": {"status": "missing", "match": 0.0}}, "12 Oak Avenue, Chicago, IL 60614")
    res = _eval(cid)
    sov = _by(res)["ICR.sov_location"]
    assert res["header"]["refs"]["loss_location"] == [] and sov["outcome"] == "flag"
    assert sov["extra"]["facts"][0]["label"] == "Claim record address (not on the FNOL)" and "FNOL loss location" not in sov["reason"]


def test_claim_address_that_the_fnol_prints_in_another_box_is_not_used(client):  # noqa: F811
    cid = _scenario(client, "CLM-ICR21", insured="Elmwood Medical Suites, L.L.C. d/b/a Elmwood Dental")
    _fnol_address(cid, NOT_TAKEN, "88 Harbor Road, Evanston, IL")  # filled in from the same wrong box
    res = _eval(cid)
    h, sov = res["header"], _by(res)["ICR.sov_location"]
    assert h["loss_location"] is None and h["loss_location_from"] == "not_taken"
    assert "«INSURED'S MAILING ADDRESS»" in h["loss_location_note"] and "Confirm the loss location" in h["loss_location_note"]
    assert sov["outcome"] == "review" and sov["value"] is None and sov["refs"][0]["lines"] == ["p1:L26"]
    assert sov["refs"][0]["document_id"]  # opens the FNOL at the mailing box
    with SessionLocal() as db:
        v = next(x for x in I.validations(db, db.get(Claim, cid)) if x["code"] == "property_address")
    assert v["outcome"] == "warning" and "was not taken" in v["detail"] and v["refs"]
    # a claim address that is not the turned-down one is used (labelled); outputs saved before `rejected` was stored still work
    old = {**NOT_TAKEN, "check": {k: x for k, x in NOT_TAKEN["check"].items() if k != "rejected"}}
    _fnol_address(cid, old, "455 Elm Street, Unit 1, Chicago, IL 60614")
    h = _eval(cid)["header"]
    assert h["loss_location_from"] == "claim" and h["loss_location"] == "455 Elm Street, Unit 1, Chicago, IL 60614"
    _fnol_address(cid, old, MAIL)
    res = _eval(cid)
    assert res["header"]["loss_location_from"] == "not_taken" and "«INSURED'S MAILING ADDRESS»" in res["header"]["loss_location_note"]
    assert I.box_turned_down({"value": "x", "check": NOT_TAKEN["check"]}) == []  # a field with a value (read or corrected)
