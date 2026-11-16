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
CHART_READING_SCHEMA_VERSION = "chart-reading-schema-v0.2"
CHART_REVIEW_CONTRACT_VERSION = "chart-review-v0.2"
CHART_RECONCILIATION_VERSION = "chart-reconciliation-v0.2"
CHART_REVIEW_PROMPT_VERSION = "chart-review-prompt-v0.3"

#: The accepted A2A contract versions v0.2 supersedes. Kept so a stored
#: v0.1 reading is recognised as a supported, replayable shape rather
#: than an unknown one — v0.2 is strictly additive, so v0.1 payloads
#: still validate against `ChartReading` unchanged.
SUPPORTED_CHART_READING_SCHEMA_VERSIONS: tuple[str, ...] = (
    "chart-reading-schema-v0.1",
    CHART_READING_SCHEMA_VERSION,
)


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


# --------------------------------------------------------------------------
# A2C — chart-reading-schema-v0.2 structured interpretation
#
# Strictly additive. Every field below is nullable or empty-defaulted, so a
# stored v0.1 reading still validates against `ChartReading` with no
# migration (spec §19.7).
#
# Each block is carried on `ChartReading` wrapped in `ImageObservation`, so
# interpretation inherits the same mechanical `source=IMAGE_EXTRACTION` /
# `authoritative=False` tag as every other extracted value — one tagging
# mechanism, not a second one. `extra="forbid"` on every block keeps a
# provider from smuggling in a `confidence`/`probability`/`win_rate` field,
# and no numeric-likelihood field is defined anywhere in this module
# (spec §19.6 rule 2).
#
# Evidence is *required* here rather than asked for in the prompt: a
# definite claim carrying no substantive written justification raises,
# which `ChartReviewService` contains as `INVALID_RESPONSE`. A model that
# will not say what it saw cannot have the claim rendered.
#
# **What this does not establish.** The checks are structural — a field
# is present, long enough, contains a letter, and survives the
# prohibited-claim scan. Nothing here reads the screenshot, so VSignal
# cannot and does not verify that the evidence describes the supplied
# image, or that it is true. A provider that writes a fluent, plausible
# sentence about a chart feature that is not there will pass. That limit
# is why reconciliation against authoritative market data remains the
# only verification on this surface, and why every interpretation is
# labelled non-authoritative in the contract and in the UI. See spec
# §19.6.
# --------------------------------------------------------------------------

#: Bounds on how much interpretation one reading may carry. These are
#: integrity limits, not formatting preferences: an unbounded scenario list
#: would let a provider emit a ranked spread of outcomes, which is a
#: likelihood distribution expressed as repetition.
MAX_SWING_SEQUENCE = 24
MAX_LEVEL_ZONES = 12
MAX_INDICATOR_READINGS = 12
MAX_EVIDENCE_ITEMS = 6


class TrendDirection(StrEnum):
    """Visually observed direction. `UNCLEAR` is a first-class answer, not
    a failure — an ambiguous chart must be reportable as ambiguous."""

    UPTREND = "UPTREND"
    DOWNTREND = "DOWNTREND"
    RANGE = "RANGE"
    UNCLEAR = "UNCLEAR"


class SwingLabel(StrEnum):
    """One swing point in an observed sequence. The exact accepted set —
    no invented label."""

    HIGHER_HIGH = "HIGHER_HIGH"
    HIGHER_LOW = "HIGHER_LOW"
    LOWER_HIGH = "LOWER_HIGH"
    LOWER_LOW = "LOWER_LOW"


class StructurePhase(StrEnum):
    BREAKOUT = "BREAKOUT"
    BREAKDOWN = "BREAKDOWN"
    CONSOLIDATION = "CONSOLIDATION"
    NOT_VISIBLE = "NOT_VISIBLE"


class MomentumState(StrEnum):
    """Qualitative only. Deliberately not a number: a momentum *score*
    read off a screenshot would be a fabricated measurement."""

    EXPANDING = "EXPANDING"
    CONTRACTING = "CONTRACTING"
    NEUTRAL = "NEUTRAL"
    NOT_VISIBLE = "NOT_VISIBLE"


class LevelKind(StrEnum):
    SUPPORT = "SUPPORT"
    RESISTANCE = "RESISTANCE"


class LevelInteraction(StrEnum):
    """What the price visibly did at the level. `BREAK` describes an
    observed break on the screenshot — never a predicted one."""

    RETEST = "RETEST"
    REJECTION = "REJECTION"
    BREAK = "BREAK"


