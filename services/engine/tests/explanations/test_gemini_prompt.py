"""Gemini input serialization: deterministic, canonical, and scoped to only
the approved ExplanationProviderRequest fields."""

from __future__ import annotations

import json

from app.explanations.facts import build_fact_catalog
from app.explanations.gemini_prompt import GEMINI_SYSTEM_INSTRUCTION, build_gemini_input
from app.explanations.prompt import build_provider_request

from .conftest import make_context


def _request():
    context = make_context()
    return build_provider_request(build_fact_catalog(context))


def test_serialization_is_deterministic():
    request = _request()
    first = build_gemini_input(request)
    second = build_gemini_input(request)
    assert first == second


def test_serialization_is_canonical_json():
    request = _request()
    serialized = build_gemini_input(request)
    parsed = json.loads(serialized)
    # Round-tripping through sort_keys + compact separators must reproduce
    # the exact same string — proves sorted keys and stable separators,
    # without a naive substring check that content text could defeat.
    canonical = json.dumps(parsed, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert serialized == canonical
    assert parsed["contract_version"] == request.contract_version


def test_serialization_contains_only_approved_fields():
    request = _request()
    parsed = json.loads(build_gemini_input(request))
    expected_keys = {
        "contract_version",
        "prompt_version",
        "schema_version",
        "technical_bias_terminology",
        "positioning_constraints",
        "fact_catalog",
        "allowed_fact_ids",
        "required_output_sections",
    }
    assert set(parsed.keys()) == expected_keys


def test_no_research_markers_in_serialized_input():
    request = _request()
    serialized = build_gemini_input(request).lower()
    for marker in ("research", "r2b", "wilson", "hit_rate", "backtest"):
        assert marker not in serialized


def test_system_instruction_forbids_predictive_claims():
    for required in (
        "do not predict future price",
        "do not claim profitability",
        "do not output confidence/win probability",
        "do not invent or modify market/risk numbers",
        "do not use outside knowledge",
        "always address contradicting evidence",
        "if risk.status is not available, do not invent risk levels",
    ):
        assert required in GEMINI_SYSTEM_INSTRUCTION.lower()


def test_system_instruction_has_no_secret_or_user_identifier():
    for forbidden in ("api_key", "GEMINI_API_KEY", "user_id", "session"):
        assert forbidden.lower() not in GEMINI_SYSTEM_INSTRUCTION.lower()
