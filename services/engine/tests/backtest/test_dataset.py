"""Dataset validation + deterministic dataset version hash (§§3, 6-7, 21)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from app.backtest import dataset_version, validate_datasets
from app.backtest.errors import BacktestInputError
from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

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


# --------------------------------------------------------------------------- #
# §3 — numeric + candle-time boundary hardening
# --------------------------------------------------------------------------- #

_T0 = datetime(2024, 1, 1, tzinfo=UTC)


def _raw_candle(**overrides):
    fields = dict(
        symbol="BTCUSDT",
        timeframe="H1",
        open_time=_T0,
        close_time=_T0 + timedelta(hours=1) - timedelta(milliseconds=1),
        open=D("100"),
        high=D("101"),
        low=D("99"),
        close=D("100"),
        volume=D("10"),
        quote_volume=D("1000"),
        trade_count=5,
        is_closed=True,
        fetched_at=_T0 + timedelta(days=365),
    )
    fields.update(overrides)
    # model_construct bypasses pydantic so a NaN/Inf Decimal can be injected
    return Candle.model_construct(**fields)


@pytest.mark.parametrize("field", ["open", "high", "low", "close"])
@pytest.mark.parametrize("bad", [D("NaN"), D("sNaN"), D("Infinity"), D("-Infinity")])
def test_non_finite_price_rejected(field, bad):
    with pytest.raises(BacktestInputError):
        validate_datasets({("BTCUSDT", "H1"): [_raw_candle(**{field: bad})]})


@pytest.mark.parametrize("field", ["volume", "quote_volume"])
@pytest.mark.parametrize("bad", [D("NaN"), D("Infinity"), D("-1")])
def test_bad_volume_rejected(field, bad):
    with pytest.raises(BacktestInputError):
        validate_datasets({("BTCUSDT", "H1"): [_raw_candle(**{field: bad})]})


@pytest.mark.parametrize(
    "prices",
    [
        {"open": D("0"), "high": D("0"), "low": D("0"), "close": D("0")},
        {"open": D("-5"), "high": D("-4"), "low": D("-6"), "close": D("-5")},
        {"low": D("0")},
    ],
)
def test_zero_or_negative_price_rejected(prices):
    with pytest.raises(BacktestInputError):
        validate_datasets({("BTCUSDT", "H1"): [_raw_candle(**prices)]})


@pytest.mark.parametrize("timeframe", ["M15", "H1", "H4"])
def test_malformed_close_time_rejected(timeframe):
    interval = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    good = series([(100, 101, 99, 100)], timeframe=timeframe)[0]
    # close_time one interval after open (missing the -1ms Binance convention)
    bad = good.model_copy(update={"close_time": good.open_time + interval})
    with pytest.raises(BacktestInputError, match="non-canonical close_time"):
        validate_datasets({("BTCUSDT", timeframe): [bad]})


def test_canonical_candles_still_accepted_for_every_timeframe():
    for timeframe in ("M15", "H1", "H4"):
        validate_datasets({("BTCUSDT", timeframe): series(_OHLC, timeframe=timeframe)})
