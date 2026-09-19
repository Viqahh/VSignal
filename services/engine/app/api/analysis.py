"""Deterministic Decision-Support Analysis HTTP boundary (A3B1).

``GET /api/v1/analysis/{symbol}?timeframe=H1`` composes the accepted A3A
`build_analysis_snapshot()` over server-owned, authoritative Binance
candles fetched via the accepted `MarketDataService`/`BinanceSpotProvider`
— the client supplies only `symbol`/`timeframe`; no candle, current
price, indicator, technical score, signal strength, Technical Bias, risk
entry/stop/target, provider, timestamp, or feature/strategy/risk version
is ever accepted from the request and trusted as fact.

This slice (A3B1) has no live `ReferenceQuote` source yet, so every
response is built with `reference_quote=None`: `risk_scenario.status` is
always `UNAVAILABLE_NO_REFERENCE_ENTRY`, and `candle.close` is never
substituted as a fabricated reference entry. No AI provider is called, no
chart image is accepted, and no persistence write occurs.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.analysis import AnalysisError
from app.analysis.models import DecisionSupportAnalysis
from app.market_data.errors import MarketDataError
from app.market_data.service import MarketDataService

from .analysis_service import AnalysisHttpService, default_clock
from .market_data import get_service as get_market_data_service

router = APIRouter(prefix="/api/v1/analysis", tags=["analysis"])

#: HTTP status for each stable A3A error code (`app.analysis.errors`).
#: `INVALID_REFERENCE_QUOTE` and
#: `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` are not reachable in
#: A3B1 — this route never builds a `ReferenceQuote` and never calls
#: `AnalysisBuildResult.build_analysis_context()` — but are still mapped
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


@router.get("/{symbol}", response_model=DecisionSupportAnalysis)
def get_analysis(
    symbol: str,
    timeframe: str,
    market_data_service: Annotated[MarketDataService, Depends(get_market_data_service)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> DecisionSupportAnalysis:
    service = AnalysisHttpService(market_data_service, clock=clock)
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

    return result.analysis
