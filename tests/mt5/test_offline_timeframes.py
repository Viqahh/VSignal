"""G3/G4: the bridge watches M15 and H1 as two independent observers.

Offline and fixture-driven, like the MVP2-B monitor suite whose snapshot text
it reuses. Each timeframe has its own snapshot names, challenge file and
window, so one can never consume, rotate or bind the other's capture.
"""

import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from test_offline_bridge_monitor import NOW, TICK, snapshot_text

from mt5.local_gold_bridge import (
    CHALLENGE_FILES,
    SNAPSHOT_PREFIX,
    collect,
    monitor,
    rotate_challenge,
    window_open,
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


if __name__ == "__main__":
    unittest.main()
