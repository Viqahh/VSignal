"""Immutable A11B record models.

Validation here is the trust boundary for what may be sealed: a row that
reaches the repository has already been checked against the frozen contract,
so the database CHECKs are a second line rather than the only one.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, model_validator

from .domain import (
    AnchorKind,
    ForwardEventType,
    ForwardEvidenceClass,
    ForwardLifecycleState,
    ForwardSurface,
    OpportunityDisposition,
)


def _require_utc(value: datetime | None, field: str) -> None:
    if value is None:
        return
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    if value.utcoffset() != UTC.utcoffset(value):
        raise ValueError(f"{field} must be UTC")


class ForwardDecisionOpportunity(BaseModel):
    """One observed decision slot, whatever became of it."""

    model_config = {"frozen": True}

    forward_opportunity_id: str
    forward_opportunity_identity_version: str
    evidence_class: ForwardEvidenceClass = ForwardEvidenceClass.FORWARD_OBSERVED
    surface: ForwardSurface
    analysis_contract_version: str
    asset_family: str
    instrument: str
    timeframe: str | None
    data_shape: str | None
    trading_style: str
    requested_strategy_family: str
    selected_strategy_family: str | None
    direction: str | None
    anchor_kind: AnchorKind
    anchor_value: str
    analysis_bar_open_time: datetime | None
    analysis_bar_close_time: datetime | None
    disposition: OpportunityDisposition
    feature_version: str
    strategy_version: str
    router_version: str
    risk_version: str
    generated_at: datetime
    forward_signal_id: str | None
    idempotency_key: UUID

    @model_validator(mode="after")
    def _check(self) -> ForwardDecisionOpportunity:
        for name in (
            "analysis_bar_open_time",
            "analysis_bar_close_time",
            "generated_at",
        ):
            _require_utc(getattr(self, name), name)
        tracked = self.disposition is OpportunityDisposition.TRACKED_SIGNAL
        if tracked != (self.forward_signal_id is not None):
            raise ValueError(
                "forward_signal_id is set exactly when disposition is TRACKED_SIGNAL"
            )
        if self.anchor_kind is AnchorKind.BAR_OPEN_UTC:
            if self.analysis_bar_open_time is None:
                raise ValueError("a BAR_OPEN_UTC anchor requires an analysis bar open")
        else:
            # A date-keyed surface has no exact instant, and none is invented.
            if self.analysis_bar_open_time is not None:
                raise ValueError(
                    f"{self.anchor_kind.value} must not carry a manufactured instant"
                )
            date.fromisoformat(self.anchor_value)
        if tracked and self.direction not in {"BUY", "SELL"}:
            raise ValueError("a tracked signal must be BUY or SELL")
        return self


class ForwardSignal(BaseModel):
    """An immutable sealed plan."""

    model_config = {"frozen": True}

    forward_signal_id: str
    tracking_slot_key: str
    forward_identity_version: str
    target_policy_version: str
    evidence_class: ForwardEvidenceClass = ForwardEvidenceClass.FORWARD_OBSERVED
    surface: ForwardSurface
    analysis_contract_version: str
    asset_family: str
    instrument: str
    timeframe: str
    data_shape: str
    trading_style: str
    requested_strategy_family: str
    selected_strategy_family: str
    direction: str
    analysis_bar_open_time: datetime
    analysis_bar_close_time: datetime
    entry: Decimal
    stop: Decimal
    target_geometry: str
    target_levels_json: str
    sealed_at: datetime
    first_admissible_market_key: datetime
    expires_at: datetime
    feature_version: str
    strategy_version: str
    router_version: str
    risk_version: str
    entry_source: str | None
    entry_as_of: datetime | None
    source_provider: str
    data_semantics: str
    capability_provenance_json: str | None
    payload_json: str
    payload_digest: str
    idempotency_key: UUID

    @model_validator(mode="after")
    def _check(self) -> ForwardSignal:
        for name in (
            "analysis_bar_open_time",
            "analysis_bar_close_time",
            "sealed_at",
            "first_admissible_market_key",
            "expires_at",
            "entry_as_of",
        ):
            _require_utc(getattr(self, name), name)
        if self.direction not in {"BUY", "SELL"}:
            raise ValueError("a tracked signal must be BUY or SELL")
        if self.data_shape != "OHLC":
            raise ValueError("only OHLC surfaces are trackable in A11 v0.1")
        if self.expires_at <= self.sealed_at:
            # The PLAN_ALREADY_EXPIRED disposition exists for this case; such
            # a plan is recorded as an opportunity, never as a tracked signal.
            raise ValueError("expires_at must be after sealed_at")
        if self.first_admissible_market_key < self.analysis_bar_close_time:
            raise ValueError(
                "first_admissible_market_key cannot precede the analysis bar close"
            )
        return self


class ForwardOutcomeEvent(BaseModel):
    """One append-only event. A11B stores it; A11C decides when to emit."""

    model_config = {"frozen": True}

    id: UUID
    forward_signal_id: str
    sequence: int
    event_type: ForwardEventType
    target_level: str | None = None
    target_state: str | None = None
    lifecycle_state: ForwardLifecycleState | None = None
    evidence_market_key: datetime | None = None
    evidence_close_time: datetime | None = None
    evidence_open: Decimal | None = None
    evidence_high: Decimal | None = None
    evidence_low: Decimal | None = None
    evidence_close: Decimal | None = None
    canonical_evidence_digest: str | None = None
    acquisition_request_id: str | None = None
    requested_timeframe: str | None = None
    requested_window_start: datetime | None = None
    requested_window_end: datetime | None = None
    coverage_watermark: datetime | None = None
    provider: str | None = None
    data_semantics: str | None = None
    provider_as_of: datetime | None = None
    detail_json: str | None = None
    idempotency_key: str

    @model_validator(mode="after")
    def _check(self) -> ForwardOutcomeEvent:
        for name in (
            "evidence_market_key",
            "evidence_close_time",
            "requested_window_start",
            "requested_window_end",
            "coverage_watermark",
            "provider_as_of",
        ):
            _require_utc(getattr(self, name), name)
        if self.sequence < 1:
            raise ValueError("sequence starts at 1")
        if (
            self.coverage_watermark is not None
            and self.event_type is not ForwardEventType.ACQUISITION_COVERAGE
        ):
            # Only a successful acquisition may advance the watermark, so a
            # failure event can never certify a gap.
            raise ValueError("only ACQUISITION_COVERAGE may carry a coverage watermark")
        return self
