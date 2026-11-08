"""Exact grounded-explanation adapter for ``DecisionSupportAnalysisV3``."""

from __future__ import annotations

from app.multi_strategy.analysis import AnalysisBuildResultV3, DecisionSupportAnalysisV3

from .models import (
    CRYPTO_V3_EXPLANATION_PROMPT_VERSION,
    EXPLANATION_CONTRACT_VERSION,
    EXPLANATION_SCHEMA_VERSION,
    ExplanationProvenance,
    Fact,
    RiskContextStatus,
)

#: v0.4 adds per-rule contribution facts. Bumped because the fact
#: catalog composition changed, so a stored explanation stays
#: attributable to the exact fact set it was grounded against.
V3_ANALYSIS_CONTEXT_VERSION = "analysis-context-v0.4"


def build_v3_explanation_input(
    build: AnalysisBuildResultV3,
) -> tuple[tuple[Fact, ...], ExplanationProvenance]:
    """Project the authoritative v3 build into an explicit fact allowlist."""
    return build_v3_artifact_explanation_input(build.analysis)


def build_v3_artifact_explanation_input(
    analysis: DecisionSupportAnalysisV3,
) -> tuple[tuple[Fact, ...], ExplanationProvenance]:
    """Project an authenticated public v3 artifact without reacquiring data."""
    overview = analysis.market_overview
    strategy = analysis.strategy_analysis
    decision = strategy.decision
    risk = analysis.risk_scenario
    risk_decision = risk.decision
    facts: list[Fact] = []

    def add(fact_id: str, category: str, value: object) -> None:
        facts.append(Fact(fact_id=fact_id, category=category, value=str(value)))

    add("market.symbol", "market", overview.symbol)
    add("market.timeframe", "market", overview.timeframe)
    add("market.close", "market", overview.latest_closed_candle.close)
    add("market.provider", "market", overview.market_data_provider)
    add("market.observed_at", "market", overview.market_data_as_of.isoformat())
    add("analysis.trading_style", "analysis", analysis.trading_style.value)
    add("strategy.requested", "strategy", analysis.requested_strategy_family.value)
    add("strategy.selected", "strategy", analysis.selected_strategy_family.value)
    add("strategy.status", "strategy", strategy.status.value)

    if strategy.routing_audit is not None:
        add("routing.selection_reason", "routing", strategy.routing_audit.selection_reason.value)
        add("routing.news_status", "routing", strategy.routing_audit.news_status.value)
        if strategy.routing_audit.news_degradation_reason is not None:
            add(
                "routing.news_degradation_reason",
                "routing",
                strategy.routing_audit.news_degradation_reason,
            )

    if decision is not None:
        add("technical.direction", "technical", decision.direction.value)
        if decision.strategy_score is not None:
            add("technical.strategy_score", "technical", decision.strategy_score)
        if decision.signal_strength is not None:
            add("technical.signal_strength", "technical", decision.signal_strength)
        # Per-rule contributions, matching the v1 (`facts.py`) and historical
        # artifact (`artifacts.py`) catalogs, which have always carried them.
        # Without these the model has no authoritative fact for *which* rule
        # produced the score, so it can only restate the total -- every
        # rule-level sentence it might write would fail numeric grounding.
        # These scores are already public in the v3 artifact and are rendered
        # by the web client, so this exposes nothing new to the provider.
        for contribution in decision.contributions:
            add(
                f"technical.contribution.{contribution.rule_id}",
                "technical",
                contribution.score,
            )
        for index, reason in enumerate(decision.quality_reasons):
            add(f"technical.quality_note.{index}", "technical", reason)

    if strategy.news_evidence is not None:
        evidence = strategy.news_evidence
        add("news.status", "news", "AVAILABLE")
        add("news.source", "news", evidence.event.source)
        add("news.title", "news", evidence.event.title)
        add("news.published_at", "news", evidence.event.published_at.isoformat())
        if evidence.reaction_anchor_close_time is not None:
            add(
                "news.reaction_anchor_close_time",
                "news",
                evidence.reaction_anchor_close_time.isoformat(),
            )
        if evidence.news_reaction_return is not None:
            add("news.reaction_return", "news", evidence.news_reaction_return)
    elif strategy.unavailable_reason is not None:
        add("news.status", "news", strategy.unavailable_reason)

    add("risk.status", "risk", risk.status.value)
    if risk_decision is not None:
        add("risk.final_direction", "risk", risk_decision.direction.value)
        for fact_id, value in (
            ("risk.entry", risk.reference_entry),
            ("risk.stop", risk_decision.stop),
        ):
            if value is not None:
                add(fact_id, "risk", value)
        target = next((item for item in risk_decision.targets if item.level == 1), None)
        if target is not None:
            add("risk.target.1", "risk", target.price)
        for index, reason in enumerate(risk_decision.risk_reasons):
            add(f"risk.reason.{index}", "risk", reason)

    technical_bias = decision.direction.value if decision is not None else "UNAVAILABLE"
    risk_status = {
        "AVAILABLE": RiskContextStatus.AVAILABLE,
        "UNAVAILABLE_NO_REFERENCE_ENTRY": RiskContextStatus.UNAVAILABLE_NO_REFERENCE_ENTRY,
        "UNAVAILABLE_STRATEGY": RiskContextStatus.UNAVAILABLE_STRATEGY,
    }[risk.status.value]
    provenance = ExplanationProvenance(
        context_version=V3_ANALYSIS_CONTEXT_VERSION,
        contract_version=EXPLANATION_CONTRACT_VERSION,
        prompt_version=CRYPTO_V3_EXPLANATION_PROMPT_VERSION,
        schema_version=EXPLANATION_SCHEMA_VERSION,
        symbol=overview.symbol,
        timeframe=overview.timeframe,
        analysis_open_time=overview.latest_closed_candle.open_time,
        market_data_as_of=overview.market_data_as_of,
        market_data_provider=overview.market_data_provider,
        technical_bias=technical_bias,
        strategy_version=analysis.versions.strategy_version,
        feature_version=analysis.versions.feature_version,
        risk_version=analysis.versions.risk_version,
        risk_status=risk_status,
    )
    return tuple(facts), provenance
