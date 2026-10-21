"""Immutable A11B record models.

Validation here is the trust boundary for what may be sealed: a row that
reaches the repository has already been checked against the frozen contract,
so the database CHECKs are a second line rather than the only one.
"""

from __future__ import annotations

import json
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
    ForwardTargetState,
    OpportunityDisposition,
)
from .identity import (
    anchor_value as canonical_anchor_value,
)
from .identity import (
    first_admissible_market_key as derive_first_admissible_market_key,
)
from .identity import (
    forward_opportunity_id,
    forward_signal_id,
    tracking_slot_key,
)
from .identity import (
    target_geometry as canonical_target_geometry,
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
            # A date-keyed surface has no exact instant, and none is invented
            # -- neither bar timestamp may be fabricated as midnight.
            if (
                self.analysis_bar_open_time is not None
                or self.analysis_bar_close_time is not None
            ):
                raise ValueError(
                    f"{self.anchor_kind.value} must not carry a manufactured instant"
                )
            date.fromisoformat(self.anchor_value)
        if tracked and self.direction not in {"BUY", "SELL"}:
            raise ValueError("a tracked signal must be BUY or SELL")
        # A caller-supplied digest is never trusted: it is recomputed from
        # the row's own fields. Otherwise an arbitrary well-shaped 64-hex
        # string could be stored as the identity of unrelated data, which
        # would defeat the one responsibility this slice has.
        expected_anchor = canonical_anchor_value(
            self.anchor_kind,
            self.analysis_bar_open_time
            if self.anchor_kind is AnchorKind.BAR_OPEN_UTC
            else date.fromisoformat(self.anchor_value),
        )
        if self.anchor_value != expected_anchor:
            raise ValueError(
                "anchor_value must be the canonical rendering of its anchor"
            )
        expected_id = forward_opportunity_id(
            surface=self.surface,
            analysis_contract_version=self.analysis_contract_version,
            asset_family=self.asset_family,
            instrument=self.instrument,
            timeframe=self.timeframe,
            data_shape=self.data_shape,
            trading_style=self.trading_style,
            requested_strategy_family=self.requested_strategy_family,
            anchor_kind=self.anchor_kind,
            anchor=self.analysis_bar_open_time
            if self.anchor_kind is AnchorKind.BAR_OPEN_UTC
            else date.fromisoformat(self.anchor_value),
        )
        if self.forward_opportunity_id != expected_id:
            raise ValueError(
                "forward_opportunity_id does not match this opportunity's fields"
            )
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
    timeframe_seconds: int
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
        # -- P1-14: the stored causal key must be the derived one ----------
        # Requiring only `>= analysis_bar_close_time` let a key precede
        # `sealed_at`: analysis close 10:00, sealed 10:06, key 10:05 passed,
        # which would admit a 10:05-10:10 bar whose interval began before
        # the signal existed. An arbitrary later timestamp is not accepted
        # either -- the key must equal the derivation exactly.
        expected_key = derive_first_admissible_market_key(
            sealed_at=self.sealed_at,
            analysis_bar_close_time=self.analysis_bar_close_time,
            timeframe_seconds=self.timeframe_seconds,
        )
        if self.first_admissible_market_key != expected_key:
            raise ValueError(
                "first_admissible_market_key must equal the derived causal key "
                f"{expected_key.isoformat()}"
            )
        if self.first_admissible_market_key < self.sealed_at:
            raise ValueError(
                "first_admissible_market_key cannot precede sealed_at"
            )
        # -- P1-15: digests are recomputed, never trusted ------------------
        targets = [
            (level, Decimal(price))
            for level, price in json.loads(self.target_levels_json)
        ]
        expected_geometry = canonical_target_geometry(targets)
        if self.target_geometry != expected_geometry:
            raise ValueError(
                "target_geometry must be the canonical rendering of "
                "target_levels_json"
            )
        expected_signal_id = forward_signal_id(
            asset_family=self.asset_family,
            instrument=self.instrument,
            timeframe=self.timeframe,
            trading_style=self.trading_style,
            requested_strategy_family=self.requested_strategy_family,
            selected_strategy_family=self.selected_strategy_family,
            direction=self.direction,
            analysis_bar_open_time=self.analysis_bar_open_time,
            analysis_bar_close_time=self.analysis_bar_close_time,
            entry=self.entry,
            stop=self.stop,
            target_policy_version=self.target_policy_version,
            targets=targets,
            analysis_contract_version=self.analysis_contract_version,
            feature_version=self.feature_version,
            strategy_version=self.strategy_version,
            router_version=self.router_version,
            risk_version=self.risk_version,
        )
        if self.forward_signal_id != expected_signal_id:
            raise ValueError(
                "forward_signal_id does not match this plan's sealed fields"
            )
        expected_slot = tracking_slot_key(
            asset_family=self.asset_family,
            instrument=self.instrument,
            timeframe=self.timeframe,
            trading_style=self.trading_style,
            requested_strategy_family=self.requested_strategy_family,
            analysis_bar_open_time=self.analysis_bar_open_time,
        )
        if self.tracking_slot_key != expected_slot:
            raise ValueError(
                "tracking_slot_key does not match this plan's decision slot"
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
    target_state: ForwardTargetState | None = None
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
        # -- P1-18: the frozen payload must actually be present ------------
        # An EVIDENCE_INGESTED row with no OHLC, or an ACQUISITION_COVERAGE
        # row with no watermark, could not support the event-only rebuild
        # invariant the contract promises. EVIDENCE_EVALUATED deliberately
        # does NOT repeat the payload: it references an already-admitted
        # market key, which is the smallest contract sufficient to rebuild.
        if self.event_type is ForwardEventType.EVIDENCE_INGESTED:
            required = (
                "evidence_market_key",
                "evidence_close_time",
                "evidence_open",
                "evidence_high",
                "evidence_low",
                "evidence_close",
                "canonical_evidence_digest",
                "provider",
                "data_semantics",
                "provider_as_of",
            )
            missing = [f for f in required if getattr(self, f) is None]
            if missing:
                raise ValueError(
                    f"EVIDENCE_INGESTED requires the frozen evidence payload: "
                    f"missing {missing}"
                )
        if self.event_type is ForwardEventType.EVIDENCE_EVALUATED:
            if self.evidence_market_key is None:
                raise ValueError(
                    "EVIDENCE_EVALUATED must reference the market key it evaluated"
                )
        if self.event_type is ForwardEventType.ACQUISITION_COVERAGE:
            # `acquisition_request_id` stays optional per A11A ("when
            # available"); everything needed to justify a certified gap does
            # not.
            required = (
                "requested_timeframe",
                "requested_window_start",
                "requested_window_end",
                "coverage_watermark",
                "provider",
                "provider_as_of",
                "data_semantics",
            )
            missing = [f for f in required if getattr(self, f) is None]
            if missing:
                raise ValueError(
                    f"ACQUISITION_COVERAGE requires durable coverage evidence: "
                    f"missing {missing}"
                )
            assert self.requested_window_start is not None
            assert self.requested_window_end is not None
            if self.requested_window_start > self.requested_window_end:
                raise ValueError("requested_window_start must not exceed its end")
        return self
