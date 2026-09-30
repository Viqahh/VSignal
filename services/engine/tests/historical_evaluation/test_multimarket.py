from __future__ import annotations

import dataclasses
from datetime import timedelta
from decimal import Decimal

import pytest

from app.historical_evaluation import (
    HistoricalResolution,
    TargetState,
    resolve_target_historical,
)
from app.historical_evaluation.dataset import (
    DATASET_PROVIDER_IDENTITY,
    DATASET_SYMBOLS,
    DATASET_TIMEFRAMES,
    scan_series,
)
from app.historical_evaluation.domain import HISTORICAL_DATASET_VERSION
from app.historical_evaluation.multimarket import (
    ACCEPTED_CRYPTO_DATASET_HASH,
    HISTORICAL_UNIVERSE,
    PROPOSED_MULTI_MARKET_DATASET_VERSION,
    HistoricalAssetClass,
    HistoricalEligibility,
    historical_contract_for,
)
from app.historical_evaluation.sessions import SessionFamily

from .dataset_helpers import TEST_WINDOW_END, TEST_WINDOW_START, full_day
from .helpers import EPSILON, ORIGIN
from .helpers import series as outcome_series

ALL_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")


def test_crypto_remains_exactly_eligible_on_the_accepted_dataset() -> None:
    assert DATASET_SYMBOLS == ("BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT")
    assert DATASET_TIMEFRAMES == ALL_TIMEFRAMES
    for symbol in DATASET_SYMBOLS:
        contract = HISTORICAL_UNIVERSE[symbol]
        assert contract.eligibility is HistoricalEligibility.ELIGIBLE
        assert contract.eligible_timeframes == ALL_TIMEFRAMES
        assert contract.runtime_verified_timeframes == ()
        assert contract.session_family is SessionFamily.CRYPTO_24_7
        assert contract.historical_provider_identity == DATASET_PROVIDER_IDENTITY
        assert contract.historical_dataset_version == HISTORICAL_DATASET_VERSION
        assert contract.historical_dataset_hash == ACCEPTED_CRYPTO_DATASET_HASH
        with pytest.raises(dataclasses.FrozenInstanceError):
            contract.eligibility = HistoricalEligibility.PARTIAL  # type: ignore[misc]

    assert HISTORICAL_DATASET_VERSION == "historical-dataset-v0.1"
    assert ACCEPTED_CRYPTO_DATASET_HASH == (
        "ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7"
    )


@pytest.mark.parametrize("symbol", ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"))
def test_forex_is_partial_not_historically_eligible(symbol: str) -> None:
    contract = historical_contract_for(symbol.lower())
    assert contract.asset_class is HistoricalAssetClass.FOREX
    assert contract.eligibility is HistoricalEligibility.PARTIAL
    assert contract.eligible_timeframes == ()
    assert contract.runtime_verified_timeframes == ALL_TIMEFRAMES
    assert contract.session_family is SessionFamily.OTC_WEEKDAY


@pytest.mark.parametrize("symbol", ("XAUUSD", "XAGUSD"))
def test_metals_are_partial_not_historically_eligible(symbol: str) -> None:
    contract = historical_contract_for(symbol)
    assert contract.asset_class is HistoricalAssetClass.METAL
    assert contract.eligibility is HistoricalEligibility.PARTIAL
    assert contract.eligible_timeframes == ()
    assert contract.runtime_verified_timeframes == ALL_TIMEFRAMES
    assert contract.session_family is SessionFamily.OTC_WEEKDAY


def test_cash_indices_are_partial_at_only_the_verified_runtime_cells() -> None:
    assert HISTORICAL_UNIVERSE["NDX"].runtime_verified_timeframes == ALL_TIMEFRAMES
    assert HISTORICAL_UNIVERSE["SPX"].runtime_verified_timeframes == ("D1",)
    assert HISTORICAL_UNIVERSE["DJI"].runtime_verified_timeframes == ("D1",)
    for symbol in ("NDX", "SPX", "DJI"):
        contract = HISTORICAL_UNIVERSE[symbol]
        assert contract.eligibility is HistoricalEligibility.PARTIAL
        assert contract.eligible_timeframes == ()
        assert contract.session_family is SessionFamily.CASH_INDEX_EXCHANGE


def test_reference_only_energy_and_unavailable_dax_stay_unsupported() -> None:
    for symbol in ("WTIUSD", "BRENTUSD", "DAX40"):
        contract = HISTORICAL_UNIVERSE[symbol]
        assert contract.eligibility is HistoricalEligibility.UNSUPPORTED
        assert contract.eligible_timeframes == ()
        assert contract.runtime_verified_timeframes == ()
    assert "DAILY_REFERENCE" in HISTORICAL_UNIVERSE["WTIUSD"].reason
    assert "DAILY_REFERENCE" in HISTORICAL_UNIVERSE["BRENTUSD"].reason


def test_frozen_universe_contains_no_proxy_identity() -> None:
    assert set(HISTORICAL_UNIVERSE) == {
        # Live-only product; explicitly historically unsupported.
        "US100",
        "BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT",
        "EURUSD", "GBPUSD", "USDJPY", "AUDUSD",
        "XAUUSD", "XAGUSD", "WTIUSD", "BRENTUSD",
        "SPX", "DJI", "NDX", "DAX40",
    }
    assert set(HISTORICAL_UNIVERSE).isdisjoint(
        {"SPY", "QQQ", "DIA", "IVV", "VOO", "ES", "NQ", "YM", "FDAX"}
    )
    with pytest.raises(TypeError):
        HISTORICAL_UNIVERSE["SPY"] = HISTORICAL_UNIVERSE["SPX"]  # type: ignore[index]


def test_v02_is_identity_only_and_not_a_materialized_manifest() -> None:
    assert PROPOSED_MULTI_MARKET_DATASET_VERSION == "historical-dataset-v0.2"
    assert not hasattr(
        __import__("app.historical_evaluation.multimarket", fromlist=["x"]),
        "MULTI_MARKET_DATASET_HASH",
    )


def test_accepted_crypto_dataset_scanner_behavior_is_unchanged() -> None:
    scan = scan_series(
        full_day("H1"),
        symbol="BTCUSDT",
        timeframe="H1",
        window_start=TEST_WINDOW_START,
        window_end=TEST_WINDOW_END,
    )
    assert scan.summary.candle_count == 24
    assert scan.gaps == ()
    assert scan.summary.segment_count == 1


def test_accepted_crypto_outcome_behavior_is_unchanged() -> None:
    candles = outcome_series(
        "H1",
        [("100", "100", "100", "100"), ("100", "115", "99", "112")],
    )
    result = resolve_target_historical(
        side="BUY",
        stop=Decimal("90"),
        target=Decimal("110"),
        series=candles,
        entry_index=1,
        base_timeframe="H1",
        expires_at=ORIGIN + 2 * timedelta(hours=1) - EPSILON,
    )
    assert result.state is TargetState.TP_HIT
    assert result.resolution is HistoricalResolution.TARGET_INTRABAR
