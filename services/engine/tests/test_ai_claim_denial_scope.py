"""The bare-noun widenings must not reach the shared affirmative-phrase
surfaces.

`app.cross_asset.explanation` matches bare topic nouns ("news",
"confidence", "win rate") and opts into two widenings of the shared
denial policy: extra backward bridge verbs, and a denial expressed after
the match. `app.explanations.claims` and `app.chart_review.claims` match
multiword affirmative phrases ("guaranteed profit"), where neither
widening is sound - a denial verb in front of such a phrase does not
deny it any more than its own predicate does.

These are the regressions for that boundary. They assert on the two
shared surfaces' own public helpers, not on the internals, so the proof
is about the accepted behaviour rather than the implementation that
produces it.
"""

from __future__ import annotations

import re

import pytest

from app.ai_claim_denials import (
    _BARE_NOUN_BRIDGE_WORDS,
    _BARE_NOUN_EXTRA_BRIDGE_WORDS,
    _DENIAL_BRIDGE_WORDS,
    find_affirmative_match,
)
from app.chart_review.claims import find_unsupported_claim as find_chart_review_claim
from app.explanations.claims import find_unsupported_claim as find_explanation_claim

#: Bare topic nouns, as `app.cross_asset.explanation` declares them.
_BARE_NOUN_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:news|confidence|win\s*rate|probability)\b", re.IGNORECASE),
)

_SHARED_VALIDATORS = (
    pytest.param(find_explanation_claim, id="explanations"),
    pytest.param(find_chart_review_claim, id="chart_review"),
)


@pytest.mark.parametrize("validator", _SHARED_VALIDATORS)
@pytest.mark.parametrize(
    "text",
    [
        # An extra bridge verb must not carry a negation to a multiword
        # guarantee on a shared surface. This policy reads shapes, and
        # cannot tell "does not include guaranteed profit" from a
        # sentence that goes on to assert one, so main rejects these and
        # they must keep being rejected.
        "This explanation does not include guaranteed profit.",
        "The score does not represent a win probability.",
        "This analysis does not reflect validated confidence.",
        "The engine does not track guaranteed profit.",
        "This does not contain a win probability.",
        "The reading does not consider guaranteed buy signals.",
        "The model does not evaluate probability of profit.",
        "This does not estimate a win probability.",
        "The output does not report guaranteed sell signals.",
        "This does not express validated confidence.",
    ],
)
def test_an_extra_bridge_verb_never_denies_a_shared_phrase(validator, text: str) -> None:
    """The bare-noun bridge verbs are out of scope for every
    affirmative-phrase caller, so the claim stays affirmative."""
    assert validator(text) is not None


@pytest.mark.parametrize("validator", _SHARED_VALIDATORS)
@pytest.mark.parametrize(
    "text",
    [
        # A subject-position absence denial is also out of scope: the
        # phrase asserts the guarantee whatever its predicate says.
        "Guaranteed profit is not provided here.",
        "Win probability is not tracked by this system.",
        "Validated confidence is not available.",
        "Guaranteed profit is not calculated.",
    ],
)
def test_a_subject_position_denial_never_denies_a_shared_phrase(validator, text: str) -> None:
    assert validator(text) is not None


@pytest.mark.parametrize("validator", _SHARED_VALIDATORS)
@pytest.mark.parametrize(
    "text",
    [
        # The backward policy the shared surfaces were accepted with,
        # unchanged: a negation reaching the phrase through the shared
        # bridge words only.
        "This is not guaranteed profit.",
        "This does not imply guaranteed profit.",
        "This is not a measure of win probability.",
        "These rules do not establish guaranteed profit.",
        "Ini bukan pasti profit.",
        "This does not prove a win probability.",
        "No guaranteed profit is implied.",
        "This is not a validated confidence.",
    ],
)
def test_shared_denials_are_still_accepted(validator, text: str) -> None:
    """The correction removes nothing: every denial shape the shared
    surfaces already recognised still passes."""
    assert validator(text) is None


@pytest.mark.parametrize(
    "text",
    [
        # Still affirmative on the shared surfaces, for the reasons main
        # already recorded: proximity is not scope.
        "No news plus guaranteed profit is likely.",
        "This is not a signal because guaranteed profit follows.",
        "No news; win probability is high.",
        "Guaranteed profit is likely.",
    ],
)
@pytest.mark.parametrize("validator", _SHARED_VALIDATORS)
def test_shared_affirmative_claims_are_still_rejected(validator, text: str) -> None:
    assert validator(text) is not None


@pytest.mark.parametrize(
    "text",
    [
        # Backward, through an extra bridge verb.
        "This explanation does not include news analysis.",
        "Signal strength does not represent a probability.",
        "The score does not reflect historical performance.",
        # Subject position, factual absence.
        "Win rate is not tracked by this system.",
        "Confidence is not available.",
    ],
)
def test_the_bare_noun_path_still_accepts_its_disclaimers(text: str) -> None:
    """The accepted Cross-Asset behaviour is intact: the same text the
    shared surfaces reject is a recognised denial when the patterns are
    declared as bare nouns."""
    assert find_affirmative_match(text, _BARE_NOUN_PATTERNS, bare_noun_patterns=True) is None


@pytest.mark.parametrize(
    "text",
    [
        "Win rate is not low.",
        "Confidence is not weak.",
        "Win rate is not tracked but is high.",
        "Win rate is not something we publish.",
        "No news; the win rate is high.",
    ],
)
def test_the_bare_noun_path_keeps_its_adversarial_safeguards(text: str) -> None:
    """A negated value, a contrast, an unlisted predicate and a crossed
    clause boundary all still fail closed."""
    assert find_affirmative_match(text, _BARE_NOUN_PATTERNS, bare_noun_patterns=True) is not None


def test_the_default_is_the_shared_backward_policy() -> None:
    """The widenings are opt-in: the same bare-noun patterns, matched
    without the flag, behave as the shared policy does."""
    assert (
        find_affirmative_match(
            "This explanation does not include news analysis.", _BARE_NOUN_PATTERNS
        )
        is not None
    )
    assert (
        find_affirmative_match("Win rate is not tracked by this system.", _BARE_NOUN_PATTERNS)
        is not None
    )


def test_the_extra_bridge_verbs_are_scoped_to_the_bare_noun_set() -> None:
    """The structural half of the guarantee: a verb added for the
    bare-noun path must never land in the shared set, and the bare-noun
    set must only ever add to it."""
    assert _BARE_NOUN_EXTRA_BRIDGE_WORDS
    assert not (_BARE_NOUN_EXTRA_BRIDGE_WORDS & _DENIAL_BRIDGE_WORDS)
    assert _DENIAL_BRIDGE_WORDS < _BARE_NOUN_BRIDGE_WORDS
    assert _BARE_NOUN_BRIDGE_WORDS == _DENIAL_BRIDGE_WORDS | _BARE_NOUN_EXTRA_BRIDGE_WORDS
