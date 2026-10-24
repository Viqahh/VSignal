"""A11B final implementation-consistency regressions (P1-20..P1-24).

Pure model/identity level. The matching database-level proofs live in
`test_persistence.py`, because a CHECK can only be exercised against the
real Postgres the migration builds.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.forward_tracking import (
    CROSS_ASSET_TRACKED_TIMEFRAMES,
    CRYPTO_V3_TRACKED_TIMEFRAMES,
    TRACKED_SURFACE_MATRIX,
    AnchorKind,
    ForwardEventType,
    ForwardLifecycleState,
    ForwardSurface,
    ForwardTargetState,
    ForwardTrackingError,
    first_admissible_market_key,
    timeframe_seconds,
)
from app.forward_tracking.identity import surface_anchor_rule

from . import _factories as f

# -- P1-20: the bar duration is derived, never supplied --------------------


def test_the_duration_comes_from_the_canonical_timeframe() -> None:
    assert timeframe_seconds("M1") == 60
    assert timeframe_seconds("M5") == 300
    assert timeframe_seconds("M15") == 900
    assert timeframe_seconds("M30") == 1800
    assert timeframe_seconds("H1") == 3600
    assert timeframe_seconds("H4") == 14400
    assert timeframe_seconds("D1") == 86400


def test_an_unaccepted_timeframe_has_no_duration() -> None:
    with pytest.raises(ForwardTrackingError, match="not an accepted canonical"):
        timeframe_seconds("M7")


def test_no_caller_can_make_m5_use_six_hundred_seconds() -> None:
    """The exact P1-20 case.

    analysis close 10:10, sealed 10:11. Canonical M5 admits 10:15; a
    600-second reading would admit 10:20. There is no parameter through
    which the longer reading can be requested -- not on the derivation, not
    on the model, and not as a column.
    """
    close = datetime(2026, 10, 21, 10, 10, tzinfo=UTC)
    sealed = datetime(2026, 10, 21, 10, 11, tzinfo=UTC)
    key = first_admissible_market_key(
        sealed_at=sealed, analysis_bar_close_time=close, timeframe="M5"
    )
    assert key == datetime(2026, 10, 21, 10, 15, tzinfo=UTC)

    with pytest.raises(TypeError):
        first_admissible_market_key(  # type: ignore[call-arg]
            sealed_at=sealed,
            analysis_bar_close_time=close,
            timeframe_seconds=600,
        )

    from app.forward_tracking.models import ForwardSignal
    from app.forward_tracking.schema import forward_signals

    assert "timeframe_seconds" not in ForwardSignal.model_fields
    assert "timeframe_seconds" not in forward_signals.c

    # A signal built with the 600-second key is refused outright.
    with pytest.raises(ValidationError, match="derived causal key"):
        f.signal(
            analysis_bar_open_time=close - timedelta(minutes=5),
            analysis_bar_close_time=close,
            sealed_at=sealed,
            first_admissible_market_key=datetime(2026, 10, 21, 10, 20, tzinfo=UTC),
        )


def test_the_signal_derives_its_own_key_from_its_timeframe() -> None:
    """Changing the timeframe moves the key, with nothing else to set."""
    close = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
    sealed = close + timedelta(minutes=1)
    for tf, expected_minute in (("M5", 5), ("M15", 15), ("M30", 30)):
        record = f.signal(
            timeframe=tf,
            analysis_bar_open_time=close - timedelta(seconds=timeframe_seconds(tf)),
            analysis_bar_close_time=close,
            sealed_at=sealed,
        )
        assert record.first_admissible_market_key == close.replace(
            minute=expected_minute
        )


# -- P1-21: the frozen §1.4 tracked-surface matrix -------------------------


def test_cross_asset_d1_is_not_trackable() -> None:
    with pytest.raises(ValidationError, match="not trackable"):
        f.cross_signal(timeframe="D1")


def test_cross_asset_primary_intraday_is_accepted() -> None:
    for tf in CROSS_ASSET_TRACKED_TIMEFRAMES:
        record = f.cross_signal(
            timeframe=tf,
            analysis_bar_open_time=f.CLOSE - timedelta(seconds=timeframe_seconds(tf)),
        )
        assert record.target_geometry == "PRIMARY=105"
        assert record.surface is ForwardSurface.CROSS_ASSET


def test_cross_asset_cannot_carry_crypto_targets() -> None:
    with pytest.raises(ValidationError, match="must declare targets"):
        f.cross_signal(targets=f.TARGETS)


def test_crypto_targets_are_accepted_on_crypto() -> None:
    record = f.signal()
    assert record.target_geometry == "1=105;2=110;3=115"
    for tf in CRYPTO_V3_TRACKED_TIMEFRAMES:
        assert tf in TRACKED_SURFACE_MATRIX[ForwardSurface.CRYPTO_V3].timeframes


def test_crypto_cannot_carry_the_cross_asset_primary_level() -> None:
    with pytest.raises(ValidationError, match="must declare targets"):
        f.signal(targets=(("PRIMARY", Decimal("105")),))


@pytest.mark.parametrize(
    "over",
    [
        pytest.param(
            dict(analysis_contract_version="cross-asset-analysis-v0.1"),
            id="crypto-with-cross-contract",
        ),
        pytest.param(dict(asset_family="FOREX"), id="crypto-with-cross-family"),
    ],
)
def test_a_surface_cannot_borrow_the_other_surfaces_contract(over) -> None:
    with pytest.raises(ValidationError):
        f.signal(**over)


def test_cross_asset_cannot_claim_the_crypto_contract_or_family() -> None:
    with pytest.raises(ValidationError, match="must carry"):
        f.cross_signal(analysis_contract_version="decision-support-analysis-v0.3")
    # P1-38 now catches this one step earlier: BTCUSDT is not a canonical
    # cross-asset instrument at all, and EURUSD is not a CRYPTO one.
    with pytest.raises(ValidationError, match="not a CRYPTO|is not one of"):
        f.cross_signal(asset_family="CRYPTO", instrument="EURUSD")


# -- P1-22: the frozen surface-anchor matrix -------------------------------


@pytest.mark.parametrize(
    ("surface", "data_shape", "timeframe", "kind", "trackable"),
    [
        (ForwardSurface.CRYPTO_V3, "OHLC", "M5", AnchorKind.BAR_OPEN_UTC, True),
        (ForwardSurface.CRYPTO_V3, "OHLC", "D1", AnchorKind.BAR_OPEN_UTC, True),
        (ForwardSurface.CROSS_ASSET, "OHLC", "H4", AnchorKind.BAR_OPEN_UTC, True),
        (ForwardSurface.CROSS_ASSET, "OHLC", "D1", AnchorKind.SESSION_DATE, False),
        (
            ForwardSurface.CROSS_ASSET,
            "DAILY_REFERENCE",
            None,
            AnchorKind.OBSERVED_DATE,
            False,
        ),
    ],
)
def test_each_surface_cell_has_exactly_one_honest_anchor(
    surface, data_shape, timeframe, kind, trackable
) -> None:
    rule = surface_anchor_rule(
        surface=surface, data_shape=data_shape, timeframe=timeframe
    )
    assert rule == (kind, trackable)


def test_a_crypto_opportunity_cannot_be_keyed_by_a_date() -> None:
    import datetime as dt

    with pytest.raises(ValidationError, match="must be anchored by BAR_OPEN_UTC"):
        f.opportunity(anchor_kind=AnchorKind.OBSERVED_DATE, anchor=dt.date(2026, 10, 21))


def test_surface_not_trackable_is_refused_on_a_trackable_cell() -> None:
    from app.forward_tracking import OpportunityDisposition

    with pytest.raises(ValidationError, match="only for date-keyed"):
        f.opportunity(disposition=OpportunityDisposition.SURFACE_NOT_TRACKABLE)


def test_a_date_keyed_cell_cannot_be_a_tracked_signal() -> None:
    import datetime as dt

    from app.forward_tracking import OpportunityDisposition

    with pytest.raises(ValidationError):
        f.opportunity(
            surface=ForwardSurface.CROSS_ASSET,
            analysis_contract_version="cross-asset-analysis-v0.1",
            asset_family="FOREX",
            instrument="EURUSD",
            timeframe="D1",
            anchor_kind=AnchorKind.SESSION_DATE,
            anchor=dt.date(2026, 10, 21),
            disposition=OpportunityDisposition.TRACKED_SIGNAL,
            forward_signal_id="d" * 64,
            direction="BUY",
        )


# -- P1-23: no source-of-truth event may be semantically empty -------------


@pytest.mark.parametrize(
    ("event_type", "missing"),
    [
        (ForwardEventType.TARGET_RESOLVED, ["target_level", "target_state"]),
        (ForwardEventType.STATE_CHANGED, ["lifecycle_state"]),
        (ForwardEventType.GAP_RECORDED, ["evidence_market_key"]),
        (ForwardEventType.EVIDENCE_UNAVAILABLE, ["evidence_market_key"]),
        (ForwardEventType.SESSION_UNVERIFIED, ["evidence_market_key"]),
        (
            ForwardEventType.EVIDENCE_CONFLICT,
            ["evidence_market_key", "canonical_evidence_digest"],
        ),
    ],
)
def test_a_rebuild_carrying_event_requires_its_payload(event_type, missing) -> None:
    with pytest.raises(ValidationError, match="requires"):
        f.event("a" * 64, event_type=event_type, lifecycle_state=None)


@pytest.mark.parametrize(
    ("event_type", "payload"),
    [
        (
            ForwardEventType.TARGET_RESOLVED,
            dict(target_level="1", target_state=ForwardTargetState.TP_HIT),
        ),
        (
            ForwardEventType.STATE_CHANGED,
            dict(lifecycle_state=ForwardLifecycleState.RESOLVED),
        ),
        (ForwardEventType.GAP_RECORDED, dict(evidence_market_key=f.CLOSE)),
        (ForwardEventType.EVIDENCE_UNAVAILABLE, dict(evidence_market_key=f.CLOSE)),
        (ForwardEventType.SESSION_UNVERIFIED, dict(evidence_market_key=f.CLOSE)),
        (
            ForwardEventType.EVIDENCE_CONFLICT,
            dict(evidence_market_key=f.CLOSE, canonical_evidence_digest="b" * 64),
        ),
    ],
)
def test_a_complete_event_is_accepted(event_type, payload) -> None:
    over = {"lifecycle_state": None, **payload}
    record = f.event("a" * 64, event_type=event_type, **over)
    assert record.event_type is event_type


def test_target_resolved_cannot_claim_a_target_is_still_open() -> None:
    with pytest.raises(ValidationError, match="terminal target_state"):
        f.event(
            "a" * 64,
            event_type=ForwardEventType.TARGET_RESOLVED,
            lifecycle_state=None,
            target_level="1",
            target_state=ForwardTargetState.OPEN,
        )


@pytest.mark.parametrize(
    "state",
    [
        ForwardTargetState.TP_HIT,
        ForwardTargetState.SL_HIT,
        ForwardTargetState.EXPIRED,
        ForwardTargetState.AMBIGUOUS,
        ForwardTargetState.INSUFFICIENT_DATA,
    ],
)
def test_every_terminal_state_resolves_a_target(state) -> None:
    record = f.event(
        "a" * 64,
        event_type=ForwardEventType.TARGET_RESOLVED,
        lifecycle_state=None,
        target_level="1",
        target_state=state,
    )
    assert record.target_state is state


def test_waiting_is_still_not_a_persisted_state() -> None:
    """P1-23 must not have smuggled an ephemeral state into the vocabulary."""
    assert "WAITING" not in {s.value for s in ForwardLifecycleState}


# -- P1-24: a version stamp may not contradict its digest ------------------


def test_a_correct_signal_digest_with_the_wrong_stamp_is_refused() -> None:
    good = f.signal()
    with pytest.raises(ValidationError, match="forward_identity_version"):
        f.signal(forward_identity_version="forward-signal-v0.2")
    # The digest itself was never the problem.
    assert f.signal(idempotency_key=good.idempotency_key).forward_signal_id == (
        good.forward_signal_id
    )


def test_a_correct_opportunity_digest_with_the_wrong_stamp_is_refused() -> None:
    with pytest.raises(
        ValidationError, match="forward_opportunity_identity_version"
    ):
        f.opportunity(forward_opportunity_identity_version="forward-opportunity-v0.2")


def test_neither_identity_version_was_bumped() -> None:
    from app.forward_tracking import (
        FORWARD_OPPORTUNITY_IDENTITY_VERSION,
        FORWARD_SIGNAL_IDENTITY_VERSION,
    )

    assert FORWARD_SIGNAL_IDENTITY_VERSION == "forward-signal-v0.1"
    assert FORWARD_OPPORTUNITY_IDENTITY_VERSION == "forward-opportunity-v0.1"
    assert json.loads(f.signal().target_levels_json)[0][0] == "1"
