"""Economic evaluation reusing the accepted Phase 7 ``execute()`` and Phase 8
cost scenarios directly — never a second transaction-cost formula (§20).

``tp1_gross_r`` is cost-independent (``gross_pnl / risk_distance``), so it is
used as committed. ``tp1_net_r_base`` is already the accepted BASE-cost net
R. For STRESS_MEDIUM, the exact theoretical exit price is reconstructed from
the committed ``gross_r`` (``exit_reference = reference_entry +/- gross_r *
risk_distance``, the exact algebraic inverse of Phase 7's own
``gross_pnl = exit_reference - reference_entry``) and re-priced through the
same accepted ``execute()`` — not a re-derivation of the cost formula.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from app.backtest import Outcome, canonical_decimal
from app.backtest.execution import execute
from app.backtest.models import BacktestConfig
from research.ml_dataset.loader import ModelInputRow
from research.phase8.analysis import _O, _T, concentration, group, metric_row
from research.phase8.protocol import COST_SCENARIOS

BASE_CONFIG: BacktestConfig = COST_SCENARIOS["BASE"]
STRESS_MEDIUM_CONFIG: BacktestConfig = COST_SCENARIOS["STRESS_MEDIUM"]

_ONE = Decimal(1)


def _reconstruct_exit_reference(
    *, side: str, reference_entry: Decimal, risk_distance: Decimal, gross_r: Decimal
) -> Decimal:
    gross_pnl = gross_r * risk_distance
    if side == "BUY":
        return reference_entry + gross_pnl
    if side == "SELL":
        return reference_entry - gross_pnl
    raise ValueError(f"side must be BUY or SELL, got {side!r}")  # pragma: no cover


def reprice_row(row_audit: dict, side: str, config: BacktestConfig) -> tuple[Decimal, Decimal]:
    """Return ``(gross_r, net_r)`` for ``config``. Uses the committed
    ``tp1_net_r_base`` directly when ``config is BASE_CONFIG`` (no repricing
    needed); otherwise reconstructs the exit price and calls the accepted
    ``execute()``."""
    gross_r = Decimal(row_audit["tp1_gross_r"])
    if config is BASE_CONFIG:
        return gross_r, Decimal(row_audit["tp1_net_r_base"])

    reference_entry = Decimal(row_audit["reference_entry"])
    risk_distance = Decimal(row_audit["risk_distance"])
    exit_reference = _reconstruct_exit_reference(
        side=side, reference_entry=reference_entry, risk_distance=risk_distance, gross_r=gross_r
    )
    result = execute(
        side=side,
        reference_entry=reference_entry,
        exit_reference=exit_reference,
        risk_distance=risk_distance,
        config=config,
    )
    return result.gross_r, result.net_r


def _pair(mr: ModelInputRow, config: BacktestConfig) -> tuple[_T, _O]:
    row = mr.row
    outcome = Outcome(row.tp1_outcome)
    if outcome is Outcome.INSUFFICIENT_DATA:  # pragma: no cover - never in a labeled fold
        return (
            _T(row.symbol, row.timeframe, row.side, row.analysis_open_time),
            _O(outcome, None, None),
        )
    gross_r, net_r = reprice_row(row.audit, row.side, config)
    return (
        _T(row.symbol, row.timeframe, row.side, row.analysis_open_time),
        _O(outcome, gross_r, net_r),
    )


def economics_for_subset(rows: Sequence[ModelInputRow], config: BacktestConfig) -> dict:
    """Group metrics (expectancy, profit factor, drawdown, …) for exactly
    this subset of rows under ``config`` — reusing Phase 8's own
    ``group``/``metric_row``, never a re-implementation."""
    pairs = [_pair(mr, config) for mr in rows]
    return metric_row(group(pairs))


def concentration_for_subset(rows: Sequence[ModelInputRow], config: BacktestConfig) -> dict:
    pairs = [_pair(mr, config) for mr in rows]
    return {
        "by_symbol": concentration(pairs, lambda t: t.symbol),
        "by_timeframe": concentration(pairs, lambda t: t.timeframe),
        "by_side": concentration(pairs, lambda t: t.side),
    }


def retention_rate(selected: int, total: int) -> str | None:
    if total == 0:
        return None
    return canonical_decimal(Decimal(selected) / Decimal(total))
