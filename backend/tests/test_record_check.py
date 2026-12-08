"""ctx-compare-v1 (rules/record_check.py): the claim record against the FNOL, field by field and role by role.

The form is the synthetic ACORD loss notice from test_form_context (the layout CLM-90010 failed on): the insured's
mailing address and the loss location are both printed, the insured's name holds "ENTITY 001", and the KIND OF LOSS box
has WATER ticked and FIRE not. On CLM-90016 (8 Dec) the record was typed as policy "ENTITY 001", loss date 20 Aug 2026
and Fire while the FNOL prints CPP-0916235-01, 05/04/2026 and a water loss, and nothing flagged it."""
from __future__ import annotations

from datetime import date

import pytest

from app.config import settings
from app.db import SessionLocal
from app.models import Claim
from app.services.rules import adjuster as A
from app.services.rules import financial as FIN
from app.services.rules import record_check as R
from app.vision.document import load_pdf
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_build2 import _doc, _field
from tests.test_form_context import build_acord
from tests.test_v21_icr import _by, _eval, _scenario


@pytest.fixture(scope="module")
def acord(tmp_path_factory):
    return load_pdf(build_acord(tmp_path_factory.mktemp("rc") / "loss_notice.pdf"), ocr=False)


@pytest.fixture
def ctx_on(monkeypatch):
    monkeypatch.setattr(settings, "ctx_compare", True)


def test_a_record_value_is_found_in_the_box_it_is_printed_in(acord):
    mail = R.where_printed(acord, "address", "4956 North 300 West, Provo, UT 84604", "property_address")
    assert mail and "MAILING" in mail["label"] and mail["own"] is False
    loss = R.where_printed(acord, "address", "5850 Hillandale Drive, Lithonia, GA 30058", "property_address")
    assert loss and loss["own"] is True  # the loss location's own box
    name = R.where_printed(acord, "id", "ENTITY 001", "policy_number")
    assert name and "NAME OF INSURED" in name["label"] and name["own"] is False
    assert R.where_printed(acord, "id", "CPP-0916235-01", "policy_number")["own"] is True
    when = R.where_printed(acord, "date", date(2026, 5, 4), "date_reported")
    assert when and "DATE OF LOSS" in when["label"] and when["own"] is False
    assert R.where_printed(acord, "date", date(2026, 8, 20), "date_of_loss") is None  # printed nowhere
    assert R.where_printed(acord, "id", "001", "policy_number") is None  # too short to look for


def test_an_unticked_peril_box_is_named(acord):
    assert R.unticked(acord, "fire")["label"] == "FIRE"
    assert R.unticked(acord, "water") is None  # ticked


def test_perils_compare_by_meaning():
    assert R.perils("Water Damage") == {"water"}
    assert R.fnol_perils({"loss_type": {"value": "water"}})[0] == {"water"}
    assert R.fnol_perils({"loss_description": {"value": "Fire sprinkler line leaked into the office"}})[0] == {"fire", "water"}


def _record(cid, **kw):
    with SessionLocal() as db:
        c = db.get(Claim, cid)
        for k, v in kw.items():
            setattr(c, k, v)
        db.commit()


def test_record_vs_fnol_flags_each_difference_and_passes_the_rest(client, ctx_on):  # noqa: F811
    cid = _scenario(client, "CLM-CTX1")
    _record(cid, policy_number="ENTITY 001", loss_date=date(2026, 8, 20), loss_type="Fire",
            property_address="455 Elm Street, Unit 2, Chicago, IL 60614")
    with SessionLocal() as db:
        fn = _doc(db, cid, "fnol", "fnol2.pdf")
        db.flush()
        _field(db, fn, "initial_review", "policy_number", "CPP-0916235-01", "id")
        db.commit()
    by = _by(_eval(cid))
    pol, dol, kind = by["ICR.record[policy_number]"], by["ICR.record[date_of_loss]"], by["ICR.record[loss_type]"]
    assert pol["outcome"] == "flag" and pol["reference"] == "ENTITY 001" and pol["value"] == "CPP-0916235-01"
    assert pol["finding"] == ("Policy number differs: claim record vs FNOL", "high")
    assert dol["outcome"] == "flag" and "20 Aug 2026" in dol["reason"] and "5 Mar 2026" in dol["reason"]
    assert "not printed on the FNOL" in dol["reason"]  # the test documents have no pages to look in
    assert kind["outcome"] == "flag" and "says Fire" in kind["reason"] and "water" in kind["reason"]
    assert by["ICR.record[insured]"]["outcome"] == "pass"
    assert by["ICR.record[loss_location]"]["outcome"] == "pass"
    # a record that disagrees with the FNOL is for a person to settle: never an ineligible-claim trigger by itself
    assert not any(by[f"ICR.record[{k}]"]["extra"].get("ineligible_candidate") for k in ("policy_number", "date_of_loss", "loss_type"))


