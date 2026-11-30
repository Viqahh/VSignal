"""G8A: the engine reports the local scheduler truthfully, or not at all.

Two halves. The first checks what the engine may say about a state document it
did not write: an unconfigured scheduler is `NONE`, an unreadable or foreign
document is `STOPPED`, and an expired heartbeat is `STOPPED` whatever the
document claims — a killed process cannot write its own epitaph.

The second is a real synthetic end-to-end: the actual scheduler from
`mt5/local_gold_scheduler.py` drives the actual `run_cycle` against a real
journal, and the status view the Gold Monitor page reads is then asserted. No
socket, no provider, no terminal and no order: the scheduler's outward call is
replaced by a direct call into the engine's own cycle, which is what the HTTP
client does over loopback.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.api import local_gold as gold_api
from app.local_gold import Journal, completed_bar
from app.local_gold_cycle import run_cycle
from app.local_gold_scheduler_status import (
    BLOCKED,
    DEGRADED,
    HEARTBEAT_STALE,
    NONE,
    NOT_SCHEDULED,
    RUNNING,
    SCHEDULER_STATE_ENV,
    STATE_UNREADABLE,
    STOPPED,
    scheduler_status,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from mt5.local_gold_scheduler import (  # noqa: E402
    POLICY_ABSENT,
    Limits,
    Scheduler,
    State,
)
from mt5.local_gold_scheduler import report as scheduler_report  # noqa: E402

from tests.local_gold.test_local_gold import NOW, alert_policy  # noqa: E402
from tests.local_gold.test_monitor_cycle import (  # noqa: E402
    BAR,
    VERIFIED_REASON,
    armed,
    checked,
    cycles,
)

CLOCK = lambda: NOW  # noqa: E731 - the injected simulated clock


def document(**updates) -> dict:
    """A state document shaped exactly as the scheduler writes one."""
    base = {
        "version": 1,
        "pid": 4242,
        "health": RUNNING,
        "reason": "",
        "started_utc": (NOW - timedelta(minutes=5)).isoformat(),
        "heartbeat_utc": NOW.isoformat(),
        "heartbeat_expires_utc": (NOW + timedelta(seconds=30)).isoformat(),
        "timeframes_monitored": ["M15"],
        "timeframes": {
            "M15": {
                "timeframe": "M15",
                "health": RUNNING,
                "reason": "",
                "last_bar_utc": BAR.isoformat(),
                "last_cycle_utc": NOW.isoformat(),
                "last_outcome": "VERIFIED",
                "in_flight_bar_utc": None,
                "missed_bars": 0,
                "cycles_attempted": 3,
                "cycles_recorded": 3,
            }
        },
    }
    base.update(updates)
    return base


def written(tmp_path: Path, **updates) -> Path:
    path = tmp_path / "scheduler.json"
    path.write_text(json.dumps(document(**updates)))
    return path


# ------------------------------------------------------------------ reporting


def test_no_configured_scheduler_is_reported_as_none():
    assert scheduler_status("M15", NOW, None)["state"] == NONE


def test_an_unset_environment_variable_is_reported_as_none(monkeypatch):
    monkeypatch.delenv(SCHEDULER_STATE_ENV, raising=False)
    status = scheduler_status("M15", NOW)
    assert status["state"] == NONE
    assert status["reason"] == ""
    assert status["missed_bars"] == 0


def test_a_fresh_document_is_reported_as_written(tmp_path: Path):
    status = scheduler_status("M15", NOW, written(tmp_path))
    assert status["state"] == RUNNING
    assert status["last_bar_utc"] == BAR.isoformat()
    assert status["last_outcome"] == "VERIFIED"
    assert status["cycles_recorded"] == 3
    assert status["pid"] == 4242


def test_an_expired_heartbeat_is_stopped_however_healthy_the_file_looks(tmp_path: Path):
    status = scheduler_status("M15", NOW + timedelta(hours=1), written(tmp_path))
    assert status["state"] == STOPPED
    assert status["reason"] == HEARTBEAT_STALE


def test_a_missing_heartbeat_is_stopped(tmp_path: Path):
    path = written(tmp_path)
    document_without = document()
    document_without.pop("heartbeat_expires_utc")
    path.write_text(json.dumps(document_without))
    assert scheduler_status("M15", NOW, path)["state"] == STOPPED


def test_a_degraded_scheduler_is_reported_degraded(tmp_path: Path):
    frames = document()["timeframes"]
    frames["M15"] = {**frames["M15"], "health": DEGRADED, "reason": "MISSED_BARS:2",
                     "missed_bars": 2}
    status = scheduler_status("M15", NOW, written(tmp_path, health=DEGRADED, timeframes=frames))
    assert status["state"] == DEGRADED
    assert status["reason"] == "MISSED_BARS:2"
    assert status["missed_bars"] == 2


def test_a_blocked_scheduler_is_reported_blocked(tmp_path: Path):
    frames = document()["timeframes"]
    frames["M15"] = {**frames["M15"], "health": BLOCKED, "reason": POLICY_ABSENT}
    status = scheduler_status("M15", NOW, written(tmp_path, health=BLOCKED, timeframes=frames))
    assert status["state"] == BLOCKED
    assert status["reason"] == POLICY_ABSENT


def test_an_unscheduled_timeframe_is_not_borrowed_from_another(tmp_path: Path):
    status = scheduler_status("H1", NOW, written(tmp_path))
    assert status["state"] == STOPPED
    assert status["reason"] == NOT_SCHEDULED
    assert status["last_bar_utc"] is None


@pytest.mark.parametrize("raw", ["", "[]", "{not json", '{"version": 99}',
                                 '{"version": 1}', '{"version": 1, "timeframes": []}'])
def test_a_document_this_engine_cannot_read_is_stopped(tmp_path: Path, raw: str):
    path = tmp_path / "scheduler.json"
    path.write_text(raw)
    status = scheduler_status("M15", NOW, path)
    assert status["state"] == STOPPED
    assert status["reason"] == STATE_UNREADABLE


def test_an_absent_file_is_stopped(tmp_path: Path):
    status = scheduler_status("M15", NOW, tmp_path / "nothing.json")
    assert status["state"] == STOPPED
    assert status["reason"] == STATE_UNREADABLE


def test_a_relative_path_is_never_read(tmp_path: Path):
    assert scheduler_status("M15", NOW, Path("scheduler.json"))["reason"] == STATE_UNREADABLE


def test_a_directory_is_not_a_state_document(tmp_path: Path):
    assert scheduler_status("M15", NOW, tmp_path)["reason"] == STATE_UNREADABLE


def test_a_foreign_health_word_is_not_trusted(tmp_path: Path):
    frames = document()["timeframes"]
    frames["M15"] = {**frames["M15"], "health": "ACTIVE"}
    status = scheduler_status("M15", NOW, written(tmp_path, timeframes=frames))
    assert status["state"] == STOPPED
    assert status["reason"] == STATE_UNREADABLE


def test_nonsense_counters_are_not_shown_as_numbers(tmp_path: Path):
    frames = document()["timeframes"]
    frames["M15"] = {**frames["M15"], "missed_bars": "lots", "cycles_recorded": -4}
    status = scheduler_status("M15", NOW, written(tmp_path, timeframes=frames))
    assert status["missed_bars"] == 0
    assert status["cycles_recorded"] == 0


# ------------------------------------------------- what the status view says


def test_the_status_view_carries_the_scheduler_without_a_manual_session(
    tmp_path: Path, monkeypatch
):
    journal = armed(tmp_path)
    journal.set_running(False)
    monkeypatch.setenv(SCHEDULER_STATE_ENV, str(written(tmp_path)))

    monitor = gold_api._monitor(journal, NOW)["monitor"]

    # The two are independent: a scheduler may be running while the owner's
    # manual session is stopped, and neither is evidence of the other.
    assert monitor["manual_session"] == "STOPPED"
    assert monitor["scheduler"] == RUNNING
    assert monitor["scheduler_detail"]["last_outcome"] == "VERIFIED"


def test_an_open_manual_session_never_makes_the_scheduler_running(tmp_path: Path, monkeypatch):
    journal = armed(tmp_path)  # set_running(True)
    monkeypatch.delenv(SCHEDULER_STATE_ENV, raising=False)

    monitor = gold_api._monitor(journal, NOW)["monitor"]

    assert monitor["manual_session"] == "LIVE"
    assert monitor["scheduler"] == NONE


def test_a_dead_scheduler_is_not_shown_as_monitoring(tmp_path: Path, monkeypatch):
    journal = armed(tmp_path)
    monkeypatch.setenv(SCHEDULER_STATE_ENV, str(written(tmp_path)))

    monitor = gold_api._monitor(journal, NOW + timedelta(hours=2))["monitor"]

    assert monitor["scheduler"] == STOPPED
    assert monitor["scheduler_detail"]["reason"] == HEARTBEAT_STALE


def test_each_timeframe_reports_its_own_scheduler_state(tmp_path: Path, monkeypatch):
    frames = document()["timeframes"]
    frames["H1"] = {**frames["M15"], "timeframe": "H1", "health": BLOCKED,
                    "reason": POLICY_ABSENT}
    path = written(tmp_path, timeframes=frames)
    monkeypatch.setenv(SCHEDULER_STATE_ENV, str(path))
    m15 = Journal(tmp_path / "m15.db")
    h1 = Journal(tmp_path / "h1.db", "H1")

    assert gold_api._monitor(m15, NOW)["monitor"]["scheduler"] == RUNNING
    assert gold_api._monitor(h1, NOW)["monitor"]["scheduler"] == BLOCKED


# ----------------------------------------------------- synthetic end to end


def scheduler_for(journal: Journal, tmp_path: Path, policy_path: Path, *, timeframe="M15",
                  grace_seconds=0, clock=CLOCK):
    """The real scheduler, calling the engine's real cycle in process."""
    state_path = tmp_path / "scheduler.json"

    def cycle(frame: str, bar: datetime) -> dict:
        assert frame == journal.timeframe
        return run_cycle(journal, alert_policy, clock=clock, bar_open_utc=bar)

    scheduler = Scheduler(
        State(state_path, (timeframe,)),
        (timeframe,),
        cycle=cycle,
        # The cycle above runs in this process against synthetic journal data,
        # so there is no HTTP backend to interrogate: the identity check is
        # satisfied here and exercised over HTTP in the mt5 scheduler tests.
        confirm_backend=lambda _timeframe: None,
        policies={timeframe: policy_path},
        # Grace zero so the assertion is about the boundary itself and not
        # about how long after it this fixture waited.
        limits=Limits(grace_seconds=grace_seconds, tick_seconds=1.0),
        clock=clock,
        monotonic=lambda: clock().timestamp(),
        sleep=lambda _seconds: None,
    )
    return scheduler, state_path


