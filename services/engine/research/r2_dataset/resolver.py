"""R2A symmetric ATR first-touch direction resolver.

A research-only resolver, modeled closely on the accepted
``app/backtest/barriers.py`` open-first scan / lower-timeframe ambiguity
machinery, but deliberately diverging from it in exactly one place: where
Phase 7's frozen ``AMBIGUOUS_SL_FIRST`` fallback is appropriate for
conservative trade P&L, a symmetric direction label must never guess — an
unresolved same-bar touch of both barriers becomes ``UNAVAILABLE_AMBIGUOUS``,
never a direction. ``app/backtest/barriers.py`` itself is never imported or
modified; this module reuses only the pure ``Candle`` type and the frozen
lower-timeframe preference mapping (as a local, frozen R2 constant).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

from .protocol import LOWER_TIMEFRAME_PREFERENCE

_ESCALATE = "escalate"


@dataclass(frozen=True)
class DirectionResult:
    direction_class: str  # BUY | SELL | NO_TRADE | UNAVAILABLE
    resolution: str
    occurred_at: datetime | None


@dataclass(frozen=True)
class _Hit:
    direction_class: str
    occurred_at: datetime
    resolution: str


def _scan(
    *, upper: Decimal, lower: Decimal, candles: Sequence[Candle], on_ambiguous: str
) -> _Hit | Candle | None:
    """Scan ``candles`` chronologically, open first.

    Returns a ``_Hit`` when a barrier resolves, the ambiguous ``Candle`` when
    ``on_ambiguous == "escalate"`` and one candle spans both barriers, or
    ``None`` when no barrier is touched by any candle in ``candles``.
    """
    for candle in candles:
        o, h, low = candle.open, candle.high, candle.low
        gap_at = candle.open_time
        intrabar_at = candle.close_time

        if o >= upper:
            return _Hit("BUY", gap_at, "UPPER_GAP")
        if o <= lower:
            return _Hit("SELL", gap_at, "LOWER_GAP")

        upper_hit = h >= upper
        lower_hit = low <= lower

        if upper_hit and lower_hit:
            if on_ambiguous == _ESCALATE:
                return candle
            return None  # unresolved at this timeframe; caller tries the next one
        if upper_hit:
            return _Hit("BUY", intrabar_at, "UPPER_INTRABAR")
        if lower_hit:
            return _Hit("SELL", intrabar_at, "LOWER_INTRABAR")

    return None


def _covering_slice(base: Candle, lower: Sequence[Candle], *, ratio: int) -> list[Candle] | None:
    """Identical OHLC/temporal-completeness contract to
    ``app.backtest.barriers._covering_slice`` (§15): exact expected bar
    count, exact temporal bounds, and exact OHLC reconstruction of ``base``.
    A lower slice that is temporally complete but does not reconstruct
    ``base``'s OHLC exactly is unusable."""
    sub = [c for c in lower if c.open_time >= base.open_time and c.close_time <= base.close_time]
    if len(sub) != ratio:
        return None
    if sub[0].open_time != base.open_time:
        return None
    if sub[-1].close_time != base.close_time:
        return None
    if sub[0].open != base.open:
        return None
    if sub[-1].close != base.close:
        return None
    if max(c.high for c in sub) != base.high:
        return None
    if min(c.low for c in sub) != base.low:
        return None
    return sub


def _resolve_ambiguous(
    *,
    upper: Decimal,
    lower: Decimal,
    ambiguous: Candle,
    base_timeframe: str,
    lower_candidates: Sequence[tuple[str, Sequence[Candle]]],
) -> DirectionResult:
    base_seconds = TIMEFRAME_SECONDS[base_timeframe]
    for lower_tf, lower_series in lower_candidates:
        ratio = base_seconds // TIMEFRAME_SECONDS[lower_tf]
        sub = _covering_slice(ambiguous, lower_series, ratio=ratio)
        if sub is None:
            continue  # partial/inconsistent coverage is never used; try next
        hit = _scan(upper=upper, lower=lower, candles=sub, on_ambiguous="unresolved")
        if hit is None:
            continue  # this lower timeframe left it unresolved; try the next one
        # `_scan` with on_ambiguous != "escalate" never returns a bare Candle
        assert isinstance(hit, _Hit)
        resolution = (
            "LOWER_TIMEFRAME_UPPER" if hit.direction_class == "BUY" else "LOWER_TIMEFRAME_LOWER"
        )
        return DirectionResult(hit.direction_class, resolution, hit.occurred_at)

    return DirectionResult("UNAVAILABLE", "UNAVAILABLE_AMBIGUOUS", ambiguous.close_time)


def resolve_direction(
    *,
    upper_barrier: Decimal,
    lower_barrier: Decimal,
    series: Sequence[Candle],
    entry_index: int,
    label_expires_at: datetime,
    base_timeframe: str,
    lower_candidates: Sequence[tuple[str, Sequence[Candle]]] = (),
) -> DirectionResult:
    """Resolve BUY / SELL / NO_TRADE / UNAVAILABLE for one R2A row.

    ``series`` is the validated base segment series; ``entry_index`` is the
    index of the next-bar entry candle. Only candles with
    ``close_time <= label_expires_at`` are in the horizon. A truncated
    horizon is ``UNAVAILABLE_TRUNCATED``, never ``NO_TRADE``.
    """
    horizon = [c for c in series[entry_index:] if c.close_time <= label_expires_at]
    if not horizon:
        return DirectionResult("UNAVAILABLE", "UNAVAILABLE_TRUNCATED", None)

    fully_covered = series[-1].close_time >= label_expires_at

    hit = _scan(upper=upper_barrier, lower=lower_barrier, candles=horizon, on_ambiguous=_ESCALATE)
    if isinstance(hit, _Hit):
        return DirectionResult(hit.direction_class, hit.resolution, hit.occurred_at)
    if isinstance(hit, Candle):
        return _resolve_ambiguous(
            upper=upper_barrier,
            lower=lower_barrier,
            ambiguous=hit,
            base_timeframe=base_timeframe,
            lower_candidates=lower_candidates,
        )

    # no barrier touched across the available horizon
    if fully_covered:
        final = horizon[-1]
        return DirectionResult("NO_TRADE", "TIME_EXPIRED", final.close_time)
    return DirectionResult("UNAVAILABLE", "UNAVAILABLE_TRUNCATED", None)


__all__ = ["DirectionResult", "LOWER_TIMEFRAME_PREFERENCE", "resolve_direction"]
