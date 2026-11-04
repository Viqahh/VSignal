"""Synthetic, aligned Candle/FeatureRow/SignalDecision fixtures for A2A
chart-review tests. No network, no live provider — every provider used in
these tests is a deterministic fake.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from app.chart_review.context import (
    CROSS_ASSET_FEATURE_VERSION,
    STRATEGY_VERSIONS,
    ChartReviewCandle,
    ChartReviewContext,
    ChartReviewFeatureFacts,
    ChartReviewSignalFacts,
    build_chart_review_context,
)
from app.chart_review.image import ChartImageInput, ChartImagePayload, build_chart_image_payload
from app.chart_review.models import CHART_REVIEW_CONTEXT_VERSION, ChartVisionProviderResponse
from app.chart_review.prompt import ChartVisionProviderRequest
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.signals.models import Direction, SignalDecision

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
        contributions=(),
        quality_reasons=() if directional else ("SCORE_BELOW_BUY_SELL_THRESHOLD",),
    )
    data.update(overrides)
    return SignalDecision(**data)


def make_context(
    *,
    symbol: str = "BTCUSDT",
    timeframe: str = "H1",
    recent_candles: tuple[Candle, ...] = (),
    **overrides,
) -> ChartReviewContext:
    candle = overrides.pop("candle", make_candle(symbol=symbol, timeframe=timeframe))
    features = overrides.pop(
        "features", make_feature_row(symbol=symbol, timeframe=timeframe)
    )
    signal = overrides.pop("signal", make_signal(symbol=symbol, timeframe=timeframe))
    market_data_as_of = overrides.pop("market_data_as_of", MARKET_DATA_AS_OF)
    return build_chart_review_context(
        symbol=symbol,
        timeframe=timeframe,
        candle=candle,
        features=features,
        signal=signal,
        market_data_as_of=market_data_as_of,
        recent_candles=recent_candles,
        **overrides,
    )


def make_image_input(**overrides) -> ChartImageInput:
    data = dict(
        mime_type="image/png",
        byte_length=1024,
        content_digest="0" * 64,
    )
    data.update(overrides)
    return ChartImageInput(**data)


def make_image_payload(
    data: bytes = b"fake-chart-screenshot-bytes", **overrides
) -> ChartImagePayload:
    mime_type = overrides.pop("mime_type", "image/png")
    return build_chart_image_payload(data, mime_type=mime_type)


def run(coro):
    return asyncio.run(coro)


class FakeChartVisionResource:
    """Records every call's (request, payload); can be configured to
    return a fixed result or raise a fixed exception. Exposes the raw
    bytes it actually received so tests can prove the provider truly got
    the image content, not just its metadata envelope."""

    def __init__(
        self,
        *,
        result: ChartVisionProviderResponse | None = None,
        exc_factory=None,
        delay: float = 0.0,
    ) -> None:
        self._result = result
        self._exc_factory = exc_factory
        self._delay = delay
        self.calls: list[tuple[ChartVisionProviderRequest, ChartImagePayload]] = []
        self.received_bytes: list[bytes] = []

    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse:
        self.calls.append((request, payload))
        self.received_bytes.append(payload.data)
        if self._delay:
            await asyncio.sleep(self._delay)
        if self._exc_factory is not None:
            raise self._exc_factory()
        assert self._result is not None
        return self._result


def make_provider_response(output: dict[str, Any], **overrides) -> ChartVisionProviderResponse:
    data = dict(provider="FAKE", model="fake-vision-model-v1", output=output, token_usage=None)
    data.update(overrides)
    return ChartVisionProviderResponse(**data)


def readable_reading_payload(**overrides) -> dict[str, Any]:
    """A minimal, schema-conformant, readable chart-reading payload that
    reconciles as MATCH against `make_context()`'s default authoritative
    context."""
    payload: dict[str, Any] = {
        "readable": True,
        "visible_symbol": {"value": "BTCUSDT"},
        "visible_timeframe": {"value": "H1"},
        "visible_timestamp": {"value": OPEN_TIME.isoformat()},
        "visible_current_price": {"value": "100.5"},
        "visible_price_levels": [],
        "trend_structure": None,
        "support_candidates": [],
        "resistance_candidates": [],
        "visible_indicators": [],
        "annotations": [],
        "limitations": [],
    }
    payload.update(overrides)
    return payload


def make_market_context(symbol: str, timeframe: str) -> ChartReviewContext:
    """A `ChartReviewContext` for any canonical market, crypto or not.

    Built directly rather than through `build_chart_review_context_v2()` /
    `build_cross_asset_chart_review_context()` because the capability
    matrix exercises `reconcile()`, which consumes only the context. The
    two accepted projections have their own tests.
    """
    candle = ChartReviewCandle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=OPEN_TIME,
        close=Decimal("100.5"),
        provider="test",
    )
    return ChartReviewContext(
        context_version=CHART_REVIEW_CONTEXT_VERSION,
        selected_symbol=symbol,
        selected_timeframe=timeframe,
        candle=candle,
        features=ChartReviewFeatureFacts(feature_version=CROSS_ASSET_FEATURE_VERSION, atr14=1.0),
        signal=ChartReviewSignalFacts(
            strategy_version=STRATEGY_VERSIONS[next(iter(STRATEGY_VERSIONS))],
            direction=Direction.BUY,
            analysis_open_time=OPEN_TIME,
        ),
        market_data_as_of=MARKET_DATA_AS_OF,
        recent_candles=(candle,),
    )
