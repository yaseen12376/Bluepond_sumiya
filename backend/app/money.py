"""RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding method is stored with every
settlement calculation (PRD 7.3), so the amount can be reproduced."""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
ROUNDING = ROUND_HALF_UP
ROUNDING_LABEL = "Half up to 0.01"


def q(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUNDING)


def fmt(x: Decimal | None) -> str | None:
    return None if x is None else f"{q(x):.2f}"


def usd(x: Decimal | str | None) -> str:
    """Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never parsed back."""
    if x is None or x == "":
        return "-"
    v = q(Decimal(x))
    return f"-${-v:,.2f}" if v < 0 else f"${v:,.2f}"
