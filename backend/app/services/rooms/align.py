"""Moved to app/modules/rooms/align.py (modules-v2, 6 Dec 2026). This name still works: it is the same module object."""
import sys

from app.modules.rooms import align as _moved

sys.modules[__name__] = _moved
