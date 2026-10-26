"""V2 market-data acquisition: dynamic multi-timeframe history window over the
accepted ``BinanceSpotProvider``, producing a normalized, validated,
closed-candle sequence for the expanded seven-timeframe domain.

Reuses unmodified: ``BinanceSpotProvider``, ``parse_kline_row``,
``validate_candle``, ``validate_sequence``, ``filter_closed``, ``Candle``.
Never uses ``app.market_data.service.MarketDataService`` — its public
validation is intentionally frozen to ``M15``/``H1``/``H4`` — this is a new
v2 orchestration path, not a legacy timeframe expansion, and it never
mutates that module.

No production clock, retries, caching, or concurrency: ``reference_time`` is
an explicit caller input, keeping this service deterministic and easily
testable offline. A8C owns analysis-request clock orchestration.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.market_data.binance import BinanceSpotProvider
from app.market_data.errors import InvalidDateRange
from app.market_data.models import Candle
from app.market_data.parsing import parse_kline_row
from app.market_data.symbols import validate_symbol
from app.market_data.validation import filter_closed, validate_candle, validate_sequence

from .domain import TIMEFRAME_SECONDS_V2, binance_interval_v2, interval_ms_v2, validate_timeframe_v2

#: Seconds in one day — used to derive the 24h-return warm-up requirement.
SECONDS_PER_DAY = 86_400

#: The accepted v0.1 `ANALYSIS_HISTORY_BARS` floor, carried into v2.
ANALYSIS_HISTORY_FLOOR_BARS_V2 = 140

#: Operational forming-candle safety margin, mirroring v0.1's
#: `_HISTORY_MARGIN_BARS` concept. Not part of feature readiness itself.
HISTORY_MARGIN_BARS_V2 = 5


def bars_per_24h_v2(timeframe: str) -> int:
    canonical = validate_timeframe_v2(timeframe)
    return SECONDS_PER_DAY // TIMEFRAME_SECONDS_V2[canonical]


def required_closed_history_bars(timeframe: str) -> int:
    """``max(140, bars_per_24h(timeframe) + 1)`` — frozen by the accepted A8A
    design (docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md §7)."""
    return max(ANALYSIS_HISTORY_FLOOR_BARS_V2, bars_per_24h_v2(timeframe) + 1)


def _require_utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidDateRange(f"{field} must be timezone-aware (ISO-8601 with offset)")
    return value.astimezone(UTC)


class TradingModeMarketDataService:
    def __init__(self, provider: BinanceSpotProvider) -> None:
        self._provider = provider

    def get_analysis_history(
        self,
        *,
        symbol: str,
        timeframe: str,
        reference_time: datetime,
    ) -> list[Candle]:
        """Fetch, parse, validate, and filter the closed-candle history window
        the dynamic v2 history requirement needs for ``timeframe``.

        No history is padded, synthesized, silently repaired, or fabricated;
        a gap or integrity violation in the returned data is an error, never
        a repair.
        """
        canonical_symbol = validate_symbol(symbol)
        canonical_timeframe = validate_timeframe_v2(timeframe)
        reference_time = _require_utc(reference_time, "reference_time")

        step_seconds = TIMEFRAME_SECONDS_V2[canonical_timeframe]
        total_bars = required_closed_history_bars(canonical_timeframe) + HISTORY_MARGIN_BARS_V2
        start = reference_time - timedelta(seconds=step_seconds * total_bars)
        end = reference_time

        step_ms = interval_ms_v2(canonical_timeframe)
        raw_rows = self._provider.fetch_klines(
            symbol=canonical_symbol,
            interval=binance_interval_v2(canonical_timeframe),
            start_ms=int(start.timestamp() * 1000),
            end_ms=int(end.timestamp() * 1000),
            interval_ms=step_ms,
        )

        fetched_at = reference_time
        candles = [
            parse_kline_row(
                row,
                symbol=canonical_symbol,
                timeframe=canonical_timeframe,
                fetched_at=fetched_at,
            )
            for row in raw_rows
        ]
        for candle in candles:
            validate_candle(candle)
        validate_sequence(candles, interval_ms=step_ms)

        return filter_closed(candles, fetched_at)

    def get_bounded_history(
        self,
        *,
        symbol: str,
        timeframe: str,
        start_key: datetime,
        end_key: datetime,
        reference_time: datetime,
    ) -> list[Candle]:
        """Closed candles for an **exact inclusive canonical key range**.

        Additive, and deliberately a sibling of `get_analysis_history()`
        rather than a change to it: that method requests its own rolling
        analysis window (`reference_time - required_history`) and accepts no
        caller range, so a caller that persists its *desired* range as the
        range actually requested would be recording a request that never
        happened. Forward tracking needs the real outbound bounds to be the
        ones it later claims as durable coverage evidence.

        Every primitive is the accepted one -- the same
        `BinanceSpotProvider`, `parse_kline_row`, `validate_candle`,
        `validate_sequence`, `filter_closed` and canonical timeframe
        mapping. No second Binance adapter exists.

        `start_key`/`end_key` are canonical **bar-open** keys, both
        inclusive. The accepted provider's own contract is `[start, end)`
        with an **exclusive** end, so the inclusive final key is translated
        by one canonical interval below; the provider is not modified. The
        outbound request is bounded by exactly these keys, so the returned
        set is exactly what was asked for, and nothing is padded,
        synthesized or repaired.
        """
        canonical_symbol = validate_symbol(symbol)
        canonical_timeframe = validate_timeframe_v2(timeframe)
        reference_time = _require_utc(reference_time, "reference_time")
        start_key = _require_utc(start_key, "start_key")
        end_key = _require_utc(end_key, "end_key")
        if end_key < start_key:
            raise InvalidDateRange("end_key must not precede start_key")

        step_ms = interval_ms_v2(canonical_timeframe)
        # The accepted provider contract is `[start_ms, end_ms)` -- end
        # **exclusive**: `fetch_klines()` paginates `while cursor < end_ms`
        # and discards every row whose `open_time >= end_ms`. So an
        # inclusive final open key must be translated by adding one
        # canonical interval, or the last wanted bar is silently dropped
        # and, when `start_key == end_key`, the provider is never called at
        # all. `BinanceSpotProvider` and its frozen `[start, end)`
        # semantics are not changed; the translation lives here.
        raw_rows = self._provider.fetch_klines(
            symbol=canonical_symbol,
            interval=binance_interval_v2(canonical_timeframe),
            start_ms=int(start_key.timestamp() * 1000),
            end_ms=int(end_key.timestamp() * 1000) + step_ms,
            interval_ms=step_ms,
        )
        candles = [
            parse_kline_row(
                row,
                symbol=canonical_symbol,
                timeframe=canonical_timeframe,
                fetched_at=reference_time,
            )
            for row in raw_rows
        ]
        for candle in candles:
            validate_candle(candle)
        validate_sequence(candles, interval_ms=step_ms)
        # Only keys genuinely inside the requested range, and only closed
        # ones: a provider returning more than it was asked for must not
        # widen what the caller believes it requested.
        inside = [
            candle
            for candle in candles
            if start_key <= candle.open_time <= end_key
        ]
        return filter_closed(inside, reference_time)
