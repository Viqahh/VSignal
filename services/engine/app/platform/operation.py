"""One answer to "what is monitoring doing now", for the page and the desktop panel.

Reads only. Every state is something the host, the terminal or the owner's native
session recorded; a missing observation is reported as missing, never guessed.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from app.local_gold import period
from app.platform import alerts as alerting
from app.platform import market_hours
from app.platform.workspace import TIMEFRAMES, Workspace, monitoring_enabled

KEY = "operation:session"  # written by the native session module, never by a route
FRESH = timedelta(seconds=30)
VERIFIED = ("VERIFIED", "BROKER_VERIFIED")
GRACE = timedelta(minutes=2)


def session(settings: dict[str, str]) -> dict:
    try:
        value = json.loads(settings.get(KEY) or "{}")
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


def _time(value: object) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return parsed if parsed and parsed.tzinfo else None


def next_due(timeframe: str, now: datetime, sessions, offset) -> datetime | None:
    """When the next candle closes with the market open. None when that is not known."""
    step = period(timeframe)
    boundary = datetime.fromtimestamp((now.timestamp() // step.total_seconds() + 1)
                                      * step.total_seconds(), UTC)
    if market_hours.open_at(sessions, offset, now) is None:
        return boundary  # no calendar was published: the clock's own boundary
    for n in range(int(timedelta(days=4) / step)):
        moment = boundary + n * step
        if market_hours.open_at(sessions, offset, moment + timedelta(seconds=3)):
            return moment
    return None


def view(workspace: Workspace, settings: dict[str, str], agents: list[dict],
         now: datetime) -> dict:
    record = session(settings)
    approval = workspace.read_only_full_book_approval()
    demo = workspace.demo_session_grant()
    authorized = approval is not None and approval.current(now)
    if demo is not None and demo.valid_from_utc <= now <= demo.valid_until_utc:
        approval = demo
        authorized = True
    if authorized and approval is demo:
        record = {"session_id": demo.session_id, "kind": "DEMO_EXECUTION",
                  "started_utc": demo.valid_from_utc.isoformat(),
                  "deadline_utc": demo.valid_until_utc.isoformat()}
    elif authorized:
        if record.get("ended_reason") or (record.get("deadline_utc") and
                                          _time(record["deadline_utc"]) != approval.valid_until_utc):
            record = {}
        record = {**record, "kind": record.get("kind") or "READ_ONLY_MONITORING",
                  "started_utc": approval.valid_from_utc.isoformat(),
                  "deadline_utc": approval.valid_until_utc.isoformat()}
    frames = [frame for frame in TIMEFRAMES if monitoring_enabled(settings, frame)]
    sessions, offset = market_hours.calendar(workspace.demo_state_path())
    market = market_hours.open_at(sessions, offset, now)
    host = next((agent for agent in agents if agent["state"] == "LIVE"), None)
    report = alerting.host_report(settings, host["agent_id"], now) if host else {}
    try:
        scheduler = json.loads(workspace.scheduler_state_path().read_text())["timeframes"]
    except (OSError, ValueError, KeyError, TypeError):
        scheduler = {}

    per_frame = {}
    for frame in TIMEFRAMES:
        row = scheduler.get(frame) if isinstance(scheduler.get(frame), dict) else {}
        missed = None
        try:
            history = workspace.journal(frame).cycle_history(120)
        except Exception:  # noqa: BLE001 - an unreadable journal is an absent observation
            history = []
        good = next((item for item in history if item["verification"] in VERIFIED), None)
        if frame in frames and market is True:
            step = period(frame)
            closed = datetime.fromtimestamp(now.timestamp() // step.total_seconds()
                                            * step.total_seconds(), UTC)
            due = closed if now >= closed + GRACE else closed - step
            anchor = _time(record.get("observing_since_utc"))
            if (anchor is not None and due - step >= anchor
                    and market_hours.open_at(sessions, offset, due + timedelta(seconds=3))
                    and not any(_time(item["bar_open_utc"]) == due - step
                                and item["verification"] in VERIFIED for item in history)):
                missed = (due - step).isoformat()
        per_frame[frame] = {
            "enabled": frame in frames,
            "last_observation_utc": good["recorded_utc"] if good else None,
            "last_candle_utc": good["bar_open_utc"] if good else None,
            "direction": good["direction"] if good else None,
            "next_utc": (at.isoformat() if (at := next_due(frame, now, sessions, offset))
                         else None) if frame in frames and authorized else None,
            "missed_candle_utc": missed,
            "scheduler_health": row.get("health"), "scheduler_reason": row.get("reason"),
        }

    if not authorized:
        state = ("AUTHORIZATION_EXPIRED" if record.get("ended_reason") == "DEADLINE"
                 or (approval is not None and not record.get("ended_reason"))
                 else "NOT_AUTHORIZED")
    elif not frames:
        state = "PAUSED"
    elif host is None or not report:
        state = "HOST_UNAVAILABLE"
    elif market is False:
        state = "MARKET_CLOSED"
    else:
        read, tick = _time(report.get("read_at_utc")), _time(report.get("tick_at_utc"))
        at = _time(report.get("at"))
        if read is None or at - read > FRESH:
            state = "TERMINAL_DISCONNECTED"
        elif tick is None or at - tick > FRESH:
            state = "DATA_STALE"
        elif any(item["missed_candle_utc"] for item in per_frame.values()):
            state = "CANDLE_MISSED"
        else:
            state = "OBSERVING"
    return {
        "state": state,
        "market": {True: "OPEN", False: "CLOSED", None: "UNKNOWN"}[market],
        "session": {name: record.get(name) for name in (
            "session_id", "kind", "started_utc", "deadline_utc", "max_until_utc",
            "ended_utc", "ended_reason")} | ({"deadline_utc": approval.valid_until_utc.isoformat()}
            if authorized and not record.get("deadline_utc") else {}),
        "recovery": record.get("recovery") or {"state": "NONE"},
        "supervisor_seen_utc": record.get("at_utc"),
        "timeframes": per_frame,
    }
