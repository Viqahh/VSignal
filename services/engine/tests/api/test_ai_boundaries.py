"""A3B3 structural/network-safety boundaries.

No A3B3 file may import research/persistence/DB modules. No automated
test may reach a real Binance/Gemini network path — every `TestClient`
test overrides both AI provider-factory dependencies (in addition to the
existing A3B1/A3B2 market-data/quote-service overrides), and
`GET /api/v1/analysis/{symbol}` must remain completely unaffected by
A3B3's existence.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.ai_dependencies import (
    get_chart_vision_provider_factory,
    get_explanation_provider_factory,
)
from app.api.analysis import get_clock, get_quote_service
from app.api.chart_review import get_chart_review_analysis_service
from app.api.explanations import get_explanation_analysis_service
from app.api.market_data import get_service as get_market_data_service
from app.main import app

from .conftest import REFERENCE_TIME, StubMarketDataService

_A3B3_MODULES = (
    "ai_models.py",
    "ai_dependencies.py",
    "ai_service.py",
    "explanations.py",
    "chart_review.py",
    "chart_upload.py",
    "errors.py",
)

_FORBIDDEN_ROOTS = {
    "sqlalchemy",
    "alembic",
    "asyncpg",
    "psycopg",
    "psycopg2",
    "research",
    "ml_model",
    "ml_economic_target",
    "r2_dataset",
    "r2_model",
}


def _module_source(name: str) -> str:
    import app.api as api_pkg

    return (Path(api_pkg.__file__).parent / name).read_text()


def test_no_forbidden_imports_in_a3b3_modules():
    for name in _A3B3_MODULES:
        tree = ast.parse(_module_source(name))
        roots: set[str] = set()
        modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
                modules.add(node.module)
        assert not roots & _FORBIDDEN_ROOTS, f"{name} imports forbidden root(s)"
        offending = {
            m for m in modules if m == "app.persistence" or m.startswith("app.persistence.")
        }
        assert not offending, f"{name} imports app.persistence: {offending}"


def test_no_client_facing_request_dto_accepts_authoritative_fields():
    """No A3B3 module defines a pydantic model/class whose field names
    include any authoritative fact a client must never author."""
    forbidden_fields = {
        "current_price",
        "reference_entry",
        "quote_price",
        "quote_timestamp",
        "quote_source",
        "feature_row",
        "technical_score",
        "signal_strength",
        "technical_bias",
        "risk_decision",
        "entry",
        "stop",
        "targets",
        "feature_version",
        "strategy_version",
        "risk_version",
    }
    for name in ("ai_models.py", "explanations.py", "chart_review.py", "chart_upload.py"):
        tree = ast.parse(_module_source(name))
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                        assert item.target.id not in forbidden_fields, (
                            f"{name}::{node.name} defines forbidden authoritative "
                            f"field {item.target.id!r}"
                        )


def _use_ai(
    *,
    market_data_service=None,
    quote_service=None,
    explanation_analysis_service=None,
    chart_analysis_service=None,
    explanation_provider_factory=None,
    chart_vision_provider_factory=None,
    clock=None,
) -> TestClient:
    if market_data_service is not None:
        app.dependency_overrides[get_market_data_service] = lambda: market_data_service
    app.dependency_overrides[get_clock] = lambda: (clock or (lambda: REFERENCE_TIME))
    from .conftest import StubQuoteService

    app.dependency_overrides[get_quote_service] = lambda: (
        quote_service if quote_service is not None else StubQuoteService(result=None)
    )
    if explanation_analysis_service is not None:
        app.dependency_overrides[get_explanation_analysis_service] = (
            lambda: explanation_analysis_service
        )
    if chart_analysis_service is not None:
        app.dependency_overrides[get_chart_review_analysis_service] = (
            lambda: chart_analysis_service
        )
    app.dependency_overrides[get_explanation_provider_factory] = lambda: (
        explanation_provider_factory if explanation_provider_factory is not None else (lambda: None)
    )
    app.dependency_overrides[get_chart_vision_provider_factory] = lambda: (
        chart_vision_provider_factory
        if chart_vision_provider_factory is not None
        else (lambda: None)
    )
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def test_no_test_can_reach_real_gemini_or_binance_providers():
    """Structural guard: every request the focused A3B3 suite makes has
    both AI provider-factory dependencies (plus the existing market-data/
    quote-service dependencies) overridden."""
    client = _use_ai(market_data_service=StubMarketDataService(result=[]))
    assert get_explanation_provider_factory in app.dependency_overrides
    assert get_chart_vision_provider_factory in app.dependency_overrides
    assert get_quote_service in app.dependency_overrides
    assert get_market_data_service in app.dependency_overrides
    client.post("/api/v1/explanations/BTCUSDT", params={"timeframe": "H1"})


def test_get_analysis_unaffected_by_exploding_ai_provider_factories():
    """`GET /api/v1/analysis/{symbol}` must remain exactly the
    deterministic A3B1/A3B2 endpoint: it never even resolves the A3B3
    provider-factory dependencies, so wiring them to explode if called
    proves they are never touched."""
    from .conftest import make_candles, wavy_closes

    def _exploding_explanation_factory():
        raise AssertionError("GET /analysis must never construct an explanation provider")

    def _exploding_chart_factory():
        raise AssertionError("GET /analysis must never construct a chart-vision provider")

    candles = make_candles(wavy_closes(200), symbol="BTCUSDT", timeframe="H1")
    client = _use_ai(
        market_data_service=StubMarketDataService(result=candles),
        explanation_provider_factory=_exploding_explanation_factory,
        chart_vision_provider_factory=_exploding_chart_factory,
    )
    resp = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert "ai_explanation" not in resp.json()


def test_all_four_routes_present_with_expected_methods_and_response_models():
    client = TestClient(app)
    spec = client.get("/openapi.json").json()
    paths = spec["paths"]
    assert set(paths["/api/v1/analysis/{symbol}"]) == {"get"}
    assert set(paths["/api/v1/explanations/{symbol}"]) == {"post"}
    assert set(paths["/api/v1/chart-review/{symbol}"]) == {"post"}
    assert set(paths["/api/v1/market-data/{symbol}/candles"]) == {"get"}
    assert "requestBody" not in paths["/api/v1/explanations/{symbol}"]["post"]
    chart_body = paths["/api/v1/chart-review/{symbol}"]["post"]["requestBody"]
    assert set(chart_body["content"]) == {"image/png", "image/jpeg", "image/webp"}
    for media in chart_body["content"].values():
        assert media["schema"] == {"type": "string", "format": "binary"}
