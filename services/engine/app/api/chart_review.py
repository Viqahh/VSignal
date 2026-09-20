"""Public AI Chart Review HTTP orchestration (A3B3).

``POST /api/v1/chart-review/{symbol}?timeframe=H1`` — the request body is
the raw chart-image bytes (no `multipart/form-data`, no filename); the
client's `Content-Type` header declares the image format. Only
`symbol`/`timeframe`/the image bytes/the declared media type are ever
accepted from the client — no current price, authoritative price,
visible symbol/timeframe, provider, or Technical Bias value can be
submitted and trusted.

Validation order, cheapest/safest first, all *before* any market-data or
AI-provider work: (1) canonical symbol/timeframe, (2) declared media type,
(3) bounded-streamed image bytes (aborting long before an oversized body
is fully materialized), (4) declared-MIME/byte-signature consistency,
(5) the accepted A2 `build_chart_image_payload()` validator (defense in
depth). Only after all of that does the server acquire authoritative
candles and build A2's `ChartReviewContext`; only after *that* succeeds
does it construct a Gemini Vision provider.

This route never resolves a `ReferenceQuote` — Chart Review needs
authoritative candles, not a risk-entry quote (see
`get_chart_review_analysis_service` below).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.chart_review import (
    ALLOWED_CHART_IMAGE_MIME_TYPES,
    ChartImageValidationError,
    ChartReviewResult,
    build_chart_image_payload,
)
from app.history.signing import sign_artifact
from app.market_data.errors import MarketDataError
from app.market_data.service import MarketDataService
from app.market_data.symbols import validate_symbol, validate_timeframe

from .ai_dependencies import get_chart_vision_provider_factory
from .ai_service import ChartReviewHttpService
from .analysis import get_clock, get_market_data_service
from .analysis_service import AnalysisHttpService
from .chart_upload import (
    ChartUploadError,
    normalize_chart_mime_type,
    read_bounded_chart_image,
    validate_chart_image_signature,
)
from .errors import deterministic_analysis_http_exception

router = APIRouter(prefix="/api/v1/chart-review", tags=["chart-review"])


def get_chart_review_analysis_service(
    market_data_service: Annotated[MarketDataService, Depends(get_market_data_service)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> AnalysisHttpService:
    """Chart Review needs authoritative candles only — `quote_service` is
    always `None` here, so this route's `AnalysisHttpService` never
    resolves a `ReferenceQuote` and the `get_quote_service` dependency
    (a real Binance last-trade provider in production) is never even
    part of this route's dependency graph."""
    return AnalysisHttpService(market_data_service, quote_service=None, clock=clock)


def get_chart_review_http_service(
    analysis_service: Annotated[AnalysisHttpService, Depends(get_chart_review_analysis_service)],
    provider_factory: Annotated[Callable, Depends(get_chart_vision_provider_factory)],
) -> ChartReviewHttpService:
    return ChartReviewHttpService(analysis_service, provider_factory)


#: `request.stream()` is used instead of FastAPI's `Body`/`UploadFile` so
#: bounded streaming can enforce `MAX_CHART_IMAGE_BYTES` before the body
#: is ever fully materialized -- FastAPI cannot generate an accurate
#: request-body schema for that, so it is declared manually here for
#: OpenAPI/API-doc consumers (e.g. a future A4 frontend).
_RAW_IMAGE_REQUEST_BODY = {
    "content": {
        mime: {"schema": {"type": "string", "format": "binary"}}
        for mime in sorted(ALLOWED_CHART_IMAGE_MIME_TYPES)
    },
    "required": True,
}


@router.post(
    "/{symbol}",
    response_model=ChartReviewResult,
    openapi_extra={"requestBody": _RAW_IMAGE_REQUEST_BODY},
)
async def post_chart_review(
    symbol: str,
    timeframe: str,
    request: Request,
    response: Response,
    service: Annotated[ChartReviewHttpService, Depends(get_chart_review_http_service)],
) -> ChartReviewResult:
    try:
        canonical_symbol = validate_symbol(symbol)
        canonical_timeframe = validate_timeframe(timeframe)
    except MarketDataError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    try:
        mime_type = normalize_chart_mime_type(request.headers.get("content-type"))
        data = await read_bounded_chart_image(request)
        validate_chart_image_signature(mime_type, data)
    except ChartUploadError as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    try:
        payload = build_chart_image_payload(data, mime_type=mime_type)
    except ChartImageValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "INVALID_IMAGE_CONTENT", "message": "chart image failed validation"},
        ) from exc

    try:
        result = await service.review(
            symbol=canonical_symbol, timeframe=canonical_timeframe, payload=payload
        )
    except Exception as exc:
        raise deterministic_analysis_http_exception(exc) from exc

    # D99 (A5): sign the exact returned ChartReviewResult (never the raw
    # image). Never changes the response body/status.
    token = sign_artifact("CHART_REVIEW", result)
    if token is not None:
        response.headers["X-VSignal-History-Capture"] = token

    return result
