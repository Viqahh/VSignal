"""Public AI Explanation HTTP orchestration (A3B3).

``POST /api/v1/explanations/{symbol}?timeframe=H1`` — the client supplies
only `symbol`/`timeframe`; there is no authoritative request body. The
server independently recomputes the deterministic A3A analysis (reusing
the accepted `AnalysisHttpService`, exactly as A3B1/A3B2 do), builds A1's
own `AnalysisContext` from that *exact* result via
`AnalysisBuildResult.build_analysis_context()`, and only then — if that
succeeded — constructs a Gemini provider and calls the accepted
`ExplanationService`. The response always contains the deterministic
`DecisionSupportAnalysis` the explanation was actually grounded against,
alongside a separate, sanitized AI Explanation object that can never
carry the internal `failure_detail` field.

Every A1 outcome — `UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
`GROUNDING_FAILURE`/`PROVIDER_ERROR`, and A3A's own explanation-context
compatibility guard — is a feature status, not an HTTP failure: the
endpoint returns `200` with the deterministic analysis intact whenever
deterministic analysis itself succeeded. Only deterministic market/
analysis acquisition errors use A3B1's existing sanitized HTTP error
semantics.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.history.signing import sign_artifact
from app.market_data.service import MarketDataService
from app.reference_quotes import ReferenceQuoteService

from .ai_dependencies import get_explanation_provider_factory
from .ai_models import ExplanationHttpResponse
from .ai_service import ExplanationHttpService
from .analysis import get_clock, get_market_data_service, get_quote_service
from .analysis_service import AnalysisHttpService
from .errors import deterministic_analysis_http_exception

router = APIRouter(prefix="/api/v1/explanations", tags=["explanations"])


def get_explanation_analysis_service(
    market_data_service: Annotated[MarketDataService, Depends(get_market_data_service)],
    quote_service: Annotated[ReferenceQuoteService, Depends(get_quote_service)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> AnalysisHttpService:
    """Explanation requests may benefit from a fresh authoritative
    `ReferenceQuote` (so A1's `RiskContext.status` can be `AVAILABLE`
    rather than `UNAVAILABLE_NO_REFERENCE_ENTRY`), so this route wires
    the same quote-service dependency A3B2's analysis endpoint already
    uses — reused, never reimplemented."""
    return AnalysisHttpService(market_data_service, quote_service=quote_service, clock=clock)


def get_explanation_http_service(
    analysis_service: Annotated[AnalysisHttpService, Depends(get_explanation_analysis_service)],
    provider_factory: Annotated[Callable, Depends(get_explanation_provider_factory)],
) -> ExplanationHttpService:
    return ExplanationHttpService(analysis_service, provider_factory)


@router.post("/{symbol}", response_model=ExplanationHttpResponse)
async def post_explanation(
    symbol: str,
    timeframe: str,
    response: Response,
    service: Annotated[ExplanationHttpService, Depends(get_explanation_http_service)],
) -> ExplanationHttpResponse:
    try:
        result = await service.explain(symbol=symbol, timeframe=timeframe)
    except Exception as exc:
        raise deterministic_analysis_http_exception(exc) from exc

    # D99 (A5): sign the exact paired {analysis, ai_explanation} artifact.
    # Never changes the response body/status.
    token = sign_artifact("EXPLANATION", result)
    if token is not None:
        response.headers["X-VSignal-History-Capture"] = token

    return result
