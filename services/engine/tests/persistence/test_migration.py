import os

from sqlalchemy import inspect, text

from app.persistence.db import get_engine

from .conftest import requires_db

pytestmark = requires_db

_TABLES = {"signals", "signal_events", "generation_runs"}


def test_all_phase6_tables_exist_and_no_future_tables():
    insp = inspect(get_engine())
    names = set(insp.get_table_names())
    assert _TABLES <= names
    assert "backtest_runs" not in names  # Phase 7
    assert "chart_analyses" not in names
    assert "model_registry" not in names


def test_signals_columns_and_uuid_pk():
    insp = inspect(get_engine())
    cols = {c["name"]: c for c in insp.get_columns("signals")}
    for expected in (
        "id", "signal_schema_version", "market", "provider", "symbol", "timeframe",
        "style", "side", "analysis_open_time", "analysis_price", "entry", "stop_loss",
        "tp1", "tp2", "tp3", "raw_score", "technical_score", "signal_strength",
        "confidence", "strategy_version", "feature_version", "risk_version",
        "generated_at", "market_data_as_of", "expires_at", "closed_at", "status",
        "contributions", "quality_reasons", "risk_reasons", "generation_run_id",
        "created_at", "updated_at",
    ):
        assert expected in cols, expected
    assert insp.get_pk_constraint("signals")["constrained_columns"] == ["id"]
    assert str(cols["id"]["type"]).upper().startswith("UUID")
    # price columns are NUMERIC with no fixed scale
    assert cols["entry"]["type"].__class__.__name__ == "NUMERIC"
    assert cols["contributions"]["type"].__class__.__name__ == "JSONB"
    assert cols["generated_at"]["type"].timezone is True


def test_check_constraints_present():
    with get_engine().connect() as conn:
        conames = set(conn.execute(text("SELECT conname FROM pg_constraint")).scalars())
    for expected in (
        "ck_signals_trade_level_ordering",
        "ck_signals_closed_at_matches_status",
        "ck_signals_status",
        "ck_signals_positive_prices",
        "ck_signals_timestamp_ordering",
        "ck_generation_runs_result_shape",
        "ck_signal_events_event_type",
        "ck_signal_events_price_positive",
    ):
        assert expected in conames, expected


def test_unique_and_fk_present():
    insp = inspect(get_engine())
    sig_indexes = {ix["name"]: ix for ix in insp.get_indexes("signals")}
    assert sig_indexes["uq_signals_identity"]["unique"] is True
    assert sig_indexes["uq_signals_identity"]["column_names"] == [
        "symbol", "timeframe", "analysis_open_time",
        "strategy_version", "feature_version", "risk_version",
    ]
    ev_indexes = {ix["name"]: ix for ix in insp.get_indexes("signal_events")}
    assert ev_indexes["uq_signal_events_signal_id_event_type"]["unique"] is True

    ev_fks = insp.get_foreign_keys("signal_events")
    assert any(fk["referred_table"] == "signals" for fk in ev_fks)
    run_fks = insp.get_foreign_keys("generation_runs")
    assert any(fk["referred_table"] == "signals" for fk in run_fks)


def test_append_only_trigger_exists():
    engine = get_engine()
    with engine.connect() as conn:
        trg = conn.execute(
            text("SELECT tgname FROM pg_trigger WHERE NOT tgisinternal")
        ).scalars().all()
    assert "trg_signal_events_append_only" in trg


def test_downgrade_then_upgrade_round_trip():
    from alembic.config import Config

    from alembic import command
    from app.persistence.db import dispose_engines

    cfg = Config()
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", os.environ["VSIGNAL_TEST_DATABASE_URL"])

    command.downgrade(cfg, "base")
    dispose_engines()
    insp = inspect(get_engine())
    assert not (_TABLES & set(insp.get_table_names()))

    command.upgrade(cfg, "head")
    dispose_engines()
    insp = inspect(get_engine())
    assert _TABLES <= set(insp.get_table_names())
