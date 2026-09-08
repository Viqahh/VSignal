"""Persist a **completed** backtest report as one ``backtest_runs`` row.

Only the metrics summary is stored — never individual simulated trades, and
never anything in ``signals`` / ``signal_events`` / ``generation_runs`` (those
remain the real generated-signal audit tables). The pure engine in
``engine.py`` does not import this module; it works with no database.
"""

from __future__ import annotations

from datetime import UTC
from decimal import Decimal
from uuid import uuid4

from app.persistence.db import get_engine
from app.persistence.schema import backtest_runs

from .config import _canonical_decimal
from .models import BacktestReport, BacktestRunRecord, GroupMetrics


def _dec(value: Decimal | None) -> str | None:
    return None if value is None else _canonical_decimal(value)


def _group_json(group: GroupMetrics) -> dict:
    return {
        "evaluated_signals": group.evaluated_signals,
        "wins": group.wins,
        "losses": group.losses,
        "expired": group.expired,
        "insufficient_data": group.insufficient_data,
        "win_rate": _dec(group.win_rate),
        "loss_rate": _dec(group.loss_rate),
        "expired_rate": _dec(group.expired_rate),
        "average_gross_r": _dec(group.average_gross_r),
        "median_gross_r": _dec(group.median_gross_r),
        "average_net_r": _dec(group.average_net_r),
        "median_net_r": _dec(group.median_net_r),
        "gross_expectancy_r": _dec(group.gross_expectancy_r),
        "net_expectancy_r": _dec(group.net_expectancy_r),
        "gross_profit_factor": _dec(group.gross_profit_factor),
        "net_profit_factor": _dec(group.net_profit_factor),
        "maximum_drawdown_r": _dec(group.maximum_drawdown_r),
        "longest_losing_streak": group.longest_losing_streak,
    }


def _metrics_json(report: BacktestReport) -> dict:
    return {
        "counters": report.counters.model_dump(),
        "signal_coverage": _dec(report.signal_coverage),
        "tp1": _group_json(report.tp1.overall),
        "tp2": _group_json(report.tp2.overall),
        "tp3": _group_json(report.tp3.overall),
    }


def persist_backtest_run(report: BacktestReport) -> BacktestRunRecord:
    """Insert one ``backtest_runs`` row and return the typed record."""
    values = {
        "id": uuid4(),
        "backtest_version": report.backtest_version,
        "strategy_version": report.strategy_version,
        "feature_version": report.feature_version,
        "risk_version": report.risk_version,
        "dataset_version": report.dataset_version,
        "symbols": list(report.symbols),
        "timeframes": list(report.timeframes),
        "start_date": report.start_date,
        "end_date": report.end_date,
        "configuration_json": report.config.as_canonical_dict(),
        "metrics_json": _metrics_json(report),
    }

    engine = get_engine()
    with engine.begin() as conn:
        row = conn.execute(
            backtest_runs.insert().returning(*backtest_runs.c).values(**values)
        ).one()

    m = row._mapping
    return BacktestRunRecord(
        id=m["id"],
        backtest_version=m["backtest_version"],
        strategy_version=m["strategy_version"],
        feature_version=m["feature_version"],
        risk_version=m["risk_version"],
        dataset_version=m["dataset_version"],
        symbols=tuple(m["symbols"]),
        timeframes=tuple(m["timeframes"]),
        start_date=m["start_date"].astimezone(UTC),
        end_date=m["end_date"].astimezone(UTC),
        configuration_json=dict(m["configuration_json"]),
        metrics_json=dict(m["metrics_json"]),
        created_at=m["created_at"].astimezone(UTC),
    )
