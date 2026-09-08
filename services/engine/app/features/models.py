"""Canonical per-candle feature row.

One ``FeatureRow`` is produced per input ``Candle``, aligned by ``open_time``.
Every numeric field is a finite ``float`` or ``None`` (``None`` = warm-up /
not yet available). ``NaN`` / ``Infinity`` are never emitted.
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

FEATURE_VERSION = "features-v0.1"

#: Numeric fields that must all be present (non-None) for a row to be `is_ready`.
#: The two boolean breakout flags are intentionally excluded.
READINESS_FIELDS: tuple[str, ...] = (
    "ema20",
    "ema50",
    "ema100",
    "ema20_slope",
    "ema50_slope",
    "close_vs_ema20",
    "close_vs_ema50",
    "close_vs_ema100",
    "rsi14",
    "atr14",
    "atr14_pct",
    "bb_middle20",
    "bb_upper20_2",
    "bb_lower20_2",
    "bb_position20",
    "bb_width20",
    "return_volatility20",
    "adx14",
    "plus_di14",
    "minus_di14",
    "structure_high20",
    "structure_low20",
    "distance_to_structure_high20",
    "distance_to_structure_low20",
    "volume_change_1",
    "volume_zscore20",
    "return_1",
    "return_3",
    "return_12",
    "return_24h_equivalent",
)


class FeatureRow(BaseModel):
    model_config = {"frozen": True}

    feature_version: str
    symbol: str
    timeframe: str
    open_time: datetime

    # trend
    ema20: float | None
    ema50: float | None
    ema100: float | None
    ema20_slope: float | None
    ema50_slope: float | None
    close_vs_ema20: float | None
    close_vs_ema50: float | None
    close_vs_ema100: float | None

    # momentum
    rsi14: float | None

    # volatility
    atr14: float | None
    atr14_pct: float | None
    bb_middle20: float | None
    bb_upper20_2: float | None
    bb_lower20_2: float | None
    bb_position20: float | None
    bb_width20: float | None
    return_volatility20: float | None

    # trend strength
    adx14: float | None
    plus_di14: float | None
    minus_di14: float | None

    # causal market structure
    structure_high20: float | None
    structure_low20: float | None
    distance_to_structure_high20: float | None
    distance_to_structure_low20: float | None
    breakout_high20: bool
    breakdown_low20: bool

    # volume
    volume_change_1: float | None
    volume_zscore20: float | None

    # returns
    return_1: float | None
    return_3: float | None
    return_12: float | None
    return_24h_equivalent: float | None

    is_ready: bool
