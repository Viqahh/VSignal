"""G8A: the owner-local monitoring scheduler, offline and synthetic throughout.

Nothing here reaches a terminal, a broker, a provider or a socket. Every cycle
is an in-process fake that records what it was asked for, so what these tests
check is the scheduling itself: which candle, how often, what happens after a
crash, and what the scheduler refuses to do when something it depends on is
absent, expired or impossible.

The one real socket in this file is a counting HTTP server, and it exists to
prove the `/cycle` client sends exactly one request to exactly one route.
"""

import contextlib
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import URLError

from mt5.local_gold_scheduler import (
    BACKEND_NOT_SYNTHETIC,
    BACKEND_UNAVAILABLE,
    BAR_ALREADY_HANDLED,
    BLOCKED,
    CLOCK_DRIFT,
    CLOCK_WENT_BACKWARDS,
    CRASH_LOOP_HALTED,
    CRASH_RECOVERED,
    CYCLE_FAILED,
    CYCLE_REFUSED,
    CYCLE_TIMEOUT,
    DEGRADED,
    EVENT_CRASH,
    EVENT_HALTED,
    EVENT_LOG_TRIMMED,
    EVENT_RECOVERED,
    EVENT_STARTED,
    EVENT_STATE,
    EVENT_STOPPED,
    HEARTBEAT_STALE,
    INTERRUPTED,
    LOG_KEEP_BYTES,
    MAX_HISTORY,
    MAX_LOG_BYTES,
    MAX_STATE_BYTES,
    MISSED_BARS,
    MODE_REQUIRED,
    POLICY_ABSENT,
    POLICY_EXPIRED,
    POLICY_NOT_YET_VALID,
    POLICY_TIMEFRAME,
    POLICY_UNREADABLE,
    RUNNING,
    SHUTDOWN_SIGNAL,
    STATE_UNREADABLE,
    STOPPED,
    SYNTHETIC_MARKER,
    SYNTHETIC_ROUTE,
    WAITING_FOR_BOUNDARY,
    CycleClient,
    CycleUnavailable,
    Limits,
    Scheduler,
    SchedulerError,
    SingleInstance,
    State,
    _stop_requested,
    close_session,
    completed_bar,
    halted_reason,
    history,
    main,
    open_session,
    read_policy_window,
    record,
    recover,
    report,
    sanitize_reason,
    trim_log,
    trim_logs,
)


def test_windows_stop_request_is_bound_to_the_current_holder(tmp_path):
    state = tmp_path / "scheduler.json"
    request = tmp_path / "scheduler.json.stop"
    request.write_text("1\n")
    assert not _stop_requested(state)
    request.write_text(f"{os.getpid()}\n")
    assert _stop_requested(state)
    assert not request.exists()

OWNER_TOKEN = "synthetic-owner-token-for-offline-tests-02"
# 12:00:30 UTC: the M15 candle 11:45 and the H1 candle 11:00 are both complete
# and both past their grace, which is what lets one test show two timeframes
# acting on the same tick and another show them diverging.
NOW = datetime(2026, 11, 11, 12, 0, 30, tzinfo=UTC)
VERIFIED = {"verification": "VERIFIED"}


class Clock:
    """A wall clock a test moves on purpose. It never moves by itself."""

    def __init__(self, start=NOW):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, **delta):
        self.now += timedelta(**delta)
        return self.now


class Cycles:
    """An in-process cycle. Records every ask; answers what the test told it to."""

    def __init__(self, answers=None, error=None, block=None):
        self.asked: list[tuple[str, datetime]] = []
        self._answers = dict(answers or {})
        self._error = error
        self._block = block

    def __call__(self, timeframe, bar):
        self.asked.append((timeframe, bar))
        if self._block is not None:
            self._block.wait(5)
        if self._error is not None:
            raise self._error
        return self._answers.get(timeframe, VERIFIED)

    @property
    def bars(self):
        return [bar for _frame, bar in self.asked]


def policy_file(directory: Path, timeframe="M15", *, now=NOW, hours=1, approval="SYNTHETIC-ONLY"):
    """A synthetic approved-policy window. Names no real approval, authorizes nothing."""
    path = directory / f"policy-{timeframe}-{approval}.json"
    path.write_text(json.dumps({
        "approval_id": approval,
        "timeframe": timeframe,
        "valid_from_utc": (now - timedelta(hours=hours)).isoformat(),
        "valid_until_utc": (now + timedelta(hours=hours)).isoformat(),
    }))
    return path


class SchedulerCase(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="vsignal-g8a-"))
        self.state_path = self.directory / "scheduler.json"
        self.clock = Clock()

    def build(self, timeframes=("M15",), *, cycles=None, policies=None, limits=None, clock=None,
              monotonic=None, state=None, confirm=None):
        clock = clock or self.clock
        cycles = cycles if cycles is not None else Cycles()
        if policies is None:
            policies = {frame: policy_file(self.directory, frame) for frame in timeframes}
        counter = {"value": 0.0}

        def default_monotonic():
            # Mirrors the test clock exactly, so a fixture carries no drift of
            # its own and a drift test has to introduce it deliberately.
            counter["value"] = clock().timestamp()
            return counter["value"]

        scheduler = Scheduler(
            state or State(self.state_path, timeframes),
            timeframes,
            cycle=cycles,
            # In-process fakes are the synthetic backend here: there is no
            # engine to interrogate. The HTTP path is covered by `Client`.
            # The scheduler asks per timeframe; these fixtures answer about
            # the one backend they stand for, so the timeframe is not read.
            confirm_backend=lambda _timeframe: (confirm or (lambda: None))(),
            policies=policies,
            limits=limits or Limits(),
            clock=clock,
            monotonic=monotonic or default_monotonic,
            sleep=lambda _seconds: None,
        )
        return scheduler, cycles


class CompletedBar(SchedulerCase):
    def test_bar_is_the_engines_own_rule(self):
        self.assertEqual(completed_bar(NOW, "M15"), datetime(2026, 11, 11, 11, 45, tzinfo=UTC))
        self.assertEqual(completed_bar(NOW, "H1"), datetime(2026, 11, 11, 11, 0, tzinfo=UTC))

    def test_naive_clock_is_refused(self):
        with self.assertRaises(ValueError):
            completed_bar(NOW.replace(tzinfo=None), "M15")


