"""A12B read-only aggregation over disposable A11 PostgreSQL evidence."""

from __future__ import annotations

from sqlalchemy import text

from app.forward_tracking import repository as repo
from app.forward_tracking.models import (
    ForwardDecisionOpportunity,
    ForwardOutcomeEvent,
    ForwardSignal,
)
from app.performance.forward import forward_slice
from app.persistence.db import get_engine
from tests.test_a12b_performance import _batch

from .conftest import requires_db

pytestmark = requires_db


def test_disposable_postgres_replay_is_read_only():
    rows, signals, events = _batch(outcome="TP_HIT")
    with get_engine().begin() as conn:
        for signal in signals:
            repo.seal_signal(conn, ForwardSignal.model_validate(signal))
        for row in rows:
            repo.record_opportunity(conn, ForwardDecisionOpportunity.model_validate(row))
        for event in events:
            repo.append_event(conn, ForwardOutcomeEvent.model_validate(event))

    def counts():
        with get_engine().connect() as conn:
            return tuple(conn.execute(text(f"select count(*) from {name}")).scalar() for name in (
                "forward_decision_opportunities", "forward_signals", "forward_outcome_events",
            ))

    before = counts()
    result = forward_slice(family="CRYPTO", level="1", breakdown_by="instrument")
    after = counts()
    assert before == after
    assert result.metrics.signal_coverage.value == "1.000000000000"
    assert result.context_counts.resolved == 30
    assert [row.key for row in result.breakdowns] == ["BTCUSDT"]
