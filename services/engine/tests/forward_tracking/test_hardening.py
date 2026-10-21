"""Regressions for the A11B external-review findings P1-13..P1-19.

Each test names the defect it guards, so a later refactor that reintroduces
one fails with the reason attached rather than an opaque assertion.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext

import pytest
from pydantic import ValidationError

from app.forward_tracking import (
    AnchorKind,
    ForwardEventType,
    ForwardSurface,
    ForwardTargetState,
    ForwardTrackingError,
    canonical_decimal,
    canonical_target_levels,
    forward_signal_id,
    target_geometry,
)

from . import _factories as f

# -- P1-13: exact decimals, context-independent ---------------------------

_HIGH = "1.123456789012345678901234567890123"  # 34 significant digits


def test_high_precision_decimal_keeps_every_digit() -> None:
    """`normalize()` rounded this to 28 digits under the default context."""
    assert canonical_decimal(Decimal(_HIGH)) == _HIGH


@pytest.mark.parametrize("precision", [9, 28, 50])
def test_canonicalisation_is_independent_of_the_decimal_context(precision) -> None:
    """A caller's context must not change a stored identity."""
    with localcontext() as ctx:
        ctx.prec = precision
        assert canonical_decimal(Decimal(_HIGH)) == _HIGH


def test_high_precision_prices_give_a_stable_identity() -> None:
    a = f.signal(entry=Decimal(_HIGH))
    with localcontext() as ctx:
        ctx.prec = 9
        b = f.signal(entry=Decimal(_HIGH))
    assert a.forward_signal_id == b.forward_signal_id


def test_a_fifty_digit_integer_is_preserved() -> None:
    big = "1" + "0" * 49
    assert canonical_decimal(Decimal(big)) == big


def test_no_context_sensitive_operation_is_used() -> None:
    import inspect

    from app.forward_tracking import identity

    body = inspect.getsource(identity.canonical_decimal)
    for banned in (".normalize(", ".quantize(", "+value", "value.__pos__"):
        assert banned not in body, banned


# -- P1-14: the stored causal key must be the derived one -----------------


def test_a_key_before_the_seal_is_rejected() -> None:
    """analysis close 10:00, sealed 10:06, key 10:05 -- the P1-9 counterexample."""
    with pytest.raises(ValidationError) as excinfo:
        f.signal(
            sealed_at=datetime(2026, 10, 21, 10, 6, tzinfo=UTC),
            first_admissible_market_key=datetime(2026, 10, 21, 10, 5, tzinfo=UTC),
        )
    assert "derived causal key" in str(excinfo.value)


def test_the_correctly_derived_key_is_accepted() -> None:
    """Same inputs, M5: the first admissible open is 10:10."""
    row = f.signal(sealed_at=datetime(2026, 10, 21, 10, 6, tzinfo=UTC))
    assert row.first_admissible_market_key == datetime(
        2026, 10, 21, 10, 10, tzinfo=UTC
    )


def test_an_arbitrary_later_key_is_also_rejected() -> None:
    """Only the exact derivation is accepted, not merely something later."""
    with pytest.raises(ValidationError):
        f.signal(first_admissible_market_key=datetime(2027, 1, 1, tzinfo=UTC))


# -- P1-15: identity is recomputed, never trusted -------------------------


def test_a_wrong_but_well_shaped_signal_id_is_rejected() -> None:
    with pytest.raises(ValidationError) as excinfo:
        f.signal(forward_signal_id="a" * 64)
    assert "does not match this plan" in str(excinfo.value)


def test_a_wrong_tracking_slot_key_is_rejected() -> None:
    with pytest.raises(ValidationError) as excinfo:
        f.signal(tracking_slot_key="b" * 64)
    assert "decision slot" in str(excinfo.value)


def test_geometry_inconsistent_with_the_level_list_is_rejected() -> None:
    with pytest.raises(ValidationError) as excinfo:
        f.signal(target_geometry="1=1;2=2;3=3")
    assert "canonical rendering" in str(excinfo.value)


def test_a_wrong_opportunity_id_is_rejected() -> None:
    with pytest.raises(ValidationError) as excinfo:
        f.opportunity(forward_opportunity_id="d" * 64)
    assert "does not match this opportunity" in str(excinfo.value)


def test_an_anchor_value_inconsistent_with_the_bar_open_is_rejected() -> None:
    with pytest.raises(ValidationError):
        f.opportunity(anchor_value="2026-01-01T00:00:00+00:00")


def test_a_date_anchor_must_have_both_bar_times_null() -> None:
    """Neither timestamp may be fabricated as midnight."""
    import datetime as dt

    ok = f.opportunity(
        surface=ForwardSurface.CROSS_ASSET,
        analysis_contract_version="cross-asset-analysis-v0.1",
        asset_family="FOREX",
        instrument="EURUSD",
        anchor_kind=AnchorKind.OBSERVED_DATE,
        anchor=dt.date(2026, 10, 21),
        timeframe=None,
        data_shape="DAILY_REFERENCE",
    )
    assert ok.analysis_bar_open_time is None
    assert ok.analysis_bar_close_time is None
    with pytest.raises(ValidationError):
        f.opportunity(
            surface=ForwardSurface.CROSS_ASSET,
            analysis_contract_version="cross-asset-analysis-v0.1",
            asset_family="FOREX",
            instrument="EURUSD",
            anchor_kind=AnchorKind.OBSERVED_DATE,
            anchor=dt.date(2026, 10, 21),
            timeframe=None,
            data_shape="DAILY_REFERENCE",
            analysis_bar_close_time=f.CLOSE,
        )


# -- P1-17: TargetState vocabulary ----------------------------------------


