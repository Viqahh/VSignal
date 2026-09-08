"""Read-only market-data endpoint.

``GET /api/v1/market-data/{symbol}/candles?timeframe=&start=&end=``

Returns normalized, closed candles. Never returns raw Binance arrays, and
provider/validation failures produce a stable ``{"detail": {"code", "message"}}``
body with no stack trace.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.config import settings
from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import MarketDataError
from app.market_data.service import MarketDataService

router = APIRouter(prefix="/api/v1/market-data", tags=["market-data"])


def get_service() -> Iterator[MarketDataService]:
    provider = BinanceSpotProvider(settings.binance_base_url)
    try:
        yield MarketDataService(provider)
    finally:
        provider.close()


@router.get("/{symbol}/candles")
def get_candles(
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    service: Annotated[MarketDataService, Depends(get_service)],
) -> dict:
    try:
        candles = service.get_candles(
            symbol=symbol, timeframe=timeframe, start=start, end=end
        )
    except MarketDataError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    return {
        "symbol": symbol.strip().upper(),
        "timeframe": timeframe.strip().upper(),
        "count": len(candles),
        "candles": [candle.model_dump(mode="json") for candle in candles],
    }
