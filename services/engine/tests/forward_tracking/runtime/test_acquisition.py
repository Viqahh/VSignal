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
    # Asked for three keys, answered with one: only that one is proven.
    assert outcome.desired_window_end == key + 2 * H1
    assert outcome.requested_window_start == key
    assert outcome.requested_window_end == key
    assert outcome.coverage_watermark == key


def test_the_watermark_never_exceeds_the_desired_end() -> None:
    """A bar outside the asked-for range cannot widen what is claimed."""
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    extra = fk.binance_candle(key + 5 * H1, timeframe=signal.timeframe)
    outcome = CryptoForwardAcquisition(
        fk.FakeBoundedBinance([fk.binance_candle(key, timeframe=signal.timeframe), extra])
    ).acquire(signal, next_market_key=key, reference_time=key + 2 * H1)
    assert outcome.coverage_watermark is not None
    assert outcome.desired_window_end is not None
    assert outcome.coverage_watermark <= outcome.desired_window_end
    assert outcome.coverage_watermark == outcome.requested_window_end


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
    from app.cross_asset.capability import DataKind, verified_capabilities_for

    unverified = next(
        instrument
        for instrument in ("XAGUSD", "NDX", "DJI", "DAX40", "BRENTUSD", "US100")
        if not any(
            e.data_kind is DataKind.INTRADAY_CANDLES and e.timeframe == "M5"
            for e in verified_capabilities_for(instrument)
        )
    )
    signal = _cross_signal("M5").model_copy(
        update={"instrument": unverified}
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


def test_a_stale_owed_key_outside_the_served_window_is_not_covered() -> None:
    """The exact P1-1 crypto case.

    The signal's next owed key is older than what the transport can serve.
    A recent bar still comes back, but its watermark must not certify the
    old key -- the proven window must exclude what was never served.
    """
    signal = _crypto_signal()
    old_key = signal.first_admissible_market_key
    now = old_key + 50 * H1
    recent = fk.binance_candle(now - 2 * H1, timeframe=signal.timeframe)
    transport = fk.RollingWindowBinance(
        [recent], window_bars=5, interval=H1
    )
    outcome = CryptoForwardAcquisition(transport).acquire(
        signal, next_market_key=old_key, reference_time=now
    )
    assert outcome.bars  # the recent bar is genuine evidence
    assert outcome.coverage_watermark == recent.open_time
    # The proven window is the returned span only, so the old key falls
    # outside it and P1-35 cannot let this coverage certify it.
    assert outcome.requested_window_start == recent.open_time
    assert outcome.requested_window_end == recent.open_time
    assert outcome.desired_window_start == old_key
    assert not (
        outcome.requested_window_start <= old_key <= outcome.requested_window_end
    )


def test_a_count_capped_cross_provider_proves_only_what_it_returned() -> None:
    """Twelve Data's `outputsize` clamp / cTrader's fixed trendbar count."""
    signal = _cross_signal("M5")
    first = signal.first_admissible_market_key
    rows = [fk.cross_candle(first + i * M5) for i in range(10)]
    gateway = fk.CappedCrossAssetGateway(rows, cap=3)
    outcome = CrossAssetForwardAcquisition(gateway).acquire(
        signal, next_market_key=first, reference_time=first + 11 * M5
    )
    assert len(outcome.bars) == 3
    # The desired range began at the first owed key...
    assert outcome.desired_window_start == first
    # ...but only the served tail is proven.
    assert outcome.requested_window_start == first + 7 * M5
    assert outcome.requested_window_end == first + 9 * M5
    assert outcome.coverage_watermark == first + 9 * M5
    assert outcome.requested_window_start > first
    assert outcome.desired_window_start is not None


@pytest.mark.parametrize("cap", [300, 5000])
def test_a_long_horizon_against_a_hard_cap_claims_no_early_coverage(cap) -> None:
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
    assert outcome.requested_window_start == first + (total - cap) * M5
    # The earliest owed keys are simply not claimed.
    assert outcome.requested_window_start > first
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


def test_the_bounded_method_issues_an_exactly_bounded_outbound_request() -> None:
    """Required regression 2: the real outbound bounds are the claimed ones.

    Exercised against a fake `BinanceSpotProvider` through the accepted
    `TradingModeMarketDataService`, so the accepted parsing, validation and
    closed-candle filtering all run. No network call is made.
    """
    from app.trading_modes.acquisition import TradingModeMarketDataService
    from app.trading_modes.domain import TIMEFRAME_SECONDS_V2
    from tests.trading_modes.conftest import kline_row

    interval_ms = TIMEFRAME_SECONDS_V2["H1"] * 1000
    start_key = datetime(2024, 6, 1, 0, 0, tzinfo=UTC)
    end_key = start_key + 2 * H1
    reference = end_key + H1

    class _FakeProvider:
        def __init__(self) -> None:
            self.calls: list[dict] = []

        def fetch_klines(self, **kwargs):
            self.calls.append(kwargs)
            return [
                kline_row(
                    int((start_key + i * H1).timestamp() * 1000),
                    interval_ms=interval_ms,
                )
                for i in range(3)
            ]

    provider = _FakeProvider()
    service = TradingModeMarketDataService(provider)
    candles = service.get_bounded_history(
        symbol="BTCUSDT",
        timeframe="H1",
        start_key=start_key,
        end_key=end_key,
        reference_time=reference,
    )
    call = provider.calls[0]
    # The outbound request is bounded by the exact inclusive keys.
    assert call["start_ms"] == int(start_key.timestamp() * 1000)
    assert call["end_ms"] == int(end_key.timestamp() * 1000)
    assert [c.open_time for c in candles] == [start_key + i * H1 for i in range(3)]

    # And what A11D persists as the proven window is those same keys.
    signal = _crypto_signal()
    bounded = fk.FakeBoundedBinance(
        [
            fk.binance_candle(
                signal.first_admissible_market_key + i * H1,
                timeframe=signal.timeframe,
            )
            for i in range(3)
        ]
    )
    outcome = CryptoForwardAcquisition(bounded).acquire(
        signal,
        next_market_key=signal.first_admissible_market_key,
        reference_time=signal.first_admissible_market_key + 3 * H1,
    )
    assert outcome.requested_window_start == bounded.calls[0]["start_key"]
    assert outcome.requested_window_end == bounded.calls[0]["end_key"]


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
