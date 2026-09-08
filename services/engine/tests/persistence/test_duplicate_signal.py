
import pytest
from sqlalchemy import text

from app.persistence import PersistenceConflict, get_signal, get_signal_events
from app.persistence.db import get_engine
from app.signals.models import Contribution, Direction

from .conftest import make_risk, make_signal, persist, requires_db

pytestmark = requires_db


def _signal_with(**update):
    s = make_signal(Direction.BUY).model_copy(update=update)
    return s, make_risk(s)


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


# --------------------------------------------------------------------------- #
# Audit-payload equivalence (hardening §2): contributions / quality_reasons /
# risk_reasons are material. Ordering and element content must match exactly.
# --------------------------------------------------------------------------- #

_C1 = Contribution(rule_id="TREND_FULL_BULL", score=3)
_C2 = Contribution(rule_id="MOMENTUM_UP", score=2)


def test_exact_audit_retry_is_idempotent():
    s, r = _signal_with(contributions=(_C1, _C2), quality_reasons=())
    first = persist(signal=s, risk=r)
    s2, r2 = _signal_with(contributions=(_C1, _C2), quality_reasons=())
    second = persist(signal=s2, risk=r2, duration_ms=777)

    assert first.created_signal is True
    assert second.created_signal is False
    assert second.signal.id == first.signal.id
    assert list(get_signal(first.signal.id).contributions) == [
        {"rule_id": "TREND_FULL_BULL", "score": 3},
        {"rule_id": "MOMENTUM_UP", "score": 2},
    ]


def _only_signal_id():
    with get_engine().connect() as conn:
        return conn.execute(text("SELECT id FROM signals")).scalar_one()


def test_changed_contribution_content_conflicts():
    s, r = _signal_with(contributions=(_C1,))
    persist(signal=s, risk=r)
    s2, r2 = _signal_with(contributions=(Contribution(rule_id="TREND_FULL_BULL", score=2),))
    with pytest.raises(PersistenceConflict, match="contributions"):
        persist(signal=s2, risk=r2)
    assert list(get_signal(_only_signal_id()).contributions) == [
        {"rule_id": "TREND_FULL_BULL", "score": 3}
    ]


def test_changed_contribution_order_conflicts():
    s, r = _signal_with(contributions=(_C1, _C2))
    persist(signal=s, risk=r)
    s2, r2 = _signal_with(contributions=(_C2, _C1))
    with pytest.raises(PersistenceConflict, match="contributions"):
        persist(signal=s2, risk=r2)
    # original preserved
    assert list(get_signal(_only_signal_id()).contributions) == [
        {"rule_id": "TREND_FULL_BULL", "score": 3},
        {"rule_id": "MOMENTUM_UP", "score": 2},
    ]


def test_changed_quality_reasons_conflict():
    s, r = _signal_with(quality_reasons=())
    persist(signal=s, risk=r)
    s2, r2 = _signal_with(quality_reasons=("RSI_EXTREME_REDUCED_CANDIDATE",))
    with pytest.raises(PersistenceConflict, match="quality_reasons"):
        persist(signal=s2, risk=r2)
    assert list(get_signal(_only_signal_id()).quality_reasons) == []


def test_changed_risk_reasons_conflict():
    first = persist(Direction.BUY)
    # synthesise a differing stored audit payload; an accepted plan can never
    # carry risk_reasons, so drive the comparison via the stored row directly.
    with get_engine().begin() as conn:
        conn.execute(
            text("UPDATE signals SET risk_reasons = '[\"ATR_TOO_SMALL\"]'::jsonb "
                 "WHERE id = :i"),
            {"i": first.signal.id},
        )
    with pytest.raises(PersistenceConflict, match="risk_reasons"):
        persist(Direction.BUY)
    with get_engine().connect() as conn:
        assert conn.execute(text("SELECT count(*) FROM signals")).scalar_one() == 1
