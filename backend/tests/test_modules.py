"""modules-v1 (6 Dec 2026): every feature switch belongs to a module; Admin > Modules turns a whole module or one switch
on or off. A choice there wins over backend/.env and loses to the server's own environment; every change writes an
audit row; with no choice saved the server runs exactly as backend/.env says."""
from __future__ import annotations

import os

import pytest
from sqlalchemy import select

from app import config
from app.config import settings
from app.db import SessionLocal, init_db
from app.models import AuditEvent, ModuleSetting
from app.modules import registry
from app.modules.photos import photo_context
from app.modules.payments import payapp
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)
from tests.test_superadmin import login_super

# switches the suite pins in the server's environment (tests/conftest.py); here they act as if only backend/.env set them
LOOSE = {"PHOTO_CONTEXT", "PAY_APPS", "ROOMS", "ROOM_PHOTO", "PHOTO_PANELS"} | {m.switch for m in registry.MODULES}


@pytest.fixture
def free(monkeypatch):
    """The registry with nothing saved; every switch's environment value and settings attribute restored afterwards."""
    init_db()
    monkeypatch.setattr(registry, "_saved", {})
    monkeypatch.setattr(registry, "_moved", set())
    for key, (_m, p) in registry.PARTS.items():
        if key in os.environ:
            monkeypatch.setenv(key, os.environ[key])
        else:
            monkeypatch.delenv(key, raising=False)
        if p.attr:
            monkeypatch.setattr(settings, p.attr, getattr(settings, p.attr))
    monkeypatch.setattr(config, "PROCESS_KEYS", frozenset(config.PROCESS_KEYS - LOOSE))
    env = {k: v for k, v in config.ENV_FILE.items() if k not in LOOSE}
    env["PAY_APPS"] = "on"  # as if backend/.env said so
    monkeypatch.setattr(config, "ENV_FILE", env)
    for k in ("PHOTO_CONTEXT", "ROOMS", "ROOM_PHOTO", "PHOTO_PANELS"):  # what the code reads before any choice
        monkeypatch.setenv(k, "off")
    monkeypatch.setenv("PAY_APPS", "on")
    yield
    with SessionLocal() as db:
        db.query(ModuleSetting).delete()
        db.commit()


def test_every_switch_belongs_to_one_module():
    keys = [p.key for m in registry.MODULES for p in m.parts]
    assert len(keys) == len(set(keys))
    assert {"FORM_KIND_DESC", "SCOPE_PAGES", "SUMMARY_BLOCK", "PAY_APPS", "INVOICE_CONTEXT", "PHOTO_CONTEXT",
            "PHOTO_PAIRING", "PHOTO_PANELS", "ROOMS", "ROOM_PHOTO", "PREFILL_SCAN", "PAGE_COPY"} <= set(keys)
    for m in registry.MODULES:
        assert m.switch == f"MODULE_{m.key.upper()}" and m.parts
        for p in m.parts:
            assert p.default in p.choices and p.off == p.choices[0]
            assert p.attr is None or hasattr(settings, p.attr), p.key
    # switches that failed their checks say so
    assert registry.PARTS["PHOTO_WATER_CHECK"][1].proof == "failed" and registry.PARTS["PHOTO_SCOPE"][1].proof == "failed"


def test_the_order_server_then_module_off_then_admin_then_env_then_default(free, monkeypatch):
    assert registry.resolve("PAY_APPS") == ("on", ".env")
    assert registry.resolve("PHOTO_CONTEXT") == ("off", "default")
    registry._saved["PHOTO_CONTEXT"] = "on"
    assert registry.resolve("PHOTO_CONTEXT") == ("on", "admin")
    registry._saved["PAY_APPS"] = "off"
    assert registry.resolve("PAY_APPS") == ("off", "admin")  # the Admin page wins over backend/.env
    registry._saved["MODULE_PHOTOS"] = "off"
    assert registry.resolve("PHOTO_CONTEXT") == ("off", "module off")
    assert registry.resolve("PHOTO_PAIRING")[1] in ("server", "module off")
    # the server's own environment wins over everything, a module-off included
    monkeypatch.setenv("SCOPE_PAGES", "on")
    registry._saved["MODULE_READING"] = "off"
    assert "SCOPE_PAGES" in config.PROCESS_KEYS and registry.resolve("SCOPE_PAGES") == ("on", "server")
    # a choice part keeps its values, and anything else reads as its default
    registry._saved.pop("MODULE_PHOTOS")
    registry._saved["ROOM_PHOTO"] = "shadow"
    assert registry.resolve("ROOM_PHOTO") == ("shadow", "admin")
    registry._saved["ROOM_PHOTO"] = "sometimes"
    assert registry.resolve("ROOM_PHOTO") == ("off", "admin")


