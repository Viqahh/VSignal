"""Aligned Phase 4/3/2 inputs for risk-engine tests.

`aligned(direction, ...)` returns `(signal, features, analysis_candle)` that all
agree on symbol / timeframe / open_time / versions. Risk-relevant FeatureRow
fields (`atr14`, `structure_low20`, `structure_high20`) are overridable; every
other field is a finite placeholder.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS
from app.signals.models import Direction, SignalDecision

OPEN_TIME = datetime(2024, 6, 1, tzinfo=UTC)
DEFAULT_ATR = 4.0
DEFAULT_STRUCTURE_LOW = 99.0
DEFAULT_STRUCTURE_HIGH = 101.0


def make_candle(
    close: str | Decimal = "100",
    *,
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    open_time: datetime = OPEN_TIME,
    is_closed: bool = True,
) -> Candle:
    close_dec = close if isinstance(close, Decimal) else Decimal(close)
    high = max(close_dec, Decimal("100")) * Decimal("1.01")
    low = min(close_dec, Decimal("100")) * Decimal("0.99")
    # canonical timeframes get an exact interval; non-canonical values are only
    # used to build deliberately-invalid inputs that evaluate_risk must reject.
    interval = timedelta(seconds=TIMEFRAME_SECONDS.get(timeframe, 3600))
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=open_time + interval - timedelta(milliseconds=1),
        open=Decimal("100"),
        high=high,
        low=low,
        close=close_dec,
        volume=Decimal("12.5"),
        quote_volume=Decimal("1250"),
        trade_count=10,
        is_closed=is_closed,
        fetched_at=open_time + timedelta(days=1),
    )


def make_feature_row(
    *,
    atr14: float | None = DEFAULT_ATR,
    structure_low20: float | None = DEFAULT_STRUCTURE_LOW,
    structure_high20: float | None = DEFAULT_STRUCTURE_HIGH,
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    open_time: datetime = OPEN_TIME,
    is_ready: bool = True,
    feature_version: str = "features-v0.1",
) -> FeatureRow:
    data = dict(
        feature_version=feature_version,
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        ema20=100.0,
        ema50=100.0,
        ema100=100.0,
        ema20_slope=0.0,
        ema50_slope=0.0,
        close_vs_ema20=0.0,
        close_vs_ema50=0.0,
        close_vs_ema100=0.0,
        rsi14=50.0,
        atr14=atr14,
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
        structure_high20=structure_high20,
        structure_low20=structure_low20,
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
        is_ready=is_ready,
    )
    return FeatureRow(**data)


def make_signal(
    direction: Direction,
    *,
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    open_time: datetime = OPEN_TIME,
    signal_strength: int | None = 100,
    strategy_version: str = "trend-baseline-v0.1",
    feature_version: str = "features-v0.1",
) -> SignalDecision:
    directional = direction is not Direction.NO_TRADE
    return SignalDecision(
        strategy_version=strategy_version,
        feature_version=feature_version,
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=open_time,
        direction=direction,
        raw_score=8 if directional else 1,
        technical_score=8 if directional else 1,
        signal_strength=signal_strength,
        confidence=None,
        contributions=(),
        quality_reasons=() if directional else ("SCORE_BELOW_BUY_SELL_THRESHOLD",),
    )


def aligned(
    direction: Direction,
    *,
    atr14: float | None = DEFAULT_ATR,
    structure_low20: float | None = DEFAULT_STRUCTURE_LOW,
    structure_high20: float | None = DEFAULT_STRUCTURE_HIGH,
    close: str | Decimal = "100",
    is_ready: bool = True,
):
    signal = make_signal(direction)
    features = make_feature_row(
        atr14=atr14,
        structure_low20=structure_low20,
        structure_high20=structure_high20,
        is_ready=is_ready,
    )
    candle = make_candle(close)
    return signal, features, candle
