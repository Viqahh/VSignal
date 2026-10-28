"""A12B forward analytics rate and disclosure contracts.

Historical A10's Rate implementation remains untouched. The numerical
semantics are pinned to it in tests, not imported by production forward code.
"""

from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum

MIN_RATE_SAMPLE = 30
MIN_DISCLOSURE_POPULATION = 30
_RATE_EXPONENT = Decimal("1E-12")


class SuppressionReason(StrEnum):
    ZERO_DENOMINATOR = "ZERO_DENOMINATOR"
    BELOW_MIN_RESOLVED = "BELOW_MIN_RESOLVED"
    BELOW_MIN_SETTLED = "BELOW_MIN_SETTLED"
    BELOW_MIN_CANDIDATES = "BELOW_MIN_CANDIDATES"


class AnalyticsError(ValueError):
    """A sanitized response code; no database values are interpolated."""

    def __init__(self, code: str, status: int = 503) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


def rate(numerator: int, denominator: int, kind: str) -> dict[str, object]:
    """Do not serialize a tiny-population percentage, even for direct API callers."""
    if kind not in {"resolved", "settled", "candidates"}:
        raise ValueError("unsupported rate kind")
    if not 0 <= numerator <= denominator:
        raise ValueError("invalid aggregate counters")
    reasons = {
        "resolved": SuppressionReason.BELOW_MIN_RESOLVED,
        "settled": SuppressionReason.BELOW_MIN_SETTLED,
        "candidates": SuppressionReason.BELOW_MIN_CANDIDATES,
    }
    reason = (
        SuppressionReason.ZERO_DENOMINATOR
        if denominator == 0
        else reasons[kind]
        if denominator < MIN_RATE_SAMPLE
        else None
    )
    value = None
    if reason is None:
        value = str(
            (Decimal(numerator) / Decimal(denominator)).quantize(
                _RATE_EXPONENT, rounding=ROUND_HALF_EVEN
            )
        )
    return {
        "value": value,
        "numerator": numerator,
        "denominator": denominator,
        "sample_size": denominator,
        "suppressed": reason is not None,
        "suppression_reason": reason,
        "min_required": None if denominator == 0 else MIN_RATE_SAMPLE,
    }


def target_metrics(counts: dict[str, int]) -> dict[str, dict[str, object]]:
    """Exactly A10's accepted resolved/settled definitions; OPEN/INSUFFICIENT excluded."""
    resolved = counts["tp_hit"] + counts["sl_hit"]
    settled = resolved + counts["expired"] + counts["ambiguous"]
    return {
        "tp_vs_sl": rate(counts["tp_hit"], resolved, "resolved"),
        "resolution_rate": rate(resolved, settled, "settled"),
        "expired_rate": rate(counts["expired"], settled, "settled"),
        "ambiguous_rate": rate(counts["ambiguous"], settled, "settled"),
    }


def require_disclosable(candidates: int, tracked: int) -> None:
    """Privacy floor applies before counts escape; not an anonymity guarantee.

    Tracked count must also pass the floor: 30 NO_TRADE + 1 tracked would
    otherwise reveal the one outcome even though candidates >= 30.
    """
    if candidates < MIN_DISCLOSURE_POPULATION or tracked < MIN_DISCLOSURE_POPULATION:
        raise AnalyticsError("POPULATION_BELOW_DISCLOSURE_FLOOR", 403)
