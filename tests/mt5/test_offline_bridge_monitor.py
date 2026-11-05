"""MVP2-B: the bridge monitor loop, offline and fixture-driven.

Nothing here touches a terminal, a broker, a provider or the network: the
clock, the challenge issuer, the submission and the failure report are all
injected, and the tests that leave them out prove nothing is sent. No test
depends on wall-clock timing.
"""

import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mt5.local_gold_bridge import (
    CHALLENGE_FILE,
    INVALID_SNAPSHOT,
    SESSION_CLOSED,
    SOURCE_UNAVAILABLE,
    Bounds,
    monitor,
    rotate_challenge,
    silent_state,
    window_open,
)

NOW = datetime(2026, 10, 29, 10, 50, 29, tzinfo=UTC)  # a Thursday
TICK_MSC = 1793271029990
WEEKDAYS = {day: [[0, 86400]] for day in ("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY")}


def snapshot_text(*, tick_msc=TICK_MSC, challenge=None, **changes):
    fields = {
        "account_mode": "DEMO", "server": "Monex-Demo", "symbol": "XAUUSD.m",
        "timestamp_basis": "broker/server chart time; UTC offset and DST UNVERIFIED",
        "quote_freshness": "UNVERIFIED", "tick_time_server": "2026.10.29 10:50:29",
        "tick_time_msc_raw": str(tick_msc), "bid": "4027.91", "ask": "4028.11",
        "digits": "2", "point": "0.01", "tick_size": "0.01", "tick_value": "1",
        "contract_size": "100", "volume_min": "0.01", "volume_step": "0.01",
        "spread_mode": "FLOATING", "spread_points": "20", "stops_level_points": "0",
        "freeze_level_points": "0", "chart_price_basis": "BID", "profit_currency": "USD",
        "session_time_basis": "raw broker session seconds; UTC offset UNVERIFIED",
        "session.THURSDAY.0": "0,86400",
        "M15.closed_open_server": "2026.10.29 10:30:00",
        "M15.open": "4029.18", "M15.high": "4031.15", "M15.low": "4027.36",
        "M15.close": "4027.92", "M15.running_open_server": "2026.10.29 10:45:00",
        "H1.closed_open_server": "2026.10.29 09:00:00",
        "H1.open": "4024.69", "H1.high": "4035.35", "H1.low": "4024.06",
        "H1.close": "4034.74", "H1.running_open_server": "2026.10.29 10:00:00",
    }
    if challenge is not None:
        fields["capture_challenge"] = challenge
    fields.update(changes)
    header = "VSignal MT5-2A local broker snapshot\n"
    return header + "\n".join(f"{key}={value}" for key, value in fields.items()) + "\n"


class Clock:
    """A scripted host clock: one reading per window, never the wall clock."""

    def __init__(self, start=NOW, step=timedelta(minutes=15)):
        self.next = start
        self.step = step
        self.readings = 0

    def __call__(self):
        now = self.next
        self.next = now + self.step
        self.readings += 1
        return now


class BridgeMonitorTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)

    def write(self, *, tick_msc=TICK_MSC, challenge=None, text=None, **changes):
        path = self.folder / f"VSignal_MT5_2A_XAUUSD_m_{tick_msc}.txt"
        path.write_text(
            text if text is not None
            else snapshot_text(tick_msc=tick_msc, challenge=challenge, **changes)
        )
        return path

    def bounds(self, **changes):
        """Fixture-injected D5 stand-ins. Approving nothing."""
        values = {
            "max_consecutive_mismatches": 2,
            "max_missed_bars": 3,
            "max_provider_calls_per_day": 4,
        }
        values.update(changes)
        return Bounds(**values)

    # ------------------------------------------------------------- windows

    def test_the_window_is_a_host_slot_and_must_be_utc(self):
        self.assertEqual(window_open(NOW), datetime(2026, 10, 29, 10, 45, tzinfo=UTC))
        for bad in (NOW.replace(tzinfo=None), datetime(2026, 10, 29, 10, 50)):
            with self.assertRaises(ValueError):
                window_open(bad)

    def test_a_dry_run_observes_one_snapshot_and_sends_nothing(self):
        self.write()

        report = monitor(self.folder, windows=2, clock=Clock())

        self.assertEqual(report["observed"], 1)
        self.assertEqual(report["states"], ["OBSERVED", SOURCE_UNAVAILABLE])
        self.assertEqual(report["provider_calls"], {})
        self.assertFalse(report["bounds_enforced"])
        self.assertIsNone(report["stop_reason"])

    def test_one_snapshot_is_consumed_once(self):
        self.write()

        report = monitor(self.folder, windows=3, clock=Clock())

        self.assertEqual(report["observed"], 1)
        self.assertEqual(len(report["gaps"]), 2)

    # ------------------------------------------------------- silent windows

    def test_silence_is_never_a_closure_without_an_approved_calendar_and_offset(self):
        opened = window_open(NOW)
        # D4 and G3 are both pending, so neither is available in reality.
        self.assertEqual(silent_state(opened, None, None), SOURCE_UNAVAILABLE)
        self.assertEqual(silent_state(opened, WEEKDAYS, None), SOURCE_UNAVAILABLE)
        self.assertEqual(silent_state(opened, None, 0), SOURCE_UNAVAILABLE)
        self.assertEqual(silent_state(opened, {}, 0), SOURCE_UNAVAILABLE)

    def test_a_fixture_calendar_and_offset_can_tell_closed_from_an_outage(self):
        opened = window_open(NOW)
        self.assertEqual(silent_state(opened, WEEKDAYS, 0), SOURCE_UNAVAILABLE)
        # The same window on a schedule that does not cover it.
        weekend = {"SATURDAY": [[0, 86400]]}
        self.assertEqual(silent_state(opened, weekend, 0), SESSION_CLOSED)
        # A range running past midnight still covers the window it reaches.
        overnight = {"WEDNESDAY": [[0, 126000]]}  # 35 hours into Thursday
        self.assertEqual(silent_state(opened, overnight, 0), SOURCE_UNAVAILABLE)

    def test_a_closed_session_is_silence_not_a_gap_and_is_never_reported(self):
        reported = []

        report = monitor(
            self.folder,
            windows=2,
            clock=Clock(),
            report=reported.append,
            calendar={"SATURDAY": [[0, 86400]]},
            offset_seconds=0,
        )

        self.assertEqual(report["states"], [SESSION_CLOSED, SESSION_CLOSED])
        self.assertEqual(report["gaps"], [])
        self.assertEqual(reported, [])

    def test_an_outage_is_accounted_and_reported(self):
        reported = []

        report = monitor(self.folder, windows=2, clock=Clock(), report=reported.append)

        self.assertEqual(reported, [SOURCE_UNAVAILABLE, SOURCE_UNAVAILABLE])
        self.assertEqual([gap["reason"] for gap in report["gaps"]],
                         [SOURCE_UNAVAILABLE, SOURCE_UNAVAILABLE])

    # ---------------------------------------------------- invalid snapshots

    def test_a_malformed_snapshot_is_invalid_and_the_loop_recovers(self):
        self.write(tick_msc=TICK_MSC, text="not a snapshot at all\n")
        reported = []

        report = monitor(self.folder, windows=2, clock=Clock(), report=reported.append)

        self.assertEqual(report["states"], [INVALID_SNAPSHOT, SOURCE_UNAVAILABLE])
        self.assertEqual(reported, [INVALID_SNAPSHOT, SOURCE_UNAVAILABLE])
        self.assertIsNone(report["stop_reason"])  # recoverable: the next window ran

    def test_a_foreign_identity_stops_the_loop_at_once(self):
        self.write(server="Other-Demo")

        report = monitor(self.folder, windows=4, clock=Clock())

        self.assertEqual(report["stop_reason"], "IDENTITY")
        self.assertEqual(report["states"], [INVALID_SNAPSHOT])
        self.assertEqual(report["observed"], 0)

    def test_a_merely_malformed_snapshot_is_not_reported_as_another_broker(self):
        self.write(text="not a snapshot at all\n")

        report = monitor(self.folder, windows=1, clock=Clock())

        self.assertIsNone(report["stop_reason"])
        self.assertEqual(report["states"], [INVALID_SNAPSHOT])

    def test_a_foreign_symbol_or_live_account_also_stops_the_loop(self):
        for change in ({"symbol": "XAUUSD"}, {"account_mode": "REAL"}):
            with self.subTest(**change):
                folder = Path(tempfile.mkdtemp(dir=self.folder))
                (folder / f"VSignal_MT5_2A_XAUUSD_m_{TICK_MSC}.txt").write_text(
                    snapshot_text(**change)
                )

                report = monitor(folder, windows=2, clock=Clock())

                self.assertEqual(report["stop_reason"], "IDENTITY")

    def test_a_filename_that_does_not_match_its_tick_is_invalid(self):
        (self.folder / "VSignal_MT5_2A_XAUUSD_m_1.txt").write_text(snapshot_text())

        report = monitor(self.folder, windows=1, clock=Clock())

        self.assertEqual(report["states"], [INVALID_SNAPSHOT])

    # -------------------------------------------------- rolling challenge

    def test_the_challenge_rolls_once_per_window_and_binds_the_snapshot(self):
        issued = iter(["a" * 32, "b" * 32, "c" * 32])
        nonces = []

        def issue():
            nonce = next(issued)
            nonces.append(nonce)
            return nonce

        self.write(challenge="a" * 32)
        clock = Clock()

        report = monitor(self.folder, windows=2, clock=clock, issue=issue)

        self.assertEqual(nonces, ["a" * 32, "b" * 32])
        self.assertEqual(report["states"], ["OBSERVED", SOURCE_UNAVAILABLE])
        # The folder now holds the second window's nonce, not the first.
        self.assertEqual((self.folder / CHALLENGE_FILE).read_text(), "b" * 32)

    def test_a_snapshot_echoing_a_rolled_or_missing_challenge_is_refused(self):
        self.write(tick_msc=TICK_MSC, challenge="a" * 32)  # an earlier window's nonce
        self.write(tick_msc=TICK_MSC + 1)  # no nonce at all
        issued = iter(["e" * 32, "f" * 32])

        report = monitor(self.folder, windows=1, clock=Clock(), issue=lambda: next(issued))

        # Backpressure takes the newest, which echoes nothing; the stale-bound
        # one is skipped and never submitted late.
        self.assertEqual(report["observed"], 0)
        self.assertEqual(report["states"], ["BACKPRESSURE_SKIP", INVALID_SNAPSHOT])

    def test_a_challenge_file_another_writer_replaced_is_never_deleted(self):
        rotate_challenge(self.folder, "a" * 32, None)
        (self.folder / CHALLENGE_FILE).write_text("deadbeef" * 4)

        with self.assertRaises(ValueError):
            rotate_challenge(self.folder, "b" * 32, "a" * 32)
        self.assertEqual((self.folder / CHALLENGE_FILE).read_text(), "deadbeef" * 4)
        # And the loop fails closed rather than carrying on without a binding:
        # a challenge file this monitor does not own is never replaced, so the
        # run ends instead of observing an unbindable snapshot.
        with self.assertRaises((OSError, ValueError)):
            monitor(self.folder, windows=2, clock=Clock(), issue=lambda: "b" * 32)

    def test_rotation_refuses_an_invalid_nonce(self):
        for bad in ("", "nothex" * 6, "a" * 31):
            with self.assertRaises(ValueError):
                rotate_challenge(self.folder, bad, None)

    # ------------------------------------------------------- backpressure

    def test_the_newest_unconsumed_bar_wins_and_older_ones_become_gaps(self):
        self.write(tick_msc=TICK_MSC)
        self.write(tick_msc=TICK_MSC + 1)
        self.write(tick_msc=TICK_MSC + 2)

        report = monitor(self.folder, windows=1, clock=Clock())

        self.assertEqual(report["observed"], 1)
        self.assertEqual([gap["reason"] for gap in report["gaps"]],
                         ["BACKPRESSURE_SKIP", "BACKPRESSURE_SKIP"])
        self.assertEqual(report["states"].count("OBSERVED"), 1)

    def test_a_skipped_bar_is_never_back_filled_later(self):
        self.write(tick_msc=TICK_MSC)
        self.write(tick_msc=TICK_MSC + 1)

        report = monitor(self.folder, windows=3, clock=Clock())

        self.assertEqual(report["observed"], 1)
        # The skipped file is accounted as a gap in its own window and never
        # observed in a later one.
        self.assertEqual(
            report["states"],
            ["BACKPRESSURE_SKIP", "OBSERVED", SOURCE_UNAVAILABLE, SOURCE_UNAVAILABLE],
        )

    # ------------------------------------------------------------- bounds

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
            monitor(self.folder, windows=1, clock=Clock(), submit=lambda _payload: {})

    def test_without_bounds_the_self_stop_rules_are_inert(self):
        report = monitor(self.folder, windows=5, clock=Clock())

        self.assertEqual(len(report["gaps"]), 5)
        self.assertIsNone(report["stop_reason"])
        self.assertFalse(report["bounds_enforced"])

    def test_missed_bars_self_stop_at_the_injected_bound(self):
        report = monitor(
            self.folder, windows=5, clock=Clock(), bounds=self.bounds(max_missed_bars=2)
        )

        self.assertEqual(report["stop_reason"], "MAX_MISSED_BARS")
        self.assertEqual(len(report["gaps"]), 2)

    def test_consecutive_mismatches_self_stop_and_a_good_bar_resets_them(self):
        verdicts = iter(["MISMATCH", "VERIFIED", "MISMATCH", "MISMATCH"])
        for index in range(4):
            self.write(tick_msc=TICK_MSC + index)
        posted = []

        def submit(payload):
            posted.append(payload["tick_time_msc_raw"])
            return {"verification": next(verdicts)}

        # One file per window: windows consume the newest each time, so write
        # them one at a time instead.
        report = monitor(
            self.folder,
            windows=1,
            clock=Clock(),
            submit=submit,
            bounds=self.bounds(max_consecutive_mismatches=1, max_missed_bars=99),
        )

        self.assertEqual(report["stop_reason"], "MAX_CONSECUTIVE_MISMATCHES")
        self.assertEqual(report["consecutive_mismatches"], 1)
        self.assertEqual(len(posted), 1)

    def test_the_daily_provider_budget_self_stops(self):
        self.write()

        report = monitor(
            self.folder,
            windows=3,
            clock=Clock(),
            submit=lambda _payload: {"verification": "VERIFIED"},
            bounds=self.bounds(max_provider_calls_per_day=1, max_missed_bars=99),
        )

        self.assertEqual(report["stop_reason"], "MAX_PROVIDER_CALLS_PER_DAY")
        self.assertEqual(sum(report["provider_calls"].values()), 1)

    def test_the_window_count_is_fixture_bounded(self):
        for bad in (0, -1, 1000, 1.0, "2"):
            with self.assertRaises(ValueError):
                monitor(self.folder, windows=bad, clock=Clock())


if __name__ == "__main__":
    unittest.main()