def policy_window(tmp_path: Path, timeframe="M15") -> Path:
    path = tmp_path / f"policy-{timeframe}.json"
    path.write_text(json.dumps({
        "approval_id": "SYNTHETIC-ONLY",
        "timeframe": timeframe,
        "valid_from_utc": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until_utc": (NOW + timedelta(hours=1)).isoformat(),
    }))
    return path


def test_the_scheduler_records_one_verified_cycle_and_the_view_shows_it(
    tmp_path: Path, monkeypatch
):
    journal = armed(tmp_path)
    checked(journal)
    scheduler, state_path = scheduler_for(journal, tmp_path, policy_window(tmp_path))

    scheduler.tick()

    # The engine's own audit row, written by the real cycle.
    assert cycles(journal) == [(BAR.isoformat(), "VERIFIED", VERIFIED_REASON, "BUY",
                                "RESERVED_DISABLED", "LIVE")]
    # The scheduler's own durable state.
    assert scheduler.state.frame("M15")["last_bar_utc"] == BAR.isoformat()
    assert scheduler.state.frame("M15")["health"] == RUNNING
    # And what the page reads, through the engine's status view.
    monkeypatch.setenv(SCHEDULER_STATE_ENV, str(state_path))
    monitor = gold_api._monitor(journal, NOW)["monitor"]
    assert monitor["scheduler"] == RUNNING
    assert monitor["scheduler_detail"]["last_bar_utc"] == BAR.isoformat()
    assert monitor["scheduler_detail"]["cycles_recorded"] == 1
    assert monitor["last_processed_bar_utc"] == BAR.isoformat()


