"""Deterministic, conservative check for clearly prohibited affirmative
predictive/profit claims in a Chart Review provider's own interpretive
prose.

Deliberately narrow — a fixed set of literal phrase patterns, not a general
financial-advice classifier. A2 keeps its own distinct provider-neutral
contract and prohibited-phrase list, separate from A1's: the list below is
this surface's and is not shared.

Negative safety language that *denies* a guarantee must never be rejected
merely for containing a word like "guarantee"/"jaminan"/"pasti". Deciding
when a negation actually denies a match is a property of negation, not of
either surface's vocabulary, so the fail-closed denial policy itself is
taken from `app.ai_claim_denials.find_affirmative_match`, which is
given this surface's patterns. That module sits outside both packages,
so this surface stays independent of `app.explanations`.

A proximity lookback lived here in duplicate and drifted: it accepted
"No annotation plus guaranteed profit awaits" and "Not a forecast and
guaranteed profit follows" as denials. One policy, two vocabularies.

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

from app.ai_claim_denials import find_affirmative_match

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


def find_unsupported_claim(text: str) -> str | None:
    return find_affirmative_match(text, _PROHIBITED_PATTERNS)


def _interpretation_prose(reading: ChartReading) -> list[str]:
    """Every v0.2 (A2C) field that carries the provider's own judgment.

    The same split as v0.1 applies, for the same reason: a field holding
    literal chart-visible content is user/image content and is not
    scanned, while a field holding the provider's interpretation is a
    VSignal-surfaced claim and is. So `IndicatorReading.name`/`.reading`
    — labels and values read off the screen, the direct analogue of
    `visible_indicators` — are excluded, and `.interpretation` is
    included.

    Evidence strings are included deliberately: evidence is the
    provider's account of what it saw, written by the provider, and it
    is rendered as justification. "Guaranteed profit setup visible at
    support" must not reach the UI merely because it was filed under
    evidence.
    """
    texts: list[str] = []

    if reading.market_structure is not None:
        texts.extend(reading.market_structure.value.evidence)

    for zone in reading.level_zones:
        texts.extend(zone.value.evidence)
        if zone.value.invalidation is not None:
            texts.append(zone.value.invalidation)

    for indicator in reading.indicator_readings:
        if indicator.value.interpretation is not None:
            texts.append(indicator.value.interpretation)

    for scenario in reading.conditional_scenarios:
        texts.extend(scenario.value.evidence)
        texts.append(scenario.value.trigger)
        texts.append(scenario.value.invalidation)
        if scenario.value.confirmation is not None:
            texts.append(scenario.value.confirmation)

    return texts


def validate_chart_reading_claims(reading: ChartReading) -> str | None:
    """Scan only the provider's own interpretive prose: the
    `trend_structure` observation, the extraction `limitations`, and the
    v0.2 structured-interpretation judgment fields
    (`_interpretation_prose`). `visible_indicators`/`annotations` — and
    an `IndicatorReading`'s literal `name`/`reading` — are literal
    chart-visible content and are deliberately never scanned; see the
    module docstring."""
    texts: list[str] = list(reading.limitations)
    if reading.trend_structure is not None:
        texts.append(reading.trend_structure.value)
    texts.extend(_interpretation_prose(reading))

    for text in texts:
        hit = find_unsupported_claim(text)
        if hit is not None:
            return hit
    return None
