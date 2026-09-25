"""A3B3 `POST /api/v1/explanations/{symbol}?timeframe=...` — fully
offline. Every test overrides the market-data/quote-service/clock
dependencies (as A3B1/A3B2 already require) *and* the explanation
provider-factory dependency; no test can reach a real Binance or Gemini
network path.
"""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.ai_failures import AiProviderFailureReason
from app.analysis import ReferenceQuote
from app.analysis.service import build_analysis_snapshot
from app.api.ai_dependencies import get_explanation_provider_factory
from app.api.analysis import get_clock, get_quote_service
from app.api.explanations import get_explanation_analysis_service
from app.api.market_data import get_service as get_market_data_service
from app.explanations.provider import ProviderError
from app.main import app

from .conftest import (
    REFERENCE_TIME,
    FakeExplanationProvider,
    StubAnalysisAcquirer,
    StubMarketDataService,
    StubQuoteService,
    broken_context_unavailable_build_result,
    make_available_explanation_response,
    make_candles,
    wavy_closes,
)

PATH = "/api/v1/explanations/BTCUSDT"


class _CountingFactory:
    def __init__(self, provider=None):
        self.calls = 0
        self._provider = provider

    def __call__(self):
        self.calls += 1
        return self._provider


class _ExplodingFactory:
    def __init__(self, marker: str):
        self._marker = marker
        self.calls = 0

    def __call__(self):
        self.calls += 1
        raise RuntimeError(f"provider construction exploded: {self._marker}")


