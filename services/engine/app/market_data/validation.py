"""Candle integrity checks and sequence validation.

Analysis-ready history must be trustworthy, so violations raise
``MarketDataInvalid`` rather than being repaired. Missing candles are never
fabricated: a gap in the requested sequence is an error.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from .errors import MarketDataInvalid
from .models import Candle


def validate_candle(candle: Candle) -> None:
    """Enforce single-candle invariants."""
    op, hi, lo, cl = candle.open, candle.high, candle.low, candle.close
    at = candle.open_time.isoformat()
    if hi < op or hi < cl:
        raise MarketDataInvalid(
            f"high {hi} below open/close (open={op}, close={cl}) at {at}"
        )
    if lo > op or lo > cl:
        raise MarketDataInvalid(
            f"low {lo} above open/close (open={op}, close={cl}) at {at}"
        )
    if hi < lo:
        raise MarketDataInvalid(f"high {hi} below low {lo} at {at}")
    if candle.volume < 0:
        raise MarketDataInvalid(f"negative volume {candle.volume} at {at}")
    if candle.quote_volume < 0:
        raise MarketDataInvalid(f"negative quote_volume {candle.quote_volume} at {at}")
    if candle.trade_count < 0:
        raise MarketDataInvalid(f"negative trade_count {candle.trade_count} at {at}")
    if candle.open_time >= candle.close_time:
        raise MarketDataInvalid(
            f"open_time {candle.open_time.isoformat()} not before "
            f"close_time {candle.close_time.isoformat()}"
        )


def validate_sequence(candles: Sequence[Candle], *, interval_ms: int) -> None:
    """Enforce ordering, reject duplicates, and reject gaps.

    Expects candles already sorted oldest -> newest. Consecutive open times must
    differ by exactly one interval.
    """
    step = interval_ms / 1000
    for prev, curr in zip(candles, candles[1:], strict=False):
        delta = (curr.open_time - prev.open_time).total_seconds()
        if delta == 0:
            raise MarketDataInvalid(
                f"duplicate candle open_time {curr.open_time.isoformat()}"
            )
        if delta < 0:
            raise MarketDataInvalid(
                f"candles out of chronological order at {curr.open_time.isoformat()}"
            )
        if delta != step:
            missing = int(delta // step) - 1
            raise MarketDataInvalid(
                f"gap of {missing} missing candle(s) between "
                f"{prev.open_time.isoformat()} and {curr.open_time.isoformat()}"
            )


def filter_closed(candles: Iterable[Candle], reference_time) -> list[Candle]:
    """Keep only candles whose close time is at or before ``reference_time``.

    The currently forming candle (close time in the future) is dropped; historical
    closed candles are preserved. Deterministic for a fixed ``reference_time``.
    """
    return [c for c in candles if c.close_time <= reference_time]
