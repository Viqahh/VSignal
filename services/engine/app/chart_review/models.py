"""A2A structured Chart Review core — shared enums, frozen versions, and the
image-derived / authoritative / result models.

No numeric confidence, probability, or predicted-price field exists anywhere
in this module. A chart screenshot is user-provided, non-authoritative
input: every image-derived observation is mechanically tagged
``source=IMAGE_EXTRACTION``/``authoritative=False`` and can never overwrite
or merge into the authoritative backend market snapshot.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, field_validator, model_validator

from app.ai_failures import AiProviderFailureReason
from app.market_data.models import DecimalStr

#: The exact, fixed sanitized `failure_detail` strings A2A may ever store —
#: never `str(exc)`/`repr(exc)`/raw validation input/provider prose. A
#: mechanical guarantee (pydantic rejects any other string), not merely a
#: service-level convention.
FailureDetail = Literal[
    "provider produced no response",
    "chart vision provider error",
    "invalid chart vision response",
    "chart vision response violates content policy",
]

CHART_REVIEW_CONTEXT_VERSION = "chart-review-context-v0.1"
CHART_READING_SCHEMA_VERSION = "chart-reading-schema-v0.1"
CHART_REVIEW_CONTRACT_VERSION = "chart-review-v0.1"
CHART_RECONCILIATION_VERSION = "chart-reconciliation-v0.2"
CHART_REVIEW_PROMPT_VERSION = "chart-review-prompt-v0.1"


class ChartReviewStatus(StrEnum):
    """Service-level outcome of one Chart Review attempt — whether the AI
    layer mechanically succeeded, not how its reading compares to
    authoritative data (see `ReconciliationClassification` for that)."""

    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"
    TIMEOUT = "TIMEOUT"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    PROVIDER_ERROR = "PROVIDER_ERROR"


class ReconciliationClassification(StrEnum):
    """The accepted A0 reconciliation classifications — exact set, frozen.
    Never renamed, merged, or extended in A2A."""

    MATCH = "MATCH"
    SYMBOL_MISMATCH = "SYMBOL_MISMATCH"
    TIMEFRAME_MISMATCH = "TIMEFRAME_MISMATCH"
    STALE_CHART = "STALE_CHART"
    UNREADABLE_CHART = "UNREADABLE_CHART"
    MISSING_CONTEXT = "MISSING_CONTEXT"
    DATA_CONFLICT = "DATA_CONFLICT"


class ImageObservation[T](BaseModel):
    """One value extracted from a chart screenshot. `source` and
    `authoritative` are fixed `Literal`s — pydantic rejects any attempt to
    construct one with `authoritative=True`, so no caller or provider can
    ever promote an image observation into authoritative data merely by
    setting a field. `extra="forbid"` rejects any additional field (e.g. a
    provider trying to smuggle in `confidence`/`verified`) rather than
    silently ignoring it."""

    model_config = {"frozen": True, "extra": "forbid"}

    value: T
    source: Literal["IMAGE_EXTRACTION"] = "IMAGE_EXTRACTION"
    authoritative: Literal[False] = False


class ChartReading(BaseModel):
    """Strict raw provider output schema — the structured chart reading
    only, never a reconciled answer. `extra=forbid` rejects any field
    beyond this frozen shape, so a provider can never smuggle in
    `confidence`/`probability`/`win_rate`/authoritative-looking fields.

    Every field is nullable/empty rather than required — a provider is
    never forced to invent information it did not actually see."""

    model_config = {"frozen": True, "extra": "forbid"}

    readable: bool

    visible_symbol: ImageObservation[str] | None = None
    visible_timeframe: ImageObservation[str] | None = None
    visible_timestamp: ImageObservation[datetime] | None = None

    visible_current_price: ImageObservation[DecimalStr] | None = None
    visible_price_levels: tuple[ImageObservation[DecimalStr], ...] = ()

    trend_structure: ImageObservation[str] | None = None
    support_candidates: tuple[ImageObservation[DecimalStr], ...] = ()
    resistance_candidates: tuple[ImageObservation[DecimalStr], ...] = ()
    visible_indicators: tuple[ImageObservation[str], ...] = ()
    annotations: tuple[ImageObservation[str], ...] = ()

    #: Qualitative extraction limitations — plain text, not a numeric
    #: confidence score.
    limitations: tuple[str, ...] = ()

    @field_validator("visible_timestamp")
    @classmethod
    def _visible_timestamp_must_be_utc(
        cls, value: ImageObservation[datetime] | None
    ) -> ImageObservation[datetime] | None:
        """A naive datetime, or one at a non-zero UTC offset, must never
        reach `reconcile()` — it would be unsafe to compare against the
        authoritative UTC candle. Rejected here as a schema-validation
        failure (`INVALID_RESPONSE`), safely contained by
        `ChartReviewService`, never a crash."""
        if value is not None and value.value.utcoffset() != timedelta(0):
            raise ValueError("visible_timestamp must be a timezone-aware UTC (+00:00) datetime")
        return value


class ChartVisionProviderResponse(BaseModel):
    """What a concrete `ChartVisionProvider` returns for one attempt — the
    raw, not-yet-schema-validated output dict, analogous to A1A's
    `ProviderResponse`."""

    model_config = {"frozen": True}

    provider: str
    model: str
    output: dict[str, Any]
    token_usage: int | None = None


class AiChartReading(BaseModel):
    """The final result's AI chart-reading object — the raw `ChartReading`
    plus provider/version provenance. Every extracted field inside
    `reading` already carries its own `source=IMAGE_EXTRACTION`/
    `authoritative=False` tag; nothing here is ever promoted to
    authoritative status."""

    model_config = {"frozen": True}

    reading: ChartReading
    provider: str
    model: str
    image_digest: str
    schema_version: str
    prompt_version: str


class AuthoritativeMarketSnapshot(BaseModel):
    """Built only from trusted backend context — never contains an A2
    image-derived value."""

    model_config = {"frozen": True}

    symbol: str
    timeframe: str
    latest_closed_candle_open_time: datetime | date
    latest_close: DecimalStr
    market_data_provider: str
    market_data_as_of: datetime
    feature_version: str
    strategy_version: str
    technical_bias: str
    atr14: float | None = None


class ReconciliationOutcome(BaseModel):
    model_config = {"frozen": True}

    classification: ReconciliationClassification
    warnings: tuple[str, ...] = ()
    reconciliation_version: str = CHART_RECONCILIATION_VERSION


class ChartReviewProvenance(BaseModel):
    """Deterministic identity/version metadata, present on every result —
    success or failure — never mutated, never partial."""

    model_config = {"frozen": True}

    context_version: str
    contract_version: str
    prompt_version: str
    schema_version: str
    reconciliation_version: str

    symbol: str
    timeframe: str
    analysis_open_time: datetime | date
    market_data_as_of: datetime
    image_digest: str


class ChartReviewResult(BaseModel):
    """The final, immutable Chart Review outcome for one status. The two
    information sources are kept structurally separate — never flattened
    into one merged price/symbol/timeframe object."""

    model_config = {"frozen": True}

    status: ChartReviewStatus
    provenance: ChartReviewProvenance
    authoritative_market_snapshot: AuthoritativeMarketSnapshot

    # Populated only when status == AVAILABLE.
    classification: ReconciliationClassification | None = None
    warnings: tuple[str, ...] = ()
    ai_chart_reading: AiChartReading | None = None

    # Populated only for a non-AVAILABLE status; a fixed sanitized code
    # only (see `FailureDetail`) — never str(exc)/repr(exc)/raw provider
    # or validation content.
    failure_detail: FailureDetail | None = None
    failure_code: AiProviderFailureReason | None = None

    @model_validator(mode="after")
    def _status_invariants(self) -> ChartReviewResult:
        if self.status is ChartReviewStatus.AVAILABLE:
            if self.ai_chart_reading is None or self.classification is None:
                raise ValueError(
                    "an AVAILABLE ChartReviewResult must carry ai_chart_reading and classification"
                )
        elif self.ai_chart_reading is not None or self.classification is not None:
            raise ValueError(
                "a non-AVAILABLE ChartReviewResult must not carry "
                "ai_chart_reading/classification"
            )
        return self
