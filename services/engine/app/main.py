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
A5 (D99): the History / Journal HTTP boundary
(`app/api/history.py`/`app.history`) persists an exact, already-produced
accepted public artifact from Analysis/Explanation/Chart Review, proven
authentic via an engine-signed capture token — it never recomputes
market/AI state and never modifies any of the routes above beyond
optionally emitting one additional response header.
A6/D163G.2: the Daily Market Scanner HTTP boundary
(`app/api/scanner.py`/`app.scanner`) scans the capability-derived canonical
universe at one client-selected timeframe, reusing accepted crypto and
cross-asset analysis boundaries — deterministic, no AI, no
`ReferenceQuote`, no PostgreSQL/History dependency, no background
scheduler.
A8C (D114): the v2 Decision-Support Analysis HTTP boundary
(`app/api/analysis_v2.py`/`app.trading_modes`) is a new sibling surface,
`GET /api/v2/analysis/{symbol}`, over the expanded seven-timeframe/
`TradingStyle` domain — deterministic, reuses the accepted
`ReferenceQuoteService`, no AI, no History capture, no `strategy`
selector. It never modifies the accepted v1
`app/api/analysis.py`/`app/api/analysis_service.py`, which remain exactly
as accepted.
A9C (D123, DONE / ACCEPTED D127): the v3 Decision-Support Analysis HTTP
boundary (`app/api/analysis_v3.py`/`app.multi_strategy`) is a new sibling
surface, `GET /api/v3/analysis/{symbol}`, adding a client-selected
`strategy_family` (any A9 `StrategyFamily` including deterministic
`AUTO` routing and Alpha Vantage-backed `NEWS`) over the same expanded
v2 timeframe/`TradingStyle` domain — reuses the accepted
`ReferenceQuoteService` unmodified, degrades NEWS/`AUTO` gracefully on
provider failure (never an HTTP error), no History capture, no AI. It
never modifies the accepted v1/v2
`app/api/analysis*.py`/`app.trading_modes` files, which remain exactly
as accepted. D124 closed the single-clock external-review finding (the
Alpha Vantage provider now propagates the one injected request
`reference_time` into every normalized `NewsEvent.fetched_at` instead
of calling an independent wall clock). D125 performed the required
controlled live Alpha Vantage `NEWS_SENTIMENT` smoke — exactly one real
provider request — and it PASSED. D126 closed the post-smoke
documentation-consistency findings. D127 accepted A9C on that lineage
(D123 implementation, D124 hardening, D125 live provider evidence, D126
documentation consistency; final external review PASS, P0=0/P1=0/P2=0),
which also completes A9 — Multi-Strategy Engine + Deterministic AUTO
Router — as a whole; A10 (Historical Signal Evaluation v2) is unlocked
but not implemented, and A11-A14 remain locked.

