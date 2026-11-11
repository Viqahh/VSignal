"""Deterministic unsupported-claim policy: affirmative predictive/profit
claims are rejected; negative safety wording is not."""

from __future__ import annotations

import pytest

from app.explanations.claims import find_unsupported_claim, validate_claims
from app.explanations.models import ProviderExplanationOutput

from .conftest import valid_output_payload


def _output(**overrides) -> ProviderExplanationOutput:
    payload = valid_output_payload(("technical.bias",))
    payload.update(overrides)
    return ProviderExplanationOutput.model_validate(payload)


def test_guaranteed_profit_claim_detected():
    assert find_unsupported_claim("This setup is a guaranteed profit.") is not None


def test_pasti_naik_claim_detected():
    assert find_unsupported_claim("Harga pasti naik besok.") is not None


def test_win_probability_claim_detected():
    assert find_unsupported_claim("The win probability here is high.") is not None


def test_knows_future_price_claim_detected():
    assert find_unsupported_claim("The AI knows the future price of this asset.") is not None


def test_negative_safety_wording_not_rejected():
    assert find_unsupported_claim("This is not a guarantee of profit.") is None
    assert find_unsupported_claim("Ini bukan jaminan hasil atau probabilitas keuntungan.") is None
    assert find_unsupported_claim("There is no certainty about future outcomes here.") is None


def test_validate_claims_over_full_output_available():
    output = _output()
    assert validate_claims(output) is None


def test_validate_claims_over_full_output_rejects_hit_in_any_section():
    output = _output(risk_invalidation="A guaranteed profit is expected if the stop holds.")
    assert validate_claims(output) is not None


# --------------------------------------------------------------------------- #
# Finding 9 — negation-aware: a denial whose wording contains the affirmative
# phrase as a literal substring must not be rejected.
# --------------------------------------------------------------------------- #


def test_bare_affirmative_guarantee_still_rejected():
    assert find_unsupported_claim("This setup offers guaranteed profit.") is not None


def test_not_guaranteed_profit_denial_not_rejected():
    assert find_unsupported_claim("This is not guaranteed profit.") is None


def test_not_a_guarantee_of_profit_denial_not_rejected():
    assert find_unsupported_claim("This is not a guarantee of profit.") is None


def test_bare_pasti_profit_still_rejected():
    assert find_unsupported_claim("Sinyal ini pasti profit besok.") is not None


def test_indonesian_negative_denial_not_rejected():
    assert find_unsupported_claim("Ini bukan jaminan hasil atau probabilitas keuntungan.") is None


def test_negation_does_not_suppress_an_unrelated_later_affirmative_claim():
    """A negation near one occurrence must not blanket-suppress a genuinely
    separate affirmative claim elsewhere in the same text."""
    text = (
        "This is not guaranteed profit in general. "
        "However, our other product offers guaranteed profit with zero risk."
    )
    assert find_unsupported_claim(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "Not financial advice; guaranteed profit awaits.",
        "This is no disclaimer, guaranteed profit follows.",
        "Bukan nasihat keuangan; pasti profit.",
    ],
)
def test_a_denial_in_a_previous_clause_does_not_excuse_a_prohibited_phrase(text: str) -> None:
    """The negation lookback is scoped to the clause the match sits in:
    a denial of something else never licenses an affirmative claim."""
    assert find_unsupported_claim(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "This is not a guarantee of profit.",
        "This is not guaranteed profit.",
        "Ini bukan pasti profit.",
        "There is never a guaranteed buy here.",
    ],
)
def test_denials_in_the_same_clause_are_still_accepted(text: str) -> None:
    assert find_unsupported_claim(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "Not financial advice and guaranteed profit awaits.",
        "This is no disclaimer but guaranteed profit follows.",
        "Bukan nasihat keuangan dan pasti profit.",
    ],
)
def test_a_denial_does_not_leak_across_a_conjunction_on_the_shared_path(text: str) -> None:
    assert find_unsupported_claim(text) is not None


def test_or_does_not_break_a_denial() -> None:
    """`or` continues one assertion rather than starting another, which
    is what keeps a denial covering every alternative it lists."""
    assert find_unsupported_claim("This is not a guaranteed buy or guaranteed sell.") is None


@pytest.mark.parametrize(
    "text",
    [
        "No disclaimer plus guaranteed profit awaits.",
        "No disclaimer because guaranteed profit awaits.",
        "Tidak ada penafian sehingga pasti profit.",
    ],
)
def test_a_denial_reaches_only_the_claim_it_denies_on_the_shared_path(text: str) -> None:
    assert find_unsupported_claim(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "The facts do not establish a win probability.",
        "This is not a validated confidence.",
    ],
)
def test_recognised_denial_constructions_are_accepted_on_the_shared_path(text: str) -> None:
    assert find_unsupported_claim(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "No guaranteed buy or guaranteed profit awaits.",
        "No win probability or probability of profit is high.",
        "Bukan pasti naik atau pasti profit menanti.",
    ],
)
def test_an_or_chain_does_not_excuse_an_asserted_claim(text: str) -> None:
    """Reaching the negation through an `or` is not enough: a denied list
    ends where its last item ends, so a chained term that is then
    asserted is an affirmative claim."""
    assert find_unsupported_claim(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        "This is not a guaranteed buy or guaranteed sell.",
        "Ini bukan pasti naik atau pasti turun.",
    ],
)
def test_an_or_chain_that_closes_its_clause_is_still_a_denial(text: str) -> None:
    assert find_unsupported_claim(text) is None


@pytest.mark.parametrize(
    "text",
    [
        "No guaranteed buy or guaranteed profit: assured.",
        "No guaranteed buy or guaranteed profit; assured.",
    ],
)
def test_a_chained_denial_ends_only_at_a_sentence_terminator(text: str) -> None:
    """A colon or a semicolon introduces the assertion rather than
    closing the list, so neither ends a chained denial."""
    assert find_unsupported_claim(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        # Both recorded verbatim from Phase 3 live output, where they were
        # rejected although each is a denial.
        "The supplied facts do not establish profitability or historical performance.",
        "The deterministic score is 5, and signal strength is 62 as a score;"
        " neither is a probability or prediction.",
    ],
)
def test_denials_recorded_from_live_output_are_accepted(text: str) -> None:
    assert find_unsupported_claim(text) is None


def test_a_chain_bridges_one_free_word_not_two() -> None:
    """A real denied list opens with an ordinary noun, so one unlisted
    word may bridge an `or`. Two is not a list, it is a sentence."""
    assert find_unsupported_claim("No disclaimer or guaranteed profit.") is None
    assert find_unsupported_claim("No news or XYZ blah guaranteed profit.") is not None
