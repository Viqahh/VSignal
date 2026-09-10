"""Triple-barrier outcome resolution (§§10-14).

Pure, deterministic, Decimal comparisons only. Each accepted trade is evaluated
*separately* for TP1 / TP2 / TP3. Future candles never touch Phase 3/4/5 — they
only decide which barrier came first.

Frozen ambiguity policy: ``LOWER_TIMEFRAME_THEN_SL_FIRST``. When one base candle
spans both target and stop, a *fully covering* lower-timeframe series may resolve
the order; otherwise, or if a lower candle is itself ambiguous, the stop wins.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from types import MappingProxyType

from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS

from .models import Outcome, Resolution

#: base timeframe -> lower timeframes to try, in preference order. Frozen part of
#: ``backtest-v0.1`` — a read-only ``MappingProxyType`` over immutable tuples so
#: a caller cannot change outcome resolution at runtime while the report still
#: says ``backtest_version = "backtest-v0.1"``. No registry, no env override.
LOWER_TIMEFRAME_PREFERENCE: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "H4": ("M15", "H1"),
        "H1": ("M15",),
        "M15": (),
    }
)


@dataclass(frozen=True)
class BarrierResult:
    outcome: Outcome
    exit_reference: Decimal | None
    occurred_at: datetime | None
    resolution: Resolution


# --------------------------------------------------------------------------- #
# Per-candle open-first scan
# --------------------------------------------------------------------------- #

_ESCALATE = "escalate"
_SL_FIRST = "sl_first"


@dataclass(frozen=True)
class _Hit:
    outcome: Outcome
    exit_reference: Decimal
    occurred_at: datetime
    resolution: Resolution


def _scan(
    *,
    side: str,
    stop: Decimal,
    target: Decimal,
    candles: Sequence[Candle],
    on_ambiguous: str,
) -> _Hit | Candle | None:
    """Scan ``candles`` chronologically, open first.

    Returns a ``_Hit`` when a barrier resolves, the ambiguous ``Candle`` when
    ``on_ambiguous == "escalate"`` and one candle spans both barriers, or
    ``None`` when no barrier is touched.
    """
    for candle in candles:
        o, h, low = candle.open, candle.high, candle.low
        # A gap is observable at the open; an intrabar touch is timestamped
        # deterministically at the close.
        gap_at = candle.open_time
        intrabar_at = candle.close_time

        if side == "BUY":
            if o <= stop:
                return _Hit(Outcome.LOSS, o, gap_at, Resolution.STOP_GAP)
            if o >= target:
                return _Hit(Outcome.WIN, target, gap_at, Resolution.TARGET_GAP_CAPPED)
            target_hit = h >= target
            stop_hit = low <= stop
        else:  # SELL
            if o >= stop:
                return _Hit(Outcome.LOSS, o, gap_at, Resolution.STOP_GAP)
            if o <= target:
                return _Hit(Outcome.WIN, target, gap_at, Resolution.TARGET_GAP_CAPPED)
            target_hit = low <= target
            stop_hit = h >= stop

        if target_hit and stop_hit:
            if on_ambiguous == _ESCALATE:
                return candle
            return _Hit(Outcome.LOSS, stop, intrabar_at, Resolution.AMBIGUOUS_SL_FIRST)
        if target_hit:
            return _Hit(Outcome.WIN, target, intrabar_at, Resolution.TARGET_INTRABAR)
        if stop_hit:
            return _Hit(Outcome.LOSS, stop, intrabar_at, Resolution.STOP_INTRABAR)

    return None


# --------------------------------------------------------------------------- #
# Lower-timeframe ambiguity resolution
# --------------------------------------------------------------------------- #

def _covering_slice(
    base: Candle, lower: Sequence[Candle], *, ratio: int
) -> list[Candle] | None:
    """Return the lower candles that *fully and consistently cover* ``base``, or
    ``None``.

    Temporal completeness: exact expected bar count, first lower open ==
    ``base.open_time``, final lower close == ``base.close_time``, every lower
    candle contained. The lower series is already globally gap-free, so those
    checks imply contiguity.

    Price consistency (exact ``Decimal`` equality, no volume aggregation):
    ``lower[0].open == base.open``, ``lower[-1].close == base.close``,
    ``max(lower.high) == base.high``, ``min(lower.low) == base.low``. A lower
    slice that is temporally complete but does not reconstruct the base
    candle's OHLC is unusable for ambiguity resolution.
    """
    sub = [
        c
        for c in lower
        if c.open_time >= base.open_time and c.close_time <= base.close_time
    ]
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
    side: str,
    stop: Decimal,
    target: Decimal,
    ambiguous: Candle,
    base_timeframe: str,
    lower_candidates: Sequence[tuple[str, Sequence[Candle]]],
) -> BarrierResult:
    base_seconds = TIMEFRAME_SECONDS[base_timeframe]
    for lower_tf, lower_series in lower_candidates:
        ratio = base_seconds // TIMEFRAME_SECONDS[lower_tf]
        sub = _covering_slice(ambiguous, lower_series, ratio=ratio)
        if sub is None:
            continue  # partial coverage is never used
        hit = _scan(
            side=side, stop=stop, target=target, candles=sub, on_ambiguous=_SL_FIRST
        )
        if isinstance(hit, _Hit):
            if hit.outcome is Outcome.WIN:
                resolution = Resolution.LOWER_TIMEFRAME_TARGET
            elif hit.resolution is Resolution.AMBIGUOUS_SL_FIRST:
                resolution = Resolution.AMBIGUOUS_SL_FIRST
            else:
                resolution = Resolution.LOWER_TIMEFRAME_STOP
            return BarrierResult(
                hit.outcome, hit.exit_reference, hit.occurred_at, resolution
            )
        # no finer data touched a barrier — fall through to SL-first
        break

    return BarrierResult(
        Outcome.LOSS, stop, ambiguous.close_time, Resolution.AMBIGUOUS_SL_FIRST
    )


# --------------------------------------------------------------------------- #
# Public: resolve one target policy
# --------------------------------------------------------------------------- #

def resolve_target(
    *,
    side: str,
    stop: Decimal,
    target: Decimal,
    series: Sequence[Candle],
    entry_index: int,
    expires_at: datetime,
    base_timeframe: str,
    lower_candidates: Sequence[tuple[str, Sequence[Candle]]] = (),
) -> BarrierResult:
    """Resolve WIN / LOSS / EXPIRED / INSUFFICIENT_DATA for one target price.

    ``series`` is the validated base series; ``entry_index`` is the index of the
    entry candle (decision index + 1). Only candles with
    ``close_time <= expires_at`` are in the holding horizon. A truncated dataset
    is ``INSUFFICIENT_DATA``, never ``EXPIRED``.
    """
    horizon = [c for c in series[entry_index:] if c.close_time <= expires_at]
    if not horizon:
        return BarrierResult(Outcome.INSUFFICIENT_DATA, None, None, Resolution.INSUFFICIENT_DATA)

    fully_covered = series[-1].close_time >= expires_at

    hit = _scan(
        side=side, stop=stop, target=target, candles=horizon, on_ambiguous=_ESCALATE
    )
    if isinstance(hit, _Hit):
        return BarrierResult(hit.outcome, hit.exit_reference, hit.occurred_at, hit.resolution)
    if isinstance(hit, Candle):
        return _resolve_ambiguous(
            side=side,
            stop=stop,
            target=target,
            ambiguous=hit,
            base_timeframe=base_timeframe,
            lower_candidates=lower_candidates,
        )

    # no barrier touched across the available horizon
    if fully_covered:
        final = horizon[-1]
        return BarrierResult(
            Outcome.EXPIRED, final.close, final.close_time, Resolution.TIME_EXPIRED
        )
    return BarrierResult(
        Outcome.INSUFFICIENT_DATA, None, None, Resolution.INSUFFICIENT_DATA
    )
