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
"guaranteed profit") — is handled by an explicit denial policy rather than
by proximity: the negation must reach the match through nothing but a
closed set of bridge words (see `_DENIAL_BRIDGE_WORDS`). Anything else
between them — a conjunction, a verb outside the set, punctuation, a
second clause — leaves the claim affirmative and it is rejected. Proximity
is not scope, and an unrecognised construction fails closed.
"""

from __future__ import annotations

import re

from app.ai_claim_denials import find_affirmative_match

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

#: Re-exported: `app.cross_asset` and other callers import the shared
#: matcher from here, and that stays true after the move.
__all__ = ["find_affirmative_match", "find_unsupported_claim", "validate_claims"]


def find_unsupported_claim(text: str) -> str | None:
    return find_affirmative_match(text, _PROHIBITED_PATTERNS)


def validate_claims(output: ProviderExplanationOutput) -> str | None:
    for text in output.prose_fields():
        hit = find_unsupported_claim(text)
        if hit is not None:
            return hit
    return None
