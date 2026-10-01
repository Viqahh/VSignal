"""``historical-outcome-policy-v0.2`` -- the A10-owned historical outcome
resolver.

Pure, deterministic, `Decimal`-only, UTC-only. Given an already-created
barrier geometry and authoritative candles it returns one
``HistoricalTargetOutcome``. It never computes features, never calls
strategy/`AUTO`/risk logic, never reads a wall clock, and never touches a
provider.

**Why A10 owns this.** The accepted Phase 7 resolver
(``app.backtest.barriers.resolve_target``) resolves interval seconds from
the frozen **v1** ``app.market_data.symbols.TIMEFRAME_SECONDS``
(``M15``/``H1``/``H4`` only), and ``services/engine/app/backtest`` is a
frozen legacy production path guarded by the historical research guards.
It therefore cannot be extended to A10's seven-timeframe domain, and must
not be modified. A10A resolved this by giving A10 its own resolver under a
mechanical parity contract (design §9.3, §9.3.1, §9.6).

This module imports **no** private Phase 7 function, never monkey-patches
Phase 7, and uses the accepted public
``app.trading_modes.domain.TIMEFRAME_SECONDS_V2``.

Exactly three intentional divergences from `backtest-v0.1` are permitted:

1. **first-class ``AMBIGUOUS``** -- unresolved ordering is reported, not
   collapsed into a stop-first loss;
2. **expanded timeframes** -- ``M1``/``M5``/``M30``/``D1`` as well;
3. **partial-horizon observation** (Mode B) -- an outcome may resolve
   before the first base candle closes.

Everything else preserves the accepted open-first barrier semantics
exactly.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from types import MappingProxyType
from typing import Protocol

from app.trading_modes.domain import TIMEFRAME_SECONDS_V2

from .domain import HistoricalResolution, HistoricalTargetOutcome, TargetState
from .errors import (
    InconsistentLowerTimeframeInputError,
    InvalidBarrierGeometryError,
    InvalidBarrierSideError,
    NonUtcTimestampError,
    UnsupportedHistoricalTimeframeError,
)

__all__ = [
    "LOWER_TIMEFRAME_PREFERENCE",
    "SUPPORTED_BASE_TIMEFRAMES",
    "OutcomeCandle",
    "resolve_target_historical",
]

#: The three intentional divergences above are unchanged by A10B5. The only
#: A10B5 change to this module is the input *type*, below.


class OutcomeCandle(Protocol):
    """Exactly the fields barrier resolution reads.

    The accepted crypto ``app.market_data.models.Candle`` satisfies it
    unchanged. It is a protocol rather than that model because A10B5 also
    resolves sealed cross-asset bars, which come from Twelve Data / FMP and
    carry no volume: constructing a ``Candle`` for them would have to assert
    ``provider="BINANCE"``, ``market="CRYPTO"`` and a volume that does not
    exist. Nothing about the resolution semantics changes -- this is the
    input boundary widening to the fields that were always the only ones
    read.
    """

    @property
    def symbol(self) -> str: ...
    @property
    def timeframe(self) -> str: ...
    @property
    def open_time(self) -> datetime: ...
    @property
    def close_time(self) -> datetime: ...
    @property
    def open(self) -> Decimal: ...
    @property
    def high(self) -> Decimal: ...
    @property
    def low(self) -> Decimal: ...
    @property
    def close(self) -> Decimal: ...


#: Finest-first lower-timeframe evidence preference, owned by
#: ``historical-outcome-policy-v0.2``. Finest-first is load-bearing: the
#: first *fully covering* candidate decides, so a coarse-first order would
#: forfeit resolution that finer data could have provided. Read-only
#: `MappingProxyType` over immutable tuples -- no registry, no override.
#: Phase 7's own map is untouched.
LOWER_TIMEFRAME_PREFERENCE: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "D1": ("M1", "M5", "M15", "M30", "H1", "H4"),
        "H4": ("M1", "M5", "M15", "M30", "H1"),
        "H1": ("M1", "M5", "M15", "M30"),
        "M30": ("M1", "M5", "M15"),
        "M15": ("M1", "M5"),
        "M5": ("M1",),
        "M1": (),
    }
)

SUPPORTED_BASE_TIMEFRAMES: tuple[str, ...] = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")

_BUY = "BUY"
_SELL = "SELL"
_ESCALATE = "escalate"
_AMBIGUOUS = "ambiguous"


@dataclass(frozen=True)
class _Hit:
    state: TargetState
    #: `None` only for `AMBIGUOUS`, where no authoritative exit barrier is
    #: established. Every resolved outcome carries a `Decimal`.
    exit_reference: Decimal | None
    occurred_at: datetime
    resolution: HistoricalResolution


# --------------------------------------------------------------------------- #
# Input validation (input-contract errors only)
# --------------------------------------------------------------------------- #


def _require_utc(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise NonUtcTimestampError(
            f"{name} must be a timezone-aware UTC (+00:00) datetime, got {value!r}"
        )


def _require_utc_series(candles: Sequence[OutcomeCandle], label: str) -> None:
    """Validate every candle timestamp once, at the pure input boundary.

    The canonical `Candle` model does not mechanically guarantee UTC, so
    the resolver defends its own boundary (D134 P1-2). Timestamps are
    never silently converted -- no `astimezone()` normalization shortcut.
    Deeper helpers do not re-validate.
    """
    for index, candle in enumerate(candles):
        _require_utc(candle.open_time, f"{label}[{index}].open_time")
        _require_utc(candle.close_time, f"{label}[{index}].close_time")


def _require_side(side: str) -> str:
    if side not in (_BUY, _SELL):
        raise InvalidBarrierSideError(f"side must be 'BUY' or 'SELL', got {side!r}")
    return side


def _require_timeframe(timeframe: str, name: str) -> str:
    if timeframe not in TIMEFRAME_SECONDS_V2:
        raise UnsupportedHistoricalTimeframeError(
            f"{name} {timeframe!r} is not an accepted A10 timeframe; "
            f"allowed: {', '.join(SUPPORTED_BASE_TIMEFRAMES)}"
        )
    return timeframe


def _require_geometry(side: str, stop: Decimal, target: Decimal) -> None:
    for name, value in (("stop", stop), ("target", target)):
        if not isinstance(value, Decimal):
            raise InvalidBarrierGeometryError(f"{name} must be a Decimal, never a float")
        if not value.is_finite():
            raise InvalidBarrierGeometryError(f"{name} must be finite, got {value!r}")
    if side == _BUY and target <= stop:
        raise InvalidBarrierGeometryError(
            f"BUY requires target > stop, got target={target} stop={stop}"
        )
    if side == _SELL and target >= stop:
        raise InvalidBarrierGeometryError(
            f"SELL requires target < stop, got target={target} stop={stop}"
        )


# --------------------------------------------------------------------------- #
# Per-candle open-first scan (accepted semantics, A10-owned implementation)
# --------------------------------------------------------------------------- #


def _scan(
    *,
    side: str,
    stop: Decimal,
    target: Decimal,
    candles: Sequence[OutcomeCandle],
    on_ambiguous: str,
) -> _Hit | OutcomeCandle | None:
    """Scan chronologically, open first.

    A gap is observable at the open and is timestamped at ``open_time``; an
    intrabar touch is timestamped deterministically at ``close_time``. A
    target gap is capped at the target price; a stop gap reports the
    observed open. These are the accepted `backtest-v0.1` semantics and
    must not drift.

    Returns a ``_Hit``, the ambiguous ``Candle`` when ``on_ambiguous`` is
    ``escalate`` and one candle spans both barriers, or ``None``.
    """
    for candle in candles:
        o, high, low = candle.open, candle.high, candle.low
        gap_at = candle.open_time
        intrabar_at = candle.close_time

        if side == _BUY:
            if o <= stop:
                return _Hit(TargetState.SL_HIT, o, gap_at, HistoricalResolution.STOP_GAP)
            if o >= target:
                return _Hit(
                    TargetState.TP_HIT, target, gap_at, HistoricalResolution.TARGET_GAP_CAPPED
                )
            target_hit = high >= target
            stop_hit = low <= stop
        else:
            if o >= stop:
                return _Hit(TargetState.SL_HIT, o, gap_at, HistoricalResolution.STOP_GAP)
            if o <= target:
                return _Hit(
                    TargetState.TP_HIT, target, gap_at, HistoricalResolution.TARGET_GAP_CAPPED
                )
            target_hit = low <= target
            stop_hit = high >= stop

        if target_hit and stop_hit:
            if on_ambiguous == _ESCALATE:
                return candle
            # A10 divergence 1: never coerce unknown ordering into a stop-first
            # loss. Phase 7 would return LOSS / AMBIGUOUS_SL_FIRST here.
            # No authoritative exit barrier is established, so none is
            # asserted (D134 P1-1).
            return _Hit(
                TargetState.AMBIGUOUS, None, intrabar_at, HistoricalResolution.AMBIGUOUS_UNRESOLVED
            )
        if target_hit:
            return _Hit(
                TargetState.TP_HIT, target, intrabar_at, HistoricalResolution.TARGET_INTRABAR
            )
        if stop_hit:
            return _Hit(TargetState.SL_HIT, stop, intrabar_at, HistoricalResolution.STOP_INTRABAR)

    return None


# --------------------------------------------------------------------------- #
# Lower-timeframe candidate validation
# --------------------------------------------------------------------------- #


def _validate_series_metadata(lower_tf: str, candles: Sequence[OutcomeCandle]) -> None:
    """Metadata contradictions are an input-contract error, not evidence
    insufficiency: a series keyed ``M5`` must actually contain ``M5``
    candles of one symbol."""
    symbols = {c.symbol for c in candles}
    if len(symbols) > 1:
        raise InconsistentLowerTimeframeInputError(
            f"lower series {lower_tf!r} mixes symbols: {sorted(symbols)}"
        )
    timeframes = {c.timeframe for c in candles}
    if timeframes and timeframes != {lower_tf}:
        raise InconsistentLowerTimeframeInputError(
            f"lower series keyed {lower_tf!r} contains candles of {sorted(timeframes)}"
        )


def _is_contiguous(candles: Sequence[OutcomeCandle], interval: timedelta) -> bool:
    """Canonical spacing, no gaps, no overlap, and one consistent
    close-time convention across the slice."""
    if not candles:
        return False
    span = candles[0].close_time - candles[0].open_time
    for previous, current in zip(candles, candles[1:], strict=False):
        if current.open_time - previous.open_time != interval:
            return False
        if current.close_time - current.open_time != span:
            return False
    return True


def _covering_slice(
    base: OutcomeCandle, lower: Sequence[OutcomeCandle], *, ratio: int, interval: timedelta
) -> list[OutcomeCandle] | None:
    """Mode A: the lower candles that fully and consistently reconstruct
    ``base``, or ``None``.

    Preserves the accepted Phase 7 consistency rule exactly -- exact bar
    count, exact temporal coverage, and exact OHLC reconstruction -- and
    additionally requires canonical contiguous spacing and a single
    symbol. Those extra checks only reject input that already violates the
    accepted dataset contract, so they never change the outcome for
    contract-valid data.
    """
    sub = [c for c in lower if c.open_time >= base.open_time and c.close_time <= base.close_time]
    if len(sub) != ratio:
        return None
    if sub[0].open_time != base.open_time or sub[-1].close_time != base.close_time:
        return None
    if sub[0].open != base.open or sub[-1].close != base.close:
        return None
    if max(c.high for c in sub) != base.high or min(c.low for c in sub) != base.low:
        return None
    if any(c.symbol != base.symbol for c in sub):
        return None
    if not _is_contiguous(sub, interval):
        return None
    return sub


def _ordered_candidates(
    base_timeframe: str, lower_series: Mapping[str, Sequence[OutcomeCandle]]
) -> list[tuple[str, Sequence[OutcomeCandle]]]:
    """Finest-first, restricted to accepted candidates that were supplied."""
    candidates: list[tuple[str, Sequence[OutcomeCandle]]] = []
    for lower_tf in LOWER_TIMEFRAME_PREFERENCE[base_timeframe]:
        series = lower_series.get(lower_tf)
        if not series:
            continue
        _validate_series_metadata(lower_tf, series)
        _require_utc_series(series, f"lower_series[{lower_tf!r}]")
        candidates.append((lower_tf, series))
    return candidates


# --------------------------------------------------------------------------- #
# Mode A -- full-base-candle ambiguity escalation
# --------------------------------------------------------------------------- #


def _resolve_ambiguous(
    *,
    side: str,
    stop: Decimal,
    target: Decimal,
    ambiguous: OutcomeCandle,
    base_timeframe: str,
    candidates: Sequence[tuple[str, Sequence[OutcomeCandle]]],
) -> HistoricalTargetOutcome:
    base_seconds = TIMEFRAME_SECONDS_V2[base_timeframe]
    for lower_tf, lower in candidates:
        lower_seconds = TIMEFRAME_SECONDS_V2[lower_tf]
        if lower_seconds >= base_seconds or base_seconds % lower_seconds != 0:
            continue
        ratio = base_seconds // lower_seconds
        sub = _covering_slice(
            ambiguous, lower, ratio=ratio, interval=timedelta(seconds=lower_seconds)
        )
        if sub is None:
            # Unavailable or inconsistent candidate -- try the next accepted
            # (coarser) candidate rather than giving up.
            continue
        hit = _scan(side=side, stop=stop, target=target, candles=sub, on_ambiguous=_AMBIGUOUS)
        if isinstance(hit, _Hit):
            if hit.state is TargetState.TP_HIT:
                resolution = HistoricalResolution.LOWER_TIMEFRAME_TARGET
            elif hit.state is TargetState.SL_HIT:
                resolution = HistoricalResolution.LOWER_TIMEFRAME_STOP
            else:
                resolution = HistoricalResolution.AMBIGUOUS_UNRESOLVED
            return HistoricalTargetOutcome(
                hit.state, hit.exit_reference, hit.occurred_at, resolution, lower_tf
            )
        # Fully covering evidence that touches no barrier cannot establish
        # ordering either. A10 reports that honestly.
        break

    # A10 divergence 1: irreducible ambiguity is reported, never coerced.
    return HistoricalTargetOutcome(
        TargetState.AMBIGUOUS,
        None,
        ambiguous.close_time,
        HistoricalResolution.AMBIGUOUS_UNRESOLVED,
        None,
    )


# --------------------------------------------------------------------------- #
# Mode B -- partial-horizon observation
# --------------------------------------------------------------------------- #


def _exact_partial_slice(
    *,
    lower: Sequence[OutcomeCandle],
    entry_time: datetime,
    expires_at: datetime,
    interval: timedelta,
    symbol: str,
) -> list[OutcomeCandle] | None:
    """The lower candles that exactly tile ``[entry_time, expires_at]``.

    A candle is evidence iff ``open_time >= entry_time`` **and**
    ``close_time <= expires_at`` (design §5.3.1). Exact coverage requires
    ``first.open_time == entry_time`` and ``last.close_time == expires_at``,
    canonical contiguous spacing, no gaps, no overlap, one symbol, and an
    exact expected count.

    The expected count is derived in a way that is correct for the
    exchange's inclusive close-time convention. Binance klines close at
    ``open + interval - 1ms``, so the naive
    ``(expires_at - entry_time) / interval`` is short by that epsilon and
    is never a whole number for a real horizon (e.g. a 3h SCALPING horizon
    spans ``10799.999s``, not ``10800s``). The epsilon is recovered from
    the candles themselves rather than hard-coded, so this stays correct
    under either convention.
    """
    sub = [c for c in lower if c.open_time >= entry_time and c.close_time <= expires_at]
    if not sub:
        return None
    if sub[0].open_time != entry_time or sub[-1].close_time != expires_at:
        return None
    if any(c.symbol != symbol for c in sub):
        return None
    if not _is_contiguous(sub, interval):
        return None

    epsilon = interval - (sub[0].close_time - sub[0].open_time)
    if epsilon < timedelta(0) or epsilon >= interval:
        return None
    total = (expires_at - entry_time) + epsilon
    if total % interval != timedelta(0):
        return None
    if len(sub) != total // interval:
        return None
    return sub


def _resolve_partial_horizon(
    *,
    side: str,
    stop: Decimal,
    target: Decimal,
    entry_time: datetime,
    expires_at: datetime,
    symbol: str,
    candidates: Sequence[tuple[str, Sequence[OutcomeCandle]]],
) -> HistoricalTargetOutcome:
    """Mode B: expiry falls before the first complete base candle closes.

    Deliberately does **not** reconstruct an unfinished base candle -- there
    is none to reconstruct. Lower-timeframe candles are outcome evidence
    only and never recompute features, strategy, `AUTO`, or risk.
    """
    for lower_tf, lower in candidates:
        interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[lower_tf])
        sub = _exact_partial_slice(
            lower=lower,
            entry_time=entry_time,
            expires_at=expires_at,
            interval=interval,
            symbol=symbol,
        )
        if sub is None:
            continue
        hit = _scan(side=side, stop=stop, target=target, candles=sub, on_ambiguous=_AMBIGUOUS)
        if isinstance(hit, _Hit):
            if hit.state is TargetState.TP_HIT:
                resolution = HistoricalResolution.PARTIAL_HORIZON_TARGET
            elif hit.state is TargetState.SL_HIT:
                resolution = HistoricalResolution.PARTIAL_HORIZON_STOP
            else:
                resolution = HistoricalResolution.AMBIGUOUS_UNRESOLVED
            return HistoricalTargetOutcome(
                hit.state, hit.exit_reference, hit.occurred_at, resolution, lower_tf
            )
        # Exact, complete evidence that touched no barrier: the horizon
        # genuinely elapsed.
        final = sub[-1]
        return HistoricalTargetOutcome(
            TargetState.EXPIRED,
            final.close,
            final.close_time,
            HistoricalResolution.TIME_EXPIRED,
            lower_tf,
        )

    return HistoricalTargetOutcome(
        TargetState.INSUFFICIENT_DATA, None, None, HistoricalResolution.INSUFFICIENT_DATA, None
    )


# --------------------------------------------------------------------------- #
# Public resolver
# --------------------------------------------------------------------------- #


def resolve_target_historical(
    *,
    side: str,
    stop: Decimal,
    target: Decimal,
    series: Sequence[OutcomeCandle],
    entry_index: int,
    expires_at: datetime,
    base_timeframe: str,
    lower_series: Mapping[str, Sequence[OutcomeCandle]] | None = None,
) -> HistoricalTargetOutcome:
    """Resolve one target under ``historical-outcome-policy-v0.2``.

    ``series`` is the validated base-timeframe series and ``entry_index``
    the index of the entry candle (decision index + 1). The entry boundary
    is that candle's ``open_time`` -- the accepted `NEXT_BAR_OPEN`
    reference point -- so it can never disagree with the series it is
    resolved against. Only candles with ``close_time <= expires_at`` are in
    the holding horizon.

    Pure input to pure result: no feature, strategy, `AUTO`, risk, clock,
    or provider access.
    """
    side = _require_side(side)
    _require_timeframe(base_timeframe, "base_timeframe")
    _require_geometry(side, stop, target)
    _require_utc(expires_at, "expires_at")

    if entry_index < 0:
        raise InvalidBarrierGeometryError(f"entry_index must be >= 0, got {entry_index}")
    if entry_index >= len(series):
        # No entry candle exists in the supplied series: there is no
        # authoritative evidence to resolve against.
        return HistoricalTargetOutcome(
            TargetState.INSUFFICIENT_DATA, None, None, HistoricalResolution.INSUFFICIENT_DATA, None
        )

    _require_utc_series(series, "series")
    entry_candle = series[entry_index]
    entry_time = entry_candle.open_time
    candidates = _ordered_candidates(base_timeframe, lower_series or {})

    horizon = [c for c in series[entry_index:] if c.close_time <= expires_at]

    if not horizon:
        # Mode B: expiry precedes the first complete base candle close.
        return _resolve_partial_horizon(
            side=side,
            stop=stop,
            target=target,
            entry_time=entry_time,
            expires_at=expires_at,
            symbol=entry_candle.symbol,
            candidates=candidates,
        )

    fully_covered = series[-1].close_time >= expires_at
    hit = _scan(side=side, stop=stop, target=target, candles=horizon, on_ambiguous=_ESCALATE)

    if isinstance(hit, _Hit):
        return HistoricalTargetOutcome(
            hit.state, hit.exit_reference, hit.occurred_at, hit.resolution, None
        )
    if hit is not None:
        # Mode A: one complete base candle spans both barriers. `_scan`
        # returns only `_Hit`, that escalated candle, or None, so the two
        # checks above already discriminate it.
        return _resolve_ambiguous(
            side=side,
            stop=stop,
            target=target,
            ambiguous=hit,
            base_timeframe=base_timeframe,
            candidates=candidates,
        )

    if fully_covered:
        final = horizon[-1]
        return HistoricalTargetOutcome(
            TargetState.EXPIRED, final.close, final.close_time, HistoricalResolution.TIME_EXPIRED
        )
    # A truncated dataset is INSUFFICIENT_DATA, never EXPIRED.
    return HistoricalTargetOutcome(
        TargetState.INSUFFICIENT_DATA, None, None, HistoricalResolution.INSUFFICIENT_DATA, None
    )
