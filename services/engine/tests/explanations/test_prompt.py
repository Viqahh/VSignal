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


def test_allowed_fact_ids_match_catalog():
    context = make_context()
    catalog = build_fact_catalog(context)
    request = build_provider_request(catalog)
    assert request.allowed_fact_ids == tuple(f.fact_id for f in catalog)
