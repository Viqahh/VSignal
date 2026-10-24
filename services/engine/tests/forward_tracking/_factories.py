"""Builders that produce *valid* A11B records for tests.

Writes now take validated models, so the factories construct real records
and each negative test perturbs exactly one field. That is the point of the
hardening: a test can no longer smuggle an inconsistent row past the trust
boundary with a hand-written dict.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

from app.forward_tracking import (
    AnchorKind,
    ForwardDecisionOpportunity,
    ForwardEventType,
    ForwardLifecycleState,
    ForwardOutcomeEvent,
    ForwardSignal,
    ForwardSurface,
    OpportunityDisposition,
    first_admissible_market_key,
    forward_opportunity_id,
    forward_signal_id,
    target_geometry,
    tracking_slot_key,
)

OPEN = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
CLOSE = OPEN + timedelta(minutes=5)
SEAL = CLOSE + timedelta(minutes=1)

_PLAN = dict(
    asset_family="CRYPTO",
    instrument="BTCUSDT",
    timeframe="M5",
    trading_style="DAY_TRADE",
    requested_strategy_family="AUTO",
    selected_strategy_family="TREND_FOLLOWING",
    direction="BUY",
    analysis_bar_open_time=OPEN,
    analysis_bar_close_time=CLOSE,
    entry=Decimal("100"),
    stop=Decimal("95"),
    target_policy_version="risk-v0.3",
    analysis_contract_version="decision-support-analysis-v0.3",
    feature_version="features-v0.2",
    strategy_version="trend-following-v0.1",
    router_version="auto-router-v0.1",
    risk_version="risk-v0.3",
)
TARGETS = (("1", Decimal("105")), ("2", Decimal("110")), ("3", Decimal("115")))


def signal(**over) -> ForwardSignal:
    plan = {**_PLAN, **{k: v for k, v in over.items() if k in _PLAN}}
    targets = over.get("targets", TARGETS)
    sealed_at = over.get("sealed_at", SEAL)
    derived = dict(
        forward_signal_id=forward_signal_id(**plan, targets=targets),
        tracking_slot_key=tracking_slot_key(
            asset_family=plan["asset_family"],
            instrument=plan["instrument"],
            timeframe=plan["timeframe"],
            trading_style=plan["trading_style"],
            requested_strategy_family=plan["requested_strategy_family"],
            analysis_bar_open_time=plan["analysis_bar_open_time"],
        ),
        forward_identity_version="forward-signal-v0.1",
        surface=over.get("surface", ForwardSurface.CRYPTO_V3),
        target_geometry=target_geometry(targets),
        target_levels_json=json.dumps([[lvl, str(p)] for lvl, p in targets]),
        sealed_at=sealed_at,
        first_admissible_market_key=first_admissible_market_key(
            sealed_at=sealed_at,
            analysis_bar_close_time=plan["analysis_bar_close_time"],
            timeframe=plan["timeframe"],
        ),
        expires_at=sealed_at + timedelta(hours=12),
        data_shape="OHLC",
        entry_source="BINANCE_SPOT_LAST_TRADE",
        entry_as_of=sealed_at,
        source_provider="BINANCE",
        data_semantics="OHLC",
        capability_provenance_json=None,
        payload_json="{}",
        payload_digest="c" * 64,
        idempotency_key=uuid4(),
    )
    return ForwardSignal(**{**plan, **derived, **over})


#: A cross-asset plan: one PRIMARY target, intraday OHLC, and the
#: cross-asset analysis contract -- the other half of the frozen §1.4
#: matrix, so a surface rule can be tested on both sides.
CROSS_PLAN = dict(
    surface=ForwardSurface.CROSS_ASSET,
    analysis_contract_version="cross-asset-analysis-v0.1",
    asset_family="FOREX",
    instrument="EURUSD",
    strategy_version="NONE",
    router_version="NONE",
    risk_version="cross-asset-risk-v0.1",
    target_policy_version="cross-asset-risk-v0.1",
    targets=(("PRIMARY", Decimal("105")),),
)


#: The canonical instrument for each cross-asset family. P1-38 makes the
#: instrument/asset-class relation part of the sealed plan's trust
#: boundary, so a fixture can no longer pair METAL with EURUSD.
CROSS_INSTRUMENTS = {
    "FOREX": "EURUSD",
    "METAL": "XAUUSD",
    "ENERGY": "WTIUSD",
    "INDEX": "SPX",
}


def cross_signal(**over) -> ForwardSignal:
    plan = {**CROSS_PLAN, **over}
    if "instrument" not in over and plan["asset_family"] in CROSS_INSTRUMENTS:
        plan["instrument"] = CROSS_INSTRUMENTS[plan["asset_family"]]
    return signal(**plan)


def opportunity(**over) -> ForwardDecisionOpportunity:
    anchor_kind = over.get("anchor_kind", AnchorKind.BAR_OPEN_UTC)
    base = dict(
        surface=ForwardSurface.CRYPTO_V3,
        analysis_contract_version="decision-support-analysis-v0.3",
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        data_shape="OHLC",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
    )
    ident = {k: over.get(k, v) for k, v in base.items()}
    anchor = over.get("anchor", OPEN if anchor_kind is AnchorKind.BAR_OPEN_UTC else None)
    rest = dict(
        forward_opportunity_identity_version="forward-opportunity-v0.1",
        selected_strategy_family="TREND_FOLLOWING",
        direction="NO_TRADE",
        analysis_bar_open_time=OPEN if anchor_kind is AnchorKind.BAR_OPEN_UTC else None,
        analysis_bar_close_time=CLOSE if anchor_kind is AnchorKind.BAR_OPEN_UTC else None,
        disposition=OpportunityDisposition.NO_TRADE,
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        router_version="auto-router-v0.1",
        risk_version="risk-v0.3",
        generated_at=SEAL,
        forward_signal_id=None,
        idempotency_key=uuid4(),
    )
    anchor_text = (
        anchor.isoformat(timespec="seconds")
        if anchor_kind is AnchorKind.BAR_OPEN_UTC
        else anchor.isoformat()
    )
    computed = dict(
        forward_opportunity_id=forward_opportunity_id(
            **ident, anchor_kind=anchor_kind, anchor=anchor
        ),
        anchor_kind=anchor_kind,
        anchor_value=anchor_text,
    )
    payload = {**ident, **rest, **computed}
    payload.update({k: v for k, v in over.items() if k in payload})
    return ForwardDecisionOpportunity(**payload)


def event(signal_id: str, **over) -> ForwardOutcomeEvent:
    base = dict(
        id=uuid4(),
        forward_signal_id=signal_id,
        sequence=1,
        event_type=ForwardEventType.STATE_CHANGED,
        lifecycle_state=ForwardLifecycleState.ACTIVE,
        idempotency_key="1" * 64,
    )
    return ForwardOutcomeEvent(**{**base, **over})


def ingested(signal_id: str, **over) -> ForwardOutcomeEvent:
    """A complete EVIDENCE_INGESTED row -- the frozen payload is mandatory."""
    base = dict(
        event_type=ForwardEventType.EVIDENCE_INGESTED,
        evidence_market_key=CLOSE,
        evidence_close_time=CLOSE + timedelta(minutes=5),
        evidence_open=Decimal("100"),
        evidence_high=Decimal("106"),
        evidence_low=Decimal("99"),
        evidence_close=Decimal("104"),
        canonical_evidence_digest="b" * 64,
        provider="BINANCE",
        data_semantics="OHLC",
        provider_as_of=CLOSE,
    )
    return event(signal_id, **{**base, **over})


def coverage(signal_id: str, **over) -> ForwardOutcomeEvent:
    """A complete ACQUISITION_COVERAGE row -- the watermark justifies a gap."""
    base = dict(
        event_type=ForwardEventType.ACQUISITION_COVERAGE,
        requested_timeframe="M5",
        requested_window_start=CLOSE,
        requested_window_end=CLOSE + timedelta(hours=1),
        coverage_watermark=CLOSE + timedelta(minutes=30),
        provider="BINANCE",
        provider_as_of=CLOSE + timedelta(hours=1),
        data_semantics="OHLC",
    )
    return event(signal_id, **{**base, **over})
