"""``features-v0.2``: the v2 feature engine entry point for the expanded
seven-timeframe domain.

Preserves the exact accepted ``features-v0.1`` formulas and field meanings
(``app.features.indicators``, reused unmodified) and the exact accepted
``FeatureRow``/``READINESS_FIELDS`` schema (``app.features.models``, reused
by import, never duplicated). The only differences from v0.1 are the
expanded canonical timeframe domain and the ``feature_version`` identity.

Does not modify ``app.features.calculate_features()`` and does not delegate
to it for any timeframe (including M15/H1/H4) — this is the single
``features-v0.2`` calculation path for all seven canonical v2 timeframes, so
the v0.1 parity test on the original M15/H1/H4 domain is meaningful.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from math import isfinite

from app.features.errors import FeatureCalculationError, FeatureInputError
from app.features.indicators import (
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
from app.features.models import READINESS_FIELDS, FeatureRow
from app.market_data.errors import MarketDataError
from app.market_data.symbols import validate_symbol
from app.market_data.validation import validate_candle, validate_sequence

from .acquisition import SECONDS_PER_DAY
from .domain import TIMEFRAME_SECONDS_V2, interval_ms_v2, validate_timeframe_v2

FEATURE_VERSION_V2 = "features-v0.2"

#: Decimal Candle fields the feature engine requires to be finite before any math.
_NUMERIC_CANDLE_FIELDS = ("open", "high", "low", "close", "volume", "quote_volume")


def _validate_input(candles: list) -> tuple[str, str]:
    """Validate the features-v0.2 input contract; return the canonical
    ``(symbol, timeframe)``. Mirrors the accepted v0.1 contract exactly,
    except the timeframe universe is the expanded v2 domain.
    """
    first = candles[0]
    try:
        canonical_symbol = validate_symbol(first.symbol)
        canonical_timeframe = validate_timeframe_v2(first.timeframe)
    except MarketDataError as exc:  # UnsupportedSymbol / UnsupportedTimeframe
        raise FeatureInputError(str(exc)) from exc
    if first.symbol != canonical_symbol or first.timeframe != canonical_timeframe:
        raise FeatureInputError(
            "feature input must use canonical v2 values "
            f"(got symbol={first.symbol!r}, timeframe={first.timeframe!r}; "
            f"expected {canonical_symbol!r}, {canonical_timeframe!r})"
        )

    for candle in candles:
        if candle.symbol != canonical_symbol:
            raise FeatureInputError(
                f"mixed symbols in feature input: {canonical_symbol} and {candle.symbol}"
            )
        if candle.timeframe != canonical_timeframe:
            raise FeatureInputError(
                f"mixed timeframes in feature input: "
                f"{canonical_timeframe} and {candle.timeframe}"
            )
        if not candle.is_closed:
            raise FeatureInputError(
                f"candle at {candle.open_time.isoformat()} is not closed"
            )
        _require_finite_decimals(candle)

    try:
        for candle in candles:
            validate_candle(candle)
        validate_sequence(candles, interval_ms=interval_ms_v2(canonical_timeframe))
    except MarketDataError as exc:
        raise FeatureInputError(str(exc)) from exc

    return canonical_symbol, canonical_timeframe


def _require_finite_decimals(candle) -> None:
    """Reject Decimal NaN / sNaN / +/-Infinity in the price/volume fields."""
    for field in _NUMERIC_CANDLE_FIELDS:
        value = getattr(candle, field)
        if isinstance(value, Decimal) and not value.is_finite():
            raise FeatureInputError(
                f"candle at {candle.open_time.isoformat()} has non-finite {field}: {value!r}"
            )


def _to_finite_float(value: Decimal, field: str, candle) -> float:
    """Convert a finite Decimal to float, rejecting values that overflow float."""
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise FeatureInputError(
            f"candle at {candle.open_time.isoformat()} has {field} outside float range: {value!r}"
        ) from exc
    if not isfinite(result):
        raise FeatureInputError(
            f"candle at {candle.open_time.isoformat()} has {field} outside float range: {value!r}"
        )
    return result


def _bars_per_24h(timeframe: str) -> int:
    return SECONDS_PER_DAY // TIMEFRAME_SECONDS_V2[timeframe]


def calculate_features_v2(candles: Sequence) -> list[FeatureRow]:
    candles = list(candles)
    if not candles:
        return []
    symbol, timeframe = _validate_input(candles)

    closes = [_to_finite_float(c.close, "close", c) for c in candles]
    highs = [_to_finite_float(c.high, "high", c) for c in candles]
    lows = [_to_finite_float(c.low, "low", c) for c in candles]
    volumes = [_to_finite_float(c.volume, "volume", c) for c in candles]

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
                feature_version=FEATURE_VERSION_V2,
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