def test_a_second_tick_in_the_same_bar_records_no_second_cycle(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    scheduler, _state = scheduler_for(journal, tmp_path, policy_window(tmp_path))

    scheduler.tick()
    scheduler.tick()

    assert len(cycles(journal)) == 1
    assert scheduler.state.frame("M15")["cycles_attempted"] == 1


def test_a_restarted_scheduler_resumes_without_recycling_the_bar(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    scheduler, state_path = scheduler_for(journal, tmp_path, policy_window(tmp_path))
    scheduler.tick()

    resumed, _state = scheduler_for(journal, tmp_path, policy_window(tmp_path))
    assert resumed.tick()["M15"]["action"] == "SKIPPED"
    assert len(cycles(journal)) == 1
    assert scheduler_report(state_path, NOW)["timeframes"]["M15"]["last_outcome"] == "VERIFIED"


def test_agent_due_one_second_after_boundary_survives_restart(tmp_path: Path):
    from mt5.vsignal_agent import _parser

    base = ["run", "--state", str(tmp_path / "state.json"), "--mt5-files", str(tmp_path)]
    assert _parser().parse_args(base).grace_seconds is None  # run() then applies +3 s for MT5
    assert _parser().parse_args([*base, "--grace-seconds", "1"]).grace_seconds == 1
    moment = [NOW + timedelta(milliseconds=500)]
    clock = lambda: moment[0]
    journal = armed(tmp_path)
    checked(journal)
    policy_path = policy_window(tmp_path)
    scheduler, _state = scheduler_for(journal, tmp_path, policy_path,
                                      grace_seconds=1, clock=clock)
    assert scheduler.tick()["M15"]["action"] == "WAITING"
    assert cycles(journal) == []
    moment[0] = NOW + timedelta(milliseconds=1100)
    assert scheduler.tick()["M15"]["action"] == "CYCLED"
    restarted, _state = scheduler_for(journal, tmp_path, policy_path,
                                      grace_seconds=1, clock=clock)
    assert restarted.tick()["M15"]["action"] == "SKIPPED"
    assert len(cycles(journal)) == 1


def test_an_unverified_cycle_degrades_the_scheduler_rather_than_reading_as_healthy(
    tmp_path: Path, monkeypatch
):
    journal = armed(tmp_path)  # no saved view, so the candle fails closed
    scheduler, state_path = scheduler_for(journal, tmp_path, policy_window(tmp_path))

    scheduler.tick()

    assert cycles(journal)[0][1] == "UNAVAILABLE"
    assert scheduler.state.frame("M15")["health"] == DEGRADED
    monkeypatch.setenv(SCHEDULER_STATE_ENV, str(state_path))
    monitor = gold_api._monitor(journal, NOW)["monitor"]
    assert monitor["scheduler"] == DEGRADED
    assert monitor["scheduler_detail"]["cycles_recorded"] == 0


def test_an_expired_policy_blocks_the_scheduler_and_writes_no_cycle(tmp_path: Path, monkeypatch):
    journal = armed(tmp_path)
    checked(journal)
    expired = tmp_path / "expired.json"
    expired.write_text(json.dumps({
        "approval_id": "G2-DIAGNOSTIC-EXPIRED",
        "timeframe": "M15",
        "valid_from_utc": (NOW - timedelta(days=3)).isoformat(),
        "valid_until_utc": (NOW - timedelta(days=2)).isoformat(),
    }))
    scheduler, state_path = scheduler_for(journal, tmp_path, expired)

    scheduler.tick()

    assert cycles(journal) == []
    monkeypatch.setenv(SCHEDULER_STATE_ENV, str(state_path))
    assert gold_api._monitor(journal, NOW)["monitor"]["scheduler"] == BLOCKED


def test_the_h1_journal_is_driven_by_its_own_scheduled_timeframe(tmp_path: Path):
    journal = Journal(tmp_path / "h1.db", "H1")
    scheduler, _state = scheduler_for(
        journal, tmp_path, policy_window(tmp_path, "H1"), timeframe="H1",
    )

    scheduler.tick()

    recorded = cycles(journal)
    assert len(recorded) == 1
    assert recorded[0][0] == completed_bar(NOW, "H1").isoformat()


def test_the_engine_reads_a_document_the_real_scheduler_wrote(tmp_path: Path):
    """The two sides of this file format are checked against each other."""
    journal = armed(tmp_path)
    checked(journal)
    scheduler, state_path = scheduler_for(journal, tmp_path, policy_window(tmp_path))
    scheduler.tick()

    engine_view = scheduler_status("M15", NOW, state_path)
    scheduler_view = scheduler_report(state_path, NOW)["timeframes"]["M15"]

    assert engine_view["state"] == scheduler_view["health"] == RUNNING
    for field in ("last_bar_utc", "last_cycle_utc", "last_outcome", "missed_bars",
                  "cycles_attempted", "cycles_recorded", "in_flight_bar_utc"):
        assert engine_view[field] == scheduler_view[field], field
    assert engine_view["pid"] == os.getpid()
