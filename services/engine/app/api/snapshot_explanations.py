"""AI explanations over exact, authenticated public analysis artifacts."""

from __future__ import annotations

from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Response

from app.analysis.models import DecisionSupportAnalysis
from app.cross_asset.explanation import CrossAssetExplanationService
from app.cross_asset.runtime import CrossAssetAnalysis
from app.explanations import ExplanationService
from app.explanations.artifacts import build_analysis_artifact_explanation_input
from app.explanations.models import ExplanationProvenance, ExplanationResult, Fact
from app.explanations.provider import ExplanationProvider
from app.explanations.v3 import build_v3_artifact_explanation_input
from app.history.signing import sign_artifact
from app.multi_strategy.analysis import DecisionSupportAnalysisV3
from app.snapshot_signing import verify_explanation_snapshot

from .ai_dependencies import get_explanation_provider_factory
from .ai_models import (
    ExplanationHttpResponse,
    ExplanationV3HttpResponse,
    map_internal_explanation_allowlist,
)
from .ai_service import _safe_aclose, _safe_build_provider

router = APIRouter(prefix="/api/v1/snapshot-explanations", tags=["explanations"])


def _reject_invalid_snapshot() -> HTTPException:
    return HTTPException(
        status_code=400,
        detail={
            "code": "INVALID_EXPLANATION_SNAPSHOT",
            "message": "the explanation snapshot is invalid or expired",
        },
    )


async def _explain_facts(
    facts: tuple[Fact, ...],
    provenance: ExplanationProvenance,
    provider_factory: Callable[[], ExplanationProvider | None],
    *,
    surface: str,
) -> ExplanationResult:
    provider = _safe_build_provider(provider_factory)
    try:
        return await ExplanationService(provider, surface=surface).explain_facts(
            facts=facts,
            provenance=provenance,
        )
    finally:
        await _safe_aclose(provider)


@router.post("/analysis", response_model=ExplanationHttpResponse)
async def explain_analysis_snapshot(
    artifact: DecisionSupportAnalysis,
    response: Response,
    snapshot_token: Annotated[str, Header(alias="X-VSignal-Explanation-Snapshot")],
    provider_factory: Annotated[
        Callable[[], ExplanationProvider | None], Depends(get_explanation_provider_factory)
    ],
) -> ExplanationHttpResponse:
    if not verify_explanation_snapshot(
        snapshot_token, expected_snapshot_type="ANALYSIS", artifact=artifact
    ):
        raise _reject_invalid_snapshot()
    facts, provenance = build_analysis_artifact_explanation_input(artifact)
    internal = await _explain_facts(
        facts, provenance, provider_factory, surface="STANDARD"
    )
    result = ExplanationHttpResponse(
        analysis=artifact,
        ai_explanation=map_internal_explanation_allowlist(internal),
    )
    capture = sign_artifact("EXPLANATION", result)
    if capture is not None:
        response.headers["X-VSignal-History-Capture"] = capture
    return result


@router.post("/analysis-v3", response_model=ExplanationV3HttpResponse)
async def explain_analysis_v3_snapshot(
    artifact: DecisionSupportAnalysisV3,
    response: Response,
    snapshot_token: Annotated[str, Header(alias="X-VSignal-Explanation-Snapshot")],
    provider_factory: Annotated[
        Callable[[], ExplanationProvider | None], Depends(get_explanation_provider_factory)
    ],
) -> ExplanationV3HttpResponse:
    if not verify_explanation_snapshot(
        snapshot_token, expected_snapshot_type="ANALYSIS_V3", artifact=artifact
    ):
        raise _reject_invalid_snapshot()
    facts, provenance = build_v3_artifact_explanation_input(artifact)
    internal = await _explain_facts(
        facts, provenance, provider_factory, surface="CRYPTO_V3"
    )
    result = ExplanationV3HttpResponse(
        analysis=artifact,
        ai_explanation=map_internal_explanation_allowlist(internal),
    )
    capture = sign_artifact("ANALYSIS_V3", artifact)
    if capture is not None:
        response.headers["X-VSignal-History-Capture"] = capture
    return result


@router.post("/cross-asset", response_model=CrossAssetAnalysis)
async def explain_cross_asset_snapshot(
    artifact: CrossAssetAnalysis,
    response: Response,
    snapshot_token: Annotated[str, Header(alias="X-VSignal-Explanation-Snapshot")],
    provider_factory: Annotated[
        Callable[[], ExplanationProvider | None], Depends(get_explanation_provider_factory)
    ],
) -> CrossAssetAnalysis:
    if not verify_explanation_snapshot(
        snapshot_token,
        expected_snapshot_type="CROSS_ASSET_ANALYSIS",
        artifact=artifact,
    ):
        raise _reject_invalid_snapshot()
    result = await CrossAssetExplanationService(provider_factory).explain(artifact)
    capture = sign_artifact("CROSS_ASSET_ANALYSIS", result)
    if capture is not None:
        response.headers["X-VSignal-History-Capture"] = capture
    return result
