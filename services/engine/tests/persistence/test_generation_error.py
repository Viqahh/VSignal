from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app.persistence import record_generation_error
from app.persistence.db import get_engine
from app.persistence.enums import GenerationResult
from app.persistence.errors import PersistenceInputError

from .conftest import ANALYSIS_OPEN_TIME, requires_db

pytestmark = requires_db

DATA_AS_OF = ANALYSIS_OPEN_TIME + timedelta(hours=1)


def _record(**overrides):
    kwargs = dict(
        symbol="BTCUSDT",
        timeframe="H1",
        data_as_of=DATA_AS_OF,
        strategy_version="trend-baseline-v0.1",
        feature_version="features-v0.1",
        risk_version="risk-v0.1",
        error_code="MARKET_DATA_UNAVAILABLE",
        duration_ms=3,
    )
    kwargs.update(overrides)
    return record_generation_error(**kwargs)


def test_error_run_persisted_without_signal_or_events():
    run = _record()
    assert run.result is GenerationResult.ERROR
    assert run.error_code == "MARKET_DATA_UNAVAILABLE"
    assert run.signal_id is None
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM signals")).scalar_one() == 0
        assert conn.execute(text("SELECT count(*) FROM signal_events")).scalar_one() == 0
        runs = conn.execute(
            text("SELECT count(*) FROM generation_runs WHERE result = 'ERROR'")
        ).scalar_one()
    assert runs == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"error_code": ""},
        {"error_code": "   "},
        {"duration_ms": -1},
        {"data_as_of": datetime(2024, 6, 1)},  # naive
        {"data_as_of": datetime(2024, 6, 1, tzinfo=timezone(timedelta(hours=8)))},
        {"symbol": "btcusdt"},
        {"symbol": "XRPUSDT"},
        {"timeframe": "h1"},
        {"timeframe": "D1"},
    ],
)
def test_invalid_error_inputs_rejected(overrides):
    with pytest.raises(PersistenceInputError):
        _record(**overrides)


def test_error_code_is_stored_verbatim_not_a_dump():
    run = _record(error_code="  PROVIDER_RATE_LIMITED  ")
    assert run.error_code == "PROVIDER_RATE_LIMITED"
    # a giant blob (e.g. a stack trace) is rejected by the length guard
    with pytest.raises(PersistenceInputError, match="too long"):
        _record(error_code="X" * 500)