class Timing(SchedulerCase):
    def test_cycles_the_completed_bar_once_past_its_grace(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        self.assertEqual(cycles.bars, [datetime(2026, 11, 11, 11, 45, tzinfo=UTC)])
        self.assertEqual(scheduler.state.frame("M15")["health"], RUNNING)

    def test_nothing_runs_inside_the_grace(self):
        # 12:00:10 is past the boundary but inside the 20 second grace.
        scheduler, cycles = self.build(clock=Clock(NOW.replace(second=10)))
        outcome = scheduler.tick()
        self.assertEqual(cycles.asked, [])
        self.assertEqual(outcome["M15"]["action"], "WAITING")
        self.assertEqual(scheduler.state.frame("M15")["health"], RUNNING)

    def test_one_cycle_per_bar_however_often_it_ticks(self):
        scheduler, cycles = self.build()
        for _ in range(5):
            scheduler.tick()
            self.clock.advance(seconds=30)
        self.assertEqual(cycles.bars, [datetime(2026, 11, 11, 11, 45, tzinfo=UTC)])

    def test_each_new_bar_gets_its_own_cycle(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        self.clock.advance(minutes=15)
        scheduler.tick()
        self.assertEqual(cycles.bars, [
            datetime(2026, 11, 11, 11, 45, tzinfo=UTC),
            datetime(2026, 11, 11, 12, 0, tzinfo=UTC),
        ])


class Independence(SchedulerCase):
    def test_both_timeframes_act_on_their_own_bars(self):
        scheduler, cycles = self.build(("M15", "H1"))
        scheduler.tick()
        self.assertEqual(cycles.asked, [
            ("M15", datetime(2026, 11, 11, 11, 45, tzinfo=UTC)),
            ("H1", datetime(2026, 11, 11, 11, 0, tzinfo=UTC)),
        ])

    def test_m15_advances_while_h1_waits_for_its_own_boundary(self):
        scheduler, cycles = self.build(("M15", "H1"))
        scheduler.tick()
        for _ in range(3):
            self.clock.advance(minutes=15)
            scheduler.tick()
        self.assertEqual([frame for frame, _bar in cycles.asked].count("H1"), 1)
        self.assertEqual([frame for frame, _bar in cycles.asked].count("M15"), 4)
        self.clock.advance(minutes=15)  # 13:00:30 — the H1 boundary has passed
        scheduler.tick()
        self.assertEqual(cycles.asked[-1], ("H1", datetime(2026, 11, 11, 12, 0, tzinfo=UTC)))

    def test_a_blocked_timeframe_does_not_stop_the_other(self):
        scheduler, cycles = self.build(
            ("M15", "H1"),
            policies={"M15": policy_file(self.directory, "M15"), "H1": None},
        )
        outcome = scheduler.tick()
        self.assertEqual(outcome["H1"]["reason"], POLICY_ABSENT)
        self.assertEqual(scheduler.state.frame("H1")["health"], BLOCKED)
        self.assertEqual(scheduler.state.frame("M15")["health"], RUNNING)
        self.assertEqual([frame for frame, _bar in cycles.asked], ["M15"])
        # The process is only as healthy as its worst timeframe.
        self.assertEqual(scheduler.state.document["health"], BLOCKED)

    def test_an_h1_policy_never_drives_m15(self):
        scheduler, cycles = self.build(
            ("M15",), policies={"M15": policy_file(self.directory, "H1")},
        )
        outcome = scheduler.tick()
        self.assertEqual(outcome["M15"]["reason"], POLICY_TIMEFRAME)
        self.assertEqual(cycles.asked, [])

    def test_a_timeframe_cannot_be_scheduled_twice(self):
        with self.assertRaises(SchedulerError):
            self.build(("M15", "M15"))

    def test_an_unmonitored_timeframe_is_refused(self):
        with self.assertRaises(SchedulerError):
            self.build(("M5",), policies={"M5": None})


class Policies(SchedulerCase):
    def test_absent_policy_blocks_and_cycles_nothing(self):
        scheduler, cycles = self.build(policies={"M15": None})
        self.assertEqual(scheduler.tick()["M15"]["reason"], POLICY_ABSENT)
        self.assertEqual(cycles.asked, [])

    def test_missing_file_blocks(self):
        scheduler, cycles = self.build(policies={"M15": self.directory / "absent.json"})
        self.assertEqual(scheduler.tick()["M15"]["reason"], POLICY_ABSENT)
        self.assertEqual(cycles.asked, [])

    def test_expired_policy_blocks_and_is_never_reused(self):
        # An expired diagnostic approval is no approval: nothing renews it here.
        expired = policy_file(self.directory, "M15", now=NOW - timedelta(days=2))
        scheduler, cycles = self.build(policies={"M15": expired})
        self.assertEqual(scheduler.tick()["M15"]["reason"], POLICY_EXPIRED)
        self.assertEqual(cycles.asked, [])
        self.assertEqual(scheduler.state.frame("M15")["health"], BLOCKED)

    def test_not_yet_valid_policy_blocks(self):
        future = policy_file(self.directory, "M15", now=NOW + timedelta(days=2))
        scheduler, cycles = self.build(policies={"M15": future})
        self.assertEqual(scheduler.tick()["M15"]["reason"], POLICY_NOT_YET_VALID)
        self.assertEqual(cycles.asked, [])

    def test_malformed_policy_blocks_rather_than_defaulting(self):
        for raw in ("", "[]", "{}", '{"approval_id": "x"}', "{not json"):
            path = self.directory / "bad.json"
            path.write_text(raw)
            state = State(self.directory / f"s{len(raw)}.json", ("M15",))
            scheduler, cycles = self.build(policies={"M15": path}, state=state)
            self.assertEqual(scheduler.tick()["M15"]["reason"], POLICY_UNREADABLE, raw)
            self.assertEqual(cycles.asked, [])

    def test_inverted_window_is_refused(self):
        path = self.directory / "inverted.json"
        path.write_text(json.dumps({
            "approval_id": "SYNTHETIC-ONLY", "timeframe": "M15",
            "valid_from_utc": NOW.isoformat(),
            "valid_until_utc": (NOW - timedelta(hours=1)).isoformat(),
        }))
        with self.assertRaises(CycleUnavailable) as refusal:
            read_policy_window(path, "M15")
        self.assertEqual(refusal.exception.reason, POLICY_UNREADABLE)

    def test_a_directory_is_not_a_policy(self):
        with self.assertRaises(CycleUnavailable) as refusal:
            read_policy_window(self.directory, "M15")
        self.assertIn(refusal.exception.reason, (POLICY_UNREADABLE, POLICY_ABSENT))

    def test_policy_expiring_mid_run_stops_the_cycles(self):
        path = policy_file(self.directory, "M15", hours=1)
        scheduler, cycles = self.build(policies={"M15": path})
        scheduler.tick()
        self.assertEqual(len(cycles.asked), 1)
        self.clock.advance(hours=2)
        self.assertEqual(scheduler.tick()["M15"]["reason"], POLICY_EXPIRED)
        self.assertEqual(len(cycles.asked), 1)


class Clocks(SchedulerCase):
    def test_a_clock_that_moved_backwards_blocks_the_tick(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        self.clock.advance(minutes=-30)
        outcome = scheduler.tick()
        self.assertEqual(outcome["M15"]["action"], BLOCKED)
        self.assertEqual(len(cycles.asked), 1)
        self.assertEqual(scheduler.state.frame("M15")["health"], BLOCKED)

    def test_wall_clock_jumping_away_from_the_monotonic_source_blocks(self):
        frozen = {"value": 0.0}
        scheduler, cycles = self.build(monotonic=lambda: frozen["value"])
        scheduler.tick()
        self.clock.advance(minutes=30)  # the monotonic source did not move
        outcome = scheduler.tick()
        self.assertEqual(outcome["M15"]["action"], BLOCKED)
        self.assertEqual(len(cycles.asked), 1)

    def test_a_blocked_clock_recovers_without_back_filling(self):
        frozen = {"value": 0.0}
        scheduler, cycles = self.build(monotonic=lambda: frozen["value"])
        scheduler.tick()
        self.clock.advance(minutes=45)
        scheduler.tick()  # BLOCKED: the reading cannot name a candle
        self.clock.advance(seconds=5)
        frozen["value"] += 5  # the two sources agree again
        scheduler.tick()
        # Only the bar that is current now, and the skipped ones are counted.
        self.assertEqual(cycles.bars[-1], datetime(2026, 11, 11, 12, 30, tzinfo=UTC))
        self.assertEqual(scheduler.state.frame("M15")["missed_bars"], 2)


class MissedBars(SchedulerCase):
    def test_missed_candles_are_counted_and_never_back_filled(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        self.clock.advance(minutes=45)
        scheduler.tick()
        self.assertEqual(cycles.bars, [
            datetime(2026, 11, 11, 11, 45, tzinfo=UTC),
            datetime(2026, 11, 11, 12, 30, tzinfo=UTC),
        ])
        frame = scheduler.state.frame("M15")
        self.assertEqual(frame["missed_bars"], 2)
        self.assertEqual(frame["health"], DEGRADED)
        self.assertTrue(frame["reason"].startswith(MISSED_BARS))

    def test_a_long_outage_never_replays_a_stale_decision(self):
        # A window wide enough that expiry is not what stops the cycles here.
        scheduler, cycles = self.build(
            policies={"M15": policy_file(self.directory, "M15", hours=72)},
        )
        scheduler.tick()
        self.clock.advance(days=2)
        scheduler.tick()
        self.assertEqual(len(cycles.bars), 2)
        self.assertEqual(cycles.bars[-1], completed_bar(self.clock.now, "M15"))
        self.assertEqual(scheduler.state.frame("M15")["missed_bars"], 191)


class Restart(SchedulerCase):
    def test_state_survives_a_restart_and_the_bar_is_not_cycled_twice(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        again, more = self.build(state=State(self.state_path, ("M15",)))
        outcome = again.tick()
        self.assertEqual(outcome["M15"]["action"], "SKIPPED")
        self.assertEqual(more.asked, [])
        self.assertEqual(len(cycles.asked), 1)

    def test_an_interrupted_claim_is_reported_and_never_retried(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        # A crash between the claim and the verdict leaves the claim on disk.
        state = State(self.state_path, ("M15",))
        bar = datetime(2026, 11, 11, 12, 0, tzinfo=UTC)
        state.frame("M15")["in_flight_bar_utc"] = bar.isoformat()
        state.frame("M15")["last_bar_utc"] = None
        state.save()
        # 12:30:30, so the completed candle is 12:15 and the claimed 12:00 is past.
        self.clock.advance(minutes=30)
        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()
        frame = again.state.frame("M15")
        self.assertEqual(frame["health"], DEGRADED)
        self.assertEqual(frame["reason"], INTERRUPTED)
        self.assertIsNone(frame["in_flight_bar_utc"])
        self.assertNotIn(bar, more.bars)  # the interrupted candle is never retried
        self.assertEqual(more.bars, [datetime(2026, 11, 11, 12, 15, tzinfo=UTC)])
        self.assertEqual(again.state.frame("M15")["missed_bars"], 0)

    def test_an_interruption_is_reported_even_when_no_bar_is_due(self):
        scheduler, _cycles = self.build()
        scheduler.tick()
        state = State(self.state_path, ("M15",))
        state.frame("M15")["in_flight_bar_utc"] = "2026-11-11T11:45:00+00:00"
        state.save()
        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()
        self.assertEqual(again.state.frame("M15")["reason"], INTERRUPTED)
        self.assertEqual(more.asked, [])

    def test_a_claim_is_on_disk_before_the_attempt_it_claims(self):
        seen = {}

        def record(timeframe, bar):
            seen["claim"] = State(self.state_path).frame(timeframe)["in_flight_bar_utc"]
            return VERIFIED

        scheduler, _cycles = self.build(cycles=record)
        scheduler.tick()
        self.assertEqual(seen["claim"], "2026-11-11T11:45:00+00:00")
        self.assertIsNone(scheduler.state.frame("M15")["in_flight_bar_utc"])


class HealthAfterRestart(SchedulerCase):
    """PM finding 1: a restart is liveness, never a verification verdict.

    A process that came back is running; the candle it last cycled is still
    whatever it was. Reporting `RUNNING` because the previous bar happens to be
    handled would hide a failed cycle behind a restart, so the last outcome
    governs health until a newer cycle replaces it.
    """

    FAILED = ("UNAVAILABLE", "STALE", "MISMATCH", "MISSED")

    def failed_then_restarted(self, verification):
        cycles = Cycles(answers={"M15": {"verification": verification}})
        scheduler, _ = self.build(cycles=cycles)
        scheduler.run(ticks=1)  # cycles the bar, then stops gracefully
        self.assertEqual(State(self.state_path).frame("M15")["last_outcome"], verification)
        return self.build(state=State(self.state_path, ("M15",)))

    def test_a_failed_verdict_is_not_healed_by_a_stop_and_a_restart(self):
        for verification in self.FAILED:
            self.setUp()
            again, more = self.failed_then_restarted(verification)

            outcome = again.tick()  # same bar: nothing new is due

            self.assertEqual(outcome["M15"]["action"], "SKIPPED", verification)
            self.assertEqual(more.asked, [], verification)  # durable dedup intact
            frame = again.state.frame("M15")
            self.assertEqual(frame["health"], DEGRADED, verification)
            self.assertEqual(frame["reason"], verification)
            self.assertEqual(again.state.document["health"], DEGRADED, verification)

    def test_a_timed_out_cycle_is_not_healed_by_a_restart(self):
        gate = threading.Event()
        scheduler, _ = self.build(cycles=Cycles(block=gate),
                                  limits=Limits(cycle_timeout_seconds=1))
        try:
            scheduler.run(ticks=1)
        finally:
            gate.set()
        self.assertEqual(State(self.state_path).frame("M15")["last_outcome"], CYCLE_TIMEOUT)

        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()

        self.assertEqual(again.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(again.state.frame("M15")["reason"], CYCLE_TIMEOUT)
        self.assertEqual(more.asked, [])

    def test_an_unavailable_backend_is_not_healed_by_a_restart(self):
        cycles = Cycles(error=CycleUnavailable(BACKEND_UNAVAILABLE, "URLError"))
        scheduler, _ = self.build(cycles=cycles)
        scheduler.run(ticks=1)

        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()

        self.assertEqual(again.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(again.state.frame("M15")["reason"], BACKEND_UNAVAILABLE)
        self.assertEqual(more.asked, [])

    def test_an_interrupted_claim_is_not_healed_by_a_later_restart(self):
        scheduler, _ = self.build()
        scheduler.run(ticks=1)
        state = State(self.state_path, ("M15",))
        state.frame("M15")["in_flight_bar_utc"] = "2026-11-11T11:45:00+00:00"
        state.save()

        first, _more = self.build(state=State(self.state_path, ("M15",)))
        first.tick()  # discovers and settles the interruption
        self.assertEqual(first.state.frame("M15")["reason"], INTERRUPTED)
        second, more = self.build(state=State(self.state_path, ("M15",)))
        second.tick()  # a further restart, still nothing new due

        self.assertEqual(second.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(second.state.frame("M15")["reason"], INTERRUPTED)
        self.assertEqual(more.asked, [])

    def test_a_verified_verdict_does_read_as_running_after_a_restart(self):
        scheduler, _ = self.build()
        scheduler.run(ticks=1)
        self.assertEqual(State(self.state_path).frame("M15")["last_outcome"], "VERIFIED")

        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()

        # The control: liveness may report RUNNING when the last verdict was
        # good, so the rule above is not simply latching DEGRADED forever.
        self.assertEqual(again.state.frame("M15")["health"], RUNNING)
        self.assertEqual(again.state.frame("M15")["reason"], BAR_ALREADY_HANDLED)
        self.assertEqual(more.asked, [])

    def test_a_new_good_cycle_clears_a_failure_carried_across_a_restart(self):
        again, more = self.failed_then_restarted("UNAVAILABLE")
        again.tick()
        self.assertEqual(again.state.frame("M15")["health"], DEGRADED)

        self.clock.advance(minutes=15)
        again.tick()  # a new bar, and this one verifies

        self.assertEqual(more.bars, [datetime(2026, 11, 11, 12, 0, tzinfo=UTC)])
        self.assertEqual(again.state.frame("M15")["health"], RUNNING)

    def test_the_failure_is_per_timeframe_after_a_restart(self):
        cycles = Cycles(answers={"M15": {"verification": "UNAVAILABLE"}})
        scheduler, _ = self.build(("M15", "H1"), cycles=cycles)
        scheduler.run(ticks=1)

        again, _more = self.build(("M15", "H1"), state=State(self.state_path, ("M15", "H1")))
        again.tick()

        self.assertEqual(again.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(again.state.frame("H1")["health"], RUNNING)
        self.assertEqual(again.state.frame("H1")["last_outcome"], "VERIFIED")


class Failures(SchedulerCase):
    def test_an_unavailable_backend_degrades_and_does_not_retry_the_bar(self):
        cycles = Cycles(error=CycleUnavailable(BACKEND_UNAVAILABLE, "URLError"))
        scheduler, _ = self.build(cycles=cycles)
        scheduler.tick()
        frame = scheduler.state.frame("M15")
        self.assertEqual(frame["health"], DEGRADED)
        self.assertEqual(frame["last_outcome"], BACKEND_UNAVAILABLE)
        scheduler.tick()
        self.assertEqual(len(cycles.asked), 1)

    def test_an_unexpected_error_is_a_degraded_cycle_not_a_crash(self):
        cycles = Cycles(error=RuntimeError("boom"))
        scheduler, _ = self.build(cycles=cycles)
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)

    def test_a_cycle_that_never_answers_is_bounded(self):
        gate = threading.Event()
        cycles = Cycles(block=gate)
        scheduler, _ = self.build(cycles=cycles, limits=Limits(cycle_timeout_seconds=1))
        try:
            scheduler.tick()
            frame = scheduler.state.frame("M15")
            self.assertEqual(frame["last_outcome"], CYCLE_TIMEOUT)
            self.assertEqual(frame["health"], DEGRADED)
            self.assertIsNone(frame["in_flight_bar_utc"])
        finally:
            gate.set()

    def test_a_verdict_that_is_not_verified_never_reads_as_running(self):
        for verification in ("STALE", "UNAVAILABLE", "MISMATCH", "MISSED"):
            cycles = Cycles(answers={"M15": {"verification": verification}})
            scheduler, _ = self.build(
                cycles=cycles, state=State(self.directory / f"{verification}.json", ("M15",)),
            )
            scheduler.tick()
            frame = scheduler.state.frame("M15")
            self.assertEqual(frame["health"], DEGRADED, verification)
            self.assertEqual(frame["reason"], verification)
            self.assertEqual(frame["cycles_recorded"], 0)

    def test_a_cycle_without_a_verdict_is_a_failure(self):
        scheduler, _ = self.build(cycles=lambda _frame, _bar: None)
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)


class Lifecycle(SchedulerCase):
    def test_run_stops_gracefully_and_writes_why(self):
        scheduler, cycles = self.build()

        def stop_after_one(timeframe, bar):
            scheduler.stopping = "SHUTDOWN_SIGNAL:SIGTERM"
            return VERIFIED

        scheduler._cycle = stop_after_one
        outcome = scheduler.run()
        self.assertEqual(outcome["result"], STOPPED)
        document = State(self.state_path).document
        self.assertEqual(document["health"], STOPPED)
        self.assertEqual(document["reason"], "SHUTDOWN_SIGNAL:SIGTERM")

    def test_a_bounded_run_ticks_exactly_that_often(self):
        scheduler, cycles = self.build()
        scheduler.run(ticks=3)
        self.assertEqual(scheduler.state.frame("M15")["cycles_attempted"], 1)
        self.assertEqual(State(self.state_path).document["health"], STOPPED)

    def test_a_blocked_timeframe_stays_blocked_after_a_stop(self):
        scheduler, _cycles = self.build(policies={"M15": None})
        scheduler.run(ticks=1)
        self.assertEqual(State(self.state_path).frame("M15")["health"], BLOCKED)

    def test_only_one_scheduler_may_hold_the_state(self):
        with SingleInstance(self.state_path):
            self.assertTrue(SingleInstance.held(self.state_path))
            with self.assertRaises(SchedulerError):
                with SingleInstance(self.state_path):
                    pass
        self.assertFalse(SingleInstance.held(self.state_path))

    def test_signals_ask_for_a_graceful_stop(self):
        scheduler, _cycles = self.build()
        previous = signal.getsignal(signal.SIGTERM)
        try:
            scheduler.install_signals()
            os.kill(os.getpid(), signal.SIGTERM)
            self.assertTrue(scheduler.stopping.endswith("SIGTERM"))
        finally:
            signal.signal(signal.SIGTERM, previous)


class Durability(SchedulerCase):
    def test_state_is_a_private_readable_document_after_every_save(self):
        scheduler, _cycles = self.build(("M15", "H1"))
        scheduler.tick()
        self.assertEqual(oct(self.state_path.stat().st_mode & 0o777), "0o600")
        document = json.loads(self.state_path.read_text())
        self.assertEqual(document["version"], 1)
        self.assertEqual(sorted(document["timeframes"]), ["H1", "M15"])
        self.assertEqual(document["pid"], os.getpid())
        self.assertFalse(list(self.directory.glob(".*tmp")))

    def test_a_relative_state_path_is_refused(self):
        with self.assertRaises(SchedulerError):
            State(Path("scheduler.json"))

    def test_a_foreign_state_document_is_refused_rather_than_overwritten(self):
        for raw in ('{"version": 99}', "[]", "{not json", '{"version": 1}'):
            self.state_path.write_text(raw)
            with self.assertRaises(SchedulerError):
                State(self.state_path, ("M15",))


class Reporting(SchedulerCase):
    def test_a_fresh_heartbeat_reports_what_the_scheduler_wrote(self):
        scheduler, _cycles = self.build(("M15", "H1"))
        scheduler.tick()
        view = report(self.state_path, self.clock.now)
        self.assertEqual(view["state"], RUNNING)
        self.assertEqual(view["timeframes"]["M15"]["last_outcome"], "VERIFIED")
        self.assertEqual(view["timeframes"]["H1"]["last_bar_utc"], "2026-11-11T11:00:00+00:00")

    def test_an_expired_heartbeat_reports_stopped_whatever_the_file_claims(self):
        scheduler, _cycles = self.build()
        scheduler.tick()
        view = report(self.state_path, self.clock.now + timedelta(hours=1))
        self.assertEqual(view["state"], STOPPED)
        self.assertEqual(view["reason"], HEARTBEAT_STALE)
        self.assertEqual(view["timeframes"]["M15"]["health"], STOPPED)

    def test_a_scheduler_that_stopped_on_purpose_keeps_its_own_reason(self):
        scheduler, _cycles = self.build()
        scheduler.stopping = "SHUTDOWN_SIGNAL:SIGTERM"
        scheduler.run()

        view = report(self.state_path, self.clock.now, lock_held=False)

        self.assertEqual(view["state"], STOPPED)
        self.assertEqual(view["reason"], "SHUTDOWN_SIGNAL:SIGTERM")
        self.assertEqual(view["timeframes"]["M15"]["reason"], "SHUTDOWN_SIGNAL:SIGTERM")

    def test_a_free_lock_reports_stopped_even_with_a_fresh_heartbeat(self):
        scheduler, _cycles = self.build()
        scheduler.tick()
        view = report(self.state_path, self.clock.now, lock_held=False)
        self.assertEqual(view["state"], STOPPED)

    def test_an_unreadable_state_file_reports_stopped(self):
        self.state_path.write_text("{not json")
        view = report(self.state_path, NOW)
        self.assertEqual(view, {"state": STOPPED, "reason": STATE_UNREADABLE, "timeframes": {}})

    def test_an_absent_state_file_reports_stopped(self):
        self.assertEqual(report(self.directory / "none.json", NOW)["state"], STOPPED)

    def test_a_blocked_scheduler_reports_blocked_with_its_reason(self):
        scheduler, _cycles = self.build(policies={"M15": None})
        scheduler.tick()
        view = report(self.state_path, self.clock.now)
        self.assertEqual(view["state"], BLOCKED)
        self.assertIn(POLICY_ABSENT, view["timeframes"]["M15"]["reason"])


class Counter(BaseHTTPRequestHandler):
    """Counts what reached it and answers like the owner-local engine.

    `identity` and `identity_status` stand in for the synthetic-demo marker the
    demo fixture serves and a normal owner-local engine does not, so a test can
    be a real loopback engine of either kind.
    """

    requests: list[tuple[str, str, bytes]] = []
    gets: list[tuple[str, str]] = []
    answer: dict = {}
    status: int = 200
    identity: dict = {"environment": SYNTHETIC_MARKER}
    identity_status: int = 200

    def _reply(self, status: int, body: dict) -> None:
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):  # noqa: N802
        Counter.gets.append((self.path, self.headers.get("authorization", "")))
        self._reply(Counter.identity_status, Counter.identity)

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("content-length") or 0)
        body = self.rfile.read(length)
        Counter.requests.append((self.path, self.headers.get("authorization", ""), body))
        self._reply(Counter.status, Counter.answer)

    def log_message(self, *_args):  # noqa: D102
        return


class Client(unittest.TestCase):
    """The one outward call. It is `/cycle` and nothing else."""

    def setUp(self):
        Counter.requests = []
        Counter.gets = []
        Counter.answer = {}
        Counter.status = 200
        Counter.identity = {"environment": SYNTHETIC_MARKER}
        Counter.identity_status = 200
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Counter)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/api/local/gold"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_one_request_naming_the_candle(self):
        bar = datetime(2026, 11, 11, 11, 45, tzinfo=UTC)
        Counter.answer = {"bar_open_utc": bar.isoformat(), "verification": "VERIFIED"}
        client = CycleClient(self.base, owner_token=OWNER_TOKEN)
        self.assertEqual(client("M15", bar)["verification"], "VERIFIED")
        self.assertEqual(len(Counter.requests), 1)
        path, authorization, body = Counter.requests[0]
        self.assertEqual(path, "/api/local/gold/cycle")
        self.assertEqual(authorization, f"Bearer {OWNER_TOKEN}")
        self.assertEqual(json.loads(body), {"bar_open_utc": bar.isoformat()})

    def test_h1_goes_to_the_h1_journal(self):
        bar = datetime(2026, 11, 11, 11, 0, tzinfo=UTC)
        Counter.answer = {"bar_open_utc": bar.isoformat()}
        CycleClient(self.base, owner_token=OWNER_TOKEN)("H1", bar)
        self.assertEqual(Counter.requests[0][0], "/api/local/gold/cycle?timeframe=H1")

    def test_a_verdict_about_another_candle_is_refused(self):
        bar = datetime(2026, 11, 11, 11, 45, tzinfo=UTC)
        Counter.answer = {"bar_open_utc": (bar - timedelta(minutes=15)).isoformat()}
        with self.assertRaises(CycleUnavailable) as refusal:
            CycleClient(self.base, owner_token=OWNER_TOKEN)("M15", bar)
        self.assertEqual(refusal.exception.reason, CYCLE_REFUSED)

    def test_a_refused_candle_is_not_an_outage(self):
        Counter.status = 409
        with self.assertRaises(CycleUnavailable) as refusal:
            CycleClient(self.base, owner_token=OWNER_TOKEN)("M15", NOW.replace(minute=45, second=0))
        self.assertEqual(refusal.exception.reason, CYCLE_REFUSED)

    def test_an_engine_error_is_an_unavailable_backend(self):
        Counter.status = 500
        with self.assertRaises(CycleUnavailable) as refusal:
            CycleClient(self.base, owner_token=OWNER_TOKEN)("M15", NOW.replace(minute=45, second=0))
        self.assertEqual(refusal.exception.reason, BACKEND_UNAVAILABLE)

    def test_a_transport_that_cannot_connect_is_an_unavailable_backend(self):
        def refuse(*_args, **_kwargs):
            raise URLError("connection refused")

        with self.assertRaises(CycleUnavailable) as refusal:
            CycleClient(self.base, owner_token=OWNER_TOKEN, opener=refuse)(
                "M15", NOW.replace(minute=45, second=0)
            )
        self.assertEqual(refusal.exception.reason, BACKEND_UNAVAILABLE)
        self.assertEqual(Counter.requests, [])

    def test_only_a_loopback_owner_route_is_accepted(self):
        for url in (
            "https://127.0.0.1/api/local/gold",
            "http://example.com/api/local/gold",
            "http://127.0.0.1:80@evil.example/api/local/gold",
            "http://127.0.0.1:8000/api/local/gold/cycle",
            "http://127.0.0.1:8000/api/local/gold?timeframe=H1",
            "http://user:pass@127.0.0.1:8000/api/local/gold",
            "http://127.0.0.1:99999/api/local/gold",
        ):
            with self.assertRaises(SchedulerError, msg=url):
                CycleClient(url, owner_token=OWNER_TOKEN)

    def test_a_short_token_is_refused(self):
        with self.assertRaises(SchedulerError):
            CycleClient(self.base, owner_token="short")


class SyntheticEnforcement(SchedulerCase):
    """PM finding 2: the flag is intent; the backend itself must prove it.

    A real loopback server stands in for the engine, because the point of this
    finding is that only the server can settle the question. The marker route
    exists on the synthetic demo fixture and nowhere in the engine's own
    router, so a normal owner-local engine answers 404 and is refused before
    any cycle request is built.
    """

    def setUp(self):
        super().setUp()
        Counter.requests = []
        Counter.gets = []
        Counter.answer = {"bar_open_utc": "2026-11-11T11:45:00+00:00",
                          "verification": "VERIFIED"}
        Counter.status = 200
        Counter.identity = {"environment": SYNTHETIC_MARKER}
        Counter.identity_status = 200
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Counter)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}/api/local/gold"
        self.client = CycleClient(self.base, owner_token=OWNER_TOKEN, timeout=5)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def scheduler(self):
        scheduler, _cycles = self.build(cycles=self.client,
                                        confirm=self.client.confirm_synthetic)
        return scheduler

    def test_a_synthetic_demo_backend_is_confirmed_and_cycled(self):
        scheduler = self.scheduler()

        outcome = scheduler.tick()

        self.assertEqual([path for path, _auth in Counter.gets], [SYNTHETIC_ROUTE])
        self.assertEqual(Counter.gets[0][1], f"Bearer {OWNER_TOKEN}")
        self.assertEqual([path for path, _a, _b in Counter.requests],
                         ["/api/local/gold/cycle"])
        self.assertEqual(outcome["M15"]["verification"], "VERIFIED")
        self.assertEqual(scheduler.state.frame("M15")["health"], RUNNING)

    def test_an_engine_without_the_marker_route_is_refused_before_any_cycle(self):
        # What a normal owner-local engine answers: the route is not in its
        # router at all.
        Counter.identity_status = 404
        Counter.identity = {"detail": "Not Found"}
        scheduler = self.scheduler()

        outcome = scheduler.tick()

        self.assertEqual(outcome["M15"]["reason"], BACKEND_NOT_SYNTHETIC)
        self.assertEqual(scheduler.state.frame("M15")["health"], BLOCKED)
        # The refusal happens before a cycle request exists, so nothing was
        # claimed, sent or recorded.
        self.assertEqual(Counter.requests, [])
        self.assertEqual(scheduler.state.frame("M15")["cycles_attempted"], 0)
        self.assertIsNone(scheduler.state.frame("M15")["last_bar_utc"])
        self.assertIsNone(scheduler.state.frame("M15")["in_flight_bar_utc"])

    def test_a_wrong_or_missing_marker_is_refused(self):
        for identity in ({"environment": "PRODUCTION"}, {"environment": ""}, {},
                         {"environment": SYNTHETIC_MARKER.lower()}, [], "SYNTHETIC_DEMO"):
            Counter.requests = []
            Counter.identity = identity
            self.state_path = self.directory / f"state-{len(Counter.gets)}.json"
            scheduler = self.scheduler()

            outcome = scheduler.tick()

            self.assertEqual(outcome["M15"]["reason"], BACKEND_NOT_SYNTHETIC, identity)
            self.assertEqual(Counter.requests, [], identity)

    def test_an_unreachable_engine_is_refused_before_any_cycle(self):
        # An injected transport failure rather than a closed port: connecting
        # to a port that was just closed can block for the whole TCP timeout,
        # and the behaviour under test is the refusal, not the socket.
        def unreachable(*_args, **_kwargs):
            raise URLError("connection refused")

        unreachable_client = CycleClient(
            self.base, owner_token=OWNER_TOKEN, opener=unreachable, timeout=5
        )
        scheduler, _cycles = self.build(
            cycles=unreachable_client, confirm=unreachable_client.confirm_synthetic
        )

        outcome = scheduler.tick()

        # G8B1: still refused before any cycle, but a target that never
        # answered has proven nothing about what it is, so the reason is the
        # transport being down and not a verdict on the backend's identity.
        self.assertEqual(outcome["M15"]["reason"], BACKEND_UNAVAILABLE)
        self.assertEqual(Counter.requests, [])

    def test_an_answered_identity_status_is_classified_by_who_it_describes(self):
        """A failing service is not a wrong identity, over a real socket.

        The two halves of the identity gate, locked together so neither can
        drift into the other. A `5xx` is the target saying *it* is broken: it
        has settled nothing about whether it is the demo fixture, so monitoring
        is degraded and may recover. Every other answered status is the target
        answering about *itself* — a 404 is an engine with no such route at all
        — which proves it is not the fixture and blocks it.
        """
        cases = {
            500: (BACKEND_UNAVAILABLE, DEGRADED),
            502: (BACKEND_UNAVAILABLE, DEGRADED),
            503: (BACKEND_UNAVAILABLE, DEGRADED),
            504: (BACKEND_UNAVAILABLE, DEGRADED),
            404: (BACKEND_NOT_SYNTHETIC, BLOCKED),
            401: (BACKEND_NOT_SYNTHETIC, BLOCKED),
            403: (BACKEND_NOT_SYNTHETIC, BLOCKED),
        }
        for status, (reason, health) in cases.items():
            with self.subTest(status=status):
                Counter.requests = []
                Counter.identity_status = status
                Counter.identity = {"detail": "injected"}
                self.state_path = self.directory / f"identity-{status}.json"

                scheduler = self.scheduler()
                outcome = scheduler.tick()

                frame = scheduler.state.frame("M15")
                self.assertEqual(outcome["M15"]["reason"], reason)
                self.assertEqual(frame["health"], health)
                self.assertTrue(frame["reason"].startswith(reason))
                self.assertIn(f"identity status {status}", frame["reason"])
                # Fail-closed either way: the refusal happens before a cycle
                # request exists, so nothing is sent, claimed or counted.
                self.assertEqual(Counter.requests, [])
                self.assertEqual(frame["cycles_attempted"], 0)
                self.assertIsNone(frame["last_bar_utc"])
                self.assertIsNone(frame["in_flight_bar_utc"])

    def test_a_service_failure_never_retries_and_recovers_on_the_next_bar(self):
        """503 for one candle, then the service returns: no retry, no replay."""
        Counter.identity_status = 503
        Counter.identity = {"detail": "service unavailable"}
        scheduler = self.scheduler()

        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(Counter.requests, [])
        probes = len(Counter.gets)

        # Still down, still degraded, and at most the one identity probe per
        # tick: no background retry loop and no extra provider request.
        scheduler.tick()
        self.assertEqual(len(Counter.gets), probes + 1)
        self.assertEqual(Counter.requests, [])

        Counter.identity_status = 200
        Counter.identity = {"environment": SYNTHETIC_MARKER}
        Counter.answer = {"bar_open_utc": "2026-11-11T12:00:00+00:00",
                          "verification": "VERIFIED"}
        self.clock.advance(minutes=15)
        scheduler.tick()

        frame = scheduler.state.frame("M15")
        # Only the candle that is current now; the one lost to the outage is
        # never back-filled.
        self.assertEqual([path for path, _a, _b in Counter.requests],
                         ["/api/local/gold/cycle"])
        self.assertEqual(frame["last_bar_utc"], "2026-11-11T12:00:00+00:00")
        self.assertEqual(frame["health"], RUNNING)
        self.assertEqual(frame["cycles_recorded"], 1)

    def test_a_failing_service_is_still_never_cycled(self):
        """The security boundary is unchanged: a 5xx is degraded, not trusted.

        Degrading rather than blocking must not become a way past the identity
        check. The target never said it was the demo fixture, so it is never
        cycled, however many bars go by.
        """
        Counter.identity_status = 503
        Counter.identity = {"environment": SYNTHETIC_MARKER}  # unread on a 5xx
        scheduler = self.scheduler()

        for _ in range(3):
            scheduler.tick()
            self.clock.advance(minutes=15)

        self.assertEqual(Counter.requests, [])
        self.assertEqual(scheduler.state.frame("M15")["cycles_attempted"], 0)
        self.assertEqual(scheduler.state.frame("M15")["cycles_recorded"], 0)

    def test_the_backend_is_re_confirmed_for_every_cycle_it_is_asked_for(self):
        scheduler = self.scheduler()
        scheduler.tick()
        self.assertEqual(len(Counter.gets), 1)

        # A different process could own the port by the next bar, so the
        # question is asked again rather than cached for the run.
        self.clock.advance(minutes=15)
        Counter.answer = {"bar_open_utc": "2026-11-11T12:00:00+00:00",
                          "verification": "VERIFIED"}
        scheduler.tick()

        self.assertEqual(len(Counter.gets), 2)
        self.assertEqual(len(Counter.requests), 2)

    def test_a_backend_that_stops_being_synthetic_stops_being_cycled(self):
        scheduler = self.scheduler()
        scheduler.tick()
        self.assertEqual(len(Counter.requests), 1)

        Counter.identity_status = 404
        self.clock.advance(minutes=15)
        outcome = scheduler.tick()

        self.assertEqual(outcome["M15"]["reason"], BACKEND_NOT_SYNTHETIC)
        self.assertEqual(len(Counter.requests), 1)  # no second cycle request


class SleepWake(SchedulerCase):
    """G8B1: a host that slept, and a clock that cannot be taken on trust.

    macOS sleep is simulated in both directions, because which one a host shows
    is a platform detail this scheduler must not depend on. A monotonic source
    that *stopped* while the host slept leaves the wall clock racing ahead of
    it, so the first tick after waking is refused as drift; one that *kept
    counting* agrees with the wall clock, so that tick proceeds and the gap
    shows up as missed candles. Both must be safe, and neither may replay a
    decision or invent a candle.

    No test here sleeps a Mac or waits for a boundary: the clock is a value a
    test moves on purpose.
    """

    def sleeping(self, timeframes=("M15",), *, monotonic_counts_sleep, **kwargs):
        """A scheduler plus a `sleep_host` that moves the clock like a suspend.

        The monotonic fake tracks the wall clock minus however long the host
        has been suspended, so ordinary ticks always agree and only a simulated
        sleep can introduce a disagreement.
        """
        clock = Clock()
        slept = {"seconds": 0.0}

        def monotonic():
            lost = 0.0 if monotonic_counts_sleep else slept["seconds"]
            return clock.now.timestamp() - lost

        scheduler, cycles = self.build(
            timeframes, clock=clock, monotonic=monotonic, **kwargs
        )

        def sleep_host(**delta):
            lost = timedelta(**delta).total_seconds()
            slept["seconds"] += lost
            clock.advance(**delta)

        return scheduler, cycles, clock, sleep_host

    # -- 1. ordinary progression -------------------------------------------- #

    def test_ordinary_clock_progression_cycles_each_bar_once(self):
        for counts_sleep in (True, False):
            self.state_path = self.directory / f"ordinary-{counts_sleep}.json"
            scheduler, cycles, clock, _sleep = self.sleeping(
                monotonic_counts_sleep=counts_sleep,
                policies={"M15": policy_file(self.directory, "M15", hours=72)},
            )
            for _ in range(3):
                scheduler.tick()
                clock.advance(minutes=15)
            frame = scheduler.state.frame("M15")
            self.assertEqual(cycles.bars, [
                datetime(2026, 11, 11, 11, 45, tzinfo=UTC),
                datetime(2026, 11, 11, 12, 0, tzinfo=UTC),
                datetime(2026, 11, 11, 12, 15, tzinfo=UTC),
            ], counts_sleep)
            self.assertEqual(frame["health"], RUNNING, counts_sleep)
            self.assertEqual(frame["missed_bars"], 0, counts_sleep)

    # -- 2. a short sleep inside one bar ------------------------------------ #

    def test_a_short_sleep_crossing_no_boundary_cycles_nothing_new(self):
        """Five minutes asleep, no boundary crossed: nothing is due on waking."""
        for counts_sleep in (True, False):
            self.state_path = self.directory / f"short-{counts_sleep}.json"
            scheduler, cycles, _clock, sleep_host = self.sleeping(
                monotonic_counts_sleep=counts_sleep,
            )
            scheduler.tick()
            sleep_host(minutes=5)
            scheduler.tick()
            frame = scheduler.state.frame("M15")
            # The 11:45 candle was cycled before the sleep and is not cycled again.
            self.assertEqual(cycles.bars, [datetime(2026, 11, 11, 11, 45, tzinfo=UTC)])
            self.assertEqual(frame["missed_bars"], 0, counts_sleep)
            self.assertIsNone(frame["in_flight_bar_utc"], counts_sleep)

    def test_a_spent_clock_refusal_does_not_outlive_the_tick_that_caused_it(self):
        """G8B1 finding 2: a woken host whose clock is trustworthy again.

        The drifting tick is refused, which is right. But the refusal is about
        one clock *reading*, not about a candle, so once the wall clock and the
        monotonic source agree again the timeframe must stop reporting
        `BLOCKED` — otherwise a five-minute nap leaves the owner's dashboard
        claiming monitoring is blocked until the next boundary, which for H1 is
        most of an hour, while the scheduler is in fact healthy and will cycle
        the next candle.
        """
        scheduler, cycles, clock, sleep_host = self.sleeping(
            monotonic_counts_sleep=False,
        )
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], RUNNING)

        sleep_host(minutes=5)
        outcome = scheduler.tick()
        # Fail closed on the reading itself: refused, and no candle named.
        self.assertEqual(outcome["M15"]["action"], BLOCKED)
        self.assertEqual(scheduler.state.frame("M15")["reason"], CLOCK_DRIFT)

        clock.advance(seconds=5)  # the two sources agree again
        outcome = scheduler.tick()

        frame = scheduler.state.frame("M15")
        self.assertEqual(frame["health"], RUNNING)
        self.assertEqual(frame["reason"], BAR_ALREADY_HANDLED)
        self.assertEqual(outcome["M15"]["action"], "SKIPPED")
        # Clearing the spent refusal cycles nothing and invents nothing.
        self.assertEqual(cycles.bars, [datetime(2026, 11, 11, 11, 45, tzinfo=UTC)])
        self.assertEqual(frame["missed_bars"], 0)

    def test_clearing_a_clock_refusal_never_clears_a_real_fault(self):
        """A latched verification outcome is a fact about a candle; it survives.

        Only the clock's own two reasons are spent by a trustworthy reading. A
        failed cycle, a missed candle or a recovered interruption must still
        read as `DEGRADED` after a sleep/wake, or the nap would launder it.
        """
        cycles = Cycles(answers={"M15": {"verification": "MISMATCH"}})
        scheduler, _c, clock, sleep_host = self.sleeping(
            monotonic_counts_sleep=False, cycles=cycles,
        )
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)

        sleep_host(minutes=5)
        scheduler.tick()              # refused as drift
        clock.advance(seconds=5)
        scheduler.tick()              # trustworthy again

        frame = scheduler.state.frame("M15")
        self.assertEqual(frame["health"], DEGRADED)
        self.assertEqual(frame["reason"], "MISMATCH")

    # -- 3. one and many missed boundaries ---------------------------------- #

    def test_a_sleep_across_one_m15_boundary_reports_it_and_cycles_only_now(self):
        for counts_sleep in (True, False):
            self.state_path = self.directory / f"one-{counts_sleep}.json"
            scheduler, cycles, clock, sleep_host = self.sleeping(
                monotonic_counts_sleep=counts_sleep,
            )
            scheduler.tick()                       # cycles 11:45
            sleep_host(minutes=20)                 # 12:20:30 -> 12:00 completed
            scheduler.tick()
            clock.advance(seconds=5)
            scheduler.tick()
            frame = scheduler.state.frame("M15")
            self.assertEqual(cycles.bars, [
                datetime(2026, 11, 11, 11, 45, tzinfo=UTC),
                datetime(2026, 11, 11, 12, 0, tzinfo=UTC),
            ], counts_sleep)
            # 12:00 was the next bar in sequence, so nothing was skipped.
            self.assertEqual(frame["missed_bars"], 0, counts_sleep)
            self.assertEqual(frame["last_outcome"], "VERIFIED", counts_sleep)

    def test_a_sleep_across_many_m15_boundaries_counts_them_and_back_fills_none(self):
        for counts_sleep in (True, False):
            self.state_path = self.directory / f"many-{counts_sleep}.json"
            scheduler, cycles, clock, sleep_host = self.sleeping(
                monotonic_counts_sleep=counts_sleep,
                policies={"M15": policy_file(self.directory, "M15", hours=72)},
            )
            scheduler.tick()                       # cycles 11:45
            sleep_host(hours=2)                    # 14:00:30 -> 13:45 completed
            scheduler.tick()
            clock.advance(seconds=5)
            scheduler.tick()
            frame = scheduler.state.frame("M15")
            # Only the candle that is current now. The eight in between are
            # counted as missed and never cycled: a decision about a candle
            # that has passed would be a lie about when it was made.
            self.assertEqual(cycles.bars, [
                datetime(2026, 11, 11, 11, 45, tzinfo=UTC),
                datetime(2026, 11, 11, 13, 45, tzinfo=UTC),
            ], counts_sleep)
            self.assertEqual(frame["missed_bars"], 7, counts_sleep)
            self.assertEqual(frame["health"], DEGRADED, counts_sleep)
            self.assertTrue(frame["reason"].startswith(MISSED_BARS), counts_sleep)

    # -- 4. H1 independence ------------------------------------------------- #

    def test_a_sleep_across_an_h1_boundary_keeps_the_two_timeframes_independent(self):
        for counts_sleep in (True, False):
            self.state_path = self.directory / f"h1-{counts_sleep}.json"
            scheduler, cycles, clock, sleep_host = self.sleeping(
                ("M15", "H1"),
                monotonic_counts_sleep=counts_sleep,
                policies={
                    "M15": policy_file(self.directory, "M15", hours=72),
                    "H1": policy_file(self.directory, "H1", hours=72),
                },
            )
            scheduler.tick()                       # M15 11:45, H1 11:00
            sleep_host(hours=1, minutes=30)        # 13:30:30
            scheduler.tick()
            clock.advance(seconds=5)
            scheduler.tick()

            by_frame = {}
            for timeframe, bar in cycles.asked:
                by_frame.setdefault(timeframe, []).append(bar)
            # Each timeframe keeps its own bookkeeping: M15 skipped five
            # candles, H1 skipped one, and neither number is borrowed.
            self.assertEqual(by_frame["M15"], [
                datetime(2026, 11, 11, 11, 45, tzinfo=UTC),
                datetime(2026, 11, 11, 13, 15, tzinfo=UTC),
            ], counts_sleep)
            self.assertEqual(by_frame["H1"], [
                datetime(2026, 11, 11, 11, 0, tzinfo=UTC),
                datetime(2026, 11, 11, 12, 0, tzinfo=UTC),
            ], counts_sleep)
            self.assertEqual(scheduler.state.frame("M15")["missed_bars"], 5, counts_sleep)
            self.assertEqual(scheduler.state.frame("H1")["missed_bars"], 0, counts_sleep)

    def test_one_timeframes_clock_recovery_does_not_speak_for_the_other(self):
        """A blocked H1 policy stays blocked while M15 recovers from the nap."""
        scheduler, _cycles, clock, sleep_host = self.sleeping(
            ("M15", "H1"),
            monotonic_counts_sleep=False,
            policies={"M15": policy_file(self.directory, "M15", hours=72), "H1": None},
        )
        scheduler.tick()
        sleep_host(minutes=5)
        scheduler.tick()
        clock.advance(seconds=5)
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], RUNNING)
        self.assertEqual(scheduler.state.frame("H1")["health"], BLOCKED)
        self.assertTrue(scheduler.state.frame("H1")["reason"].startswith(POLICY_ABSENT))

    # -- 5. a clock that moved backwards ------------------------------------ #

    def test_a_backward_clock_is_detected_and_replays_nothing_when_it_resumes(self):
        """A wall clock behind the monotonic source cannot name a candle.

        The tick is refused, and — the part that matters — the durable
        watermark means the rewound clock cannot re-ask for a candle that was
        already cycled, because every bar it can name is at or before the one
        on disk.
        """
        scheduler, cycles, clock, _sleep = self.sleeping(
            monotonic_counts_sleep=True,
            policies={"M15": policy_file(self.directory, "M15", hours=72)},
        )
        scheduler.tick()                           # cycles 11:45
        clock.advance(minutes=-40)                 # 11:20:30
        outcome = scheduler.tick()
        self.assertEqual(outcome["M15"]["action"], BLOCKED)
        self.assertEqual(scheduler.state.frame("M15")["reason"], CLOCK_WENT_BACKWARDS)

        # The clock keeps running from where it was rewound to, so readings now
        # agree with the monotonic source and are trusted again.
        for _ in range(4):
            clock.advance(minutes=5)
            scheduler.tick()

        frame = scheduler.state.frame("M15")
        self.assertEqual(cycles.bars, [datetime(2026, 11, 11, 11, 45, tzinfo=UTC)])
        self.assertEqual(frame["last_bar_utc"], "2026-11-11T11:45:00+00:00")
        self.assertEqual(frame["cycles_attempted"], 1)
        self.assertEqual(frame["missed_bars"], 0)

    # -- 6. a claim that was in flight when the host slept ------------------ #

    def test_a_candle_claimed_before_the_sleep_is_never_verified_after_it(self):
        """A pre-sleep claim settles as interrupted; it is not a fresh verdict.

        This is the stale-candle case: the attempt for 11:45 never reported, so
        on waking it is closed out as `INTERRUPTED` and the bar stays handled.
        It is never re-asked, and its outcome is never upgraded to a
        verification that nothing performed.
        """
        for counts_sleep in (True, False):
            self.state_path = self.directory / f"inflight-{counts_sleep}.json"
            scheduler, cycles, clock, sleep_host = self.sleeping(
                monotonic_counts_sleep=counts_sleep,
                policies={"M15": policy_file(self.directory, "M15", hours=72)},
            )
            claimed = datetime(2026, 11, 11, 11, 45, tzinfo=UTC)
            frame = scheduler.state.frame("M15")
            frame["in_flight_bar_utc"] = claimed.isoformat()
            frame["cycles_attempted"] = 1
            scheduler.state.save()

            sleep_host(minutes=40)                 # 12:40:30 -> 12:15 completed
            scheduler.tick()
            clock.advance(seconds=5)
            scheduler.tick()

            frame = scheduler.state.frame("M15")
            self.assertNotIn(claimed, cycles.bars, counts_sleep)
            self.assertIsNone(frame["in_flight_bar_utc"], counts_sleep)
            self.assertEqual(frame["health"], DEGRADED, counts_sleep)
            self.assertEqual(frame["reason"], INTERRUPTED, counts_sleep)
            self.assertEqual(cycles.bars, [datetime(2026, 11, 11, 12, 15, tzinfo=UTC)],
                             counts_sleep)