def test_same_values_written_differently_pass(client, ctx_on):  # noqa: F811
    cid = _scenario(client, "CLM-CTX2")
    _record(cid, loss_date=date(2026, 3, 5), loss_type="Water Damage", insured_name="ELMWOOD MEDICAL SUITES, L.L.C.",
            property_address="455 Elm St Unit 2, Chicago IL 60614")
    by = _by(_eval(cid))
    for k in ("date_of_loss", "loss_type", "insured", "loss_location"):
        assert by[f"ICR.record[{k}]"]["outcome"] == "pass", (k, by[f"ICR.record[{k}]"]["reason"])
    assert by["ICR.record[policy_number]"]["outcome"] == "na"  # no policy number on the record or the FNOL


def test_switch_off_keeps_todays_checks(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "ctx_compare", False)
    cid = _scenario(client, "CLM-CTX3")
    _record(cid, loss_type="Fire")
    assert not [k for k in _by(_eval(cid)) if k.startswith("ICR.record")]


def test_peril_rules_read_the_documents_before_the_typed_record(client, monkeypatch):  # noqa: F811
    cid = _scenario(client, "CLM-CTX4")
    _record(cid, loss_type="Fire")
    with SessionLocal() as db:
        c = db.get(Claim, cid)
        monkeypatch.setattr(settings, "ctx_compare", False)
        assert FIN.reported_peril(db, c) == "fire"  # the typed record first: the bug
        monkeypatch.setattr(settings, "ctx_compare", True)
        assert FIN.reported_peril(db, c) == "water"  # the FNOL's water loss


def test_adjuster_location_matches_as_an_address(monkeypatch):
    fn = {"value": "5850 Hillandale Drive, Lithonia, GA 30058", "refs": []}
    adj = {"value": "5850 Hillandale Dr., Lithonia GA", "refs": []}
    monkeypatch.setattr(settings, "ctx_compare", False)
    assert A.compare_location(fn, adj)["outcome"] == "contradiction"
    monkeypatch.setattr(settings, "ctx_compare", True)
    assert A.compare_location(fn, adj)["outcome"] == "match"
    assert A.compare_location(fn, {"value": "4956 North 300 West, Provo, UT 84604"})["outcome"] == "contradiction"


def test_state_and_city_come_from_where_the_loss_happened(client, monkeypatch):  # noqa: F811
    """A record address filled from the insured's mailing box (Provo, UT) must not set the pricing state when the FNOL
    puts the loss in Lithonia, GA."""
    from app.services.rules import estimate as E
    cid = _scenario(client, "CLM-CTX5", addr="5850 Hillandale Drive, Lithonia, GA 30058")
    _record(cid, property_address="4956 North 300 West, Provo, UT 84604")
    with SessionLocal() as db:
        c = db.get(Claim, cid)
        monkeypatch.setattr(settings, "ctx_compare", False)
        assert E.loss_state(db, c)["state"] == "UT"
        monkeypatch.setattr(settings, "ctx_compare", True)
        st = E.loss_state(db, c)
        assert st["state"] == "GA" and st["from"] == "fnol"
        assert R.loss_address(db, c).startswith("5850 Hillandale")
    by = _by(_eval(cid))
    assert by["ICR.record[loss_location]"]["outcome"] == "flag"


def test_a_spot_inside_the_building_is_not_the_loss_address(client, monkeypatch):  # noqa: F811
    """CLM-90017's adjuster report gives "Freehold Mall > Floor - 2 > UL North > DU-1 Corridor" as its loss location:
    where in the building, not a postal address, so the record's street address stays."""
    from app.services import facts
    monkeypatch.setattr(settings, "ctx_compare", True)
    spot = {"loss_location": {"value": "Freehold Mall > Floor - 2 > UL North > DU-1 Corridor", "refs": []}}
    monkeypatch.setattr(facts, "fields", lambda db, cid, t: spot if t == "adjuster_report" else {})
    from types import SimpleNamespace
    c = SimpleNamespace(id="CLM-X", property_address="3710 Rt 9, Freehold, NJ 07728")
    assert R.loss_address(None, c) == "3710 Rt 9, Freehold, NJ 07728"