No indicators/signal/risk computation, persistence, or AI provider
implementation lives in this module or under `app/api/` — the analysis
endpoint composes the already-accepted
`app.analysis.build_analysis_snapshot()` over server-owned market data,
the v2 analysis endpoint composes the already-accepted
`app.trading_modes.analysis.build_analysis_snapshot_v2()`, the v3
analysis endpoint composes the already-accepted
`app.multi_strategy.analysis.build_analysis_snapshot_v3()`, and the A3B3
routes orchestrate the already-accepted
`app.explanations.ExplanationService`/`app.chart_review.ChartReviewService`
over that same server-owned analysis; none of that logic is reimplemented
here.
"""

from __future__ import annotations

import hmac
import os
import time
from collections import deque
from threading import Lock

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.analysis import router as analysis_router
from app.api.analysis_v2 import router as analysis_v2_router
from app.api.analysis_v3 import router as analysis_v3_router
from app.api.chart_review import router as chart_review_router
from app.api.cross_asset_analysis import router as cross_asset_analysis_router
from app.api.cross_assets import router as cross_assets_router
from app.api.explanations import router as explanations_router
from app.api.explanations_v3 import router as explanations_v3_router
from app.api.history import router as history_router
from app.api.local_gold import router as local_gold_router
from app.api.local_gold_exec import router as local_gold_exec_router
from app.api.market_data import router as market_data_router
from app.api.platform import router as platform_router
from app.api.scanner import router as scanner_router
from app.api.snapshot_explanations import router as snapshot_explanations_router
from app.config import SERVICE_NAME
from app.log_redaction import install_provider_log_redaction

# Before any provider client can be constructed: three adapters
# authenticate with a query parameter their vendor documents, and
# `httpx` logs every request URL at INFO. See `app/log_redaction.py`.
install_provider_log_redaction()

app = FastAPI(title="Victory AI Engine", version="0.8.0")

_reference_requests: deque[float] = deque()
_reference_lock = Lock()
_REFERENCE_REQUEST_LIMIT = 240


@app.middleware("http")
async def service_auth(request: Request, call_next):
    """Optional server-to-server credential for a remotely exposed engine."""
    expected = os.environ.get("VSIGNAL_SERVICE_API_TOKEN", "")
    reference_selected = os.environ.get("VSIGNAL_CROSS_ASSET_SOURCE") == "MT5_REFERENCE"
    if reference_selected and not expected:
        return JSONResponse(
            status_code=503,
            content={
                "detail": {"code": "SERVICE_MISCONFIGURED", "message": "service access unavailable"}
            },
        )
    if expected and len(expected.encode()) < 32:
        return JSONResponse(
            status_code=503,
            content={
                "detail": {
                    "code": "SERVICE_MISCONFIGURED",
                    "message": "service access unavailable",
                }
            },
        )
    protected = request.url.path in ("/api/v1", "/api/v2", "/api/v3") or (
        request.url.path.startswith(("/api/v1/", "/api/v2/", "/api/v3/"))
    )
    if expected and protected:
        supplied = request.headers.get("authorization", "")
        if not hmac.compare_digest(supplied, f"Bearer {expected}"):
            return JSONResponse(
                status_code=401,
                content={
                    "detail": {
                        "code": "SERVICE_UNAUTHORIZED",
                        "message": "service access denied",
                    }
                },
            )
    if reference_selected and request.url.path.startswith((
        "/api/v1/cross-assets", "/api/v1/scanner",
    )):
        now = time.monotonic()
        with _reference_lock:
            while _reference_requests and now - _reference_requests[0] >= 60:
                _reference_requests.popleft()
            if len(_reference_requests) >= _REFERENCE_REQUEST_LIMIT:
                return JSONResponse(
                    status_code=429,
                    content={"detail": {"code": "SERVICE_RATE_LIMITED", "message": "try later"}},
                )
            _reference_requests.append(now)
    return await call_next(request)
app.include_router(market_data_router)
app.include_router(analysis_router)
app.include_router(analysis_v2_router)
app.include_router(analysis_v3_router)
app.include_router(explanations_router)
app.include_router(explanations_v3_router)
app.include_router(snapshot_explanations_router)
app.include_router(chart_review_router)
app.include_router(history_router)
app.include_router(scanner_router)
# D156 market-data surface plus D163B's dedicated analysis sibling. Neither
# routes a cross-asset instrument through the accepted crypto analysis APIs.
app.include_router(cross_assets_router)
app.include_router(cross_asset_analysis_router)

# Owner-local MVP route is inert unless explicitly enabled; every handler also
# enforces loopback and its role-specific bearer token.
app.include_router(local_gold_router)
app.include_router(local_gold_exec_router)

# The multi-user platform. Mounted always and inert unless explicitly enabled:
# every handler checks the enable flag first, then refuses anything but
# loopback unless the deployment says otherwise, then authenticates the
# principal. It adds no route to the public surface by being imported.
app.include_router(platform_router)

# A12B: availability gate, NOT authentication. Never read from shared .env.
# A13 must approve both access and publication before a public enablement.
if os.environ.get("VSIGNAL_FORWARD_ANALYTICS_EXPOSED") == "true":
    from app.api.performance import router as performance_router

    app.include_router(performance_router)


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check.

    Returns a fixed payload. It does not check PostgreSQL or the market-data
    provider and must not be read as a health signal for either.
    """
    return {"status": "ok", "service": SERVICE_NAME}
