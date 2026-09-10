"""Persist a **completed** backtest report as one ``backtest_runs`` row.

Only the metrics summary is stored — never individual simulated trades, and
never anything in ``signals`` / ``signal_events`` / ``generation_runs`` (those
remain the real generated-signal audit tables). The pure engine in
``engine.py`` does not import this module; it works with no database.

Every failure *after entering* ``persist_backtest_run`` — report-coherence
validation, canonical config / metrics serialization, database configuration, or
a SQLAlchemy / database write failure — is re-raised as
``BacktestPersistenceError`` (chaining preserved, no secret or database URL in
the message), except an already-raised ``BacktestPersistenceError``. Raw
SQLAlchemy / Phase 6 ``PersistenceError`` never escapes as the normal public API.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import NoReturn
from uuid import uuid4

from app.features import FEATURE_VERSION
from app.market_data.errors import MarketDataError
from app.market_data.symbols import validate_symbol, validate_timeframe
from app.persistence.db import get_engine
from app.persistence.schema import backtest_runs
from app.risk import RISK_VERSION
from app.signals import STRATEGY_VERSION

from .canonical import canonical_decimal
from .config import BACKTEST_VERSION
from .errors import BacktestPersistenceError
from .models import BacktestReport, BacktestRunRecord, GroupMetrics, PolicyMetrics

_DATASET_VERSION_RE = re.compile(r"^vsignal-dataset-v1:[0-9a-f]{64}$")
_TIMEFRAME_ORDER = ("M15", "H1", "H4")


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


def _breakdown_json(pairs) -> list:
    """Deterministic ordered ``[[key, group], …]`` — array form so JSONB
    round-trips preserve the canonical order."""
    return [[key, _group_json(group)] for key, group in pairs]


def _policy_json(pm: PolicyMetrics) -> dict:
    return {
        "overall": _group_json(pm.overall),
        "by_symbol": _breakdown_json(pm.by_symbol),
        "by_timeframe": _breakdown_json(pm.by_timeframe),
        "by_side": _breakdown_json(pm.by_side),
    }


def _metrics_json(report: BacktestReport) -> dict:
    return {
        "counters": report.counters.model_dump(),
        "signal_coverage": _dec(report.signal_coverage),
        "tp1": _policy_json(report.tp1),
        "tp2": _policy_json(report.tp2),
        "tp3": _policy_json(report.tp3),
    }


def _configuration_json(report: BacktestReport) -> dict:
    """Canonical cost assumptions + the deterministic run-scope (base-series
    selection). Run identity = dataset_version + base_series + config +
    pipeline versions."""
    data = dict(report.config.as_canonical_dict())
    data["base_series"] = [list(key) for key in report.base_series]
    return data


def _fail(message: str) -> NoReturn:
    raise BacktestPersistenceError(message)


def _is_utc(value: object) -> bool:
    return (
        isinstance(value, datetime)
        and value.tzinfo is not None
        and value.utcoffset() == timedelta(0)
    )


def _validate_report(report: object) -> BacktestReport:
    if not isinstance(report, BacktestReport):
        _fail(f"persist_backtest_run requires a BacktestReport, got {type(report).__name__}")

    if report.backtest_version != BACKTEST_VERSION:
        _fail(f"report backtest_version {report.backtest_version!r} is not {BACKTEST_VERSION!r}")
    if report.strategy_version != STRATEGY_VERSION:
        _fail(f"report strategy_version {report.strategy_version!r} is not {STRATEGY_VERSION!r}")
    if report.feature_version != FEATURE_VERSION:
        _fail(f"report feature_version {report.feature_version!r} is not {FEATURE_VERSION!r}")
    if report.risk_version != RISK_VERSION:
        _fail(f"report risk_version {report.risk_version!r} is not {RISK_VERSION!r}")

    if not report.base_series:
        _fail("report has no base_series scope")
    for key in report.base_series:
        if not (isinstance(key, tuple) and len(key) == 2):
            _fail(f"base_series key {key!r} is not a (symbol, timeframe) pair")
        try:
            symbol = validate_symbol(key[0])
            timeframe = validate_timeframe(key[1])
        except MarketDataError as exc:
            raise BacktestPersistenceError(f"base_series key {key!r} is not canonical") from exc
        if key[0] != symbol or key[1] != timeframe:
            _fail(f"base_series key {key!r} is not canonical")

    expected_symbols = tuple(sorted({s for s, _ in report.base_series}))
    expected_timeframes = tuple(
        sorted({tf for _, tf in report.base_series}, key=_TIMEFRAME_ORDER.index)
    )
    if report.symbols != expected_symbols:
        _fail(f"report.symbols {report.symbols} != symbols derived from base_series")
    if report.timeframes != expected_timeframes:
        _fail(f"report.timeframes {report.timeframes} != timeframes derived from base_series")

    if not _DATASET_VERSION_RE.match(report.dataset_version):
        _fail(f"report.dataset_version {report.dataset_version!r} is malformed")

    if not _is_utc(report.start_date) or not _is_utc(report.end_date):
        _fail("report start_date / end_date must be timezone-aware UTC")
    if report.start_date > report.end_date:
        _fail("report start_date is after end_date")

    return report


def persist_backtest_run(report: BacktestReport) -> BacktestRunRecord:
    """Insert one ``backtest_runs`` row and return the typed record.

    ``dataset_version`` is stored as-is — it is never recomputed here.
    """
    try:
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
        engine = get_engine()
        with engine.begin() as conn:
            row = conn.execute(
                backtest_runs.insert()
                .returning(*backtest_runs.c)
                .values(id=uuid4(), **values)
            ).one()
    except BacktestPersistenceError:
        raise
    except Exception as exc:  # noqa: BLE001 - deliberate typed persistence boundary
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
