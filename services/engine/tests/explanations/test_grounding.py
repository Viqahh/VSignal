"""Fact-reference and numeric grounding: known/unknown references, numeric
equivalence, identifier false-positive avoidance, and percent rejection."""

from __future__ import annotations

from app.explanations.facts import build_fact_catalog
from app.explanations.grounding import validate_fact_references, validate_numeric_grounding
from app.explanations.models import ProviderExplanationOutput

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


def test_negative_signed_number_grounded():
    catalog, _ = _catalog_and_ids()
    context_score_fact = next(f for f in catalog if f.fact_id == "technical.score")
    assert context_score_fact.value == "5"
    output = _output(risk_invalidation="A move is not expected given a score of 5, not -5.")
    # -5 is not present in the catalog -> must fail.
    assert not validate_numeric_grounding(output, catalog)
