"""A9B canonical domain: the ``StrategyFamily`` enum and frozen concrete
strategy-version identities, accepted by A9A
(``docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md``).

``StrategyFamily`` is deliberately independent of ``TradingStyle``/
``Timeframe`` — A9B introduces no compatibility matrix between them,
mirroring A8's own independence rule for `TradingStyle`/`Timeframe`.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from .errors import UnsupportedStrategyFamilyError

__all__ = [
    "StrategyFamily",
    "validate_strategy_family",
    "TREND_FOLLOWING_VERSION",
    "MEAN_REVERSION_VERSION",
    "BREAKOUT_VERSION",
    "NEWS_VERSION",
    "SYSTEMATIC_QUANT_VERSION",
    "AUTO_ROUTER_VERSION",
    "STRATEGY_VERSIONS",
]


class StrategyFamily(StrEnum):
    """The six accepted A9 strategy families. `AUTO` is a routing request,
    never a concrete evaluator identity — see `STRATEGY_VERSIONS` below,
    which deliberately excludes it."""

    AUTO = "AUTO"
    TREND_FOLLOWING = "TREND_FOLLOWING"
    MEAN_REVERSION = "MEAN_REVERSION"
    BREAKOUT = "BREAKOUT"
    NEWS = "NEWS"
    SYSTEMATIC_QUANT = "SYSTEMATIC_QUANT"


def validate_strategy_family(value: StrategyFamily | str) -> StrategyFamily:
    """Return the canonical `StrategyFamily` or raise
    `UnsupportedStrategyFamilyError`. Accepts a `StrategyFamily` directly,
    or a string normalized for whitespace/case (mirroring A8's
    `validate_trading_style` discipline)."""
    if isinstance(value, StrategyFamily):
        return value
    if isinstance(value, str):
        normalized = value.strip().upper()
        try:
            return StrategyFamily(normalized)
        except ValueError as exc:
            raise UnsupportedStrategyFamilyError(
                f"strategy_family '{value}' is not supported; "
                f"allowed: {', '.join(f.value for f in StrategyFamily)}"
            ) from exc
    raise UnsupportedStrategyFamilyError(
        f"strategy_family must be a string or StrategyFamily, got {type(value).__name__}"
    )


#: Frozen concrete strategy-evaluator version identities (A9A §6).
TREND_FOLLOWING_VERSION = "trend-following-v0.1"
MEAN_REVERSION_VERSION = "mean-reversion-v0.1"
BREAKOUT_VERSION = "breakout-v0.1"
NEWS_VERSION = "news-event-response-v0.1"
SYSTEMATIC_QUANT_VERSION = "systematic-quant-rules-v0.1"
AUTO_ROUTER_VERSION = "auto-router-v0.1"

#: Read-only `StrategyFamily -> concrete strategy_version` registry.
#: `AUTO` is deliberately excluded — it is routing provenance, never a
#: concrete evaluator identity. Exposed as a `MappingProxyType` with no
#: reachable mutable backing dict, mirroring the accepted A8
#: `RISK_V0_1`/`STYLE_HORIZON_SECONDS` immutability precedent.
STRATEGY_VERSIONS: Mapping[StrategyFamily, str] = MappingProxyType({
    StrategyFamily.TREND_FOLLOWING: TREND_FOLLOWING_VERSION,
    StrategyFamily.MEAN_REVERSION: MEAN_REVERSION_VERSION,
    StrategyFamily.BREAKOUT: BREAKOUT_VERSION,
    StrategyFamily.NEWS: NEWS_VERSION,
    StrategyFamily.SYSTEMATIC_QUANT: SYSTEMATIC_QUANT_VERSION,
})
