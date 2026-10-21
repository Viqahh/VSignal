"""A11B model validation: the trust boundary before anything is stored."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.forward_tracking import (
    AnchorKind,
    ForwardDecisionOpportunity,
    ForwardEventType,
    ForwardOutcomeEvent,
    ForwardSignal,
    ForwardSurface,
    OpportunityDisposition,
)

_OPEN = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
_CLOSE = datetime(2026, 10, 21, 10, 5, tzinfo=UTC)
_SEAL = datetime(2026, 10, 21, 10, 6, tzinfo=UTC)
_HEX = "a" * 64


def _signal(**over):
    base = dict(
        forward_signal_id=_HEX,
        tracking_slot_key="b" * 64,
        forward_identity_version="forward-signal-v0.1",
        target_policy_version="risk-v0.3",
        surface=ForwardSurface.CRYPTO_V3,
        analysis_contract_version="decision-support-analysis-v0.3",
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        data_shape="OHLC",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        selected_strategy_family="TREND_FOLLOWING",
        direction="BUY",
        analysis_bar_open_time=_OPEN,
        analysis_bar_close_time=_CLOSE,
        entry=Decimal("100"),
        stop=Decimal("95"),
        target_geometry="1=105;2=110;3=115",
        target_levels_json='[["1","105"],["2","110"],["3","115"]]',
        sealed_at=_SEAL,
        first_admissible_market_key=datetime(2026, 10, 21, 10, 10, tzinfo=UTC),
        expires_at=datetime(2026, 10, 21, 22, 6, tzinfo=UTC),
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        router_version="auto-router-v0.1",
        risk_version="risk-v0.3",
        entry_source="BINANCE_SPOT_LAST_TRADE",
        entry_as_of=_SEAL,
        source_provider="BINANCE",
        data_semantics="OHLC",
        capability_provenance_json=None,
        payload_json="{}",
        payload_digest="c" * 64,
        idempotency_key=uuid4(),
    )
    return ForwardSignal(**{**base, **over})


def test_a_valid_signal_is_accepted() -> None:
    assert _signal().evidence_class.value == "FORWARD_OBSERVED"


def test_a_signal_must_be_directional() -> None:
    with pytest.raises(ValidationError):
        _signal(direction="NO_TRADE")


def test_only_ohlc_is_trackable() -> None:
    with pytest.raises(ValidationError):
        _signal(data_shape="DAILY_REFERENCE")


def test_an_already_expired_plan_cannot_be_a_tracked_signal() -> None:
    """That case is `PLAN_ALREADY_EXPIRED`, recorded as an opportunity."""
    with pytest.raises(ValidationError):
        _signal(expires_at=_SEAL)


def test_the_admissible_key_cannot_precede_the_analysis_bar_close() -> None:
    with pytest.raises(ValidationError):
        _signal(first_admissible_market_key=_OPEN)


def test_naive_timestamps_are_refused() -> None:
    with pytest.raises(ValidationError):
        _signal(sealed_at=_SEAL.replace(tzinfo=None))


def _opportunity(**over):
    base = dict(
        forward_opportunity_id="d" * 64,
        forward_opportunity_identity_version="forward-opportunity-v0.1",
        surface=ForwardSurface.CRYPTO_V3,
        analysis_contract_version="decision-support-analysis-v0.3",
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        data_shape="OHLC",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        selected_strategy_family="TREND_FOLLOWING",
        direction="NO_TRADE",
        anchor_kind=AnchorKind.BAR_OPEN_UTC,
        anchor_value=_OPEN.isoformat(timespec="seconds"),
        analysis_bar_open_time=_OPEN,
        analysis_bar_close_time=_CLOSE,
        disposition=OpportunityDisposition.NO_TRADE,
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        router_version="auto-router-v0.1",
        risk_version="risk-v0.3",
        generated_at=_SEAL,
        forward_signal_id=None,
        idempotency_key=uuid4(),
    )
    return ForwardDecisionOpportunity(**{**base, **over})


def test_a_no_trade_opportunity_is_recorded_without_a_signal() -> None:
    row = _opportunity()
    assert row.disposition is OpportunityDisposition.NO_TRADE
    assert row.forward_signal_id is None


def test_a_tracked_disposition_must_name_its_signal() -> None:
    with pytest.raises(ValidationError):
        _opportunity(disposition=OpportunityDisposition.TRACKED_SIGNAL)
    ok = _opportunity(
        disposition=OpportunityDisposition.TRACKED_SIGNAL,
        direction="BUY",
        forward_signal_id=_HEX,
    )
    assert ok.forward_signal_id == _HEX


def test_an_untracked_disposition_must_not_name_a_signal() -> None:
    with pytest.raises(ValidationError):
        _opportunity(forward_signal_id=_HEX)


def test_a_date_anchored_opportunity_carries_no_manufactured_instant() -> None:
    """Date-keyed surfaces have no exact instant, and none is invented."""
    row = _opportunity(
        surface=ForwardSurface.CROSS_ASSET,
        analysis_contract_version="cross-asset-analysis-v0.1",
        asset_family="METAL",
        instrument="XAUUSD",
        timeframe=None,
        data_shape="DAILY_REFERENCE",
        anchor_kind=AnchorKind.OBSERVED_DATE,
        anchor_value="2026-10-21",
        analysis_bar_open_time=None,
        analysis_bar_close_time=None,
        direction="BUY",
        disposition=OpportunityDisposition.SURFACE_NOT_TRACKABLE,
    )
    assert row.analysis_bar_open_time is None
    with pytest.raises(ValidationError):
        _opportunity(
            anchor_kind=AnchorKind.OBSERVED_DATE,
            anchor_value="2026-10-21",
            analysis_bar_open_time=_OPEN,
        )


def test_a_bar_open_anchor_requires_an_analysis_bar() -> None:
    with pytest.raises(ValidationError):
        _opportunity(analysis_bar_open_time=None)


def _event(**over):
    base = dict(
        id=uuid4(),
        forward_signal_id=_HEX,
        sequence=1,
        event_type=ForwardEventType.EVIDENCE_INGESTED,
        idempotency_key="e" * 64,
    )
    return ForwardOutcomeEvent(**{**base, **over})


def test_sequence_starts_at_one() -> None:
    assert _event().sequence == 1
    with pytest.raises(ValidationError):
        _event(sequence=0)


def test_only_a_successful_acquisition_may_carry_a_watermark() -> None:
    """A failure event must never advance coverage, or it could certify a gap."""
    ok = _event(
        event_type=ForwardEventType.ACQUISITION_COVERAGE,
        coverage_watermark=_CLOSE,
        provider="BINANCE",
    )
    assert ok.coverage_watermark == _CLOSE
    with pytest.raises(ValidationError):
        _event(
            event_type=ForwardEventType.EVIDENCE_UNAVAILABLE,
            coverage_watermark=_CLOSE,
        )


def test_the_frozen_event_vocabulary_is_complete() -> None:
    assert {m.value for m in ForwardEventType} == {
        "EVIDENCE_INGESTED",
        "EVIDENCE_EVALUATED",
        "EVIDENCE_CONFLICT",
        "TARGET_RESOLVED",
        "STOP_HIT",
        "GAP_RECORDED",
        "EVIDENCE_UNAVAILABLE",
        "SESSION_UNVERIFIED",
        "ACQUISITION_COVERAGE",
        "LATE_EVIDENCE_IGNORED",
        "EXPIRED",
        "STATE_CHANGED",
    }


def test_the_frozen_disposition_vocabulary_excludes_legacy_surfaces() -> None:
    """Legacy v1/v2 is outside A11 v0.1, so no disposition can describe it."""
    assert {m.value for m in OpportunityDisposition} == {
        "TRACKED_SIGNAL",
        "NO_TRADE",
        "ANALYSIS_UNAVAILABLE",
        "SURFACE_NOT_TRACKABLE",
        "PLAN_ALREADY_EXPIRED",
    }
