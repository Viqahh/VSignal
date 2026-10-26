"""``decision-support-analysis-v0.3`` HTTP boundary (A9C).

``GET /api/v3/analysis/{symbol}?timeframe=&trading_style=&strategy_family=``
composes the accepted A9C `build_analysis_snapshot_v3()` over server-owned,
authoritative Binance candles (`TradingModeMarketDataService`), a
server-owned Alpha Vantage NEWS provider (`NewsService`, provider `None`
when no API key is configured), and a real, server-owned `ReferenceQuote`
(`ReferenceQuoteService`) -- the client supplies only
`symbol`/`timeframe`/`trading_style`/`strategy_family`; no candle, current
price, indicator, strategy score/strength, direction, risk entry/stop/
target, NEWS ticker/URL/`event_id`/`published_at`/reaction/sentiment,
provider, timestamp, or feature/strategy/risk/router version is ever
accepted from the request and trusted as fact.

A missing, rate-limited, or invalid NEWS provider result degrades only
`strategy_analysis` (manual `NEWS`) or continues technical `AUTO` routing
with a recorded degradation (`AUTO`) -- it is never surfaced as an HTTP
error. A missing/stale/invalid reference quote degrades only
`risk_scenario`; `candle.close` is never substituted as a fabricated
reference entry. No AI provider is called, no History capture/signing
occurs, and this module never imports or modifies the accepted v1/v2
`app/api/analysis*.py` files.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from app.analysis import AnalysisError
from app.config import settings
from app.forward_tracking.runtime.hook import (
    ForwardTrackingUnavailable,
    track_crypto_analysis_v3,
)
from app.history.signing import sign_artifact
from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import MarketDataError
from app.multi_strategy.analysis import DecisionSupportAnalysisV3
from app.multi_strategy.errors import UnsupportedStrategyFamilyError
from app.multi_strategy.news import NewsService
from app.multi_strategy.news_provider import AlphaVantageNewsProvider
from app.multi_strategy.settings import NewsSettings
from app.reference_quotes import BinanceReferenceQuoteProvider, ReferenceQuoteService
from app.snapshot_signing import (
    EXPLANATION_SNAPSHOT_HEADER,
    sign_explanation_snapshot,
)
from app.trading_modes.acquisition import TradingModeMarketDataService
from app.trading_modes.domain import UnsupportedTradingStyle

from .analysis_v3_service import AnalysisV3HttpService, default_clock

router = APIRouter(prefix="/api/v3/analysis", tags=["analysis-v3"])

#: HTTP status for each stable A9C analysis error code (`app.analysis.errors`,
#: reused unmodified).
_ANALYSIS_ERROR_HTTP_STATUS: dict[str, int] = {
    "EMPTY_MARKET_DATA": 503,
    "INSUFFICIENT_FEATURE_HISTORY": 503,
    "INVALID_MARKET_DATA": 502,
    "MISALIGNED_ANALYSIS_INPUT": 500,
    "INVALID_REFERENCE_QUOTE": 500,
}


def get_clock() -> Callable[[], datetime]:
    """Injectable server-clock boundary, mirroring the accepted v2
    `get_clock` dependency."""
    return default_clock


def get_market_data_service() -> Iterator[TradingModeMarketDataService]:
    """Server-owned v3 market-history dependency -- the same
    `BinanceSpotProvider` construction the accepted v2 dependency uses."""
    provider = BinanceSpotProvider(settings.binance_base_url)
    try:
        yield TradingModeMarketDataService(provider)
    finally:
        provider.close()


def get_news_service() -> Iterator[NewsService]:
    """Server-owned NEWS dependency. A missing API key means the provider
    is unavailable, not an application startup failure --
    `NewsService(provider=None)` degrades every NEWS/AUTO request
    gracefully instead."""
    news_settings = NewsSettings()
    if news_settings.alpha_vantage_api_key is None:
        yield NewsService(provider=None)
        return
    provider = AlphaVantageNewsProvider(
        news_settings.alpha_vantage_base_url, news_settings.alpha_vantage_api_key
    )
    try:
        yield NewsService(provider)
    finally:
        provider.close()


def get_quote_service() -> Iterator[ReferenceQuoteService]:
    """Server-owned reference-quote dependency, mirroring the accepted v2
    `get_quote_service` dependency exactly."""
    provider = BinanceReferenceQuoteProvider(settings.binance_base_url)
    try:
        yield ReferenceQuoteService(provider)
    finally:
        provider.close()


@router.get("/{symbol}", response_model=DecisionSupportAnalysisV3)
def get_analysis_v3(
    symbol: str,
    timeframe: str,
    trading_style: str,
    strategy_family: str,
    response: Response,
    market_data_service: Annotated[TradingModeMarketDataService, Depends(get_market_data_service)],
    news_service: Annotated[NewsService, Depends(get_news_service)],
    quote_service: Annotated[ReferenceQuoteService, Depends(get_quote_service)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> DecisionSupportAnalysisV3:
    service = AnalysisV3HttpService(market_data_service, news_service, quote_service, clock=clock)
    try:
        result = service.build_analysis(
            symbol=symbol,
            timeframe=timeframe,
            trading_style=trading_style,
            strategy_family=strategy_family,
        )
    except UnsupportedStrategyFamilyError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "UNSUPPORTED_STRATEGY_FAMILY", "message": str(exc)},
        ) from exc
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

    # A11D: record the forward decision population. Internal side effect
    # only -- the response body and schema below are unchanged. Fails
    # closed so a successfully computed decision cannot escape tracking.
    try:
        track_crypto_analysis_v3(result.analysis)
    except Exception as exc:
        # Sanitized at the boundary, not only inside the hook: any
        # unexpected failure in the tracking path must become this one
        # stable code rather than leaking a connection string, a driver
        # message or a traceback into the response.

        raise HTTPException(
            status_code=500,
            detail={
                "code": ForwardTrackingUnavailable.code,
                "message": ForwardTrackingUnavailable.message,
            },
        ) from exc

    history_token = sign_artifact("ANALYSIS_V3", result.analysis)
    if history_token is not None:
        response.headers["X-VSignal-History-Capture"] = history_token
    explanation_token = sign_explanation_snapshot("ANALYSIS_V3", result.analysis)
    if explanation_token is not None:
        response.headers[EXPLANATION_SNAPSHOT_HEADER] = explanation_token
    return result.analysis
