"""A11D acquisition proofs: provider selection, normalization, failure.

Every provider transport here is a fake. No live request is made and no
quota is consumed; the controlled real smoke belongs to A11E.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from app.forward_tracking import ForwardTrackingError
from app.forward_tracking.runtime.acquisition import (
    CrossAssetForwardAcquisition,
    CryptoForwardAcquisition,
    acquisition_for,
)
from app.forward_tracking.runtime.capture import cross_asset_capture, crypto_capture
from app.market_data.errors import ProviderRateLimited

from . import _artifacts as art
from . import _fakes as fk
from .test_capture import SEAL

H1 = timedelta(hours=1)
M5 = timedelta(minutes=5)


def _crypto_signal():
    signal = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL).signal
    assert signal is not None
    return signal


def _cross_signal(timeframe="M5"):
    bar_open = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    analysis = art.cross_asset_analysis(
        timeframe=timeframe, latest_observation=bar_open.isoformat()
    )
    signal = cross_asset_capture(analysis, sealed_at=bar_open).signal
    assert signal is not None
    return signal


def _unverified_instrument(timeframe: str = "M5") -> str:
    """An instrument the registry has **no** intraday OHLC evidence for.

    Chosen dynamically rather than hardcoded: every EURUSD intraday cell is
    verified, and other instruments are verified through cTrader or Massive,
    so a fixed name silently stops testing the rejection path as the
    registry grows.
    """
    from app.cross_asset.capability import DataKind, verified_capabilities_for

    return next(
        instrument
        for instrument in (
            "XAGUSD", "NDX", "DJI", "DAX40", "BRENTUSD", "US100", "WTIUSD",
        )
        if not any(
            e.data_kind is DataKind.INTRADAY_CANDLES and e.timeframe == timeframe
            for e in verified_capabilities_for(instrument)
        )
    )


# -- normalization -------------------------------------------------------


def test_the_binance_inclusive_end_is_normalized_not_copied() -> None:
    """The provider's `open + interval - 1ms` is not A11's boundary."""
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    raw = fk.binance_candle(key, timeframe=signal.timeframe)
    assert raw.close_time == key + H1 - timedelta(milliseconds=1)

    fetch = fk.FakeBoundedBinance([raw])
    outcome = CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert len(outcome.bars) == 1
    # Exactly the canonical boundary A11C's own-timeframe check requires.
    assert outcome.bars[0].close_time == key + H1
    assert outcome.bars[0].market_key == key


def test_the_real_outbound_request_matches_the_persisted_window() -> None:
    """What A11D claims as proven scope is what Binance was actually asked."""
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [
            fk.binance_candle(key + i * H1, timeframe=signal.timeframe)
            for i in range(3)
        ]
    )
    outcome = CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=key, reference_time=key + 3 * H1
    )
    # Three bars have closed by `reference_time`: keys k, k+1h, k+2h.
    call = fetch.calls[0]
    assert call["start_key"] == key
    assert call["end_key"] == key + 2 * H1
    assert call["timeframe"] == signal.timeframe
    # The persisted window is exactly those outbound bounds.
    assert outcome.requested_window_start == call["start_key"]
    assert outcome.requested_window_end == call["end_key"]
    assert outcome.requested_timeframe == signal.timeframe


def test_no_pre_causal_evidence_is_ever_requested() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance([])
    CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    # Asserted on the real outbound bounds, not on a derived field.
    assert fetch.calls[0]["start_key"] >= signal.first_admissible_market_key


def test_an_in_progress_bar_is_not_acquired_as_evidence() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    forming = fk.binance_candle(key, timeframe=signal.timeframe, is_closed=False)
    outcome = CryptoForwardAcquisition(fk.FakeBoundedBinance([forming])).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert outcome.bars == ()
    assert outcome.coverage_watermark is None


def test_a_bar_outside_the_window_is_dropped() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    stale = fk.binance_candle(key - H1, timeframe=signal.timeframe)
    outcome = CryptoForwardAcquisition(fk.FakeBoundedBinance([stale])).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert outcome.bars == ()


# -- the watermark is what the response proves ---------------------------


def test_the_watermark_is_the_newest_returned_key() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(key, timeframe=signal.timeframe)]
    )
    outcome = CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=key, reference_time=key + 3 * H1
    )
    # Three keys were genuinely requested, so the frozen request window is
    # all three; only one came back, so only that key is proven covered.
    assert outcome.desired_window_end == key + 2 * H1
    assert outcome.requested_window_start == key
    assert outcome.requested_window_end == key + 2 * H1
    assert outcome.requested_window_end == outcome.desired_window_end
    assert outcome.coverage_watermark == key


def test_the_watermark_never_exceeds_the_desired_end() -> None:
    """A bar outside the asked-for range cannot widen what is claimed."""
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    extra = fk.binance_candle(key + 5 * H1, timeframe=signal.timeframe)
    outcome = CryptoForwardAcquisition(
        fk.FakeBoundedBinance([fk.binance_candle(key, timeframe=signal.timeframe), extra])
    ).acquire(signal, next_market_key=key, reference_time=key + 2 * H1)
    assert outcome.coverage_watermark == key
    # The request window stays the real requested range, and the watermark
    # cannot be dragged past it by a bar that was never asked for.
    assert outcome.requested_window_end == outcome.desired_window_end
    assert outcome.coverage_watermark <= outcome.requested_window_end


def test_an_empty_response_proves_no_scope_at_all() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    outcome = CryptoForwardAcquisition(fk.FakeBoundedBinance([])).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert outcome.coverage_watermark is None
    assert outcome.requested_window_start is None
    assert outcome.requested_window_end is None
    assert not outcome.proves_coverage
    assert outcome.failure is None  # not a failure, simply nothing proven
    # The desired range is still recorded for audit -- it is not evidence.
    assert outcome.desired_window_start == key


@pytest.mark.parametrize(
    "error",
    [
        ProviderRateLimited("rate limited"),
        TimeoutError("timeout"),
        ValueError("malformed payload"),
        RuntimeError("service unavailable"),
    ],
)
def test_no_failure_mode_advances_coverage(error) -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    outcome = CryptoForwardAcquisition(
        fk.FakeBoundedBinance(error=error)
    ).acquire(signal, next_market_key=key, reference_time=key + 2 * H1)
    assert outcome.coverage_watermark is None
    assert outcome.bars == ()
    assert outcome.failure == type(error).__name__


# -- cross-asset provider selection --------------------------------------


def test_only_the_verified_cell_is_dispatched() -> None:
    signal = _cross_signal("M5")
    gateway = fk.FakeCrossAssetGateway(
        [fk.cross_candle(signal.first_admissible_market_key)]
    )
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * M5,
    )
    assert len(gateway.calls) == 1
    call = gateway.calls[0]
    # The exact instrument and the exact timeframe -- no substitution.
    assert call["instrument"] == "EURUSD"
    assert call["timeframe"] == "M5"
    assert outcome.provider == call["provider"]
    assert outcome.requested_timeframe == "M5"


def test_an_unverified_cell_fails_closed_without_a_provider_call() -> None:
    """No unverified capability is promoted and no timeframe is substituted.

    Every EURUSD intraday cell is verified, so an unverified cell is
    produced by moving the signal to an instrument the registry has no
    intraday OHLC evidence for.
    """
    signal = _cross_signal("M5").model_copy(
        update={"instrument": _unverified_instrument()}
    )
    gateway = fk.FakeCrossAssetGateway([])
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * M5,
    )
    # No provider was contacted at all, and nothing was proven.
    assert gateway.calls == []
    assert outcome.coverage_watermark is None
    assert outcome.bars == ()
    assert outcome.failure is not None
    assert "no verified OHLC capability" in outcome.failure


def test_a_verified_cell_is_never_served_by_another_timeframe() -> None:
    """One probed timeframe never licenses a different one."""
    from app.cross_asset.capability import DataKind, verified_capabilities_for

    verified = {
        e.timeframe
        for e in verified_capabilities_for("EURUSD")
        if e.data_kind is DataKind.INTRADAY_CANDLES
    }
    signal = _cross_signal("M5")
    gateway = fk.FakeCrossAssetGateway([])
    CrossAssetForwardAcquisition(gateway).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * M5,
    )
    assert gateway.calls[0]["timeframe"] == "M5"
    assert "M5" in verified


def test_a_cross_asset_provider_failure_proves_nothing() -> None:
    signal = _cross_signal("M5")
    outcome = CrossAssetForwardAcquisition(
        fk.FakeCrossAssetGateway(error=TimeoutError("down"))
    ).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * M5,
    )
    assert outcome.coverage_watermark is None
    assert outcome.failure == "TimeoutError"


# -- surface dispatch and the no-lower-timeframe rule --------------------


def test_each_surface_uses_its_own_acquisition() -> None:
    crypto, cross = object(), object()
    assert acquisition_for(_crypto_signal(), crypto=crypto, cross_asset=cross) is crypto
    assert acquisition_for(_cross_signal(), crypto=crypto, cross_asset=cross) is cross


def test_acquisition_is_always_at_the_signals_own_timeframe() -> None:
    signal = _crypto_signal()
    fetch = fk.FakeBoundedBinance([])
    CryptoForwardAcquisition(fetch).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * H1,
    )
    assert fetch.calls[0]["timeframe"] == signal.timeframe
    assert fetch.calls[0]["timeframe"] != "M1"


def test_an_off_grid_next_key_is_refused() -> None:
    signal = _crypto_signal()
    with pytest.raises(ForwardTrackingError, match="off the H1 grid"):
        CryptoForwardAcquisition(fk.FakeBoundedBinance([])).acquire(
            signal,
            next_market_key=signal.first_admissible_market_key + timedelta(minutes=7),
            reference_time=signal.first_admissible_market_key + 3 * H1,
        )


# =====================================================================
# P1-1 -- coverage may describe only what was actually proven
# =====================================================================


def test_the_accepted_validation_still_rejects_a_missing_middle_key() -> None:
    """No validation is weakened in order to manufacture a `GAP_RECORDED`.

    The accepted Binance stack refuses a non-contiguous candle sequence at
    the provider boundary, so a page with a hole in it never reaches A11D
    as evidence at all. A gap is only ever certified from a bounded request
    whose own scope is known -- never from a page that skipped a key.
    """
    from app.market_data.errors import MarketDataInvalid
    from app.trading_modes.acquisition import TradingModeMarketDataService
    from app.trading_modes.domain import TIMEFRAME_SECONDS_V2
    from tests.trading_modes.conftest import kline_row

    interval_ms = TIMEFRAME_SECONDS_V2["H1"] * 1000
    k0 = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)

    class _HolePunchingProvider:
        def fetch_klines(self, **_kwargs):
            # K0 and K2 returned, K1 absent.
            return [
                kline_row(int(key.timestamp() * 1000), interval_ms=interval_ms)
                for key in (k0, k0 + 2 * H1)
            ]

    service = TradingModeMarketDataService(_HolePunchingProvider())
    with pytest.raises(MarketDataInvalid):
        service.get_bounded_history(
            symbol="BTCUSDT",
            timeframe="H1",
            start_key=k0,
            end_key=k0 + 2 * H1,
            reference_time=k0 + 4 * H1,
        )


def test_a_response_that_proves_no_watermark_manufactures_no_gap() -> None:
    """A bounded request answered with nothing certifies nothing.

    The request scope was real, but no key was demonstrated covered, so no
    coverage event exists for a `GAP_RECORDED` to lean on and the owed key
    stays `EVIDENCE_UNAVAILABLE`.
    """
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    outcome = CryptoForwardAcquisition(fk.FakeBoundedBinance([])).acquire(
        signal, next_market_key=key, reference_time=key + 3 * H1
    )
    assert outcome.bars == ()
    assert outcome.coverage_watermark is None
    assert not outcome.proves_coverage
    assert outcome.requested_window_start is None
    assert outcome.requested_window_end is None


def test_a_count_capped_cross_provider_proves_no_request_scope() -> None:
    """Twelve Data's `outputsize` clamp / cTrader's fixed trendbar count.

    The accepted gateway call is count-only, so the canonical key interval
    that was actually requested is unknowable. The returned bars are still
    genuine evidence; the acquisition simply claims no coverage.
    """
    signal = _cross_signal("M5")
    first = signal.first_admissible_market_key
    rows = [fk.cross_candle(first + i * M5) for i in range(10)]
    gateway = fk.CappedCrossAssetGateway(rows, cap=3)
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=first, reference_time=first + 11 * M5
    )
    assert len(outcome.bars) == 3  # ingested as evidence
    assert not outcome.proves_coverage
    assert outcome.requested_window_start is None
    assert outcome.requested_window_end is None
    assert outcome.coverage_watermark is None
    # The desired range is still recorded for audit; it is not evidence.
    assert outcome.desired_window_start == first


@pytest.mark.parametrize("cap", [300, 5000])
def test_a_long_horizon_against_a_hard_cap_claims_no_coverage(cap) -> None:
    """cTrader's 300 trendbars and Twelve Data's 5000-row clamp."""
    signal = _cross_signal("M5")
    first = signal.first_admissible_market_key
    total = cap + 25
    rows = [fk.cross_candle(first + i * M5) for i in range(total)]
    gateway = fk.CappedCrossAssetGateway(rows, cap=cap)
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=first, reference_time=first + (total + 1) * M5
    )
    assert len(outcome.bars) == cap
    assert not outcome.proves_coverage
    assert outcome.desired_window_start == first


def test_a_capped_provider_returning_nothing_proves_nothing() -> None:
    signal = _cross_signal("M5")
    first = signal.first_admissible_market_key
    gateway = fk.CappedCrossAssetGateway([], cap=300)
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=first, reference_time=first + 5 * M5
    )
    assert not outcome.proves_coverage
    assert outcome.bars == ()


def test_a_cross_hole_between_two_returned_bars_certifies_nothing() -> None:
    """K0 and K2 returned, K1 absent -- and still no coverage.

    `CrossAssetCandle` plus `ensure_ascending_unique()` prove only ascending,
    duplicate-free timestamps. They do not prove that K1 was requested, that
    the page was a complete contiguous one, or that the hole is a market gap
    rather than partial provider output. So the returned span must not become
    a request window, and K1 cannot be certified.
    """
    signal = _cross_signal("M5")
    first = signal.first_admissible_market_key
    rows = [fk.cross_candle(first), fk.cross_candle(first + 2 * M5)]
    gateway = fk.FakeCrossAssetGateway(rows)
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=first, reference_time=first + 4 * M5
    )
    assert {bar.market_key for bar in outcome.bars} == {first, first + 2 * M5}
    assert not outcome.proves_coverage
    assert outcome.coverage_watermark is None


def test_each_real_provider_call_mints_its_own_acquisition_id() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    bars = [fk.binance_candle(key, timeframe=signal.timeframe)]
    ids = {
        CryptoForwardAcquisition(fk.FakeBoundedBinance(list(bars)))
        .acquire(signal, next_market_key=key, reference_time=key + 2 * H1)
        .acquisition_request_id
        for _ in range(3)
    }
    assert len(ids) == 3
    assert all(value for value in ids)


def test_a_failed_acquisition_still_carries_an_acquisition_id() -> None:
    """The id identifies the call, not its success."""
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    outcome = CryptoForwardAcquisition(
        fk.FakeBoundedBinance(error=TimeoutError("down"))
    ).acquire(signal, next_market_key=key, reference_time=key + 2 * H1)
    assert outcome.acquisition_request_id
    assert not outcome.proves_coverage


# =====================================================================
# the bounded acquisition boundary itself
# =====================================================================


def test_the_persisted_window_is_the_actual_bounded_request() -> None:
    """Proof 4: the durable facts are K0..K2 inclusive, never K3.

    Driven end to end through the **real** `BinanceSpotProvider` over a mock
    transport, so the accepted pagination, the exclusive-end discard, the
    parsing, the validation and the closed-candle filter all run. The
    outbound bound is one interval past the last wanted key; what A11D
    claims as the request window is the inclusive canonical keys, not that
    translated bound.
    """
    import httpx

    from app.market_data.binance import BinanceSpotProvider
    from app.trading_modes.acquisition import TradingModeMarketDataService
    from tests.trading_modes.test_bounded_history import _BinanceLikeTransport

    signal = _crypto_signal()
    k0 = signal.first_admissible_market_key
    keys = [k0 + i * H1 for i in range(4)]  # K0..K3
    transport = _BinanceLikeTransport(keys)
    client = httpx.Client(
        transport=httpx.MockTransport(transport), base_url="http://mock.binance"
    )
    service = TradingModeMarketDataService(
        BinanceSpotProvider("http://mock.binance", client=client)
    )
    outcome = CryptoForwardAcquisition(service.get_bounded_history).acquire(
        signal, next_market_key=k0, reference_time=k0 + 3 * H1
    )
    # The real outbound bound is exclusive and one interval wider...
    assert transport.requests[0]["start_ms"] == int(k0.timestamp() * 1000)
    assert transport.requests[0]["end_ms"] == int((k0 + 3 * H1).timestamp() * 1000)
    # ...while the persisted provider-neutral request scope is inclusive K0..K2.
    assert outcome.requested_window_start == k0
    assert outcome.requested_window_end == k0 + 2 * H1
    assert outcome.coverage_watermark == k0 + 2 * H1
    assert [bar.market_key for bar in outcome.bars] == keys[:3]
    assert k0 + 3 * H1 not in [bar.market_key for bar in outcome.bars]


def test_the_bounded_method_refuses_an_inverted_range() -> None:
    from app.market_data.errors import InvalidDateRange
    from app.trading_modes.acquisition import TradingModeMarketDataService

    class _Unused:
        def fetch_klines(self, **_):  # pragma: no cover - never reached
            raise AssertionError("no provider call for an invalid range")

    service = TradingModeMarketDataService(_Unused())
    now = datetime(2024, 6, 1, tzinfo=UTC)
    with pytest.raises(InvalidDateRange):
        service.get_bounded_history(
            symbol="BTCUSDT",
            timeframe="H1",
            start_key=now,
            end_key=now - H1,
            reference_time=now,
        )


# =====================================================================
# a not-due key may not reach a provider by any path
# =====================================================================

#: The reviewer's exact instants: an H1 bar opening 10:00 closes 11:00.
K_1000 = datetime(2024, 6, 3, 10, 0, tzinfo=UTC)
BEFORE_CLOSE = datetime(2024, 6, 3, 10, 59, 59, 999_000, tzinfo=UTC)
AT_CLOSE = datetime(2024, 6, 3, 11, 0, 0, tzinfo=UTC)


def test_a_not_due_start_key_is_refused_before_any_provider_call() -> None:
    """`[start, start]` looks bounded but asks for a bar that cannot exist.

    `advance_forward_signal()` returns on A11C's own `WAITING / NOT_DUE`
    answer long before this, so the refusal is defence in depth -- it makes
    "no provider call for a not-due key" structural rather than a
    consequence of the forming-bar filter downstream.
    """
    signal = _crypto_signal()
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(K_1000, timeframe=signal.timeframe)]
    )
    with pytest.raises(ForwardTrackingError, match="is not due"):
        CryptoForwardAcquisition(fetch).acquire(
            signal, next_market_key=K_1000, reference_time=BEFORE_CLOSE
        )
    assert fetch.calls == []  # the provider was never reached


def test_the_exact_close_instant_is_due_and_asks_for_that_one_key() -> None:
    """Equality is due, matching `classify_absence()` exactly."""
    signal = _crypto_signal()
    fetch = fk.FakeBoundedBinance(
        [fk.binance_candle(K_1000, timeframe=signal.timeframe)]
    )
    outcome = CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=K_1000, reference_time=AT_CLOSE
    )
    assert len(fetch.calls) == 1
    assert fetch.calls[0]["start_key"] == K_1000
    assert fetch.calls[0]["end_key"] == K_1000
    assert outcome.requested_window_start == K_1000
    assert outcome.requested_window_end == K_1000
    assert outcome.coverage_watermark == K_1000


def test_a_not_due_cross_asset_key_never_reaches_the_gateway() -> None:
    signal = _cross_signal("M5")
    first = signal.first_admissible_market_key
    gateway = fk.FakeCrossAssetGateway([fk.cross_candle(first)])
    with pytest.raises(ForwardTrackingError, match="is not due"):
        CrossAssetForwardAcquisition(gateway).acquire(
            signal,
            next_market_key=first,
            reference_time=first + M5 - timedelta(milliseconds=1),
        )
    assert gateway.calls == []


def test_a_capability_rejection_reports_no_provider_call() -> None:
    """An unverified cell never touches a transport, so it mints no id.

    The id names a real outbound call. Stamping one on a rejection that
    never left the process reported an acquisition that did not happen,
    while the gateway recorded zero calls.
    """
    signal = _cross_signal("M5").model_copy(
        update={"instrument": _unverified_instrument()}
    )
    gateway = fk.FakeCrossAssetGateway([])
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * M5,
    )
    assert gateway.calls == []  # no transport was touched
    assert outcome.acquisition_request_id is None
    assert outcome.failure  # it still fails closed, with a reason
    assert not outcome.proves_coverage
    assert outcome.bars == ()


def test_a_gateway_failure_after_the_call_keeps_its_acquisition_id() -> None:
    """A call that was issued and then failed is a real acquisition."""
    signal = _cross_signal("M5")
    gateway = fk.FakeCrossAssetGateway(error=TimeoutError("vendor down"))
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 3 * M5,
    )
    assert len(gateway.calls) == 1
    assert outcome.acquisition_request_id
    assert outcome.failure == "TimeoutError"
    assert not outcome.proves_coverage


def test_provider_called_reads_the_acquisition_id_not_mere_presence() -> None:
    """`IngestionResult.provider_called` must mean a call was issued.

    An outcome exists for a capability rejection -- that is the accepted
    fail-closed path -- so testing `acquisition is not None` reported a
    provider call for an acquisition that never touched a transport.
    """
    from app.forward_tracking.resolver import ForwardResolution, rebuild
    from app.forward_tracking.runtime.ingestion import IngestionResult

    signal = _cross_signal("M5")
    snapshot = rebuild(
        signal, [], reference_time=signal.first_admissible_market_key + 2 * M5
    )

    def _result(outcome):
        return IngestionResult(
            signal_id=signal.forward_signal_id,
            acquisition=outcome,
            coverage_recorded=False,
            events_appended=0,
            resolution=ForwardResolution(events=(), snapshot=snapshot),
        )

    rejected = CrossAssetForwardAcquisition(fk.FakeCrossAssetGateway([])).acquire(
        signal.model_copy(update={"instrument": _unverified_instrument()}),
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * M5,
    )
    assert rejected.acquisition_request_id is None
    assert not _result(rejected).provider_called

    issued = CrossAssetForwardAcquisition(
        fk.FakeCrossAssetGateway(error=TimeoutError("down"))
    ).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 2 * M5,
    )
    assert issued.acquisition_request_id
    assert _result(issued).provider_called
    # And a not-due cycle has no acquisition at all.
    assert not _result(None).provider_called
