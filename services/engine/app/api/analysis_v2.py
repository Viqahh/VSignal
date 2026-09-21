"""``decision-support-analysis-v0.2`` HTTP boundary (A8C).

``GET /api/v2/analysis/{symbol}?timeframe=&trading_style=`` composes the
accepted A8C `build_analysis_snapshot_v2()` over server-owned, authoritative
Binance candles fetched via `TradingModeMarketDataService` and a real,
server-owned `ReferenceQuote` via the accepted `ReferenceQuoteService` — the
client supplies only `symbol`/`timeframe`/`trading_style`; no candle,
current price, indicator, technical score, signal strength, Technical Bias,
risk entry/stop/target, provider, timestamp, feature/strategy/risk version,
or `strategy` selector is ever accepted from the request and trusted as
fact.

A missing, rate-limited, stale, or invalid reference quote degrades only
`risk_scenario` to `UNAVAILABLE_NO_REFERENCE_ENTRY`; it never fails the
request, and `candle.close` is never substituted as a fabricated reference
entry. No AI provider is called (no Gemini/`app.explanations`/
`app.chart_review` import), no History capture/signing occurs (no
`X-VSignal-History-Capture` header, no `sign_artifact()` call — A5 History
does not gain a v2 artifact contract in A8), and this module never imports
or modifies the accepted v1 `app/api/analysis.py`/`app/api/analysis_service.py`.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.analysis import AnalysisError
from app.config import settings
from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import MarketDataError
from app.reference_quotes import BinanceReferenceQuoteProvider, ReferenceQuoteService
from app.trading_modes.acquisition import TradingModeMarketDataService
from app.trading_modes.analysis import DecisionSupportAnalysisV2
from app.trading_modes.domain import UnsupportedTradingStyle

from .analysis_v2_service import AnalysisV2HttpService, default_clock

router = APIRouter(prefix="/api/v2/analysis", tags=["analysis-v2"])

#: HTTP status for each stable A8C analysis error code
#: (`app.analysis.errors`, reused unmodified).
_ANALYSIS_ERROR_HTTP_STATUS: dict[str, int] = {
    "EMPTY_MARKET_DATA": 503,
    "INSUFFICIENT_FEATURE_HISTORY": 503,
    "INVALID_MARKET_DATA": 502,
    "MISALIGNED_ANALYSIS_INPUT": 500,
    "INVALID_REFERENCE_QUOTE": 500,
}


def get_clock() -> Callable[[], datetime]:
    """Injectable server-clock boundary, mirroring the accepted v1
    `get_clock` dependency. Production default is the real UTC wall clock;
    tests override this dependency with a fixed datetime."""
    return default_clock


def get_market_data_service() -> Iterator[TradingModeMarketDataService]:
    """Server-owned v2 market-history dependency: constructs a
    `BinanceSpotProvider` against the same configured
    `settings.binance_base_url` the frozen legacy market-data dependency
    uses, and closes its owned `httpx` client after the request. Never uses
    the legacy `MarketDataService`."""
    provider = BinanceSpotProvider(settings.binance_base_url)
    try:
        yield TradingModeMarketDataService(provider)
    finally:
        provider.close()


def get_quote_service() -> Iterator[ReferenceQuoteService]:
    """Server-owned reference-quote dependency, mirroring the accepted A3B2
    `get_quote_service` dependency exactly — the same
    `BinanceReferenceQuoteProvider`/`ReferenceQuoteService` pair, never a
    new `ReferenceQuoteV2`/second provider."""
    provider = BinanceReferenceQuoteProvider(settings.binance_base_url)
    try:
        yield ReferenceQuoteService(provider)
    finally:
        provider.close()


@router.get("/{symbol}", response_model=DecisionSupportAnalysisV2)
def get_analysis_v2(
    symbol: str,
    timeframe: str,
    trading_style: str,
    market_data_service: Annotated[
        TradingModeMarketDataService, Depends(get_market_data_service)
    ],
    quote_service: Annotated[ReferenceQuoteService, Depends(get_quote_service)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> DecisionSupportAnalysisV2:
    service = AnalysisV2HttpService(market_data_service, quote_service, clock=clock)
    try:
        result = service.build_analysis(
            symbol=symbol, timeframe=timeframe, trading_style=trading_style
        )
    except UnsupportedTradingStyle as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except MarketDataError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except AnalysisError as exc:
        raise HTTPException(
            status_code=_ANALYSIS_ERROR_HTTP_STATUS.get(exc.code, 500),
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "INTERNAL_ERROR",
                "message": "an unexpected internal error occurred",
            },
        ) from exc

    return result.analysis
