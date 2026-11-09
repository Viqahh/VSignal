"""D165 exact v3 explanation adapter and orchestration, fully offline."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from app.api.ai_models import map_internal_explanation_allowlist
from app.explanations.models import ExplanationStatus, ProviderResponse
from app.explanations.prompt import CRYPTO_V3_PROMPT_CONSTRAINTS, ExplanationProviderRequest
from app.explanations.service import ExplanationService
from app.explanations.v3 import build_v3_explanation_input
from app.multi_strategy.analysis import build_analysis_snapshot_v3
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle
from tests.trading_modes.conftest import make_candles_v2, wavy_closes


class CapturingProvider:
    def __init__(self, *, invalid_claim: bool = False) -> None:
        self.calls: list[ExplanationProviderRequest] = []
        self.invalid_claim = invalid_claim

    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse:
        self.calls.append(request)
        ref = request.allowed_fact_ids[0]
        risk = (
            "This is guaranteed profit."
            if self.invalid_claim
            else "The authoritative risk state defines whether a setup is actionable."
        )
        return ProviderResponse(
            provider="GEMINI",
            model="gemini-3.5-flash-lite",
            output={
                "market_context": "The supplied market snapshot is the authoritative context.",
                "why_technical_bias_exists": "The selected strategy produced the signal.",
                "supporting_evidence": [
                    {"statement": "The result uses the supplied market facts.", "fact_refs": [ref]}
                ],
                "contradicting_evidence": [
                    {"statement": "No additional contradiction is present.", "fact_refs": [ref]}
                ],
                "risk_invalidation": risk,
                "what_would_change_interpretation": (
                    "A different authoritative snapshot may change it."
                ),
                "limitations": ["Only supplied facts are explained."],
            },
        )


def _build():
    reference_time = datetime(2024, 6, 1, tzinfo=UTC)
    return build_analysis_snapshot_v3(
        make_candles_v2(wavy_closes(150), timeframe="H1", symbol="BTCUSDT"),
        trading_style=TradingStyle.DAY_TRADE,
        requested_strategy_family=StrategyFamily.SYSTEMATIC_QUANT,
        reference_time=reference_time,
    )


def test_v3_adapter_exposes_exact_authoritative_facts_without_mutating_artifact():
    build = _build()
    before = build.analysis.model_dump(mode="json")
    facts, provenance = build_v3_explanation_input(build)
    by_id = {fact.fact_id: fact.value for fact in facts}

    assert by_id["market.symbol"] == "BTCUSDT"
    assert by_id["market.timeframe"] == "H1"
    assert by_id["analysis.trading_style"] == "DAY_TRADE"
    assert by_id["strategy.requested"] == "SYSTEMATIC_QUANT"
    assert by_id["strategy.selected"] == "SYSTEMATIC_QUANT"
    assert by_id["technical.direction"] == build.analysis.strategy_analysis.decision.direction
    assert provenance.market_data_provider == build.candle.provider
    assert build.analysis.model_dump(mode="json") == before


def test_v3_uses_existing_grounded_service_and_reports_actual_model():
    build = _build()
    facts, provenance = build_v3_explanation_input(build)
    provider = CapturingProvider()
    result = asyncio.run(
        ExplanationService(provider, surface="CRYPTO_V3").explain_facts(
            facts=facts, provenance=provenance
        )
    )
    public = map_internal_explanation_allowlist(result)

    assert public.status is ExplanationStatus.AVAILABLE
    assert public.model == "gemini-3.5-flash-lite"
    assert len(provider.calls) == 1
    assert provider.calls[0].positioning_constraints == CRYPTO_V3_PROMPT_CONSTRAINTS
    assert provider.calls[0].positioning_constraints[0].endswith("clear professional English")


def test_v3_claim_rejection_preserves_fail_closed_validation():
    build = _build()
    facts, provenance = build_v3_explanation_input(build)
    provider = CapturingProvider(invalid_claim=True)
    result = asyncio.run(
        ExplanationService(provider).explain_facts(facts=facts, provenance=provenance)
    )

    assert result.status is ExplanationStatus.INVALID_RESPONSE
    assert result.sections is None
    assert len(provider.calls) == 1


def test_v3_catalog_carries_per_rule_contributions_matching_the_artifact():
    """Rule-level evidence must be groundable on the v3 surface.

    Without a `technical.contribution.*` fact per rule, any sentence naming
    a rule's score fails numeric grounding, so the model can only restate
    the total -- which is why v3 explanations read more generically than
    the v1 ones. The facts must equal the artifact's own contributions
    exactly: no rule invented, none dropped, no score transformed.
    """
    build = _build()
    facts, _ = build_v3_explanation_input(build)
    by_id = {fact.fact_id: fact.value for fact in facts}

    contributions = build.analysis.strategy_analysis.decision.contributions
    assert contributions, "fixture must produce scored contributions"

    for contribution in contributions:
        fact_id = f"technical.contribution.{contribution.rule_id}"
        assert by_id[fact_id] == str(contribution.score)

    # Nothing beyond the artifact's own rules is published.
    published = {k for k in by_id if k.startswith("technical.contribution.")}
    assert published == {f"technical.contribution.{item.rule_id}" for item in contributions}


def test_v3_contribution_facts_are_in_the_allowlist_sent_to_the_provider():
    """A fact the model may cite must be in `allowed_fact_ids`, or a correct
    citation would be rejected by fact-reference grounding."""
    from app.explanations.prompt import build_provider_request

    build = _build()
    facts, _ = build_v3_explanation_input(build)
    request = build_provider_request(facts)

    contributions = build.analysis.strategy_analysis.decision.contributions
    for contribution in contributions:
        assert f"technical.contribution.{contribution.rule_id}" in request.allowed_fact_ids


def test_v3_provenance_names_the_crypto_v3_prompt_identity():
    """A stored v3 explanation must name the constraints it was generated
    under. It was previously attributed to the v1 identity while being sent
    a strictly larger constraint set."""
    from app.explanations.models import (
        CRYPTO_V3_EXPLANATION_PROMPT_VERSION,
        EXPLANATION_PROMPT_VERSION,
    )

    _, provenance = build_v3_explanation_input(_build())
    assert provenance.prompt_version == CRYPTO_V3_EXPLANATION_PROMPT_VERSION
    assert provenance.prompt_version != EXPLANATION_PROMPT_VERSION


def test_crypto_v3_service_request_matches_the_stored_provenance_identity():
    """Request and provenance must agree, or an audit cannot tell which
    prompt produced a stored answer."""
    facts, provenance = build_v3_explanation_input(_build())
    provider = CapturingProvider()
    asyncio.run(
        ExplanationService(provider, surface="CRYPTO_V3").explain_facts(
            facts=facts, provenance=provenance
        )
    )

    assert len(provider.calls) == 1
    assert provider.calls[0].prompt_version == provenance.prompt_version
    assert provider.calls[0].positioning_constraints == CRYPTO_V3_PROMPT_CONSTRAINTS
