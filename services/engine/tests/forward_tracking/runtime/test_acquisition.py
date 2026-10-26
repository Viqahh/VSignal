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

    fetch = fk.FakeBinanceHistory([raw])
    outcome = CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert len(outcome.bars) == 1
    # Exactly the canonical boundary A11C's own-timeframe check requires.
    assert outcome.bars[0].close_time == key + H1
    assert outcome.bars[0].market_key == key


def test_the_requested_window_is_inclusive_canonical_keys() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    fetch = fk.FakeBinanceHistory([])
    outcome = CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=key, reference_time=key + 3 * H1
    )
    # Three bars have closed by `reference_time`: keys k, k+1h, k+2h.
    assert outcome.requested_window_start == key
    assert outcome.requested_window_end == key + 2 * H1
    assert outcome.requested_timeframe == signal.timeframe


def test_no_pre_causal_evidence_is_ever_requested() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    outcome = CryptoForwardAcquisition(fk.FakeBinanceHistory([])).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert outcome.requested_window_start >= signal.first_admissible_market_key


def test_an_in_progress_bar_is_not_acquired_as_evidence() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    forming = fk.binance_candle(key, timeframe=signal.timeframe, is_closed=False)
    outcome = CryptoForwardAcquisition(fk.FakeBinanceHistory([forming])).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert outcome.bars == ()
    assert outcome.coverage_watermark is None


def test_a_bar_outside_the_window_is_dropped() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    stale = fk.binance_candle(key - H1, timeframe=signal.timeframe)
    outcome = CryptoForwardAcquisition(fk.FakeBinanceHistory([stale])).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert outcome.bars == ()


# -- the watermark is what the response proves ---------------------------


def test_the_watermark_is_the_newest_returned_key() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    fetch = fk.FakeBinanceHistory(
        [fk.binance_candle(key, timeframe=signal.timeframe)]
    )
    outcome = CryptoForwardAcquisition(fetch).acquire(
        signal, next_market_key=key, reference_time=key + 3 * H1
    )
    # Asked for three keys, answered with one: only one is proven.
    assert outcome.requested_window_end == key + 2 * H1
    assert outcome.coverage_watermark == key


def test_the_watermark_never_exceeds_the_requested_end() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    extra = fk.binance_candle(key + 5 * H1, timeframe=signal.timeframe)
    outcome = CryptoForwardAcquisition(
        fk.FakeBinanceHistory([fk.binance_candle(key, timeframe=signal.timeframe), extra])
    ).acquire(signal, next_market_key=key, reference_time=key + 2 * H1)
    assert outcome.coverage_watermark is not None
    assert outcome.coverage_watermark <= outcome.requested_window_end


def test_an_empty_response_proves_no_watermark() -> None:
    signal = _crypto_signal()
    key = signal.first_admissible_market_key
    outcome = CryptoForwardAcquisition(fk.FakeBinanceHistory([])).acquire(
        signal, next_market_key=key, reference_time=key + 2 * H1
    )
    assert outcome.coverage_watermark is None
    assert outcome.failure is None  # not a failure, simply nothing proven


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
        fk.FakeBinanceHistory(error=error)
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
    fetch = fk.FakeBinanceHistory([])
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
        CryptoForwardAcquisition(fk.FakeBinanceHistory([])).acquire(
            signal,
            next_market_key=signal.first_admissible_market_key + timedelta(minutes=7),
            reference_time=signal.first_admissible_market_key + 3 * H1,
        )
