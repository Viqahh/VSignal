"""Server-owned v3 market-data + NEWS + reference-quote acquisition composed
with the A9C `build_analysis_snapshot_v3()` for the v3 analysis HTTP
boundary.

No FastAPI import here -- a plain service layer, mirroring the accepted
`AnalysisV2HttpService`'s shape. Every input (`symbol`/`timeframe`/
`trading_style`/`strategy_family`) is canonicalized *before* any market-
data, NEWS, or reference-quote provider call, so an invalid v3 request
causes zero provider traffic. Uses ONE `reference_time` from the injected
clock for market acquisition, NEWS query/freshness, reference-quote
freshness, and analysis composition.

Provider call discipline: a manual technical family never calls the NEWS
provider; manual `NEWS` and `AUTO` each call it exactly once; Alpha
Vantage is never called twice in one analysis request.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from app.market_data.symbols import validate_symbol
from app.multi_strategy.analysis import AnalysisBuildResultV3, build_analysis_snapshot_v3
from app.multi_strategy.domain import StrategyFamily, validate_strategy_family
from app.multi_strategy.news import NewsService
from app.reference_quotes import ReferenceQuoteService
from app.trading_modes.acquisition import TradingModeMarketDataService
from app.trading_modes.domain import TradingStyle, validate_timeframe_v2, validate_trading_style


def default_clock() -> datetime:
    """Production default server clock. Tests inject a fixed UTC datetime
    instead, so acquisition range and NEWS/quote-freshness evaluation are
    deterministic offline."""
    return datetime.now(tz=UTC)


class AnalysisV3HttpService:
    """Composes ONLY `TradingModeMarketDataService`, `NewsService`,
    `ReferenceQuoteService`, and `build_analysis_snapshot_v3()`. No Gemini,
    no DB, no History."""

    def __init__(
        self,
        market_data_service: TradingModeMarketDataService,
        news_service: NewsService,
        quote_service: ReferenceQuoteService,
        *,
        clock: Callable[[], datetime] = default_clock,
    ) -> None:
        self._market_data_service = market_data_service
        self._news_service = news_service
        self._quote_service = quote_service
        self._clock = clock

    def build_analysis(
        self,
        *,
        symbol: str,
        timeframe: str,
        trading_style: str | TradingStyle,
        strategy_family: str | StrategyFamily,
    ) -> AnalysisBuildResultV3:
        # Canonicalize every input before any provider call -- an invalid
        # value in any of the four must cause zero market-data, zero NEWS,
        # and zero reference-quote provider traffic.
        canonical_symbol = validate_symbol(symbol)
        validate_timeframe_v2(timeframe)
        canonical_style = validate_trading_style(trading_style)
        canonical_family = validate_strategy_family(strategy_family)

        reference_time = self._clock()

        candles = self._market_data_service.get_analysis_history(
            symbol=symbol, timeframe=timeframe, reference_time=reference_time
        )

        news_fetch_result = None
        if canonical_family in (StrategyFamily.NEWS, StrategyFamily.AUTO):
            news_fetch_result = self._news_service.fetch(
                symbol=canonical_symbol, reference_time=reference_time
            )

        reference_quote = None
        # No reference-quote call can produce a usable risk decision when
        # manual NEWS has no provider result to evaluate against -- skip
        # that provider call entirely in that one case.
        skip_quote = (
            canonical_family is StrategyFamily.NEWS
            and news_fetch_result is not None
            and news_fetch_result.status.value == "UNAVAILABLE"
        )
        if not skip_quote:
            reference_quote = self._quote_service.fetch_reference_quote(
                symbol=canonical_symbol, reference_time=reference_time
            )

        return build_analysis_snapshot_v3(
            candles,
            trading_style=canonical_style,
            requested_strategy_family=canonical_family,
            reference_time=reference_time,
            reference_quote=reference_quote,
            news_fetch_result=news_fetch_result,
        )
