"""Dataset validation + deterministic dataset version hash (§§6-7, §21)."""

from datetime import timedelta
from decimal import Decimal

import pytest

from app.backtest import dataset_version, validate_datasets
from app.backtest.errors import BacktestInputError

from .conftest import series

D = Decimal

_OHLC = [(100, 101, 99, 100.5, 10), (100.5, 102, 100, 101, 11), (101, 101.5, 100.2, 100.8, 12)]


def _datasets():
    return {("BTCUSDT", "H1"): series(_OHLC, timeframe="H1")}


def test_hash_format():
    version = dataset_version(_datasets())
    prefix, digest = version.split(":")
    assert prefix == "vsignal-dataset-v1"
    assert len(digest) == 64
    assert digest == digest.lower()
    int(digest, 16)  # hex


def test_insertion_order_does_not_change_hash():
    s_btc = series(_OHLC, timeframe="H1", symbol="BTCUSDT")
    s_eth = series(_OHLC, timeframe="H4", symbol="ETHUSDT")
    a = {("BTCUSDT", "H1"): s_btc, ("ETHUSDT", "H4"): s_eth}
    b = {("ETHUSDT", "H4"): s_eth, ("BTCUSDT", "H1"): s_btc}
    assert dataset_version(a) == dataset_version(b)


def test_changing_only_fetched_at_does_not_change_hash():
    base = _datasets()
    key = ("BTCUSDT", "H1")
    bumped = {
        key: [
            c.model_copy(update={"fetched_at": c.fetched_at + timedelta(days=1)})
            for c in base[key]
        ]
    }
    assert dataset_version(bumped) == dataset_version(base)


def test_changing_market_data_changes_hash():
    base = _datasets()
    key = ("BTCUSDT", "H1")
    changed = {key: list(base[key])}
    changed[key][1] = changed[key][1].model_copy(update={"close": D("101.01")})
    assert dataset_version(changed) != dataset_version(base)


def test_numerically_equal_decimals_hash_equal():
    a = {("BTCUSDT", "H1"): series([(100, 101, 99, 100.0, 10), (100, 101, 99, 100, 10)])}
    b = {
        ("BTCUSDT", "H1"): [
            c.model_copy(update={"close": D("100.00")}) for c in a[("BTCUSDT", "H1")]
        ]
    }
    assert dataset_version(a) == dataset_version(b)


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda d: {}, id="empty"),
        pytest.param(lambda d: {("btcusdt", "H1"): d["BTCUSDT", "H1"]}, id="non-canonical-symbol"),
        pytest.param(lambda d: {("BTCUSDT", "h1"): d["BTCUSDT", "H1"]}, id="non-canonical-tf"),
        pytest.param(lambda d: {("XRPUSDT", "H1"): d["BTCUSDT", "H1"]}, id="unsupported-symbol"),
        pytest.param(lambda d: {("BTCUSDT", "H1"): []}, id="empty-series"),
    ],
)
def test_invalid_datasets_rejected(mutate):
    with pytest.raises(BacktestInputError):
        validate_datasets(mutate(_datasets()))


def test_gap_rejected():
    s = series(_OHLC, timeframe="H1")
    with pytest.raises(BacktestInputError):
        validate_datasets({("BTCUSDT", "H1"): [s[0], s[2]]})  # missing s[1]


def test_unclosed_candle_rejected():
    s = series(_OHLC, timeframe="H1")
    s[-1] = s[-1].model_copy(update={"is_closed": False})
    with pytest.raises(BacktestInputError):
        validate_datasets({("BTCUSDT", "H1"): s})


def test_bad_ohlc_rejected():
    s = series(_OHLC, timeframe="H1")
    s[1] = s[1].model_copy(update={"high": D("1"), "low": D("2")})
    with pytest.raises(BacktestInputError):
        validate_datasets({("BTCUSDT", "H1"): s})


def test_candle_key_mismatch_rejected():
    s = series(_OHLC, timeframe="H1", symbol="BTCUSDT")
    s[0] = s[0].model_copy(update={"symbol": "ETHUSDT"})
    with pytest.raises(BacktestInputError):
        validate_datasets({("BTCUSDT", "H1"): s})


def test_valid_dataset_accepted():
    validate_datasets(_datasets())  # no raise
