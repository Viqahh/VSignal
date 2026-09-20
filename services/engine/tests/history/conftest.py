"""Fixtures for A5 History tests.

DB-backed integration tests need a real, disposable PostgreSQL database
named by ``VSIGNAL_TEST_DATABASE_URL`` (mirrors
`tests/persistence/conftest.py`'s own pattern exactly — independent
fixtures, since this is a different product-track test package). Signing
tests set/restore `VSIGNAL_HISTORY_SIGNING_KEY` per test so no test can
leak configuration into another.

`get_signed_analysis_response`/`get_signed_explanation_response`/
`get_signed_chart_review_response` exercise the *real* accepted A3
routes (via `TestClient` + the same offline stubs `tests/api/conftest.py`
already uses) so History tests operate on genuine engine-produced
artifacts and genuine capture tokens — never a hand-shaped lookalike.
"""

from __future__ import annotations

import os
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.analysis import ReferenceQuote
from app.analysis.service import build_analysis_snapshot
from app.api.ai_dependencies import (
    get_chart_vision_provider_factory,
    get_explanation_provider_factory,
)
from app.api.analysis import get_clock, get_quote_service
from app.api.chart_review import get_chart_review_analysis_service
from app.api.explanations import get_explanation_analysis_service
from app.api.market_data import get_service as get_market_data_service
from app.main import app
from tests.api.conftest import (
    REFERENCE_TIME,
    FakeChartVisionProvider,
    FakeExplanationProvider,
    StubAnalysisAcquirer,
    StubQuoteService,
    make_available_chart_vision_response,
    make_available_explanation_response,
    make_candles,
)

TEST_DATABASE_URL = os.environ.get("VSIGNAL_TEST_DATABASE_URL")
requires_db = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="VSIGNAL_TEST_DATABASE_URL is not set"
)

TEST_SIGNING_KEY = "x" * 32
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
VALID_PNG = _PNG_SIGNATURE + b"fake-but-signature-valid-png-payload"


@pytest.fixture(autouse=True)
def _clear_dependency_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def signing_key(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", TEST_SIGNING_KEY)
    return TEST_SIGNING_KEY


@pytest.fixture
def no_signing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)


def _directional_build_result(symbol: str = "BTCUSDT"):
    closes = [100.0 + 0.05 * i for i in range(140)]
    candles = make_candles(closes, symbol=symbol, start=REFERENCE_TIME - timedelta(hours=200))
    quote = ReferenceQuote(
        symbol=symbol, price=candles[-1].close, source="TEST", as_of=REFERENCE_TIME
    )
    return build_analysis_snapshot(candles, reference_quote=quote)


def get_signed_analysis_response(
    client: TestClient, *, symbol: str = "BTCUSDT", no_trade: bool = False
) -> tuple[dict[str, Any], str | None]:
    """Drives the real `GET /api/v1/analysis/{symbol}` route end-to-end
    (a real `MarketDataService` wired to a fake klines provider, so the
    route recomputes a genuine `DecisionSupportAnalysis` exactly as it
    would in production) -- never a hand-built lookalike snapshot.
    `no_trade=True` uses flat (non-trending) closes, which the real
    signals engine evaluates to `Direction.NO_TRADE` with
    `risk_scenario.status = UNAVAILABLE_NO_REFERENCE_ENTRY` (no quote
    service is ever wired here)."""
    from app.market_data.service import MarketDataService

    provider = _FlatKlineProvider() if no_trade else _LinearTrendKlineProvider()
    app.dependency_overrides[get_market_data_service] = lambda: MarketDataService(provider)
    app.dependency_overrides[get_quote_service] = lambda: StubQuoteService(result=None)
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    resp = client.get(f"/api/v1/analysis/{symbol}", params={"timeframe": "H1"})
    assert resp.status_code == 200, resp.text
    return resp.json(), resp.headers.get("X-VSignal-History-Capture")


class _LinearTrendKlineProvider:
    """A fake Binance provider returning a steadily increasing (linear
    uptrend) price series -- the real signals engine evaluates this to a
    directional `Direction.BUY` reliably, unlike an oscillating series
    whose classification is sensitive to the exact window length."""

    def fetch_klines(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int, interval_ms: int
    ) -> list[list]:
        from tests.api.conftest import kline_row

        rows = []
        open_ms = start_ms
        i = 0
        while open_ms < end_ms:
            close = 100.0 + 0.05 * i
            volume = 1000.0 + i
            rows.append(
                kline_row(
                    open_ms,
                    interval_ms=interval_ms,
                    open=f"{close - 0.05:.8f}",
                    high=f"{close * 1.005:.8f}",
                    low=f"{close * 0.995:.8f}",
                    close=f"{close:.8f}",
                    volume=f"{volume:.8f}",
                    quote_volume=f"{volume:.8f}",
                )
            )
            open_ms += interval_ms
            i += 1
        return rows


