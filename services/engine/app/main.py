"""VSignal Engine FastAPI application.

Phase 1: deterministic health endpoint.
Phase 2: read-only Binance Spot market-data endpoint.

No indicators, signal logic, risk, persistence, or AI — those belong to later
phases.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.market_data import router as market_data_router
from app.config import SERVICE_NAME

app = FastAPI(title="VSignal Engine", version="0.2.0")
app.include_router(market_data_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check.

    Returns a fixed payload. It does not check PostgreSQL or the market-data
    provider and must not be read as a health signal for either.
    """
    return {"status": "ok", "service": SERVICE_NAME}
