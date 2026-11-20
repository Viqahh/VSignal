"""VSignal A2A provider-neutral Chart Review core.

A chart screenshot is user-provided, non-authoritative input. The AI may
extract visible chart information, but every image-derived observation is
mechanically tagged `source=IMAGE_EXTRACTION`/`authoritative=False` and can
never overwrite or mutate VSignal's authoritative backend market data.
Reconciliation against the trusted `ChartReviewContext` is deterministic and
precedence-ordered.

No concrete provider (Gemini or otherwise) is implemented here — that is a
separately reviewed A2B slice. No public HTTP route exposes this package. No
module here imports from `services/engine/research/`.
"""

from .claims import find_unsupported_claim, validate_chart_reading_claims
from .context import (
    ChartReviewContext,
    ChartReviewContextError,
    build_chart_review_context,
    build_chart_review_context_v2,
    build_cross_asset_chart_review_context,
)
from .image import (
    ALLOWED_CHART_IMAGE_MIME_TYPES,
    MAX_CHART_IMAGE_BYTES,
    ChartImageInput,
    ChartImagePayload,
    ChartImageValidationError,
    build_chart_image_input,
    build_chart_image_payload,
)
from .models import (
    CHART_READING_SCHEMA_VERSION,
    CHART_RECONCILIATION_VERSION,
    CHART_REVIEW_CONTEXT_VERSION,
    CHART_REVIEW_CONTRACT_VERSION,
    CHART_REVIEW_PROMPT_VERSION,
    MAX_EVIDENCE_ITEMS,
    MAX_INDICATOR_READINGS,
    MAX_LEVEL_ZONES,
    MAX_SWING_SEQUENCE,
    SUPPORTED_CHART_READING_SCHEMA_VERSIONS,
    AiChartReading,
    AuthoritativeMarketSnapshot,
    ChartReading,
    ChartReviewProvenance,
    ChartReviewResult,
    ChartReviewStatus,
    ChartVisionProviderResponse,
    ConditionalScenarioReading,
    FailureDetail,
    ImageObservation,
    IndicatorReading,
    LevelInteraction,
    LevelKind,
    LevelZoneReading,
    MarketStructureReading,
    MomentumState,
    ReconciliationClassification,
    ReconciliationOutcome,
    ScenarioBias,
    StructurePhase,
    SwingLabel,
    TrendDirection,
)
from .prompt import ChartVisionProviderRequest, build_chart_vision_request
from .provider import ChartVisionProvider, ChartVisionProviderError
from .reconciliation import (
    CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER,
    STALE_AFTER_BARS,
    normalize_visible_symbol,
    normalize_visible_timeframe,
    reconcile,
)
from .service import ChartReviewService

__all__ = [
    "ALLOWED_CHART_IMAGE_MIME_TYPES",
    "CHART_READING_SCHEMA_VERSION",
    "CHART_RECONCILIATION_VERSION",
    "CHART_REVIEW_CONTEXT_VERSION",
    "CHART_REVIEW_CONTRACT_VERSION",
    "CHART_REVIEW_PROMPT_VERSION",
    "CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER",
    "MAX_CHART_IMAGE_BYTES",
    "MAX_EVIDENCE_ITEMS",
    "MAX_INDICATOR_READINGS",
    "MAX_LEVEL_ZONES",
    "MAX_SWING_SEQUENCE",
    "STALE_AFTER_BARS",
    "SUPPORTED_CHART_READING_SCHEMA_VERSIONS",
    "AiChartReading",
    "AuthoritativeMarketSnapshot",
    "ChartImageInput",
    "ChartImagePayload",
    "ChartImageValidationError",
    "ChartReading",
    "ChartReviewContext",
    "ChartReviewContextError",
    "ChartReviewProvenance",
    "ChartReviewResult",
    "ChartReviewService",
    "ChartReviewStatus",
    "ChartVisionProvider",
    "ChartVisionProviderError",
    "ChartVisionProviderRequest",
    "ChartVisionProviderResponse",
    "ConditionalScenarioReading",
    "FailureDetail",
    "ImageObservation",
    "IndicatorReading",
    "LevelInteraction",
    "LevelKind",
    "LevelZoneReading",
    "MarketStructureReading",
    "MomentumState",
    "ReconciliationClassification",
    "ReconciliationOutcome",
    "ScenarioBias",
    "StructurePhase",
    "SwingLabel",
    "TrendDirection",
    "build_chart_image_input",
    "build_chart_image_payload",
    "build_chart_review_context",
    "build_chart_review_context_v2",
    "build_cross_asset_chart_review_context",
    "build_chart_vision_request",
    "find_unsupported_claim",
    "normalize_visible_symbol",
    "normalize_visible_timeframe",
    "reconcile",
    "validate_chart_reading_claims",
]
