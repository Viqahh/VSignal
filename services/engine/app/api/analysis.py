"""Deterministic Decision-Support Analysis HTTP boundary (A3B1 + A3B2).

``GET /api/v1/analysis/{symbol}?timeframe=H1`` composes the accepted A3A
`build_analysis_snapshot()` over server-owned, authoritative Binance
candles fetched via the accepted `MarketDataService`/`BinanceSpotProvider`
— the client supplies only `symbol`/`timeframe`; no candle, current
price, indicator, technical score, signal strength, Technical Bias, risk
entry/stop/target, provider, timestamp, or feature/strategy/risk version
is ever accepted from the request and trusted as fact.

A3B2 adds a real, server-owned `ReferenceQuote` — a fresh Binance Spot
last-executed-trade observation (`app.reference_quotes`) — so
`risk_scenario` can become `AVAILABLE` when one is usable. A missing,
rate-limited, stale, or invalid quote degrades only `risk_scenario` to
`UNAVAILABLE_NO_REFERENCE_ENTRY`; it never fails the request, and
`candle.close` is never substituted as a fabricated reference entry. No
AI provider is called, no chart image is accepted, and no persistence
write occurs.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from app.analysis import AnalysisError
from app.analysis.models import DecisionSupportAnalysis
from app.config import settings
from app.history.signing import sign_artifact
from app.market_data.errors import MarketDataError
from app.market_data.service import MarketDataService
from app.reference_quotes import BinanceReferenceQuoteProvider, ReferenceQuoteService
from app.snapshot_signing import (
    EXPLANATION_SNAPSHOT_HEADER,
    sign_explanation_snapshot,
)

from .analysis_service import AnalysisHttpService, default_clock
from .market_data import get_service as get_market_data_service

router = APIRouter(prefix="/api/v1/analysis", tags=["analysis"])

#: HTTP status for each stable A3A error code (`app.analysis.errors`).
#: `INVALID_REFERENCE_QUOTE` is not reachable here — `ReferenceQuoteService`
#: (see `app.reference_quotes`) already validates any `ReferenceQuote` it
#: builds and returns `None` rather than propagating that error.
#: `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` is likewise not
#: reachable — this route never calls
#: `AnalysisBuildResult.build_analysis_context()`. Both are still mapped
#: safely rather than left to fall through to the generic 500 handler.
_ANALYSIS_ERROR_HTTP_STATUS: dict[str, int] = {
    "EMPTY_MARKET_DATA": 503,
    "INSUFFICIENT_FEATURE_HISTORY": 503,
    "INVALID_MARKET_DATA": 502,
    "MISALIGNED_ANALYSIS_INPUT": 500,
    "INVALID_REFERENCE_QUOTE": 500,
    "EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE": 500,
}


def get_clock() -> Callable[[], datetime]:
    """Injectable server-clock boundary. Production default is the real
    UTC wall clock (`default_clock`); tests override this dependency
    with a fixed datetime so the requested acquisition range and
    closed-candle-filtering behavior are deterministic offline."""
    return default_clock


def get_quote_service() -> Iterator[ReferenceQuoteService]:
    """Server-owned reference-quote dependency: constructs a
    `BinanceReferenceQuoteProvider` against the same configured
    `settings.binance_base_url` the frozen legacy market-data dependency
    uses (no second base URL, no API key), and closes its owned `httpx`
    client after the request — mirroring
    `app.api.market_data.get_service`'s own lifecycle pattern, without
    modifying that frozen module. Every A3B1/A3B2 test overrides this
    dependency; none may reach the real Binance API (see
    `tests/api/conftest.py`)."""
    provider = BinanceReferenceQuoteProvider(settings.binance_base_url)
    try:
        yield ReferenceQuoteService(provider)
    finally:
        provider.close()


@router.get("/{symbol}", response_model=DecisionSupportAnalysis)
def get_analysis(
    symbol: str,
    timeframe: str,
    response: Response,
    market_data_service: Annotated[MarketDataService, Depends(get_market_data_service)],
    quote_service: Annotated[ReferenceQuoteService, Depends(get_quote_service)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> DecisionSupportAnalysis:
    service = AnalysisHttpService(market_data_service, quote_service=quote_service, clock=clock)
    try:
        result = service.build_analysis(symbol=symbol, timeframe=timeframe)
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

    # D99 (A5): sign the exact returned artifact for an optional
    # save-to-History capability. Never changes the response body/status;
    # a missing/malformed signing configuration silently omits the
    # header rather than affecting this accepted A3B1/A3B2 route.
    token = sign_artifact("ANALYSIS", result.analysis)
    if token is not None:
        response.headers["X-VSignal-History-Capture"] = token
    explanation_token = sign_explanation_snapshot("ANALYSIS", result.analysis)
    if explanation_token is not None:
        response.headers[EXPLANATION_SNAPSHOT_HEADER] = explanation_token

    return result.analysis
