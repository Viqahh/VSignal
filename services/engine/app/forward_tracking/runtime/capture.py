"""Pure adapters: an accepted runtime analysis artifact -> A11B records.

**Nothing is re-derived here.** Features, strategy evaluation, AUTO routing
and risk evaluation have already run; this module reads the artifact they
produced and maps it onto the frozen A11A dispositions. A route must never
assemble thirty persistence fields by hand, and the tracker must never
re-run Stage A.

No provider, no network, no database: these are functions of (artifact,
`sealed_at`) only.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from app.cross_asset.domain import interval_seconds
from app.cross_asset.runtime import CrossAssetAnalysis, DataShape
from app.multi_strategy.analysis import (
    DecisionSupportAnalysisV3,
    RiskScenarioStatusV3,
    StrategyAnalysisStatus,
)
from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from ..domain import (
    CROSS_ASSET_TARGET_LEVEL,
    FORWARD_OPPORTUNITY_IDENTITY_VERSION,
    FORWARD_OUTCOME_POLICY_VERSION,
    FORWARD_SIGNAL_IDENTITY_VERSION,
    AnchorKind,
    ForwardSurface,
    ForwardTrackingError,
    OpportunityDisposition,
)
from ..identity import (
    anchor_value,
    cross_asset_versions,
    crypto_versions,
    first_admissible_market_key,
    forward_opportunity_id,
    forward_signal_id,
    target_geometry,
    tracking_slot_key,
)
from ..models import ForwardDecisionOpportunity, ForwardSignal

__all__ = ["ForwardCapture", "cross_asset_capture", "crypto_capture"]

#: The crypto target policy version is the risk contract that produced the
#: levels, exactly as A11A records; cross-asset's single PRIMARY level comes
#: from its own risk version.
_NO_TRADE = "NO_TRADE"


@dataclass(frozen=True)
class ForwardCapture:
    """What one observed decision becomes.

    `signal` is present **only** for `TRACKED_SIGNAL`. A plan is never
    manufactured to avoid an unavailable disposition.
    """

    opportunity: ForwardDecisionOpportunity
    signal: ForwardSignal | None

    def __post_init__(self) -> None:
        tracked = self.opportunity.disposition is OpportunityDisposition.TRACKED_SIGNAL
        if tracked != (self.signal is not None):
            raise ForwardTrackingError(
                "a signal exists exactly when the disposition is TRACKED_SIGNAL"
            )


def _digest(payload: str) -> str:
    return hashlib.sha256(payload.encode()).hexdigest()


def _require_utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ForwardTrackingError(f"{field} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ForwardTrackingError(f"{field} must be UTC")
    return value


def _build(
    *,
    surface: ForwardSurface,
    analysis_contract_version: str,
    asset_family: str,
    instrument: str,
    timeframe: str | None,
    data_shape: str | None,
    trading_style: str,
    requested_strategy_family: str,
    selected_strategy_family: str | None,
    direction: str | None,
    anchor_kind: AnchorKind,
    anchor: datetime | date,
    analysis_bar_open_time: datetime | None,
    analysis_bar_close_time: datetime | None,
    disposition: OpportunityDisposition,
    versions: dict[str, str],
    generated_at: datetime,
    signal: ForwardSignal | None,
) -> ForwardCapture:
    opportunity = ForwardDecisionOpportunity(
        forward_opportunity_id=forward_opportunity_id(
            surface=surface,
            analysis_contract_version=analysis_contract_version,
            asset_family=asset_family,
            instrument=instrument,
            timeframe=timeframe,
            data_shape=data_shape,
            trading_style=trading_style,
            requested_strategy_family=requested_strategy_family,
            anchor_kind=anchor_kind,
            anchor=anchor,
        ),
        forward_opportunity_identity_version=FORWARD_OPPORTUNITY_IDENTITY_VERSION,
        surface=surface,
        analysis_contract_version=analysis_contract_version,
        asset_family=asset_family,
        instrument=instrument,
        timeframe=timeframe,
        data_shape=data_shape,
        trading_style=trading_style,
        requested_strategy_family=requested_strategy_family,
        selected_strategy_family=selected_strategy_family,
        direction=direction,
        anchor_kind=anchor_kind,
        anchor_value=anchor_value(anchor_kind, anchor),
        analysis_bar_open_time=analysis_bar_open_time,
        analysis_bar_close_time=analysis_bar_close_time,
        disposition=disposition,
        feature_version=versions["feature_version"],
        strategy_version=versions["strategy_version"],
        router_version=versions["router_version"],
        risk_version=versions["risk_version"],
        generated_at=generated_at,
        forward_signal_id=signal.forward_signal_id if signal is not None else None,
        idempotency_key=uuid4(),
    )
    return ForwardCapture(opportunity=opportunity, signal=signal)


# =====================================================================
# crypto v3 -- decision-support-analysis-v0.3
# =====================================================================


def crypto_capture(
    analysis: DecisionSupportAnalysisV3, *, sealed_at: datetime
) -> ForwardCapture:
    """One observed crypto v3 decision.

    `sealed_at` is the **server-owned** instant at which the tracking record
    is committed. It is never accepted from a client and never substituted
    by `generated_at`: anchoring the causal cut on generation would let an
    ingestion delay silently admit a bar that closed before the record
    existed.
    """
    _require_utc(sealed_at, "sealed_at")
    overview = analysis.market_overview
    candle = overview.latest_closed_candle
    versions = crypto_versions(
        feature_version=analysis.versions.feature_version,
        strategy_version=analysis.versions.strategy_version,
        risk_version=analysis.versions.risk_version,
        router_version=analysis.versions.router_version,
    )
    strategy = analysis.strategy_analysis
    risk = analysis.risk_scenario
    decision = risk.decision

    common = dict(
        surface=ForwardSurface.CRYPTO_V3,
        analysis_contract_version=analysis.contract_version,
        asset_family="CRYPTO",
        instrument=overview.symbol,
        timeframe=overview.timeframe,
        data_shape="OHLC",
        trading_style=analysis.trading_style.value,
        requested_strategy_family=analysis.requested_strategy_family.value,
        selected_strategy_family=analysis.selected_strategy_family.value,
        anchor_kind=AnchorKind.BAR_OPEN_UTC,
        anchor=candle.open_time,
        analysis_bar_open_time=candle.open_time,
        analysis_bar_close_time=candle.close_time,
        versions=dict(versions),
        generated_at=overview.market_data_as_of,
    )

    # -- the strategy itself could not be produced -----------------------
    if strategy.status is not StrategyAnalysisStatus.AVAILABLE:
        return _build(
            **common,
            direction=None,
            disposition=OpportunityDisposition.ANALYSIS_UNAVAILABLE,
            signal=None,
        )
    assert strategy.decision is not None

    # -- a genuine no-trade is a decision, not an absence ----------------
    if strategy.decision.direction.value == _NO_TRADE:
        return _build(
            **common,
            direction=_NO_TRADE,
            disposition=OpportunityDisposition.NO_TRADE,
            signal=None,
        )

    # -- risk could not turn the strategy into a sealable plan ------------
    if risk.status is not RiskScenarioStatusV3.AVAILABLE or decision is None:
        return _build(
            **common,
            direction=None,
            disposition=OpportunityDisposition.ANALYSIS_UNAVAILABLE,
            signal=None,
        )
    if decision.direction.value == _NO_TRADE:
        return _build(
            **common,
            direction=_NO_TRADE,
            disposition=OpportunityDisposition.NO_TRADE,
            signal=None,
        )

    targets = tuple(
        (str(target.level), target.price) for target in decision.targets
    )
    if (
        decision.entry is None
        or decision.stop is None
        or not targets
        or decision.expires_at is None
    ):
        # An incomplete plan is recorded as unavailable. Fabricating a
        # missing level to reach TRACKED_SIGNAL is exactly what the
        # disposition vocabulary exists to prevent.
        return _build(
            **common,
            direction=decision.direction.value,
            disposition=OpportunityDisposition.ANALYSIS_UNAVAILABLE,
            signal=None,
        )

    expires_at = _require_utc(decision.expires_at, "expires_at")
    if expires_at <= sealed_at:
        # No forward evidence window exists; visibly not tracked rather
        # than tracked and instantly expired.
        return _build(
            **common,
            direction=decision.direction.value,
            disposition=OpportunityDisposition.PLAN_ALREADY_EXPIRED,
            signal=None,
        )

    signal = _seal(
        surface=ForwardSurface.CRYPTO_V3,
        analysis_contract_version=analysis.contract_version,
        asset_family="CRYPTO",
        instrument=overview.symbol,
        timeframe=overview.timeframe,
        trading_style=analysis.trading_style.value,
        requested_strategy_family=analysis.requested_strategy_family.value,
        selected_strategy_family=analysis.selected_strategy_family.value,
        direction=decision.direction.value,
        analysis_bar_open_time=candle.open_time,
        analysis_bar_close_time=candle.close_time,
        entry=decision.entry,
        stop=decision.stop,
        targets=targets,
        target_policy_version=decision.risk_version,
        versions=dict(versions),
        sealed_at=sealed_at,
        expires_at=expires_at,
        entry_source=risk.entry_source,
        entry_as_of=risk.entry_as_of,
        source_provider=overview.market_data_provider,
        data_semantics="OHLC",
        capability_provenance_json=None,
        payload_json=decision.model_dump_json(),
    )
    return _build(
        **common,
        direction=decision.direction.value,
        disposition=OpportunityDisposition.TRACKED_SIGNAL,
        signal=signal,
    )


# =====================================================================
# cross-asset -- cross-asset-analysis-v0.1
# =====================================================================


def cross_asset_capture(
    analysis: CrossAssetAnalysis, *, sealed_at: datetime
) -> ForwardCapture:
    """One observed cross-asset decision.

    `latest_observation` is read **exactly as published**: an ISO datetime
    for intraday OHLC and an ISO date for date-keyed `D1`/`DAILY_REFERENCE`.
    No midnight UTC is manufactured for the latter, which is why those cells
    carry a date anchor and are never trackable.
    """
    _require_utc(sealed_at, "sealed_at")
    versions = cross_asset_versions(
        feature_version=analysis.feature_version,
        risk_version=analysis.risk_version,
    )
    intraday = (
        analysis.data_shape is DataShape.OHLC
        and analysis.timeframe is not None
        and analysis.timeframe != "D1"
    )
    if intraday:
        assert analysis.timeframe is not None
        bar_open = _require_utc(
            datetime.fromisoformat(analysis.latest_observation), "latest_observation"
        )
        bar_close = bar_open + timedelta(seconds=interval_seconds(analysis.timeframe))
        anchor_kind, anchor = AnchorKind.BAR_OPEN_UTC, bar_open
    else:
        bar_open = bar_close = None
        anchor = date.fromisoformat(analysis.latest_observation)
        anchor_kind = (
            AnchorKind.SESSION_DATE
            if analysis.data_shape is DataShape.OHLC
            else AnchorKind.OBSERVED_DATE
        )

    common = dict(
        surface=ForwardSurface.CROSS_ASSET,
        analysis_contract_version=analysis.contract_version,
        asset_family=analysis.asset_class.value,
        instrument=analysis.instrument,
        timeframe=analysis.timeframe,
        data_shape=analysis.data_shape.value,
        trading_style=analysis.style.value,
        requested_strategy_family=analysis.strategy_requested.value,
        selected_strategy_family=analysis.strategy_used.value,
        anchor_kind=anchor_kind,
        anchor=anchor,
        analysis_bar_open_time=bar_open,
        analysis_bar_close_time=bar_close,
        versions=dict(versions),
        generated_at=analysis.generated_at,
    )

    if analysis.direction.value == _NO_TRADE:
        return _build(
            **common,
            direction=_NO_TRADE,
            disposition=OpportunityDisposition.NO_TRADE,
            signal=None,
        )

    if not intraday:
        # Actionable, but date-keyed: it cannot establish `high >= target`,
        # `low <= stop`, same-bar ambiguity or first-touch order, so it is
        # visibly excluded from tracking rather than resolved dishonestly.
        return _build(
            **common,
            direction=analysis.direction.value,
            disposition=OpportunityDisposition.SURFACE_NOT_TRACKABLE,
            signal=None,
        )

    if analysis.entry is None or analysis.stop_loss is None or analysis.take_profit is None:
        return _build(
            **common,
            direction=analysis.direction.value,
            disposition=OpportunityDisposition.ANALYSIS_UNAVAILABLE,
            signal=None,
        )

    assert bar_close is not None
    # A11A §5.3: expiry is derived from the analysis bar, never from
    # `sealed_at` -- anchoring on the seal would make the horizon a function
    # of server latency rather than of the market.
    expires_at = bar_close + timedelta(seconds=STYLE_HORIZON_SECONDS[analysis.style])
    if expires_at <= sealed_at:
        return _build(
            **common,
            direction=analysis.direction.value,
            disposition=OpportunityDisposition.PLAN_ALREADY_EXPIRED,
            signal=None,
        )

    assert bar_open is not None
    assert analysis.timeframe is not None
    signal = _seal(
        surface=ForwardSurface.CROSS_ASSET,
        analysis_contract_version=analysis.contract_version,
        asset_family=analysis.asset_class.value,
        instrument=analysis.instrument,
        timeframe=analysis.timeframe,
        trading_style=analysis.style.value,
        requested_strategy_family=analysis.strategy_requested.value,
        selected_strategy_family=analysis.strategy_used.value,
        direction=analysis.direction.value,
        analysis_bar_open_time=bar_open,
        analysis_bar_close_time=bar_close,
        entry=analysis.entry,
        stop=analysis.stop_loss,
        targets=((CROSS_ASSET_TARGET_LEVEL, analysis.take_profit),),
        target_policy_version=analysis.risk_version,
        versions=dict(versions),
        sealed_at=sealed_at,
        expires_at=expires_at,
        entry_source=None,
        entry_as_of=None,
        source_provider=analysis.provider,
        data_semantics=analysis.data_semantics,
        capability_provenance_json=analysis.capability_provenance.model_dump_json(),
        payload_json=analysis.model_dump_json(),
    )
    return _build(
        **common,
        direction=analysis.direction.value,
        disposition=OpportunityDisposition.TRACKED_SIGNAL,
        signal=signal,
    )


def _seal(
    *,
    surface: ForwardSurface,
    analysis_contract_version: str,
    asset_family: str,
    instrument: str,
    timeframe: str,
    trading_style: str,
    requested_strategy_family: str,
    selected_strategy_family: str,
    direction: str,
    analysis_bar_open_time: datetime,
    analysis_bar_close_time: datetime,
    entry: Decimal,
    stop: Decimal,
    targets: tuple[tuple[str, Decimal], ...],
    target_policy_version: str,
    versions: dict[str, str],
    sealed_at: datetime,
    expires_at: datetime,
    entry_source: str | None,
    entry_as_of: datetime | None,
    source_provider: str,
    data_semantics: str,
    capability_provenance_json: str | None,
    payload_json: str,
) -> ForwardSignal:
    """Assemble the immutable plan. The model recomputes every digest."""
    import json

    plan = dict(
        asset_family=asset_family,
        instrument=instrument,
        timeframe=timeframe,
        trading_style=trading_style,
        requested_strategy_family=requested_strategy_family,
        selected_strategy_family=selected_strategy_family,
        direction=direction,
        analysis_bar_open_time=analysis_bar_open_time,
        analysis_bar_close_time=analysis_bar_close_time,
        entry=entry,
        stop=stop,
        target_policy_version=target_policy_version,
        analysis_contract_version=analysis_contract_version,
        feature_version=versions["feature_version"],
        strategy_version=versions["strategy_version"],
        router_version=versions["router_version"],
        risk_version=versions["risk_version"],
    )
    return ForwardSignal(
        forward_signal_id=forward_signal_id(**plan, targets=targets),
        tracking_slot_key=tracking_slot_key(
            asset_family=asset_family,
            instrument=instrument,
            timeframe=timeframe,
            trading_style=trading_style,
            requested_strategy_family=requested_strategy_family,
            analysis_bar_open_time=analysis_bar_open_time,
        ),
        forward_identity_version=FORWARD_SIGNAL_IDENTITY_VERSION,
        surface=surface,
        target_geometry=target_geometry(targets),
        target_levels_json=json.dumps([[level, str(price)] for level, price in targets]),
        sealed_at=sealed_at,
        first_admissible_market_key=first_admissible_market_key(
            sealed_at=sealed_at,
            analysis_bar_close_time=analysis_bar_close_time,
            timeframe=timeframe,
        ),
        expires_at=expires_at,
        data_shape="OHLC",
        entry_source=entry_source,
        entry_as_of=entry_as_of,
        source_provider=source_provider,
        data_semantics=data_semantics,
        capability_provenance_json=capability_provenance_json,
        payload_json=payload_json,
        payload_digest=_digest(payload_json),
        idempotency_key=uuid4(),
        **plan,
    )


#: Re-exported so a caller can assert which policy produced a capture
#: without importing the resolver.
OUTCOME_POLICY_VERSION = FORWARD_OUTCOME_POLICY_VERSION
