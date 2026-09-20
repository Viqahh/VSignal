"""VSignal Engine FastAPI application.

Phase 1: deterministic health endpoint.
Phase 2: read-only Binance Spot market-data endpoint.
A3B1/A3B2: deterministic Decision-Support Analysis endpoint, enriched
with a real, server-owned Binance Spot last-trade `ReferenceQuote` when
available (no persistence).
A3B3: public AI Explanation + Chart Review HTTP orchestration over the
already-accepted A1/A2 services — AI failure never destroys the
deterministic analysis; `GET /api/v1/analysis/{symbol}` itself remains
exactly the deterministic A3B1/A3B2 endpoint, unaffected by A3B3.

No indicators/signal/risk computation, persistence, or AI provider
implementation lives in this module or under `app/api/` — the analysis
endpoint composes the already-accepted
`app.analysis.build_analysis_snapshot()` over server-owned market data,
and the A3B3 routes orchestrate the already-accepted
`app.explanations.ExplanationService`/`app.chart_review.ChartReviewService`
over that same server-owned analysis; none of that logic is reimplemented
here.
"""

from __future__ import annotations

from fastapi import FastAPI

from app.api.analysis import router as analysis_router
from app.api.chart_review import router as chart_review_router
from app.api.explanations import router as explanations_router
from app.api.market_data import router as market_data_router
from app.config import SERVICE_NAME

app = FastAPI(title="VSignal Engine", version="0.4.0")
app.include_router(market_data_router)
app.include_router(analysis_router)
app.include_router(explanations_router)
app.include_router(chart_review_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check.

    Returns a fixed payload. It does not check PostgreSQL or the market-data
    provider and must not be read as a health signal for either.
    """
    return {"status": "ok", "service": SERVICE_NAME}
