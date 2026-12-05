"""50-digit Decimal arithmetic helpers for fixed-income calculations."""

from __future__ import annotations

from decimal import Context, Decimal, ROUND_HALF_EVEN, getcontext, localcontext
from typing import Any

PRECISION_DIGITS = 50
ZERO = Decimal("0")
ONE = Decimal("1")
TWO = Decimal("2")
TEN = Decimal("10")
HUNDRED = Decimal("100")
BASIS_POINT = Decimal("0.0001")


class high_precision:
    """Context manager ensuring a thread-local 50-digit banker's rounding Decimal context."""

    def __init__(self, prec: int = PRECISION_DIGITS) -> None:
        self._prec = prec
        self._cm: Any = None

    def __enter__(self) -> Context:
        cur = getcontext()
        if cur.prec == self._prec and cur.rounding == ROUND_HALF_EVEN:
            return cur
        self._cm = localcontext()
        ctx = self._cm.__enter__()
        ctx.prec = self._prec
        ctx.rounding = ROUND_HALF_EVEN
        return ctx

    def __exit__(self, *exc: object) -> None:
        if self._cm is not None:
            self._cm.__exit__(*exc)


def to_decimal(value: Decimal | int | float | str) -> Decimal:
    """Convert numeric inputs cleanly without binary float noise."""
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, str)):
        return Decimal(value)
    # Convert float via shortest round-trip repr to avoid 0.1 -> 0.10000000000000000555...
    return Decimal(repr(float(value)))


def d_exp(x: Decimal) -> Decimal:
    """50-digit exp(x)."""
    with high_precision():
        return (+x).exp()


def d_ln(x: Decimal) -> Decimal:
    """50-digit ln(x) for x > 0."""
    if x <= ZERO:
        raise ValueError(f"ln domain error: expected x > 0, got {x}")
    with high_precision():
        return (+x).ln()


def d_pow(base: Decimal, exponent: Decimal) -> Decimal:
    """50-digit base ** exponent."""
    if base <= ZERO:
        if exponent == ZERO:
            return ONE
        if base == ZERO and exponent > ZERO:
            return ZERO
        if exponent == int(exponent):
            with high_precision():
                return (+base) ** int(exponent)
        raise ValueError(f"pow domain error: non-positive base {base} with fractional exponent {exponent}")
    with high_precision():
        return ((+exponent) * (+base).ln()).exp()


def round_money(value: Decimal, places: int = 6) -> Decimal:
    """Round monetary output only at presentation boundaries."""
    quant = Decimal("1") if places <= 0 else Decimal(f"1e-{places}")
    rounded = value.quantize(quant, rounding=ROUND_HALF_EVEN)
    return ZERO if rounded == ZERO else rounded
