"""G8B: the engine reads every state the reliability work can leave behind.

`test_scheduler_status.py` covers the G8A contract and the synthetic end-to-end
run. G8B added three new things the state document can say — a recovered crash,
a crash-loop halt and a cleared halt — plus a transition ring and a sanitized
reason, and the engine's read-only view is what the owner's page shows for all
of them. This file asserts that seam, and nothing else.

Deliberately narrow in its imports: the real scheduler and the real status
reader, and neither the API router nor the journal. Both halves are pure
stdlib, so this runs without the engine's web or AI provider dependencies.
"""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from mt5.local_gold_scheduler import (  # noqa: E402
    CRASH_LOOP_HALTED,
    CRASH_RECOVERED,
    POLICY_ABSENT,
    Limits,
    Scheduler,
    State,
    close_session,
    open_session,
    recover,
)

from app.local_gold_scheduler_status import (  # noqa: E402
    BLOCKED,
    DEGRADED,
    RUNNING,
    STOPPED,
    scheduler_status,
)

NOW = datetime(2026, 11, 11, 12, 0, 30, tzinfo=UTC)
BAR = datetime(2026, 11, 11, 11, 45, tzinfo=UTC)
VERIFIED = {"verification": "VERIFIED"}
LIMITS = Limits(restart_budget=3, crash_window_seconds=900)
SENTINEL = "identifying-owner-name-9f3a"


def policy(directory: Path, timeframe: str = "M15") -> Path:
    path = directory / f"policy-{timeframe}.json"
    path.write_text(json.dumps({
        "approval_id": "SYNTHETIC-ONLY",
        "timeframe": timeframe,
        "valid_from_utc": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until_utc": (NOW + timedelta(hours=1)).isoformat(),
    }))
    return path


def scheduler_at(
    directory: Path, timeframes=("M15",), *, answers=None, policies=None, now=NOW,
):
    """The real scheduler over a real state file, with an in-process cycle."""
    state_path = directory / "scheduler.json"
    if policies is None:
        policies = {frame: policy(directory, frame) for frame in timeframes}
    scheduler = Scheduler(
        State(state_path, timeframes),
        timeframes,
        cycle=lambda frame, bar: (answers or {}).get(frame, VERIFIED),
        confirm_backend=lambda _timeframe: None,
        policies=policies,
        limits=LIMITS,
        clock=lambda: now,
        monotonic=lambda: now.timestamp(),
        sleep=lambda _seconds: None,
    )
    return scheduler, state_path


def test_a_verified_cycle_reads_as_running_through_the_engine(tmp_path: Path):
    scheduler, state_path = scheduler_at(tmp_path)
    scheduler.tick()
    answer = scheduler_status("M15", NOW, state_path)
    assert answer["state"] == RUNNING
    assert answer["last_bar_utc"] == BAR.isoformat()
    assert answer["cycles_recorded"] == 1


def test_a_start_that_has_not_ticked_is_not_reported_as_alive(tmp_path: Path):
    """No heartbeat has been written, so the engine may not call it running."""
    state_path = tmp_path / "scheduler.json"
    open_session(State(state_path, ("M15",)), ("M15",), NOW, LIMITS)
    assert scheduler_status("M15", NOW, state_path)["state"] == STOPPED


def test_a_recovered_crash_reads_as_degraded_and_not_as_running(tmp_path: Path):
    """G8B2A: a new process is liveness, never a verdict.

    The first session cycles its candle and then dies without closing. The
    restart finds the session open, carries `CRASH_RECOVERED`, and ticks — and
    because that candle is already handled, nothing is due and only the latch
    speaks. The engine must show the gap rather than a healthy scheduler.
    """
    state_path = tmp_path / "scheduler.json"
    open_session(State(state_path, ("M15",)), ("M15",), NOW, LIMITS)
    first, _path = scheduler_at(tmp_path)
    first.tick()
    assert scheduler_status("M15", NOW, state_path)["state"] == RUNNING

    later = NOW + timedelta(seconds=40)
    open_session(State(state_path, ("M15",)), ("M15",), later, LIMITS)
    resumed, _again = scheduler_at(tmp_path, now=later)
    resumed.tick()

    answer = scheduler_status("M15", later, state_path)
    assert answer["state"] == DEGRADED
    assert answer["reason"] == f"{CRASH_RECOVERED}:1"
    assert answer["cycles_recorded"] == 1  # and no candle was cycled twice


