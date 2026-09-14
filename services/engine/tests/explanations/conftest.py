"""Synthetic, aligned Candle/FeatureRow/SignalDecision/RiskDecision fixtures
for A1A explanation-core tests. No network, no live provider — every
provider used in these tests is a deterministic fake.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from app.explanations.context import AnalysisContext, build_analysis_context
from app.explanations.models import ProviderResponse
from app.explanations.prompt import ExplanationProviderRequest
from app.explanations.provider import ProviderError
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.risk.models import RiskDecision, Target
from app.signals.models import Contribution, Direction, SignalDecision

OPEN_TIME = datetime(2024, 6, 1, tzinfo=UTC)
CLOSE_TIME = OPEN_TIME + timedelta(hours=1) - timedelta(milliseconds=1)
MARKET_DATA_AS_OF = OPEN_TIME + timedelta(minutes=1)


def make_candle(**overrides) -> Candle:
    data = dict(
        symbol="BTCUSDT",
        timeframe="H1",
        open_time=OPEN_TIME,
        close_time=CLOSE_TIME,
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100.5"),
        volume=Decimal("12.5"),
        quote_volume=Decimal("1250"),
        trade_count=10,
        is_closed=True,
        fetched_at=OPEN_TIME + timedelta(days=1),
    )
    data.update(overrides)
    return Candle(**data)


def make_feature_row(**overrides) -> FeatureRow:
    data = dict(
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        open_time=OPEN_TIME,
        ema20=100.0,
        ema50=99.0,
        ema100=98.0,
        ema20_slope=0.01,
        ema50_slope=0.01,
        close_vs_ema20=0.005,
        close_vs_ema50=0.015,
        close_vs_ema100=0.025,
        rsi14=62.0,
        atr14=1.0,
        atr14_pct=0.01,
        bb_middle20=100.0,
        bb_upper20_2=102.0,
        bb_lower20_2=98.0,
        bb_position20=0.6,
        bb_width20=0.04,
        return_volatility20=0.01,
        adx14=25.0,
        plus_di14=20.0,
        minus_di14=10.0,
        structure_high20=105.0,
        structure_low20=95.0,
        distance_to_structure_high20=0.05,
        distance_to_structure_low20=0.05,
        breakout_high20=False,
        breakdown_low20=False,
        volume_change_1=0.1,
        volume_zscore20=1.2,
        return_1=0.01,
        return_3=0.02,
        return_12=0.03,
        return_24h_equivalent=0.04,
        is_ready=True,
    )
    data.update(overrides)
    return FeatureRow(**data)


def make_signal(direction: Direction = Direction.BUY, **overrides) -> SignalDecision:
    directional = direction is not Direction.NO_TRADE
    data = dict(
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=OPEN_TIME,
        direction=direction,
        raw_score=5 if directional else 1,
        technical_score=5 if directional else 1,
        signal_strength=62 if directional else 12,
        confidence=None,
        contributions=(Contribution(rule_id="TREND_FULL_BULL", score=3),) if directional else (),
        quality_reasons=() if directional else ("SCORE_BELOW_BUY_SELL_THRESHOLD",),
    )
    data.update(overrides)
    return SignalDecision(**data)


def make_risk_decision(direction: Direction = Direction.BUY, **overrides) -> RiskDecision:
    data = dict(
        risk_version="risk-v0.1",
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=OPEN_TIME,
        style="DAY_TRADE",
        candidate_direction=direction,
        direction=direction,
        analysis_price=Decimal("100.5"),
        entry=Decimal("100.5"),
        atr14=Decimal("1.0"),
        structure_reference=Decimal("95.0"),
        structure_stop=Decimal("94.75"),
        minimum_stop=Decimal("99.25"),
        risk_distance=Decimal("1.25"),
        max_allowed_risk_distance=Decimal("3.0"),
        stop=Decimal("99.25"),
        targets=(
            Target(level=1, price=Decimal("103.0"), rr=2),
            Target(level=2, price=Decimal("104.25"), rr=3),
            Target(level=3, price=Decimal("105.5"), rr=4),
        ),
        horizon_bars=12,
        expires_at=OPEN_TIME + timedelta(hours=12),
        signal_strength=62,
        confidence=None,
        risk_reasons=(),
    )
    data.update(overrides)
    return RiskDecision(**data)


def make_context(
    *,
    direction: Direction = Direction.BUY,
    with_risk: bool = True,
    **context_overrides,
) -> AnalysisContext:
    candle = make_candle()
    features = make_feature_row()
    signal = make_signal(direction)

    risk = None
    entry_source = None
    entry_as_of = None
    if direction is not Direction.NO_TRADE and with_risk:
        risk = make_risk_decision(direction)
        entry_source = "BINANCE_SPOT_QUOTE"
        entry_as_of = MARKET_DATA_AS_OF

    kwargs = dict(
        candle=candle,
        features=features,
        signal=signal,
        risk=risk,
        entry_source=entry_source,
        entry_as_of=entry_as_of,
        market_data_as_of=MARKET_DATA_AS_OF,
    )
    kwargs.update(context_overrides)
    return build_analysis_context(**kwargs)


def valid_output_payload(fact_ids: tuple[str, ...]) -> dict:
    """A minimal, schema-conformant, fully-grounded raw provider payload.

    References real fact ids (e.g. "technical.bias") and mentions only the
    numeric technical score (5) which is always present as a grounded fact
    in these fixtures.
    """
    ref = "technical.bias" if "technical.bias" in fact_ids else fact_ids[0]
    return {
        "market_context": "The market is trading near its recent range on the H1 timeframe.",
        "why_technical_bias_exists": "The technical score of 5 reflects a bullish trend stack.",
        "supporting_evidence": [
            {"statement": "Technical Bias favors the upside.", "fact_refs": [ref]}
        ],
        "contradicting_evidence": [
            {"statement": "No significant contradicting evidence was found.", "fact_refs": [ref]}
        ],
        "risk_invalidation": "A close back below the stop level would invalidate this scenario.",
        "what_would_change_interpretation": (
            "A reversal in trend structure would change this reading."
        ),
        "limitations": ["This explanation covers only the supplied facts."],
    }


class FakeProvider:
    """A deterministic fake ``ExplanationProvider`` returning a fixed payload."""

    def __init__(
        self, output: dict, *, provider: str = "fake-provider", model: str = "fake-model-v1"
    ) -> None:
        self._output = output
        self._provider = provider
        self._model = model
        self.calls = 0

    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse:
        self.calls += 1
        return ProviderResponse(provider=self._provider, model=self._model, output=self._output)


class RaisingProvider:
    """A fake provider that raises a fixed exception every call."""

    def __init__(self, exc_factory) -> None:
        self._exc_factory = exc_factory
        self.calls = 0

    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse:
        self.calls += 1
        raise self._exc_factory()


class HangingProvider:
    """A fake provider that never returns within any reasonable timeout."""

    def __init__(self) -> None:
        self.calls = 0

    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse:
        self.calls += 1
        await asyncio.sleep(3600)
        raise AssertionError("unreachable")


class FlakyThenSucceedsProvider:
    """Raises a retryable ProviderError on the first call, succeeds after."""

    def __init__(self, output: dict) -> None:
        self._output = output
        self.calls = 0

    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse:
        self.calls += 1
        if self.calls == 1:
            raise ProviderError("transient failure", retryable=True)
        return ProviderResponse(
            provider="fake-provider", model="fake-model-v1", output=self._output
        )
