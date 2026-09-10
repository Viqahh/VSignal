"""persist_backtest_run stores a completed report summary and never touches the
Phase 6 signal/lifecycle tables (§25)."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import text

from app.backtest import BACKTEST_VERSION, persist_backtest_run, run_backtest
from app.backtest.persistence import _group_json, _metrics_json, _policy_json
from app.market_data.models import Candle
from app.market_data.symbols import TIMEFRAME_SECONDS
from app.persistence.db import get_engine

from .conftest import requires_db

pytestmark = requires_db

_START = datetime(2024, 1, 1, tzinfo=UTC)


def _uptrend(n: int = 180, *, symbol: str = "BTCUSDT", timeframe: str = "H1") -> list[Candle]:
    interval = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    out: list[Candle] = []
    price = 100.0
    for i in range(n):
        o = price
        price += 0.08
        c = price
        h = max(o, c) + 0.8
        low = min(o, c) - 0.8
        vol = 1000.0 + 50.0 * math.sin(i / 3.0) + (i % 7) * 20.0
        ot = _START + interval * i
        out.append(
            Candle(
                symbol=symbol,
                timeframe=timeframe,
                open_time=ot,
                close_time=ot + interval - timedelta(milliseconds=1),
                open=Decimal(str(o)),
                high=Decimal(str(h)),
                low=Decimal(str(low)),
                close=Decimal(str(c)),
                volume=Decimal(str(vol)),
                quote_volume=Decimal(str(vol)),
                trade_count=10,
                is_closed=True,
                fetched_at=_START + timedelta(days=3650),
            )
        )
    return out


def _report():
    return run_backtest({("BTCUSDT", "H1"): _uptrend()})


def _multi_symbol_report():
    return run_backtest(
        {
            ("BTCUSDT", "H1"): _uptrend(symbol="BTCUSDT"),
            ("ETHUSDT", "H1"): _uptrend(symbol="ETHUSDT"),
        }
    )


def test_persist_stores_summary_and_returns_record():
    report = _report()
    record = persist_backtest_run(report)

    assert record.backtest_version == BACKTEST_VERSION
    assert record.dataset_version == report.dataset_version
    assert record.symbols == ("BTCUSDT",)
    assert record.timeframes == ("H1",)
    assert record.start_date.utcoffset() == timedelta(0)
    assert record.created_at.utcoffset() == timedelta(0)
    # canonical decimal strings in JSON, never floats
    assert record.configuration_json["fee_bps"] == "10"
    assert record.configuration_json["entry_policy"] == "NEXT_BAR_OPEN"
    # deterministic run-scope (base-series selection) is persisted
    assert record.configuration_json["base_series"] == [["BTCUSDT", "H1"]]
    assert set(record.metrics_json) == {"counters", "signal_coverage", "tp1", "tp2", "tp3"}
    assert record.metrics_json == _metrics_json(report)

    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT count(*) FROM backtest_runs")).scalar_one()
    assert rows == 1


def test_persist_does_not_write_phase6_tables():
    persist_backtest_run(_multi_symbol_report())
    with get_engine().connect() as conn:
        for table in ("signals", "signal_events", "generation_runs"):
            n = conn.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()
            assert n == 0, table


def test_persisted_metrics_include_policy_breakdowns():
    report = _multi_symbol_report()
    record = persist_backtest_run(report)

    for policy_key, pm in (("tp1", report.tp1), ("tp2", report.tp2), ("tp3", report.tp3)):
        persisted = record.metrics_json[policy_key]
        assert set(persisted) == {"overall", "by_symbol", "by_timeframe", "by_side"}
        # persisted overall equals the report's overall
        assert persisted["overall"] == _group_json(pm.overall)
        # persisted breakdowns equal the report's breakdowns (ordered array form)
        assert persisted["by_symbol"] == [[k, _group_json(g)] for k, g in pm.by_symbol]
        assert persisted["by_timeframe"] == [[k, _group_json(g)] for k, g in pm.by_timeframe]
        assert persisted["by_side"] == [[k, _group_json(g)] for k, g in pm.by_side]
        # the whole policy object round-trips exactly
        assert persisted == _policy_json(pm)

    # by_symbol actually carries both symbols, reconciling to the overall
    btc_eth = {k for k, _ in report.tp1.by_symbol}
    assert btc_eth == {"BTCUSDT", "ETHUSDT"}


def test_persisted_metrics_serialization_is_deterministic():
    report = _multi_symbol_report()
    assert _metrics_json(report) == _metrics_json(report)
    a = persist_backtest_run(report).metrics_json
    b = persist_backtest_run(report).metrics_json
    assert a == b


def test_backtest_version_check_constraint():
    from sqlalchemy.exc import IntegrityError

    engine = get_engine()
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO backtest_runs (id, backtest_version, strategy_version, "
                    "feature_version, risk_version, dataset_version, symbols, timeframes, "
                    "start_date, end_date, configuration_json, metrics_json) VALUES "
                    "(gen_random_uuid(), 'backtest-v9.9', 's', 'f', 'r', 'd', "
                    "'[\"BTCUSDT\"]'::jsonb, '[\"H1\"]'::jsonb, now(), now(), "
                    "'{}'::jsonb, '{}'::jsonb)"
                )
            )


def test_date_range_check_constraint():
    from sqlalchemy.exc import IntegrityError

    engine = get_engine()
    with pytest.raises(IntegrityError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO backtest_runs (id, backtest_version, strategy_version, "
                    "feature_version, risk_version, dataset_version, symbols, timeframes, "
                    "start_date, end_date, configuration_json, metrics_json) VALUES "
                    "(gen_random_uuid(), 'backtest-v0.1', 's', 'f', 'r', 'd', "
                    "'[\"BTCUSDT\"]'::jsonb, '[\"H1\"]'::jsonb, "
                    "now(), now() - interval '1 day', '{}'::jsonb, '{}'::jsonb)"
                )
            )
