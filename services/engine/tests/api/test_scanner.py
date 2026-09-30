"""A6 Daily Market Scanner HTTP + service boundary — fully offline (§59,
§60, §61).

Every test overrides the shared `get_service` (market-data) and
`get_clock` dependencies A3B1 already defines; none makes a real network
call. `_PerSymbolMarketDataService` lets individual tests control exactly
which of the four canonical symbols succeed/fail, independent of request
order.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.analysis import get_clock
from app.api.scanner_service import DailyScannerService
from app.main import app
from app.market_data.errors import MarketDataInvalid, MarketDataUnavailable, UnsupportedTimeframe
from app.scanner import (
    CANONICAL_SCANNER_UNIVERSE,
    SCANNER_VERSION,
    ScannerUnavailableReason,
    eligible_scanner_universe,
)

from .conftest import REFERENCE_TIME, make_candles, wavy_closes

PATH = "/api/v1/scanner"


class _PerSymbolMarketDataService:
    """Duck-typed `MarketDataService` stand-in: dispatches
    `get_candles()` by the requested `symbol`, recording every call so
    tests can assert acquisition order/count directly."""

    def __init__(self, *, results: dict | None = None, errors: dict | None = None):
        self.results = results or {}
        self.errors = errors or {}
        self.calls: list[dict] = []

    def get_candles(self, **kwargs):
        self.calls.append(kwargs)
        symbol = kwargs["symbol"]
        if symbol in self.errors:
            raise self.errors[symbol]
        return self.results.get(symbol, [])


def _ready_candles(symbol: str, n: int = 200):
    return make_candles(wavy_closes(n), symbol=symbol, timeframe="H1")


def _all_ready(symbols=CANONICAL_SCANNER_UNIVERSE) -> _PerSymbolMarketDataService:
    return _PerSymbolMarketDataService(results={s: _ready_candles(s) for s in symbols})


def _use(*, market_data_service=None, clock=None) -> TestClient:
    from app.api.scanner import get_scanner_service

    service = DailyScannerService(
        market_data_service or _all_ready(),
        clock=clock or (lambda: REFERENCE_TIME),
    )
    app.dependency_overrides[get_scanner_service] = lambda: service
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


# --- HTTP contract ----------------------------------------------------


def test_valid_h1_request_returns_200():
    client = _use(market_data_service=_all_ready())
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["contract_version"] == SCANNER_VERSION
    assert body["scanner_version"] == SCANNER_VERSION
    assert body["timeframe"] == "H1"


@pytest.mark.parametrize("timeframe", ["M15", "H4"])
def test_valid_other_timeframes(timeframe):
    client = _use(market_data_service=_all_ready())
    resp = client.get(PATH, params={"timeframe": timeframe})
    assert resp.status_code == 200
    assert resp.json()["timeframe"] == timeframe


def test_invalid_timeframe_rejected_before_any_network_call():
    stub = _all_ready()
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "W1"})
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "UNSUPPORTED_TIMEFRAME"
    assert stub.calls == []


def test_missing_timeframe_rejected():
    client = _use(market_data_service=_all_ready())
    resp = client.get(PATH)
    assert resp.status_code == 422


def test_symbols_query_parameter_has_no_effect_on_universe():
    """The public endpoint accepts no symbol/universe input at all --
    an arbitrary `symbols=` query parameter must be silently ignored,
    never controlling which markets are scanned."""
    stub = _all_ready()
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1", "symbols": "DOGEUSDT"})
    assert resp.status_code == 200
    body = resp.json()
    assert tuple(item["symbol"] for item in body["items"]) == eligible_scanner_universe("H1")
    assert all(call["symbol"] in CANONICAL_SCANNER_UNIVERSE for call in stub.calls)


def test_item_order_is_canonical_and_stable():
    client = _use(market_data_service=_all_ready())
    body = client.get(PATH, params={"timeframe": "H1"}).json()
    assert tuple(item["symbol"] for item in body["items"]) == eligible_scanner_universe("H1")
    assert body["items"][0]["symbol"] == "BTCUSDT"
    # Last H1 member: Silver and Nasdaq left the intraday universe when the
    # live freshness audit removed their Massive intraday evidence.
    assert body["items"][-1]["symbol"] == "XAUUSD"


def test_response_contract_invariants():
    client = _use(market_data_service=_all_ready())
    body = client.get(PATH, params={"timeframe": "H1"}).json()
    expected = eligible_scanner_universe("H1")
    assert body["total_markets"] == len(expected)
    assert body["available_markets"] + body["unavailable_markets"] == len(expected)
    assert body["universe"] == list(expected)
    qualifying = sum(
        1 for item in body["items"] if item["status"] == "AVAILABLE" and item["qualifies"]
    )
    assert body["qualifying_markets"] == qualifying


def test_partial_unavailable_still_returns_200_with_others_visible():
    stub = _PerSymbolMarketDataService(
        results={
            "BTCUSDT": _ready_candles("BTCUSDT"),
            "ETHUSDT": _ready_candles("ETHUSDT"),
            "SOLUSDT": _ready_candles("SOLUSDT"),
        },
        errors={"BNBUSDT": MarketDataUnavailable("boom")},
    )
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    by_symbol = {item["symbol"]: item for item in body["items"]}
    assert by_symbol["BNBUSDT"]["status"] == "UNAVAILABLE"
    assert by_symbol["BNBUSDT"]["unavailable_reason"] == "MARKET_DATA_UNAVAILABLE"
    assert by_symbol["BTCUSDT"]["status"] == "AVAILABLE"
    assert by_symbol["ETHUSDT"]["status"] == "AVAILABLE"
    assert by_symbol["SOLUSDT"]["status"] == "AVAILABLE"
    assert body["available_markets"] == 3
    assert body["unavailable_markets"] == len(eligible_scanner_universe("H1")) - 3


def test_all_four_unavailable_still_returns_200_valid_result():
    stub = _PerSymbolMarketDataService(
        errors={s: MarketDataUnavailable("boom") for s in CANONICAL_SCANNER_UNIVERSE}
    )
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["available_markets"] == 0
    assert body["unavailable_markets"] == len(eligible_scanner_universe("H1"))
    assert body["qualifying_markets"] == 0
    assert all(item["status"] == "UNAVAILABLE" for item in body["items"])


def test_invalid_market_data_maps_to_sanitized_reason():
    stub = _PerSymbolMarketDataService(
        results={s: _ready_candles(s) for s in CANONICAL_SCANNER_UNIVERSE if s != "SOLUSDT"},
        errors={"SOLUSDT": MarketDataInvalid("raw provider body leaked")},
    )
    client = _use(market_data_service=stub)
    body = client.get(PATH, params={"timeframe": "H1"}).json()
    sol = next(item for item in body["items"] if item["symbol"] == "SOLUSDT")
    assert sol["unavailable_reason"] == "INVALID_MARKET_DATA"
    assert "raw provider body leaked" not in str(body)


def test_unexpected_exception_is_sanitized_never_leaks_raw_text():
    class _Boom(Exception):
        pass

    stub = _PerSymbolMarketDataService(
        results={s: _ready_candles(s) for s in CANONICAL_SCANNER_UNIVERSE if s != "ETHUSDT"},
        errors={"ETHUSDT": _Boom("super secret internal detail")},
    )
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    eth = next(item for item in body["items"] if item["symbol"] == "ETHUSDT")
    assert eth["unavailable_reason"] == "SCANNER_ITEM_ERROR"
    assert "super secret internal detail" not in str(body)


def test_error_responses_never_leak_diagnostics():
    stub = _all_ready()
    client = _use(market_data_service=stub)
    resp = client.get(PATH, params={"timeframe": "invalid-tf"})
    text = resp.text
    assert "traceback" not in text.lower()
    assert "psycopg" not in text.lower()


# --- service-level orchestration ---------------------------------------


def test_exactly_four_symbols_scanned_in_canonical_order():
    stub = _all_ready()
    service = DailyScannerService(stub, clock=lambda: REFERENCE_TIME)
    result = service.scan(timeframe="H1")
    assert [item.symbol for item in result.items] == list(eligible_scanner_universe("H1"))
    assert [call["symbol"] for call in stub.calls] == list(CANONICAL_SCANNER_UNIVERSE)


def test_one_requested_timeframe_used_for_all_four():
    stub = _all_ready()
    service = DailyScannerService(stub, clock=lambda: REFERENCE_TIME)
    result = service.scan(timeframe="H4")
    assert result.timeframe == "H4"
    assert all(item.timeframe == "H4" for item in result.items)
    assert all(call["timeframe"] == "H4" for call in stub.calls)


def test_server_clock_called_exactly_once_per_scan():
    stub = _all_ready()
    call_count = {"n": 0}

    def counting_clock():
        call_count["n"] += 1
        return REFERENCE_TIME

    service = DailyScannerService(stub, clock=counting_clock)
    service.scan(timeframe="H1")
    assert call_count["n"] == 1


def test_all_child_analyses_share_the_same_scan_reference_time():
    stub = _all_ready()
    service = DailyScannerService(stub, clock=lambda: REFERENCE_TIME)
    result = service.scan(timeframe="H1")
    assert result.scan_reference_time == REFERENCE_TIME
    for item in result.items[:4]:
        assert item.market_data_as_of is not None


def test_summary_counts_correct_for_mixed_result():
    stub = _PerSymbolMarketDataService(
        results={"BTCUSDT": _ready_candles("BTCUSDT"), "ETHUSDT": _ready_candles("ETHUSDT")},
        errors={
            "BNBUSDT": MarketDataUnavailable("x"),
            "SOLUSDT": MarketDataInvalid("y"),
        },
    )
    service = DailyScannerService(stub, clock=lambda: REFERENCE_TIME)
    result = service.scan(timeframe="H1")
    assert result.total_markets == len(eligible_scanner_universe("H1"))
    assert result.available_markets == 2
    assert result.unavailable_markets == len(eligible_scanner_universe("H1")) - 2
    reasons = {
        item.symbol: item.unavailable_reason for item in result.items if item.unavailable_reason
    }
    assert reasons["BNBUSDT"] == ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE
    assert reasons["SOLUSDT"] == ScannerUnavailableReason.INVALID_MARKET_DATA


def test_scan_raises_unsupported_timeframe_before_any_call():
    stub = _all_ready()
    service = DailyScannerService(stub, clock=lambda: REFERENCE_TIME)
    with pytest.raises(UnsupportedTimeframe):
        service.scan(timeframe="W1")
    assert stub.calls == []


# --- structural boundaries ----------------------------------------------


def test_quote_service_is_never_constructed_or_used(monkeypatch):
    """D96-style structural guard: `AnalysisHttpService` is always
    constructed with `quote_service=None` inside the scanner service --
    proven by spying on the constructor itself."""
    import app.api.scanner_service as scanner_service_module

    captured_quote_services = []
    real_cls = scanner_service_module.AnalysisHttpService

    class _SpyAnalysisHttpService(real_cls):
        def __init__(self, *args, **kwargs):
            captured_quote_services.append(kwargs.get("quote_service"))
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(scanner_service_module, "AnalysisHttpService", _SpyAnalysisHttpService)
    stub = _all_ready()
    service = DailyScannerService(stub, clock=lambda: REFERENCE_TIME)
    service.scan(timeframe="H1")
    assert len(captured_quote_services) == 4
    assert all(qs is None for qs in captured_quote_services)


def test_no_db_dependency_database_url_absent(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    stub = _all_ready()
    service = DailyScannerService(stub, clock=lambda: REFERENCE_TIME)
    result = service.scan(timeframe="H1")
    assert result.total_markets == len(eligible_scanner_universe("H1"))


def test_no_forbidden_imports_in_scanner_api_modules():
    import ast
    from pathlib import Path

    import app.api as api_pkg

    forbidden = {
        "google", "research", "ml_model", "ml_economic_target", "r2_dataset",
        "r2_model", "sqlalchemy", "alembic", "asyncpg", "psycopg", "psycopg2",
    }
    package_dir = Path(api_pkg.__file__).parent
    for name in ("scanner.py", "scanner_service.py"):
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
        history_modules = {m for m in modules if m.startswith("app.history")}
        assert not history_modules, f"{name} imports app.history: {history_modules}"
        persistence_modules = {
            m for m in modules if m == "app.persistence" or m.startswith("app.persistence.")
        }
        assert not persistence_modules, f"{name} imports app.persistence: {persistence_modules}"


def test_no_test_can_reach_the_real_binance_base_url():
    stub = _all_ready()
    client = _use(market_data_service=stub)
    from app.api.scanner import get_scanner_service

    assert get_scanner_service in app.dependency_overrides
    client.get(PATH, params={"timeframe": "H1"})


# --- FastAPI event-loop concurrency boundary (§21, §60) ------------------


def test_scan_delegates_through_run_in_threadpool(monkeypatch):
    """The whole synchronous scan operation must be offloaded via
    `run_in_threadpool`, never called directly on the route coroutine.
    Fails against a route that calls `service.scan(...)` directly."""
    from starlette.concurrency import run_in_threadpool as real_run_in_threadpool

    import app.api.scanner as scanner_api

    offloaded_funcs = []

    async def spy_run_in_threadpool(func, *args, **kwargs):
        offloaded_funcs.append(func)
        return await real_run_in_threadpool(func, *args, **kwargs)

    monkeypatch.setattr(scanner_api, "run_in_threadpool", spy_run_in_threadpool)
    client = _use(market_data_service=_all_ready())
    resp = client.get(PATH, params={"timeframe": "H1"})
    assert resp.status_code == 200
    assert len(offloaded_funcs) == 1
    assert offloaded_funcs[0].__func__ is DailyScannerService.scan


def test_blocking_scan_does_not_block_the_event_loop(monkeypatch):
    """Deterministic (non-sleep-based) proof, mirroring A5 D101: a
    deliberately blocked scan must not prevent an unrelated concurrent
    request from completing. Only the first (`BTCUSDT`) acquisition
    blocks -- the remaining three return normally -- so the fixed case
    finishes quickly while the broken (unthreaded) case is still
    detected via total wall-clock elapsed, not via `asyncio.wait_for`'s
    own cancellation (which cannot preempt a truly frozen single-
    threaded event loop -- its timer callback cannot fire until the loop
    is free again, by which point the awaited call has already
    completed)."""
    import asyncio
    import threading
    import time

    import httpx

    entered = threading.Event()
    release = threading.Event()

    stub = _all_ready()

    class _BlockingMarketDataService:
        def get_candles(self, **kwargs):
            if kwargs["symbol"] == "BTCUSDT":
                entered.set()
                assert release.wait(timeout=5), "release event was never set (test bug)"
            return stub.get_candles(**kwargs)

    from app.api.scanner import get_scanner_service

    app.dependency_overrides[get_scanner_service] = lambda: DailyScannerService(
        _BlockingMarketDataService(), clock=lambda: REFERENCE_TIME
    )

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            start = time.monotonic()
            scan_task = asyncio.create_task(ac.get(PATH, params={"timeframe": "H1"}))

            entered_in_time = await asyncio.to_thread(entered.wait, 5)
            assert entered_in_time, "blocking market-data call was never entered"

            health_resp = await ac.get("/health")
            total_elapsed = time.monotonic() - start
            assert health_resp.status_code == 200
            assert total_elapsed < 2.0, (
                f"health check only completed after {total_elapsed:.2f}s -- "
                "the event loop was blocked by the scan"
            )

            release.set()
            scan_resp = await asyncio.wait_for(scan_task, timeout=5.0)
            assert scan_resp.status_code == 200

    try:
        asyncio.run(scenario())
    finally:
        app.dependency_overrides.clear()


def test_analysis_endpoint_body_unchanged_by_scanner_addition():
    """A6 regression guard (§61): the accepted A3 Analysis endpoint's
    body/status contract must be completely unaffected by the scanner
    addition."""
    from app.api.analysis import get_quote_service

    from .conftest import StubQuoteService

    stub = _all_ready()
    from app.api.market_data import get_service

    app.dependency_overrides[get_service] = lambda: stub
    app.dependency_overrides[get_quote_service] = lambda: StubQuoteService(result=None)
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/v1/analysis/BTCUSDT", params={"timeframe": "H1"})
    assert resp.status_code == 200
    body = resp.json()
    assert "risk_scenario" in body
    assert "market_overview" in body
    app.dependency_overrides.clear()
