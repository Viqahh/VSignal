"""VSignal Engine FastAPI application.

Phase 1: deterministic health endpoint.
Phase 2: read-only Binance Spot market-data endpoint.
A3B1: deterministic Decision-Support Analysis endpoint (no AI, no
live ReferenceQuote yet, no persistence).

No indicators/signal/risk computation, persistence, or AI call lives in
this module or under `app/api/` — the analysis endpoint composes the
already-accepted `app.analysis.build_analysis_snapshot()` over
server-owned market data; it never reimplements that logic here.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.analysis import router as analysis_router
from app.api.market_data import router as market_data_router
from app.config import SERVICE_NAME

app = FastAPI(title="VSignal Engine", version="0.3.0")
app.include_router(market_data_router)
app.include_router(analysis_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check.

    Returns a fixed payload. It does not check PostgreSQL or the market-data
    provider and must not be read as a health signal for either.
    """
    return {"status": "ok", "service": SERVICE_NAME}
