from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.ai_dependencies import get_explanation_provider_factory
from app.api.cross_asset_analysis import get_clock, get_gateway
from app.cross_asset.providers import CrossAssetCandle, CrossAssetProviderId
from app.cross_asset.quotes import ReferenceSeriesPoint
from app.explanations.models import ProviderResponse
from app.history.models import HistoryArtifactType, validate_artifact
from app.main import app

NOW = datetime(2026, 9, 23, 12, tzinfo=UTC)


def _candles() -> tuple[CrossAssetCandle, ...]:
    start = NOW - timedelta(minutes=15 * 61)
    return tuple(
        CrossAssetCandle(
            provider=CrossAssetProviderId.TWELVE_DATA,
            instrument="EURUSD",
            asset_class="FOREX",
            timeframe="M15",
            open_time=start + timedelta(minutes=15 * index),
            open=Decimal("1.10") + Decimal("0.001") * index,
            high=Decimal("1.103") + Decimal("0.001") * index,
            low=Decimal("1.099") + Decimal("0.001") * index,
            close=Decimal("1.102") + Decimal("0.001") * index,
            volume=None,
            is_closed=True,
        )
        for index in range(60)
    )


class Gateway:
    def __init__(self) -> None:
        self.calls = 0

    def fetch(self, *_args, **_kwargs):
        self.calls += 1
        return _candles()


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _client(gateway: Gateway, provider_factory=lambda: None) -> TestClient:
    app.dependency_overrides[get_gateway] = lambda: gateway
    app.dependency_overrides[get_clock] = lambda: lambda: NOW
    app.dependency_overrides[get_explanation_provider_factory] = lambda: provider_factory
    return TestClient(app, raise_server_exceptions=False)


def test_supported_analysis_uses_dedicated_cross_asset_boundary() -> None:
    gateway = Gateway()
    response = _client(gateway).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": "EURUSD",
            "timeframe": "M15",
            "style": "DAY_TRADE",
            "strategy": "TREND_FOLLOWING",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["instrument"] == "EURUSD"
    assert body["data_shape"] == "OHLC"
    assert body["direction"] == "BUY"
    assert body["confidence"] is None
    assert gateway.calls == 1


def test_silver_daily_reference_runs_and_remains_an_exact_history_artifact() -> None:
    class SilverGateway(Gateway):
        def fetch(self, *_args, **_kwargs):
            self.calls += 1
            start = NOW.date() - timedelta(days=59)
            return tuple(
                ReferenceSeriesPoint(
                    provider="ALPHA_VANTAGE",
                    instrument="XAGUSD",
                    observed_on=start + timedelta(days=index),
                    value=Decimal("25") + Decimal("0.1") * index,
                )
                for index in range(60)
            )

    gateway = SilverGateway()
    response = _client(gateway).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": "XAGUSD",
            "timeframe": None,
            "style": "SWING",
            "strategy": "AUTO",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["instrument"] == "XAGUSD"
    assert body["data_shape"] == "DAILY_REFERENCE"
    assert body["timeframe"] is None
    assert body["provider"] == "ALPHA_VANTAGE"
    assert body["capability_provenance"]["verified_in"] == "D163D"
    replay = validate_artifact(HistoryArtifactType.CROSS_ASSET_ANALYSIS, body)
    assert replay.model_dump(mode="json") == body
    assert gateway.calls == 1


def test_endpoint_wires_validated_ai_explanation_after_deterministic_success() -> None:
    class Provider:
        async def generate(self, _request):
            return ProviderResponse(
                provider="GEMINI",
                model="test",
                output={
                    "market_context": "The supplied market state is TRENDING_UP.",
                    "why_technical_bias_exists": "The deterministic direction is BUY.",
                    "supporting_evidence": [
                        {
                            "statement": "The indicator bias is BULLISH.",
                            "fact_refs": ["indicator_0_bias"],
                        }
                    ],
                    "contradicting_evidence": [
                        {
                            "statement": "No supplied contradiction changes the direction.",
                            "fact_refs": ["direction"],
                        }
                    ],
                    "risk_invalidation": "Use only the supplied stop loss.",
                    "what_would_change_interpretation": (
                        "A different deterministic direction would change it."
                    ),
                    "limitations": ["This explains only supplied technical facts."],
                },
            )

        async def aclose(self):
            pass

    response = _client(Gateway(), provider_factory=Provider).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": "EURUSD",
            "timeframe": "M15",
            "style": "DAY_TRADE",
            "strategy": "TREND_FOLLOWING",
        },
    )
    assert response.status_code == 200
    assert response.json()["explanation"]["status"] == "GENERATED"


def test_stale_data_never_constructs_ai_or_returns_signed_artifact() -> None:
    class StaleGateway(Gateway):
        def fetch(self, *_args, **_kwargs):
            self.calls += 1
            return tuple(
                row.model_copy(update={"open_time": row.open_time - timedelta(days=4)})
                for row in _candles()
            )

    constructions = 0

    def provider_factory():
        nonlocal constructions
        constructions += 1
        return None

    response = _client(StaleGateway(), provider_factory=provider_factory).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": "EURUSD",
            "timeframe": "M15",
            "style": "DAY_TRADE",
            "strategy": "AUTO",
        },
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "CROSS_ASSET_STALE_DATA"
    assert response.headers.get("X-VSignal-History-Capture") is None
    assert constructions == 0


def test_arbitrary_provider_ticker_is_not_accepted() -> None:
    gateway = Gateway()
    response = _client(gateway).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": "EURUSD",
            "timeframe": "M15",
            "style": "DAY_TRADE",
            "strategy": "AUTO",
            "provider_ticker": "EVIL/USD",
        },
    )
    assert response.status_code == 422
    assert gateway.calls == 0


@pytest.mark.parametrize("instrument", ["NDX", "DAX40"])
def test_unsupported_market_returns_stable_typed_error_without_provider_call(
    instrument: str,
) -> None:
    gateway = Gateway()
    response = _client(gateway).post(
        "/api/v1/cross-assets/analysis",
        json={
            "instrument": instrument,
            "timeframe": "M15" if instrument == "XAGUSD" else "D1",
            "style": "DAY_TRADE" if instrument == "XAGUSD" else "SWING",
            "strategy": "AUTO",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "CROSS_ASSET_ANALYSIS_UNAVAILABLE"
    assert gateway.calls == 0
