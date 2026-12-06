"""Moved to app/modules/intake/prefill.py (modules-v2, 6 Dec 2026). This name still works: it is the same module object."""
import sys

from app.modules.intake import prefill as _moved

sys.modules[__name__] = _moved
