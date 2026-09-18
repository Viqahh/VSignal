"""Tests for the opt-in `scripts/smoke_gemini_chart_review.py` diagnostic
helpers: the `_TokenUsageCapturingProvider` wrapper (Finding 3), the
timeframe validator, and the synthetic candle duration fix. Fully offline
-- no live Gemini request, no real API key. This script lives outside
`tests/`/`testpaths` (like the smoke script itself), so it is loaded by
file path via `importlib` rather than a normal package import.
"""

from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path

import pytest

from app.chart_review.models import ChartVisionProviderResponse
from app.market_data.symbols import TIMEFRAME_SECONDS

_SCRIPT_PATH = (
    Path(__file__).resolve().parents[2] / "scripts" / "smoke_gemini_chart_review.py"
)


def _load_smoke_module():
    spec = importlib.util.spec_from_file_location("smoke_gemini_chart_review", _SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


smoke = _load_smoke_module()


def run(coro):
    return asyncio.run(coro)


class _FakeDelegateProvider:
    """A minimal fake `ChartVisionProvider` double for wrapping tests --
    records nothing beyond a fixed response and an aclose flag."""

    def __init__(self, response: ChartVisionProviderResponse) -> None:
        self._response = response
        self.aclose_called = False

    async def generate(self, request, payload):
        return self._response

    async def aclose(self) -> None:
        self.aclose_called = True


def _response(**overrides) -> ChartVisionProviderResponse:
    data = dict(provider="GEMINI", model="gemini-3.8-flash", output={}, token_usage=None)
    data.update(overrides)
    return ChartVisionProviderResponse(**data)


# --- _TokenUsageCapturingProvider -------------------------------------------


def test_wrapper_records_token_usage_from_delegate_response():
    delegate = _FakeDelegateProvider(_response(token_usage=555))
    wrapper = smoke._TokenUsageCapturingProvider(delegate)
    result = run(wrapper.generate(None, None))
    assert wrapper.last_token_usage == 555
    assert result.token_usage == 555


def test_wrapper_records_none_token_usage_when_unavailable():
    delegate = _FakeDelegateProvider(_response(token_usage=None))
    wrapper = smoke._TokenUsageCapturingProvider(delegate)
    run(wrapper.generate(None, None))
    assert wrapper.last_token_usage is None


def test_wrapper_records_provider_and_model_only():
    delegate = _FakeDelegateProvider(
        _response(provider="GEMINI", model="gemini-3.8-flash", token_usage=42)
    )
    wrapper = smoke._TokenUsageCapturingProvider(delegate)
    run(wrapper.generate(None, None))
    assert wrapper.last_provider == "GEMINI"
    assert wrapper.last_model == "gemini-3.8-flash"
    assert wrapper.last_token_usage == 42


def test_wrapper_retains_nothing_beyond_three_scalar_fields():
    delegate = _FakeDelegateProvider(
        _response(output={"readable": True, "secret": "should-not-be-retained"}, token_usage=7)
    )
    wrapper = smoke._TokenUsageCapturingProvider(delegate)
    run(wrapper.generate(None, None))
    public_attrs = {
        name
        for name in vars(wrapper)
        if not name.startswith("_")
    }
    assert public_attrs == {"last_provider", "last_model", "last_token_usage"}


def test_wrapper_delegates_generate_call_unchanged():
    expected = _response(token_usage=9)
    delegate = _FakeDelegateProvider(expected)
    wrapper = smoke._TokenUsageCapturingProvider(delegate)
    result = run(wrapper.generate(object(), object()))
    assert result is expected


def test_wrapper_aclose_closes_delegate():
    delegate = _FakeDelegateProvider(_response())
    wrapper = smoke._TokenUsageCapturingProvider(delegate)
    run(wrapper.aclose())
    assert delegate.aclose_called is True


# --- _validate_timeframe -----------------------------------------------------


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_validate_timeframe_accepts_supported_values(timeframe):
    assert smoke._validate_timeframe(timeframe) == timeframe


def test_validate_timeframe_rejects_unsupported_value():
    with pytest.raises(SystemExit):
        smoke._validate_timeframe("D1")


# --- synthetic candle duration (Finding 3) -----------------------------------


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_synthetic_context_candle_duration_matches_timeframe(timeframe):
    context = smoke._synthetic_context("BTCUSDT", timeframe)
    candle = context.candle
    expected_seconds = TIMEFRAME_SECONDS[timeframe]
    actual_seconds = (candle.close_time - candle.open_time).total_seconds()
    # close_time is inclusive-end (one millisecond before the next open).
    assert actual_seconds == pytest.approx(expected_seconds - 0.001)


def test_synthetic_context_candle_durations_are_distinct_per_timeframe():
    durations = {
        tf: (
            smoke._synthetic_context("BTCUSDT", tf).candle.close_time
            - smoke._synthetic_context("BTCUSDT", tf).candle.open_time
        )
        for tf in ("M15", "H1", "H4")
    }
    assert len(set(durations.values())) == 3
