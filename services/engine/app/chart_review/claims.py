"""Deterministic, conservative check for clearly prohibited affirmative
predictive/profit claims in a Chart Review provider's own interpretive
prose.

Deliberately narrow — a fixed set of literal phrase patterns, not a general
financial-advice classifier. Self-contained (no import from
`app.explanations`): A2 has its own distinct provider-neutral contract and
prohibited-phrase list, separate from A1's.

Negative safety language that *denies* a guarantee must never be rejected
merely for containing a word like "guarantee"/"jaminan"/"pasti" — a match
immediately preceded by a negation word within a short lookback window is
treated as a denial, not an affirmative claim.

**Scope, corrected after external review**: only the provider's own
interpretive judgment fields (`trend_structure`, `limitations`) are
scanned. `visible_indicators` and `annotations` are literal chart-visible
content — labels/text/annotations the provider claims to have read
directly off the screenshot, not the provider's own recommendation or
interpretation. A screenshot legitimately containing promotional text
(e.g. a trader's own "win probability 95%" annotation drawn on the chart)
is user/image content, not a VSignal claim: rejecting the entire response
for it would both misattribute the claim to VSignal and destroy a
legitimate, clearly-labeled `IMAGE_EXTRACTION`/`authoritative=False`
observation. Such content is preserved verbatim, still non-authoritative,
never promoted into `trend_structure`, the authoritative snapshot,
Technical Bias, or reconciliation interpretation — reconciliation
(`reconciliation.py`) never reads `visible_indicators`/`annotations` at
all, and the schema forbids callers/providers from ever setting
`authoritative=True` on any observation (`ImageObservation`).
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
    """Scan only the provider's own interpretive prose: the
    `trend_structure` observation and the extraction `limitations`.
    `visible_indicators`/`annotations` are literal chart-visible content
    and are deliberately never scanned — see module docstring."""
    texts: list[str] = list(reading.limitations)
    if reading.trend_structure is not None:
        texts.append(reading.trend_structure.value)

    for text in texts:
        hit = find_unsupported_claim(text)
        if hit is not None:
            return hit
    return None
