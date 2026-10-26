"""`get_bounded_history()` against the **real** `BinanceSpotProvider`.

A fake object whose `fetch_klines()` hands back whatever rows a test gave it
cannot catch a bound-translation bug, because it never runs the accepted
provider's own pagination or filtering. These proofs therefore drive the
real `BinanceSpotProvider` over an `httpx.MockTransport` -- the accepted
provider-fake pattern used throughout `tests/market_data` -- so the frozen
`[start_ms, end_ms)` contract, the `open_time >= end_ms` discard and the
`while cursor < end_ms` pagination guard all execute.

No network call is made and no provider quota is consumed.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.market_data.binance import BinanceSpotProvider
from app.trading_modes.acquisition import TradingModeMarketDataService
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .conftest import kline_row

H1 = timedelta(hours=1)
H1_MS = TIMEFRAME_SECONDS_V2["H1"] * 1000
K0 = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)


def _ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


class _BinanceLikeTransport:
    """A transport that behaves like Binance Spot `/api/v3/klines`.

    Honours `startTime`/`endTime` as the real endpoint does -- inclusive
    start, exclusive end -- and records every outbound request so a test can
    assert the real bounds rather than a derived field.
    """

    def __init__(self, keys) -> None:
        self.universe = {key: _ms(key) for key in keys}
        self.requests: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        params = request.url.params
        start_ms = int(params["startTime"])
        end_ms = int(params["endTime"])
        limit = int(params["limit"])
        self.requests.append(dict(start_ms=start_ms, end_ms=end_ms, limit=limit))
        rows = [
            kline_row(open_ms, interval_ms=H1_MS)
            for open_ms in sorted(self.universe.values())
            if start_ms <= open_ms < end_ms
        ]
        return httpx.Response(200, json=rows[:limit])


def _service(transport: _BinanceLikeTransport) -> TradingModeMarketDataService:
    client = httpx.Client(
        transport=httpx.MockTransport(transport), base_url="http://mock.binance"
    )
    return TradingModeMarketDataService(BinanceSpotProvider("http://mock.binance", client=client))


# =====================================================================
# the inclusive-key -> exclusive-bound translation
# =====================================================================


def test_a_single_key_bounded_request_issues_one_real_request() -> None:
    """Proof 1: `start_key == end_key` must still ask, and must return K0.

    Translated naively this is the worst case: `end_ms == start_ms` makes
    `while cursor < end_ms` false immediately, the accepted provider issues
    **zero** requests, and the caller silently sees an empty history where a
    bar exists.
    """
    transport = _BinanceLikeTransport([K0, K0 + H1])
    candles = _service(transport).get_bounded_history(
        symbol="BTCUSDT",
        timeframe="H1",
        start_key=K0,
        end_key=K0,
        reference_time=K0 + 3 * H1,
    )
    assert len(transport.requests) == 1
    assert [candle.open_time for candle in candles] == [K0]


def test_a_three_key_request_sends_the_exact_exclusive_bound() -> None:
    """Proofs 2 and 3: outbound `[K0, K3)`, and K3 is excluded."""
    keys = [K0 + i * H1 for i in range(4)]  # K0..K3
    transport = _BinanceLikeTransport(keys)
    candles = _service(transport).get_bounded_history(
        symbol="BTCUSDT",
        timeframe="H1",
        start_key=K0,
        end_key=K0 + 2 * H1,
        reference_time=K0 + 5 * H1,
    )
    outbound = transport.requests[0]
    assert outbound["start_ms"] == _ms(K0)
    assert outbound["end_ms"] == _ms(K0 + 3 * H1)  # one interval past K2
    assert [candle.open_time for candle in candles] == keys[:3]
    assert K0 + 3 * H1 not in [candle.open_time for candle in candles]


def test_a_forming_final_bar_is_still_excluded() -> None:
    """Proof 5: the wider outbound bound does not admit an open bar.

    K2's bar closes at K3; with `reference_time` inside it, only K0 and K1
    are closed evidence.
    """
    transport = _BinanceLikeTransport([K0 + i * H1 for i in range(3)])
    candles = _service(transport).get_bounded_history(
        symbol="BTCUSDT",
        timeframe="H1",
        start_key=K0,
        end_key=K0 + 2 * H1,
        reference_time=K0 + 2 * H1 + timedelta(minutes=30),
    )
    assert [candle.open_time for candle in candles] == [K0, K0 + H1]


def test_an_empty_universe_returns_nothing_without_inventing_bars() -> None:
    transport = _BinanceLikeTransport([])
    candles = _service(transport).get_bounded_history(
        symbol="BTCUSDT",
        timeframe="H1",
        start_key=K0,
        end_key=K0 + 2 * H1,
        reference_time=K0 + 5 * H1,
    )
    assert candles == []
    assert transport.requests  # it did ask


def test_a_missing_middle_key_is_refused_not_repaired() -> None:
    """The accepted `validate_sequence()` is not weakened for A11D."""
    from app.market_data.errors import MarketDataInvalid

    transport = _BinanceLikeTransport([K0, K0 + 2 * H1])
    with pytest.raises(MarketDataInvalid):
        _service(transport).get_bounded_history(
            symbol="BTCUSDT",
            timeframe="H1",
            start_key=K0,
            end_key=K0 + 2 * H1,
            reference_time=K0 + 5 * H1,
        )


# =====================================================================
# the accepted sibling is untouched
# =====================================================================


def test_get_analysis_history_bounds_are_unchanged() -> None:
    """Proof 6: the rolling-window method still ends exactly at `now`.

    `get_bounded_history()` is additive; it must not have shifted the
    accepted method's own outbound bound by an interval.
    """
    reference = K0 + 400 * H1
    transport = _BinanceLikeTransport([K0 + i * H1 for i in range(401)])
    candles = _service(transport).get_analysis_history(
        symbol="BTCUSDT", timeframe="H1", reference_time=reference
    )
    assert transport.requests[0]["end_ms"] == _ms(reference)
    assert candles
    assert all(candle.open_time < reference for candle in candles)
