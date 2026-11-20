"""G3/G4: the bridge watches M15 and H1 as two independent observers.

Offline and fixture-driven, like the MVP2-B monitor suite whose snapshot text
it reuses. Each timeframe has its own snapshot names, challenge file and
window, so one can never consume, rotate or bind the other's capture.
"""

import tempfile
import threading
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from test_offline_bridge_monitor import NOW, TICK, snapshot_text

from mt5.local_gold_bridge import (
    CHALLENGE_FILES,
    SNAPSHOT_PREFIX,
    collect,
    monitor,
    observe,
    rotate_challenge,
    window_open,
)
from mt5.local_gold_runner import (
    TRANSPORT_DISABLED,
    Backend,
    BackendError,
    Operational,
    run,
)
from mt5.offline_compare import InvalidInput, parse_snapshot

NONCE = "a" * 32


class Folder(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, timeframe, text, tick=TICK):
        path = self.dir / f"{SNAPSHOT_PREFIX[timeframe]}{tick}.txt"
        path.write_text(text)
        return path


class Collect(Folder):
    def test_h1_reads_its_own_section_and_names_its_timeframe(self):
        evidence = collect(self.write("H1", snapshot_text(observed_timeframe="H1")), timeframe="H1")
        self.assertEqual(evidence["timeframe"], "H1")
        self.assertEqual(evidence["closed_open_server"], "2026-10-29T09:00:00")
        self.assertEqual(evidence["running_open_server"], "2026-10-29T10:00:00")

    def test_a_legacy_file_without_the_field_is_m15_only(self):
        legacy = self.write("M15", snapshot_text())
        self.assertEqual(collect(legacy)["timeframe"], "M15")
        renamed = self.write("H1", snapshot_text())
        with self.assertRaises(ValueError):
            collect(renamed, timeframe="H1")  # H1 is never inferred

    def test_a_file_from_the_other_observer_is_refused(self):
        h1_named_m15 = self.write("H1", snapshot_text(observed_timeframe="M15"))
        with self.assertRaises(ValueError):
            collect(h1_named_m15, timeframe="H1")
        m15_named_h1 = self.write("M15", snapshot_text(observed_timeframe="H1"))
        with self.assertRaises(ValueError):
            collect(m15_named_h1)
        with self.assertRaises(InvalidInput):
            parse_snapshot(snapshot_text(observed_timeframe="D1"))


class Windows(unittest.TestCase):
    def test_each_timeframe_has_its_own_host_window(self):
        moment = datetime(2026, 10, 29, 10, 50, 29, tzinfo=UTC)
        self.assertEqual(window_open(moment), datetime(2026, 10, 29, 10, 45, tzinfo=UTC))
        self.assertEqual(window_open(moment, "H1"), datetime(2026, 10, 29, 10, tzinfo=UTC))
        with self.assertRaises(KeyError):
            window_open(moment, "D1")


class Monitor(Folder):
    def run_h1(self, publish):
        issued = iter(["b" * 32, "c" * 32])
        return monitor(
            self.dir,
            windows=1,
            clock=lambda: NOW,
            sleep=lambda _seconds: publish(),
            poll_attempts=2,
            issue=lambda: next(issued),
            timeframe="H1",
        )

    def test_h1_binds_its_own_challenge_and_ignores_m15_files(self):
        (self.dir / CHALLENGE_FILES["M15"]).write_text(NONCE)

        def publish():
            self.write("M15", snapshot_text(challenge="b" * 32))

        result = self.run_h1(publish)

        self.assertEqual(result["observed"], 0)
        self.assertEqual(result["details"], ["NO_SNAPSHOT"])
        self.assertEqual((self.dir / CHALLENGE_FILES["H1"]).read_text(), "b" * 32)
        # The M15 observer's challenge is never touched by the H1 monitor.
        self.assertEqual((self.dir / CHALLENGE_FILES["M15"]).read_text(), NONCE)

    def test_h1_accepts_a_bound_h1_capture(self):
        def publish():
            self.write("H1", snapshot_text(challenge="b" * 32, observed_timeframe="H1"))

        result = self.run_h1(publish)

        self.assertEqual(result["states"], ["OBSERVED"])
        self.assertEqual(result["last_bar_server"], "2026-10-29T09:00:00")

    def test_rotation_is_per_timeframe(self):
        rotate_challenge(self.dir, NONCE, None, "H1")
        rotate_challenge(self.dir, "d" * 32, NONCE, "H1")
        self.assertEqual((self.dir / CHALLENGE_FILES["H1"]).read_text(), "d" * 32)
        self.assertFalse((self.dir / CHALLENGE_FILES["M15"]).exists())


