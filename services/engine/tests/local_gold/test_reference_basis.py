"""G3: the reference series' price basis is declared, or nothing is verified.

The broker states its basis in every capture. The reference provider states
nothing: Twelve Data's `/time_series` and forex documentation never say
whether forex or metals OHLC are bid, ask or mid. So the reference basis is an
owner-attested fact in the approved policy, or it is unknown -- and an unknown
basis is not a price disagreement, which is why it can never arrive as
MISMATCH and can never be silenced by widening `max_price_delta`.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.local_gold import (
    REFERENCE_BASIS_INCOMPATIBLE,
    REFERENCE_BASIS_UNDECLARED,
    ApprovedPolicy,
    compare,
)
from tests.local_gold.test_local_gold import NOW, build, evidence, policy


def agreeing():
    """Broker evidence whose OHLC equals the reference exactly."""
    analysis, reference = build()
    broker = evidence(
        open=reference.open, high=reference.high, low=reference.low, close=reference.close
    )
    return broker, analysis, reference


def test_a_matching_basis_verifies_and_reports_what_it_compared_against():
    broker, analysis, reference = agreeing()
    status, _, details = compare(broker, analysis, reference, policy(), NOW)
    assert status == "VERIFIED"
    assert details["broker"]["chart_price_basis"] == "BID"
    assert details["reference"]["price_basis"] == "BID"


@pytest.mark.parametrize("declared", ["ASK", "MID", "LAST"])
def test_a_reference_basis_unlike_the_brokers_never_verifies(declared: str):
    """Identical numbers are not enough: BID and MID are different quantities."""
    broker, analysis, reference = agreeing()
    status, reason, details = compare(
        broker, analysis, reference, policy(reference_price_basis=declared), NOW
    )
    assert status == "UNAVAILABLE"
    assert reason == REFERENCE_BASIS_INCOMPATIBLE
    assert details["reference"]["price_basis"] == declared
    # Not a tolerance failure, so no tolerance could absorb it.
    assert "reference_status" not in details


def test_a_missing_reference_basis_never_verifies():
    broker, analysis, reference = agreeing()
    undeclared = policy(reference_price_basis=None, reference_basis_proof_id=None)
    status, reason, details = compare(broker, analysis, reference, undeclared, NOW)
    assert status == "UNAVAILABLE"
    assert reason == REFERENCE_BASIS_UNDECLARED
    assert details["reference"]["price_basis"] == "UNSPECIFIED"


def test_widening_the_tolerance_cannot_turn_a_basis_problem_into_agreement():
    broker, analysis, reference = agreeing()
    for update in (
        {"reference_price_basis": "MID"},
        {"reference_price_basis": None, "reference_basis_proof_id": None},
    ):
        status, _, _ = compare(
            broker, analysis, reference,
            policy(max_price_delta=Decimal("1000"), **update), NOW,
        )
        assert status == "UNAVAILABLE"


def test_an_unsupported_basis_is_refused_at_the_policy_boundary():
    """A basis outside the approved set is rejected before it can be relied on."""
    with pytest.raises(ValidationError):
        policy(reference_price_basis="SETTLEMENT")


def test_a_basis_without_an_attestation_is_not_an_approved_policy():
    """And an attestation without a basis attests to nothing."""
    with pytest.raises(ValidationError):
        policy(reference_basis_proof_id=None)
    with pytest.raises(ValidationError):
        policy(reference_price_basis=None)


def test_the_field_pair_is_optional_only_together():
    """Omitting both is a well-formed policy -- it simply never verifies."""
    values = policy().model_dump()
    values.pop("reference_price_basis")
    values.pop("reference_basis_proof_id")
    assert ApprovedPolicy(**values).reference_price_basis is None
