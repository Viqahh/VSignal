"""A5 public request/response DTOs and the artifact-type validation
allowlist.

Every artifact accepted for save is validated against the exact accepted
public model for its declared `artifact_type` — never a hand-shaped
lookalike, never arbitrary raw JSON persisted verbatim. Extra/unexpected
fields present in a client-supplied artifact body never survive into the
canonical/persisted form, because canonicalization always operates on the
*parsed model*, never on the raw request dict.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, ValidationError

from app.analysis.models import DecisionSupportAnalysis
from app.api.ai_models import ExplanationHttpResponse
from app.chart_review.models import ChartReviewResult
from app.cross_asset.runtime import CrossAssetAnalysis
from app.multi_strategy.analysis import DecisionSupportAnalysisV3

from .errors import InvalidHistoryArtifact

MAX_NOTE_LENGTH = 4000


class HistoryArtifactType(StrEnum):
    ANALYSIS = "ANALYSIS"
    EXPLANATION = "EXPLANATION"
    CHART_REVIEW = "CHART_REVIEW"
    CROSS_ASSET_ANALYSIS = "CROSS_ASSET_ANALYSIS"
    ANALYSIS_V3 = "ANALYSIS_V3"


#: The one, exact accepted public model for each artifact type — the
#: only shapes A5 will ever persist.
_ARTIFACT_MODEL_BY_TYPE: dict[HistoryArtifactType, type[BaseModel]] = {
    HistoryArtifactType.ANALYSIS: DecisionSupportAnalysis,
    HistoryArtifactType.EXPLANATION: ExplanationHttpResponse,
    HistoryArtifactType.CHART_REVIEW: ChartReviewResult,
    HistoryArtifactType.CROSS_ASSET_ANALYSIS: CrossAssetAnalysis,
    HistoryArtifactType.ANALYSIS_V3: DecisionSupportAnalysisV3,
}


def validate_artifact(artifact_type: HistoryArtifactType, raw_artifact: Any) -> BaseModel:
    """Validate `raw_artifact` against the exact accepted public model for
    `artifact_type`. Raises `InvalidHistoryArtifact` (never a raw
    `pydantic.ValidationError`) on any mismatch."""
    model_cls = _ARTIFACT_MODEL_BY_TYPE[artifact_type]
    if not isinstance(raw_artifact, dict):
        raise InvalidHistoryArtifact("artifact must be a JSON object")
    try:
        return model_cls.model_validate(raw_artifact)
    except ValidationError as exc:
        raise InvalidHistoryArtifact("artifact failed schema validation") from exc


class SaveHistoryRequest(BaseModel):
    """`POST /api/v1/history` body. `artifact` is intentionally typed as
    a raw JSON object here — `validate_artifact()` above performs the
    real, type-specific validation against the exact accepted public
    model; this outer envelope never trusts its shape merely because it
    parsed as JSON."""

    model_config = {"extra": "forbid"}

    artifact_type: HistoryArtifactType
    artifact: dict[str, Any]


class HistoryNoteRevisionPublic(BaseModel):
    model_config = {"frozen": True}

    revision: int
    note_text: str
    created_at: datetime


class HistoryEntrySummary(BaseModel):
    """Enough to render a list row without reparsing the full artifact.
    Never includes `owner_key`, the raw history session, the capture
    token, or any signing metadata."""

    model_config = {"frozen": True}

    id: UUID
    artifact_type: HistoryArtifactType
    symbol: str
    timeframe: str
    technical_bias: str | None = None
    market_data_as_of: datetime
    data_observation: str | None = None
    saved_at: datetime
    artifact_status: str | None = None
    risk_status: str | None = None
    reconciliation_classification: str | None = None
    feature_version: str | None = None
    strategy_version: str | None = None
    risk_version: str | None = None


class HistoryListResponse(BaseModel):
    model_config = {"frozen": True}

    items: tuple[HistoryEntrySummary, ...]
    next_cursor: str | None = None


class HistoryEntryDetail(BaseModel):
    """`GET /api/v1/history/{id}` response and the `POST /api/v1/history`
    save response. `artifact` is reconstructed from the persisted
    canonical `payload_json`, re-validated against `artifact_type`'s
    current accepted model on every read (see
    `errors.HistoryDataIntegrityError`)."""

    model_config = {"frozen": True}

    id: UUID
    artifact_type: HistoryArtifactType
    symbol: str
    timeframe: str
    saved_at: datetime
    artifact: (
        DecisionSupportAnalysis
        | DecisionSupportAnalysisV3
        | ExplanationHttpResponse
        | ChartReviewResult
        | CrossAssetAnalysis
    )
    latest_note: HistoryNoteRevisionPublic | None = None


class SaveNoteRequest(BaseModel):
    model_config = {"extra": "forbid"}

    expected_revision: int = Field(ge=0)
    note_text: str = Field(max_length=MAX_NOTE_LENGTH)
