"""Deterministic, conservative check for clearly prohibited affirmative
predictive/profit claims.

This is deliberately narrow — a fixed set of literal phrase patterns, not a
general financial-advice classifier. Negative safety language that *denies*
a guarantee (e.g. "this is not a guarantee of profit") must never be
rejected merely for containing a word like "guarantee"/"jaminan"/"pasti" —
each pattern below requires the specific affirmative phrase, not the bare
word, so a denial naturally does not match.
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


def find_unsupported_claim(text: str) -> str | None:
    for pattern in _PROHIBITED_PATTERNS:
        if pattern.search(text):
            return pattern.pattern
    return None


def validate_claims(output: ProviderExplanationOutput) -> str | None:
    for text in output.prose_fields():
        hit = find_unsupported_claim(text)
        if hit is not None:
            return hit
    return None
