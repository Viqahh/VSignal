"""A3B1: deterministic Decision-Support Analysis HTTP boundary.

``GET /api/v1/analysis/{symbol}?timeframe=H1`` — fully offline. Every
test overrides the `MarketDataService` dependency (a `StubMarketDataService`
or a real `MarketDataService` wired to a fake `WavyKlineProvider`) and/or
the injectable clock dependency; none makes a real network call.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.analysis import DECISION_SUPPORT_ANALYSIS_VERSION, build_analysis_snapshot
from app.api.analysis import get_clock
from app.api.analysis_service import _HISTORY_MARGIN_BARS, ANALYSIS_HISTORY_BARS
from app.features import FEATURE_VERSION
from app.main import app
from app.market_data.errors import (
    MarketDataInvalid,
    MarketDataUnavailable,
    ProviderRateLimited,
)
from app.market_data.service import MarketDataService
from app.market_data.symbols import TIMEFRAME_SECONDS
from app.risk import RISK_VERSION
from app.signals import STRATEGY_VERSION

from .conftest import (
    REFERENCE_TIME,
    StubMarketDataService,
    WavyKlineProvider,
    make_candles,
    wavy_closes,
)

PATH = "/api/v1/analysis/BTCUSDT"


def _use(*, market_data_service=None, clock=None) -> TestClient:
    from app.api.market_data import get_service

    if market_data_service is not None:
        app.dependency_overrides[get_service] = lambda: market_data_service
    app.dependency_overrides[get_clock] = lambda: (clock or (lambda: REFERENCE_TIME))
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


def _ready_candles(symbol="BTCUSDT", timeframe="H1", n=200):
    return make_candles(wavy_closes(n), symbol=symbol, timeframe=timeframe)


# --- route contract ----------------------------------------------------


def test_success_returns_valid_decision_support_analysis_shape():
    client = _use(market_data_service=StubMarketDataService(result=_ready_candles()))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["contract_version"] == DECISION_SUPPORT_ANALYSIS_VERSION
    assert set(body["market_overview"]) >= {
        "symbol", "timeframe", "latest_closed_candle", "features",
        "market_data_as_of", "market_data_provider",
    }
    assert set(body["technical_analysis"]) >= {
        "technical_bias", "technical_score", "signal_strength",
        "contributions", "quality_notes",
    }
    assert set(body["risk_scenario"]) >= {
        "status", "analysis_price", "reference_entry", "entry_source",
        "entry_as_of", "decision",
    }
    assert set(body["versions"]) >= {
        "contract_version", "feature_version", "strategy_version", "risk_version",
    }


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT"])
@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_supported_symbol_timeframe_combinations_pass(symbol, timeframe):
    candles = _ready_candles(symbol=symbol, timeframe=timeframe)
    client = _use(market_data_service=StubMarketDataService(result=candles))
    resp = client.get(f"/api/v1/analysis/{symbol}", params={"timeframe": timeframe})
    assert resp.status_code == 200
    assert resp.json()["market_overview"]["symbol"] == symbol
    assert resp.json()["market_overview"]["timeframe"] == timeframe


def test_invalid_symbol_returns_sanitized_stable_error():
    # Symbol validation is delegated to MarketDataService.get_candles
    # (app.market_data.symbols.validate_symbol) -- a StubMarketDataService
    # stands in only for the network boundary, raising the same error type
    # the real MarketDataService would raise for an unsupported symbol.
    from app.market_data.errors import UnsupportedSymbol

    client = _use(market_data_service=StubMarketDataService(error=UnsupportedSymbol("bad symbol")))
    resp = client.get("/api/v1/analysis/DOGEUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_SYMBOL"
    assert "Traceback" not in resp.text


def test_invalid_timeframe_returns_sanitized_stable_error():
    # AnalysisHttpService validates the timeframe itself (to compute the
    # acquisition window) before ever calling MarketDataService.
    client = _use(market_data_service=StubMarketDataService(result=[]))
    resp = client.get(PATH, params={"timeframe": "5m"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_TIMEFRAME"
    assert "Traceback" not in resp.text


def test_missing_timeframe_is_422():
    client = _use(market_data_service=StubMarketDataService(result=[]))
    resp = client.get(PATH)
    assert resp.status_code == 422


def test_extra_client_supplied_fields_are_ignored_not_trusted():
    """No body/client-authored analysis payload is required or trusted —
    extra query params that look like authoritative facts are simply
    ignored; the response is still derived only from server-owned
    candles."""
    stub = StubMarketDataService(result=_ready_candles())
    client = _use(market_data_service=stub)
    resp = client.get(
        PATH,
        params={
            "timeframe": "H1",
            "technical_score": 999,
            "signal_strength": 100,
            "current_price": "1",
            "risk_entry": "1",
        },
    )
    assert resp.status_code == 200
    # The extra params never reached AnalysisHttpService/MarketDataService.
    assert set(stub.calls[0]) == {"symbol", "timeframe", "start", "end", "reference_time"}
    assert resp.json()["technical_analysis"]["technical_score"] != 999
    assert resp.json()["technical_analysis"]["signal_strength"] != 100


# --- server-owned acquisition -------------------------------------------


def test_market_data_service_is_called_not_feature_engine_directly():
    stub = StubMarketDataService(result=_ready_candles())
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert len(stub.calls) == 1
    assert stub.calls[0]["symbol"] == "BTCUSDT"
    assert stub.calls[0]["timeframe"] == "H1"


def test_fixed_clock_determines_acquisition_range():
    stub = StubMarketDataService(result=_ready_candles())
    fixed = REFERENCE_TIME
    client = _use(market_data_service=stub, clock=lambda: fixed)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    call = stub.calls[0]
    assert call["end"] == fixed
    assert call["reference_time"] == fixed
    total_bars = ANALYSIS_HISTORY_BARS + _HISTORY_MARGIN_BARS
    assert call["start"] == fixed - timedelta(seconds=TIMEFRAME_SECONDS["H1"] * total_bars)


def test_enough_history_is_requested():
    stub = StubMarketDataService(result=_ready_candles())
    client = _use(market_data_service=stub, clock=lambda: REFERENCE_TIME)
    client.get(PATH, params={"timeframe": "M15"})
    call = stub.calls[0]
    span_seconds = (call["end"] - call["start"]).total_seconds()
    requested_bars = span_seconds / TIMEFRAME_SECONDS["M15"]
    assert requested_bars >= ANALYSIS_HISTORY_BARS


def test_only_closed_candles_reach_a3a():
    """`WavyKlineProvider(extra_forming_bar=True)` deliberately returns
    one extra kline row starting exactly at `end_ms` (the reference
    time) -- simulating a currently-forming candle a live exchange could
    still include in that range. `MarketDataService.filter_closed()`
    must strip it before it ever reaches A3A."""
    provider = WavyKlineProvider(extra_forming_bar=True)
    real_service = MarketDataService(provider)
    client = _use(market_data_service=real_service, clock=lambda: REFERENCE_TIME)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    latest = resp.json()["market_overview"]["latest_closed_candle"]
    latest_close_time = datetime.fromisoformat(latest["close_time"].replace("Z", "+00:00"))
    # The forming bar's own close_time is REFERENCE_TIME + 1h - 1ms; if it
    # had leaked through, this assertion would fail.
    assert latest_close_time <= REFERENCE_TIME


def test_symbol_and_timeframe_in_response_originate_from_server_owned_candles():
    """The response's `market_overview.symbol`/`.timeframe` come from the
    server-owned candles' own canonical fields (via `MarketDataService`'s
    normalization), not a raw echo of the path parameter."""
    candles = _ready_candles(symbol="BTCUSDT", timeframe="H1")
    stub = StubMarketDataService(result=candles)
    client = _use(market_data_service=stub)
    resp = client.get("/api/v1/analysis/btcusdt", params={"timeframe": "h1"})
    assert resp.status_code == 200
    # The stub bypasses MarketDataService's own case-normalization (it
    # returns exactly the candles it is given), so the response reflects
    # the stub's Candle.symbol/.timeframe directly -- proving A3A/the
    # route read canonical fields off the returned Candle, never the raw
    # unvalidated path/query string.
    assert resp.json()["market_overview"]["symbol"] == "BTCUSDT"
    assert resp.json()["market_overview"]["timeframe"] == "H1"


# --- composition ----------------------------------------------------------


def test_build_analysis_snapshot_is_actually_used():
    candles = _ready_candles()
    stub = StubMarketDataService(result=candles)
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    expected = build_analysis_snapshot(candles, reference_quote=None).analysis
    assert resp.json() == expected.model_dump(mode="json")


def test_technical_bias_equals_accepted_signal_output():
    candles = _ready_candles()
    expected = build_analysis_snapshot(candles, reference_quote=None)
    stub = StubMarketDataService(result=candles)
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.json()["technical_analysis"]["technical_bias"] == expected.signal.direction.value


def test_versions_preserved():
    stub = StubMarketDataService(result=_ready_candles())
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    versions = resp.json()["versions"]
    assert versions["contract_version"] == DECISION_SUPPORT_ANALYSIS_VERSION
    assert versions["feature_version"] == FEATURE_VERSION
    assert versions["strategy_version"] == STRATEGY_VERSION
    assert versions["risk_version"] == RISK_VERSION


def test_latest_candle_used():
    candles = _ready_candles()
    stub = StubMarketDataService(result=candles)
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    latest = resp.json()["market_overview"]["latest_closed_candle"]
    expected_open_time = candles[-1].model_dump(mode="json")["open_time"]
    assert latest["open_time"] == expected_open_time
    assert latest["close"] == str(candles[-1].close)


def test_signal_strength_present_only_under_its_own_name():
    stub = StubMarketDataService(result=_ready_candles())
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    ta = resp.json()["technical_analysis"]
    assert "signal_strength" in ta
    forbidden = {"confidence", "probability", "win_rate", "win_probability"}
    assert not (set(ta) & forbidden)
    assert not (set(resp.json()) & forbidden)


# --- risk -------------------------------------------------------------


def test_reference_quote_none_yields_unavailable_status():
    stub = StubMarketDataService(result=_ready_candles())
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    risk = resp.json()["risk_scenario"]
    assert risk["status"] == "UNAVAILABLE_NO_REFERENCE_ENTRY"
    assert risk["decision"] is None
    assert risk["entry_source"] is None
    assert risk["entry_as_of"] is None


def test_candle_close_never_becomes_reference_entry():
    candles = _ready_candles()
    stub = StubMarketDataService(result=candles)
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    risk = resp.json()["risk_scenario"]
    assert risk["reference_entry"] is None
    assert risk["analysis_price"] == str(candles[-1].close)
    assert risk["reference_entry"] != risk["analysis_price"]


# --- error mapping -----------------------------------------------------


def test_market_data_unavailable_sanitized():
    client = _use(market_data_service=StubMarketDataService(error=MarketDataUnavailable("down")))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 503
    assert resp.json()["detail"] == {"code": "MARKET_DATA_UNAVAILABLE", "message": "down"}
    assert "Traceback" not in resp.text


def test_provider_rate_limited_sanitized():
    client = _use(market_data_service=StubMarketDataService(error=ProviderRateLimited("429")))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 503
    assert resp.json()["detail"] == {"code": "PROVIDER_RATE_LIMITED", "message": "429"}


def test_empty_market_data_http_status():
    client = _use(market_data_service=StubMarketDataService(result=[]))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "EMPTY_MARKET_DATA"
    assert "Traceback" not in resp.text


def test_invalid_market_data_http_status():
    candles = _ready_candles()
    mixed = candles[:-1] + make_candles([1.0], symbol="ETHUSDT")
    client = _use(market_data_service=StubMarketDataService(result=mixed))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "INVALID_MARKET_DATA"
    assert "Traceback" not in resp.text


def test_insufficient_feature_history_http_status():
    short = _ready_candles(n=10)
    client = _use(market_data_service=StubMarketDataService(result=short))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "INSUFFICIENT_FEATURE_HISTORY"


def test_market_data_invalid_upstream_sanitized():
    stub = StubMarketDataService(error=MarketDataInvalid("bad upstream"))
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 502
    assert resp.json()["detail"]["code"] == "MARKET_DATA_INVALID"


def test_unexpected_internal_exception_returns_generic_500():
    secret_message = "boom: leaked sk-super-secret-000111 and /etc/passwd"
    client = _use(market_data_service=StubMarketDataService(error=RuntimeError(secret_message)))
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 500
    body = resp.json()
    assert body["detail"]["code"] == "INTERNAL_ERROR"
    assert "sk-super-secret" not in resp.text
    assert "/etc/passwd" not in resp.text
    assert "Traceback" not in resp.text
    assert "RuntimeError" not in resp.text


# --- regression ---------------------------------------------------------


def test_existing_market_data_route_still_works():
    from app.api.market_data import get_service
    from app.market_data.parsing import parse_kline_row

    class FakeMarketDataStub:
        def get_candles(self, **kwargs):
            return [
                parse_kline_row(
                    [1704067200000, "100", "110", "90", "105", "12.5", 1704153599999,
                     "1312.5", 42, "0", "0", "0"],
                    symbol="BTCUSDT",
                    timeframe="M15",
                    fetched_at=REFERENCE_TIME,
                )
            ]

    app.dependency_overrides[get_service] = lambda: FakeMarketDataStub()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get(
        "/api/v1/market-data/BTCUSDT/candles",
        params={"timeframe": "M15", "start": "2024-01-01T00:00:00Z", "end": "2024-01-01T01:00:00Z"},
    )
    assert resp.status_code == 200
    assert resp.json()["symbol"] == "BTCUSDT"


def test_health_still_works():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


# --- boundaries -----------------------------------------------------------


def test_no_forbidden_imports_in_analysis_api_modules():
    import ast
    from pathlib import Path

    import app.api as api_pkg

    forbidden = {
        "google", "research", "ml_model", "ml_economic_target", "r2_dataset",
        "r2_model", "sqlalchemy", "alembic", "asyncpg", "psycopg", "psycopg2",
    }
    package_dir = Path(api_pkg.__file__).parent
    for name in ("analysis.py", "analysis_service.py"):
        path = package_dir / name
        tree = ast.parse(path.read_text())
        roots: set[str] = set()
        modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots.update(alias.name.split(".")[0] for alias in node.names)
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                roots.add(node.module.split(".")[0])
                modules.add(node.module)
        assert not roots & forbidden, f"{name} imports forbidden root(s): {roots & forbidden}"
        ai_modules = {m for m in modules if m.startswith(("app.explanations", "app.chart_review"))}
        assert not ai_modules, f"{name} imports AI-layer module(s): {ai_modules}"


def test_no_persistence_import_by_full_module_path():
    import ast
    from pathlib import Path

    import app.api as api_pkg

    package_dir = Path(api_pkg.__file__).parent
    for name in ("analysis.py", "analysis_service.py"):
        tree = ast.parse((package_dir / name).read_text())
        modules: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                modules.add(node.module)
        offending = {
            m for m in modules if m == "app.persistence" or m.startswith("app.persistence.")
        }
        assert not offending, f"{name} imports app.persistence: {offending}"


def test_no_gemini_explanation_or_chart_review_service_referenced():
    from pathlib import Path

    import app.api as api_pkg

    package_dir = Path(api_pkg.__file__).parent
    forbidden_names = {
        "ExplanationService", "GeminiExplanationProvider",
        "ChartReviewService", "GeminiChartVisionProvider",
    }
    for name in ("analysis.py", "analysis_service.py"):
        source = (package_dir / name).read_text()
        for forbidden in forbidden_names:
            assert forbidden not in source, f"{name} references {forbidden!r}"


def test_market_data_service_dependency_is_reused_not_duplicated():
    """A3B1 imports and reuses `app.api.market_data.get_service` rather
    than constructing a second `BinanceSpotProvider`/httpx client per
    layer."""
    import app.api.analysis as analysis_module
    from app.api.market_data import get_service

    assert analysis_module.get_market_data_service is get_service
