"""The one-transaction capture of an observed decision into the three stores.

The denominator and the numerator must move together: a `TRACKED_SIGNAL`
opportunity may never exist without its sealed signal, and a successfully
returned analysis must not silently escape the decision population because
one write failed. Both follow from doing the whole capture inside the
caller's transaction and failing closed otherwise.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Connection

from .. import repository as repo
from ..domain import ForwardTrackingError, OpportunityDisposition
from .capture import ForwardCapture

__all__ = ["capture_forward_decision"]


def capture_forward_decision(
    conn: Connection, capture: ForwardCapture
) -> dict[str, Any]:
    """Seal the plan and record its opportunity atomically.

    **Opportunity identity is checked first.** A retry, a refresh and a
    concurrent duplicate all recompute the same `forward-opportunity-v0.1`
    digest, so an existing row ends the call: the population counts unique
    decision slots, not requests, and no second plan is sealed for a slot
    that is already tracked.

    That ordering is also what keeps the accepted `tracking_slot_key` UNIQUE
    rule honest without inventing a disposition. The first sealed plan wins;
    a later request over the same anchor and the same requested family maps
    to the **same** opportunity identity, so it returns the existing record
    instead of needing a durable representation the frozen vocabulary does
    not have.
    """
    existing = repo.find_opportunity(
        conn, forward_opportunity_id=capture.opportunity.forward_opportunity_id
    )
    if existing is not None:
        return existing

    if capture.signal is not None:
        stored = repo.find_signal_by_slot(
            conn, tracking_slot_key=capture.signal.tracking_slot_key
        )
        if (
            stored is not None
            and stored["forward_signal_id"] != capture.signal.forward_signal_id
        ):
            # The slot is already sealed with a materially different plan,
            # yet this decision carries a *different* opportunity identity --
            # so the existing-row path above did not catch it. The frozen
            # vocabulary has no honest durable representation for a second
            # result on one slot, and the first sealed plan must not be
            # replaced, so this fails closed and is reported rather than
            # absorbed by an invented disposition.
            raise ForwardTrackingError(
                "decision slot "
                f"{capture.signal.tracking_slot_key} is already sealed with a "
                f"different plan ({stored['forward_signal_id']}); the first "
                "sealed plan wins and the frozen disposition vocabulary has no "
                "representation for the second"
            )
        repo.seal_signal(conn, capture.signal)

    recorded = repo.record_opportunity(conn, capture.opportunity)
    if (
        capture.opportunity.disposition is OpportunityDisposition.TRACKED_SIGNAL
        and recorded.get("forward_signal_id") is None
    ):
        raise ForwardTrackingError(
            "a TRACKED_SIGNAL opportunity must reference its sealed signal"
        )
    return recorded
