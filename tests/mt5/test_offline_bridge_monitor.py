"""MVP2-B: the bridge monitor loop, offline and fixture-driven.

Nothing here touches a terminal, a broker, a provider or the network: the
clock, the sleeper, the challenge issuer, the submission and the failure report
are all injected, and the runs that leave them out prove nothing is sent. No
test depends on wall-clock timing.

The observer is never executed — it is reviewed source behind G1 and G2 — so
these tests stand in for it by publishing files on the schedule a 5 second
timer would, including after the bridge has already started polling.
"""

import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mt5.local_gold_bridge import (
    CHALLENGE_FILE,
    INVALID_SNAPSHOT,
    MAX_POLL_ATTEMPTS,
    SESSION_CLOSED,
    SOURCE_UNAVAILABLE,
    Bounds,
    monitor,
    rotate_challenge,
    silent_state,
    window_open,
)

NOW = datetime(2026, 10, 29, 10, 50, 29, tzinfo=UTC)  # a Thursday
TICK = 1793271029990
BAR = "2026.10.29 10:30:00"
RUNNING = "2026.10.29 10:45:00"
BARS = [datetime(2026, 10, 29, 10, 30) + timedelta(minutes=15 * step) for step in range(8)]
WEEKDAYS = {day: [[0, 86400]] for day in ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY")}


def snapshot_text(*, tick=TICK, challenge=None, bar=BAR, running=RUNNING, **changes):
    fields = {
        "account_mode": "DEMO", "server": "Monex-Demo", "symbol": "XAUUSD.m",
        "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
        "quote_freshness": "UNVERIFIED", "tick_time_server": "2026.10.29 10:50:29",
        "tick_time_msc_raw": str(tick), "bid": "4027.91", "ask": "4028.11",
        "digits": "2", "point": "0.01", "tick_size": "0.01", "tick_value": "1",
        "contract_size": "100", "volume_min": "0.01", "volume_step": "0.01",
        "spread_mode": "FLOATING", "spread_points": "20", "stops_level_points": "0",
        "freeze_level_points": "0", "chart_price_basis": "BID", "profit_currency": "USD",
        "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
        "session.THURSDAY.0": "0,86400",
        "M15.closed_open_server": bar,
        "M15.open": "4029.18", "M15.high": "4031.15", "M15.low": "4027.36",
        "M15.close": "4027.92", "M15.running_open_server": running,
        "H1.closed_open_server": "2026.10.29 09:00:00",
        "H1.open": "4024.69", "H1.high": "4035.35", "H1.low": "4024.06",
        "H1.close": "4034.74", "H1.running_open_server": "2026.10.29 10:00:00",
    }
    if challenge is not None:
        fields["capture_challenge"] = challenge
    fields.update(changes)
    return (
        "VSignal MT5-2A local broker snapshot\n"
        + "\n".join(f"{key}={value}" for key, value in fields.items())
        + "\n"
    )


class Clock:
    """A scripted host clock: one reading per window, never the wall clock."""

    def __init__(self, start=NOW, step=timedelta(minutes=15)):
        self.next = start
        self.step = step

    def __call__(self):
        now = self.next
        self.next = now + self.step
        return now


class MonitorTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def publish(self, *, tick=TICK, challenge=None, text=None, **changes):
        """What the observer would leave in the folder, already complete."""
        path = self.folder / f"VSignal_MT5_2A_XAUUSD_m_{tick}.txt"
        path.write_text(
            text if text is not None
            else snapshot_text(tick=tick, challenge=challenge, **changes)
        )
        return path

    def issuer(self, *nonces):
        supply = iter(nonces or ("a" * 32, "b" * 32, "c" * 32, "d" * 32, "e" * 32))
        return lambda: next(supply)

    def run_monitor(self, **kwargs):
        kwargs.setdefault("clock", Clock())
        kwargs.setdefault("poll_attempts", 1)
        kwargs.setdefault("sleep", lambda _seconds: None)
        return monitor(self.folder, **kwargs)

    def arriving(self, files=1, **changes):
        """An issuer that publishes files only once a challenge has been asked for.

        Nothing present at start-up is this run's capture, so every fixture
        file has to arrive after its window's nonce exists.
        """
        state = {"index": 0}

        def issue():
            index = state["index"]
            state["index"] += 1
            nonce = chr(ord("a") + index) * 32
            if index == 0:
                for step in range(files):
                    self.publish(
                        tick=TICK + step,
                        **({"challenge": nonce} | changes),
                    )
            return nonce

        return issue

    def observer(self, bars=None):
        """An observer that answers each issued nonce with the next candle.

        This is what the reviewed EA would do on its 5 second timer: it only
        publishes a snapshot once a capture has been requested, and it echoes
        the nonce it found. The bar advances one M15 candle per window.
        """
        state = {"index": 0}

        def issue():
            index = state["index"]
            state["index"] += 1
            nonce = chr(ord("a") + index) * 32
            bar = (bars or BARS)[index]
            self.publish(
                tick=TICK + 900_000 * index,
                challenge=nonce,
                bar=bar.strftime("%Y.%m.%d %H:%M:%S"),
                running=(bar + timedelta(minutes=15)).strftime("%Y.%m.%d %H:%M:%S"),
                tick_time_server=(bar + timedelta(minutes=20)).strftime("%Y.%m.%d %H:%M:%S"),
            )
            return nonce

        return issue

    def bounds(self, **changes):
        """Fixture-injected D5 stand-ins. Approving nothing."""
        values = {
            "max_consecutive_mismatches": 2,
            "max_missed_bars": 3,
            "max_provider_calls_per_day": 4,
        }
        values.update(changes)
        return Bounds(**values)

    def details(self, report):
        return [entry["detail"] for entry in report["windows"]]


class WindowTests(MonitorTestCase):
    def test_the_window_is_a_host_slot_and_must_be_utc(self):
        self.assertEqual(window_open(NOW), datetime(2026, 10, 29, 10, 45, tzinfo=UTC))
        for bad in (NOW.replace(tzinfo=None), datetime(2026, 10, 29, 10, 50)):
            with self.assertRaises(ValueError):
                window_open(bad)

    def test_a_bound_snapshot_is_observed_and_nothing_is_sent(self):
        report = self.run_monitor(windows=2, issue=self.arriving())

        self.assertEqual(report["observed"], 1)
        self.assertEqual(report["states"], ["OBSERVED", SOURCE_UNAVAILABLE])
        self.assertEqual(report["provider_calls"], {})
        self.assertFalse(report["bounds_enforced"])
        self.assertIsNone(report["stop_reason"])

    def test_the_window_and_poll_counts_are_fixture_bounded(self):
        for bad in (0, -1, 1000, 1.0, "2"):
            with self.assertRaises(ValueError):
                monitor(self.folder, windows=bad, clock=Clock())
        for bad in (0, -1, MAX_POLL_ATTEMPTS + 1, 1.5):
            with self.assertRaises(ValueError):
                monitor(self.folder, windows=1, clock=Clock(), poll_attempts=bad)


class WindowPacingTests(MonitorTestCase):
    """One cycle and one challenge per distinct M15 window."""

    def test_candle_wait_is_outside_the_120_second_observation(self):
        state = {"now": datetime(2026, 10, 29, 10, 45, 5, tzinfo=UTC), "nonce": None}
        boundary = datetime(2026, 10, 29, 11, tzinfo=UTC)

        def sleep(seconds):
            state["now"] += timedelta(seconds=seconds)
            if state["nonce"] and state["now"] >= boundary:
                self.publish(challenge=state["nonce"])

        def issue():
            self.assertEqual(state["now"], boundary - timedelta(seconds=60))
            state["nonce"] = "a" * 32
            return state["nonce"]

        posted = []
        report = monitor(
            self.folder, windows=1, clock=lambda: state["now"], sleep=sleep,
            issue=issue, host_clock=lambda: state["now"],
            monotonic=lambda: int(state["now"].timestamp() * 1_000_000_000),
            arm_margin_seconds=60, poll_attempts=30,
            submit=lambda evidence: posted.append(evidence) or {"verification": "VERIFIED"},
            bounds=self.bounds(),
        )
        self.assertEqual(report["observed"], 1)
        self.assertLessEqual(
            datetime.fromisoformat(posted[0]["host_observed_after_utc"])
            - datetime.fromisoformat(posted[0]["host_observed_before_utc"]),
            timedelta(seconds=120),
        )

    def test_an_early_capture_does_not_buy_a_second_cycle_in_the_same_window(self):
        # A real host clock: it ticks, but it does not leave the 15 minute slot.
        minutes = {"elapsed": 0}

        def clock():
            minutes["elapsed"] += 1
            return NOW + timedelta(minutes=minutes["elapsed"])

        report = monitor(
            self.folder,
            windows=2,
            clock=clock,
            poll_attempts=3,
            sleep=lambda _seconds: None,
            issue=self.arriving(),
        )

        self.assertEqual(report["observed"], 1)
        self.assertEqual(report["states"], ["OBSERVED"])  # no second cycle
        self.assertEqual(report["stop_reason"], "WINDOW_NOT_ADVANCED")

    def test_a_non_advancing_clock_waits_boundedly_and_never_busy_loops(self):
        slept = []

        report = monitor(
            self.folder,
            windows=3,
            clock=lambda: NOW,  # frozen: the slot never changes
            poll_attempts=4,
            sleep=lambda seconds: slept.append(seconds),
            issue=self.arriving(),
        )

        self.assertEqual(report["stop_reason"], "WINDOW_NOT_ADVANCED")
        self.assertEqual(report["observed"], 1)
        # Every wait slept once: bounded attempts, no spin.
        self.assertEqual(len(slept), 4)
        self.assertTrue(all(seconds > 0 for seconds in slept))

    def test_a_clock_that_crosses_the_boundary_gets_its_next_cycle(self):
        readings = iter([
            NOW,                            # 10:45 slot
            NOW + timedelta(minutes=2),     # still 10:45
            NOW + timedelta(minutes=12),    # 11:00 slot
        ])

        report = monitor(
            self.folder,
            windows=2,
            clock=lambda: next(readings),
            poll_attempts=3,
            sleep=lambda _seconds: None,
            issue=self.observer(),
        )

        self.assertEqual(report["observed"], 2)
        self.assertEqual(
            [entry["window_utc"] for entry in report["windows"]],
            ["2026-10-29T10:45:00+00:00", "2026-10-29T11:00:00+00:00"],
        )
        self.assertIsNone(report["stop_reason"])


class PreExistingFileTests(MonitorTestCase):
    """A leftover file is never this run's capture and never cuts its wait."""

    def test_old_files_are_baselined_and_a_late_capture_still_arrives(self):
        self.publish(tick=TICK - 2, challenge="old" + "a" * 29)  # an earlier run's
        self.publish(tick=TICK - 1)                              # a manual capture

        attempts = []

        def observer_tick(_seconds):
            attempts.append(len(attempts))
            if len(attempts) == 2:
                self.publish(challenge="a" * 32)

        report = self.run_monitor(
            windows=1, issue=self.issuer(), poll_attempts=4, sleep=observer_tick
        )

        self.assertEqual(report["observed"], 1)
        self.assertEqual(report["states"], ["OBSERVED"])  # the old files are not gaps
        self.assertEqual(len(attempts), 2)

    def test_a_restart_over_the_same_folder_ignores_what_it_left_behind(self):
        first = self.run_monitor(windows=1, issue=self.arriving())
        self.assertEqual(first["observed"], 1)
        (self.folder / CHALLENGE_FILE).unlink()  # the bridge stopped; its nonce is gone

        second = self.run_monitor(
            windows=1,
            issue=self.issuer("f" * 32),
            poll_attempts=2,
            sleep=lambda _s: self.publish(
                tick=TICK + 900_000,
                challenge="f" * 32,
                bar="2026.10.29 10:45:00",
                running="2026.10.29 11:00:00",
                tick_time_server="2026.10.29 11:05:00",
            ),
        )

        self.assertEqual(second["observed"], 1)
        self.assertEqual(second["last_bar_server"], "2026-10-29T10:45:00")

    def test_an_unbindable_file_does_not_end_the_wait_for_the_real_one(self):
        attempts = []

        def observer_tick(_seconds):
            attempts.append(len(attempts))
            if len(attempts) == 1:
                self.publish(tick=TICK + 1)  # unchallenged, mid-window
            if len(attempts) == 3:
                self.publish(tick=TICK + 2, challenge="a" * 32)

        report = self.run_monitor(
            windows=1, issue=self.issuer(), poll_attempts=5, sleep=observer_tick
        )

        self.assertEqual(report["observed"], 1)
        self.assertEqual(report["states"], [INVALID_SNAPSHOT, "OBSERVED"])
        self.assertEqual(self.details(report), ["UNCHALLENGED", None])

    def test_a_foreign_identity_arriving_mid_wait_still_fails_closed(self):
        def observer_tick(_seconds):
            self.publish(tick=TICK + 1, challenge="a" * 32, server="Other-Demo")

        report = self.run_monitor(
            windows=2, issue=self.issuer(), poll_attempts=3, sleep=observer_tick
        )

        self.assertEqual(report["stop_reason"], "IDENTITY")
        self.assertEqual(self.details(report), ["FOREIGN_IDENTITY"])


class ExpectedCandleTests(MonitorTestCase):
    """Refusing a future or cross-window bar without inferring an offset."""

    def published(self, bar, running):
        def issue():
            self.publish(
                challenge="a" * 32, bar=bar, running=running,
                tick_time_server=running,
            )
            return "a" * 32

        return issue

    def test_a_future_bar_with_the_current_nonce_is_refused(self):
        report = self.run_monitor(
            windows=1,
            issue=self.published("2026.10.29 11:30:00", "2026.10.29 11:45:00"),
            expected=lambda: BARS[0],  # the fixture says which candle it wants
        )

        self.assertEqual(report["states"], [INVALID_SNAPSHOT])
        self.assertEqual(self.details(report), ["CANDLE_MISMATCH"])
        self.assertIsNone(report["last_bar_server"])

    def test_the_expected_candle_is_accepted(self):
        report = self.run_monitor(
            windows=1,
            issue=self.published(BAR, RUNNING),
            expected=lambda: BARS[0],
        )

        self.assertEqual(report["states"], ["OBSERVED"])

    def test_without_an_expected_candle_nothing_is_mapped_to_broker_time(self):
        # No offset, no calendar: a bar the fixture has not pinned is judged
        # only against the last accepted one.
        report = self.run_monitor(
            windows=1,
            issue=self.published("2026.10.29 11:30:00", "2026.10.29 11:45:00"),
        )

        self.assertEqual(report["states"], ["OBSERVED"])

    def test_session_silence_is_unchanged_when_a_candle_is_expected(self):
        report = self.run_monitor(
            windows=1,
            issue=self.issuer(),
            expected=lambda: BARS[0],
            calendar={"SATURDAY": [[0, 86400]]},
            offset_seconds=0,
        )

        self.assertEqual(report["states"], [SESSION_CLOSED])


class PublicationTimingTests(MonitorTestCase):
    def test_the_bridge_polls_boundedly_and_catches_a_late_publication(self):
        attempts = []

        def observer_tick(_seconds):
            # The observer publishes on its own timer, after the bridge has
            # issued the nonce and started looking.
            attempts.append(len(attempts))
            if len(attempts) == 3:
                self.publish(challenge="a" * 32)

        report = self.run_monitor(
            windows=1, issue=self.issuer(), poll_attempts=5, sleep=observer_tick
        )

        self.assertEqual(report["observed"], 1)
        self.assertEqual(len(attempts), 3)

    def test_a_publication_after_the_poll_runs_out_is_a_gap_not_an_observation(self):
        def observer_tick(_seconds):
            self.publish(challenge="a" * 32)  # one attempt too late

        report = self.run_monitor(
            windows=1, issue=self.issuer(), poll_attempts=1, sleep=observer_tick
        )

        self.assertEqual(report["states"], [SOURCE_UNAVAILABLE])
        self.assertEqual(self.details(report), ["NO_SNAPSHOT"])

    def test_a_snapshot_published_against_the_previous_nonce_is_refused(self):
        windows = []

        def observer_tick(_seconds):
            # The observer read the folder a window late, so what it publishes
            # echoes a nonce that has already been rotated away.
            if len(windows) == 2:
                self.publish(challenge="a" * 32)

        def issue():
            windows.append(len(windows))
            return chr(ord("a") + len(windows) - 1) * 32

        report = self.run_monitor(
            windows=2, issue=issue, poll_attempts=2, sleep=observer_tick
        )

        self.assertEqual(report["observed"], 0)
        self.assertEqual(self.details(report), ["NO_SNAPSHOT", "CHALLENGE_MISMATCH"])

    def test_the_nonce_is_published_before_the_first_look(self):
        seen = []

        def issue():
            seen.append("issued")
            return "a" * 32

        def observer_tick(_seconds):
            seen.append((self.folder / CHALLENGE_FILE).read_text())

        self.run_monitor(windows=1, issue=issue, poll_attempts=2, sleep=observer_tick)

        self.assertEqual(seen, ["issued", "a" * 32])


class ChallengeTests(MonitorTestCase):
    def test_an_unchallenged_snapshot_is_never_accepted(self):
        report = self.run_monitor(windows=1, issue=self.arriving(challenge=None))

        self.assertEqual(report["states"], [INVALID_SNAPSHOT])
        self.assertEqual(self.details(report), ["UNCHALLENGED"])
        self.assertEqual(report["observed"], 0)

    def test_without_a_challenge_source_nothing_can_be_bound_or_accepted(self):
        report = self.run_monitor(
            windows=1,
            poll_attempts=2,
            sleep=lambda _s: self.publish(challenge="a" * 32),
        )

        self.assertEqual(self.details(report), ["CHALLENGE_MISMATCH"])
        self.assertEqual(report["observed"], 0)

    def test_the_challenge_rolls_once_per_window(self):
        self.run_monitor(windows=2, issue=self.arriving())

        self.assertEqual((self.folder / CHALLENGE_FILE).read_text(), "b" * 32)

    def test_a_challenge_file_another_writer_replaced_is_never_deleted(self):
        rotate_challenge(self.folder, "a" * 32, None)
        (self.folder / CHALLENGE_FILE).write_text("deadbeef" * 4)

        with self.assertRaises(ValueError):
            rotate_challenge(self.folder, "b" * 32, "a" * 32)
        self.assertEqual((self.folder / CHALLENGE_FILE).read_text(), "deadbeef" * 4)
        # And the loop fails closed rather than observing an unbindable capture.
        with self.assertRaises((OSError, ValueError)):
            self.run_monitor(windows=2, issue=self.issuer())

    def test_rotation_refuses_an_invalid_nonce(self):
        for bad in ("", "nothex" * 6, "a" * 31):
            with self.assertRaises(ValueError):
                rotate_challenge(self.folder, bad, None)


class BarIdentityTests(MonitorTestCase):
    def published(self, plan):
        """An observer that publishes exactly the files the plan describes."""
        steps = iter(plan)

        def issue():
            nonce, tick, bar, running, seen = next(steps)
            self.publish(
                tick=tick, challenge=nonce, bar=bar, running=running,
                tick_time_server=seen,
            )
            return nonce

        return issue

    def test_a_second_tick_file_for_the_same_bar_is_refused(self):
        # Two ticks inside one candle, each bound to its own fresh nonce: the
        # second is still the same bar, so it is not a second observation.
        issue = self.published([
            ("a" * 32, TICK, BAR, RUNNING, "2026.10.29 10:50:29"),
            ("b" * 32, TICK + 5, BAR, RUNNING, "2026.10.29 10:50:31"),
        ])

        report = self.run_monitor(windows=2, issue=issue)

        self.assertEqual(report["observed"], 1)
        self.assertEqual(self.details(report), [None, "REPLAYED_BAR"])

    def test_a_stale_bar_from_an_earlier_window_is_refused(self):
        issue = self.published([
            ("a" * 32, TICK, BAR, RUNNING, "2026.10.29 10:50:29"),
            ("b" * 32, TICK + 5, "2026.10.29 10:15:00", "2026.10.29 10:30:00",
             "2026.10.29 10:35:00"),
        ])

        report = self.run_monitor(windows=2, issue=issue)

        self.assertEqual(self.details(report), [None, "REPLAYED_BAR"])
        self.assertEqual(report["last_bar_server"], "2026-10-29T10:30:00")

    def test_a_forward_bar_is_accepted_and_recorded(self):
        report = self.run_monitor(windows=2, issue=self.observer())

        self.assertEqual(report["states"], ["OBSERVED", "OBSERVED"])
        self.assertEqual(report["last_bar_server"], "2026-10-29T10:45:00")

    def test_identity_judgement_never_needs_a_utc_offset(self):
        # Both bars are raw broker times and are only ever compared with each
        # other: nothing in the bridge converts either to UTC.
        report = self.run_monitor(windows=1, issue=self.observer())

        self.assertEqual(report["last_bar_server"], "2026-10-29T10:30:00")
        self.assertIsNone(report["windows"][0]["detail"])


class ProvenanceTests(MonitorTestCase):
    def test_a_malformed_snapshot_is_invalid_and_the_run_recovers(self):
        reported = []

        report = self.run_monitor(
            windows=2,
            issue=self.arriving(challenge=None, text="not a snapshot at all\n"),
            report=reported.append,
        )

        self.assertEqual(report["states"], [INVALID_SNAPSHOT, SOURCE_UNAVAILABLE])
        self.assertEqual(self.details(report), ["UNPARSEABLE", "NO_SNAPSHOT"])
        self.assertEqual(reported, [INVALID_SNAPSHOT, SOURCE_UNAVAILABLE])
        self.assertIsNone(report["stop_reason"])

    def test_a_foreign_identity_stops_the_run_at_once(self):
        for change in ({"server": "Other-Demo"}, {"symbol": "XAUUSD"}, {"account_mode": "REAL"}):
            with self.subTest(**change):
                self.folder = Path(tempfile.mkdtemp(dir=self._tmp.name))
                report = self.run_monitor(
                    windows=3, issue=self.arriving(**change)
                )

                self.assertEqual(report["stop_reason"], "IDENTITY")
                self.assertEqual(self.details(report), ["FOREIGN_IDENTITY"])

    def test_a_merely_malformed_snapshot_is_not_reported_as_another_broker(self):
        report = self.run_monitor(
            windows=1,
            issue=self.arriving(challenge=None, text="not a snapshot at all\n"),
        )

        self.assertIsNone(report["stop_reason"])
        self.assertEqual(self.details(report), ["UNPARSEABLE"])

    def test_a_filename_that_does_not_match_its_tick_is_invalid(self):
        def issue():
            (self.folder / "VSignal_MT5_2A_XAUUSD_m_1.txt").write_text(
                snapshot_text(challenge="a" * 32)
            )
            return "a" * 32

        report = self.run_monitor(windows=1, issue=issue)

        self.assertEqual(self.details(report), ["UNPARSEABLE"])


class SilenceTests(MonitorTestCase):
    def test_silence_is_never_a_closure_without_an_approved_calendar_and_offset(self):
        opened = window_open(NOW)
        # D4 and G3 are both pending, so neither input exists in reality.
        self.assertEqual(silent_state(opened, None, None), SOURCE_UNAVAILABLE)
        self.assertEqual(silent_state(opened, WEEKDAYS, None), SOURCE_UNAVAILABLE)
        self.assertEqual(silent_state(opened, None, 0), SOURCE_UNAVAILABLE)
        self.assertEqual(silent_state(opened, {}, 0), SOURCE_UNAVAILABLE)

    def test_a_fixture_calendar_and_offset_can_tell_closed_from_an_outage(self):
        opened = window_open(NOW)
        self.assertEqual(silent_state(opened, WEEKDAYS, 0), SOURCE_UNAVAILABLE)
        self.assertEqual(silent_state(opened, {"SATURDAY": [[0, 86400]]}, 0), SESSION_CLOSED)
        # A range running past midnight still covers the window it reaches.
        self.assertEqual(silent_state(opened, {"WEDNESDAY": [[0, 126000]]}, 0),
                         SOURCE_UNAVAILABLE)

    def test_a_closed_session_is_silence_not_a_gap_and_is_never_reported(self):
        reported = []

        report = self.run_monitor(
            windows=2,
            report=reported.append,
            calendar={"SATURDAY": [[0, 86400]]},
            offset_seconds=0,
        )

        self.assertEqual(report["states"], [SESSION_CLOSED, SESSION_CLOSED])
        self.assertEqual(report["gaps"], [])
        self.assertEqual(reported, [])

    def test_an_outage_is_accounted_and_reported(self):
        reported = []

        report = self.run_monitor(windows=2, report=reported.append)

        self.assertEqual(reported, [SOURCE_UNAVAILABLE, SOURCE_UNAVAILABLE])
        self.assertEqual([gap["state"] for gap in report["gaps"]],
                         [SOURCE_UNAVAILABLE, SOURCE_UNAVAILABLE])


class BackpressureTests(MonitorTestCase):
    def test_the_newest_unconsumed_bar_wins_and_older_ones_become_gaps(self):
        report = self.run_monitor(windows=1, issue=self.arriving(files=3))

        self.assertEqual(report["observed"], 1)
        self.assertEqual(report["states"][:2], ["BACKPRESSURE_SKIP", "BACKPRESSURE_SKIP"])
        self.assertEqual(report["states"][-1], "OBSERVED")

    def test_a_skipped_bar_is_never_back_filled_later(self):
        report = self.run_monitor(windows=3, issue=self.arriving(files=2))

        self.assertEqual(report["observed"], 1)
        self.assertEqual(
            report["states"],
            ["BACKPRESSURE_SKIP", "OBSERVED", SOURCE_UNAVAILABLE, SOURCE_UNAVAILABLE],
        )


class BoundsTests(MonitorTestCase):
    def test_bounds_have_no_defaults_and_refuse_anything_but_positive_integers(self):
        for bad in (
            {"max_missed_bars": 0},
            {"max_missed_bars": -1},
            {"max_consecutive_mismatches": 1.5},
            {"max_provider_calls_per_day": True},
            {"max_provider_calls_per_day": "4"},
        ):
            with self.assertRaises(ValueError):
                self.bounds(**bad)
        with self.assertRaises(TypeError):
            Bounds(max_consecutive_mismatches=1)  # no field has a default

    def test_submitting_without_approved_bounds_is_refused(self):
        with self.assertRaises(ValueError):
            self.run_monitor(windows=1, submit=lambda _payload: {})

    def test_without_bounds_the_self_stop_rules_are_inert(self):
        report = self.run_monitor(windows=5)

        self.assertEqual(len(report["gaps"]), 5)
        self.assertIsNone(report["stop_reason"])
        self.assertFalse(report["bounds_enforced"])

    def test_missed_bars_self_stop_at_the_injected_bound(self):
        report = self.run_monitor(windows=5, bounds=self.bounds(max_missed_bars=2))

        self.assertEqual(report["stop_reason"], "MAX_MISSED_BARS")
        self.assertEqual(len(report["gaps"]), 2)


class SubmissionTests(MonitorTestCase):
    def test_a_verified_verdict_is_one_submission_and_no_provider_call(self):
        """Posting evidence to the owner's own engine is not a provider call."""
        report = self.run_monitor(
            windows=1,
            issue=self.observer(),
            submit=lambda _payload: {"verification": "VERIFIED"},
            bounds=self.bounds(),
        )

        self.assertEqual(report["observed"], 1)
        self.assertEqual(sum(report["submissions"].values()), 1)
        self.assertEqual(report["provider_calls"], {})

    def test_a_mismatch_streak_self_stops_and_only_verified_clears_it(self):
        verdicts = iter(["MISMATCH", "VERIFIED", "MISMATCH"])

        report = self.run_monitor(
            windows=3,
            issue=self.observer(),
            submit=lambda _payload: {"verification": next(verdicts)},
            bounds=self.bounds(max_consecutive_mismatches=2, max_missed_bars=99,
                               max_provider_calls_per_day=99),
        )

        # The verified bar in between resets the streak, so three windows end
        # with one mismatch outstanding and no self-stop.
        self.assertIsNone(report["stop_reason"])
        self.assertEqual(report["consecutive_mismatches"], 1)
        self.assertEqual(self.details(report), ["MISMATCH", None, "MISMATCH"])

    def test_two_mismatches_in_a_row_self_stop(self):
        report = self.run_monitor(
            windows=2,
            issue=self.observer(),
            submit=lambda _payload: {"verification": "MISMATCH"},
            bounds=self.bounds(max_consecutive_mismatches=2, max_missed_bars=99,
                               max_provider_calls_per_day=99),
        )

        self.assertEqual(report["stop_reason"], "MAX_CONSECUTIVE_MISMATCHES")
        self.assertEqual(report["consecutive_mismatches"], 2)

    def test_a_stale_verdict_is_unusable_but_not_a_mismatch(self):
        verdicts = iter(["STALE", "UNAVAILABLE"])

        report = self.run_monitor(
            windows=2,
            issue=self.observer(),
            submit=lambda _payload: {"verification": next(verdicts)},
            bounds=self.bounds(max_consecutive_mismatches=1, max_missed_bars=99,
                               max_provider_calls_per_day=99),
        )

        self.assertEqual(report["states"], ["UNUSABLE", "UNUSABLE"])
        self.assertEqual(self.details(report), ["STALE", "UNAVAILABLE"])
        self.assertEqual(report["consecutive_mismatches"], 0)
        self.assertIsNone(report["stop_reason"])  # a stale bar is not a mismatch
        self.assertEqual(len(report["gaps"]), 2)  # but it is still an unusable bar

    def test_an_empty_or_shapeless_response_is_unusable_not_verified(self):
        responses = iter([{}, {"verification": None}])

        report = self.run_monitor(
            windows=2,
            issue=self.observer(),
            submit=lambda _payload: next(responses),
            bounds=self.bounds(max_missed_bars=99, max_provider_calls_per_day=99),
        )

        self.assertEqual(report["observed"], 0)
        self.assertEqual(self.details(report), ["UNKNOWN", "UNKNOWN"])

    def test_a_failed_submission_is_recovered_from_and_counts_as_a_gap(self):
        attempts = []

        def submit(payload):
            attempts.append(payload["tick_time_msc_raw"])
            if len(attempts) < 3:
                raise OSError("loopback refused")
            return {"verification": "VERIFIED"}

        report = self.run_monitor(
            windows=3,
            issue=self.observer(),
            submit=submit,
            bounds=self.bounds(max_missed_bars=99, max_provider_calls_per_day=99),
        )

        self.assertEqual(len(attempts), 3)
        self.assertEqual(self.details(report), ["SUBMIT_FAILED", "SUBMIT_FAILED", None])
        self.assertEqual(report["observed"], 1)
        self.assertIsNone(report["stop_reason"])

    def test_repeated_submission_failures_reach_the_missed_bar_bound(self):
        def submit(_payload):
            raise OSError("loopback refused")

        report = self.run_monitor(
            windows=3,
            issue=self.observer(),
            submit=submit,
            bounds=self.bounds(max_missed_bars=2, max_provider_calls_per_day=99),
        )

        self.assertEqual(report["stop_reason"], "MAX_MISSED_BARS")
        self.assertEqual(len(report["gaps"]), 2)

    def test_the_provider_budget_is_never_spent_by_monitoring(self):
        """D5: broker-first monitoring makes no provider call, so a budget of
        one does not stop a run that submits a candle in every window.

        The two are accounted separately on purpose. Submissions stay bounded
        by this run's own window count, by its timeframe, and by the one
        accepted candle per window that `last_bar` already enforces.
        """
        report = self.run_monitor(
            windows=3,
            issue=self.observer(),
            submit=lambda _payload: {"verification": "VERIFIED"},
            bounds=self.bounds(max_provider_calls_per_day=1, max_missed_bars=99),
        )

        self.assertIsNone(report["stop_reason"])
        self.assertEqual(report["provider_calls"], {})
        self.assertEqual(sum(report["submissions"].values()), report["observed"])

    def test_a_missing_challenge_mid_run_stops_the_submissions(self):
        publish = self.observer()
        posted = []
        issued = []

        def issue():
            issued.append(len(issued))
            if len(issued) > 1:
                # Whatever makes a nonce unavailable — a hijacked file, no
                # writable folder — the window never looks for a capture.
                raise OSError("no capture challenge could be issued")
            return publish()

        with self.assertRaises(OSError):
            self.run_monitor(
                windows=2,
                issue=issue,
                submit=lambda payload: posted.append(payload) or {"verification": "VERIFIED"},
                bounds=self.bounds(max_missed_bars=99, max_provider_calls_per_day=99),
            )

        # The first window submitted; the second never got a nonce, so it never
        # looked for, accepted or submitted a snapshot.
        self.assertEqual(len(posted), 1)


if __name__ == "__main__":
    unittest.main()
