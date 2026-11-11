"""Provider-facing request: deterministic serialization and required
constraints."""

from __future__ import annotations

from app.explanations.facts import build_fact_catalog
from app.explanations.gemini_prompt import (
    GEMINI_PROMPT_VERSION,
    GEMINI_SYSTEM_INSTRUCTION,
)
from app.explanations.models import (
    CRYPTO_V3_EXPLANATION_PROMPT_VERSION,
    EXPLANATION_CONTRACT_VERSION,
    EXPLANATION_PROMPT_VERSION,
    EXPLANATION_SCHEMA_VERSION,
)
from app.explanations.prompt import (
    CRYPTO_V3_PROMPT_CONSTRAINTS,
    PROMPT_CONSTRAINTS,
    REQUIRED_OUTPUT_SECTIONS,
    build_provider_request,
    prompt_profile,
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


# --------------------------------------------------------------------------- #
# Prompt version identity. The CRYPTO_V3 surface sends a strictly larger
# constraint set, so it cannot share the legacy v1 identity -- two different
# prompts would otherwise be attributable to one version string.
# --------------------------------------------------------------------------- #


def test_legacy_v1_prompt_identity_is_unchanged():
    """Stored v1 artifacts and their validators are pinned to this string."""
    assert EXPLANATION_PROMPT_VERSION == "decision-support-explanation-v0.1"
    constraints, version = prompt_profile("LEGACY_V1")
    assert constraints == PROMPT_CONSTRAINTS
    assert version == EXPLANATION_PROMPT_VERSION


def test_crypto_v3_constraints_carry_their_own_identity():
    constraints, version = prompt_profile("CRYPTO_V3")
    assert constraints == CRYPTO_V3_PROMPT_CONSTRAINTS
    assert version == CRYPTO_V3_EXPLANATION_PROMPT_VERSION
    assert version != EXPLANATION_PROMPT_VERSION
    # A superset, never a divergent rewrite: every v1 rule still applies.
    assert set(PROMPT_CONSTRAINTS) < set(CRYPTO_V3_PROMPT_CONSTRAINTS)


def test_request_prompt_version_follows_the_constraint_set():
    """The identity a provider is sent must name the constraints it was
    sent, or provenance records a prompt that was never used."""
    catalog = build_fact_catalog(make_context())
    for surface in ("LEGACY_V1", "CRYPTO_V3"):
        constraints, version = prompt_profile(surface)
        request = build_provider_request(
            catalog, positioning_constraints=constraints, prompt_version=version
        )
        assert request.positioning_constraints == constraints
        assert request.prompt_version == version


# --------------------------------------------------------------------------- #
# Shared system instruction: the language and textual-fidelity requirements.
# --------------------------------------------------------------------------- #


def test_the_shared_instruction_requires_natural_english() -> None:
    """Prose is user-facing on `/signal-ai` whichever provider produced
    it, so the language belongs to the shared instruction both providers
    compose from, not to one adapter."""
    assert "natural, clear English" in GEMINI_SYSTEM_INSTRUCTION
    assert GEMINI_PROMPT_VERSION == "gemini-explanation-prompt-v0.2"


def test_the_instruction_forbids_the_reproduced_grounding_failures() -> None:
    """Each line here answers a failure class reproduced against the real
    `validate_numeric_grounding`: "63,250.75" scans as 63, a comma
    decimal scans as two numbers, a rounded price matches no fact, and a
    date alone defeats exact-literal masking of an ISO timestamp. The
    validator compares byte-for-byte, so every one of these is an
    ungrounded number, and the instruction is where they are stopped."""
    for rule in (
        "Never insert a thousands separator",
        "never 63,250.75",
        "Never use a comma as a decimal separator.",
        "Never round, truncate, or drop or add a digit.",
        "Never append a unit, a currency symbol, or any other suffix to a number.",
        "never write a part of it such as the date alone",
    ):
        assert rule in GEMINI_SYSTEM_INSTRUCTION


def test_the_accepted_safety_rules_survive_the_addition() -> None:
    """Both requirements are additive. Every rule the accepted
    instruction carried is still present."""
    for rule in (
        "Use only the supplied authoritative facts.",
        "Do not predict future price.",
        "Do not claim profitability.",
        "Do not output confidence/win probability.",
        "Do not invent or modify market/risk numbers.",
        "Use exact fact identifiers from allowed_fact_ids; never invent a reference.",
        "Never convert a fraction or ratio into a percentage.",
        "If risk.status is not AVAILABLE, do not invent risk levels.",
        "Always address contradicting evidence.",
        "Return only the requested structured JSON.",
    ):
        assert rule in GEMINI_SYSTEM_INSTRUCTION


def test_the_citation_block_has_not_leaked_into_the_shared_instruction() -> None:
    """The citation correction stays OpenAI-only: the shared text gains a
    language rule, not a provider-specific presentation rule."""
    lowered = GEMINI_SYSTEM_INSTRUCTION.lower()
    assert "citation placement" not in lowered
    assert "fact_refs field of an evidence item" not in lowered
