"""The scanner's expanded-timeframe crypto path and its partial-availability
contract, fully offline.

`tests/api/test_scanner.py` covers `M15`/`H1`/`H4`, which crypto reaches
through the accepted v1 `AnalysisHttpService`, and overrides
`get_scanner_service` with a service that has neither an expanded
market-data service nor a cross-asset gateway. The four timeframes
outside `TIMEFRAME_TO_BINANCE` -- `M1`, `M5`, `M30`, `D1` -- take an
entirely different branch (`TradingModeMarketDataService` plus
`build_analysis_snapshot_v2`), and nothing exercised it: every crypto
market there degraded to `SCANNER_ITEM_ERROR` because the branch passed
`build_analysis_snapshot_v2`'s build *wrapper* where the item builder
needs the snapshot it wraps.

The scenario below is the reported production one -- Binance answering
normally while Twelve Data answers `429` -- and it pins the contract
that matters: a rate-limited provider degrades its own markets and
never destroys the healthy ones, never invents a price, and never turns
an unavailable market into a result.
"""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.api.analysis import get_clock
from app.api.scanner import get_scanner_service
from app.api.scanner_service import DailyScannerService
from app.cross_asset.errors import CrossAssetRateLimited
from app.main import app
from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_TO_BINANCE
from app.scanner import (
    CANONICAL_SCANNER_UNIVERSE,
    ScannerItemStatus,
    ScannerUnavailableReason,
    eligible_scanner_universe,
)
from app.trading_modes.acquisition import (
    HISTORY_MARGIN_BARS_V2,
    required_closed_history_bars,
)
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

PATH = "/api/v1/scanner"
REFERENCE_TIME = datetime(2026, 11, 4, 12, 0, tzinfo=UTC)

#: The timeframes whose crypto acquisition does *not* go through the
#: accepted v1 Binance map -- exactly the branch this module covers.
EXPANDED_TIMEFRAMES = tuple(
    tf for tf in ("M1", "M5", "M15", "M30", "H1", "H4", "D1") if tf not in TIMEFRAME_TO_BINANCE
)

def _candles(symbol: str, timeframe: str) -> list[Candle]:
    """Exactly the window the real `TradingModeMarketDataService` acquires
    for this timeframe -- so an `INSUFFICIENT_HISTORY` here would be a real
    one, not an artefact of a thinner fixture than production reads."""
    bars = required_closed_history_bars(timeframe) + HISTORY_MARGIN_BARS_V2
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[timeframe])
    closes = [100.0 + 10.0 * math.sin(i / 5.0) + i * 0.05 for i in range(bars)]
    start = REFERENCE_TIME - interval * bars
    candles: list[Candle] = []
    previous = closes[0]
    for i, close in enumerate(closes):
        open_time = start + interval * i
        volume = Decimal(str(1000.0 + i))
        candles.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + interval - timedelta(milliseconds=1),
                open=Decimal(str(previous)),
                high=Decimal(str(max(previous, close) * 1.005)),
                low=Decimal(str(min(previous, close) * 0.995)),
                close=Decimal(str(close)),
                volume=volume,
                quote_volume=volume,
                trade_count=1,
                is_closed=True,
                fetched_at=REFERENCE_TIME,
                provider="BINANCE",
            )
        )
        previous = close
    return candles


class _ExpandedCryptoStub:
    """Duck-typed `TradingModeMarketDataService`: healthy Binance reads,
    recording the exact kwargs the scanner passes."""

    def __init__(self, *, errors: dict[str, Exception] | None = None) -> None:
        self.errors = errors or {}
        self.calls: list[dict] = []

    def get_analysis_history(self, **kwargs):
        self.calls.append(kwargs)
        symbol = kwargs["symbol"]
        if symbol in self.errors:
            raise self.errors[symbol]
        return _candles(symbol, kwargs["timeframe"])


class _RateLimitedGateway:
    """Duck-typed `CrossAssetMarketDataGateway` whose every provider has
    exhausted its free-tier budget -- the reported production state."""

    def __init__(self) -> None:
        self.instruments: list[str] = []

    def fetch(
        self, capability, *, instrument: str, limit: int, reference_time: datetime | None = None
    ):
        self.instruments.append(instrument)
        raise CrossAssetRateLimited("free-tier request limit reached")


