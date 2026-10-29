"""Synthetic-only lifecycle checks; no MT5, provider, or notification access."""

import sys
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mt5"))
from offline_monitor import Bar, Monitor, Snapshot, State  # noqa: E402


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def snapshot(tick=10000, m15=9000, h1=3600):
    price = Decimal("4000")
    return Snapshot(
        "DEMO", "Monex-Demo", "XAUUSD.m", True, tick,
        price, price + 1,
        Bar(m15, m15 + 900, price, price + 2, price - 2, price + 1),
        Bar(h1, h1 + 3600, price, price + 2, price - 2, price + 1),
    )


class OfflineMonitorTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.saved = []
        self.journal = set()
        self.monitor = Monitor(self.clock, self.saved.append, self.journal)
        self.monitor.start("DEMO", "Monex-Demo", "XAUUSD.m")

    def advance(self, seconds=15):
        self.clock.now += seconds

    def test_manual_singleton_and_explicit_restart(self):
        other = Monitor(self.clock, self.saved.append, self.journal)
        with self.assertRaises(RuntimeError):
            other.start("DEMO", "Monex-Demo", "XAUUSD.m")
        other.stop()  # A stopped instance cannot release the active session.
        with self.assertRaises(RuntimeError):
            other.start("DEMO", "Monex-Demo", "XAUUSD.m")
        self.assertTrue(self.monitor.poll(snapshot()))
        self.monitor.interrupt("SLEEP_WAKE")
        self.assertEqual((self.monitor.state, self.monitor.reason), (State.UNAVAILABLE, "SLEEP_WAKE"))
        with self.assertRaises(RuntimeError):
            self.monitor.poll(snapshot())
        self.monitor.stop()
        other.start("DEMO", "Monex-Demo", "XAUUSD.m")
        self.assertFalse(other.poll(snapshot(tick=10001)))  # Already emitted before restart.
        self.assertEqual(len(self.saved), 1)

    def test_identity_and_disconnection_fail_closed(self):
        self.assertFalse(self.monitor.poll(replace(snapshot(), server="Other")))
        self.assertEqual(self.monitor.reason, "IDENTITY")
        self.assertIsNone(self.monitor.last_good)
        self.monitor.stop()
        with self.assertRaises(ValueError):
            self.monitor.start("REAL", "Monex-Demo", "XAUUSD.m")
        self.monitor.start("DEMO", "Monex-Demo", "XAUUSD.m")
        self.assertFalse(self.monitor.poll(replace(snapshot(), connected=False)))
        self.assertEqual(self.monitor.reason, "DISCONNECTED")

    def test_bounded_poll_and_no_catch_up(self):
        self.assertTrue(self.monitor.poll(snapshot()))
        self.assertFalse(self.monitor.poll(snapshot(tick=10001)))
        self.advance(31)
        self.assertFalse(self.monitor.poll(snapshot(tick=10002)))
        self.assertEqual(self.monitor.reason, "MISSED_POLL_OR_SESSION_LIMIT")
        self.assertEqual(len(self.saved), 1)
        self.assertEqual(self.monitor.last_good.tick_time, 10000)

    def test_clock_rollback_fails_closed(self):
        self.assertTrue(self.monitor.poll(snapshot()))
        self.clock.now = -1
        self.assertFalse(self.monitor.poll(snapshot(tick=10001)))
        self.assertEqual(self.monitor.reason, "INVALID_CLOCK")

    def test_stale_tick_and_duplicate_bar(self):
        self.assertTrue(self.monitor.poll(snapshot()))
        self.advance()
        self.assertFalse(self.monitor.poll(snapshot()))
        self.assertEqual(self.monitor.reason, "STALE_TICK")
        self.monitor.stop()
        self.monitor.start("DEMO", "Monex-Demo", "XAUUSD.m")
        self.assertFalse(self.monitor.poll(snapshot(tick=10001)))
        self.assertEqual(len(self.saved), 1)

    def test_gap_reorder_and_running_bar_rejected(self):
        for changed, reason in ((snapshot(tick=12001, m15=10800), "GAP"),
                                (snapshot(tick=10001, m15=8100), "REORDERED_BAR")):
            expected_new = not self.saved
            self.assertEqual(self.monitor.poll(snapshot()), expected_new)
            self.advance()
            self.assertFalse(self.monitor.poll(changed))
            self.assertEqual(self.monitor.reason, reason)
            self.monitor.stop()
            self.monitor.start("DEMO", "Monex-Demo", "XAUUSD.m")
        invalid = replace(snapshot(), m15=replace(snapshot().m15, running_open=9001))
        self.assertFalse(self.monitor.poll(invalid))
        self.assertEqual(self.monitor.reason, "INVALID_BAR_OR_GAP")
        self.monitor.stop()
        self.monitor.start("DEMO", "Monex-Demo", "XAUUSD.m")
        self.assertFalse(self.monitor.poll(snapshot(tick=10000, h1=7200)))
        self.assertEqual(self.monitor.reason, "INVALID_BAR_OR_GAP")

    def test_invalid_quote_and_partial_write_keep_history_only(self):
        self.assertTrue(self.monitor.poll(snapshot()))
        self.advance()
        bad = replace(snapshot(tick=10001, m15=9900), ask=Decimal("NaN"))
        self.assertFalse(self.monitor.poll(bad))
        self.assertEqual(self.monitor.reason, "INVALID_QUOTE")
        self.assertEqual(self.monitor.last_good.tick_time, 10000)
        self.monitor.stop()

        partial_output = []

        def partial(_):
            partial_output.append("incomplete")
            raise OSError("synthetic partial write")

        failed = Monitor(self.clock, partial, self.journal)
        failed.start("DEMO", "Monex-Demo", "XAUUSD.m")
        self.assertFalse(failed.poll(snapshot(tick=11002, m15=9900)))
        self.assertEqual(failed.reason, "PARTIAL_WRITE")
        self.assertIsNone(failed.last_good)
        self.assertEqual(partial_output, ["incomplete"])
        failed.stop()
        resumed = Monitor(self.clock, self.saved.append, self.journal)
        resumed.start("DEMO", "Monex-Demo", "XAUUSD.m")
        self.assertFalse(resumed.poll(snapshot(tick=11003, m15=9900)))
        self.assertEqual(len(self.saved), 1)


if __name__ == "__main__":
    unittest.main()
