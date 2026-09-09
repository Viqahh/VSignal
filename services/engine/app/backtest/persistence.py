"""Persist a **completed** backtest report as one ``backtest_runs`` row.

Only the metrics summary is stored — never individual simulated trades, and
never anything in ``signals`` / ``signal_events`` / ``generation_runs`` (those
remain the real generated-signal audit tables). The pure engine in
``engine.py`` does not import this module; it works with no database.

Every persistence / configuration / database failure is re-raised as
``BacktestPersistenceError`` (chaining preserved, no secret or database URL in
the message). Raw SQLAlchemy / Phase 6 ``PersistenceError`` never escapes as the
normal public API.
"""

from __future__ import annotations

from datetime import UTC
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.exc import SQLAlchemyError

from app.persistence.db import get_engine
from app.persistence.errors import PersistenceError
from app.persistence.schema import backtest_runs

from .canonical import canonical_decimal
from .config import BACKTEST_VERSION
from .errors import BacktestPersistenceError
from .models import BacktestReport, BacktestRunRecord, GroupMetrics


def _dec(value: Decimal | None) -> str | None:
    return None if value is None else canonical_decimal(value)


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


def _configuration_json(report: BacktestReport) -> dict:
    """Canonical cost assumptions + the deterministic run-scope (base-series
    selection). Run identity = dataset_version + base_series + config +
    pipeline versions."""
    data = dict(report.config.as_canonical_dict())
    data["base_series"] = [list(key) for key in report.base_series]
    return data


def _validate_report(report: object) -> BacktestReport:
    if not isinstance(report, BacktestReport):
        raise BacktestPersistenceError(
            f"persist_backtest_run requires a BacktestReport, got {type(report).__name__}"
        )
    if report.backtest_version != BACKTEST_VERSION:
        raise BacktestPersistenceError(
            f"report backtest_version {report.backtest_version!r} is not {BACKTEST_VERSION!r}"
        )
    if not report.base_series:
        raise BacktestPersistenceError("report has no base_series scope")
    if not report.symbols or not report.timeframes:
        raise BacktestPersistenceError("report has empty symbols / timeframes")
    if report.start_date > report.end_date:
        raise BacktestPersistenceError("report start_date is after end_date")
    return report


def persist_backtest_run(report: BacktestReport) -> BacktestRunRecord:
    """Insert one ``backtest_runs`` row and return the typed record."""
    report = _validate_report(report)

    values = {
        "backtest_version": report.backtest_version,
        "strategy_version": report.strategy_version,
        "feature_version": report.feature_version,
        "risk_version": report.risk_version,
        "dataset_version": report.dataset_version,
        "symbols": list(report.symbols),
        "timeframes": list(report.timeframes),
        "start_date": report.start_date,
        "end_date": report.end_date,
        "configuration_json": _configuration_json(report),
        "metrics_json": _metrics_json(report),
    }

    try:
        engine = get_engine()
        with engine.begin() as conn:
            row = conn.execute(
                backtest_runs.insert()
                .returning(*backtest_runs.c)
                .values(id=uuid4(), **values)
            ).one()
    except (PersistenceError, SQLAlchemyError) as exc:
        raise BacktestPersistenceError(
            f"backtest run could not be persisted ({type(exc).__name__})"
        ) from exc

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
