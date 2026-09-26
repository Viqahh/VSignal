"""Mechanical grounding checks over provider output.

Two independent checks, both required for ``AVAILABLE``:

1. Fact-reference grounding — every ``fact_refs`` entry on a structured
   evidence item must exist in the supplied fact catalog.
2. Numeric grounding — every standalone number appearing anywhere in the
   provider's free-text prose must equal a numeric value already present in
   the fact catalog.

Neither check silently drops or auto-corrects an unknown reference/number —
both fail the whole result as ``GROUNDING_FAILURE``.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from .models import Fact, ProviderExplanationOutput

#: A standalone signed integer/decimal, optionally in scientific notation
#: (e.g. "1e-5", "9E9" — `FeatureRow` floats may naturally serialize this
#: way), not immediately preceded or followed by a word character or a
#: leading period — this excludes digits embedded in identifiers such as
#: EMA20, RSI14, M15, H1, H4, or risk-v0.1, while still matching a plain
#: number like "-3", "5", "62.5", or "1e-5". Scientific-notation numbers are
#: never silently ignored: they are parsed and grounded via `Decimal` just
#: like any other numeric claim, so an invented scientific-notation number
#: cannot bypass grounding. An optional trailing "%" is captured separately
#: so percent semantics are never conflated with plain numeric grounding.
_NUMBER_PATTERN = re.compile(
    r"(?<![\w.])([+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(%)?(?![\w])"
)


def validate_fact_references(
    output: ProviderExplanationOutput, allowed_fact_ids: frozenset[str]
) -> bool:
    for item in (*output.supporting_evidence, *output.contradicting_evidence):
        for ref in item.fact_refs:
            if ref not in allowed_fact_ids:
                return False
    return True


def validate_numeric_grounding(
    output: ProviderExplanationOutput, fact_catalog: tuple[Fact, ...]
) -> bool:
    plain_values: list[Decimal] = []
    percent_values: list[Decimal] = []
    authoritative_literals: list[str] = []
    for fact in fact_catalog:
        try:
            value = Decimal(fact.value)
        except InvalidOperation:
            if fact.value:
                authoritative_literals.append(fact.value)
            continue
        if fact.unit == "percent":
            percent_values.append(value)
        else:
            plain_values.append(value)

    for text in output.prose_fields():
        text_to_scan = _mask_exact_literals(text, authoritative_literals)
        for match in _NUMBER_PATTERN.finditer(text_to_scan):
            raw_number, percent_sign = match.group(1), match.group(2)
            value = Decimal(raw_number)
            pool = percent_values if percent_sign else plain_values
            if not _matches_any(value, pool):
                return False
    return True


def _matches_any(value: Decimal, pool: list[Decimal]) -> bool:
    return any(value == candidate for candidate in pool)


def _mask_exact_literals(text: str, authoritative_literals: list[str]) -> str:
    for literal in sorted(set(authoritative_literals), key=len, reverse=True):
        text = text.replace(literal, " " * len(literal))
    return text