class BackendOutage(SchedulerCase):
    """G8B1: a local backend that goes away, and one that is proven wrong.

    The distinction this class exists for: a backend that never answered has
    said nothing about what it is, so it is a recoverable outage (`DEGRADED`);
    a backend that *did* answer and is not the synthetic demo has proven
    itself, and stays refused (`BLOCKED`) however long it stays up. Conflating
    them either hides an outage or permanently blocks on a blip.
    """

    def failing(self, reason, detail="injected"):
        def confirm():
            raise CycleUnavailable(reason, detail)
        return confirm

    # -- 7/8. unreachable, and too late ------------------------------------- #

    def test_an_unreachable_backend_degrades_and_calls_no_engine(self):
        asked = []
        scheduler, _cycles = self.build(
            cycles=lambda frame, bar: asked.append((frame, bar)),
            confirm=self.failing(BACKEND_UNAVAILABLE, "URLError:ConnectionRefusedError"),
        )

        outcome = scheduler.tick()

        frame = scheduler.state.frame("M15")
        self.assertEqual(outcome["M15"]["reason"], BACKEND_UNAVAILABLE)
        self.assertEqual(frame["health"], DEGRADED)
        self.assertTrue(frame["reason"].startswith(BACKEND_UNAVAILABLE))
        # Truthfully degraded without calling a real engine: no cycle request,
        # nothing claimed, nothing counted, and the bar is not marked handled.
        self.assertEqual(asked, [])
        self.assertEqual(frame["cycles_attempted"], 0)
        self.assertIsNone(frame["last_bar_utc"])
        self.assertIsNone(frame["in_flight_bar_utc"])

    def test_a_backend_that_answers_too_late_degrades_rather_than_blocking(self):
        scheduler, _cycles = self.build(
            confirm=self.failing(BACKEND_UNAVAILABLE, "URLError:TimeoutError"),
        )
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)

    def test_a_cycle_that_disconnects_mid_flight_degrades_and_is_not_retried(self):
        cycles = Cycles(error=CycleUnavailable(BACKEND_UNAVAILABLE, "URLError:ConnectionReset"))
        scheduler, _ = self.build(cycles=cycles)

        scheduler.tick()
        frame = scheduler.state.frame("M15")
        self.assertEqual(frame["health"], DEGRADED)
        self.assertEqual(frame["last_outcome"], BACKEND_UNAVAILABLE)
        # Claimed before the attempt, so the bar is spent: one attempt per bar.
        self.assertEqual(frame["last_bar_utc"], "2026-11-11T11:45:00+00:00")
        self.assertIsNone(frame["in_flight_bar_utc"])

        for _ in range(3):
            scheduler.tick()
        self.assertEqual(len(cycles.asked), 1)

    def test_a_transport_failure_is_told_apart_from_a_proven_real_backend(self):
        """The two must not share a reason code, or a blip reads as a real engine."""
        outcomes = {}
        for reason in (BACKEND_UNAVAILABLE, BACKEND_NOT_SYNTHETIC):
            self.state_path = self.directory / f"distinct-{reason}.json"
            scheduler, _cycles = self.build(confirm=self.failing(reason))
            outcome = scheduler.tick()
            outcomes[reason] = (outcome["M15"]["action"],
                                scheduler.state.frame("M15")["health"])
        self.assertEqual(outcomes[BACKEND_UNAVAILABLE], (DEGRADED, DEGRADED))
        self.assertEqual(outcomes[BACKEND_NOT_SYNTHETIC], (BLOCKED, BLOCKED))

    # -- 9. recovery -------------------------------------------------------- #

    def test_a_backend_restored_for_the_next_eligible_bar_is_cycled(self):
        """An outage spans one candle; the next eligible one is cycled normally."""
        reachable = {"value": False}

        def confirm():
            if not reachable["value"]:
                raise CycleUnavailable(BACKEND_UNAVAILABLE, "URLError")

        scheduler, cycles = self.build(
            confirm=confirm,
            policies={"M15": policy_file(self.directory, "M15", hours=72)},
        )
        scheduler.tick()                           # 11:45 lost to the outage
        self.assertEqual(cycles.asked, [])
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)

        reachable["value"] = True
        self.clock.advance(minutes=15)             # 12:15:30 -> 12:00 completed
        scheduler.tick()

        frame = scheduler.state.frame("M15")
        # The candle that was current during the outage is counted as missed
        # and never back-filled; the one that is current now is cycled.
        self.assertEqual(cycles.bars, [datetime(2026, 11, 11, 12, 0, tzinfo=UTC)])
        self.assertEqual(frame["last_outcome"], "VERIFIED")
        self.assertEqual(frame["cycles_recorded"], 1)

    def test_recovery_does_not_clear_a_failed_verification_while_nothing_is_due(self):
        """Being up again is not being verified, and a restart is not a verdict."""
        cycles = Cycles(answers={"M15": {"verification": "STALE"}})
        scheduler, _ = self.build(cycles=cycles)
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["last_outcome"], "STALE")

        # A fresh process over the same durable state, nothing new due.
        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()

        frame = again.state.frame("M15")
        self.assertEqual(frame["health"], DEGRADED)
        self.assertEqual(frame["reason"], "STALE")
        self.assertEqual(more.asked, [])

    def test_an_outage_degrades_every_tick_without_any_extra_request(self):
        """No background retry loop: at most the one identity probe per tick."""
        probes = {"count": 0}

        def confirm():
            probes["count"] += 1
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "URLError")

        scheduler, cycles = self.build(confirm=confirm)
        for _ in range(4):
            scheduler.tick()
        self.assertEqual(probes["count"], 4)
        self.assertEqual(cycles.asked, [])
        self.assertEqual(scheduler.state.frame("M15")["cycles_attempted"], 0)

    # -- 10. a proven non-synthetic backend --------------------------------- #

    def test_a_proven_non_synthetic_backend_stays_blocked_and_is_never_cycled(self):
        scheduler, cycles = self.build(
            confirm=self.failing(BACKEND_NOT_SYNTHETIC, "identity status 404"),
            policies={"M15": policy_file(self.directory, "M15", hours=72)},
        )
        for _ in range(3):
            scheduler.tick()
            self.clock.advance(minutes=15)

        frame = scheduler.state.frame("M15")
        self.assertEqual(frame["health"], BLOCKED)
        self.assertTrue(frame["reason"].startswith(BACKEND_NOT_SYNTHETIC))
        self.assertEqual(cycles.asked, [])
        self.assertEqual(frame["cycles_attempted"], 0)

        # A restart is not an appeal: the refusal is re-derived, not inherited.
        again, more = self.build(
            state=State(self.state_path, ("M15",)),
            confirm=self.failing(BACKEND_NOT_SYNTHETIC, "identity status 404"),
            policies={"M15": policy_file(self.directory, "M15", hours=72)},
        )
        again.tick()
        self.assertEqual(again.state.frame("M15")["health"], BLOCKED)
        self.assertEqual(more.asked, [])

    # -- 11. the durable no-replay guarantee across a restart --------------- #

    def test_a_restart_during_an_outage_still_never_replays_an_attempted_bar(self):
        """The watermark is on disk, so a new process cannot re-ask for a bar."""
        cycles = Cycles(error=CycleUnavailable(BACKEND_UNAVAILABLE, "URLError"))
        scheduler, _ = self.build(cycles=cycles)
        scheduler.tick()                           # 11:45 attempted, failed
        self.assertEqual(scheduler.state.frame("M15")["last_bar_utc"],
                         "2026-11-11T11:45:00+00:00")

        # Backend healthy again, but the attempted candle is spent for good.
        again, more = self.build(state=State(self.state_path, ("M15",)))
        outcome = again.tick()

        self.assertEqual(outcome["M15"]["action"], "SKIPPED")
        self.assertEqual(outcome["M15"]["reason"], BAR_ALREADY_HANDLED)
        self.assertEqual(more.asked, [])
        # And the failed outcome is still what health reports.
        self.assertEqual(again.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(again.state.frame("M15")["reason"], BACKEND_UNAVAILABLE)

    def test_an_outage_that_spans_a_restart_leaves_the_bar_unclaimed(self):
        """An outage before any claim must not fabricate one across a restart."""
        scheduler, _cycles = self.build(
            confirm=self.failing(BACKEND_UNAVAILABLE, "URLError"),
        )
        scheduler.tick()
        self.assertIsNone(scheduler.state.frame("M15")["in_flight_bar_utc"])
        self.assertIsNone(scheduler.state.frame("M15")["last_bar_utc"])

        # The same candle is still current and was never attempted, so a
        # recovered process may cycle it: that is not a replay.
        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()
        self.assertEqual(more.bars, [datetime(2026, 11, 11, 11, 45, tzinfo=UTC)])
        self.assertEqual(again.state.frame("M15")["health"], RUNNING)




class CrashLoop(SchedulerCase):
    """G8B2A: a scheduler that keeps dying must stop being relaunched.

    launchd relaunches every unsuccessful exit for ever — `ThrottleInterval`
    only spaces the attempts — so at baseline a crash loop was silent,
    unbounded and absent from the state file. The bound is in this process,
    because only it knows whether the session before it closed.

    Nothing here starts a real process, installs an agent or sleeps: a crash is
    a session opened and never closed, which is exactly what one is on disk.
    """

    LIMITS = Limits(restart_budget=3, crash_window_seconds=900)

    def state(self, timeframes=("M15",)):
        return State(self.state_path, timeframes)

    def start(self, *, now=None, limits=None, timeframes=("M15",)):
        """One process opening its session. Returns (state, halt reason)."""
        state = self.state(timeframes)
        halt = open_session(state, timeframes, now or self.clock.now, limits or self.LIMITS)
        return state, halt

    def crash(self, *, now=None, **kwargs):
        """A process that starts and dies: the session is opened, never closed."""
        return self.start(now=now, **kwargs)

    def clean(self, *, now=None, **kwargs):
        """A process that starts and stops gracefully."""
        state, halt = self.start(now=now, **kwargs)
        if not halt:
            close_session(state, now or self.clock.now)
        return state, halt

    # -- 1. normal startup ------------------------------------------------- #

    def test_a_first_start_is_no_crash_and_runs(self):
        state, halt = self.start()
        self.assertEqual(halt, "")
        self.assertEqual(state.document["supervision"]["crashes"], [])
        self.assertEqual(state.frame("M15")["health"], STOPPED)
        self.assertEqual(state.frame("M15")["reason"], "")

    def test_a_clean_stop_and_restart_records_no_crash(self):
        for minute in range(4):
            state, halt = self.clean(now=NOW + timedelta(minutes=minute))
            self.assertEqual(halt, "")
        self.assertEqual(state.document["supervision"]["crashes"], [])
        self.assertEqual(report(self.state_path, NOW)["crashes"], 0)

    def test_a_session_is_open_while_the_process_runs(self):
        state, _halt = self.start()
        self.assertIs(state.document["supervision"]["clean_exit"], False)
        close_session(state, NOW)
        self.assertIs(self.state().document["supervision"]["clean_exit"], True)

    def test_this_process_start_is_recorded_not_the_one_it_replaced(self):
        """`started_utc` named the first process for ever, across every restart."""
        self.clean()
        later = NOW + timedelta(minutes=5)
        self.start(now=later)
        self.assertEqual(report(self.state_path, later)["started_utc"], later.isoformat())

    # -- 2. one crash, recovered ------------------------------------------- #

    def test_one_crash_is_recovered_and_reported_as_a_gap(self):
        self.crash()
        state, halt = self.start(now=NOW + timedelta(seconds=40))
        self.assertEqual(halt, "")  # the supervisor's own restart is allowed
        self.assertEqual(state.frame("M15")["health"], DEGRADED)
        self.assertEqual(state.frame("M15")["reason"], f"{CRASH_RECOVERED}:1")
        self.assertEqual(len(state.document["supervision"]["crashes"]), 1)

    def test_a_crash_is_never_healthy_merely_because_a_new_process_ticks(self):
        """PM finding, carried forward: liveness is not a verdict."""
        self.crash()
        state, _halt = self.start(now=NOW + timedelta(seconds=40))
        scheduler, cycles = self.build(state=state)
        self.clock.now = NOW + timedelta(seconds=40)
        scheduler.tick()  # nothing is due: 11:45 was never handled, 12:00 is not complete
        self.assertEqual(cycles.asked, [("M15", datetime(2026, 11, 11, 11, 45, tzinfo=UTC))])
        # A good cycle after the gap does clear it; the crash stays on record.
        self.assertEqual(scheduler.state.frame("M15")["health"], RUNNING)
        self.assertEqual(report(self.state_path, self.clock.now)["crashes"], 1)

    def test_a_crash_gap_is_not_cleared_by_restarting_again(self):
        self.crash()
        state, _halt = self.start(now=NOW + timedelta(seconds=40))
        state.frame("M15")["last_outcome"] = "VERIFIED"
        state.frame("M15")["last_bar_utc"] = "2026-11-11T11:45:00+00:00"
        state.save()
        scheduler, cycles = self.build(state=self.state())
        # The completed candle is already handled, so nothing is due and only
        # `_idle` speaks: the gap must still be there.
        self.clock.now = NOW + timedelta(seconds=40)
        scheduler.tick()
        self.assertEqual(cycles.asked, [])
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(scheduler.state.frame("M15")["reason"], f"{CRASH_RECOVERED}:1")

    # -- 3/4. many crashes in the window, and the budget ------------------- #

    def test_crashes_inside_the_window_are_counted(self):
        self.crash()
        self.crash(now=NOW + timedelta(seconds=40))
        state, halt = self.start(now=NOW + timedelta(seconds=80))
        self.assertEqual(halt, "")
        self.assertEqual(state.frame("M15")["reason"], f"{CRASH_RECOVERED}:2")

    def test_crashes_outside_the_window_do_not_spend_the_budget(self):
        self.crash()
        self.crash(now=NOW + timedelta(seconds=40))
        # The third crash is an hour later, so only it is inside the window.
        state, halt = self.start(now=NOW + timedelta(hours=1))
        self.assertEqual(halt, "")
        self.assertEqual(state.frame("M15")["reason"], f"{CRASH_RECOVERED}:1")
        # Three processes, two crashes: the first start found no open session.
        self.assertEqual(len(state.document["supervision"]["crashes"]), 2)

    def test_the_budget_is_spent_and_the_scheduler_halts(self):
        for seconds in (0, 40, 80):
            _state, halt = self.crash(now=NOW + timedelta(seconds=seconds))
            self.assertEqual(halt, "")
        state, halt = self.start(now=NOW + timedelta(seconds=120))
        self.assertEqual(halt, f"{CRASH_LOOP_HALTED}:3")
        self.assertEqual(state.frame("M15")["health"], BLOCKED)
        self.assertEqual(state.frame("M15")["reason"], halt)

    def test_the_halt_is_durable_and_truthful(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        answer = report(self.state_path, NOW + timedelta(seconds=121))
        self.assertEqual(answer["state"], STOPPED)
        self.assertEqual(answer["reason"], f"{CRASH_LOOP_HALTED}:3")
        self.assertEqual(answer["halted"], f"{CRASH_LOOP_HALTED}:3")
        self.assertEqual(answer["crashes"], 3)
        self.assertEqual(answer["timeframes"]["M15"]["reason"], f"{CRASH_LOOP_HALTED}:3")

    def test_a_halted_scheduler_never_reads_as_running(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        # Even with the lock held — a process is alive and reading the file —
        # the halt is what a reader sees.
        answer = report(self.state_path, NOW + timedelta(seconds=120), lock_held=True)
        self.assertEqual(answer["state"], STOPPED)
        self.assertNotEqual(answer["state"], RUNNING)

    # -- 5. no automatic continuation after exhaustion --------------------- #

    def test_a_halt_refuses_every_later_start_without_counting_it(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        for seconds in (160, 200, 240):
            state, halt = self.start(now=NOW + timedelta(seconds=seconds))
            self.assertEqual(halt, f"{CRASH_LOOP_HALTED}:3")
        # A relaunch cannot inflate the record, and the halt never grows.
        self.assertEqual(len(state.document["supervision"]["crashes"]), 3)
        self.assertEqual(report(self.state_path, NOW)["halted"], f"{CRASH_LOOP_HALTED}:3")

    def test_a_halted_run_exits_zero_so_launchd_stops_relaunching(self):
        """Exit 0 is the mechanism: `SuccessfulExit: false` relaunches the rest."""
        os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = OWNER_TOKEN
        state = self.state()
        _supervision = state.document.setdefault("supervision", {})
        _supervision.update(halted=f"{CRASH_LOOP_HALTED}:3", crashes=[NOW.isoformat()] * 3)
        state.save()
        cycles = Cycles()
        with mock.patch("mt5.local_gold_scheduler.CycleClient") as client:
            client.return_value = mock.Mock(__call__=cycles)
            code = main([
                "run", "--state", str(self.state_path), "--synthetic-backend",
                "--policy", f"M15={policy_file(self.directory)}", "--ticks", "1",
            ])
        self.assertEqual(code, 0)
        self.assertEqual(cycles.asked, [])  # nothing ticked, nothing was cycled
        self.assertEqual(halted_reason(self.state()), f"{CRASH_LOOP_HALTED}:3")

    def test_the_plist_states_how_the_halt_stops_the_relaunching(self):
        plist = subprocess.run(
            [sys.executable, "-B", "-m", "mt5.local_gold_scheduler", "launchd",
             "--state", str(self.state_path), "--python", sys.executable,
             "--directory", str(self.directory), "--log", str(self.directory / "sched")],
            capture_output=True, text=True, check=True,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])},
        ).stdout
        # The accepted supervision keys are unchanged; the halt needs no new one.
        self.assertIn("<key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>", plist)
        self.assertIn("<key>ThrottleInterval</key><integer>30</integer>", plist)
        self.assertIn("<key>RunAtLoad</key><true/>", plist)
        self.assertIn("recover", plist)

    # -- 6. operator recovery ---------------------------------------------- #

    def test_recovery_clears_the_halt_and_lets_the_scheduler_run(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        later = NOW + timedelta(minutes=5)
        outcome = recover(self.state(), later)
        self.assertEqual(outcome["result"], "RECOVERED")
        self.assertEqual(outcome["cleared"], f"{CRASH_LOOP_HALTED}:3")
        state, halt = self.start(now=later + timedelta(seconds=10))
        self.assertEqual(halt, "")
        self.assertEqual(state.frame("M15")["health"], STOPPED)

    def test_recovery_does_not_reset_the_crash_history(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        outcome = recover(self.state(), NOW + timedelta(minutes=5))
        self.assertEqual(outcome["crashes_on_record"], 3)
        self.assertEqual(outcome["recoveries"], 1)
        document = self.state().document["supervision"]
        self.assertEqual(len(document["crashes"]), 3)
        self.assertEqual(document["last_halt"], f"{CRASH_LOOP_HALTED}:3")
        self.assertEqual(report(self.state_path, NOW)["crashes"], 3)
        self.assertEqual(report(self.state_path, NOW)["recoveries"], 1)

    def test_a_recovered_scheduler_that_crashes_again_halts_again(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        base = NOW + timedelta(minutes=5)
        recover(self.state(), base)
        # A fresh budget, not an inherited one: three more crashes are needed.
        for seconds in (10, 50, 90):
            _state, halt = self.crash(now=base + timedelta(seconds=seconds))
            self.assertEqual(halt, "")
        _state, halt = self.start(now=base + timedelta(seconds=130))
        self.assertEqual(halt, f"{CRASH_LOOP_HALTED}:3")
        self.assertEqual(len(self.state().document["supervision"]["crashes"]), 6)

    def test_recovery_is_refused_without_the_confirmation(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        code = main(["recover", "--state", str(self.state_path)])
        self.assertEqual(code, 2)
        self.assertEqual(halted_reason(self.state()), f"{CRASH_LOOP_HALTED}:3")

    def test_recovery_of_a_healthy_scheduler_changes_nothing(self):
        self.clean()
        outcome = recover(self.state(), NOW)
        self.assertEqual(outcome["result"], "NOT_HALTED")
        self.assertEqual(main(["recover", "--state", str(self.state_path), "--confirm"]), 0)
        self.assertNotIn("recoveries", self.state().document["supervision"])

    def test_recovery_never_clears_a_fact_about_a_candle(self):
        state, _halt = self.start()
        state.frame("M15")["last_outcome"] = CYCLE_TIMEOUT
        state.frame("M15")["last_bar_utc"] = "2026-11-11T11:45:00+00:00"
        state.frame("M15")["missed_bars"] = 4
        state.save()
        for seconds in (40, 80, 120):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=160))
        recover(self.state(), NOW + timedelta(minutes=5))
        frame = self.state().frame("M15")
        self.assertEqual(frame["last_outcome"], CYCLE_TIMEOUT)
        self.assertEqual(frame["missed_bars"], 4)
        # And the next tick re-derives `DEGRADED` from that outcome, not from
        # the halt that was cleared.
        self.clock.now = NOW + timedelta(minutes=5, seconds=10)
        scheduler, _cycles = self.build(state=self.state())
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)
        self.assertEqual(scheduler.state.frame("M15")["reason"], CYCLE_TIMEOUT)

    # -- 7. lock and pid safety -------------------------------------------- #

    def test_recovery_is_refused_while_a_scheduler_holds_the_state(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        with SingleInstance(self.state_path):
            code = main(["recover", "--state", str(self.state_path), "--confirm"])
        self.assertEqual(code, 2)
        self.assertEqual(halted_reason(self.state()), f"{CRASH_LOOP_HALTED}:3")

    def test_recovery_signals_no_process_at_all(self):
        for seconds in (0, 40, 80):
            self.crash(now=NOW + timedelta(seconds=seconds))
        self.start(now=NOW + timedelta(seconds=120))
        with mock.patch("mt5.local_gold_scheduler.os.kill") as kill:
            self.assertEqual(
                main(["recover", "--state", str(self.state_path), "--confirm"]), 0,
            )
        kill.assert_not_called()

    def test_a_halted_start_still_takes_the_single_instance_lock(self):
        """Two processes must not race on the halt, however short the first is."""
        state = self.state()
        state.document.setdefault("supervision", {})["halted"] = f"{CRASH_LOOP_HALTED}:3"
        state.save()
        os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = OWNER_TOKEN
        with SingleInstance(self.state_path):
            code = main([
                "run", "--state", str(self.state_path), "--synthetic-backend",
                "--ticks", "1",
            ])
        self.assertEqual(code, 2)  # the lock refused it before any halt was read

    # -- 8. no duplicate cycles across a crash ----------------------------- #

    def test_a_crash_and_restart_never_cycles_a_candle_twice(self):
        state, _halt = self.start()
        scheduler, cycles = self.build(state=state)
        scheduler.tick()
        self.assertEqual(len(cycles.asked), 1)
        # The process dies here: the session is never closed.
        again, halt = self.start(now=NOW + timedelta(seconds=40))
        self.assertEqual(halt, "")
        resumed, more = self.build(state=again)
        self.clock.now = NOW + timedelta(seconds=40)
        resumed.tick()
        self.assertEqual(more.asked, [])
        self.assertEqual(resumed.state.frame("M15")["cycles_attempted"], 1)

    def test_a_crash_loop_cycles_each_candle_at_most_once(self):
        asked = []
        for minute in range(0, 12, 4):
            now = NOW + timedelta(minutes=minute)
            self.clock.now = now
            state, halt = self.start(now=now, limits=Limits(restart_budget=9))
            self.assertEqual(halt, "")
            scheduler, cycles = self.build(state=state)
            scheduler.tick()
            asked += cycles.bars  # and the process dies without closing
        self.assertEqual(asked, sorted(set(asked)))

    def test_an_interrupted_claim_across_a_crash_is_still_never_retried(self):
        state, _halt = self.start()
        bar = datetime(2026, 11, 11, 11, 45, tzinfo=UTC)
        state.frame("M15")["in_flight_bar_utc"] = bar.isoformat()
        state.frame("M15")["last_bar_utc"] = None
        state.save()
        again, _halt = self.start(now=NOW + timedelta(seconds=40))
        scheduler, cycles = self.build(state=again)
        self.clock.now = NOW + timedelta(seconds=40)
        scheduler.tick()
        self.assertNotIn(bar, cycles.bars)
        self.assertEqual(scheduler.state.frame("M15")["last_outcome"], INTERRUPTED)

    # -- 9. G8B1 behaviour preserved --------------------------------------- #

    def test_a_sleep_wake_clock_refusal_still_clears_after_a_crash(self):
        """G8B1's per-tick clock gate is untouched by the crash bookkeeping."""
        self.crash()
        state, _halt = self.start(now=NOW + timedelta(seconds=40))
        state.frame("M15")["health"] = BLOCKED
        state.frame("M15")["reason"] = CLOCK_WENT_BACKWARDS
        state.save()
        self.clock.now = NOW + timedelta(seconds=40)
        scheduler, _cycles = self.build(state=self.state())
        scheduler.tick()
        self.assertNotEqual(scheduler.state.frame("M15")["reason"], CLOCK_WENT_BACKWARDS)

    def test_a_backend_outage_across_a_crash_still_degrades_and_blocks_nothing(self):
        self.crash()
        state, _halt = self.start(now=NOW + timedelta(seconds=40))
        self.clock.now = NOW + timedelta(seconds=40)
        scheduler, cycles = self.build(
            state=state,
            confirm=lambda: (_ for _ in ()).throw(
                CycleUnavailable(BACKEND_UNAVAILABLE, "injected"),
            ),
        )
        scheduler.tick()
        self.assertEqual(cycles.asked, [])
        self.assertEqual(scheduler.state.frame("M15")["health"], DEGRADED)

    def test_the_two_timeframes_keep_their_own_health_through_a_crash(self):
        self.crash(timeframes=("M15", "H1"))
        state, _halt = self.start(now=NOW + timedelta(seconds=40), timeframes=("M15", "H1"))
        for timeframe in ("M15", "H1"):
            self.assertEqual(state.frame(timeframe)["reason"], f"{CRASH_RECOVERED}:1")
        state.frame("H1")["health"] = BLOCKED
        state.frame("H1")["reason"] = POLICY_EXPIRED
        state.save()
        self.assertEqual(self.state(("M15", "H1")).frame("M15")["health"], DEGRADED)

    # -- bounds ------------------------------------------------------------ #

    def test_the_budget_and_window_are_finite(self):
        for bad in ({"restart_budget": 0}, {"restart_budget": -1},
                    {"crash_window_seconds": 0}, {"crash_window_seconds": 10**6}):
            with self.assertRaises(ValueError):
                Limits(**bad)

    def test_the_crash_history_stays_bounded(self):
        state = self.state()
        state.document["supervision"] = {
            "clean_exit": False,
            "crashes": [(NOW - timedelta(days=d)).isoformat() for d in range(60, 0, -1)],
        }
        state.save()
        state, _halt = self.start(limits=Limits(restart_budget=3))
        self.assertLessEqual(len(state.document["supervision"]["crashes"]), 32)

    def test_a_document_with_junk_supervision_is_read_defensively(self):
        state = self.state()
        state.document["supervision"] = {"crashes": "not-a-list", "halted": 7}
        state.save()
        state, halt = self.start()
        self.assertEqual(halt, "")
        self.assertEqual(state.document["supervision"]["crashes"], [])

    def test_unparseable_crash_entries_are_dropped_not_counted(self):
        state = self.state()
        state.document["supervision"] = {
            "clean_exit": False, "crashes": ["", "not-a-date", None, 5],
        }
        state.save()
        state, halt = self.start()
        self.assertEqual(halt, "")
        self.assertEqual(state.frame("M15")["reason"], f"{CRASH_RECOVERED}:1")


class TransitionHistory(SchedulerCase):
    """G8B2B: how the scheduler got here, bounded, durable and sanitized.

    `health` said what a timeframe is now and never how it got there, so a
    steady `DEGRADED` and one that flapped forty times read identically. These
    tests use the same fake clock as the rest of the file; nothing sleeps and
    no real process is started.
    """

    def events(self, path=None, event=None):
        entries = history(State(path or self.state_path).document)
        return [entry for entry in entries if event is None or entry["event"] == event]

    # -- 1. transitions are recorded --------------------------------------- #

    def test_a_good_cycle_records_the_transition_into_running(self):
        scheduler, _cycles = self.build()
        scheduler.tick()
        entry = self.events(event=EVENT_STATE)[-1]
        self.assertEqual(entry["timeframe"], "M15")
        self.assertEqual(entry["from"], STOPPED)
        self.assertEqual(entry["to"], RUNNING)
        self.assertEqual(entry["at"], NOW.isoformat())

    def test_a_degraded_verdict_records_its_reason(self):
        scheduler, _cycles = self.build(cycles=Cycles({"M15": {"verification": "MISSED"}}))
        scheduler.tick()
        entry = self.events(event=EVENT_STATE)[-1]
        self.assertEqual((entry["to"], entry["reason"]), (DEGRADED, "MISSED"))

    def test_a_block_and_its_recovery_are_both_recorded(self):
        scheduler, _cycles = self.build(policies={"M15": None})
        scheduler.tick()
        self.assertEqual(self.events(event=EVENT_STATE)[-1]["reason"], POLICY_ABSENT)
        scheduler._policies["M15"] = policy_file(self.directory)
        self.clock.advance(minutes=15)
        scheduler.tick()
        states = [(e["from"], e["to"]) for e in self.events(event=EVENT_STATE)]
        self.assertEqual(states[0], (STOPPED, BLOCKED))
        self.assertEqual(states[-1][1], RUNNING)

    def test_a_reason_change_under_an_unchanged_health_is_a_transition(self):
        """`DEGRADED/CYCLE_TIMEOUT` and `DEGRADED/MISSED_BARS:2` are different facts."""
        scheduler, _cycles = self.build(cycles=Cycles({"M15": {"verification": "MISSED"}}))
        scheduler.tick()
        scheduler._cycle = Cycles({"M15": {"verification": "REFUSED"}})
        self.clock.advance(minutes=15)
        scheduler.tick()
        reasons = [entry["reason"] for entry in self.events(event=EVENT_STATE)]
        self.assertEqual(reasons[-2:], ["MISSED", "REFUSED"])

    def test_a_graceful_stop_is_recorded_with_its_reason(self):
        scheduler, _cycles = self.build()
        scheduler.stopping = f"{SHUTDOWN_SIGNAL}:SIGTERM"
        scheduler.run(ticks=1)
        stopped = self.events(event=EVENT_STOPPED)
        self.assertEqual(len(stopped), 1)
        self.assertEqual(stopped[0]["reason"], f"{SHUTDOWN_SIGNAL}:SIGTERM")

    def test_a_start_is_recorded_once_per_process(self):
        for minute in range(3):
            moment = NOW + timedelta(minutes=minute)
            state = State(self.state_path, ("M15",))
            open_session(state, ("M15",), moment, Limits())
            close_session(state, moment)
        self.assertEqual(len(self.events(event=EVENT_STARTED)), 3)

    # -- 2. identical ticks do not spam it --------------------------------- #

    def test_a_hundred_identical_ticks_add_one_entry(self):
        scheduler, _cycles = self.build()
        scheduler.tick()
        before = len(self.events())
        for _ in range(100):
            scheduler.tick()  # same candle, same health, same reason
        self.assertEqual(len(self.events()), before)

    def test_an_unchanging_outage_records_once_however_long_it_lasts(self):
        def refuse():
            raise CycleUnavailable(BACKEND_UNAVAILABLE, "injected")

        scheduler, _cycles = self.build(confirm=refuse)
        for _ in range(20):
            scheduler.tick()
        degraded = [e for e in self.events(event=EVENT_STATE) if e["to"] == DEGRADED]
        self.assertEqual(len(degraded), 1)

    def test_record_keeps_a_genuine_repeat_and_the_chokepoint_drops_a_false_one(self):
        """Two starts are two starts; a health written again unchanged is not.

        So the comparison lives in `_set`, which knows the difference, and
        `record` appends what it is given.
        """
        document = {"history": []}
        record(document, NOW, EVENT_STARTED)
        record(document, NOW + timedelta(hours=1), EVENT_STARTED)
        self.assertEqual(len(document["history"]), 2)

        scheduler, _cycles = self.build()
        frame = scheduler.state.frame("M15")
        scheduler._set(frame, DEGRADED, CYCLE_TIMEOUT)
        for _ in range(50):
            scheduler._set(frame, DEGRADED, CYCLE_TIMEOUT)
        self.assertEqual(len(history(scheduler.state.document)), 1)

    def test_idle_bookkeeping_is_not_a_transition(self):
        """A healthy scheduler says these all day; the ring is not for them."""
        scheduler, _cycles = self.build()
        frame = scheduler.state.frame("M15")
        scheduler._set(frame, RUNNING, "")
        before = len(history(scheduler.state.document))
        for reason in (BAR_ALREADY_HANDLED, WAITING_FOR_BOUNDARY, BAR_ALREADY_HANDLED, ""):
            scheduler._set(frame, RUNNING, reason)
        self.assertEqual(len(history(scheduler.state.document)), before)
        # A fault under the same health is still recorded.
        scheduler._set(frame, RUNNING, CYCLE_TIMEOUT)
        self.assertEqual(len(history(scheduler.state.document)), before + 1)

    # -- 3. the ring is bounded -------------------------------------------- #

    def test_the_ring_keeps_the_newest_entries_and_no_more(self):
        document = {"history": []}
        for index in range(MAX_HISTORY * 3):
            record(document, NOW + timedelta(seconds=index), EVENT_STATE,
                   timeframe="M15", after=RUNNING, reason=f"R{index}")
        entries = document["history"]
        self.assertEqual(len(entries), MAX_HISTORY)
        self.assertEqual(entries[-1]["reason"], f"R{MAX_HISTORY * 3 - 1}")
        self.assertEqual(entries[0]["reason"], f"R{MAX_HISTORY * 2}")

    def test_a_full_document_stays_well_inside_the_state_bound(self):
        """The ring may never be the thing that makes `save` fail."""
        state = State(self.state_path, ("M15", "H1"))
        state.document["supervision"] = {
            "clean_exit": False, "halted": "", "recoveries": 9,
            "crashes": [(NOW + timedelta(seconds=n)).isoformat() for n in range(32)],
        }
        long_reason = "X" * 200
        for index in range(MAX_HISTORY * 2):
            record(state.document, NOW + timedelta(seconds=index), EVENT_STATE,
                   timeframe="M15" if index % 2 else "H1", before=DEGRADED,
                   after=BLOCKED, reason=f"{long_reason}:{index}")
        state.save()  # must not raise
        size = self.state_path.stat().st_size
        self.assertLess(size, MAX_STATE_BYTES // 4)
        self.assertEqual(len(history(State(self.state_path).document)), MAX_HISTORY)

    def test_a_scheduler_running_for_a_long_time_cannot_outgrow_the_state(self):
        scheduler, _cycles = self.build(cycles=Cycles({"M15": {"verification": "MISSED"}}))
        for _ in range(200):
            scheduler.tick()
            self.clock.advance(minutes=15)
        self.assertLessEqual(len(self.events()), MAX_HISTORY)
        self.assertLess(self.state_path.stat().st_size, MAX_STATE_BYTES)

    # -- 4. durability ----------------------------------------------------- #

    def test_the_history_survives_a_restart(self):
        scheduler, _cycles = self.build()
        scheduler.tick()
        self.clock.advance(minutes=15)
        again, _more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()
        self.assertGreaterEqual(len(self.events(event=EVENT_STATE)), 1)
        self.assertEqual(self.events()[0]["at"], NOW.isoformat())

    def test_an_older_document_without_a_history_is_read_and_extended(self):
        """Format compatibility: the key is additive and the version is unchanged."""
        state = State(self.state_path, ("M15",))
        state.save()
        document = json.loads(self.state_path.read_text())
        self.assertEqual(document["version"], 1)
        document.pop("history", None)
        self.state_path.write_text(json.dumps(document))
        scheduler, _cycles = self.build(state=State(self.state_path, ("M15",)))
        scheduler.tick()
        self.assertEqual(len(self.events(event=EVENT_STATE)), 1)

    def test_a_junk_history_is_replaced_rather_than_trusted(self):
        state = State(self.state_path, ("M15",))
        state.document["history"] = "not-a-list"
        state.save()
        scheduler, _cycles = self.build(state=State(self.state_path, ("M15",)))
        scheduler.tick()
        self.assertEqual(len(self.events(event=EVENT_STATE)), 1)

    def test_malformed_entries_are_skipped_not_returned(self):
        self.assertEqual(history({"history": [{"event": "STATE"}, "junk", None, 5]}),
                         [{"event": "STATE"}])

    # -- 5/6. crash loop and recovery are auditable ------------------------ #

    def test_a_crash_recovery_is_recorded_per_timeframe(self):
        limits = Limits(restart_budget=3)
        state = State(self.state_path, ("M15", "H1"))
        open_session(state, ("M15", "H1"), NOW, limits)
        state = State(self.state_path, ("M15", "H1"))
        open_session(state, ("M15", "H1"), NOW + timedelta(seconds=40), limits)
        crashes = self.events(event=EVENT_CRASH)
        self.assertEqual({entry["timeframe"] for entry in crashes}, {"M15", "H1"})
        self.assertEqual(crashes[0]["reason"], f"{CRASH_RECOVERED}:1")

    def test_a_crash_loop_halt_appears_in_the_history(self):
        limits = Limits(restart_budget=3, crash_window_seconds=900)
        for seconds in (0, 40, 80, 120):
            open_session(State(self.state_path, ("M15",)), ("M15",),
                         NOW + timedelta(seconds=seconds), limits)
        halted = self.events(event=EVENT_HALTED)
        self.assertEqual(halted[0]["reason"], f"{CRASH_LOOP_HALTED}:3")
        self.assertEqual(halted[-1]["to"], BLOCKED)
        self.assertEqual(report(self.state_path, NOW)["history"][-1]["event"], EVENT_HALTED)

    def test_a_manual_recovery_is_recorded_and_the_halt_is_still_readable(self):
        limits = Limits(restart_budget=3, crash_window_seconds=900)
        for seconds in (0, 40, 80, 120):
            open_session(State(self.state_path, ("M15",)), ("M15",),
                         NOW + timedelta(seconds=seconds), limits)
        recover(State(self.state_path), NOW + timedelta(minutes=5))
        recovered = self.events(event=EVENT_RECOVERED)
        self.assertEqual(recovered[-1]["reason"], f"{CRASH_LOOP_HALTED}:3")
        # The halt it cleared is still in the ring: recovery is auditable.
        self.assertTrue(self.events(event=EVENT_HALTED))

    def test_the_whole_crash_and_recovery_sequence_reads_in_order(self):
        limits = Limits(restart_budget=2, crash_window_seconds=900)
        open_session(State(self.state_path, ("M15",)), ("M15",), NOW, limits)
        open_session(State(self.state_path, ("M15",)), ("M15",),
                     NOW + timedelta(seconds=40), limits)
        open_session(State(self.state_path, ("M15",)), ("M15",),
                     NOW + timedelta(seconds=80), limits)
        recover(State(self.state_path), NOW + timedelta(minutes=5))
        self.assertEqual(
            [entry["event"] for entry in self.events()],
            [EVENT_STARTED, EVENT_STARTED, EVENT_CRASH, EVENT_HALTED, EVENT_HALTED,
             EVENT_RECOVERED, EVENT_RECOVERED],
        )

    # -- 7. M15/H1 attribution --------------------------------------------- #

    def test_each_timeframe_owns_its_own_entries(self):
        scheduler, _cycles = self.build(
            ("M15", "H1"), cycles=Cycles({"H1": {"verification": "MISSED"}}),
        )
        scheduler.tick()
        by_frame = {entry["timeframe"]: entry for entry in self.events(event=EVENT_STATE)}
        self.assertEqual(by_frame["M15"]["to"], RUNNING)
        self.assertEqual(by_frame["H1"]["to"], DEGRADED)
        self.assertEqual(by_frame["H1"]["reason"], "MISSED")

    def test_one_timeframes_block_is_never_attributed_to_the_other(self):
        scheduler, _cycles = self.build(
            ("M15", "H1"),
            policies={"M15": policy_file(self.directory, "M15"), "H1": None},
        )
        scheduler.tick()
        blocked = [e for e in self.events(event=EVENT_STATE) if e["to"] == BLOCKED]
        self.assertEqual([entry["timeframe"] for entry in blocked], ["H1"])

    def test_the_process_lifecycle_entries_name_no_timeframe(self):
        state = State(self.state_path, ("M15", "H1"))
        open_session(state, ("M15", "H1"), NOW, Limits())
        self.assertNotIn("timeframe", self.events(event=EVENT_STARTED)[0])

    # -- sanitization ------------------------------------------------------ #

    def test_a_reason_carrying_a_filesystem_path_is_reduced_to_its_code(self):
        """No path reaches the ring.

        G8B2B enforced this in the ring alone, because `read_policy_window`
        still reported `str(OSError)` — path and all — into the reason itself.
        That source is sanitized now (see `SanitizedReasons`), so the detail
        arriving here is already a safe cause and the ring keeps it: the
        allowlist passes it rather than stripping it. The guarantee the test
        exists for is unchanged, and it is the one asserted below.
        """
        missing = self.directory / "absent" / "policy.json"
        scheduler, _cycles = self.build(policies={"M15": missing})
        scheduler.tick()
        entry = self.events(event=EVENT_STATE)[-1]
        self.assertTrue(entry["reason"].startswith(POLICY_ABSENT))
        dumped = json.dumps(self.events())
        self.assertNotIn(str(missing), dumped)
        self.assertNotIn(str(self.directory), dumped)
        self.assertNotIn("No such file", dumped)
        # A raw `[Errno 2]` string is still refused; the constant name is not one.
        self.assertNotIn("[Errno", dumped)

    def test_a_safe_detail_is_kept_because_it_is_diagnostic(self):
        self.assertEqual(
            sanitize_reason(f"{BACKEND_UNAVAILABLE}: URLError:ConnectionRefusedError"),
            f"{BACKEND_UNAVAILABLE}: URLError:ConnectionRefusedError",
        )
        self.assertEqual(sanitize_reason(f"{MISSED_BARS}:3"), f"{MISSED_BARS}:3")
        self.assertEqual(sanitize_reason(f"{SHUTDOWN_SIGNAL}:SIGTERM"),
                         f"{SHUTDOWN_SIGNAL}:SIGTERM")

    def test_an_unsafe_detail_fails_closed(self):
        for unsafe in (
            "POLICY_UNREADABLE: /Users/someone/secret/policy.json",
            "CYCLE_FAILED: token=abcdef0123456789 leaked",
            "CYCLE_REFUSED: bid=4026.63 ask=4026.89",
            "CYCLE_FAILED: no answer within 60s",
        ):
            cleaned = sanitize_reason(unsafe)
            self.assertNotIn(" ", cleaned.replace(": ", ""))
            self.assertEqual(cleaned, unsafe.partition(": ")[0])

    def test_a_reason_is_never_unbounded(self):
        self.assertLessEqual(len(sanitize_reason("A" * 500)), 64)
        self.assertEqual(sanitize_reason(None), "")
        self.assertEqual(sanitize_reason(""), "")

    def test_no_price_or_token_shaped_text_reaches_the_ring(self):
        scheduler, _cycles = self.build(
            cycles=Cycles(error=RuntimeError(f"bid=4026.63 token={OWNER_TOKEN}")),
        )
        scheduler.tick()
        dumped = json.dumps(self.events())
        self.assertNotIn(OWNER_TOKEN, dumped)
        self.assertNotIn("4026.63", dumped)
        self.assertIn(CYCLE_FAILED, dumped)

    # -- 9. the earlier contracts still hold ------------------------------- #

    def test_recording_does_not_change_which_candle_is_cycled(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        self.clock.advance(minutes=15)
        scheduler.tick()
        self.assertEqual(cycles.bars, [
            datetime(2026, 11, 11, 11, 45, tzinfo=UTC),
            datetime(2026, 11, 11, 12, 0, tzinfo=UTC),
        ])

    def test_a_restart_still_replays_no_candle_with_the_history_on(self):
        scheduler, cycles = self.build()
        scheduler.tick()
        again, more = self.build(state=State(self.state_path, ("M15",)))
        again.tick()
        self.assertEqual(more.asked, [])
        self.assertEqual(len(cycles.asked), 1)

    def test_a_spent_clock_refusal_still_clears_and_says_so_once(self):
        readings = iter([NOW.timestamp(), NOW.timestamp(), NOW.timestamp() + 1200.0])
        scheduler, _cycles = self.build(monotonic=lambda: next(readings))
        scheduler.tick()
        self.clock.advance(minutes=20)
        scheduler.tick()  # the wake: refused, and recorded as a block
        self.assertEqual(self.events(event=EVENT_STATE)[-1]["to"], BLOCKED)
        self.clock.advance(minutes=20)
        scheduler.tick()  # trustworthy again: the refusal is spent
        self.assertNotEqual(scheduler.state.frame("M15")["reason"], CLOCK_DRIFT)


class SanitizedReasons(SchedulerCase):
    """G8B final: a reason is durable and status-visible, so it carries no path.

    `read_policy_window` reported `str(OSError)`, which names the path it failed
    on — and an owner-local path names the account. G8B2B kept that out of the
    transition history; this keeps it out of the reason itself, which is where
    the engine's status API reads it from.
    """

    SENTINEL = "identifying-owner-name-9f3a"

    def missing_policy(self):
        """An absent policy whose path carries a sentinel we can search for."""
        directory = self.directory / self.SENTINEL
        directory.mkdir()
        return directory / f"{self.SENTINEL}-policy.json"

    def test_a_missing_policy_path_never_reaches_the_state_or_the_status(self):
        path = self.missing_policy()
        scheduler, cycles = self.build(policies={"M15": path})
        scheduler.tick()

        frame = scheduler.state.frame("M15")
        self.assertEqual(frame["health"], BLOCKED)
        self.assertTrue(frame["reason"].startswith(POLICY_ABSENT))
        self.assertEqual(cycles.asked, [])  # fail-closed is unchanged

        # Everything a reader can see: the document on disk, the scheduler's
        # own status answer, and the transition history inside it.
        answer = report(self.state_path, NOW, lock_held=True)
        for place in (self.state_path.read_text(), json.dumps(answer)):
            self.assertNotIn(self.SENTINEL, place)
            self.assertNotIn(str(path), place)
            self.assertNotIn(str(self.directory), place)
            self.assertNotIn("No such file", place)
        self.assertEqual(answer["timeframes"]["M15"]["reason"],
                         f"{POLICY_ABSENT}: FileNotFoundError:ENOENT")

    def test_the_reason_code_and_a_safe_cause_are_both_preserved(self):
        """Sanitizing is not silencing: the diagnosis must survive it."""
        unreadable = self.directory / "unreadable.json"
        unreadable.write_text("{ not json")
        scheduler, _cycles = self.build(policies={"M15": unreadable})
        scheduler.tick()
        reason = scheduler.state.frame("M15")["reason"]
        self.assertEqual(reason, f"{POLICY_UNREADABLE}: JSONDecodeError")

    def test_a_symlinked_policy_is_still_told_apart_from_an_absent_one(self):
        loop = self.directory / "loop.json"
        loop.symlink_to(loop)
        scheduler, _cycles = self.build(policies={"M15": loop})
        scheduler.tick()
        # `errno` is kept because the subclass alone does not say which refusal
        # it was, and both are fixed constants that cannot carry a path.
        self.assertEqual(scheduler.state.frame("M15")["reason"],
                         f"{POLICY_ABSENT}: OSError:ELOOP")

    def test_the_sanitized_history_still_records_the_transition(self):
        path = self.missing_policy()
        scheduler, _cycles = self.build(policies={"M15": path})
        scheduler.tick()
        entries = [entry for entry in history(State(self.state_path).document)
                   if entry["event"] == EVENT_STATE]
        self.assertEqual(entries[-1]["to"], BLOCKED)
        # The code survives into the ring, and so does the safe cause.
        self.assertEqual(entries[-1]["reason"], f"{POLICY_ABSENT}: FileNotFoundError:ENOENT")
        self.assertNotIn(self.SENTINEL, json.dumps(entries))

    def test_a_policy_for_another_timeframe_echoes_no_file_content(self):
        """The timeframe field is the file's own content, so it is not echoed raw."""
        path = self.directory / "foreign.json"
        path.write_text(json.dumps({
            "approval_id": "SYNTHETIC-ONLY",
            "timeframe": f"../../{self.SENTINEL}",
            "valid_from_utc": (NOW - timedelta(hours=1)).isoformat(),
            "valid_until_utc": (NOW + timedelta(hours=1)).isoformat(),
        }))
        scheduler, cycles = self.build(policies={"M15": path})
        scheduler.tick()
        reason = scheduler.state.frame("M15")["reason"]
        self.assertTrue(reason.startswith(POLICY_TIMEFRAME))
        self.assertNotIn(self.SENTINEL, reason)
        self.assertEqual(cycles.asked, [])

    def test_a_known_timeframe_is_still_named(self):
        path = policy_file(self.directory, "H1")
        scheduler, _cycles = self.build(policies={"M15": path})
        scheduler.tick()
        self.assertEqual(scheduler.state.frame("M15")["reason"],
                         f"{POLICY_TIMEFRAME}: policy covers H1")

    def test_an_engine_answering_about_another_candle_is_bounded(self):
        """A 256 KB echo in a reason would make `State.save` the thing that fails."""
        client = CycleClient("http://127.0.0.1:8000/api/local/gold", owner_token=OWNER_TOKEN)
        opened = datetime(2026, 11, 11, 11, 45, tzinfo=UTC)

        class Answer:
            status = 200
            def read(self, _n): return json.dumps({"bar_open_utc": "9" * 300_000}).encode()
            def __enter__(self): return self
            def __exit__(self, *_): return False

        client._opener = lambda *_a, **_k: Answer()
        with self.assertRaises(CycleUnavailable) as refused:
            client("M15", opened)
        self.assertEqual(refused.exception.reason, CYCLE_REFUSED)
        self.assertLess(len(refused.exception.detail), 64)


class BoundedLogs(SchedulerCase):
    """G8B2B Task B: launchd holds the log descriptors, so the file is trimmed.

    A rename would leave launchd writing to the renamed inode and an unlink
    would leave the bytes on the disk, reachable by nobody and counted by
    nothing, until the job restarted. Both would claim a bound they do not
    deliver. `O_APPEND` is what makes truncation correct instead.
    """

    def log(self, name="sched.err", size=0, fill=b"x"):
        path = self.directory / name
        path.write_bytes(fill * size if size else b"")
        return path

    def test_a_small_log_is_left_exactly_alone(self):
        path = self.log(size=1000)
        before = path.read_bytes()
        self.assertEqual(trim_log(path, max_bytes=5000, keep_bytes=1000), 0)
        self.assertEqual(path.read_bytes(), before)

    def test_an_oversized_log_is_trimmed_to_its_tail(self):
        path = self.directory / "sched.err"
        path.write_bytes(b"".join(f"line-{n:06d}\n".encode() for n in range(2000)))
        original = path.stat().st_size
        dropped = trim_log(path, max_bytes=4096, keep_bytes=1024)
        self.assertEqual(path.stat().st_size, 1024)
        self.assertEqual(dropped, original - 1024)
        # The tail is what a diagnosis needs, so the tail is what survives.
        self.assertTrue(path.read_bytes().endswith(b"line-001999\n"))

    def test_the_file_keeps_its_identity_so_an_open_descriptor_follows_it(self):
        """The whole point: no rename, no unlink, same inode, same file."""
        path = self.log(size=20000)
        inode = path.stat().st_ino
        held = os.open(path, os.O_WRONLY | os.O_APPEND)
        try:
            trim_log(path, max_bytes=4096, keep_bytes=1024)
            self.assertEqual(path.stat().st_ino, inode)
            self.assertEqual(sorted(p.name for p in self.directory.iterdir()
                                    if p.name.startswith("sched")), ["sched.err"])
            # And a descriptor opened before the trim still appends to the
            # live file at its new end, which is what launchd's does.
            os.write(held, b"after-the-trim\n")
        finally:
            os.close(held)
        self.assertEqual(path.stat().st_size, 1024 + len(b"after-the-trim\n"))
        self.assertTrue(path.read_bytes().endswith(b"after-the-trim\n"))

    def test_an_absent_log_is_not_an_error(self):
        self.assertEqual(trim_log(self.directory / "never-written.err"), 0)

    def test_a_symlinked_log_is_refused_rather_than_written_through(self):
        target = self.log("real.err", size=20000)
        link = self.directory / "sched.err"
        link.symlink_to(target)
        self.assertEqual(trim_log(link, max_bytes=4096, keep_bytes=1024), 0)
        self.assertEqual(target.stat().st_size, 20000)

    def test_a_log_that_is_not_a_regular_file_is_left_alone(self):
        directory = self.directory / "sched.err"
        directory.mkdir()
        self.assertEqual(trim_log(directory, max_bytes=1, keep_bytes=0), 0)

    def test_the_kept_tail_must_be_smaller_than_the_bound(self):
        with self.assertRaises(SchedulerError):
            trim_log(self.log(size=10), max_bytes=100, keep_bytes=100)

    def test_the_defaults_bound_each_stream_at_a_megabyte(self):
        self.assertEqual(MAX_LOG_BYTES, 1_048_576)
        self.assertLess(LOG_KEEP_BYTES, MAX_LOG_BYTES)

    def test_both_streams_are_bounded_and_the_trim_is_recorded(self):
        prefix = self.directory / "sched"
        for suffix in (".out", ".err"):
            Path(f"{prefix}{suffix}").write_bytes(b"y" * (MAX_LOG_BYTES + 5000))
        document = {"history": []}
        dropped = trim_logs(prefix, document, NOW)
        self.assertEqual(set(dropped), {".out", ".err"})
        for suffix in (".out", ".err"):
            self.assertEqual(Path(f"{prefix}{suffix}").stat().st_size, LOG_KEEP_BYTES)
        self.assertEqual(document["history"][-1]["event"], EVENT_LOG_TRIMMED)
        self.assertTrue(document["history"][-1]["reason"].startswith("BYTES:"))

    def test_nothing_is_recorded_when_nothing_was_dropped(self):
        prefix = self.directory / "sched"
        Path(f"{prefix}.out").write_bytes(b"short")
        document = {"history": []}
        self.assertEqual(trim_logs(prefix, document, NOW), {})
        self.assertEqual(document["history"], [])

    def test_no_log_prefix_means_no_trimming_and_no_error(self):
        self.assertEqual(trim_logs(None, {"history": []}, NOW), {})

    def test_a_run_bounds_its_logs_at_every_start(self):
        os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = OWNER_TOKEN
        prefix = self.directory / "sched"
        Path(f"{prefix}.err").write_bytes(b"z" * (MAX_LOG_BYTES + 10_000))
        code = main([
            "run", "--state", str(self.state_path), "--synthetic-backend",
            "--policy", f"M15={policy_file(self.directory)}", "--ticks", "1",
            "--log", str(prefix), "--engine", "http://127.0.0.1:1/api/local/gold",
        ])
        self.assertEqual(code, 0)
        self.assertEqual(Path(f"{prefix}.err").stat().st_size, LOG_KEEP_BYTES)
        trimmed = [entry for entry in history(State(self.state_path).document)
                   if entry["event"] == EVENT_LOG_TRIMMED]
        self.assertEqual(len(trimmed), 1)

    def test_the_plist_wires_the_bound_into_the_command_it_supervises(self):
        prefix = self.directory / "sched"
        plist = subprocess.run(
            [sys.executable, "-B", "-m", "mt5.local_gold_scheduler", "launchd",
             "--state", str(self.state_path), "--python", sys.executable,
             "--directory", str(self.directory), "--log", str(prefix)],
            capture_output=True, text=True, check=True,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])},
        ).stdout
        self.assertIn(f"<string>{prefix}.out</string>", plist)
        self.assertIn(f"<string>{prefix}.err</string>", plist)
        # The run command it supervises is told the same prefix, so an
        # installed plist bounds its own streams with no extra operator step.
        self.assertIn("<string>--log</string>", plist)
        self.assertIn(f"<string>{prefix}</string>", plist)

    def test_the_plist_still_carries_no_owner_token(self):
        plist = subprocess.run(
            [sys.executable, "-B", "-m", "mt5.local_gold_scheduler", "launchd",
             "--state", str(self.state_path), "--python", sys.executable,
             "--directory", str(self.directory), "--log", str(self.directory / "sched")],
            capture_output=True, text=True, check=True,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2]),
                 "VSIGNAL_LOCAL_GOLD_OWNER_TOKEN": OWNER_TOKEN},
        ).stdout
        self.assertNotIn(OWNER_TOKEN, plist)
        self.assertNotIn("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN</key><string>", plist)


