"""Manual, opt-in Gemini live smoke test for A1B.

NEVER run in normal CI and NEVER collected by pytest (lives outside
`tests/`, outside `testpaths`). Requires a real `GEMINI_API_KEY` in the
environment. Uses a synthetic/trusted `AnalysisContext` only — no live
Binance call. Prints no secret and no full request payload; reports only
operational metadata (model, status, latency, token usage) plus a short,
safe explanation preview.

Usage:
    GEMINI_API_KEY=... ./.venv/bin/python scripts/smoke_gemini_explanation.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.explanations.context import build_analysis_context
from app.explanations.gemini import build_gemini_provider
from app.explanations.gemini_config import GeminiSettings
from app.explanations.models import ExplanationStatus
from app.explanations.service import ExplanationService
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.signals.models import Contribution, Direction, SignalDecision

_OPEN_TIME = datetime(2024, 6, 1, tzinfo=UTC)


def _synthetic_context():
    candle = Candle(
        symbol="BTCUSDT",
        timeframe="H1",
        open_time=_OPEN_TIME,
        close_time=_OPEN_TIME + timedelta(hours=1) - timedelta(milliseconds=1),
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100.5"),
        volume=Decimal("12.5"),
        quote_volume=Decimal("1250"),
        trade_count=10,
        is_closed=True,
        fetched_at=_OPEN_TIME + timedelta(days=1),
    )
    features = FeatureRow(
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        open_time=_OPEN_TIME,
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
    signal = SignalDecision(
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol="BTCUSDT",
        timeframe="H1",
        analysis_open_time=_OPEN_TIME,
        direction=Direction.BUY,
        raw_score=5,
        technical_score=5,
        signal_strength=62,
        confidence=None,
        contributions=(Contribution(rule_id="TREND_FULL_BULL", score=3),),
        quality_reasons=(),
    )
    return build_analysis_context(
        candle=candle,
        features=features,
        signal=signal,
        risk=None,
        market_data_as_of=_OPEN_TIME + timedelta(minutes=1),
    )


async def _run() -> str:
    settings = GeminiSettings()
    if settings.gemini_api_key is None:
        return "NOT_RUN_NO_KEY"

    provider = build_gemini_provider(settings)
    assert provider is not None
    service = ExplanationService(provider)

    context = _synthetic_context()
    start = time.monotonic()
    result = await service.explain(context)
    elapsed_ms = (time.monotonic() - start) * 1000.0

    try:
        if result.status != ExplanationStatus.AVAILABLE:
            # `failure_detail` can embed provider-generated text (e.g. an
            # unsupported claim's own sentence, verbatim from Gemini's
            # output) — never print it raw. Report only the status category
            # and a bounded length, never the content itself.
            detail_len = len(result.failure_detail) if result.failure_detail else 0
            print(f"LIVE_SMOKE = FAIL (status={result.status.value})")
            print(f"failure_detail_present: {detail_len > 0}")
            print(f"failure_detail_length: {detail_len}")
            return "FAIL"

        if result.provider != "GEMINI" or result.model != "gemini-3.8-flash":
            print(
                f"LIVE_SMOKE = FAIL (unexpected provider/model: "
                f"{result.provider}/{result.model})"
            )
            return "FAIL"

        preview = (result.sections.market_context or "")[:120]
        print("LIVE_SMOKE = PASS")
        print(f"model: {result.model}")
        print(f"status: {result.status.value}")
        print(f"latency_ms: {elapsed_ms:.1f}")
        print(f"token_usage: {result.token_usage}")
        print(f"explanation_preview: {preview!r}")
        return "PASS"
    finally:
        await provider.aclose()


def main() -> None:
    outcome = asyncio.run(_run())
    if outcome == "NOT_RUN_NO_KEY":
        print("LIVE_SMOKE = NOT_RUN_NO_KEY (GEMINI_API_KEY not set; not fabricating one)")
    sys.exit(0 if outcome in ("PASS", "NOT_RUN_NO_KEY") else 1)


if __name__ == "__main__":
    main()
