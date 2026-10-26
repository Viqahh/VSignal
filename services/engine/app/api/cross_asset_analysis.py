"""Dedicated versioned HTTP boundary for D163B cross-asset analysis."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from starlette.concurrency import run_in_threadpool

from app.api.ai_dependencies import get_explanation_provider_factory
from app.cross_asset.errors import CrossAssetError
from app.cross_asset.explanation import CrossAssetExplanationService
from app.cross_asset.runtime import (
    CrossAssetAnalysis,
    CrossAssetAnalysisRequest,
    CrossAssetRuntimeError,
)
from app.explanations.provider import ExplanationProvider
from app.forward_tracking.runtime.hook import (
    ForwardTrackingUnavailable,
    track_cross_asset_analysis,
)
from app.history.signing import sign_artifact
from app.snapshot_signing import (
    EXPLANATION_SNAPSHOT_HEADER,
    sign_explanation_snapshot,
)

from .cross_asset_analysis_service import (
    CrossAssetAnalysisService,
    LiveCrossAssetMarketDataGateway,
    default_clock,
)

router = APIRouter(prefix="/api/v1/cross-assets/analysis", tags=["cross-assets"])


def get_clock() -> Callable[[], datetime]:
    return default_clock


def get_gateway() -> LiveCrossAssetMarketDataGateway:
    return LiveCrossAssetMarketDataGateway()


async def _deterministic_analysis(
    request: CrossAssetAnalysisRequest,
    gateway: LiveCrossAssetMarketDataGateway,
    clock: Callable[[], datetime],
) -> CrossAssetAnalysis:
    service = CrossAssetAnalysisService(gateway, clock=clock)
    try:
        return await run_in_threadpool(
            service.analyze,
            instrument=request.instrument,
            timeframe=request.timeframe,
            style=request.style,
            strategy=request.strategy,
        )
    except (CrossAssetRuntimeError, CrossAssetError) as exc:
        raise HTTPException(
            status_code=exc.http_status,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail={"code": "INTERNAL_ERROR", "message": "an unexpected internal error occurred"},
        ) from exc


async def _track(analysis: CrossAssetAnalysis) -> None:
    """A11D: record the forward decision population.

    Internal side effect only -- the response body and schema are
    unchanged. Both endpoints route through `_deterministic_analysis`, so
    tracking here covers the authoritative artifact exactly once; the
    explanation that one endpoint adds afterwards is not part of the frozen
    opportunity identity, so a second call over the same bar collapses onto
    the same durable row. Fails closed rather than returning a success with
    the decision dropped.
    """
    try:
        await run_in_threadpool(track_cross_asset_analysis, analysis)
    except Exception as exc:
        # Sanitized at the boundary: no raw database or driver text.

        raise HTTPException(
            status_code=500,
            detail={
                "code": ForwardTrackingUnavailable.code,
                "message": ForwardTrackingUnavailable.message,
            },
        ) from exc


@router.post("/deterministic", response_model=CrossAssetAnalysis)
async def post_cross_asset_deterministic_analysis(
    request: CrossAssetAnalysisRequest,
    response: Response,
    gateway: Annotated[LiveCrossAssetMarketDataGateway, Depends(get_gateway)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
) -> CrossAssetAnalysis:
    result = await _deterministic_analysis(request, gateway, clock)
    await _track(result)
    token = sign_explanation_snapshot("CROSS_ASSET_ANALYSIS", result)
    if token is not None:
        response.headers[EXPLANATION_SNAPSHOT_HEADER] = token
    return result


@router.post("", response_model=CrossAssetAnalysis)
async def post_cross_asset_analysis(
    request: CrossAssetAnalysisRequest,
    response: Response,
    gateway: Annotated[LiveCrossAssetMarketDataGateway, Depends(get_gateway)],
    clock: Annotated[Callable[[], datetime], Depends(get_clock)],
    provider_factory: Annotated[
        Callable[[], ExplanationProvider | None], Depends(get_explanation_provider_factory)
    ],
) -> CrossAssetAnalysis:
    result = await _deterministic_analysis(request, gateway, clock)
    await _track(result)

    result = await CrossAssetExplanationService(provider_factory).explain(result)

    token = sign_artifact("CROSS_ASSET_ANALYSIS", result)
    if token is not None:
        response.headers["X-VSignal-History-Capture"] = token
    return result
