"""G8A: what the engine may truthfully say about the local monitoring scheduler.

The scheduler is a separate owner-local process (`mt5/local_gold_scheduler.py`)
that asks this engine for one cycle per completed candle. It is deliberately
separate: it must keep ticking while no browser is open, and it must not be
able to reach anything inside this process except the `/cycle` route.

So the engine does not run it, start it or stop it. It reads the one small
state document the scheduler replaces atomically, and only to *report*. This
module is read-only by construction — it opens nothing for writing and makes no
decision any cycle, alert or order depends on.

Three things it will not do, because each would be a claim the engine cannot
support:

* It never reports a scheduler at all unless the owner pointed this engine at
  one. An unconfigured scheduler is `NONE`, which is what the status view said
  before G8A and is still the truth in any environment without one.
* It never reports `RUNNING` on the strength of a written word. The document is
  a record of the past; a heartbeat that has expired means nobody has ticked,
  so the answer is `STOPPED` however healthy the file looks. A scheduler that
  was killed cannot write its own epitaph.
* It never derives scheduler health from the owner's manual session. An open
  manual session is not monitoring, and it lives in its own field.
"""

from __future__ import annotations

import json
import os
import stat
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.platform.host_fs import open_private

SCHEDULER_STATE_ENV = "VSIGNAL_LOCAL_GOLD_SCHEDULER_STATE"
STATE_VERSION = 1
MAX_STATE_BYTES = 65536

NONE = "NONE"
RUNNING = "RUNNING"
STOPPED = "STOPPED"
DEGRADED = "DEGRADED"
BLOCKED = "BLOCKED"
HEALTH = (RUNNING, STOPPED, DEGRADED, BLOCKED)

NOT_CONFIGURED = ""
STATE_UNREADABLE = "STATE_UNREADABLE"
HEARTBEAT_STALE = "HEARTBEAT_STALE"
NOT_SCHEDULED = "NOT_SCHEDULED"

EMPTY = {
    "state": NONE,
    "reason": NOT_CONFIGURED,
    "last_bar_utc": None,
    "last_cycle_utc": None,
    "last_outcome": None,
    "in_flight_bar_utc": None,
    "missed_bars": 0,
    "cycles_attempted": 0,
    "cycles_recorded": 0,
    "heartbeat_utc": None,
    "pid": None,
}


def _read(path: Path) -> dict | None:
    """Read the document defensively. Anything unexpected is unreadable, not a default."""
    try:
        fd = open_private(path, os.O_RDONLY)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_STATE_BYTES:
            return None
        raw = os.read(fd, MAX_STATE_BYTES + 1)
    except OSError:
        return None
    finally:
        os.close(fd)
    try:
        document = json.loads(raw)
    except (ValueError, UnicodeError):
        return None
    if not isinstance(document, dict) or document.get("version") != STATE_VERSION:
        return None
    if not isinstance(document.get("timeframes"), dict):
        return None
    return document


def _moment(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        return None
    return parsed


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else 0


def scheduler_status(
    timeframe: str, now: datetime | None = None, path: Path | None = None
) -> dict:
    """The scheduler's own state for one timeframe, or `NONE` when there is none."""
    now = now or datetime.now(UTC)
    if path is None:
        configured = os.environ.get(SCHEDULER_STATE_ENV, "")
        if not configured:
            return dict(EMPTY)
        path = Path(configured)
    if not path.is_absolute():
        return {**EMPTY, "state": STOPPED, "reason": STATE_UNREADABLE}
    document = _read(path)
    if document is None:
        return {**EMPTY, "state": STOPPED, "reason": STATE_UNREADABLE}
    process = str(document.get("health") or STOPPED)
    if process not in HEALTH:
        return {**EMPTY, "state": STOPPED, "reason": STATE_UNREADABLE}
    expires = _moment(document.get("heartbeat_expires_utc"))
    if expires is None or now > expires:
        # Nobody has ticked within the interval the scheduler itself wrote down.
        process = STOPPED
    frame = document["timeframes"].get(timeframe)
    if not isinstance(frame, dict):
        # This engine's timeframe is not one the scheduler was asked to watch.
        return {**EMPTY, "state": STOPPED, "reason": NOT_SCHEDULED}
    health = str(frame.get("health") or STOPPED)
    reason = str(frame.get("reason") or "")
    if process == STOPPED:
        health, reason = STOPPED, HEARTBEAT_STALE if str(document.get("health")) in (
            RUNNING, DEGRADED, BLOCKED
        ) else str(document.get("reason") or "")
    elif health not in HEALTH:
        health, reason = STOPPED, STATE_UNREADABLE
    return {
        "state": health,
        "reason": reason,
        "last_bar_utc": frame.get("last_bar_utc") if isinstance(frame.get("last_bar_utc"), str)
        else None,
        "last_cycle_utc": frame.get("last_cycle_utc")
        if isinstance(frame.get("last_cycle_utc"), str) else None,
        "last_outcome": frame.get("last_outcome") if isinstance(frame.get("last_outcome"), str)
        else None,
        "in_flight_bar_utc": frame.get("in_flight_bar_utc")
        if isinstance(frame.get("in_flight_bar_utc"), str) else None,
        "missed_bars": _count(frame.get("missed_bars")),
        "cycles_attempted": _count(frame.get("cycles_attempted")),
        "cycles_recorded": _count(frame.get("cycles_recorded")),
        "heartbeat_utc": document.get("heartbeat_utc")
        if isinstance(document.get("heartbeat_utc"), str) else None,
        "pid": document.get("pid") if isinstance(document.get("pid"), int) else None,
    }