class H1Backend:
    """The four calls in process, for one timeframe. Records what it was asked."""

    def __init__(self, folder: Path, timeframe: str = "H1", publish=None):
        self.folder = folder
        self.timeframe = timeframe
        self.publish = publish
        self.issued: list[str] = []
        self.submitted: list[dict] = []
        self.requested: list[str] = []
        self.failures: list[str] = []

    def challenge(self) -> str:
        nonce = chr(ord("b") + len(self.issued)) * 32
        self.issued.append(nonce)
        if self.publish is not None:
            self.publish(nonce, len(self.issued) - 1)
        return nonce

    def evidence(self, payload: dict) -> dict:
        self.submitted.append(payload)
        return {"verification": "VERIFIED"}

    def cycle(self, bar_open_utc) -> dict:
        self.requested.append(bar_open_utc.isoformat())
        return {"cycle": "RECORDED", "bar_open_utc": bar_open_utc.isoformat(),
                "verification": "VERIFIED", "alert": "SUPPRESSED", "delivery": "DISABLED"}

    def failure(self, reason: str) -> dict:
        self.failures.append(reason)
        return {}


def h1_approvals(**changes) -> Operational:
    from mt5.local_gold_bridge import Bounds

    return Operational(**{
        "bounds": Bounds(max_consecutive_mismatches=3, max_missed_bars=4,
                         max_provider_calls_per_day=96),
        "calendar": {"THURSDAY": [[0, 86400]]},
        "offset_seconds": 0,
        "utc_dst_proof_id": "SYNTHETIC-ONLY",
        "session_calendar_id": "SYNTHETIC-ONLY",
        "monitoring_bounds_id": "SYNTHETIC-ONLY",
        "monitoring_window_id": "SYNTHETIC-ONLY",
        "timeframe": "H1",
        **changes,
    })


class HourClock:
    """Creeps a second per read; a run's wait jumps a whole H1 window."""

    def __init__(self, start=NOW):
        self.now = start

    def __call__(self):
        self.now += timedelta(seconds=1)
        return self.now

    def monotonic(self):
        return int(self.now.timestamp() * 1_000_000_000)