class ScenarioBias(StrEnum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"


#: Minimum length of a substantive free-text justification, after
#: stripping. A placeholder like "x", "-", "n/a" or "123" is not a
#: description of anything on a chart; a real one is a short phrase.
#: Chosen to admit terse but genuine phrasing ("higher lows") while
#: rejecting a token the model emitted only to satisfy the field.
MIN_EVIDENCE_CHARS = 8


def _is_substantive(text: str) -> bool:
    """A cheap, language-neutral structural floor: long enough to be a
    phrase, and containing an actual letter so a bare number or symbol
    run does not pass.

    **This is a structural check, not a semantic one.** It establishes
    that a justification was written, never that it is true, never that
    it describes the supplied screenshot. See `validate_chart_reading_
    claims` for what else is checked, and spec §19.6 for the limits of
    what VSignal claims here.
    """
    stripped = text.strip()
    return len(stripped) >= MIN_EVIDENCE_CHARS and any(char.isalpha() for char in stripped)


def _require_evidence(evidence: tuple[str, ...], what: str) -> None:
    """Spec §19.6 rule 1 — a claim carrying no substantive written
    justification is rejected. Structural only; see `_is_substantive`."""
    if not any(_is_substantive(item) for item in evidence):
        raise ValueError(
            f"{what} requires at least one substantive visual evidence item "
            f"(>= {MIN_EVIDENCE_CHARS} characters, containing a letter)"
        )


def _require_substantive_text(text: str, what: str) -> None:
    """The same floor for a required single-string justification."""
    if not _is_substantive(text):
        raise ValueError(
            f"{what} must be substantive "
            f"(>= {MIN_EVIDENCE_CHARS} characters, containing a letter)"
        )


class MarketStructureReading(BaseModel):
    """Observed market structure. A definite reading (a direction other
    than `UNCLEAR`, a named phase, or any swing sequence) must cite what
    on the screenshot supports it in `evidence`: at least one substantive
    phrase, eight characters or more and containing a letter. A definite
    reading without one is rejected."""

    model_config = {"frozen": True, "extra": "forbid"}

    trend_direction: TrendDirection | None = None
    swing_sequence: tuple[SwingLabel, ...] = ()
    phase: StructurePhase | None = None
    momentum: MomentumState | None = None

    #: Qualitative visual justification — what was seen, never a forecast
    #: and never a numeric score.
    evidence: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _grounded(self) -> MarketStructureReading:
        if len(self.swing_sequence) > MAX_SWING_SEQUENCE:
            raise ValueError(f"swing_sequence exceeds {MAX_SWING_SEQUENCE} items")
        if len(self.evidence) > MAX_EVIDENCE_ITEMS:
            raise ValueError(f"evidence exceeds {MAX_EVIDENCE_ITEMS} items")
        named_trend = (
            self.trend_direction is not None and self.trend_direction is not TrendDirection.UNCLEAR
        )
        definite = (
            named_trend
            or bool(self.swing_sequence)
            or (self.phase is not None and self.phase is not StructurePhase.NOT_VISIBLE)
        )
        if definite:
            _require_evidence(self.evidence, "a definite market-structure claim")
        return self


class LevelZoneReading(BaseModel):
    """One support or resistance zone read off the screenshot.

    A zone with no price is not a level, so `lower` is required. `upper`
    is optional: a single horizontal line is a zone of zero width, and
    padding it into a band would invent a boundary that is not drawn.

    A zone must cite what on the screenshot supports it: `evidence`
    requires at least one substantive phrase, eight characters or more
    and containing a letter, and a zone without one is rejected. Report
    a zone when the screenshot shows it; report none when it does not.
    """

    model_config = {"frozen": True, "extra": "forbid"}

    kind: LevelKind
    lower: DecimalStr
    upper: DecimalStr | None = None

    #: Why this level was selected — the chart feature it rests on.
    evidence: tuple[str, ...] = ()
    #: What price visibly did there. Empty means nothing was observed,
    #: never "nothing happened".
    interactions: tuple[LevelInteraction, ...] = ()
    #: The visible condition that would make the level no longer hold.
    invalidation: str | None = None

    @model_validator(mode="after")
    def _grounded(self) -> LevelZoneReading:
        if self.upper is not None and self.upper < self.lower:
            raise ValueError("upper must be >= lower")
        if len(self.evidence) > MAX_EVIDENCE_ITEMS:
            raise ValueError(f"evidence exceeds {MAX_EVIDENCE_ITEMS} items")
        _require_evidence(self.evidence, "a support/resistance zone")
        if self.invalidation is not None:
            _require_substantive_text(self.invalidation, "a zone invalidation condition")
        return self


class IndicatorReading(BaseModel):
    """Interpretation of one indicator that is actually legible on the
    screenshot.

    `name` and `reading` are literal chart-visible content, consistent
    with how `ChartReading.visible_indicators` is already treated.
    `interpretation` is the provider's own judgment and is therefore
    claim-scanned (`claims.py`) and requires a legible `reading` — an
    interpretation of a value nobody could read is invention.
    """

    model_config = {"frozen": True, "extra": "forbid"}

    #: Literal visible label, e.g. "RSI(14)" or "EMA 200".
    name: str
    #: Literal visible value/state, e.g. "58" or "price above". None when
    #: the indicator is named on screen but its value is not legible.
    reading: str | None = None
    interpretation: str | None = None

    @model_validator(mode="after")
    def _grounded(self) -> IndicatorReading:
        if not self.name.strip():
            raise ValueError("indicator name must be non-empty")
        if self.interpretation is not None:
            _require_substantive_text(self.interpretation, "an indicator interpretation")
            if self.reading is None or not self.reading.strip():
                raise ValueError("an indicator interpretation requires a legible visible reading")
        return self


class ConditionalScenarioReading(BaseModel):
    """One educational conditional scenario — a description of what the
    chart would have to do, never an instruction to trade it.

    Both `trigger` and `invalidation` are required: a directional
    statement with no activating condition and no falsifying condition is
    a forecast, which spec §19.2/§19.6 forbids. No probability, ranking,
    or preference between scenarios exists in this model.

    A scenario must cite what on the screenshot makes it discussable:
    `evidence` requires at least one substantive phrase, eight characters
    or more and containing a letter, and `trigger` and `invalidation`
    must each meet the same floor. A scenario that does not is rejected.
    """

    model_config = {"frozen": True, "extra": "forbid"}

    bias: ScenarioBias
    #: What on the screenshot makes this scenario discussable at all.
    evidence: tuple[str, ...] = ()
    #: The visible condition that would activate it.
    trigger: str
    #: Optional further confirmation, if the chart shows one.
    confirmation: str | None = None
    #: The visible condition that would falsify it.
    invalidation: str

    @model_validator(mode="after")
    def _grounded(self) -> ConditionalScenarioReading:
        _require_substantive_text(self.trigger, "a scenario trigger")
        _require_substantive_text(self.invalidation, "a scenario invalidation condition")
        if self.confirmation is not None:
            _require_substantive_text(self.confirmation, "a scenario confirmation")
        if len(self.evidence) > MAX_EVIDENCE_ITEMS:
            raise ValueError(f"evidence exceeds {MAX_EVIDENCE_ITEMS} items")
        _require_evidence(self.evidence, "a conditional scenario")
        return self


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

    # --- chart-reading-schema-v0.2 (A2C) structured interpretation ---
    # Additive and optional: a v0.1 reading omits all four and still
    # validates. Each is `ImageObservation`-wrapped, so interpretation
    # carries the same mechanical non-authoritative tag as every other
    # extracted value and can never be promoted.

    market_structure: ImageObservation[MarketStructureReading] | None = None
    level_zones: tuple[ImageObservation[LevelZoneReading], ...] = ()
    indicator_readings: tuple[ImageObservation[IndicatorReading], ...] = ()
    conditional_scenarios: tuple[ImageObservation[ConditionalScenarioReading], ...] = ()

    @model_validator(mode="after")
    def _interpretation_bounds(self) -> ChartReading:
        """Bound how much interpretation one reading may carry, and allow
        at most one scenario per direction.

        The per-bias limit is a safety rule, not tidiness: several
        same-direction scenarios would read as a ranked spread of
        outcomes, which is a likelihood claim expressed as repetition
        (spec §19.6 rule 2). Two scenarios — one each way — is the
        accepted shape.
        """
        if len(self.level_zones) > MAX_LEVEL_ZONES:
            raise ValueError(f"level_zones exceeds {MAX_LEVEL_ZONES} items")
        if len(self.indicator_readings) > MAX_INDICATOR_READINGS:
            raise ValueError(f"indicator_readings exceeds {MAX_INDICATOR_READINGS} items")

        biases = [scenario.value.bias for scenario in self.conditional_scenarios]
        if len(biases) > len(ScenarioBias):
            raise ValueError("at most one conditional scenario per bias is permitted")
        if len(set(biases)) != len(biases):
            raise ValueError("at most one conditional scenario per bias is permitted")
        return self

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
