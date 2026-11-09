"""Fact-reference and numeric grounding: known/unknown references, numeric
equivalence, identifier false-positive avoidance, and percent rejection."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

from app.explanations.facts import build_fact_catalog
from app.explanations.grounding import validate_fact_references, validate_numeric_grounding
from app.explanations.models import Fact, ProviderExplanationOutput

from .conftest import make_context, valid_output_payload


def _catalog_and_ids():
    context = make_context()
    catalog = build_fact_catalog(context)
    return catalog, frozenset(f.fact_id for f in catalog)


def _output(**overrides) -> ProviderExplanationOutput:
    payload = valid_output_payload(("technical.bias",))
    payload.update(overrides)
    return ProviderExplanationOutput.model_validate(payload)


def test_known_fact_ref_accepted():
    catalog, allowed = _catalog_and_ids()
    output = _output()
    assert validate_fact_references(output, allowed)


def test_unknown_fact_ref_rejected():
    catalog, allowed = _catalog_and_ids()
    output = _output(
        supporting_evidence=[{"statement": "x", "fact_refs": ["technical.does_not_exist"]}]
    )
    assert not validate_fact_references(output, allowed)


def test_grounded_number_accepted():
    catalog, _ = _catalog_and_ids()
    output = _output(why_technical_bias_exists="The technical score is 5, supporting the bias.")
    assert validate_numeric_grounding(output, catalog)


def test_numeric_equivalent_representation_accepted():
    catalog, _ = _catalog_and_ids()
    # technical.score fact value is "5"; "5.0" is numerically equivalent.
    output = _output(why_technical_bias_exists="The technical score is 5.0 today.")
    assert validate_numeric_grounding(output, catalog)


def test_mutated_number_rejected():
    catalog, _ = _catalog_and_ids()
    output = _output(why_technical_bias_exists="The technical score is 999 today.")
    assert not validate_numeric_grounding(output, catalog)


def test_unknown_number_in_limitations_rejected():
    catalog, _ = _catalog_and_ids()
    output = _output(limitations=["Accuracy is about 73 percent in some cases."])
    assert not validate_numeric_grounding(output, catalog)


def test_identifiers_are_not_false_positive_numeric_claims():
    catalog, _ = _catalog_and_ids()
    output = _output(
        market_context=(
            "On the H1 timeframe, EMA20 and RSI14 are used under risk-v0.1, "
            "alongside M15 and H4 context."
        )
    )
    assert validate_numeric_grounding(output, catalog)


def test_unsupported_percent_conversion_rejected():
    catalog, _ = _catalog_and_ids()
    # No fact in the catalog carries unit="percent", so any percent-suffixed
    # number must be rejected even if the bare digits match a plain fact.
    output = _output(why_technical_bias_exists="The technical score is 5% today.")
    assert not validate_numeric_grounding(output, catalog)


def test_exact_authoritative_timestamp_literal_is_grounded():
    timestamp = "2026-09-26T09:26:50+00:00"
    catalog = (Fact(fact_id="market.observed_at", category="market", value=timestamp),)
    output = _output(
        market_context=f"Market data was observed at {timestamp}.",
        why_technical_bias_exists="The supplied direction follows authoritative facts.",
    )

    assert validate_numeric_grounding(output, catalog)


def test_mutated_and_invented_timestamps_remain_unsupported():
    timestamp = "2026-09-26T09:26:50+00:00"
    catalog = (Fact(fact_id="market.observed_at", category="market", value=timestamp),)

    for prose_timestamp in (
        "2026-09-26T09:26:51+00:00",
        "2030-01-01T12:00:00+00:00",
    ):
        output = _output(
            market_context=f"Market data was observed at {prose_timestamp}.",
            why_technical_bias_exists="The supplied direction follows authoritative facts.",
        )
        assert not validate_numeric_grounding(output, catalog)


def test_exact_news_timestamp_literal_is_grounded():
    timestamp = "2026-09-26T08:15:00Z"
    catalog = (Fact(fact_id="news.published_at", category="news", value=timestamp),)
    output = _output(
        market_context=f"The supplied news was published at {timestamp}.",
        why_technical_bias_exists="The supplied direction follows authoritative facts.",
    )

    assert validate_numeric_grounding(output, catalog)


def test_digit_bearing_authoritative_string_requires_complete_exact_literal():
    literal = "release-at-2026-09-26"
    catalog = (Fact(fact_id="analysis.session", category="analysis", value=literal),)
    exact = _output(
        market_context=f"The authoritative session is {literal}.",
        why_technical_bias_exists="The supplied direction follows authoritative facts.",
    )
    partial = _output(
        market_context="The authoritative session uses 2026-09-26.",
        why_technical_bias_exists="The supplied direction follows authoritative facts.",
    )

    assert validate_numeric_grounding(exact, catalog)
    assert not validate_numeric_grounding(partial, catalog)


def test_exact_timestamp_does_not_authorize_derived_duration_or_other_number():
    timestamp = "2026-09-26T09:26:50+00:00"
    catalog = (Fact(fact_id="market.observed_at", category="market", value=timestamp),)
    output = _output(
        market_context=f"Market data was observed at {timestamp}, 15 minutes ago.",
        why_technical_bias_exists="The supplied direction follows authoritative facts.",
    )

    assert not validate_numeric_grounding(output, catalog)


def test_exact_signal_strength_33_is_grounded_without_inferred_scale():
    catalog = (Fact(fact_id="technical.signal_strength", category="technical", value="33"),)
    output = _output(why_technical_bias_exists="Signal Strength is 33.")
    assert validate_numeric_grounding(output, catalog)


def test_signal_strength_denominator_and_percent_remain_unsupported():
    catalog = (Fact(fact_id="technical.signal_strength", category="technical", value="33"),)

    assert not validate_numeric_grounding(
        _output(why_technical_bias_exists="Signal Strength is 33 out of 100."), catalog
    )
    assert not validate_numeric_grounding(
        _output(why_technical_bias_exists="Signal Strength is 33%."), catalog
    )


def test_exact_strategy_score_is_grounded_but_normalized_score_is_not():
    catalog = (Fact(fact_id="technical.strategy_score", category="technical", value="-2"),)

    assert validate_numeric_grounding(
        _output(why_technical_bias_exists="The exact strategy score is -2."), catalog
    )
    assert not validate_numeric_grounding(
        _output(why_technical_bias_exists="The score is -2, normalized to 49%."), catalog
    )


def test_negative_signed_number_grounded():
    catalog, _ = _catalog_and_ids()
    context_score_fact = next(f for f in catalog if f.fact_id == "technical.score")
    assert context_score_fact.value == "5"
    output = _output(risk_invalidation="A move is not expected given a score of 5, not -5.")
    # -5 is not present in the catalog -> must fail.
    assert not validate_numeric_grounding(output, catalog)


# --------------------------------------------------------------------------- #
# Finding 8 — scientific notation is grounded via Decimal, never ignored.
# --------------------------------------------------------------------------- #


def test_grounded_scientific_notation_number_accepted():
    catalog = (Fact(fact_id="feature.atr14_pct", category="feature", value="1e-5"),)
    output = _output(why_technical_bias_exists="ATR14 percent is 1e-5 of price.")
    assert validate_numeric_grounding(output, catalog)


def test_grounded_scientific_notation_uppercase_and_equivalent_form_accepted():
    catalog = (Fact(fact_id="feature.volume_zscore20", category="feature", value="9000000000"),)
    output = _output(why_technical_bias_exists="Volume z-score scaled is 9E9 in this context.")
    assert validate_numeric_grounding(output, catalog)


def test_invented_scientific_notation_number_rejected():
    catalog = (Fact(fact_id="feature.atr14_pct", category="feature", value="1e-5"),)
    output = _output(why_technical_bias_exists="ATR14 percent is actually 2e-5 here.")
    assert not validate_numeric_grounding(output, catalog)


def test_scientific_notation_does_not_break_identifier_exclusions():
    catalog = (Fact(fact_id="feature.atr14_pct", category="feature", value="1e-5"),)
    output = _output(
        why_technical_bias_exists=(
            "Using EMA20, RSI14, M15, H1, H4 under risk-v0.1 with ATR% = 1e-5."
        )
    )
    assert validate_numeric_grounding(output, catalog)


# --------------------------------------------------------------------------- #
# Accepted limitation: per-rule contribution facts widen the numeric pool with
# small signed integers. Documented in `grounding.py`; these pin the bound.
# --------------------------------------------------------------------------- #

def _v3_output(**overrides) -> ProviderExplanationOutput:
    """`_output`, minus the v1-only "technical score of 5" prose.

    That default sentence is grounded against the v1 fixture's catalog,
    not the v3 one, so it would fail these tests for the wrong reason.
    """
    return _output(
        why_technical_bias_exists="The rule stack favours the upside.", **overrides
    )


def _v3_catalog():
    """The v3 fact catalog, reusing `test_v3`'s own artifact builder."""
    from app.explanations.v3 import build_v3_explanation_input

    from .test_v3 import _build

    facts, _ = build_v3_explanation_input(_build())
    return facts


