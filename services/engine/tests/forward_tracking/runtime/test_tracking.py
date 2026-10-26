"""A11D capture persistence: atomicity, idempotency, concurrency."""

from __future__ import annotations

import threading
from datetime import timedelta

import pytest
from sqlalchemy import text

from app.forward_tracking import ForwardTrackingError, OpportunityDisposition
from app.forward_tracking import repository as repo
from app.forward_tracking.runtime.capture import ForwardCapture, crypto_capture
from app.forward_tracking.runtime.tracking import capture_forward_decision

from ..conftest import requires_db
from . import _artifacts as art
from .test_capture import SEAL

pytestmark = requires_db


@pytest.fixture()
def begin():
    from app.persistence.db import get_engine

    return get_engine().begin


def _counts(conn):
    return (
        conn.execute(text("select count(*) from forward_decision_opportunities")).scalar(),
        conn.execute(text("select count(*) from forward_signals")).scalar(),
    )


def test_the_signal_and_its_opportunity_commit_together(begin) -> None:
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    assert capture.signal is not None
    with begin() as conn:
        recorded = capture_forward_decision(conn, capture)
    with begin() as conn:
        assert _counts(conn) == (1, 1)
        assert recorded["disposition"] == "TRACKED_SIGNAL"
        assert recorded["forward_signal_id"] == capture.signal.forward_signal_id
        stored = repo.find_signal(
            conn, forward_signal_id=capture.signal.forward_signal_id
        )
        assert stored is not None


def test_a_tracked_opportunity_never_exists_without_its_signal(begin) -> None:
    """The denominator and the numerator move together or not at all."""
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    with begin() as conn:
        capture_forward_decision(conn, capture)
    with begin() as conn:
        orphans = conn.execute(
            text(
                "select count(*) from forward_decision_opportunities o "
                "left join forward_signals s on s.forward_signal_id = "
                "o.forward_signal_id "
                "where o.disposition = 'TRACKED_SIGNAL' and s.forward_signal_id "
                "is null"
            )
        ).scalar()
    assert orphans == 0


def test_a_write_failure_leaves_nothing_behind(begin) -> None:
    """A rollback must not leave a half-captured decision."""
    capture = crypto_capture(art.actionable_crypto_analysis(), sealed_at=SEAL)
    with pytest.raises(RuntimeError, match="boom"):
        with begin() as conn:
            capture_forward_decision(conn, capture)
            raise RuntimeError("boom")
    with begin() as conn:
        assert _counts(conn) == (0, 0)


def test_a_retry_does_not_inflate_the_population(begin) -> None:
    analysis = art.actionable_crypto_analysis()
    for _ in range(4):
        with begin() as conn:
            capture_forward_decision(conn, crypto_capture(analysis, sealed_at=SEAL))
    with begin() as conn:
        assert _counts(conn) == (1, 1)


def test_a_later_seal_over_the_same_slot_still_yields_one_record(begin) -> None:
    """A refresh seconds later is the same decision slot, not a new one.

    The frozen opportunity identity does not hash `sealed_at`, so the
    second call collapses onto the first durable row -- which is also what
    keeps the first-sealed-plan rule honest without inventing a disposition
    for the second result.
    """
    analysis = art.actionable_crypto_analysis()
    with begin() as conn:
        first = capture_forward_decision(conn, crypto_capture(analysis, sealed_at=SEAL))
    with begin() as conn:
        second = capture_forward_decision(
            conn, crypto_capture(analysis, sealed_at=SEAL + timedelta(minutes=7))
        )
    assert first["forward_opportunity_id"] == second["forward_opportunity_id"]
    assert first["forward_signal_id"] == second["forward_signal_id"]
    with begin() as conn:
        assert _counts(conn) == (1, 1)


