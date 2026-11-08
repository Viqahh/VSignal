"""Provider-facing request: deterministic serialization and required
constraints."""

from __future__ import annotations

from app.explanations.facts import build_fact_catalog
from app.explanations.models import (
    EXPLANATION_CONTRACT_VERSION,
    EXPLANATION_PROMPT_VERSION,
    EXPLANATION_SCHEMA_VERSION,
)
from app.explanations.prompt import (
    CRYPTO_V3_PROMPT_CONSTRAINTS,
    PROMPT_CONSTRAINTS,
    REQUIRED_OUTPUT_SECTIONS,
    build_provider_request,
)

from .conftest import make_context


def test_provider_request_deterministic_serialization():
    context = make_context()
    catalog = build_fact_catalog(context)
    first = build_provider_request(catalog)
    second = build_provider_request(catalog)
    assert first == second
    assert first.model_dump() == second.model_dump()


def test_provider_request_versions_frozen():
    context = make_context()
    request = build_provider_request(build_fact_catalog(context))
    assert request.contract_version == EXPLANATION_CONTRACT_VERSION
    assert request.prompt_version == EXPLANATION_PROMPT_VERSION
    assert request.schema_version == EXPLANATION_SCHEMA_VERSION


def test_provider_request_carries_required_constraints():
    context = make_context()
    request = build_provider_request(build_fact_catalog(context))
    assert request.positioning_constraints == PROMPT_CONSTRAINTS
    for required in (
        "do not predict future price",
        "do not claim profitability",
        "do not produce a confidence or win probability",
        "do not manufacture missing facts",
        "contradicting evidence is mandatory, even if none is found",
        "if risk.status is not AVAILABLE, do not invent risk levels",
    ):
        assert required in request.positioning_constraints


def test_provider_request_output_sections_match_schema():
    context = make_context()
    request = build_provider_request(build_fact_catalog(context))
    assert request.required_output_sections == REQUIRED_OUTPUT_SECTIONS


def test_crypto_v3_constraints_target_known_grounding_risks_without_templates():
    assert CRYPTO_V3_PROMPT_CONSTRAINTS[: len(PROMPT_CONSTRAINTS)] == PROMPT_CONSTRAINTS
    added = "\n".join(CRYPTO_V3_PROMPT_CONSTRAINTS[len(PROMPT_CONSTRAINTS) :])

    for required in (
        "use only the exact supplied value",
        'do not add a denominator, say "out of 100"',
        "convert it to a percentage",
        "use only the exact supplied score",
        "risk.status=AVAILABLE does not imply risk.stop or risk.target.1 exists",
        "mention Stop Loss or Take Profit only when the corresponding fact is supplied",
        "routing.news_status does not mean news evidence influenced the signal",
        "use only explicitly supplied timestamps",
        "do not calculate elapsed or freshness durations",
        "use only an exact number present in fact_catalog",
        "do not reduce the response to generic boilerplate",
    ):
        assert required in added


def test_legacy_provider_request_keeps_existing_constraint_set():
    request = build_provider_request(build_fact_catalog(make_context()))
    assert request.positioning_constraints == PROMPT_CONSTRAINTS


def test_allowed_fact_ids_match_catalog():
    context = make_context()
    catalog = build_fact_catalog(context)
    request = build_provider_request(catalog)
    assert request.allowed_fact_ids == tuple(f.fact_id for f in catalog)


def test_v3_constraints_steer_rule_level_evidence_without_loosening_grounding():
    """The readability constraints must stay inside the grounding rule.

    They may ask for rule-level specificity (every such number is a
    supplied `technical.contribution.*` fact) and for a concrete
    invalidation, but must never invite an estimated or derived number.
    """
    joined = " ".join(CRYPTO_V3_PROMPT_CONSTRAINTS)

    assert "technical.contribution.*" in joined
    assert "exact supplied score" in joined
    assert "never invent a level that was not supplied" in joined

    # The pre-existing hard rules are still present and unweakened.
    assert "do not produce a confidence or win probability" in joined
    assert "do not predict future price" in joined
    assert "if risk.status is not AVAILABLE, do not invent risk levels" in joined
    assert "for every numeric statement, use only an exact number present in fact_catalog" in joined
