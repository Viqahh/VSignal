"""Server-owned v2 market-data + reference-quote acquisition composed with
the accepted A8C `build_analysis_snapshot_v2()` for the v2 analysis HTTP
boundary.

No FastAPI import here — a plain service layer, mirroring the accepted
`AnalysisHttpService`'s shape. Every input (`symbol`/`timeframe`/
`trading_style`) is canonicalized *before* any market-data or reference-quote
provider call, so an invalid v2 request causes zero provider traffic. Uses
ONE `reference_time` from the injected clock for both v2 candle acquisition
and reference-quote freshness evaluation.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from app.market_data.symbols import validate_symbol
from app.reference_quotes import ReferenceQuoteService
from app.trading_modes.acquisition import TradingModeMarketDataService
from app.trading_modes.analysis import AnalysisBuildResultV2, build_analysis_snapshot_v2
from app.trading_modes.domain import TradingStyle, validate_timeframe_v2, validate_trading_style


def default_clock() -> datetime:
    """Production default server clock. Tests inject a fixed UTC datetime
    instead, so acquisition range and quote-freshness evaluation are
    deterministic offline."""
    return datetime.now(tz=UTC)


class AnalysisV2HttpService:
    """Composes ONLY `TradingModeMarketDataService`,
    `ReferenceQuoteService`, and `build_analysis_snapshot_v2()`. No Gemini,
    no DB, no History, no `strategy` parameter."""

    def __init__(
        self,
        market_data_service: TradingModeMarketDataService,
        quote_service: ReferenceQuoteService,
        *,
        clock: Callable[[], datetime] = default_clock,
    ) -> None:
        self._market_data_service = market_data_service
        self._quote_service = quote_service
        self._clock = clock

    def build_analysis(
        self, *, symbol: str, timeframe: str, trading_style: str | TradingStyle
    ) -> AnalysisBuildResultV2:
        # Canonicalize symbol/timeframe/trading_style before any provider
        # call -- an invalid value in any of the three must cause zero
        # market-data AND zero reference-quote provider traffic.
        canonical_symbol = validate_symbol(symbol)
        validate_timeframe_v2(timeframe)
        canonical_style = validate_trading_style(trading_style)

        reference_time = self._clock()

        reference_quote = self._quote_service.fetch_reference_quote(
            symbol=canonical_symbol, reference_time=reference_time
        )

        candles = self._market_data_service.get_analysis_history(
            symbol=symbol, timeframe=timeframe, reference_time=reference_time
        )

        return build_analysis_snapshot_v2(
            candles, trading_style=canonical_style, reference_quote=reference_quote
        )