def test_a_crash_loop_halt_reads_as_stopped_with_its_own_reason(tmp_path: Path):
    """Never `RUNNING`, and never the generic stale-heartbeat reason either."""
    state_path = tmp_path / "scheduler.json"
    for seconds in (0, 40, 80, 120):
        open_session(State(state_path, ("M15",)), ("M15",),
                     NOW + timedelta(seconds=seconds), LIMITS)
    answer = scheduler_status("M15", NOW + timedelta(seconds=121), state_path)
    assert answer["state"] == STOPPED
    assert answer["reason"] == f"{CRASH_LOOP_HALTED}:3"


def test_a_recovered_halt_lets_the_engine_report_a_run_again(tmp_path: Path):
    state_path = tmp_path / "scheduler.json"
    for seconds in (0, 40, 80, 120):
        open_session(State(state_path, ("M15",)), ("M15",),
                     NOW + timedelta(seconds=seconds), LIMITS)
    base = NOW + timedelta(minutes=5)
    recover(State(state_path), base)
    scheduler, _path = scheduler_at(tmp_path, now=base + timedelta(seconds=10))
    scheduler.tick()
    answer = scheduler_status("M15", base + timedelta(seconds=10), state_path)
    assert answer["state"] == RUNNING


def test_a_graceful_stop_keeps_its_own_reason(tmp_path: Path):
    scheduler, state_path = scheduler_at(tmp_path)
    scheduler.stopping = "SHUTDOWN_SIGNAL:SIGTERM"
    scheduler.run(ticks=1)
    close_session(State(state_path, ("M15",)), NOW)
    answer = scheduler_status("M15", NOW, state_path)
    assert answer["state"] == STOPPED
    assert answer["reason"] == "SHUTDOWN_SIGNAL:SIGTERM"


def test_the_two_timeframes_report_independently_after_a_crash(tmp_path: Path):
    state_path = tmp_path / "scheduler.json"
    frames = ("M15", "H1")
    open_session(State(state_path, frames), frames, NOW, LIMITS)
    later = NOW + timedelta(seconds=40)
    open_session(State(state_path, frames), frames, later, LIMITS)
    scheduler, _path = scheduler_at(
        tmp_path, frames, answers={"H1": {"verification": "MISSED"}}, now=later,
    )
    scheduler.tick()
    assert scheduler_status("M15", later, state_path)["state"] == RUNNING
    assert scheduler_status("H1", later, state_path)["state"] == DEGRADED


def test_the_transition_ring_never_reaches_the_engines_status_payload(tmp_path: Path):
    """The ring is for `scheduler status`; the page's payload keeps its shape."""
    scheduler, state_path = scheduler_at(tmp_path)
    scheduler.tick()
    answer = scheduler_status("M15", NOW, state_path)
    assert "history" not in answer
    assert set(answer) == {
        "state", "reason", "last_bar_utc", "last_cycle_utc", "last_outcome",
        "in_flight_bar_utc", "missed_bars", "cycles_attempted", "cycles_recorded",
        "heartbeat_utc", "pid",
    }


def test_a_missing_policy_path_never_reaches_the_engines_status(tmp_path: Path):
    """G8B final: the reason is sanitized at its source, not just in the ring."""
    absent = tmp_path / SENTINEL / f"{SENTINEL}-policy.json"
    absent.parent.mkdir()
    scheduler, state_path = scheduler_at(tmp_path, policies={"M15": absent})
    scheduler.tick()
    answer = scheduler_status("M15", NOW, state_path)
    assert answer["state"] == BLOCKED
    assert answer["reason"] == f"{POLICY_ABSENT}: FileNotFoundError:ENOENT"
    for place in (json.dumps(answer), state_path.read_text()):
        assert SENTINEL not in place
        assert str(absent) not in place
        assert "No such file" not in place
