"""Server-owned `ChartReviewContext` — the only trusted authoritative input
the Chart Review core ever consumes.

`build_chart_review_context` takes already-produced, already-trusted domain
objects (a closed `Candle`, its aligned `FeatureRow`/`SignalDecision`, and an
optional recent-candle window) and validates that they describe the same
analysis before wrapping them. There is no client JSON deserializer for
authoritative market facts here — a client-supplied copy of these fields
must never become authoritative merely because its shape matches. No
provider/image-extracted value can construct or mutate this context.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import BaseModel

from app.features.models import FEATURE_VERSION, FeatureRow
from app.market_data.models import Candle
from app.market_data.symbols import SUPPORTED_SYMBOLS, TIMEFRAME_SECONDS
from app.signals import STRATEGY_VERSION
from app.signals.models import SignalDecision

from .models import CHART_REVIEW_CONTEXT_VERSION


class ChartReviewContextError(ValueError):
    """Raised when the supplied candle/features/signal/recent-candle inputs
    do not describe the same analysis, or carry a non-UTC timestamp."""


class ChartReviewContext(BaseModel):
    model_config = {"frozen": True}

    context_version: str
    selected_symbol: str
    selected_timeframe: str

    candle: Candle
    features: FeatureRow
    signal: SignalDecision
    market_data_as_of: datetime

    #: Optional recent authoritative candle window (ascending `open_time`,
    #: same symbol/timeframe as `candle`), used only to look up an exact
    #: chart-visible-timestamp match for reconciliation's current-price
    #: conflict check. Never used to fabricate ATR history for a candle
    #: other than `candle` itself.
    recent_candles: tuple[Candle, ...] = ()


def _require_utc(value: datetime, name: str) -> None:
    """Reject anything that is not exactly UTC — a naive datetime (whose
    `utcoffset()` is `None`) or a timezone-aware datetime at a non-zero
    offset are both rejected. Only an offset of exactly `timedelta(0)`
    passes."""
    if value.utcoffset() != timedelta(0):
        raise ChartReviewContextError(f"{name} must be a timezone-aware UTC (+00:00) datetime")


def build_chart_review_context(
    *,
    symbol: str,
    timeframe: str,
    candle: Candle,
    features: FeatureRow,
    signal: SignalDecision,
    market_data_as_of: datetime,
    recent_candles: tuple[Candle, ...] = (),
) -> ChartReviewContext:
    # Require the exact canonical product universe — never silently
    # normalize (e.g. lowercase/aliased) an authoritative selection.
    # Reuses app.market_data.symbols' own canonical constants rather than
    # duplicating the literal symbol/timeframe sets, and deliberately does
    # NOT call validate_symbol()/validate_timeframe() (those normalize
    # case/whitespace before checking membership).
    if symbol not in SUPPORTED_SYMBOLS:
        raise ChartReviewContextError(
            f"unsupported selected symbol: {symbol!r}; "
            f"allowed: {', '.join(sorted(SUPPORTED_SYMBOLS))}"
        )
    if timeframe not in TIMEFRAME_SECONDS:
        raise ChartReviewContextError(
            f"unsupported selected timeframe: {timeframe!r}; "
            f"allowed: {', '.join(TIMEFRAME_SECONDS)}"
        )

    _require_utc(candle.open_time, "candle.open_time")
    _require_utc(candle.close_time, "candle.close_time")
    _require_utc(candle.fetched_at, "candle.fetched_at")
    _require_utc(features.open_time, "features.open_time")
    _require_utc(signal.analysis_open_time, "signal.analysis_open_time")
    _require_utc(market_data_as_of, "market_data_as_of")

    if not candle.is_closed:
        raise ChartReviewContextError("candle must be closed")

    if candle.symbol != symbol or features.symbol != symbol or signal.symbol != symbol:
        raise ChartReviewContextError(
            "symbol mismatch across selected symbol/candle/features/signal"
        )
    if (
        candle.timeframe != timeframe
        or features.timeframe != timeframe
        or signal.timeframe != timeframe
    ):
        raise ChartReviewContextError(
            "timeframe mismatch across selected timeframe/candle/features/signal"
        )
    if features.open_time != candle.open_time or signal.analysis_open_time != candle.open_time:
        raise ChartReviewContextError("analysis open_time mismatch across candle/features/signal")
    if signal.feature_version != features.feature_version:
        raise ChartReviewContextError("feature_version mismatch between features and signal")
    if features.feature_version != FEATURE_VERSION:
        raise ChartReviewContextError(
            f"unsupported feature_version: expected {FEATURE_VERSION!r}, "
            f"got {features.feature_version!r}"
        )
    if signal.feature_version != FEATURE_VERSION:
        raise ChartReviewContextError(
            f"unsupported feature_version: expected {FEATURE_VERSION!r}, "
            f"got {signal.feature_version!r}"
        )
    if signal.strategy_version != STRATEGY_VERSION:
        raise ChartReviewContextError(
            f"unsupported strategy_version: expected {STRATEGY_VERSION!r}, "
            f"got {signal.strategy_version!r}"
        )

    for recent in recent_candles:
        _require_utc(recent.open_time, "recent_candles[].open_time")
        _require_utc(recent.close_time, "recent_candles[].close_time")
        _require_utc(recent.fetched_at, "recent_candles[].fetched_at")
        if recent.symbol != symbol or recent.timeframe != timeframe:
            raise ChartReviewContextError(
                "recent_candles entry does not match selected symbol/timeframe"
            )

    return ChartReviewContext(
        context_version=CHART_REVIEW_CONTEXT_VERSION,
        selected_symbol=symbol,
        selected_timeframe=timeframe,
        candle=candle,
        features=features,
        signal=signal,
        market_data_as_of=market_data_as_of,
        recent_candles=recent_candles,
    )
