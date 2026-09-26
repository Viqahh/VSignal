"""Deterministic provider-facing request construction.

The request contains only versioned metadata, product positioning
constraints, Technical Bias terminology, the structured fact catalog, the
allowed fact-id allowlist, and the required output-section schema — never
internal Python object reprs, secrets, or research code/results.
"""

from __future__ import annotations

from pydantic import BaseModel

from .models import (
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


def build_provider_request(fact_catalog: tuple[Fact, ...]) -> ExplanationProviderRequest:
    return ExplanationProviderRequest(
        contract_version=EXPLANATION_CONTRACT_VERSION,
        prompt_version=EXPLANATION_PROMPT_VERSION,
        schema_version=EXPLANATION_SCHEMA_VERSION,
        technical_bias_terminology=TECHNICAL_BIAS_TERMINOLOGY,
        positioning_constraints=PROMPT_CONSTRAINTS,
        fact_catalog=fact_catalog,
        allowed_fact_ids=tuple(fact.fact_id for fact in fact_catalog),
        required_output_sections=REQUIRED_OUTPUT_SECTIONS,
    )
