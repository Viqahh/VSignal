"""Manual, opt-in Gemini Chart Vision live smoke test for A2B.

NEVER run in normal CI and NEVER collected by pytest (lives outside
`tests/`, outside `testpaths`). MUST NOT be executed during implementation
— this script is prepared only; the first real invocation is a separately
authorized step after external code review.

Requires a real `GEMINI_API_KEY` in `services/engine/.env` (or the
environment). Accepts a local image path and runs it through the real
`ChartReviewService`, against one synthetic, deterministic, trusted
`ChartReviewContext` — used only for plumbing/reconciliation smoke, and
never described as live market data (no live Binance call is made).

Prints no API key, no raw image bytes, no base64, no raw SDK exception, and
no full raw provider response. On a non-AVAILABLE result, prints only the
safe service status and the fixed sanitized failure category. Extracted
free-form prose (`annotations`/`limitations`) is never printed in the
default output.

A PASS means `status == AVAILABLE`. The reconciliation `classification`
does NOT need to be `MATCH`, since the smoke uses a synthetic backend
context against a real, arbitrary screenshot.

Usage (after external review authorizes running this):
    cd services/engine
    GEMINI_API_KEY=... ./.venv/bin/python scripts/smoke_gemini_chart_review.py \\
        --image /path/to/chart.png \\
        --symbol BTCUSDT \\
        --timeframe H1
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.chart_review.context import build_chart_review_context
from app.chart_review.gemini import build_gemini_chart_vision_provider
from app.chart_review.gemini_config import GeminiChartSettings
from app.chart_review.image import (
    ALLOWED_CHART_IMAGE_MIME_TYPES,
    ChartImagePayload,
    build_chart_image_payload,
)
from app.chart_review.models import ChartReviewStatus, ChartVisionProviderResponse
from app.chart_review.prompt import ChartVisionProviderRequest
from app.chart_review.provider import ChartVisionProvider
from app.chart_review.service import ChartReviewService
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS
from app.signals.models import Contribution, Direction, SignalDecision

_OPEN_TIME = datetime(2024, 6, 1, tzinfo=UTC)

_MIME_BY_EXTENSION = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}


class _TokenUsageCapturingProvider:
    """A narrow diagnostic wrapper around a real `ChartVisionProvider`,
    used only by this opt-in smoke script — never in production/service
    code, never in `ChartReviewService`/`app.chart_review` itself.
    Delegates `generate()` unchanged and retains only safe, minimal
    metadata (`provider`/`model`/`token_usage`) from the single response
    this smoke script makes. Never retains the output dict, image bytes,
    base64, the request object, or the raw SDK interaction — nothing
    beyond three scalar fields ever survives past one `generate()` call.
    Production/provider concurrency semantics are unchanged: this wrapper
    holds no state that could leak between concurrent callers beyond the
    same last-call metadata any single-caller script already relies on."""

    def __init__(self, delegate: ChartVisionProvider) -> None:
        self._delegate = delegate
        self.last_provider: str | None = None
        self.last_model: str | None = None
        self.last_token_usage: int | None = None

    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse:
        response = await self._delegate.generate(request, payload)
        self.last_provider = response.provider
        self.last_model = response.model
        self.last_token_usage = response.token_usage
        return response

    async def aclose(self) -> None:
        await self._delegate.aclose()


def _synthetic_context(symbol: str, timeframe: str):
    """A trusted, synthetic authoritative context for reconciliation
    plumbing only — never live market data, never a live Binance call.
    The candle duration follows the canonical selected-timeframe duration
    (`app.market_data.symbols.TIMEFRAME_SECONDS`) rather than always
    assuming H1, so an M15/H4 smoke run still gets a correctly-sized
    synthetic candle."""
    timeframe_seconds = TIMEFRAME_SECONDS[timeframe]
    candle = Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=_OPEN_TIME,
        close_time=_OPEN_TIME + timedelta(seconds=timeframe_seconds) - timedelta(milliseconds=1),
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
        symbol=symbol,
        timeframe=timeframe,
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
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=_OPEN_TIME,
        direction=Direction.BUY,
        raw_score=5,
        technical_score=5,
        signal_strength=62,
        confidence=None,
        contributions=(Contribution(rule_id="TREND_FULL_BULL", score=3),),
        quality_reasons=(),
    )
    return build_chart_review_context(
        symbol=symbol,
        timeframe=timeframe,
        candle=candle,
        features=features,
        signal=signal,
        market_data_as_of=_OPEN_TIME + timedelta(minutes=1),
    )


def _mime_type_for(path: str) -> str:
    _, ext = os.path.splitext(path.lower())
    mime_type = _MIME_BY_EXTENSION.get(ext)
    if mime_type is None or mime_type not in ALLOWED_CHART_IMAGE_MIME_TYPES:
        raise SystemExit(
            f"unsupported image extension {ext!r}; allowed: "
            f"{sorted(_MIME_BY_EXTENSION)}"
        )
    return mime_type


def _validate_timeframe(timeframe: str) -> str:
    if timeframe not in TIMEFRAME_SECONDS:
        raise SystemExit(
            f"unsupported --timeframe {timeframe!r}; allowed: {sorted(TIMEFRAME_SECONDS)}"
        )
    return timeframe


async def _run(image_path: str, symbol: str, timeframe: str) -> str:
    settings = GeminiChartSettings()
    if settings.gemini_api_key is None:
        return "NOT_RUN_NO_KEY"

    real_provider = build_gemini_chart_vision_provider(settings)
    assert real_provider is not None
    # Diagnostic-only wrapper (this script only — never in production
    # service code) so this smoke can report the real token_usage without
    # any change to accepted A2A ChartReviewResult/AiChartReading/
    # ChartReviewService.
    provider = _TokenUsageCapturingProvider(real_provider)
    service = ChartReviewService(provider)

    mime_type = _mime_type_for(image_path)
    with open(image_path, "rb") as f:
        data = f.read()
    payload = build_chart_image_payload(data, mime_type=mime_type)

    context = _synthetic_context(symbol, timeframe)
    start = time.monotonic()
    try:
        result = await service.review(
            context, payload, user_selected_symbol=symbol, user_selected_timeframe=timeframe
        )
        elapsed_ms = (time.monotonic() - start) * 1000.0

        print(f"STATUS: {result.status.value}")
        print(f"ELAPSED_MS: {elapsed_ms:.1f}")

        if result.status != ChartReviewStatus.AVAILABLE:
            # `failure_detail` is already one of a small fixed, sanitized
            # set (see app.chart_review.models.FailureDetail) — safe to
            # print verbatim; never the raw provider/exception text it
            # could otherwise have carried.
            print(f"LIVE_SMOKE = FAIL (status={result.status.value})")
            print(f"FAILURE_CATEGORY: {result.failure_detail}")
            return "FAIL"

        reading = result.ai_chart_reading
        assert reading is not None
        print("LIVE_SMOKE = PASS")
        print(f"PROVIDER: {reading.provider}")
        print(f"MODEL: {reading.model}")
        print(f"TOKEN_USAGE: {provider.last_token_usage}")
        print(f"CLASSIFICATION: {result.classification.value if result.classification else None}")
        print(f"WARNINGS: {list(result.warnings)}")
        print(f"READABLE: {reading.reading.readable}")
        print(f"SYMBOL_PRESENT: {reading.reading.visible_symbol is not None}")
        print(f"TIMEFRAME_PRESENT: {reading.reading.visible_timeframe is not None}")
        print(f"TIMESTAMP_PRESENT: {reading.reading.visible_timestamp is not None}")
        print(f"CURRENT_PRICE_PRESENT: {reading.reading.visible_current_price is not None}")
        print(f"IMAGE_DIGEST_PREFIX: {payload.envelope.content_digest[:12]}")
        return "PASS"
    finally:
        await provider.aclose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True, help="Path to a local chart screenshot")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--timeframe", default="H1")
    args = parser.parse_args()
    timeframe = _validate_timeframe(args.timeframe)

    outcome = asyncio.run(_run(args.image, args.symbol, timeframe))
    if outcome == "NOT_RUN_NO_KEY":
        print("LIVE_SMOKE = NOT_RUN_NO_KEY (GEMINI_API_KEY not set; not fabricating one)")
    sys.exit(0 if outcome in ("PASS", "NOT_RUN_NO_KEY") else 1)


if __name__ == "__main__":
    main()
