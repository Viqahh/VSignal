"""Capability-aware authoritative analysis acquisition for Chart Review."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from app.chart_review import (
    ChartReviewContext,
    build_chart_review_context_v2,
    build_cross_asset_chart_review_context,
)
from app.cross_asset.capability import DataKind, verified_capabilities_for
from app.cross_asset.domain import CANONICAL_INSTRUMENTS, validate_instrument
from app.cross_asset.providers import CrossAssetCandle
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.runtime import CapabilityUnavailable, DataShape
from app.market_data.symbols import SUPPORTED_SYMBOLS, validate_symbol
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.acquisition import TradingModeMarketDataService
from app.trading_modes.analysis import build_analysis_snapshot_v2
from app.trading_modes.domain import (
    TIMEFRAME_TO_BINANCE_V2,
    TradingStyle,
    validate_timeframe_v2,
)

from .analysis_service import default_clock
from .cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    CrossAssetMarketDataGateway,
)


def eligible_chart_review_timeframes(symbol: str) -> tuple[str, ...]:
    """Verified genuine-OHLC timeframes for one canonical market."""
    if symbol in SUPPORTED_SYMBOLS:
        return tuple(TIMEFRAME_TO_BINANCE_V2)
    if symbol not in CANONICAL_INSTRUMENTS:
        return ()
    verified = verified_capabilities_for(symbol)
    return tuple(
        timeframe
        for timeframe in TIMEFRAME_TO_BINANCE_V2
        if any(
            evidence.timeframe == timeframe
            and evidence.data_kind in (DataKind.INTRADAY_CANDLES, DataKind.D1_CANDLES)
            for evidence in verified
        )
    )


def validate_chart_review_selection(*, symbol: str, timeframe: str) -> tuple[str, str]:
    canonical_timeframe = validate_timeframe_v2(timeframe)
    if symbol in SUPPORTED_SYMBOLS:
        return validate_symbol(symbol), canonical_timeframe
    if symbol not in CANONICAL_INSTRUMENTS:
        # Preserve the accepted crypto error code for a symbol outside both
        # canonical universes.
        return validate_symbol(symbol), canonical_timeframe
    canonical_symbol = validate_instrument(symbol)
    if canonical_timeframe not in eligible_chart_review_timeframes(canonical_symbol):
        raise CapabilityUnavailable(
            f"'{canonical_symbol}' has no verified Chart Review OHLC capability "
            f"for '{canonical_timeframe}'"
        )
    return canonical_symbol, canonical_timeframe


def _automatic_style(timeframe: str) -> TradingStyle:
    if timeframe in ("M1", "M5"):
        return TradingStyle.SCALPING
    if timeframe in ("M15", "M30", "H1"):
        return TradingStyle.DAY_TRADE
    return TradingStyle.SWING


class ChartReviewAnalysisService:
    """Build the trusted Chart Review context through accepted analysis paths."""

    def __init__(
        self,
        crypto_market_data: TradingModeMarketDataService,
        cross_asset_gateway: CrossAssetMarketDataGateway,
        *,
        clock: Callable[[], datetime] = default_clock,
    ) -> None:
        self._crypto_market_data = crypto_market_data
        self._cross_asset_gateway = cross_asset_gateway
        self._clock = clock

    def build_chart_review_context(self, *, symbol: str, timeframe: str) -> ChartReviewContext:
        canonical_symbol, canonical_timeframe = validate_chart_review_selection(
            symbol=symbol, timeframe=timeframe
        )
        reference_time = self._clock()
        style = _automatic_style(canonical_timeframe)

        if canonical_symbol in SUPPORTED_SYMBOLS:
            candles = self._crypto_market_data.get_analysis_history(
                symbol=canonical_symbol,
                timeframe=canonical_timeframe,
                reference_time=reference_time,
            )
            build = build_analysis_snapshot_v2(candles, trading_style=style)
            return build_chart_review_context_v2(
                symbol=canonical_symbol,
                timeframe=canonical_timeframe,
                candle=build.candle,
                features=build.features,
                signal=build.signal,
                market_data_as_of=build.market_data_as_of,
                recent_candles=build.recent_candles,
            )

        build = CrossAssetAnalysisService(
            self._cross_asset_gateway, clock=lambda: reference_time
        ).build(
            instrument=canonical_symbol,
            timeframe=canonical_timeframe,
            style=style,
            strategy=StrategyFamily.AUTO,
        )
        if build.capability.data_shape is not DataShape.OHLC:
            raise CapabilityUnavailable("Chart Review requires genuine OHLC data")
        observations = tuple(
            item
            for item in build.observations
            if isinstance(item, (CrossAssetCandle, DailyOhlcBar))
        )
        if len(observations) != len(build.observations):
            raise CapabilityUnavailable("Chart Review requires genuine OHLC data")
        return build_cross_asset_chart_review_context(
            analysis=build.analysis,
            observations=observations,
        )


__all__ = [
    "ChartReviewAnalysisService",
    "eligible_chart_review_timeframes",
    "validate_chart_review_selection",
]