def _use(
    *,
    market_data_service=None,
    quote_service=None,
    explanation_analysis_service=None,
    provider_factory=None,
    clock=None,
) -> TestClient:
    if market_data_service is not None:
        app.dependency_overrides[get_market_data_service] = lambda: market_data_service
    app.dependency_overrides[get_quote_service] = lambda: (
        quote_service if quote_service is not None else StubQuoteService(result=None)
    )
    app.dependency_overrides[get_clock] = lambda: (clock or (lambda: REFERENCE_TIME))
    if explanation_analysis_service is not None:
        app.dependency_overrides[get_explanation_analysis_service] = (
            lambda: explanation_analysis_service
        )
    app.dependency_overrides[get_explanation_provider_factory] = lambda: (
        provider_factory if provider_factory is not None else (lambda: None)
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _directional_build_result(symbol: str = "BTCUSDT"):
    """A real, directional, quote-backed `AnalysisBuildResult` -- reused
    by several success/alignment tests."""
    closes = [100.0 + 0.05 * i for i in range(140)]
    candles = make_candles(closes, symbol=symbol, start=REFERENCE_TIME - timedelta(hours=200))
    quote = ReferenceQuote(
        symbol=symbol, price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )
    return build_analysis_snapshot(candles, reference_quote=quote)


# --- success -----------------------------------------------------------


def test_available_explanation_returns_200_with_analysis_and_sections():
    build = _directional_build_result()
    fake = FakeExplanationProvider(response=make_available_explanation_response())
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis"] == build.analysis.model_dump(mode="json")
    ai = body["ai_explanation"]
    assert ai["status"] == "AVAILABLE"
    assert ai["reason_code"] is None
    assert ai["sections"] is not None
    assert ai["provider"] == "fake-provider"
    assert ai["model"] == "fake-model-v1"
    assert "failure_detail" not in ai
    provenance = ai["provenance"]
    assert provenance["symbol"] == build.candle.symbol
    assert provenance["timeframe"] == build.candle.timeframe
    from datetime import datetime

    assert datetime.fromisoformat(provenance["analysis_open_time"]) == build.candle.open_time
    assert datetime.fromisoformat(provenance["market_data_as_of"]) == build.market_data_as_of
    assert provenance["technical_bias"] == build.signal.direction.value
    assert fake.calls == 1
    assert fake.closed == 1


def test_explanation_schemas_never_declare_failure_detail():
    """`PublicExplanationResult`/`ExplanationHttpResponse` must never
    carry `failure_detail` -- unlike the accepted `ChartReviewResult`
    (A2's own model, reused directly as the chart-review response,
    which legitimately has a mechanically-restricted-literal
    `failure_detail`; this check is scoped to the Explanation schemas
    only)."""
    resp = TestClient(app).get("/openapi.json")
    schemas = resp.json()["components"]["schemas"]
    for name in ("PublicExplanationResult", "ExplanationHttpResponse"):
        assert name in schemas, f"missing schema {name}"
        assert "failure_detail" not in schemas[name].get("properties", {})


# --- no gemini config ----------------------------------------------------


def test_provider_factory_returning_none_degrades_to_provider_unavailable():
    build = _directional_build_result()
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: None,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis"] == build.analysis.model_dump(mode="json")
    ai = body["ai_explanation"]
    assert ai["status"] == "UNAVAILABLE"
    assert ai["reason_code"] == "PROVIDER_UNAVAILABLE"
    assert ai["sections"] is None


# --- provider factory throws ----------------------------------------------


def test_provider_factory_exception_degrades_gracefully_and_leaks_nothing():
    secret_marker = "sk-provider-factory-secret-001"
    build = _directional_build_result()
    factory = _ExplodingFactory(secret_marker)
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=factory,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert secret_marker not in resp.text
    body = resp.json()
    assert body["analysis"] == build.analysis.model_dump(mode="json")
    assert body["ai_explanation"]["status"] == "UNAVAILABLE"
    assert body["ai_explanation"]["reason_code"] == "PROVIDER_UNAVAILABLE"
    assert factory.calls == 1


# --- timeout / provider error / invalid / grounding -----------------------


def test_timeout_returns_200_with_timeout_status():
    build = _directional_build_result()
    fake = FakeExplanationProvider(raise_timeout=True)
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis"] == build.analysis.model_dump(mode="json")
    assert body["ai_explanation"]["status"] == "TIMEOUT"
    assert body["ai_explanation"]["reason_code"] == "TIMEOUT"
    assert fake.closed == 1


def test_provider_error_returns_200_and_leaks_nothing():
    secret_marker = "sk-provider-error-secret-002"
    build = _directional_build_result()
    fake = FakeExplanationProvider(provider_error=ProviderError(secret_marker, retryable=False))
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert secret_marker not in resp.text
    body = resp.json()
    assert body["ai_explanation"]["status"] == "PROVIDER_ERROR"
    assert body["ai_explanation"]["reason_code"] == "PROVIDER_ERROR"
    assert fake.closed == 1


def test_rate_limit_returns_sanitized_public_reason_and_keeps_analysis():
    build = _directional_build_result()
    fake = FakeExplanationProvider(
        provider_error=ProviderError(
            "raw quota body must not escape",
            retryable=False,
            reason=AiProviderFailureReason.RATE_LIMITED,
        )
    )
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    response = client.post(PATH, params={"timeframe": "H1"})
    body = response.json()
    assert response.status_code == 200
    assert body["analysis"] == build.analysis.model_dump(mode="json")
    assert body["ai_explanation"]["reason_code"] == "RATE_LIMITED"
    assert "quota" not in response.text


def test_invalid_response_returns_200_and_leaks_nothing():
    from app.explanations.models import ProviderResponse

    secret_marker = "sk-malicious-provider-output-002"
    build = _directional_build_result()
    fake = FakeExplanationProvider(
        response=ProviderResponse(
            provider="fake", model="fake-model", output={secret_marker: "unexpected"}
        )
    )
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert secret_marker not in resp.text
    body = resp.json()
    assert body["ai_explanation"]["status"] == "INVALID_RESPONSE"
    assert body["ai_explanation"]["reason_code"] == "INVALID_RESPONSE"
    assert body["ai_explanation"]["sections"] is None


def test_grounding_failure_unknown_fact_reference_returns_200():
    from app.explanations.models import ProviderResponse

    build = _directional_build_result()
    output = {
        "market_context": "context",
        "why_technical_bias_exists": "reason",
        "supporting_evidence": [{"statement": "s", "fact_refs": ["not.a.real.fact"]}],
        "contradicting_evidence": [{"statement": "c", "fact_refs": ["not.a.real.fact"]}],
        "risk_invalidation": "r",
        "what_would_change_interpretation": "w",
    }
    fake = FakeExplanationProvider(
        response=ProviderResponse(provider="fake", model="fake-model", output=output)
    )
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["ai_explanation"]["status"] == "GROUNDING_FAILURE"
    assert body["ai_explanation"]["reason_code"] == "GROUNDING_FAILURE"


# --- context unavailable --------------------------------------------------


def test_context_unavailable_preserves_deterministic_analysis_zero_provider_calls():
    broken = broken_context_unavailable_build_result()
    counting = _CountingFactory(provider=FakeExplanationProvider())
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=broken),
        provider_factory=counting,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis"] == broken.analysis.model_dump(mode="json")
    ai = body["ai_explanation"]
    assert ai["status"] == "UNAVAILABLE"
    assert ai["reason_code"] == "CONTEXT_UNAVAILABLE"
    assert ai["sections"] is None
    assert ai["provenance"] is None
    assert counting.calls == 0