class _FlatKlineProvider:
    """A fake Binance provider returning a flat (non-trending) price
    series across the exact requested window -- the real signals engine
    evaluates this to `Direction.NO_TRADE`."""

    def fetch_klines(
        self, *, symbol: str, interval: str, start_ms: int, end_ms: int, interval_ms: int
    ) -> list[list]:
        from tests.api.conftest import kline_row

        rows = []
        open_ms = start_ms
        i = 0
        while open_ms < end_ms:
            # Mirrors `tests.api.conftest.make_candles`'s own slight
            # high/low variance around a flat close series and its
            # per-candle-incrementing volume -- a literal zero-range,
            # zero-volume-variance OHLCV candle starves some feature
            # computations (e.g. `volume_zscore20`, a zero-stddev
            # division) of the variation they need to report `is_ready`.
            volume = 1000.0 + i
            rows.append(
                kline_row(
                    open_ms,
                    interval_ms=interval_ms,
                    open="100.00000000",
                    high="100.50000000",
                    low="99.50000000",
                    close="100.00000000",
                    volume=f"{volume:.8f}",
                    quote_volume=f"{volume:.8f}",
                )
            )
            open_ms += interval_ms
            i += 1
        return rows


def get_signed_explanation_response(
    client: TestClient, *, symbol: str = "BTCUSDT", ai_outcome: str = "AVAILABLE"
) -> tuple[dict[str, Any], str | None]:
    build = _directional_build_result(symbol)
    fake_kwargs: dict[str, Any] = {}
    if ai_outcome == "AVAILABLE":
        fake_kwargs["response"] = make_available_explanation_response()
    elif ai_outcome == "TIMEOUT":
        fake_kwargs["raise_timeout"] = True
    elif ai_outcome == "PROVIDER_ERROR":
        from app.explanations.provider import ProviderError

        fake_kwargs["provider_error"] = ProviderError("boom")
    else:
        raise AssertionError(f"unsupported ai_outcome {ai_outcome!r}")

    fake = FakeExplanationProvider(**fake_kwargs)
    app.dependency_overrides[get_explanation_analysis_service] = lambda: StubAnalysisAcquirer(
        result=build
    )
    app.dependency_overrides[get_explanation_provider_factory] = lambda: (lambda: fake)
    resp = client.post(f"/api/v1/explanations/{symbol}", params={"timeframe": "H1"})
    assert resp.status_code == 200, resp.text
    return resp.json(), resp.headers.get("X-VSignal-History-Capture")


def get_signed_chart_review_response(
    client: TestClient, *, symbol: str = "BTCUSDT", ai_outcome: str = "AVAILABLE"
) -> tuple[dict[str, Any], str | None]:
    build = _directional_build_result(symbol)
    fake_kwargs: dict[str, Any] = {}
    if ai_outcome == "AVAILABLE":
        fake_kwargs["response"] = make_available_chart_vision_response()
    elif ai_outcome == "PROVIDER_ERROR":
        fake_kwargs["provider_error"] = Exception("boom")
    else:
        raise AssertionError(f"unsupported ai_outcome {ai_outcome!r}")

    fake = FakeChartVisionProvider(**fake_kwargs)
    app.dependency_overrides[get_chart_review_analysis_service] = lambda: StubAnalysisAcquirer(
        result=build
    )
    app.dependency_overrides[get_chart_vision_provider_factory] = lambda: (lambda: fake)
    resp = client.post(
        f"/api/v1/chart-review/{symbol}",
        params={"timeframe": "H1"},
        content=VALID_PNG,
        headers={"content-type": "image/png"},
    )
    assert resp.status_code == 200, resp.text
    return resp.json(), resp.headers.get("X-VSignal-History-Capture")


def make_session_header() -> str:
    import base64
    import secrets

    return base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")


# --------------------------------------------------------------------------- #
# Database lifecycle (independent of tests/persistence/conftest.py's own
# fixtures -- a different product-track test package).
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="session", autouse=True)
def _migrated_database():
    if not TEST_DATABASE_URL:
        yield
        return

    from alembic.config import Config

    from alembic import command
    from app.config import settings
    from app.persistence.db import dispose_engines

    settings.database_url = TEST_DATABASE_URL
    dispose_engines()

    cfg = Config()
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(cfg, "head")
    yield
    dispose_engines()


@pytest.fixture(autouse=True)
def _clean_history_tables(_migrated_database):
    if not TEST_DATABASE_URL:
        yield
        return
    from sqlalchemy import text

    from app.persistence.db import get_engine

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE history_note_revisions, history_entries RESTART IDENTITY CASCADE")
        )
    yield