def _client(*, crypto: _ExpandedCryptoStub, gateway: _RateLimitedGateway) -> TestClient:
    service = DailyScannerService(
        # The v1 crypto path is unreachable at an expanded timeframe; a
        # `None` here proves this branch never falls back into it.
        None,
        expanded_market_data_service=crypto,
        cross_asset_gateway=gateway,
        clock=lambda: REFERENCE_TIME,
    )
    app.dependency_overrides[get_scanner_service] = lambda: service
    app.dependency_overrides[get_clock] = lambda: (lambda: REFERENCE_TIME)
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def _clear_overrides():
    yield
    app.dependency_overrides.clear()


@pytest.mark.parametrize("timeframe", EXPANDED_TIMEFRAMES)
def test_expanded_timeframe_crypto_is_available(timeframe):
    """Every crypto market resolves through the v2 snapshot, not into
    `SCANNER_ITEM_ERROR`."""
    crypto = _ExpandedCryptoStub()
    resp = _client(crypto=crypto, gateway=_RateLimitedGateway()).get(
        PATH, params={"timeframe": timeframe}
    )
    assert resp.status_code == 200
    body = resp.json()
    crypto_items = [item for item in body["items"] if item["symbol"] in CANONICAL_SCANNER_UNIVERSE]
    assert len(crypto_items) == len(CANONICAL_SCANNER_UNIVERSE)
    for item in crypto_items:
        assert item["status"] == ScannerItemStatus.AVAILABLE, item
        assert item["unavailable_reason"] is None
        assert item["latest_closed_candle_close"] is not None
        assert item["technical_bias"] is not None
        assert item["signal_strength"] is not None
        assert item["timeframe"] == timeframe
    assert [call["symbol"] for call in crypto.calls] == list(CANONICAL_SCANNER_UNIVERSE)


@pytest.mark.parametrize("timeframe", EXPANDED_TIMEFRAMES)
def test_rate_limited_cross_asset_providers_do_not_destroy_crypto(timeframe):
    """A `429` from every cross-asset provider degrades only its own
    markets. The scan is still a `200` and the crypto facts survive."""
    gateway = _RateLimitedGateway()
    resp = _client(crypto=_ExpandedCryptoStub(), gateway=gateway).get(
        PATH, params={"timeframe": timeframe}
    )
    assert resp.status_code == 200
    body = resp.json()
    universe = eligible_scanner_universe(timeframe)

    assert tuple(body["universe"]) == universe
    assert tuple(item["symbol"] for item in body["items"]) == universe
    assert body["available_markets"] == len(CANONICAL_SCANNER_UNIVERSE)
    assert body["unavailable_markets"] == len(universe) - len(CANONICAL_SCANNER_UNIVERSE)

    # Every cross-asset instrument in the universe was actually attempted
    # and every one of them degraded -- nothing was skipped or guessed.
    assert gateway.instruments == [
        symbol for symbol in universe if symbol not in CANONICAL_SCANNER_UNIVERSE
    ]
    for item in body["items"]:
        if item["symbol"] in CANONICAL_SCANNER_UNIVERSE:
            continue
        assert item["status"] == ScannerItemStatus.UNAVAILABLE
        assert item["unavailable_reason"] == ScannerUnavailableReason.MARKET_DATA_UNAVAILABLE
        # No fabricated price, bias or score on an unavailable market.
        for field in (
            "latest_closed_candle_close",
            "market_data_as_of",
            "market_data_provider",
            "technical_bias",
            "signal_strength",
            "technical_score",
        ):
            assert item[field] is None, field
        assert item["matched_conditions"] == []
        assert item["qualifies"] is False


def test_an_all_unavailable_expanded_scan_is_still_a_valid_200():
    """Both provider families down is an honest empty scan, never a 5xx
    and never fabricated data."""
    from app.market_data.errors import MarketDataUnavailable

    crypto = _ExpandedCryptoStub(
        errors={
            symbol: MarketDataUnavailable("provider down")
            for symbol in CANONICAL_SCANNER_UNIVERSE
        }
    )
    resp = _client(crypto=crypto, gateway=_RateLimitedGateway()).get(
        PATH, params={"timeframe": "M5"}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["available_markets"] == 0
    assert body["qualifying_markets"] == 0
    assert body["unavailable_markets"] == body["total_markets"] == len(body["items"])
    assert all(item["status"] == ScannerItemStatus.UNAVAILABLE for item in body["items"])
