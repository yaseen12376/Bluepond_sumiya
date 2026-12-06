"""Moved to app/modules/rooms/checks.py (modules-v2, 6 Dec 2026). This name still works: it is the same module object."""
import sys

from app.modules.rooms import checks as _moved

sys.modules[__name__] = _moved
