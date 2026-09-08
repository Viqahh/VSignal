"""Durable coherence checks for an accepted BUY/SELL plan (hardening §1).

A corrupted final direction, style, horizon_bars, expires_at, or a non-empty
risk_reasons set on an accepted plan must raise ``PersistenceInputError`` and
leave no signal, event, or generation_run behind.
"""

from datetime import timedelta

import pytest
from sqlalchemy import text

from app.persistence.db import get_engine
from app.persistence.errors import PersistenceInputError
from app.signals.models import Direction

from .conftest import make_risk, make_signal, persist, requires_db

pytestmark = requires_db


def _counts():
    with get_engine().connect() as conn:
        return tuple(
            conn.execute(text(f"SELECT count(*) FROM {t}")).scalar_one()
            for t in ("signals", "signal_events", "generation_runs")
        )


@pytest.mark.parametrize(
    "corrupt",
    [
        pytest.param(lambda r: {"direction": Direction.SELL}, id="direction"),
        pytest.param(lambda r: {"candidate_direction": Direction.SELL}, id="candidate_direction"),
        pytest.param(lambda r: {"style": "SWING"}, id="style"),
        pytest.param(lambda r: {"horizon_bars": 99}, id="horizon_bars"),
        pytest.param(
            lambda r: {"expires_at": r.expires_at + timedelta(seconds=1)}, id="expires_at"
        ),
        pytest.param(lambda r: {"risk_reasons": ("ATR_TOO_SMALL",)}, id="risk_reasons"),
    ],
)
def test_corrupted_accepted_plan_rejected_and_nothing_persisted(corrupt):
    signal = make_signal(Direction.BUY)
    risk = make_risk(signal)  # H1 -> DAY_TRADE, 12 bars
    bad = risk.model_copy(update=corrupt(risk))

    with pytest.raises(PersistenceInputError):
        persist(signal=signal, risk=bad)

    assert _counts() == (0, 0, 0)


def test_a_clean_accepted_plan_still_persists():
    result = persist(signal=make_signal(Direction.BUY))
    assert result.created_signal is True
    assert _counts() == (1, 1, 1)