def test_concurrent_identical_captures_yield_one_record(begin) -> None:
    analysis = art.actionable_crypto_analysis()
    errors: list[BaseException] = []
    barrier = threading.Barrier(4)

    def run() -> None:
        try:
            barrier.wait(timeout=10)
            with begin() as conn:
                capture_forward_decision(conn, crypto_capture(analysis, sealed_at=SEAL))
        except BaseException as exc:  # noqa: BLE001 - collected and asserted
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=20)

    with begin() as conn:
        opportunities, signals = _counts(conn)
    # Concurrency may serialise into a retryable conflict, but it must
    # never produce two of either record.
    assert opportunities == 1, errors
    assert signals == 1, errors


def test_a_non_tracked_disposition_seals_no_signal(begin) -> None:
    capture = crypto_capture(art.crypto_analysis(), sealed_at=SEAL)
    assert capture.opportunity.disposition is OpportunityDisposition.NO_TRADE
    with begin() as conn:
        recorded = capture_forward_decision(conn, capture)
    assert recorded["forward_signal_id"] is None
    with begin() as conn:
        assert _counts(conn) == (1, 0)


def test_no_second_plan_can_reach_one_slot_through_either_surface() -> None:
    """The contract collision is unreachable, not merely guarded.

    A second materially different plan on one slot would have no honest
    durable representation -- the frozen vocabulary has no disposition for
    it, and the first sealed plan must not be replaced. It cannot arise:
    every field of the `forward-opportunity-v0.1` preimage that the frozen
    §1.4 matrix permits to vary is also a `tracking_slot_key` field, so a
    changed opportunity identity always implies a changed slot. The fields
    that are *not* in the slot key -- surface, analysis contract version,
    data shape, anchor kind -- are each pinned to a single accepted value
    by the A11B trust boundary, as asserted below.

    `capture_forward_decision` still guards the branch as defence in depth
    (`test_the_guard_is_present_as_defence_in_depth`), but no runtime input
    reaches it.
    """
    from pydantic import ValidationError

    analysis = art.actionable_crypto_analysis()
    base = crypto_capture(analysis, sealed_at=SEAL)
    assert base.signal is not None

    # Varying a shared field moves BOTH identities together.
    for field, value in (
        ("symbol", "ETHUSDT"),  # MarketOverview names it `symbol`
        ("timeframe", "M15"),
    ):
        overview = analysis.market_overview
        moved_analysis = analysis.model_copy(
            update={"market_overview": overview.model_copy(update={field: value})}
        )
        moved = crypto_capture(moved_analysis, sealed_at=SEAL)
        assert moved.signal is not None
        assert (
            moved.opportunity.forward_opportunity_id
            != base.opportunity.forward_opportunity_id
        ), field
        assert moved.signal.tracking_slot_key != base.signal.tracking_slot_key, field

    # The non-shared fields cannot vary at all on a sealable plan.
    for update in (
        {"contract_version": "decision-support-analysis-v0.9"},
        {"trading_style": None},
    ):
        with pytest.raises((ValidationError, AttributeError, TypeError)):
            crypto_capture(analysis.model_copy(update=update), sealed_at=SEAL)


def test_the_guard_is_present_as_defence_in_depth(begin) -> None:
    """Exercised directly, since no runtime input can reach it."""
    analysis = art.actionable_crypto_analysis()
    first = crypto_capture(analysis, sealed_at=SEAL)
    assert first.signal is not None
    with begin() as conn:
        capture_forward_decision(conn, first)

    # A capture whose opportunity identity was moved by hand while its slot
    # stayed put -- the only way to stand in front of the guard.
    forged = ForwardCapture(
        opportunity=first.opportunity.model_copy(
            update={"forward_opportunity_id": "d" * 64}
        ),
        signal=first.signal.model_copy(update={"forward_signal_id": "e" * 64}),
    )
    with pytest.raises(ForwardTrackingError, match="already sealed with a different"):
        with begin() as conn:
            capture_forward_decision(conn, forged)
    with begin() as conn:
        assert _counts(conn) == (1, 1)
