"""Context-independent canonical ``Decimal`` serialization.

Used for dataset hashing, persisted ``BacktestConfig`` strings, and persisted
Decimal metrics. It never calls a context-rounding operation
(``normalize()`` / arithmetic), so the result cannot depend on the ambient
``decimal`` context precision, and a Decimal with more than 28 significant
digits is preserved exactly.

Policy:
- require a finite Decimal;
- exact fixed-point rendering from ``Decimal.as_tuple()`` (no rounding);
- strip only insignificant trailing fractional zeros;
- signed zero canonicalises to ``"0"``.
"""

from __future__ import annotations

from decimal import Decimal

from .errors import BacktestInputError


def canonical_decimal(value: Decimal) -> str:
    if not isinstance(value, Decimal):
        raise BacktestInputError(
            f"canonical serialization requires a Decimal, got {type(value).__name__}"
        )
    if not value.is_finite():
        raise BacktestInputError(f"cannot canonicalise a non-finite Decimal: {value!r}")

    sign, digits, exp = value.as_tuple()
    digit_str = "".join(map(str, digits)) or "0"

    if exp >= 0:
        int_part = digit_str + "0" * exp
        frac_part = ""
    else:
        split = len(digit_str) + exp
        if split <= 0:
            int_part = "0"
            frac_part = "0" * (-split) + digit_str
        else:
            int_part = digit_str[:split]
            frac_part = digit_str[split:]

    int_part = int_part.lstrip("0") or "0"
    frac_part = frac_part.rstrip("0")
    body = int_part if not frac_part else f"{int_part}.{frac_part}"
    if body == "0":
        return "0"
    return f"-{body}" if sign else body