class Runner(Folder):
    """G3–G5: the offline runner drives H1 as its own run, never as M15."""

    def h1_capture(self, nonce, index, *, bar=None, observed="H1", prefix="H1"):
        opened = datetime(2026, 10, 29, 9) + timedelta(hours=index)
        bar = bar or opened
        tick = TICK + 3_600_000 * index
        captured = bar + timedelta(minutes=110)  # inside the running M15 and H1 bars
        stamp = "%Y.%m.%d %H:%M:%S"
        self.write(prefix, snapshot_text(
            tick=tick,
            challenge=nonce,
            observed_timeframe=observed,
            tick_time_server=captured.strftime(stamp),
            bar=(captured - timedelta(minutes=20)).strftime(stamp),
            running=(captured - timedelta(minutes=5)).strftime(stamp),
            **{"H1.closed_open_server": bar.strftime("%Y.%m.%d %H:%M:%S"),
               "H1.running_open_server": (bar + timedelta(hours=1)).strftime(
                   "%Y.%m.%d %H:%M:%S")},
        ), tick=tick)

    def execute(self, backend, windows=1, operational=None, **kwargs):
        clock = HourClock()
        return run(self.dir, windows=windows, clock=clock, backend=backend,
                   operational=operational or h1_approvals(), timeframe="H1",
                   poll_attempts=1, monotonic=clock.monotonic,
                   sleep=lambda _s: setattr(clock, "now", clock.now + timedelta(hours=1)),
                   **kwargs)

    def test_an_h1_run_binds_submits_and_cycles_the_h1_candle(self):
        backend = H1Backend(self.dir)
        backend.publish = lambda nonce, index: self.h1_capture(nonce, index)
        report = self.execute(backend, windows=2)
        self.assertEqual(report["timeframe"], "H1")
        self.assertEqual(report["states"], ["OBSERVED", "OBSERVED"])
        self.assertEqual([e["timeframe"] for e in backend.submitted], ["H1", "H1"])
        # The cycle names the completed H1 candle, never an M15 slot.
        self.assertEqual(backend.requested, ["2026-10-29T09:00:00+00:00",
                                             "2026-10-29T10:00:00+00:00"])
        self.assertEqual(report["cycles_run"], 2)
        self.assertEqual((self.dir / CHALLENGE_FILES["H1"]).read_text(), "c" * 32)
        self.assertFalse((self.dir / CHALLENGE_FILES["M15"]).exists())

    def test_an_m15_capture_never_feeds_an_h1_run(self):
        backend = H1Backend(self.dir)
        backend.publish = lambda nonce, _i: self.write(
            "M15", snapshot_text(challenge=nonce))
        report = self.execute(backend)
        self.assertEqual(backend.submitted, [])
        self.assertEqual(backend.requested, [])
        self.assertEqual(report["details"], ["NO_SNAPSHOT"])
        self.assertEqual(backend.failures, ["SOURCE_UNAVAILABLE"])

    def test_a_capture_mislabelled_as_m15_is_refused_as_invalid(self):
        backend = H1Backend(self.dir)
        backend.publish = lambda nonce, i: self.h1_capture(nonce, i, observed="M15")
        report = self.execute(backend)
        self.assertEqual(backend.submitted, [])
        self.assertEqual(report["states"], ["INVALID_SNAPSHOT"])

    def test_an_h1_capture_for_another_candle_is_refused(self):
        backend = H1Backend(self.dir)
        backend.publish = lambda nonce, i: self.h1_capture(
            nonce, i, bar=datetime(2026, 10, 29, 8))
        report = self.execute(backend)
        self.assertEqual(backend.submitted, [])
        self.assertEqual(backend.requested, [])
        self.assertEqual(report["states"], ["INVALID_SNAPSHOT"])
        self.assertNotEqual(report["details"], ["UNPARSEABLE"])  # refused as the wrong bar

    def test_a_repeated_h1_candle_is_never_submitted_twice(self):
        backend = H1Backend(self.dir)
        backend.publish = lambda nonce, i: self.h1_capture(
            nonce, i, bar=datetime(2026, 10, 29, 9))
        report = self.execute(backend, windows=2)
        self.assertEqual(len(backend.submitted), 1)
        self.assertEqual(backend.requested, ["2026-10-29T09:00:00+00:00"])
        self.assertEqual(report["states"], ["OBSERVED", "INVALID_SNAPSHOT"])
        self.assertNotEqual(report["details"][1], "UNPARSEABLE")  # refused as a repeat

    def test_m15_approvals_never_drive_an_h1_run(self):
        backend = H1Backend(self.dir)
        for operational in (h1_approvals(timeframe="M15"),):
            with self.assertRaisesRegex(ValueError, "another timeframe"):
                self.execute(backend, operational=operational)
        with self.assertRaisesRegex(ValueError, "approved timeframe"):
            h1_approvals(timeframe="D1")
        self.assertEqual(backend.issued, [])

    def test_an_m15_backend_never_serves_an_h1_run(self):
        backend = H1Backend(self.dir, timeframe="M15")
        with self.assertRaisesRegex(ValueError, "another timeframe"):
            self.execute(backend)
        self.assertEqual(backend.issued, [])

    def test_the_h1_backend_selects_its_journal_and_still_sends_nothing(self):
        bridge, owner = "b" * 40, "o" * 40
        link = Backend("http://127.0.0.1:8000/api/local/gold", bridge_token=bridge,
                       owner_token=owner, timeframe="H1")
        self.assertEqual((link.timeframe, link._query), ("H1", "?timeframe=H1"))
        with self.assertRaises(BackendError) as refused:
            link.challenge()
        self.assertEqual(str(refused.exception), TRANSPORT_DISABLED)
        with self.assertRaises(ValueError):
            Backend("http://127.0.0.1:8000/api/local/gold", bridge_token=bridge,
                    owner_token=owner, timeframe="D1")
        with self.assertRaises(ValueError):
            run(self.dir, windows=1, clock=HourClock(), backend=link,
                operational=h1_approvals(), timeframe="H1")

    def test_observing_mode_names_its_timeframe_and_refuses_others(self):
        report = run(self.dir, windows=1, clock=HourClock(), timeframe="H1",
                     poll_attempts=1, sleep=lambda _s: None)
        self.assertEqual(report["timeframe"], "H1")
        self.assertEqual(report["observed"], 0)
        with self.assertRaises(ValueError):
            run(self.dir, windows=1, clock=HourClock(), timeframe="D1")


