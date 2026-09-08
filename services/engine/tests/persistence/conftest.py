"""Fixtures for persistence tests.

Integration tests need a **real, disposable** PostgreSQL database named by
``VSIGNAL_TEST_DATABASE_URL``. If that is unset they are skipped (the pure
``lifecycle`` unit tests still run). Migrations run once per session via Alembic;
Phase 6 tables are TRUNCATEd between tests. The application ``DATABASE_URL`` is
never truncated.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

TEST_DATABASE_URL = os.environ.get("VSIGNAL_TEST_DATABASE_URL")
requires_db = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason="VSIGNAL_TEST_DATABASE_URL is not set"
)

if TEST_DATABASE_URL:
    # Make the application resolve the same test database and drop stale engines.
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL


ANALYSIS_OPEN_TIME = datetime(2024, 6, 1, tzinfo=UTC)
GENERATED_AT = ANALYSIS_OPEN_TIME + timedelta(hours=1)
ENTRY = Decimal("100")


# --------------------------------------------------------------------------- #
# Aligned Phase 4 / 5 objects (no DB)
# --------------------------------------------------------------------------- #

def make_candle(close: str = "100", *, symbol="BTCUSDT", timeframe="H1"):
    from app.market_data.models import Candle
    from app.market_data.symbols import TIMEFRAME_SECONDS

    interval = timedelta(seconds=TIMEFRAME_SECONDS[timeframe])
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open_time=ANALYSIS_OPEN_TIME,
        close_time=ANALYSIS_OPEN_TIME + interval - timedelta(milliseconds=1),
        open=Decimal("100"),
        high=Decimal("120"),
        low=Decimal("80"),
        close=Decimal(close),
        volume=Decimal("12.5"),
        quote_volume=Decimal("1250"),
        trade_count=10,
        is_closed=True,
        fetched_at=ANALYSIS_OPEN_TIME + timedelta(days=1),
    )


def make_feature_row(*, atr14=4.0, structure_low20=99.0, structure_high20=101.0,
                     symbol="BTCUSDT", timeframe="H1"):
    from app.features.models import FeatureRow

    return FeatureRow(
        feature_version="features-v0.1",
        symbol=symbol,
        timeframe=timeframe,
        open_time=ANALYSIS_OPEN_TIME,
        ema20=100.0, ema50=100.0, ema100=100.0, ema20_slope=0.0, ema50_slope=0.0,
        close_vs_ema20=0.0, close_vs_ema50=0.0, close_vs_ema100=0.0, rsi14=50.0,
        atr14=atr14, atr14_pct=0.04,
        bb_middle20=100.0, bb_upper20_2=102.0, bb_lower20_2=98.0,
        bb_position20=0.5, bb_width20=0.04, return_volatility20=0.01,
        adx14=10.0, plus_di14=10.0, minus_di14=10.0,
        structure_high20=structure_high20, structure_low20=structure_low20,
        distance_to_structure_high20=0.05, distance_to_structure_low20=0.05,
        breakout_high20=False, breakdown_low20=False,
        volume_change_1=0.0, volume_zscore20=0.0,
        return_1=0.0, return_3=0.0, return_12=0.0, return_24h_equivalent=0.0,
        is_ready=True,
    )


def make_signal(direction, *, symbol="BTCUSDT", timeframe="H1"):
    from app.signals.models import Contribution, Direction, SignalDecision

    directional = direction is not Direction.NO_TRADE
    return SignalDecision(
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        symbol=symbol,
        timeframe=timeframe,
        analysis_open_time=ANALYSIS_OPEN_TIME,
        direction=direction,
        raw_score=8 if directional else 1,
        technical_score=8 if directional else 1,
        signal_strength=100 if directional else 12,
        confidence=None,
        contributions=(
            (Contribution(rule_id="TREND_FULL_BULL", score=3),) if directional else ()
        ),
        quality_reasons=() if directional else ("SCORE_BELOW_BUY_SELL_THRESHOLD",),
    )


def make_risk(signal, *, entry: Decimal = ENTRY, structure_low20=99.0,
              structure_high20=101.0, atr14=4.0):
    from app.risk.engine import evaluate_risk

    return evaluate_risk(
        signal,
        make_feature_row(
            atr14=atr14,
            structure_low20=structure_low20,
            structure_high20=structure_high20,
            symbol=signal.symbol,
            timeframe=signal.timeframe,
        ),
        make_candle(symbol=signal.symbol, timeframe=signal.timeframe),
        entry,
    )


def persist(direction=None, *, signal=None, risk=None, symbol="BTCUSDT", timeframe="H1",
            generated_at=None, duration_ms=42, **risk_kw):
    """Build aligned objects and call persist_generation_result.

    ``generated_at`` defaults to just after the analysis candle's close, so
    ``market_data_as_of <= generated_at < expires_at`` holds for any timeframe.
    """
    from app.persistence import persist_generation_result
    from app.signals.models import Direction

    if signal is None:
        signal = make_signal(direction or Direction.BUY, symbol=symbol, timeframe=timeframe)
    symbol, timeframe = signal.symbol, signal.timeframe
    candle = make_candle(symbol=symbol, timeframe=timeframe)
    risk = risk or make_risk(signal, **risk_kw)
    return persist_generation_result(
        signal_decision=signal,
        risk_decision=risk,
        analysis_candle=candle,
        generated_at=generated_at or (candle.close_time + timedelta(milliseconds=1)),
        duration_ms=duration_ms,
    )


# --------------------------------------------------------------------------- #
# Database lifecycle
# --------------------------------------------------------------------------- #

@pytest.fixture(scope="session", autouse=True)
def _migrated_database():
    if not TEST_DATABASE_URL:
        yield
        return

    from alembic.config import Config

    from alembic import command
    from app.config import settings
    from app.persistence.db import dispose_engines

    # Point the application at the disposable test database (settings is a
    # singleton that may already have been built with DATABASE_URL unset).
    settings.database_url = TEST_DATABASE_URL
    dispose_engines()

    cfg = Config()
    cfg.set_main_option("script_location", "alembic")
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    command.upgrade(cfg, "head")
    yield
    dispose_engines()


@pytest.fixture(autouse=True)
def _clean_tables(_migrated_database):
    if not TEST_DATABASE_URL:
        yield
        return
    from sqlalchemy import text

    from app.persistence.db import get_engine

    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE signal_events, generation_runs, signals, backtest_runs "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield
