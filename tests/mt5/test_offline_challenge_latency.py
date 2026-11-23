"""4B-1C: challenge-to-capture latency of VSigGoldAutoSnapshot, every timer phase.

Mirrors the EA: a challenge is only *armed* inside OnTimer (period T, unknown
phase), and the file is written on the first broker tick strictly newer than
the arming tick (OnTick). The engine measures quote age from the challenge, so
latency = wait for the next timer + wait for the next broker tick, and it must
stay under the approved 5 s max_quote_age_seconds. Offline, deterministic.
"""

import re
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2] / "mt5/VSigGoldAutoSnapshot.mq5"
MAX_QUOTE_AGE = 5.0  # approved bound, unchanged


def capture_latency(timer: float, phase: float, challenge: float, tick_gap: float,
                    tick_phase: float) -> float:
    """Seconds from challenge to the written capture under the EA's rules."""
    # next OnTimer at or after the challenge arms it
    k = -(-(challenge - phase) // timer)
    armed_at = phase + k * timer
    # first broker tick strictly after arming (ticks every tick_gap, offset tick_phase)
    n = (armed_at - tick_phase) // tick_gap + 1
    tick = tick_phase + n * tick_gap
    return tick - challenge


def worst_latency(timer: float, tick_gap: float, steps: int = 200) -> float:
    worst = 0.0
    for i in range(steps):
        phase = timer * i / steps
        for j in range(steps // 10):
            tick_phase = tick_gap * j / (steps // 10)
            worst = max(worst, capture_latency(timer, phase, 3.0, tick_gap, tick_phase))
    return worst


class ChallengeLatency(unittest.TestCase):
    def test_the_shipped_ea_uses_a_500_ms_timer(self):
        text = SOURCE.read_text()
        self.assertIn("const int TIMER_MILLISECONDS = 500;", text)
        self.assertIn("EventSetMillisecondTimer(TIMER_MILLISECONDS)", text)
        self.assertIsNone(re.search(r"EventSetTimer\(", text))

    def test_every_timer_phase_stays_inside_the_quote_age_bound(self):
        # Broker ticks up to 4 s apart (XAUUSD.m is normally sub-second).
        for gap in (0.1, 0.5, 1.0, 2.0, 4.0):
            with self.subTest(tick_gap=gap):
                self.assertLess(worst_latency(0.5, gap), MAX_QUOTE_AGE)
                self.assertLessEqual(worst_latency(0.5, gap), 0.5 + gap + 1e-9)

    def test_the_old_five_second_timer_breaches_the_bound_at_late_phases(self):
        # The 23 Nov UAT failure: challenge just after a timer tick waits ~5 s.
        self.assertGreater(worst_latency(5.0, 0.1), MAX_QUOTE_AGE)
        # EA timer ticked at +3.00 s, challenge landed at +3.02 s: armed at +8.00 s.
        self.assertGreater(capture_latency(5.0, 3.0, 3.02, 0.1, 0.0), 4.9)
        self.assertLess(capture_latency(0.5, 3.0, 3.02, 0.1, 0.0), 0.7)

    def test_a_quiet_market_still_fails_closed_rather_than_passing(self):
        # No tick for > 4.5 s after arming: the capture is late and the engine
        # refuses it as EVIDENCE_NOT_FRESH; nothing here relaxes that.
        self.assertGreater(worst_latency(0.5, 6.0), MAX_QUOTE_AGE)


if __name__ == "__main__":
    unittest.main()
