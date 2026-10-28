"""Typed, separate A12B evidence responses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .rates import SuppressionReason


class RatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str | None
    numerator: int
    denominator: int
    sample_size: int
    suppressed: bool
    suppression_reason: SuppressionReason | None
    min_required: int | None

    @model_validator(mode="after")
    def validate_rate(self) -> RatePayload:
        if (
            self.sample_size != self.denominator
            or not 0 <= self.numerator <= self.denominator
            or self.suppressed != (self.value is None)
            or self.suppressed != (self.suppression_reason is not None)
        ):
            raise ValueError("inconsistent rate payload")
        return self


HistoricalWarning = Literal[
    "LOW_SAMPLE", "INSUFFICIENT_RESOLUTION", "COVERAGE_FUNNEL_NOTE",
    "BY_DESIGN_ZERO_ELIGIBLE",
]


class HistoricalMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signal_coverage: RatePayload | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    tp_vs_sl: RatePayload | None = Field(default=None, exclude_if=lambda value: value is None)
    resolution_rate: RatePayload | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    expired_rate: RatePayload | None = Field(default=None, exclude_if=lambda value: value is None)
    ambiguous_rate: RatePayload | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def validate_target_metrics(self) -> HistoricalMetrics:
        target_rates = (self.tp_vs_sl, self.resolution_rate, self.expired_rate, self.ambiguous_rate)
        present = sum(rate is not None for rate in target_rates)
        if present not in (0, 4):
            raise ValueError("partial historical target metrics")
        if not present and self.signal_coverage is None:
            raise ValueError("historical cell has no published metric")
        return self


class HistoricalBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    metrics: HistoricalMetrics
    candidate_counts: dict[str, int] | None = None
    target_counts: dict[str, int] | None
    warnings: list[HistoricalWarning]


class HistoricalWindow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: str
    end: str


class HistoricalProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_hash: str
    report_file_sha256: str
    dataset_version: str
    aggregation_contract_version: str
    outcome_policy_version: str


class HistoricalAnalyticsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_class: Literal["HISTORICAL_SIMULATED"]
    population: str
    dimension: str
    asset_class: str | None
    window: HistoricalWindow
    provenance: HistoricalProvenance
    metrics: HistoricalMetrics | None
    context_counts: dict[str, int] | None
    candidate_counts: dict[str, int] | None
    target_counts: dict[str, int] | None
    breakdowns: list[HistoricalBreakdown]
    warnings: list[HistoricalWarning]


class ForwardPopulation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    family: Literal["CRYPTO", "CROSS_ASSET"]
    target_level: Literal["1", "2", "3", "PRIMARY"]
    target_label: Literal["TP1", "TP2", "TP3", "PRIMARY"]


class ForwardMetrics(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signal_coverage: RatePayload | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    trackable_surface_coverage: RatePayload | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    tp_vs_sl: RatePayload
    resolution_rate: RatePayload
    expired_rate: RatePayload
    ambiguous_rate: RatePayload


class ForwardCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    open: int
    tp_hit: int
    sl_hit: int
    expired: int
    ambiguous: int
    insufficient_data: int
    resolved: int
    settled: int
    signals_with_no_terminal_target: int


class ForwardBreakdown(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str
    candidate_count: int
    tracked_count: int
    metrics: ForwardMetrics
    context_counts: ForwardCounts


class ForwardWindow(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: str
    end: str
    reference_time: str


class ForwardProvenance(BaseModel):
    model_config = ConfigDict(extra="forbid")

    forward_outcome_policy_version: str
    forward_opportunity_identity_version: str
    providers: list[str]


class ForwardAnalyticsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_class: Literal["FORWARD_OBSERVED"]
    population: ForwardPopulation
    window: ForwardWindow
    provenance: ForwardProvenance
    metrics: ForwardMetrics
    context_counts: ForwardCounts
    disposition_counts: dict[Literal[
        "TRACKED_SIGNAL", "NO_TRADE", "ANALYSIS_UNAVAILABLE",
        "SURFACE_NOT_TRACKABLE", "PLAN_ALREADY_EXPIRED",
    ], int]
    warnings: list[Literal["FORWARD_RATE_SUPPRESSED"]]
    breakdown_by: str | None
    breakdowns: list[ForwardBreakdown]
    omitted_breakdown_rows: int
