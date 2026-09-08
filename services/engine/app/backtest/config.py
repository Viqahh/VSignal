"""Frozen configuration for the one Phase 7 backtest algorithm.

``backtest-v0.1`` — a reproducible research replay, not a portfolio simulator
and not a profitability verdict. The *algorithm* is frozen; only the cost
values are configurable, and they are recorded in every report so changing a
cost does not require a new ``backtest_version``.
"""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, model_validator

from .errors import BacktestInputError

_COST_FIELDS = ("fee_bps", "slippage_bps", "spread_bps")

BACKTEST_VERSION = "backtest-v0.1"
ENTRY_POLICY = "NEXT_BAR_OPEN"
AMBIGUITY_POLICY = "LOWER_TIMEFRAME_THEN_SL_FIRST"

#: basis-point denominator; all rate arithmetic is Decimal.
BPS = Decimal("10000")

_MAX_BPS = Decimal("10000")


class BacktestConfig(BaseModel):
    """Execution-cost assumptions. Decimal only, finite, ``>= 0``.

    Defaults are the frozen research placeholders from the master spec — they
    are assumptions, not universal Binance fees. ``spread_bps`` defaults to 0
    because OHLC history carries no bid/ask.
    """

    model_config = {"frozen": True}

    fee_bps: Decimal = Decimal("10")
    slippage_bps: Decimal = Decimal("2")
    spread_bps: Decimal = Decimal("0")

    @model_validator(mode="before")
    @classmethod
    def _reject_non_decimal_and_non_finite(cls, data: object) -> object:
        if isinstance(data, dict):
            for name in _COST_FIELDS:
                if name not in data:
                    continue
                value = data[name]
                if not isinstance(value, Decimal):
                    raise BacktestInputError(
                        f"{name} must be a Decimal (no float cost inputs), got "
                        f"{type(value).__name__}"
                    )
                if not value.is_finite():
                    raise BacktestInputError(f"{name} must be finite, got {value!r}")
        return data

    @model_validator(mode="after")
    def _check(self) -> BacktestConfig:
        for name in _COST_FIELDS:
            value = getattr(self, name)
            if value < 0:
                raise BacktestInputError(f"{name} must be >= 0, got {value}")
        if self.fee_bps >= _MAX_BPS:
            raise BacktestInputError("fee_bps must be < 10000")
        if self.slippage_bps + self.spread_bps / 2 >= _MAX_BPS:
            raise BacktestInputError("slippage_bps + spread_bps / 2 must be < 10000")
        return self

    # -- derived Decimal rates ------------------------------------------------ #

    @property
    def fee_rate(self) -> Decimal:
        return self.fee_bps / BPS

    @property
    def slippage_rate(self) -> Decimal:
        return self.slippage_bps / BPS

    @property
    def half_spread_rate(self) -> Decimal:
        return (self.spread_bps / 2) / BPS

    @property
    def adverse_rate(self) -> Decimal:
        return self.half_spread_rate + self.slippage_rate

    def as_canonical_dict(self) -> dict[str, str]:
        """Assumptions exactly as used, Decimals as canonical strings."""
        return {
            "backtest_version": BACKTEST_VERSION,
            "entry_policy": ENTRY_POLICY,
            "ambiguity_policy": AMBIGUITY_POLICY,
            "fee_bps": _canonical_decimal(self.fee_bps),
            "slippage_bps": _canonical_decimal(self.slippage_bps),
            "spread_bps": _canonical_decimal(self.spread_bps),
        }


def _canonical_decimal(value: Decimal) -> str:
    """Numerically-canonical, non-scientific string (``100`` == ``100.0``)."""
    normalized = value.normalize()
    if normalized == 0:  # normalize() gives Decimal('0') already, keep it plain
        return "0"
    return format(normalized, "f")


#: The single production configuration. No registry, no env override.
BACKTEST_V0_1 = BacktestConfig()
