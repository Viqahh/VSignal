"""Deterministic provider-facing request construction.

The request contains only versioned metadata, product positioning
constraints, Technical Bias terminology, the structured fact catalog, the
allowed fact-id allowlist, and the required output-section schema — never
internal Python object reprs, secrets, or research code/results.
"""

from __future__ import annotations

from pydantic import BaseModel

from .models import (
    CRYPTO_V3_EXPLANATION_PROMPT_VERSION,
    EXPLANATION_CONTRACT_VERSION,
    EXPLANATION_PROMPT_VERSION,
    EXPLANATION_SCHEMA_VERSION,
    Fact,
)

TECHNICAL_BIAS_TERMINOLOGY = (
    "Technical Bias (deterministic rule-engine output, not a validated prediction)"
)

#: Required raw output sections — matches ``ProviderExplanationOutput``.
REQUIRED_OUTPUT_SECTIONS: tuple[str, ...] = (
    "market_context",
    "why_technical_bias_exists",
    "supporting_evidence",
    "contradicting_evidence",
    "risk_invalidation",
    "what_would_change_interpretation",
    "limitations",
)

#: Mandatory prompt constraints — deterministic, never provider-specific.
PROMPT_CONSTRAINTS: tuple[str, ...] = (
    "write all user-facing explanatory prose in clear professional English",
    "explain supplied facts only",
    "do not predict future price",
    "do not claim profitability",
    "do not produce a confidence or win probability",
    "do not manufacture missing facts",
    "use fact references for every evidentiary statement",
    "fact_refs must use exact identifiers from allowed_fact_ids",
    "preserve supplied direction, strategy, signal strength, and risk levels verbatim",
    "omit unsupported numeric claims instead of estimating or transforming them",
    "do not discuss news unless news facts are supplied",
    "do not claim historical performance",
    "contradicting evidence is mandatory, even if none is found",
    "if risk.status is not AVAILABLE, do not invent risk levels",
)

CRYPTO_V3_PROMPT_CONSTRAINTS: tuple[str, ...] = PROMPT_CONSTRAINTS + (
    "for technical.signal_strength, use only the exact supplied value; do not add a "
    'denominator, say "out of 100", convert it to a percentage, append a percent sign, '
    "or infer a scale",
    "for technical.strategy_score, use only the exact supplied score; do not normalize, "
    "rescale, convert, or derive a percentage",
    "risk.status=AVAILABLE does not imply risk.stop or risk.target.1 exists; mention Stop "
    "Loss or Take Profit only when the corresponding fact is supplied, and do not "
    "calculate missing risk distances or ratios",
    "routing.news_status does not mean news evidence influenced the signal; claim news "
    "influence only when explicit authoritative news facts are supplied",
    "use only explicitly supplied timestamps; do not calculate elapsed or freshness "
    "durations unless an authoritative duration fact is supplied",
    "for every numeric statement, use only an exact number present in fact_catalog; do "
    "not derive, transform, normalize, round into a new value, or add a scale denominator",
    "write a detailed, natural explanation of the supplied decision, strategy, evidence, "
    "risk state, trade-plan availability, applicable news context, limitations, and "
    "invalidation conditions; do not reduce the response to generic boilerplate",
    # Readability, within the existing grounding rule rather than around it.
    # Naming a rule beside its own supplied score is what makes an
    # explanation specific instead of generic, and every such number is a
    # technical.contribution.* fact, so this adds no ungrounded claim.
    "when technical.contribution.* facts are supplied, name the rules that drove the "
    "decision and cite each one's exact supplied score, rather than restating only the "
    "total; cite the matching technical.contribution.* fact_id for each",
    "prefer short paragraphs and one idea per evidence item; do not pad any section to "
    "fill it, and keep every section free of restated boilerplate from the others",
    "in risk_invalidation, state the concrete supplied condition that would invalidate "
    "the plan, naming the exact supplied stop value when risk.stop is present; never "
    "state a probability that it happens and never invent a level that was not supplied",
)


def prompt_profile(surface: str) -> tuple[tuple[str, ...], str]:
    """The constraint set for ``surface`` and the version identity naming it.

    Single source of truth so the constraints a provider is sent and the
    ``prompt_version`` recorded against the answer can never drift apart.
    """
    if surface == "CRYPTO_V3":
        return CRYPTO_V3_PROMPT_CONSTRAINTS, CRYPTO_V3_EXPLANATION_PROMPT_VERSION
    return PROMPT_CONSTRAINTS, EXPLANATION_PROMPT_VERSION


class ExplanationProviderRequest(BaseModel):
    model_config = {"frozen": True}

    contract_version: str
    prompt_version: str
    schema_version: str

    technical_bias_terminology: str
    positioning_constraints: tuple[str, ...]

    fact_catalog: tuple[Fact, ...]
    allowed_fact_ids: tuple[str, ...]
    required_output_sections: tuple[str, ...]


def build_provider_request(
    fact_catalog: tuple[Fact, ...],
    *,
    positioning_constraints: tuple[str, ...] = PROMPT_CONSTRAINTS,
    prompt_version: str = EXPLANATION_PROMPT_VERSION,
) -> ExplanationProviderRequest:
    return ExplanationProviderRequest(
        contract_version=EXPLANATION_CONTRACT_VERSION,
        prompt_version=prompt_version,
        schema_version=EXPLANATION_SCHEMA_VERSION,
        technical_bias_terminology=TECHNICAL_BIAS_TERMINOLOGY,
        positioning_constraints=positioning_constraints,
        fact_catalog=fact_catalog,
        allowed_fact_ids=tuple(fact.fact_id for fact in fact_catalog),
        required_output_sections=REQUIRED_OUTPUT_SECTIONS,
    )
