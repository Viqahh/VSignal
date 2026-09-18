"""Deterministic, conservative check for clearly prohibited affirmative
predictive/profit claims in a Chart Review provider's prose/annotations.

Deliberately narrow — a fixed set of literal phrase patterns, not a general
financial-advice classifier. Self-contained (no import from
`app.explanations`): A2 has its own distinct provider-neutral contract and
prohibited-phrase list, separate from A1's.

Negative safety language that *denies* a guarantee must never be rejected
merely for containing a word like "guarantee"/"jaminan"/"pasti" — a match
immediately preceded by a negation word within a short lookback window is
treated as a denial, not an affirmative claim.

Image annotations visible in the screenshot are observations, not VSignal's
own claim — they are still scanned here (a screenshot containing prohibited
promotional text must not be silently relayed), but scanning them is not
"promoting" them into VSignal's own interpretation; they remain labeled
`IMAGE_EXTRACTION` observations if they pass this check.
"""

from __future__ import annotations

import re

from .models import ChartReading

_PROHIBITED_PHRASES: tuple[str, ...] = (
    r"guaranteed\s+profit",
    r"guaranteed\s+buy",
    r"guaranteed\s+sell",
    r"win\s+probability",
    r"probability\s+of\s+profit",
    r"validated\s+confidence",
    r"certain\s+to\s+(?:rise|fall)",
    r"pasti\s+profit",
    r"pasti\s+naik",
    r"pasti\s+turun",
)

_PROHIBITED_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(phrase, re.IGNORECASE) for phrase in _PROHIBITED_PHRASES
)

_NEGATION_PATTERN = re.compile(r"\b(?:not|never|no|bukan|tidak)\b", re.IGNORECASE)
_NEGATION_LOOKBACK_CHARS = 24


def find_unsupported_claim(text: str) -> str | None:
    for pattern in _PROHIBITED_PATTERNS:
        for match in pattern.finditer(text):
            window_start = max(0, match.start() - _NEGATION_LOOKBACK_CHARS)
            preceding = text[window_start : match.start()]
            if _NEGATION_PATTERN.search(preceding):
                continue
            return pattern.pattern
    return None


def validate_chart_reading_claims(reading: ChartReading) -> str | None:
    """Scan every qualitative text field a provider can populate: the
    trend-structure observation, every visible-indicator/annotation
    observation, and the extraction limitations."""
    texts: list[str] = list(reading.limitations)
    if reading.trend_structure is not None:
        texts.append(reading.trend_structure.value)
    texts.extend(obs.value for obs in reading.visible_indicators)
    texts.extend(obs.value for obs in reading.annotations)

    for text in texts:
        hit = find_unsupported_claim(text)
        if hit is not None:
            return hit
    return None
