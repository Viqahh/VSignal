"""A6 Daily Market Scanner / Watchlist public HTTP boundary.

``GET /api/v1/scanner?timeframe=H1`` scans the fixed, four-symbol
canonical VSignal universe (`app.scanner.CANONICAL_SCANNER_UNIVERSE`) at
one client-selected timeframe, reusing the accepted `AnalysisHttpService`
per symbol -- never reimplementing candle acquisition, features,
Technical Bias, or Signal Strength. The client controls only
`timeframe`; there is no symbol/universe/markets query parameter, and an
invalid timeframe is rejected before any provider/network call.

The scanner never resolves a `ReferenceQuote`, never constructs a Gemini
provider, and never reads or writes the A5 History database -- it is a
deterministic market-condition scanner, not a trade-plan, AI, or
persisted-history endpoint. A single market's failure degrades only that
item to `UNAVAILABLE`; the whole scan still returns `200` even if every
market is unavailable. The synchronous `DailyScannerService.scan()` call
runs through `run_in_threadpool` so it never blocks the FastAPI event
loop.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from starlette.concurrency import run_in_threadpool

from app.market_data.service import MarketDataService
from app.scanner import DailyScannerResult
from app.trading_modes.acquisition import TradingModeMarketDataService

from .analysis import get_clock
from .analysis_v2 import get_market_data_service as get_expanded_market_data_service
from .cross_asset_analysis import get_gateway as get_cross_asset_gateway
from .cross_asset_analysis_service import LiveCrossAssetMarketDataGateway
from .errors import deterministic_analysis_http_exception
from .market_data import get_service as get_market_data_service
from .scanner_service import DailyScannerService

router = APIRouter(prefix="/api/v1/scanner", tags=["scanner"])


def get_scanner_service(
    market_data_service: Annotated[MarketDataService, Depends(get_market_data_service)],
    expanded_market_data_service: Annotated[
        TradingModeMarketDataService, Depends(get_expanded_market_data_service)
    ],
    cross_asset_gateway: Annotated[
        LiveCrossAssetMarketDataGateway, Depends(get_cross_asset_gateway)
    ],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> DailyScannerService:
    return DailyScannerService(
        market_data_service,
        expanded_market_data_service=expanded_market_data_service,
        cross_asset_gateway=cross_asset_gateway,
        clock=clock,
    )


@router.get("", response_model=DailyScannerResult)
async def get_scanner(
    timeframe: str,
    service: Annotated[DailyScannerService, Depends(get_scanner_service)],
) -> DailyScannerResult:
    try:
        # The whole synchronous four-symbol scan is offloaded to
        # Starlette's worker thread pool -- it never runs directly on the
        # asyncio event loop, exactly like A5 D101's
        # `service.save_artifact`/`service.save_note` offload.
        return await run_in_threadpool(service.scan, timeframe=timeframe)
    except Exception as exc:
        # Only a failure that prevents constructing/executing the
        # scanner service itself (e.g. an invalid timeframe, rejected
        # before any per-symbol work) reaches here -- a single market's
        # own failure is already handled inside `scan()` as an
        # `UNAVAILABLE` item, never an exception.
        raise deterministic_analysis_http_exception(exc) from exc
