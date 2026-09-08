"""Feature engine entry point: ``calculate_features(candles) -> list[FeatureRow]``.

Pure and deterministic for identical input. No network, no database, no mutation
of the input candles. Decimal market-data values cross to ``float`` exactly once,
here, for indicator math (see ``docs/FEATURE_SPEC.md`` §"Numeric boundary").
"""

from __future__ import annotations

from collections.abc import Sequence
from math import isfinite

from app.market_data.errors import MarketDataError
from app.market_data.symbols import TIMEFRAME_SECONDS, interval_ms, validate_timeframe
from app.market_data.validation import validate_candle, validate_sequence

from .errors import FeatureCalculationError, FeatureInputError
from .indicators import (
    adx_series,
    atr_pct_series,
    bollinger_series,
    ema_series,
    normalized_slope,
    ratio_minus_one,
    return_k_series,
    return_volatility_series,
    rsi_series,
    structure_series,
    true_range_series,
    volume_change_series,
    volume_zscore_series,
    wilder_rma,
)
from .models import FEATURE_VERSION, READINESS_FIELDS, FeatureRow

_SECONDS_PER_DAY = 86_400


def _validate_input(candles: list) -> None:
    first = candles[0]
    try:
        validate_timeframe(first.timeframe)
    except MarketDataError as exc:  # UnsupportedTimeframe
        raise FeatureInputError(str(exc)) from exc

    for candle in candles:
        if candle.symbol != first.symbol:
            raise FeatureInputError(
                f"mixed symbols in feature input: {first.symbol} and {candle.symbol}"
            )
        if candle.timeframe != first.timeframe:
            raise FeatureInputError(
                f"mixed timeframes in feature input: {first.timeframe} and {candle.timeframe}"
            )
        if not candle.is_closed:
            raise FeatureInputError(
                f"candle at {candle.open_time.isoformat()} is not closed"
            )

    try:
        for candle in candles:
            validate_candle(candle)
        validate_sequence(candles, interval_ms=interval_ms(first.timeframe))
    except MarketDataError as exc:
        raise FeatureInputError(str(exc)) from exc


def _bars_per_24h(timeframe: str) -> int:
    return _SECONDS_PER_DAY // TIMEFRAME_SECONDS[timeframe]


def calculate_features(candles: Sequence) -> list[FeatureRow]:
    candles = list(candles)
    if not candles:
        return []
    _validate_input(candles)

    symbol = candles[0].symbol
    timeframe = candles[0].timeframe

    closes = [float(c.close) for c in candles]
    highs = [float(c.high) for c in candles]
    lows = [float(c.low) for c in candles]
    volumes = [float(c.volume) for c in candles]

    ema20 = ema_series(closes, 20)
    ema50 = ema_series(closes, 50)
    ema100 = ema_series(closes, 100)
    ema20_slope = normalized_slope(ema20)
    ema50_slope = normalized_slope(ema50)
    close_vs_ema20 = ratio_minus_one(closes, ema20)
    close_vs_ema50 = ratio_minus_one(closes, ema50)
    close_vs_ema100 = ratio_minus_one(closes, ema100)

    rsi14 = rsi_series(closes, 14)

    tr = true_range_series(highs, lows, closes)
    atr14 = wilder_rma(tr, 14)
    atr14_pct = atr_pct_series(atr14, closes)

    bb_mid, bb_up, bb_low, bb_pos, bb_wid = bollinger_series(closes, 20, 2.0)
    return_vol20 = return_volatility_series(closes, 20)

    adx14, plus_di14, minus_di14 = adx_series(highs, lows, closes, 14)

    s_high, s_low, d_high, d_low, brk_up, brk_dn = structure_series(highs, lows, closes, 20)

    vol_change1 = volume_change_series(volumes)
    vol_z20 = volume_zscore_series(volumes, 20)

    return_1 = return_k_series(closes, 1)
    return_3 = return_k_series(closes, 3)
    return_12 = return_k_series(closes, 12)
    return_24h = return_k_series(closes, _bars_per_24h(timeframe))

    rows: list[FeatureRow] = []
    for t, candle in enumerate(candles):
        numeric = {
            "ema20": ema20[t],
            "ema50": ema50[t],
            "ema100": ema100[t],
            "ema20_slope": ema20_slope[t],
            "ema50_slope": ema50_slope[t],
            "close_vs_ema20": close_vs_ema20[t],
            "close_vs_ema50": close_vs_ema50[t],
            "close_vs_ema100": close_vs_ema100[t],
            "rsi14": rsi14[t],
            "atr14": atr14[t],
            "atr14_pct": atr14_pct[t],
            "bb_middle20": bb_mid[t],
            "bb_upper20_2": bb_up[t],
            "bb_lower20_2": bb_low[t],
            "bb_position20": bb_pos[t],
            "bb_width20": bb_wid[t],
            "return_volatility20": return_vol20[t],
            "adx14": adx14[t],
            "plus_di14": plus_di14[t],
            "minus_di14": minus_di14[t],
            "structure_high20": s_high[t],
            "structure_low20": s_low[t],
            "distance_to_structure_high20": d_high[t],
            "distance_to_structure_low20": d_low[t],
            "volume_change_1": vol_change1[t],
            "volume_zscore20": vol_z20[t],
            "return_1": return_1[t],
            "return_3": return_3[t],
            "return_12": return_12[t],
            "return_24h_equivalent": return_24h[t],
        }
        for name, value in numeric.items():
            if value is not None and not isfinite(value):
                raise FeatureCalculationError(
                    f"{name} is non-finite ({value!r}) at {candle.open_time.isoformat()}"
                )

        is_ready = all(numeric[field] is not None for field in READINESS_FIELDS)

        rows.append(
            FeatureRow(
                feature_version=FEATURE_VERSION,
                symbol=symbol,
                timeframe=timeframe,
                open_time=candle.open_time,
                breakout_high20=brk_up[t],
                breakdown_low20=brk_dn[t],
                is_ready=is_ready,
                **numeric,
            )
        )
    return rows
