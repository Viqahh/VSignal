"""Mechanical grounding checks over provider output.

Two independent checks, both required for ``AVAILABLE``:

1. Fact-reference grounding — every ``fact_refs`` entry on a structured
   evidence item must exist in the supplied fact catalog. This is
   **membership, not semantic verification**: it proves the cited id is
   real, never that the statement beside it is what that fact says. A
   model may cite ``technical.contribution.RSI_BULL_ZONE`` on a sentence
   about ADX and pass. Claim-to-fact correspondence is not mechanically
   checked anywhere in this module, by design — the prompt constrains it
   and ``claims.py`` rejects prohibited shapes, but neither establishes
   that a given sentence is true of its cited fact.
2. Numeric grounding — every standalone number appearing anywhere in the
   provider's free-text prose must equal a numeric value already present in
   the fact catalog.

Neither check silently drops or auto-corrects an unknown reference/number —
both fail the whole result as ``GROUNDING_FAILURE``.

Known limitation — the small-integer pool
-----------------------------------------
Numeric grounding is set membership, not provenance: a number passes if it
equals *any* value in the catalog, regardless of which fact it came from or
what the sentence claims it is. Publishing one ``technical.contribution.*``
fact per rule (``v3.py``) therefore widens the pool with small signed
integers such as -1, 1, 2 and 3, and a bare "2" in prose that previously
failed can now pass.

This is accepted, and it is bounded rather than unbounded:

* The added values are the rule scores the deterministic engine actually
  produced for this very analysis, so they are server-authoritative, not
  provider-supplied.
* The pool only ever grows by values already in the artifact. A number the
  engine did not produce is still rejected.
* Grounding was never the control against a *misattributed* number. Set
  membership cannot tell "ADX contributes 2" from "RSI contributes 2".
  ``validate_fact_references`` is what binds an evidence item to its fact,
  and ``claims.py`` is what rejects prohibited claim shapes; a groundable
  integer buys a provider nothing against either.

Widening it further — especially with large or unbounded value sets — needs
the same scrutiny. See ``tests/explanations/test_grounding.py``
(``test_contribution_scores_widen_the_pool_but_only_with_engine_values``,
``test_a_groundable_small_integer_cannot_smuggle_a_prohibited_claim``).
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
