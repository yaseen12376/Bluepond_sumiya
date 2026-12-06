"""Moved to app/modules/reading/pagecopy.py (modules-v2, 6 Dec 2026). This name still works: it is the same module object."""
import sys

from app.modules.reading import pagecopy as _moved

sys.modules[__name__] = _moved
