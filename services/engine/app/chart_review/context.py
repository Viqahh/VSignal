"""Server-owned authoritative context for Chart Review.

The context contains only the small, common set of facts reconciliation
actually needs. Crypto and cross-asset acquisition/analysis remain owned by
their accepted services; this module validates and projects those trusted
results. There is deliberately no client deserializer for this model.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from pydantic import BaseModel

from app.cross_asset.providers import CrossAssetCandle
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.runtime import FEATURE_VERSION as CROSS_ASSET_FEATURE_VERSION
from app.cross_asset.runtime import CrossAssetAnalysis, DataShape
from app.features.models import FEATURE_VERSION, FeatureRow
from app.market_data.models import Candle, DecimalStr
from app.market_data.symbols import SUPPORTED_SYMBOLS, TIMEFRAME_SECONDS
from app.multi_strategy.domain import STRATEGY_VERSIONS
from app.signals import STRATEGY_VERSION
from app.signals.models import Direction, SignalDecision
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2
from app.trading_modes.features import FEATURE_VERSION_V2
from app.trading_modes.signal import BASELINE_STRATEGY_VERSION_V2

from .models import CHART_REVIEW_CONTEXT_VERSION


class ChartReviewContextError(ValueError):
    """Raised when trusted analysis inputs are inconsistent or unsafe."""


class ChartReviewCandle(BaseModel):
    """The authoritative OHLC subset Chart Review needs.

    D1 cross-asset bars retain their provider-supplied session ``date``;
    they are never widened into an invented UTC datetime.
    """

    model_config = {"frozen": True}

    symbol: str
    timeframe: str
    open_time: datetime | date
    close_time: datetime | None = None
    close: DecimalStr
    provider: str
    is_closed: bool = True


class ChartReviewFeatureFacts(BaseModel):
    model_config = {"frozen": True}

    feature_version: str
    atr14: float | None


class ChartReviewSignalFacts(BaseModel):
    model_config = {"frozen": True}

    strategy_version: str
    direction: Direction
    analysis_open_time: datetime | date


class ChartReviewContext(BaseModel):
    model_config = {"frozen": True}

    context_version: str
    selected_symbol: str
    selected_timeframe: str
    candle: ChartReviewCandle
    features: ChartReviewFeatureFacts
    signal: ChartReviewSignalFacts
    market_data_as_of: datetime
    recent_candles: tuple[ChartReviewCandle, ...] = ()


def _require_utc(value: datetime, name: str) -> None:
    if value.utcoffset() != timedelta(0):
        raise ChartReviewContextError(f"{name} must be a timezone-aware UTC (+00:00) datetime")


def _project_crypto_candle(candle: Candle) -> ChartReviewCandle:
    return ChartReviewCandle(
        symbol=candle.symbol,
        timeframe=candle.timeframe,
        open_time=candle.open_time,
        close_time=candle.close_time,
        close=candle.close,
        provider=candle.provider,
        is_closed=candle.is_closed,
    )


def _build_crypto_context(
    *,
    symbol: str,
    timeframe: str,
    candle: Candle,
    features: FeatureRow,
    signal: SignalDecision,
    market_data_as_of: datetime,
    recent_candles: tuple[Candle, ...],
    allowed_timeframes: dict[str, int],
    expected_feature_version: str,
    expected_strategy_version: str,
) -> ChartReviewContext:
    if symbol not in SUPPORTED_SYMBOLS:
        raise ChartReviewContextError(
            f"unsupported selected symbol: {symbol!r}; "
            f"allowed: {', '.join(sorted(SUPPORTED_SYMBOLS))}"
        )
    if timeframe not in allowed_timeframes:
        raise ChartReviewContextError(
            f"unsupported selected timeframe: {timeframe!r}; "
            f"allowed: {', '.join(allowed_timeframes)}"
        )

    for value, name in (
        (candle.open_time, "candle.open_time"),
        (candle.close_time, "candle.close_time"),
        (candle.fetched_at, "candle.fetched_at"),
        (features.open_time, "features.open_time"),
        (signal.analysis_open_time, "signal.analysis_open_time"),
        (market_data_as_of, "market_data_as_of"),
    ):
        _require_utc(value, name)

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
    if features.feature_version != expected_feature_version:
        raise ChartReviewContextError(
            f"unsupported feature_version: expected {expected_feature_version!r}, "
            f"got {features.feature_version!r}"
        )
    if signal.strategy_version != expected_strategy_version:
        raise ChartReviewContextError(
            f"unsupported strategy_version: expected {expected_strategy_version!r}, "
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
        if not recent.is_closed:
            raise ChartReviewContextError("recent_candles entry must be closed")

    return ChartReviewContext(
        context_version=CHART_REVIEW_CONTEXT_VERSION,
        selected_symbol=symbol,
        selected_timeframe=timeframe,
        candle=_project_crypto_candle(candle),
        features=ChartReviewFeatureFacts(
            feature_version=features.feature_version,
            atr14=features.atr14,
        ),
        signal=ChartReviewSignalFacts(
            strategy_version=signal.strategy_version,
            direction=signal.direction,
            analysis_open_time=signal.analysis_open_time,
        ),
        market_data_as_of=market_data_as_of,
        recent_candles=tuple(_project_crypto_candle(item) for item in recent_candles),
    )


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
    """Project the accepted legacy crypto analysis into Chart Review."""
    return _build_crypto_context(
        symbol=symbol,
        timeframe=timeframe,
        candle=candle,
        features=features,
        signal=signal,
        market_data_as_of=market_data_as_of,
        recent_candles=recent_candles,
        allowed_timeframes=TIMEFRAME_SECONDS,
        expected_feature_version=FEATURE_VERSION,
        expected_strategy_version=STRATEGY_VERSION,
    )


def build_chart_review_context_v2(
    *,
    symbol: str,
    timeframe: str,
    candle: Candle,
    features: FeatureRow,
    signal: SignalDecision,
    market_data_as_of: datetime,
    recent_candles: tuple[Candle, ...] = (),
) -> ChartReviewContext:
    """Project an accepted seven-timeframe crypto analysis."""
    return _build_crypto_context(
        symbol=symbol,
        timeframe=timeframe,
        candle=candle,
        features=features,
        signal=signal,
        market_data_as_of=market_data_as_of,
        recent_candles=recent_candles,
        allowed_timeframes=TIMEFRAME_SECONDS_V2,
        expected_feature_version=FEATURE_VERSION_V2,
        expected_strategy_version=BASELINE_STRATEGY_VERSION_V2,
    )


def build_cross_asset_chart_review_context(
    *,
    analysis: CrossAssetAnalysis,
    observations: tuple[CrossAssetCandle | DailyOhlcBar, ...],
) -> ChartReviewContext:
    """Project accepted cross-asset OHLC analysis into Chart Review."""
    if analysis.data_shape is not DataShape.OHLC or analysis.timeframe is None:
        raise ChartReviewContextError("Chart Review requires a verified OHLC capability")
    if not observations:
        raise ChartReviewContextError("Chart Review requires authoritative OHLC observations")
    _require_utc(analysis.generated_at, "analysis.generated_at")

    projected: list[ChartReviewCandle] = []
    for observation in observations:
        if observation.instrument != analysis.instrument:
            raise ChartReviewContextError("cross-asset observation instrument mismatch")
        provider = (
            observation.provider.value
            if isinstance(observation, CrossAssetCandle)
            else observation.provider
        )
        if provider != analysis.provider:
            raise ChartReviewContextError("cross-asset observation provider mismatch")
        if isinstance(observation, CrossAssetCandle):
            if observation.timeframe != analysis.timeframe or not observation.is_closed:
                raise ChartReviewContextError("cross-asset candle timeframe/closed state mismatch")
            open_time: datetime | date = observation.open_time
            _require_utc(open_time, "observations[].open_time")
        else:
            if analysis.timeframe != "D1":
                raise ChartReviewContextError("date-keyed OHLC is valid only for D1")
            open_time = observation.session_date
        projected.append(
            ChartReviewCandle(
                symbol=analysis.instrument,
                timeframe=analysis.timeframe,
                open_time=open_time,
                close=observation.close,
                provider=provider,
            )
        )

    latest = projected[-1]
    if latest.open_time.isoformat().replace("+00:00", "Z") != analysis.latest_observation:
        raise ChartReviewContextError("cross-asset latest observation mismatch")
    atr = next((item.value for item in analysis.indicators if item.indicator == "ATR14"), None)
    if atr is None:
        raise ChartReviewContextError("cross-asset OHLC analysis is missing ATR14")

    return ChartReviewContext(
        context_version=CHART_REVIEW_CONTEXT_VERSION,
        selected_symbol=analysis.instrument,
        selected_timeframe=analysis.timeframe,
        candle=latest,
        features=ChartReviewFeatureFacts(
            feature_version=CROSS_ASSET_FEATURE_VERSION,
            atr14=float(atr),
        ),
        signal=ChartReviewSignalFacts(
            strategy_version=STRATEGY_VERSIONS[analysis.strategy_used],
            direction=analysis.direction,
            analysis_open_time=latest.open_time,
        ),
        market_data_as_of=analysis.generated_at,
        recent_candles=tuple(projected),
    )
