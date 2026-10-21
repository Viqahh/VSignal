"""A11B model validation: the trust boundary before anything is stored.

Records are built by the shared factories so every test perturbs exactly
one field. Hand-written dictionaries are deliberately avoided -- after the
P1-15 hardening they can no longer satisfy validation anyway, which is the
point: the models recompute identity rather than trusting a caller.
"""

from __future__ import annotations

import datetime as dt

import pytest
from pydantic import ValidationError

from app.forward_tracking import (
    AnchorKind,
    ForwardEventType,
    ForwardSurface,
    ForwardTrackingError,
    OpportunityDisposition,
)

from . import _factories as f


def test_a_valid_signal_is_accepted() -> None:
    row = f.signal()
    assert row.evidence_class.value == "FORWARD_OBSERVED"
    assert row.surface is ForwardSurface.CRYPTO_V3


def test_a_signal_must_be_directional() -> None:
    """Refused by identity computation and by the model, in that order."""
    with pytest.raises((ValidationError, ForwardTrackingError)):
        f.signal(direction="NO_TRADE")


def test_only_ohlc_is_trackable() -> None:
    with pytest.raises(ValidationError):
        f.signal(data_shape="DAILY_REFERENCE")


def test_an_already_expired_plan_cannot_be_a_tracked_signal() -> None:
    """That case is `PLAN_ALREADY_EXPIRED`, recorded as an opportunity."""
    with pytest.raises(ValidationError):
        f.signal(expires_at=f.SEAL)


def test_naive_timestamps_are_refused() -> None:
    with pytest.raises(ValidationError):
        f.signal(entry_as_of=f.SEAL.replace(tzinfo=None))


def test_a_no_trade_opportunity_is_recorded_without_a_signal() -> None:
    row = f.opportunity()
    assert row.disposition is OpportunityDisposition.NO_TRADE
    assert row.forward_signal_id is None


def test_a_tracked_disposition_must_name_its_signal() -> None:
    with pytest.raises(ValidationError):
        f.opportunity(disposition=OpportunityDisposition.TRACKED_SIGNAL, direction="BUY")
    ok = f.opportunity(
        disposition=OpportunityDisposition.TRACKED_SIGNAL,
        direction="BUY",
        forward_signal_id=f.signal().forward_signal_id,
    )
    assert ok.forward_signal_id is not None


def test_an_untracked_disposition_must_not_name_a_signal() -> None:
    with pytest.raises(ValidationError):
        f.opportunity(forward_signal_id=f.signal().forward_signal_id)


def test_a_date_anchored_opportunity_carries_no_manufactured_instant() -> None:
    row = f.opportunity(
        surface=ForwardSurface.CROSS_ASSET,
        analysis_contract_version="cross-asset-analysis-v0.1",
        asset_family="METAL",
        instrument="XAUUSD",
        timeframe=None,
        data_shape="DAILY_REFERENCE",
        anchor_kind=AnchorKind.OBSERVED_DATE,
        anchor=dt.date(2026, 10, 21),
        direction="BUY",
        disposition=OpportunityDisposition.SURFACE_NOT_TRACKABLE,
    )
    assert row.analysis_bar_open_time is None
    assert row.anchor_value == "2026-10-21"


def test_a_bar_open_anchor_requires_an_analysis_bar() -> None:
    with pytest.raises(ValidationError):
        f.opportunity(analysis_bar_open_time=None)


def test_sequence_starts_at_one() -> None:
    assert f.event("0" * 64).sequence == 1
    with pytest.raises(ValidationError):
        f.event("0" * 64, sequence=0)


def test_only_a_successful_acquisition_may_carry_a_watermark() -> None:
    """A failure event must never advance coverage, or it could certify a gap."""
    assert f.coverage("0" * 64).coverage_watermark is not None
    with pytest.raises(ValidationError):
        f.event(
            "0" * 64,
            event_type=ForwardEventType.EVIDENCE_UNAVAILABLE,
            coverage_watermark=f.CLOSE,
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