# --- quote unavailable / real end-to-end -----------------------------------


def test_quote_unavailable_explanation_still_attempted_over_real_pipeline():
    candles = make_candles(wavy_closes(200), symbol="BTCUSDT", timeframe="H1")
    fake = FakeExplanationProvider(response=make_available_explanation_response())
    client = _use(
        market_data_service=StubMarketDataService(result=candles),
        quote_service=StubQuoteService(result=None),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis"]["risk_scenario"]["status"] == "UNAVAILABLE_NO_REFERENCE_ENTRY"
    assert body["ai_explanation"]["status"] in {"AVAILABLE", "GROUNDING_FAILURE"}


# --- trust boundary ------------------------------------------------------


def test_spoofed_query_params_and_body_never_alter_analysis_or_context():
    build = _directional_build_result()
    fake = FakeExplanationProvider(response=make_available_explanation_response())
    stub = StubAnalysisAcquirer(result=build)
    client = _use(explanation_analysis_service=stub, provider_factory=lambda: fake)
    resp = client.post(
        PATH,
        params={
            "timeframe": "H1",
            "current_price": "1",
            "reference_entry": "1",
            "technical_bias": "BUY",
            "signal_strength": "100",
            "confidence": "99",
            "provider": "fake-spoofed",
            "model": "fake-spoofed",
            "risk_version": "fake-spoofed",
        },
        json={
            "current_price": 1,
            "reference_entry": 1,
            "technical_bias": "BUY",
            "signal_strength": 100,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["analysis"] == build.analysis.model_dump(mode="json")
    assert body["ai_explanation"]["provider"] == "fake-provider"
    assert stub.calls == [{"symbol": "BTCUSDT", "timeframe": "H1"}]


# --- resource cleanup ------------------------------------------------------


def test_cleanup_exception_does_not_replace_a_valid_available_response():
    build = _directional_build_result()
    fake = FakeExplanationProvider(response=make_available_explanation_response())
    fake.close_should_raise = RuntimeError("sk-cleanup-secret-003")
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert "sk-cleanup-secret-003" not in resp.text
    assert resp.json()["ai_explanation"]["status"] == "AVAILABLE"
    assert fake.closed == 1


def test_cleanup_called_after_timeout_failure():
    build = _directional_build_result()
    fake = FakeExplanationProvider(raise_timeout=True)
    fake.close_should_raise = RuntimeError("boom")
    client = _use(
        explanation_analysis_service=StubAnalysisAcquirer(result=build),
        provider_factory=lambda: fake,
    )
    resp = client.post(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert fake.closed == 1


# --- deterministic error passthrough ---------------------------------------


def test_unsupported_symbol_returns_sanitized_error_before_any_provider_work():
    from app.market_data.errors import UnsupportedSymbol

    counting = _CountingFactory(provider=FakeExplanationProvider())
    client = _use(
        market_data_service=StubMarketDataService(error=UnsupportedSymbol("bad symbol")),
        provider_factory=counting,
    )
    resp = client.post("/api/v1/explanations/DOGEUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_SYMBOL"
    assert counting.calls == 0
