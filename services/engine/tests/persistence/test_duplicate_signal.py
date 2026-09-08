
import pytest
from sqlalchemy import text

from app.persistence import PersistenceConflict, get_signal_events
from app.persistence.db import get_engine
from app.signals.models import Direction

from .conftest import make_risk, make_signal, persist, requires_db

pytestmark = requires_db


def test_equivalent_retry_reuses_the_signal_and_creates_no_duplicate_event():
    first = persist(Direction.BUY)
    second = persist(Direction.BUY, duration_ms=999)

    assert first.created_signal is True
    assert second.created_signal is False
    assert second.signal.id == first.signal.id

    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM signals")).scalar_one() == 1
        assert conn.execute(text("SELECT count(*) FROM signal_events")).scalar_one() == 1
        # a fresh generation_run per attempt, both linked to the one signal
        runs = conn.execute(
            text("SELECT signal_id FROM generation_runs ORDER BY created_at")
        ).scalars().all()
    assert runs == [first.signal.id, first.signal.id]
    assert [e.event_type for e in get_signal_events(first.signal.id)] == ["SIGNAL_CREATED"]


def test_same_identity_different_material_field_conflicts():
    persist(Direction.BUY, structure_low20=99.0, atr14=4.0)  # R = 5

    signal = make_signal(Direction.BUY)
    conflicting_risk = make_risk(signal, structure_low20=90.0, atr14=4.0)  # R = 11
    with pytest.raises(PersistenceConflict, match="different"):
        persist(signal=signal, risk=conflicting_risk)

    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM signals")).scalar_one() == 1
        # the conflicting attempt's transaction rolled back — no orphan run
        assert conn.execute(text("SELECT count(*) FROM generation_runs")).scalar_one() == 1
