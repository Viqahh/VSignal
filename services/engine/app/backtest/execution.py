"""Modeled execution costs — exact Decimal arithmetic, frozen formulas (§9).

The theoretical stop / R / TP geometry from Phase 5 is never moved because of
costs. Costs only change the *reported* fills and PnL. Every trade reports both
a gross (pre-cost) and a net (post-cost) result.
"""

from __future__ import annotations

from decimal import Decimal

from .config import BacktestConfig

_ONE = Decimal(1)


class ExecutionResult:
    """Plain immutable container of the cost breakdown for one exit."""

    __slots__ = (
        "entry_fill",
        "exit_fill",
        "fee_cost",
        "gross_pnl",
        "net_pnl",
        "gross_r",
        "net_r",
    )

    def __init__(
        self,
        *,
        entry_fill: Decimal,
        exit_fill: Decimal,
        fee_cost: Decimal,
        gross_pnl: Decimal,
        net_pnl: Decimal,
        gross_r: Decimal,
        net_r: Decimal,
    ) -> None:
        self.entry_fill = entry_fill
        self.exit_fill = exit_fill
        self.fee_cost = fee_cost
        self.gross_pnl = gross_pnl
        self.net_pnl = net_pnl
        self.gross_r = gross_r
        self.net_r = net_r


def execute(
    *,
    side: str,
    reference_entry: Decimal,
    exit_reference: Decimal,
    risk_distance: Decimal,
    config: BacktestConfig,
) -> ExecutionResult:
    """Compute fills, fee cost, gross/net PnL and gross/net R for one exit.

    ``side`` is ``"BUY"`` or ``"SELL"``. All inputs are ``Decimal``; the result
    is exact (no rounding). With a zero-cost config ``net_r == gross_r``.
    """
    adverse = config.adverse_rate
    fee_rate = config.fee_rate

    if side == "BUY":
        entry_fill = reference_entry * (_ONE + adverse)
        exit_fill = exit_reference * (_ONE - adverse)
        gross_pnl = exit_reference - reference_entry
        fee_cost = entry_fill * fee_rate + exit_fill * fee_rate
        net_pnl = exit_fill - entry_fill - fee_cost
    elif side == "SELL":
        entry_fill = reference_entry * (_ONE - adverse)
        exit_fill = exit_reference * (_ONE + adverse)
        gross_pnl = reference_entry - exit_reference
        fee_cost = entry_fill * fee_rate + exit_fill * fee_rate
        net_pnl = entry_fill - exit_fill - fee_cost
    else:  # pragma: no cover - guarded upstream
        raise ValueError(f"side must be BUY or SELL, got {side!r}")

    return ExecutionResult(
        entry_fill=entry_fill,
        exit_fill=exit_fill,
        fee_cost=fee_cost,
        gross_pnl=gross_pnl,
        net_pnl=net_pnl,
        gross_r=gross_pnl / risk_distance,
        net_r=net_pnl / risk_distance,
    )
