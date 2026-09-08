"""Frozen research configuration for the one Phase 5 risk formula.

``risk-v0.1`` — a research baseline, not a claim of optimality. Multipliers are
``Decimal`` so every trade-level computation stays in Decimal. Any change to a
multiplier, target R multiple, or hard risk rule requires a new ``risk_version``.
The public ``evaluate_risk`` takes no config; this is not env-configurable.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from types import MappingProxyType

from pydantic import BaseModel, model_validator

RISK_VERSION = "risk-v0.1"
EXPECTED_STRATEGY_VERSION = "trend-baseline-v0.1"
EXPECTED_FEATURE_VERSION = "features-v0.1"

# Frozen MVP holding horizons (part of risk-v0.1; a change needs a new
# risk_version). Style is derived only from the canonical timeframe so the two
# can never disagree; durations use the canonical TIMEFRAME_SECONDS mapping.
# Exposed as read-only MappingProxyType with no reachable backing dict, so a
# caller cannot mutate the production contract at runtime.
#   M15 / SCALPING  -> 12 bars = 3 hours
#   H1  / DAY_TRADE -> 12 bars = 12 hours
#   H4  / SWING     -> 30 bars = 5 days
TIMEFRAME_STYLE: Mapping[str, str] = MappingProxyType(
    {
        "M15": "SCALPING",
        "H1": "DAY_TRADE",
        "H4": "SWING",
    }
)
TIMEFRAME_HORIZON_BARS: Mapping[str, int] = MappingProxyType(
    {
        "M15": 12,
        "H1": 12,
        "H4": 30,
    }
)


class RiskConfig(BaseModel):
    model_config = {"frozen": True}

    structure_buffer_atr: Decimal = Decimal("0.25")
    min_stop_atr: Decimal = Decimal("1.25")
    max_stop_atr: Decimal = Decimal("3.0")

    tp1_r: int = 2
    tp2_r: int = 3
    tp3_r: int = 4

    @model_validator(mode="after")
    def _check_invariants(self) -> RiskConfig:
        if self.structure_buffer_atr < 0:
            raise ValueError("structure_buffer_atr must be >= 0")
        if not (0 < self.min_stop_atr <= self.max_stop_atr):
            raise ValueError("need 0 < min_stop_atr <= max_stop_atr")
        if not (0 < self.tp1_r < self.tp2_r < self.tp3_r):
            raise ValueError("need 0 < tp1_r < tp2_r < tp3_r")
        return self


#: The single production configuration. No risk registry.
RISK_V0_1 = RiskConfig()
