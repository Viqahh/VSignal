"""Shared A9B test builders.

Not a test module itself (no ``test_`` prefix, not collected by pytest).
Mirrors ``tests/trading_modes/helpers_a8c.py``'s pattern but exposes every
``FeatureRow`` field as an override, since A9B's evaluators/router each
require precise control over different fields.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.features.models import FeatureRow
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2
from app.trading_modes.features import FEATURE_VERSION_V2

OPEN_TIME = datetime(2024, 6, 1, tzinfo=UTC)

ALL_TIMEFRAMES = tuple(TIMEFRAME_SECONDS_V2)

#: A fully "neutral" ready row -- every technical evaluator scores this as
#: NO_TRADE / zero contributions. Individual tests override only the
#: fields relevant to the rule(s) under test.
_NEUTRAL_READY_FIELDS: dict = dict(
    feature_version=FEATURE_VERSION_V2,
    symbol="BTCUSDT",
    timeframe="H1",
    open_time=OPEN_TIME,
    ema20=100.0,
    ema50=100.0,
    ema100=100.0,
    ema20_slope=0.0,
    ema50_slope=0.0,
    close_vs_ema20=0.0,
    close_vs_ema50=0.0,
    close_vs_ema100=0.0,
    rsi14=50.0,
    atr14=4.0,
    atr14_pct=0.04,
    bb_middle20=100.0,
    bb_upper20_2=102.0,
    bb_lower20_2=98.0,
    bb_position20=0.5,
    bb_width20=0.04,
    return_volatility20=0.01,
    adx14=10.0,
    plus_di14=10.0,
    minus_di14=10.0,
    structure_high20=101.0,
    structure_low20=99.0,
    distance_to_structure_high20=0.05,
    distance_to_structure_low20=0.05,
    breakout_high20=False,
    breakdown_low20=False,
    volume_change_1=0.0,
    volume_zscore20=0.0,
    return_1=0.0,
    return_3=0.0,
    return_12=0.0,
    return_24h_equivalent=0.0,
    is_ready=True,
)


def make_feature_row(*, is_ready: bool = True, timeframe: str = "H1", **overrides) -> FeatureRow:
    """Build a `FeatureRow`. Pass `is_ready=False` for a warm-up row (every
    numeric field becomes `None` unless explicitly overridden). Any other
    `FeatureRow` field can be overridden directly."""
    data = dict(_NEUTRAL_READY_FIELDS)
    data["timeframe"] = timeframe
    data["is_ready"] = is_ready
    if not is_ready:
        for field in data:
            if field not in (
                "feature_version",
                "symbol",
                "timeframe",
                "open_time",
                "breakout_high20",
                "breakdown_low20",
                "is_ready",
            ):
                data[field] = None
        data["breakout_high20"] = False
        data["breakdown_low20"] = False
    data.update(overrides)
    return FeatureRow(**data)
