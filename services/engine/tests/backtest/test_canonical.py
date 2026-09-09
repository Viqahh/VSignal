"""Context-independent canonical Decimal serialization + a literal golden
dataset hash (§4)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext

import pytest

from app.backtest import canonical_decimal, dataset_version
from app.backtest.errors import BacktestInputError
from app.market_data.models import Candle

D = Decimal

# Golden dataset hash — computed independently (manual byte-stream reconstruction),
# NOT via the production serializer. See the module that produced it in review notes.
_GOLDEN_HASH = "vsignal-dataset-v1:fb995deb2a061c3c8bad2bd1b6e5a983ac8a8db106381bf11cfa08fdc262b9e5"


@pytest.mark.parametrize(
    "value, expected",
    [
        (D("100"), "100"),
        (D("100.0"), "100"),
        (D("100.000"), "100"),
        (D("1E+2"), "100"),
        (D("100.50"), "100.5"),
        (D("0.001"), "0.001"),
        (D("0"), "0"),
        (D("-0"), "0"),
        (D("-0.0"), "0"),
        (D("-1.5"), "-1.5"),
        (D("0.12345678"), "0.12345678"),
    ],
)
def test_canonical_decimal_values(value, expected):
    assert canonical_decimal(value) == expected


def test_numerically_equal_decimals_serialize_identically():
    forms = [canonical_decimal(D(x)) for x in ("100", "100.0", "100.000")]
    assert forms == ["100", "100", "100"]


def test_high_precision_decimal_is_not_rounded():
    raw = "1.234567890123456789012345678901234567891"  # 40 significant digits, no trailing zero
    assert canonical_decimal(D(raw)) == raw
    # and even inside a tiny-precision context it must not round
    with localcontext() as ctx:
        ctx.prec = 4
        assert canonical_decimal(D(raw)) == raw


@pytest.mark.parametrize("bad", [D("NaN"), D("sNaN"), D("Infinity"), D("-Infinity"), 100.0, "100"])
def test_canonical_decimal_rejects_non_decimal_or_non_finite(bad):
    with pytest.raises(BacktestInputError):
        canonical_decimal(bad)


def _golden_candles():
    def c(ot, o, h, low, cl, v, qv, tc):
        return Candle(
            symbol="BTCUSDT",
            timeframe="H1",
            open_time=ot,
            close_time=ot + timedelta(hours=1) - timedelta(milliseconds=1),
            open=D(o),
            high=D(h),
            low=D(low),
            close=D(cl),
            volume=D(v),
            quote_volume=D(qv),
            trade_count=tc,
            is_closed=True,
            fetched_at=datetime(2030, 1, 1, tzinfo=UTC),
        )

    a = c(datetime(2024, 1, 1, tzinfo=UTC), "100", "105", "99", "102.5", "10", "1000", 7)
    b = c(datetime(2024, 1, 1, 1, tzinfo=UTC), "102.5", "103", "100.25", "101", "12.5", "1262.5", 9)
    return {("BTCUSDT", "H1"): [a, b]}


def test_literal_golden_dataset_hash():
    assert dataset_version(_golden_candles()) == _GOLDEN_HASH


def test_dataset_version_is_decimal_context_independent():
    datasets = _golden_candles()
    with localcontext() as ctx:
        ctx.prec = 3
        assert dataset_version(datasets) == _GOLDEN_HASH
    with localcontext() as ctx:
        ctx.prec = 60
        assert dataset_version(datasets) == _GOLDEN_HASH