def test_the_six_accepted_target_states_are_the_vocabulary() -> None:
    assert [m.value for m in ForwardTargetState] == [
        "OPEN",
        "TP_HIT",
        "SL_HIT",
        "EXPIRED",
        "AMBIGUOUS",
        "INSUFFICIENT_DATA",
    ]


def test_forward_target_state_matches_the_accepted_historical_vocabulary() -> None:
    """Test-only parity: production forward code must not import A10."""
    from app.historical_evaluation.domain import TargetState

    assert [m.value for m in ForwardTargetState] == [m.value for m in TargetState]


@pytest.mark.parametrize("state", list(ForwardTargetState))
def test_every_accepted_state_is_storable_on_an_event(state) -> None:
    row = f.event("0" * 64, target_state=state)
    assert row.target_state is state


@pytest.mark.parametrize("bad", ["WIN", "LOSS", "CANCELLED", "tp_hit"])
def test_an_unknown_target_state_is_refused(bad) -> None:
    with pytest.raises(ValidationError):
        f.event("0" * 64, target_state=bad)


# -- P1-18: the frozen payload is mandatory -------------------------------


def test_evidence_ingested_requires_the_frozen_payload() -> None:
    with pytest.raises(ValidationError) as excinfo:
        f.event("0" * 64, event_type=ForwardEventType.EVIDENCE_INGESTED)
    assert "frozen evidence payload" in str(excinfo.value)


@pytest.mark.parametrize(
    "field",
    [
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
    ],
)
def test_each_frozen_payload_field_is_individually_required(field) -> None:
    with pytest.raises(ValidationError):
        f.ingested("0" * 64, **{field: None})


def test_acquisition_coverage_requires_durable_coverage_evidence() -> None:
    with pytest.raises(ValidationError) as excinfo:
        f.event("0" * 64, event_type=ForwardEventType.ACQUISITION_COVERAGE)
    assert "durable coverage evidence" in str(excinfo.value)


@pytest.mark.parametrize(
    "field",
    [
        "requested_timeframe",
        "requested_window_start",
        "requested_window_end",
        "coverage_watermark",
        "provider",
        "provider_as_of",
        "data_semantics",
    ],
)
def test_each_coverage_field_is_individually_required(field) -> None:
    with pytest.raises(ValidationError):
        f.coverage("0" * 64, **{field: None})


def test_the_acquisition_request_id_stays_optional() -> None:
    """A11A says "when available", so it must not be mandatory."""
    assert f.coverage("0" * 64, acquisition_request_id=None).acquisition_request_id is None


def test_a_reversed_request_window_is_rejected() -> None:
    with pytest.raises(ValidationError):
        f.coverage(
            "0" * 64,
            requested_window_start=f.CLOSE + timedelta(hours=2),
            requested_window_end=f.CLOSE,
        )


def test_evidence_evaluated_references_a_market_key_without_repeating_ohlc() -> None:
    """Smallest contract sufficient for rebuild: a reference, not a copy."""
    row = f.event(
        "0" * 64,
        event_type=ForwardEventType.EVIDENCE_EVALUATED,
        evidence_market_key=f.CLOSE,
    )
    assert row.evidence_open is None
    with pytest.raises(ValidationError):
        f.event("0" * 64, event_type=ForwardEventType.EVIDENCE_EVALUATED)


# -- P1-19A: canonical target order ---------------------------------------


def test_target_input_order_does_not_affect_identity() -> None:
    forward = (("1", Decimal("105")), ("2", Decimal("110")), ("3", Decimal("115")))
    shuffled = (("2", Decimal("110")), ("3", Decimal("115")), ("1", Decimal("105")))
    assert target_geometry(shuffled) == target_geometry(forward) == "1=105;2=110;3=115"
    plan = dict(
        asset_family="CRYPTO",
        instrument="BTCUSDT",
        timeframe="M5",
        trading_style="DAY_TRADE",
        requested_strategy_family="AUTO",
        selected_strategy_family="TREND_FOLLOWING",
        direction="BUY",
        analysis_bar_open_time=f.OPEN,
        analysis_bar_close_time=f.CLOSE,
        entry=Decimal("100"),
        stop=Decimal("95"),
        target_policy_version="risk-v0.3",
        analysis_contract_version="decision-support-analysis-v0.3",
        feature_version="features-v0.2",
        strategy_version="trend-following-v0.1",
        router_version="auto-router-v0.1",
        risk_version="risk-v0.3",
    )
    assert forward_signal_id(**plan, targets=shuffled) == forward_signal_id(
        **plan, targets=forward
    )


def test_the_cross_asset_single_level_is_accepted() -> None:
    assert target_geometry((("PRIMARY", Decimal("1.2345")),)) == "PRIMARY=1.2345"


@pytest.mark.parametrize(
    "levels",
    [
        (("1", Decimal("1")), ("2", Decimal("2"))),          # partial crypto set
        (("1", Decimal("1")), ("PRIMARY", Decimal("2"))),    # mixed families
        (("TP1", Decimal("1")),),                            # unknown label
        (("1", Decimal("1")), ("1", Decimal("2"))),          # duplicate
    ],
)
def test_a_non_accepted_level_set_is_refused(levels) -> None:
    with pytest.raises(ForwardTrackingError):
        canonical_target_levels(levels)


def test_canonicalisation_preserves_the_prices_it_reorders() -> None:
    out = canonical_target_levels(
        (("3", Decimal("115")), ("1", Decimal("105")), ("2", Decimal("110")))
    )
    assert out == (("1", Decimal("105")), ("2", Decimal("110")), ("3", Decimal("115")))
