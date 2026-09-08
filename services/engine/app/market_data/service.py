"""Market-data orchestration: validate request -> fetch -> parse -> check -> filter.

Range convention (documented, enforced): ``start`` inclusive, ``end`` exclusive,
i.e. ``start <= candle.open_time < end``. Both bounds must be timezone-aware.
Only closed candles are returned.
"""

from __future__ import annotations

from datetime import UTC, datetime

from .binance import BinanceSpotProvider
from .errors import InvalidDateRange
from .models import Candle
from .parsing import parse_kline_row
from .symbols import binance_interval, interval_ms, validate_symbol, validate_timeframe
from .validation import filter_closed, validate_candle, validate_sequence

#: Reject requests that would need more than this many pages of 1000 candles.
#: Keeps a single call bounded without silently truncating the result.
MAX_PAGES_PER_REQUEST = 50
_MAX_CANDLES_PER_REQUEST = MAX_PAGES_PER_REQUEST * BinanceSpotProvider.MAX_PAGE_SIZE


def _require_utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidDateRange(f"{field} must be timezone-aware (ISO-8601 with offset)")
    return value.astimezone(UTC)


def _to_ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


class MarketDataService:
    def __init__(self, provider: BinanceSpotProvider) -> None:
        self._provider = provider

    def get_candles(
        self,
        *,
        symbol: str,
        timeframe: str,
        start: datetime,
        end: datetime,
        reference_time: datetime | None = None,
    ) -> list[Candle]:
        symbol = validate_symbol(symbol)
        timeframe = validate_timeframe(timeframe)
        start = _require_utc(start, "start")
        end = _require_utc(end, "end")
        if start >= end:
            raise InvalidDateRange("start must be strictly before end")

        step_ms = interval_ms(timeframe)
        span_ms = _to_ms(end) - _to_ms(start)
        if span_ms // step_ms > _MAX_CANDLES_PER_REQUEST:
            raise InvalidDateRange(
                f"requested range spans more than {_MAX_CANDLES_PER_REQUEST} "
                f"{timeframe} candles; narrow the range"
            )

        fetched_at = reference_time or datetime.now(tz=UTC)
        fetched_at = _require_utc(fetched_at, "reference_time")

        raw_rows = self._provider.fetch_klines(
            symbol=symbol,
            interval=binance_interval(timeframe),
            start_ms=_to_ms(start),
            end_ms=_to_ms(end),
            interval_ms=step_ms,
        )

        candles = [
            parse_kline_row(
                row, symbol=symbol, timeframe=timeframe, fetched_at=fetched_at
            )
            for row in raw_rows
        ]
        for candle in candles:
            validate_candle(candle)
        validate_sequence(candles, interval_ms=step_ms)

        return filter_closed(candles, fetched_at)
