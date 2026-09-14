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


def test_system_instruction_forbids_numeric_transformation():
    lowered = GEMINI_SYSTEM_INSTRUCTION.lower()
    for required in (
        "already exist, exactly as given, as an authoritative numeric value "
        "in fact_catalog",
        "do not rescale, round, convert, normalize, or change the unit",
        "never convert a fraction or ratio into a percentage",
        'never append a "%" sign to a number unless the specific fact you '
        'are citing itself explicitly has unit="percent"',
        'the current fact_catalog contains no fact with unit="percent"',
        "therefore do not output any percent-suffixed numeric claim at all",
        "omit the transformed number and describe that point qualitatively "
        "instead",
        "do not invent period lengths, percentages, ratios, prices, "
        "thresholds",
    ):
        assert required in lowered


def test_system_instruction_keeps_identifiers_safe():
    lowered = GEMINI_SYSTEM_INSTRUCTION.lower()
    # Each identifier is named as something that must stay as-is...
    for identifier in ('"ema20"', '"rsi14"', '"m15"', '"h1"', '"h4"'):
        assert identifier in lowered
    # ...and its numeric-prose rewrite is named explicitly as forbidden.
    for forbidden_rewrite in (
        '"20-period"',
        '"14-period"',
        '"15-minute"',
        '"1-hour"',
        '"4-hour"',
    ):
        assert forbidden_rewrite in lowered


def test_system_instruction_declares_signal_strength_non_percent():
    lowered = GEMINI_SYSTEM_INSTRUCTION.lower()
    assert (
        "signal_strength is a deterministic score, not a confidence, "
        "probability, or percentage" in lowered
    )


def test_synthetic_fact_catalog_has_no_percent_facts():
    """Guards the premise the hardened instruction depends on: the current
    fact_catalog genuinely carries zero unit="percent" facts, by design
    (see A1A's accepted numeric-grounding contract) — this is not an A1A
    defect and must not be "fixed" by adding percent facts."""
    request = _request()
    assert not any(fact.unit == "percent" for fact in request.fact_catalog)


def test_signal_strength_fact_has_no_unit():
    """signal_strength is a plain deterministic score — never tagged with a
    percent/probability unit."""
    request = _request()
    matches = [f for f in request.fact_catalog if f.fact_id == "technical.signal_strength"]
    assert matches
    assert all(fact.unit is None for fact in matches)
