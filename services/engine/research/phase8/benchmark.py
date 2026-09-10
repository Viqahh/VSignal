"""``mirror-direction-v0.1`` naive benchmark.

For every accepted VSignal opportunity, keep the same analysis time, entry time,
reference entry, risk distance ``R``, horizon, future price path, and costs;
reverse only the direction and mirror stop/targets around the entry. It answers
"does the VSignal directional choice beat the exact opposite at the same
selected opportunities?" — it does **not** prove opportunity selection beats
random entry.

It reuses the accepted Phase 7 barrier resolver, lower-timeframe ambiguity
logic, execution, and metric functions; no formula is copied.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.backtest import Outcome
from app.backtest.barriers import resolve_target
from app.backtest.execution import execute
from app.market_data.models import Candle

BENCHMARK_VERSION = "mirror-direction-v0.1"

_TWO = Decimal(2)
_THREE = Decimal(3)
_FOUR = Decimal(4)


@dataclass(frozen=True)
class MirrorGeometry:
    side: str  # opposite of the VSignal side
    stop: Decimal
    targets: tuple[Decimal, Decimal, Decimal]  # TP1, TP2, TP3
    valid: bool  # False if any mirrored level is non-positive


def mirror_geometry(vsignal_side: str, entry: Decimal, r: Decimal) -> MirrorGeometry:
    if vsignal_side == "BUY":
        side = "SELL"
        stop = entry + r
        targets = (entry - _TWO * r, entry - _THREE * r, entry - _FOUR * r)
    elif vsignal_side == "SELL":
        side = "BUY"
        stop = entry - r
        targets = (entry + _TWO * r, entry + _THREE * r, entry + _FOUR * r)
    else:  # pragma: no cover - guarded upstream
        raise ValueError(f"vsignal_side must be BUY or SELL, got {vsignal_side!r}")
    valid = stop > 0 and all(t > 0 for t in targets)
    return MirrorGeometry(side=side, stop=stop, targets=targets, valid=valid)


@dataclass(frozen=True)
class BenchLevel:
    outcome: Outcome | None      # None only when the mirror geometry is invalid
    net_r: Decimal | None
    gross_r: Decimal | None


@dataclass(frozen=True)
class BenchTrade:
    symbol: str
    timeframe: str
    side: str                    # benchmark (mirrored) side
    analysis_open_time: datetime
    valid: bool                  # mirror geometry valid
    levels: tuple[BenchLevel, BenchLevel, BenchLevel]


def evaluate_benchmark_trade(
    *,
    vsignal_side: str,
    symbol: str,
    timeframe: str,
    analysis_open_time: datetime,
    entry: Decimal,
    r: Decimal,
    expires_at: datetime,
    series: Sequence[Candle],
    entry_index: int,
    lower_candidates: Sequence[tuple[str, Sequence[Candle]]],
    config,
) -> BenchTrade:
    geom = mirror_geometry(vsignal_side, entry, r)
    if not geom.valid:
        empty = BenchLevel(outcome=None, net_r=None, gross_r=None)
        return BenchTrade(
            symbol=symbol,
            timeframe=timeframe,
            side=geom.side,
            analysis_open_time=analysis_open_time,
            valid=False,
            levels=(empty, empty, empty),
        )

    levels: list[BenchLevel] = []
    for target in geom.targets:
        result = resolve_target(
            side=geom.side,
            stop=geom.stop,
            target=target,
            series=series,
            entry_index=entry_index,
            expires_at=expires_at,
            base_timeframe=timeframe,
            lower_candidates=lower_candidates,
        )
        if result.outcome is Outcome.INSUFFICIENT_DATA:
            levels.append(BenchLevel(outcome=result.outcome, net_r=None, gross_r=None))
            continue
        costed = execute(
            side=geom.side,
            reference_entry=entry,
            exit_reference=result.exit_reference,
            risk_distance=r,
            config=config,
        )
        levels.append(
            BenchLevel(outcome=result.outcome, net_r=costed.net_r, gross_r=costed.gross_r)
        )

    return BenchTrade(
        symbol=symbol,
        timeframe=timeframe,
        side=geom.side,
        analysis_open_time=analysis_open_time,
        valid=True,
        levels=(levels[0], levels[1], levels[2]),
    )
