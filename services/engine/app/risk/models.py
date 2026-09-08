"""Canonical Phase 5 risk-decision model and its target primitive.

Every price/distance field is an exact theoretical ``Decimal`` — Phase 5 does no
tick-size quantization and no display rounding. Frozen / immutable.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.signals.models import Direction

# Stable machine-readable risk-quality rejection reasons.
SIGNAL_NOT_DIRECTIONAL = "SIGNAL_NOT_DIRECTIONAL"
ATR_TOO_SMALL = "ATR_TOO_SMALL"
STOP_TOO_WIDE = "STOP_TOO_WIDE"


class Target(BaseModel):
    model_config = {"frozen": True}

    level: int  # 1 | 2 | 3
    price: Decimal
    rr: int  # 2 | 3 | 4


class RiskDecision(BaseModel):
    model_config = {"frozen": True}

    risk_version: str
    strategy_version: str
    feature_version: str

    symbol: str
    timeframe: str
    analysis_open_time: datetime

    #: Canonical trading style for the timeframe (SCALPING / DAY_TRADE / SWING),
    #: always present, derived only from `timeframe`.
    style: str

    #: Phase 4 direction (unchanged).
    candidate_direction: Direction
    #: Final direction after risk filters.
    direction: Direction

    analysis_price: Decimal  # analysis_candle.close, always present
    entry: Decimal | None    # the explicit executable/reference entry (directional only)

    atr14: Decimal | None
    structure_reference: Decimal | None  # structure_low20 (BUY) / structure_high20 (SELL)
    structure_stop: Decimal | None
    minimum_stop: Decimal | None
    risk_distance: Decimal | None
    max_allowed_risk_distance: Decimal | None
    stop: Decimal | None

    targets: tuple[Target, ...]

    #: Time-barrier metadata (accepted plan only; `None` for every NO_TRADE).
    #: `expires_at = analysis_candle.close_time + horizon_bars * timeframe_duration`.
    horizon_bars: int | None
    expires_at: datetime | None

    #: Copied unchanged from Phase 4; never a probability. `confidence` stays None.
    signal_strength: int | None
    confidence: None = None

    risk_reasons: tuple[str, ...]
