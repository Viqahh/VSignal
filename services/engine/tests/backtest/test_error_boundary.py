"""Typed Phase 7 error boundary (§5).

- an unexpected Phase 3/4/5 domain failure on an already-validated series ->
  ``BacktestCalculationError`` with context;
- any persistence / configuration / database failure -> ``BacktestPersistenceError``;
- raw SQLAlchemy / Phase 6 ``PersistenceError`` never escapes as the public API.
"""

from decimal import Decimal

import pytest

from app.backtest import (
    BacktestCalculationError,
    BacktestPersistenceError,
    persist_backtest_run,
    run_backtest,
)
from app.backtest import engine as engine_mod
from app.backtest import persistence as persistence_mod
from app.persistence.errors import PersistenceConfigurationError

from .conftest import uptrend

D = Decimal
KEY = ("BTCUSDT", "H1")


def test_signal_domain_failure_is_wrapped_with_context(monkeypatch):
    from app.signals.errors import SignalCalculationError

    def boom(_row):
        raise SignalCalculationError("synthetic internal invariant break")

    monkeypatch.setattr(engine_mod, "evaluate_signal", boom)

    with pytest.raises(BacktestCalculationError) as excinfo:
        run_backtest({KEY: uptrend(160)})

    msg = str(excinfo.value)
    assert "BTCUSDT" in msg and "H1" in msg
    assert "index" in msg and "open_time=" in msg and "phase=signal" in msg
    assert isinstance(excinfo.value.__cause__, SignalCalculationError)


def test_risk_domain_failure_is_wrapped_with_context(monkeypatch):
    from app.risk.errors import RiskCalculationError

    real = engine_mod.evaluate_risk
    calls = {"n": 0}

    def sometimes_boom(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RiskCalculationError("synthetic risk invariant break")
        return real(*args, **kwargs)

    monkeypatch.setattr(engine_mod, "evaluate_risk", sometimes_boom)

    with pytest.raises(BacktestCalculationError) as excinfo:
        run_backtest({KEY: uptrend(160)})
    assert "phase=risk" in str(excinfo.value)
    assert isinstance(excinfo.value.__cause__, RiskCalculationError)


def test_feature_domain_failure_is_wrapped(monkeypatch):
    from app.features.errors import FeatureCalculationError

    def boom(_series):
        raise FeatureCalculationError("synthetic non-finite feature")

    monkeypatch.setattr(engine_mod, "calculate_features", boom)
    with pytest.raises(BacktestCalculationError) as excinfo:
        run_backtest({KEY: uptrend(160)})
    assert "phase=features" in str(excinfo.value)
    assert isinstance(excinfo.value.__cause__, FeatureCalculationError)


def _report():
    return run_backtest({KEY: uptrend(160)})


def test_non_report_is_rejected_at_persistence_boundary():
    with pytest.raises(BacktestPersistenceError):
        persist_backtest_run({"not": "a report"})


def test_corrupted_report_is_rejected():
    bad = _report().model_copy(update={"backtest_version": "backtest-v9.9"})
    with pytest.raises(BacktestPersistenceError):
        persist_backtest_run(bad)


def test_database_failure_is_wrapped_as_backtest_persistence_error(monkeypatch):
    def boom(*_a, **_k):
        raise PersistenceConfigurationError("DATABASE_URL is not configured")

    monkeypatch.setattr(persistence_mod, "get_engine", boom)

    with pytest.raises(BacktestPersistenceError) as excinfo:
        persist_backtest_run(_report())
    # wrapped, chained, and no raw PersistenceError as the public type
    assert isinstance(excinfo.value.__cause__, PersistenceConfigurationError)
    assert "DATABASE_URL" not in str(excinfo.value)
