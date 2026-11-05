"""One owner-local monitoring cycle per completed M15 candle (MVP2-A).

Engine-only and synthetic. The cycle orchestrates; it decides nothing. The
canonical direction, the broker comparison and the alert reservation all come
from the code Check Now already uses, called here and never copied, so a cycle
can neither widen decision authority nor relax a fail-closed rule.

Nothing here sends, exports, pairs a handset or talks to MT5, and no cycle ever
starts a session: after a crash or a sleep the owner restarts monitoring by
hand.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from app.local_gold import Journal, completed_bar

Clock = Callable[[], datetime]
Checker = Callable[..., dict]

DUPLICATE_REASON = "Bar already processed: at or below the deduplication watermark"


def run_cycle(
    journal: Journal, checker: Checker, *, clock: Clock | None = None
) -> dict:
    """Run at most one cycle for the latest completed M15 candle.

    `clock` exists for offline tests of bar boundaries, gaps, expiry and
    restart. It is a keyword-only argument of this function alone: no HTTP
    request can reach it.
    """
    tick = clock or (lambda: datetime.now(UTC))
    now = tick()
    bar_open = completed_bar(now)
    processed = journal.last_processed_bar()
    if processed is not None and bar_open <= processed:
        # Refused before any work: no audit row, no alert, no provider call.
        return _outcome(bar_open, "DUPLICATE", DUPLICATE_REASON, None)
    view = checker(journal, new_candle_event=True, clock=tick)
    decision = view.get("decision") or {}
    recorded = journal.record_cycle(
        bar_open,
        now,
        verification=str(view.get("verification", "UNAVAILABLE")),
        reason=str(view.get("reason", "")),
        direction=str(decision.get("direction") or "NONE"),
        alert=str(view.get("alert", "NONE")),
        session="LIVE" if view.get("running") else "STOPPED",
    )
    return _outcome(
        bar_open,
        "RECORDED" if recorded else "DUPLICATE",
        view.get("reason", "") if recorded else DUPLICATE_REASON,
        view,
    )


def _outcome(bar_open: datetime, cycle: str, reason: str, view: dict | None) -> dict:
    return {
        "cycle": cycle,
        "bar_open_utc": bar_open.isoformat(),
        "reason": reason,
        "view": view,
    }
