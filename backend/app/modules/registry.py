"""The modules registry (modules-v1, 6 Dec 2026): every module, every switch, and the value each switch has now.

A switch's value, first match wins:
1. the server's own environment, set before backend/.env was read (a launcher, a sandbox, the test suite): "server";
2. its module switched off on Admin > Modules: every part then reads its off value: "module off";
3. a choice saved on Admin > Modules (table module_settings): "admin";
4. backend/.env: ".env";
5. the code's own default: "default".

apply() writes each value where the code already reads it (os.environ, and app.config.settings for a part with an
`attr`), so no read site changes. It runs at startup and after each change, and it only ever moves a switch that a saved
choice or a module-off decides (or put back one it moved before): with no choice saved, the server runs exactly as
backend/.env says, as before.
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.config import settings
from app.modules import intake, payments, photos, reading, rooms
from app.modules.base import OFF, ON, TRUE_WORDS, Module, Part

VERSION = "modules-v1"
MODULES: tuple[Module, ...] = (reading.MODULE, intake.MODULE, payments.MODULE, photos.MODULE, rooms.MODULE)
PARTS: dict[str, tuple[Module, Part]] = {p.key: (m, p) for m in MODULES for p in m.parts}
MASTERS: dict[str, Module] = {m.switch: m for m in MODULES}
SOURCES = ("server", "module off", "admin", ".env", "default")

_saved: dict[str, str] = {}  # module_settings as last loaded
_moved: set[str] = set()  # switches apply() wrote from a choice or a module-off (put back when that goes)


def _onoff(v: str | None, default: str = ON) -> str:
    v = (v or "").strip().lower()
    return default if not v else ON if v in TRUE_WORDS else OFF


def _norm(p: Part, v: str | None) -> str:
    v = (v or "").strip().lower()
    if p.choices == (OFF, ON):
        return _onoff(v, _onoff(p.default))
    return v if v in p.choices else p.default


def module_value(m: Module) -> tuple[str, str]:
    """(on | off, source) of a whole module's own switch (MODULE_PHOTOS). On unless something says off."""
    k = m.switch
    if k in config.PROCESS_KEYS:
        return _onoff(os.environ.get(k)), "server"
    if k in _saved:
        return _onoff(_saved[k]), "admin"
    if k in config.ENV_FILE:
        return _onoff(config.ENV_FILE[k]), ".env"
    return ON, "default"


def resolve(key: str) -> tuple[str, str]:
    """(value, source) of one part's switch now."""
    m, p = PARTS[key]
    if key in config.PROCESS_KEYS:
        return _norm(p, os.environ.get(key)), "server"
    if module_value(m)[0] == OFF:
        return p.off, "module off"
    if key in _saved:
        return _norm(p, _saved[key]), "admin"
    if key in config.ENV_FILE:
        return _norm(p, config.ENV_FILE[key]), ".env"
    return _norm(p, p.default), "default"


def is_on(key: str) -> bool:
    """A part counts as on unless it reads its off value."""
    m, p = PARTS[key]
    return resolve(key)[0] != p.off


def load(db: Session) -> dict[str, str]:
    from app.models import ModuleSetting

    _saved.clear()
    _saved.update({r.key: r.value for r in db.scalars(select(ModuleSetting))})
    return dict(_saved)


def apply(db: Session | None = None) -> list[str]:
    """Load the saved choices (when given a session) and write every switch a choice or a module-off decides where the
    code reads it; a switch moved before and no longer decided that way goes back to backend/.env's value (or the
    default). Returns the switches whose value changed."""
    if db is not None:
        load(db)
    changed = []
    for key, (_m, p) in PARTS.items():
        val, src = resolve(key)
        if src == "server":
            _moved.discard(key)
            continue
        if src in ("admin", "module off"):
            _moved.add(key)
        elif key in _moved:
            _moved.discard(key)
        else:
            continue
        if os.environ.get(key) != val:
            changed.append(key)
        os.environ[key] = val
        if p.attr:
            setattr(settings, p.attr, p.parse(val))
    return changed


def choose(db: Session, user, key: str, value: str | None, reason: str | None = None) -> dict:
    """Save (or, with value None, clear) the Admin page's choice for one switch or one whole module, with an audit row.
    The caller commits and then calls apply(db). KeyError: no such switch. ValueError: not one of its values, or the
    server's environment sets it."""
    from app.models import ModuleSetting
    from app.services import audit

    if key in MASTERS:
        choices, now_value = (OFF, ON), module_value(MASTERS[key])
    elif key in PARTS:
        choices, now_value = PARTS[key][1].choices, resolve(key)
    else:
        raise KeyError(key)
    if key in config.PROCESS_KEYS:
        raise ValueError(f"{key} is set where the server is started, so it cannot be changed here")
    if value is not None:
        value = value.strip().lower()
        if value not in choices:
            raise ValueError(f"{key} takes one of: {', '.join(choices)}")
    row = db.get(ModuleSetting, key)
    if value is None:
        if row is not None:
            db.delete(row)
        _saved.pop(key, None)
    else:
        if row is None:
            row = ModuleSetting(key=key, value=value)
            db.add(row)
        row.value, row.updated_by, row.updated_at = value, getattr(user, "id", None), datetime.now(timezone.utc)
        _saved[key] = value
    after = module_value(MASTERS[key]) if key in MASTERS else resolve(key)
    audit.record(db, "module.switch", user=user, entity="module", entity_id=key,
                 before={"value": now_value[0], "source": now_value[1]}, after={"value": after[0], "source": after[1]},
                 reason=reason, config_version=VERSION)
    return {"key": key, "before": now_value[0], "after": after[0], "source": after[1]}


def _part_view(p: Part) -> dict:
    val, src = resolve(p.key)
    return {"key": p.key, "label": p.label, "about": p.about, "value": val, "source": src, "choices": list(p.choices),
            "default": p.default, "env_file": config.ENV_FILE.get(p.key), "saved": _saved.get(p.key), "note": p.note,
            "proof": p.proof, "restart": p.restart, "locked": src == "server"}


def view() -> dict:
    """Admin > Modules: every module with its switch, and every part with its value and where that value comes from."""
    out = []
    for m in MODULES:
        val, src = module_value(m)
        parts = [_part_view(p) for p in m.parts]
        out.append({"key": m.key, "switch": m.switch, "label": m.label, "about": m.about, "screens": m.screens,
                    "value": val, "source": src, "saved": _saved.get(m.switch), "locked": src == "server",
                    "on_parts": sum(1 for x in parts if x["value"] != x["choices"][0]), "parts": parts})
    return {"version": VERSION, "modules": out}


def state() -> dict:
    """For any signed-in screen: which modules and parts are on (a screen can hide what is off)."""
    return {"version": VERSION, "modules": {m.key: module_value(m)[0] == ON for m in MODULES},
            "parts": {k: resolve(k)[0] for k in PARTS}}