def test_contribution_scores_widen_the_pool_but_only_with_engine_values():
    """The pool grows by the engine's own rule scores -- and nothing else.

    A bare small integer that IS a contribution score now grounds, which is
    the point of publishing the facts. A small integer the engine never
    produced must still be rejected, or the widening would be unbounded.
    """
    catalog = _v3_catalog()
    scores = {
        fact.value for fact in catalog if fact.fact_id.startswith("technical.contribution.")
    }
    assert scores, "v3 fixture must publish contribution facts"

    grounded = sorted(Decimal(value) for value in scores)[0]
    assert validate_numeric_grounding(
        _v3_output(market_context=f"One rule contributes {grounded}."), catalog
    )

    # A value absent from the whole catalog is still a grounding failure.
    pool = set()
    for fact in catalog:
        try:
            pool.add(Decimal(fact.value))
        except InvalidOperation:
            continue
    ungrounded = next(
        Decimal(n) for n in range(101, 100_000) if Decimal(n) not in pool
    )
    assert not validate_numeric_grounding(
        _v3_output(market_context=f"One rule contributes {ungrounded}."), catalog
    )


def test_a_groundable_small_integer_cannot_smuggle_a_prohibited_claim():
    """Grounding is set membership, never provenance or claim safety.

    So the bound on the widened pool is not grounding itself: `claims.py`
    still rejects the prohibited shape even when every number in the
    sentence is perfectly groundable.
    """
    from app.explanations.claims import validate_claims

    catalog = _v3_catalog()
    score = sorted(
        fact.value for fact in catalog if fact.fact_id.startswith("technical.contribution.")
    )[0]
    output = _v3_output(
        market_context=f"A contribution of {score} gives a guaranteed profit.",
    )
    assert validate_numeric_grounding(output, catalog)
    # `validate_claims` returns the offending phrase, or None when clean.
    assert validate_claims(output) is not None
