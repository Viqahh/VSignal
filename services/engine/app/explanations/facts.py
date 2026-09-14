"""Explicit, versioned, deterministically-ordered fact catalog built from an
``AnalysisContext``.

Arbitrary Pydantic objects are never dumped into the provider prompt — only
facts built here, from this explicit allowlist, ever reach a provider. There
is no path from ``services/engine/research/`` into this module: it imports
only ``.context`` and ``.models``.
"""

from __future__ import annotations

from .context import AnalysisContext
from .models import Fact, RiskContextStatus

#: (fact_id, FeatureRow attribute) — numeric, warm-up-able fields only.
_FEATURE_FACTS: tuple[tuple[str, str], ...] = (
    ("feature.ema20", "ema20"),
    ("feature.ema50", "ema50"),
    ("feature.ema100", "ema100"),
    ("feature.rsi14", "rsi14"),
    ("feature.atr14", "atr14"),
    ("feature.adx14", "adx14"),
    ("feature.plus_di14", "plus_di14"),
    ("feature.minus_di14", "minus_di14"),
    ("feature.bb_position20", "bb_position20"),
    ("feature.bb_width20", "bb_width20"),
    ("feature.volume_zscore20", "volume_zscore20"),
    ("feature.return_1", "return_1"),
    ("feature.return_3", "return_3"),
    ("feature.return_12", "return_12"),
    ("feature.return_24h_equivalent", "return_24h_equivalent"),
)

#: (fact_id, FeatureRow attribute) — boolean fields.
_FEATURE_BOOL_FACTS: tuple[tuple[str, str], ...] = (
    ("feature.breakout_high20", "breakout_high20"),
    ("feature.breakdown_low20", "breakdown_low20"),
)


def build_fact_catalog(context: AnalysisContext) -> tuple[Fact, ...]:
    facts: list[Fact] = []

    def add(fact_id: str, category: str, value: object) -> None:
        facts.append(Fact(fact_id=fact_id, category=category, value=str(value)))

    candle = context.candle
    add("market.symbol", "market", candle.symbol)
    add("market.timeframe", "market", candle.timeframe)
    add("market.close", "market", candle.close)
    add("market.high", "market", candle.high)
    add("market.low", "market", candle.low)
    add("market.volume", "market", candle.volume)

    features = context.features
    for fact_id, attr in _FEATURE_FACTS:
        value = getattr(features, attr)
        if value is not None:
            add(fact_id, "feature", value)
    for fact_id, attr in _FEATURE_BOOL_FACTS:
        add(fact_id, "feature", str(getattr(features, attr)).lower())

    signal = context.signal
    add("technical.bias", "technical", signal.direction.value)
    if signal.technical_score is not None:
        add("technical.score", "technical", signal.technical_score)
    if signal.signal_strength is not None:
        add("technical.signal_strength", "technical", signal.signal_strength)
    for contribution in signal.contributions:
        add(f"technical.contribution.{contribution.rule_id}", "technical", contribution.score)
    for index, reason in enumerate(signal.quality_reasons):
        add(f"technical.quality_note.{index}", "technical", reason)

    risk = context.risk
    add("risk.status", "risk", risk.status.value)
    if risk.status is RiskContextStatus.AVAILABLE:
        add("risk.reference_entry", "risk", risk.reference_entry)
        if risk.stop is not None:
            add("risk.stop", "risk", risk.stop)
        for target in risk.targets:
            add(f"risk.target.{target.level}", "risk", target.price)

    return tuple(facts)
