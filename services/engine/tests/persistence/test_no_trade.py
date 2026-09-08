
from sqlalchemy import text

from app.persistence.db import get_engine
from app.persistence.enums import GenerationResult
from app.signals.models import Direction

from .conftest import make_risk, make_signal, persist, requires_db

pytestmark = requires_db


def _counts():
    with get_engine().connect() as conn:
        return (
            conn.execute(text("SELECT count(*) FROM signals")).scalar_one(),
            conn.execute(text("SELECT count(*) FROM signal_events")).scalar_one(),
            conn.execute(text("SELECT count(*) FROM generation_runs")).scalar_one(),
        )


def test_phase4_weak_score_no_trade_writes_only_a_generation_run():
    result = persist(Direction.NO_TRADE)
    assert result.signal is None
    assert result.created_signal is False
    assert result.generation_run.result is GenerationResult.NO_TRADE
    assert result.generation_run.signal_id is None
    assert _counts() == (0, 0, 1)


def test_phase5_atr_too_small_no_trade():
    signal = make_signal(Direction.BUY)
    risk = make_risk(signal, atr14=0.0)  # -> ATR_TOO_SMALL NO_TRADE
    assert risk.direction is Direction.NO_TRADE
    result = persist(signal=signal, risk=risk)
    assert result.signal is None
    assert result.generation_run.result is GenerationResult.NO_TRADE
    assert _counts() == (0, 0, 1)


def test_phase5_stop_too_wide_no_trade():
    signal = make_signal(Direction.BUY)
    risk = make_risk(signal, structure_low20=80.0, atr14=4.0)  # -> STOP_TOO_WIDE
    assert risk.direction is Direction.NO_TRADE
    assert risk.risk_reasons == ("STOP_TOO_WIDE",)
    result = persist(signal=signal, risk=risk)
    assert result.signal is None
    assert result.generation_run.result is GenerationResult.NO_TRADE
    assert _counts() == (0, 0, 1)
