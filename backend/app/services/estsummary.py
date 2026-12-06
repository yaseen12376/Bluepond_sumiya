"""Moved to app/modules/payments/estsummary.py (modules-v2, 6 Dec 2026). This name still works: it is the same module object."""
import sys

from app.modules.payments import estsummary as _moved

sys.modules[__name__] = _moved
