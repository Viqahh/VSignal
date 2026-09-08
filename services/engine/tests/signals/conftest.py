"""Controlled FeatureRow fixtures for signal-engine tests.

`ready_row(**overrides)` builds a valid ready `FeatureRow` with a neutral
baseline (every scoring rule inactive -> raw_score 0). Tests override only the
fields that matter for the rule under test. Fields not used by
`trend-baseline-v0.1` are set to arbitrary finite values.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.features.models import FeatureRow

OPEN_TIME = datetime(2024, 6, 1, tzinfo=UTC)

_NEUTRAL = dict(
    feature_version="features-v0.1",
    symbol="BTCUSDT",
    timeframe="H1",
    open_time=OPEN_TIME,
    # trend: all equal -> no full stack, no partial rule
    ema20=100.0,
    ema50=100.0,
    ema100=100.0,
    ema20_slope=0.0,
    ema50_slope=0.0,
    close_vs_ema20=0.0,
    close_vs_ema50=0.0,
    close_vs_ema100=0.0,
    rsi14=50.0,  # neither zone, not extreme
    atr14=1.0,
    atr14_pct=0.01,
    bb_middle20=100.0,
    bb_upper20_2=102.0,
    bb_lower20_2=98.0,
    bb_position20=0.5,
    bb_width20=0.04,
    return_volatility20=0.01,
    adx14=10.0,  # below trend threshold
    plus_di14=10.0,
    minus_di14=10.0,
    structure_high20=105.0,
    structure_low20=95.0,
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


def ready_row(**overrides) -> FeatureRow:
    data = dict(_NEUTRAL)
    data.update(overrides)
    return FeatureRow(**data)


def not_ready_row(**overrides) -> FeatureRow:
    data = dict(_NEUTRAL)
    data.update(is_ready=False, ema20=None, ema50=None, ema100=None)
    data.update(overrides)
    return FeatureRow(**data)


def full_bull_row(**overrides) -> FeatureRow:
    """raw_score +8: full bull stack, both slopes up, RSI bull zone, ADX bull,
    breakout, volume-confirmed breakout."""
    data = dict(
        ema20=103.0,
        ema50=102.0,
        ema100=101.0,
        close_vs_ema100=0.02,
        ema20_slope=0.001,
        ema50_slope=0.001,
        rsi14=60.0,
        adx14=25.0,
        breakout_high20=True,
        volume_zscore20=1.5,
    )
    data.update(overrides)
    return ready_row(**data)


def full_bear_row(**overrides) -> FeatureRow:
    """raw_score -8: mirror of full_bull_row."""
    data = dict(
        ema20=101.0,
        ema50=102.0,
        ema100=103.0,
        close_vs_ema100=-0.02,
        ema20_slope=-0.001,
        ema50_slope=-0.001,
        rsi14=40.0,
        adx14=25.0,
        breakdown_low20=True,
        volume_zscore20=1.5,
    )
    data.update(overrides)
    return ready_row(**data)
