"""Moved to app/modules/photos/scope_photo.py (modules-v2, 6 Dec 2026). This name still works: it is the same module object."""
import sys

from app.modules.photos import scope_photo as _moved

sys.modules[__name__] = _moved