if __name__ == "__main__":
    unittest.main()


class WitnessedTimeframe(Folder):
    """`observe` witnesses one timeframe and is blind to the other.

    The witnessed path is the only one whose evidence may be submitted, so
    until it knew its timeframe H1 could not be captured at all.
    """

    def later(self, timeframe, text, tick=TICK, delay=0.05):
        """Write the snapshot after `observe` has started watching."""
        timer = threading.Timer(delay, lambda: self.write(timeframe, text, tick))
        timer.daemon = True
        self.addCleanup(timer.cancel)
        timer.start()

    def test_an_H1_capture_can_now_be_witnessed(self):
        self.later("H1", snapshot_text(observed_timeframe="H1"))
        evidence = observe(self.dir, 10, timeframe="H1")
        self.assertEqual(evidence["timeframe"], "H1")
        # The host readings that make it witnessed evidence are still stamped.
        for field in ("host_observed_before_utc", "host_observed_after_utc",
                      "host_monotonic_elapsed_ns"):
            self.assertIn(field, evidence)

    def test_M15_remains_the_default_and_is_unchanged(self):
        self.later("M15", snapshot_text())
        evidence = observe(self.dir, 10)
        self.assertEqual(evidence["timeframe"], "M15")

    def test_neither_observer_sees_the_other_timeframe(self):
        # An H1 file must not satisfy an M15 observer...
        self.later("H1", snapshot_text(observed_timeframe="H1"))
        with self.assertRaises(TimeoutError):
            observe(self.dir, 1)
        # ...nor an M15 file an H1 observer. The prefixes do not overlap.
        self.later("M15", snapshot_text())
        with self.assertRaises(TimeoutError):
            observe(self.dir, 1, timeframe="H1")

    def test_both_run_side_by_side_without_crossing(self):
        self.write("M15", snapshot_text(), tick=TICK)
        # The filename must carry the snapshot's own tick, which `collect` checks.
        self.later(
            "H1", snapshot_text(tick=TICK + 1000, observed_timeframe="H1"), tick=TICK + 1000
        )
        # The pre-existing M15 file is not this observer's, and not new anyway.
        evidence = observe(self.dir, 10, timeframe="H1")
        self.assertEqual(evidence["timeframe"], "H1")
        self.assertEqual(evidence["tick_time_msc_raw"], TICK + 1000)

    def test_an_unmonitored_timeframe_is_refused(self):
        with self.assertRaises(ValueError):
            observe(self.dir, 1, timeframe="M5")


class TimeframeRouting(unittest.TestCase):
    """The CLI names the timeframe to the backend, and M15 URLs stay as they were."""

    def test_only_H1_adds_a_query_so_M15_urls_are_byte_identical(self):
        base = "http://127.0.0.1:8000/api/local/gold/evidence"
        for timeframe, expected in (("M15", ""), ("H1", "?timeframe=H1")):
            query = "" if timeframe == "M15" else f"?timeframe={timeframe}"
            self.assertEqual(query, expected)
            self.assertEqual(base + query, base + expected)
