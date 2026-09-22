"""A10B1 domain contract: frozen identities, evidence class, result model."""

from __future__ import annotations

import dataclasses
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.historical_evaluation import (
    HISTORICAL_DATASET_VERSION,
    HISTORICAL_EVALUATION_VERSION,
    HISTORICAL_OUTCOME_POLICY_VERSION,
    EvidenceClass,
    HistoricalResolution,
    HistoricalTargetOutcome,
    TargetState,
)
from app.historical_evaluation.outcomes import (
    LOWER_TIMEFRAME_PREFERENCE,
    SUPPORTED_BASE_TIMEFRAMES,
)
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2


def test_exact_version_identities():
    assert HISTORICAL_EVALUATION_VERSION == "historical-evaluation-v0.2"
    assert HISTORICAL_DATASET_VERSION == "historical-dataset-v0.1"
    assert HISTORICAL_OUTCOME_POLICY_VERSION == "historical-outcome-policy-v0.2"


def test_evidence_class_is_historical_simulated_only():
    assert EvidenceClass.HISTORICAL_SIMULATED == "HISTORICAL_SIMULATED"
    # FORWARD_OBSERVED is A11's; A10 cannot label its output as such.
    assert [member.value for member in EvidenceClass] == ["HISTORICAL_SIMULATED"]
    assert not hasattr(EvidenceClass, "FORWARD_OBSERVED")


def test_target_states_match_the_accepted_vocabulary():
    assert {member.value for member in TargetState} == {
        "OPEN",
        "TP_HIT",
        "SL_HIT",
        "EXPIRED",
        "AMBIGUOUS",
        "INSUFFICIENT_DATA",
    }


def test_supported_base_timeframes_are_the_accepted_seven():
    assert SUPPORTED_BASE_TIMEFRAMES == ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    assert set(SUPPORTED_BASE_TIMEFRAMES) == set(TIMEFRAME_SECONDS_V2)


def test_lower_timeframe_policy_is_finest_first_and_immutable():
    assert LOWER_TIMEFRAME_PREFERENCE == {
        "D1": ("M1", "M5", "M15", "M30", "H1", "H4"),
        "H4": ("M1", "M5", "M15", "M30", "H1"),
        "H1": ("M1", "M5", "M15", "M30"),
        "M30": ("M1", "M5", "M15"),
        "M15": ("M1", "M5"),
        "M5": ("M1",),
        "M1": (),
    }
    # Finest-first is load-bearing: the first fully covering candidate decides.
    for base, candidates in LOWER_TIMEFRAME_PREFERENCE.items():
        seconds = [TIMEFRAME_SECONDS_V2[tf] for tf in candidates]
        assert seconds == sorted(seconds), base
        assert all(s < TIMEFRAME_SECONDS_V2[base] for s in seconds), base


def test_lower_timeframe_policy_rejects_mutation():
    with pytest.raises(TypeError):
        LOWER_TIMEFRAME_PREFERENCE["H1"] = ()  # type: ignore[index]


def test_outcome_model_is_frozen_and_decimal_only():
    outcome = HistoricalTargetOutcome(
        TargetState.TP_HIT,
        Decimal("100"),
        datetime(2024, 1, 1, tzinfo=UTC),
        HistoricalResolution.TARGET_INTRABAR,
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        outcome.state = TargetState.SL_HIT  # type: ignore[misc]

    with pytest.raises(TypeError):
        HistoricalTargetOutcome(
            TargetState.TP_HIT,
            100.0,  # type: ignore[arg-type]
            datetime(2024, 1, 1, tzinfo=UTC),
            HistoricalResolution.TARGET_INTRABAR,
        )


# --------------------------------------------------------------------------- #
# D134 P1-1 / P1-2 -- domain invariants
# --------------------------------------------------------------------------- #


def test_ambiguous_must_not_assert_an_exit_reference():
    """AMBIGUOUS means ordering is unknown, so no authoritative exit
    barrier exists; asserting one would fabricate an execution price."""
    with pytest.raises(ValueError, match="AMBIGUOUS must not assert an exit_reference"):
        HistoricalTargetOutcome(
            TargetState.AMBIGUOUS,
            Decimal("90"),
            datetime(2024, 1, 1, tzinfo=UTC),
            HistoricalResolution.AMBIGUOUS_UNRESOLVED,
        )


def test_ambiguous_with_none_exit_reference_is_valid():
    outcome = HistoricalTargetOutcome(
        TargetState.AMBIGUOUS,
        None,
        datetime(2024, 1, 1, tzinfo=UTC),
        HistoricalResolution.AMBIGUOUS_UNRESOLVED,
    )
    assert outcome.exit_reference is None


def test_outcome_rejects_naive_occurred_at():
    from app.historical_evaluation.errors import NonUtcTimestampError

    with pytest.raises(NonUtcTimestampError):
        HistoricalTargetOutcome(
            TargetState.TP_HIT,
            Decimal("110"),
            datetime(2024, 1, 1),  # naive
            HistoricalResolution.TARGET_INTRABAR,
        )


def test_outcome_rejects_non_utc_occurred_at():
    from datetime import timedelta, timezone

    from app.historical_evaluation.errors import NonUtcTimestampError

    with pytest.raises(NonUtcTimestampError):
        HistoricalTargetOutcome(
            TargetState.TP_HIT,
            Decimal("110"),
            datetime(2024, 1, 1, tzinfo=timezone(timedelta(hours=7))),
            HistoricalResolution.TARGET_INTRABAR,
        )


def test_outcome_accepts_utc_occurred_at():
    outcome = HistoricalTargetOutcome(
        TargetState.TP_HIT,
        Decimal("110"),
        datetime(2024, 1, 1, tzinfo=UTC),
        HistoricalResolution.TARGET_INTRABAR,
    )
    assert outcome.occurred_at.utcoffset().total_seconds() == 0


def test_outcome_allows_none_occurred_at():
    outcome = HistoricalTargetOutcome(
        TargetState.INSUFFICIENT_DATA, None, None, HistoricalResolution.INSUFFICIENT_DATA
    )
    assert outcome.occurred_at is None
