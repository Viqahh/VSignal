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
from app.history.signing import sign_artifact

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
    service = CrossAssetAnalysisService(gateway, clock=clock)
    try:
        result = await run_in_threadpool(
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
            detail={
                "code": "INTERNAL_ERROR",
                "message": "an unexpected internal error occurred",
            },
        ) from exc

    result = await CrossAssetExplanationService(provider_factory).explain(result)

    token = sign_artifact("CROSS_ASSET_ANALYSIS", result)
    if token is not None:
        response.headers["X-VSignal-History-Capture"] = token
    return result
