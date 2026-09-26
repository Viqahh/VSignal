"""Explicit fact projections from already-produced public artifacts."""

from __future__ import annotations

from app.analysis.models import DecisionSupportAnalysis

from .facts import _FEATURE_BOOL_FACTS, _FEATURE_FACTS
from .models import (
    ANALYSIS_CONTEXT_VERSION,
    EXPLANATION_CONTRACT_VERSION,
    EXPLANATION_PROMPT_VERSION,
    EXPLANATION_SCHEMA_VERSION,
    ExplanationProvenance,
    Fact,
    RiskContextStatus,
)


def build_analysis_artifact_explanation_input(
    analysis: DecisionSupportAnalysis,
) -> tuple[tuple[Fact, ...], ExplanationProvenance]:
    """Project only fields authenticated by an explanation snapshot token."""
    overview = analysis.market_overview
    candle = overview.latest_closed_candle
    technical = analysis.technical_analysis
    risk = analysis.risk_scenario
    facts: list[Fact] = []

    def add(fact_id: str, category: str, value: object) -> None:
        facts.append(Fact(fact_id=fact_id, category=category, value=str(value)))

    for fact_id, value in (
        ("market.symbol", candle.symbol),
        ("market.timeframe", candle.timeframe),
        ("market.close", candle.close),
        ("market.high", candle.high),
        ("market.low", candle.low),
        ("market.volume", candle.volume),
    ):
        add(fact_id, "market", value)
    for fact_id, attribute in _FEATURE_FACTS:
        value = getattr(overview.features, attribute)
        if value is not None:
            add(fact_id, "feature", value)
    for fact_id, attribute in _FEATURE_BOOL_FACTS:
        add(fact_id, "feature", str(getattr(overview.features, attribute)).lower())
    add("technical.bias", "technical", technical.technical_bias.value)
    if technical.technical_score is not None:
        add("technical.score", "technical", technical.technical_score)
    if technical.signal_strength is not None:
        add("technical.signal_strength", "technical", technical.signal_strength)
    for contribution in technical.contributions:
        add(f"technical.contribution.{contribution.rule_id}", "technical", contribution.score)
    for index, reason in enumerate(technical.quality_notes):
        add(f"technical.quality_note.{index}", "technical", reason)
    add("risk.status", "risk", risk.status.value)
    if risk.status.value == "AVAILABLE" and risk.decision is not None:
        add("risk.reference_entry", "risk", risk.reference_entry)
        if risk.decision.stop is not None:
            add("risk.stop", "risk", risk.decision.stop)
        for target in risk.decision.targets:
            add(f"risk.target.{target.level}", "risk", target.price)

    provenance = ExplanationProvenance(
        context_version=ANALYSIS_CONTEXT_VERSION,
        contract_version=EXPLANATION_CONTRACT_VERSION,
        prompt_version=EXPLANATION_PROMPT_VERSION,
        schema_version=EXPLANATION_SCHEMA_VERSION,
        symbol=overview.symbol,
        timeframe=overview.timeframe,
        analysis_open_time=candle.open_time,
        market_data_as_of=overview.market_data_as_of,
        market_data_provider=overview.market_data_provider,
        technical_bias=technical.technical_bias.value,
        strategy_version=analysis.versions.strategy_version,
        feature_version=analysis.versions.feature_version,
        risk_version=analysis.versions.risk_version,
        risk_status=(
            RiskContextStatus.AVAILABLE
            if risk.status.value == "AVAILABLE"
            else RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY
        ),
    )
    return tuple(facts), provenance
