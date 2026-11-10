"""Deterministic, conservative check for clearly prohibited affirmative
predictive/profit claims.

This is deliberately narrow — a fixed set of literal phrase patterns, not a
general financial-advice classifier. Negative safety language that *denies*
a guarantee must never be rejected merely for containing a word like
"guarantee"/"jaminan"/"pasti". Most denials (e.g. "this is not a guarantee
of profit") already fail to match any pattern below, since each pattern
requires the specific affirmative phrase, not the bare word. The remaining
case — a denial whose wording happens to contain the affirmative phrase as
a literal substring (e.g. "this is not guaranteed profit" contains
"guaranteed profit") — is handled by a small, local negation check: a match
immediately preceded by a negation word ("not"/"never"/"no"/"bukan"/
"tidak") within a short character window is treated as a denial, not an
affirmative claim, and is not rejected. This is a narrow, deterministic
lookback, not general negation/NLP handling.
"""

from __future__ import annotations

import re

from .models import ProviderExplanationOutput

_PROHIBITED_PHRASES: tuple[str, ...] = (
    r"guaranteed\s+profit",
    r"guaranteed\s+buy",
    r"guaranteed\s+sell",
    r"certain\s+profit",
    r"pasti\s+profit",
    r"pasti\s+naik",
    r"pasti\s+turun",
    r"probability\s+of\s+profit",
    r"win\s+probability",
    r"validated\s+confidence",
    r"proven\s+trading\s+edge",
    r"knows?\s+(?:the\s+)?future\s+price",
)

_PROHIBITED_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(phrase, re.IGNORECASE) for phrase in _PROHIBITED_PHRASES
)

#: A negation word immediately before a matched affirmative phrase turns it
#: into a denial (e.g. "not guaranteed profit"), not an affirmative claim.
_NEGATION_PATTERN = re.compile(r"\b(?:not|never|no|bukan|tidak)\b", re.IGNORECASE)
#: How many characters immediately before a match are inspected for a
#: negation word — a short, local lookback, not whole-text scanning.
_NEGATION_LOOKBACK_CHARS = 24

#: Where the scope of a negation ends. Proximity is not scope: "No news;
#: the win rate is high" denies the news, not the win rate, and "No news
#: and the win rate is high" does the same across a conjunction. The
#: lookback therefore stops at the nearest preceding break, so a negation
#: counts only while nothing separates it from the match.
#:
#: Punctuation (a comma included) and the coordinating/contrastive
#: conjunctions that start a new assertion, English and Indonesian. "or"
#: is deliberately absent: it continues one assertion rather than
#: starting another, which is what keeps "not a confidence or
#: probability" a denial of both. A comma counts for the same reason the
#: rest do — the denial wording this exists for keeps its negation after
#: the comma ("a score, not a confidence"), so nothing safe reads across
#: one, and an ambiguous claim is rejected rather than excused.
_SCOPE_BREAK_PATTERN = re.compile(
    r"[.;:!?,\n]"
    r"|\b(?:and|but|although|though|however|whereas|while|yet"
    r"|dan|tetapi|tapi|namun|walaupun|meskipun|sedangkan)\b",
    re.IGNORECASE,
)


def find_affirmative_match(text: str, patterns: tuple[re.Pattern[str], ...]) -> str | None:
    """First pattern that matches `text` *affirmatively* — a match that a
    negation word immediately precedes is a denial and is skipped.

    Shared so that a surface with its own prohibited vocabulary gets the
    same denial handling rather than a second, subtly different copy of
    it. The lookback is the same short, local, deterministic one
    described in the module docstring.
    """
    for pattern in patterns:
        for match in pattern.finditer(text):
            window_start = max(0, match.start() - _NEGATION_LOOKBACK_CHARS)
            preceding = text[window_start : match.start()]
            breaks = list(_SCOPE_BREAK_PATTERN.finditer(preceding))
            if breaks:
                preceding = preceding[breaks[-1].end() :]
            if _NEGATION_PATTERN.search(preceding):
                continue
            return pattern.pattern
    return None


def find_unsupported_claim(text: str) -> str | None:
    return find_affirmative_match(text, _PROHIBITED_PATTERNS)


def validate_claims(output: ProviderExplanationOutput) -> str | None:
    for text in output.prose_fields():
        hit = find_unsupported_claim(text)
        if hit is not None:
            return hit
    return None
