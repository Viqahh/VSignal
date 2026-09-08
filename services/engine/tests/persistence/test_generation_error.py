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
        {"error_code": "provider timed out"},          # prose / spaces
        {"error_code": "timeout: Bearer abc123"},       # secret-bearing prose
        {"error_code": "HTTP 500 /foo"},                # spaces + slash
        {"error_code": "TRACE\n..."},                   # stack-trace fragment
        {"error_code": "market_data_unavailable"},      # lowercase
        {"error_code": "1_BAD_START"},                  # leading digit
        {"error_code": "BAD-DASH"},                     # hyphen
        {"error_code": "X" * 101},                      # over 100 chars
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


@pytest.mark.parametrize(
    "code",
    ["MARKET_DATA_UNAVAILABLE", "PROVIDER_RATE_LIMITED", "DATABASE_TIMEOUT", "E", "X" * 100],
)
def test_valid_machine_readable_codes_accepted_and_stored_verbatim(code):
    run = _record(error_code=code)
    assert run.error_code == code
    with get_engine().connect() as conn:
        stored = conn.execute(
            text("SELECT error_code FROM generation_runs ORDER BY created_at DESC LIMIT 1")
        ).scalar_one()
    assert stored == code


def test_error_code_column_has_db_length_guard():
    from sqlalchemy import inspect

    cols = {c["name"]: c for c in inspect(get_engine()).get_columns("generation_runs")}
    assert cols["error_code"]["type"].length == 100
