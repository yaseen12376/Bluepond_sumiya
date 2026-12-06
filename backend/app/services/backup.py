"""Moved to app/modules/payments/backup.py (modules-v2, 6 Dec 2026). This name still works: it is the same module object."""
import sys

from app.modules.payments import backup as _moved

sys.modules[__name__] = _moved
