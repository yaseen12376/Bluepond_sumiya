"""Moved to app/modules/rooms/ (modules-v2, 6 Dec 2026). This name still works: the package and each of its
modules are the same objects as under the new name."""
import importlib
import sys

_SUBS = ('adj_side', 'align', 'brief', 'checks', 'est_side', 'ledger', 'live', 'photo_room')
_pkg = importlib.import_module("app.modules.rooms")
sys.modules[__name__] = _pkg
for _s in _SUBS:
    sys.modules[f"{__name__}.{_s}"] = importlib.import_module(f"app.modules.rooms.{_s}")