def test_with_no_choice_saved_nothing_moves(free):
    before = {k: os.environ.get(k) for k in registry.PARTS}
    with SessionLocal() as db:
        assert registry.apply(db) == []
    assert {k: os.environ.get(k) for k in registry.PARTS} == before


def test_admin_turns_a_switch_and_a_module_on_and_off_with_an_audit_row(client, free):  # noqa: F811
    login_super(client)
    view = client.get("/api/admin/modules").json()
    assert [m["key"] for m in view["modules"]] == ["reading", "intake", "payments", "photos", "rooms"]
    part = next(p for m in view["modules"] for p in m["parts"] if p["key"] == "PHOTO_CONTEXT")
    assert part["value"] == "off" and part["source"] == "default" and part["proof"] == "trial"

    r = client.put("/api/admin/modules/PHOTO_CONTEXT", json={"value": "on", "reason": "Try the story card"})
    assert r.status_code == 200, r.text
    assert r.json()["change"] == {"key": "PHOTO_CONTEXT", "before": "off", "after": "on", "source": "admin"}
    assert os.environ["PHOTO_CONTEXT"] == "on" and photo_context.on()
    with SessionLocal() as db:
        ev = db.scalars(select(AuditEvent).where(AuditEvent.action == "module.switch").order_by(AuditEvent.id.desc())).first()
        assert ev.entity_id == "PHOTO_CONTEXT" and ev.before == {"value": "off", "source": "default"}
        assert ev.after == {"value": "on", "source": "admin"} and ev.reason == "Try the story card"
        assert ev.actor_role == "super_admin"

    # the whole module off: every part off, settings attributes too; on again: the parts' own choices come back
    client.put("/api/admin/modules/PHOTO_PANELS", json={"value": "on"})
    assert settings.photo_panels is True
    r = client.put("/api/admin/modules/MODULE_PHOTOS", json={"value": "off"})
    photos = next(m for m in r.json()["modules"] if m["key"] == "photos")
    assert photos["value"] == "off" and photos["on_parts"] <= sum(p["locked"] for p in photos["parts"])
    assert os.environ["PHOTO_CONTEXT"] == "off" and not photo_context.on() and settings.photo_panels is False
    client.put("/api/admin/modules/MODULE_PHOTOS", json={"value": None})
    assert os.environ["PHOTO_CONTEXT"] == "on" and settings.photo_panels is True

    # clearing a choice hands the switch back to backend/.env (or the code's default)
    client.put("/api/admin/modules/PHOTO_CONTEXT", json={"value": None})
    assert os.environ["PHOTO_CONTEXT"] == "off" and not photo_context.on()
    client.put("/api/admin/modules/PAY_APPS", json={"value": "off"})
    assert not payapp.on()
    client.put("/api/admin/modules/PAY_APPS", json={"value": None})
    assert payapp.on()  # backend/.env says on

    # choice switches reach app.config.settings in their own type
    client.put("/api/admin/modules/ROOMS", json={"value": "on"})
    client.put("/api/admin/modules/ROOM_PHOTO", json={"value": "shadow"})
    assert settings.rooms is True and settings.room_photo == "shadow"
    client.put("/api/admin/modules/MODULE_ROOMS", json={"value": "off"})
    assert settings.rooms is False and settings.room_photo == "off"


def test_what_cannot_be_changed_here(client, free):  # noqa: F811
    login_super(client)
    assert client.put("/api/admin/modules/SCOPE_PAGES", json={"value": "on"}).status_code == 409  # set by the server
    assert client.put("/api/admin/modules/ROOM_PHOTO", json={"value": "sometimes"}).status_code == 409
    assert client.put("/api/admin/modules/NO_SUCH_SWITCH", json={"value": "on"}).status_code == 404
    login(client, "rachel")
    assert client.get("/api/admin/modules").status_code == 403
    assert client.put("/api/admin/modules/PHOTO_CONTEXT", json={"value": "on"}).status_code == 403
    st = client.get("/api/modules").json()  # any signed-in user sees what is on
    assert st["modules"]["photos"] is True and st["parts"]["PHOTO_CONTEXT"] == "off"


def test_a_saved_choice_applies_at_startup(free):
    with SessionLocal() as db:
        db.add(ModuleSetting(key="PHOTO_CONTEXT", value="on"))
        db.commit()
        assert registry.apply(db) == ["PHOTO_CONTEXT"]
    assert os.environ["PHOTO_CONTEXT"] == "on"