class CommandLine(unittest.TestCase):
    def setUp(self):
        self.directory = Path(tempfile.mkdtemp(prefix="vsignal-g8a-cli-"))
        self.state_path = self.directory / "scheduler.json"
        os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = OWNER_TOKEN

    def test_a_run_without_the_synthetic_flag_does_nothing(self):
        code = main(["run", "--state", str(self.state_path)])
        self.assertEqual(code, 2)
        self.assertFalse(self.state_path.exists())

    def test_the_refusal_names_both_authorized_modes(self):
        self.assertIn("--synthetic-backend", MODE_REQUIRED)
        self.assertIn("--mt5-broker", MODE_REQUIRED)
        # The flag states intent; the backend still has to agree.
        self.assertIn("is not the check", MODE_REQUIRED)

    def test_broker_mode_without_the_three_bounds_does_not_run(self):
        """D5 is a gate at the command line too: a partial set is not a set."""
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["run", "--state", str(self.state_path), "--mt5-broker",
                         "--max-consecutive-mismatches", "3"])
        self.assertEqual(code, 2)
        said = json.loads(stdout.getvalue())["reason"]
        self.assertIn("approved monitoring bounds (D5) required", said)
        self.assertFalse(self.state_path.exists())

    def test_a_zero_bound_is_not_an_unlimited_one(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["run", "--state", str(self.state_path), "--mt5-broker",
                         "--max-consecutive-mismatches", "0",
                         "--max-missed-bars", "2",
                         "--max-provider-calls-per-day", "1"])
        self.assertEqual(code, 2)
        self.assertIn("unapproved monitoring bound",
                      json.loads(stdout.getvalue())["reason"])
        self.assertFalse(self.state_path.exists())

    def test_bounds_mean_nothing_in_synthetic_mode(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = main(["run", "--state", str(self.state_path), "--synthetic-backend",
                         "--max-missed-bars", "2"])
        self.assertEqual(code, 2)
        self.assertIn("only apply to --mt5-broker",
                      json.loads(stdout.getvalue())["reason"])

    def test_the_two_modes_are_mutually_exclusive(self):
        with self.assertRaises(SystemExit):
            main(["run", "--state", str(self.state_path),
                  "--synthetic-backend", "--mt5-broker"])

    def test_a_run_without_an_owner_token_is_refused(self):
        previous = os.environ.pop("VSIGNAL_LOCAL_GOLD_OWNER_TOKEN", None)
        try:
            code = main(["run", "--state", str(self.state_path), "--synthetic-backend"])
        finally:
            if previous is not None:
                os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = previous
        self.assertEqual(code, 2)

    def test_status_reports_a_stopped_scheduler(self):
        self.assertEqual(main(["status", "--state", str(self.state_path)]), 0)

    def test_stop_signals_nobody_when_no_scheduler_holds_the_state(self):
        self.assertEqual(main(["stop", "--state", str(self.state_path)]), 0)

    def test_the_launchd_plist_supervises_the_run_command(self):
        plist = subprocess.run(
            [sys.executable, "-B", "-m", "mt5.local_gold_scheduler", "launchd",
             "--state", str(self.state_path), "--python", sys.executable,
             "--directory", str(self.directory), "--log", str(self.directory / "sched")],
            capture_output=True, text=True, check=True,
            env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[2])},
        ).stdout
        self.assertIn("<key>KeepAlive</key>", plist)
        self.assertIn("mt5.local_gold_scheduler", plist)
        self.assertIn("<string>run</string>", plist)
        self.assertIn(str(self.state_path), plist)

    # ---------------------------------------------------- PM finding 3: Stop

    def test_stop_refuses_a_held_lock_whose_recorded_pid_is_obsolete(self):
        """The lock may belong to a scheduler that has not written its pid yet.

        A restarted instance holds the lock while the document still names the
        process it replaced. Signalling the recorded pid would then signal
        whatever now owns that number, which may be any process on the machine.
        """
        obsolete = 999_999
        with SingleInstance(self.state_path) as holder:
            state = State(self.state_path, ("M15",))
            state.document.update(
                pid=obsolete, health="RUNNING", reason="",
                heartbeat_utc=NOW.isoformat(),
                heartbeat_expires_utc=(NOW + timedelta(hours=1)).isoformat(),
            )
            state.save()
            self.assertTrue(SingleInstance.held(self.state_path))
            self.assertEqual(holder.pid, os.getpid())

            with mock.patch("mt5.local_gold_scheduler.os.kill") as kill:
                code = main(["stop", "--state", str(self.state_path)])

        self.assertEqual(code, 2)
        kill.assert_not_called()  # no process, related or not, was signalled

    def test_stop_signals_the_verified_lock_holder(self):
        with SingleInstance(self.state_path):
            state = State(self.state_path, ("M15",))
            state.document.update(
                pid=os.getpid(), health="RUNNING", reason="",
                heartbeat_utc=NOW.isoformat(),
                heartbeat_expires_utc=(NOW + timedelta(hours=1)).isoformat(),
            )
            state.save()

            with mock.patch("mt5.local_gold_scheduler.os.kill") as kill:
                code = main(["stop", "--state", str(self.state_path)])

        self.assertEqual(code, 0)
        kill.assert_called_once_with(os.getpid(), signal.SIGTERM)

    def test_stop_refuses_a_held_lock_with_no_recorded_pid(self):
        with SingleInstance(self.state_path):
            with mock.patch("mt5.local_gold_scheduler.os.kill") as kill:
                code = main(["stop", "--state", str(self.state_path)])

        self.assertEqual(code, 2)
        kill.assert_not_called()

    def test_stop_signals_nobody_when_the_lock_is_free(self):
        state = State(self.state_path, ("M15",))
        state.document.update(pid=999_999, health="RUNNING")
        state.save()

        with mock.patch("mt5.local_gold_scheduler.os.kill") as kill:
            code = main(["stop", "--state", str(self.state_path)])

        self.assertEqual(code, 0)
        kill.assert_not_called()

    def test_the_lock_file_names_its_holder_and_only_while_it_is_held(self):
        self.assertEqual(SingleInstance.inspect(self.state_path), (False, None))
        with SingleInstance(self.state_path):
            self.assertEqual(SingleInstance.inspect(self.state_path), (True, os.getpid()))
        held, pid = SingleInstance.inspect(self.state_path)
        self.assertFalse(held)
        self.assertIsNone(pid)

    def test_a_relative_policy_path_is_refused(self):
        os.environ["VSIGNAL_LOCAL_GOLD_OWNER_TOKEN"] = OWNER_TOKEN
        code = main([
            "run", "--state", str(self.state_path), "--synthetic-backend",
            "--policy", "M15=relative.json", "--ticks", "1",
        ])
        self.assertEqual(code, 2)


class StateDirectoryCompatibilityTest(unittest.TestCase):
    def test_posix_state_save_keeps_accepted_symlinked_directory_behavior(self):
        with tempfile.TemporaryDirectory() as root:
            real = Path(root) / "real"
            real.mkdir(mode=0o700)
            (Path(root) / "link").symlink_to(real, target_is_directory=True)
            state = State(Path(root) / "link" / "agent-state.json", ("M15",))
            state.save()
            self.assertTrue((real / "agent-state.json").is_file())

    def test_host_modules_import_with_the_repository_root_alone(self):
        root = Path(__file__).resolve().parents[2]
        code = ("import sys, mt5.local_gold_scheduler, mt5.local_gold_bridge, "
                "mt5.vsignal_agent, mt5.account_export; "
                "sys.exit(any(m == 'app' or m.startswith('app.') for m in sys.modules))")
        with tempfile.TemporaryDirectory() as elsewhere:
            subprocess.run([sys.executable, "-c", code], check=True, cwd=elsewhere,
                           env={"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(root)})

if __name__ == "__main__":
    unittest.main()
