"""Parse raw Binance Spot ``/api/v3/klines`` rows into normalized candles.

Binance row layout (only the fields Phase 2 uses):

    [0] open time (ms)        [5] volume
    [1] open                  [6] close time (ms)
    [2] high                  [7] quote asset volume
    [3] low                   [8] number of trades
    [4] close

Malformed rows raise ``MarketDataInvalid`` — nothing is silently padded or
coerced.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation

from .errors import MarketDataInvalid
from .models import Candle

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_MIN_ROW_FIELDS = 9


def ms_to_utc(value: object) -> datetime:
    """Convert integer milliseconds since the Unix epoch to a UTC datetime."""
    if isinstance(value, bool) or not isinstance(value, int):
        # Binance sends integers; reject strings/floats/bools rather than guess.
        raise MarketDataInvalid(f"timestamp is not an integer: {value!r}")
    try:
        return _EPOCH + timedelta(milliseconds=value)
    except (OverflowError, ValueError, OSError) as exc:
        raise MarketDataInvalid(f"timestamp is out of range: {value!r}") from exc


def _decimal(value: object, field: str) -> Decimal:
    if isinstance(value, bool):
        raise MarketDataInvalid(f"{field} is not a number: {value!r}")
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise MarketDataInvalid(f"{field} is not a valid decimal: {value!r}") from exc
    if not parsed.is_finite():
        # rejects NaN, sNaN, Infinity, -Infinity — never valid market data
        raise MarketDataInvalid(f"{field} is not a finite decimal: {value!r}")
    return parsed


def _int(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise MarketDataInvalid(f"{field} is not an integer: {value!r}")
    return value


def parse_kline_row(
    row: object,
    *,
    symbol: str,
    timeframe: str,
    fetched_at: datetime,
) -> Candle:
    if not isinstance(row, (list, tuple)):
        raise MarketDataInvalid(f"kline row is not an array: {type(row).__name__}")
    if len(row) < _MIN_ROW_FIELDS:
        raise MarketDataInvalid(f"kline row has {len(row)} fields, need >= {_MIN_ROW_FIELDS}")

    open_time = ms_to_utc(row[0])
    close_time = ms_to_utc(row[6])

    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=open_time,
        close_time=close_time,
        open=_decimal(row[1], "open"),
        high=_decimal(row[2], "high"),
        low=_decimal(row[3], "low"),
        close=_decimal(row[4], "close"),
        volume=_decimal(row[5], "volume"),
        quote_volume=_decimal(row[7], "quote_volume"),
        trade_count=_int(row[8], "trade_count"),
        is_closed=close_time <= fetched_at,
        fetched_at=fetched_at,
    )
