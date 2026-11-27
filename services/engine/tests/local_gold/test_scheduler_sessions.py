"""4B-1C: missed bars are counted inside an active monitoring session only.

Candles that closed while monitoring was off, unapproved or expired were never
due, so they must not spend MAX_MISSED_BARS. A genuine gap inside an active
session still must. Offline: the cycle is a stub that answers BROKER_VERIFIED.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mt5.local_gold_bridge import Bounds
from mt5.local_gold_scheduler import (
    BLOCKED,
    BOUNDS_EXHAUSTED,
    MODE_MT5_BROKER,
    POLICY_ABSENT,
    POLICY_EXPIRED,
    RUNNING,
    WAITING_FOR_BOUNDARY,
    Limits,
    Scheduler,
    State,
)

BOUNDS = Bounds(max_consecutive_mismatches=3, max_missed_bars=2, max_provider_calls_per_day=1)
M15 = timedelta(minutes=15)
T0 = datetime(2026, 11, 23, 8, 0, 5, tzinfo=UTC)  # 5 s after the 08:00 close


class Harness:
    def __init__(self, tmp_path: Path):
        self.tmp = tmp_path
        self.now = T0
        self.policy = tmp_path / "approval-M15.json"
        self.cycled: list[datetime] = []

    def approve(self, approval_id: str, start: datetime, minutes: int = 90) -> None:
        self.policy.write_text(json.dumps({
            "approval_id": approval_id, "timeframe": "M15",
            "valid_from_utc": start.isoformat(),
            "valid_until_utc": (start + timedelta(minutes=minutes)).isoformat(),
            "utc_dst_proof_id": "SYNTHETIC-ONLY", "source_rights_id": "SYNTHETIC-ONLY",
            "host_clock_proof_id": "SYNTHETIC-ONLY", "max_host_clock_drift_seconds": "2",
        }))

    def withdraw(self) -> None:  # monitoring OFF: the agent's mirror deletes the window
        self.policy.unlink(missing_ok=True)

    def scheduler(self) -> Scheduler:
        def cycle(_timeframe: str, bar: datetime) -> dict:
            self.cycled.append(bar)
            return {"verification": "BROKER_VERIFIED"}

        return Scheduler(
            State(self.tmp / "agent-state.json", ("M15",)), ("M15",),
            cycle=cycle, confirm_backend=lambda _tf: None,
            policies={"M15": self.policy}, mode=MODE_MT5_BROKER, bounds=BOUNDS,
            limits=Limits(grace_seconds=0),
            clock=lambda: self.now, monotonic=lambda: self.now.timestamp(),
            sleep=lambda _s: None,
        )

    def tick(self, loop: Scheduler) -> dict:
        outcome = loop.tick()["M15"]
        loop.state.save()
        return outcome


def frame(loop: Scheduler) -> dict:
    return loop.state.document["timeframes"]["M15"]


def test_inactive_hours_then_a_new_session_runs_without_missed_bars(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5))
    loop = h.scheduler()
    assert h.tick(loop)["action"] == "CYCLED"

    h.withdraw()  # session ends; 3 hours of candles close with nothing active
    h.now = T0 + timedelta(hours=1)
    assert h.tick(loop)["reason"] == POLICY_ABSENT
    h.now = T0 + timedelta(hours=3)
    h.approve("session-b", h.now - timedelta(seconds=5))

    outcome = h.tick(loop)

    assert outcome["action"] == "CYCLED"
    assert frame(loop)["missed_bars"] == 0
    assert frame(loop)["health"] == RUNNING
    assert len(h.cycled) == 2


def test_stop_and_start_inside_one_approval_counts_no_off_candles(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5))
    loop = h.scheduler()
    h.tick(loop)
    h.withdraw()
    h.now = T0 + 4 * M15
    h.tick(loop)
    h.approve("session-a", T0 - timedelta(minutes=5))  # Start pressed again

    assert h.tick(loop)["action"] == "CYCLED"
    assert frame(loop)["missed_bars"] == 0


def test_a_genuine_gap_inside_an_active_session_still_fails_closed(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5))
    loop = h.scheduler()
    h.tick(loop)
    h.now = T0 + 3 * M15  # agent down for two due candles while approved

    outcome = h.tick(loop)

    assert frame(loop)["missed_bars"] == 2
    assert outcome.get("blocked") == "MAX_MISSED_BARS"
    h.now += M15
    assert h.tick(loop)["reason"] == BOUNDS_EXHAUSTED
    assert frame(loop)["health"] == BLOCKED


def test_restart_keeps_the_session_so_downtime_is_a_gap_and_a_quick_restart_is_not(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5))
    h.tick(h.scheduler())
    h.now = T0 + M15
    assert h.tick(h.scheduler())["action"] == "CYCLED"  # restarted process, next candle
    assert frame(h.scheduler())["missed_bars"] == 0

    h.now = T0 + 3 * M15  # restarted again after two unattended candles
    loop = h.scheduler()
    h.tick(loop)
    assert frame(loop)["missed_bars"] == 1


def test_a_late_start_skips_the_stale_candle_instead_of_cycling_it(tmp_path):
    h = Harness(tmp_path)
    h.now = T0 + timedelta(minutes=5)  # five minutes after the 08:00 close
    h.approve("session-a", h.now - timedelta(seconds=10))
    loop = h.scheduler()

    assert h.tick(loop)["reason"] == WAITING_FOR_BOUNDARY
    assert h.cycled == []
    h.now = T0 + M15
    assert h.tick(loop)["action"] == "CYCLED"
    assert frame(loop)["missed_bars"] == 0


def test_cutoff_expiry_blocks_and_the_expired_approval_is_never_reused(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5), minutes=20)
    loop = h.scheduler()
    h.tick(loop)
    h.now = T0 + 2 * M15

    assert h.tick(loop)["reason"] == POLICY_EXPIRED
    assert frame(loop)["session_anchor_utc"] is None
    assert len(h.cycled) == 1


def test_a_new_approval_starts_fresh_bounds_and_history_is_kept(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5))
    loop = h.scheduler()
    h.tick(loop)
    h.now = T0 + 3 * M15
    h.tick(loop)
    h.now = T0 + 4 * M15
    assert h.tick(loop)["reason"] == BOUNDS_EXHAUSTED

    h.now = T0 + 5 * M15
    h.approve("session-b", h.now - timedelta(seconds=5))

    assert h.tick(loop)["action"] == "CYCLED"
    assert frame(loop)["missed_bars"] == 0
    events = [e for e in loop.state.document["history"] if e.get("event") == "SESSION_STARTED"]
    assert len(events) == 2
    assert any("MAX_MISSED_BARS" in str(e.get("reason")) for e in loop.state.document["history"])


def test_a_closed_market_is_never_due_and_never_missed(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5), minutes=24 * 60)
    loop = h.scheduler()
    assert h.tick(loop)["action"] == "CYCLED"
    reopen = T0 + timedelta(minutes=59)
    loop._closed = lambda moment: T0 + timedelta(minutes=5) < moment < reopen
    for minutes in (15, 30, 45):
        h.now = T0 + timedelta(minutes=minutes)
        assert h.tick(loop)["reason"] == "MARKET_CLOSED"
    h.now = T0 + timedelta(minutes=60)

    assert h.tick(loop)["action"] == "CYCLED"
    assert frame(loop)["missed_bars"] == 0 and frame(loop)["health"] == RUNNING
    h.now = T0 + timedelta(minutes=90)  # an open candle nobody read is still missed
    h.tick(loop)
    assert frame(loop)["missed_bars"] == 1


def test_a_pass_that_ends_inside_the_grace_does_not_sleep_past_the_due_candle(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5))
    loop = h.scheduler()
    object.__setattr__(loop.limits, "grace_seconds", 3)
    object.__setattr__(loop.limits, "tick_seconds", 10)
    boundary = datetime(2026, 11, 23, 8, 15, tzinfo=UTC)
    for offset, expected in ((-5, 8.0), (2.8, 0.2), (0, 3.0), (5, 10)):
        h.now = boundary + timedelta(seconds=offset)
        assert abs(loop._until_next() - expected) < 0.01, offset


def test_an_approval_that_arrives_clears_its_own_absence(tmp_path):
    h = Harness(tmp_path)
    h.approve("session-a", T0 - timedelta(minutes=5))
    loop = h.scheduler()
    h.tick(loop)
    h.withdraw()
    h.now = T0 + timedelta(minutes=1)
    assert h.tick(loop)["reason"] == POLICY_ABSENT
    h.approve("session-b", T0)
    h.now = T0 + timedelta(minutes=2)
    h.tick(loop)
    assert frame(loop)["health"] == RUNNING and POLICY_ABSENT not in frame(loop)["reason"]
    frame(loop).update(health="DEGRADED", reason="MISSED_BARS:1")  # a fact about a candle stays
    h.tick(loop)
    assert frame(loop)["reason"] == "MISSED_BARS:1"


def test_candles_before_the_observation_session_are_not_missed(tmp_path):
    from app.local_gold import Journal

    journal = Journal(tmp_path / "j.db", "M15")
    base = datetime(2026, 11, 26, 2, 0, tzinfo=UTC)
    journal.set_running(True, base - timedelta(hours=9), 1200)
    assert journal.claim_cycle(base - timedelta(hours=9), base - timedelta(hours=9))[0] == "CLAIMED"
    journal.set_running(True, base + timedelta(minutes=44), 7200)  # the session starts 02:44
    journal.claim_cycle(base + timedelta(minutes=30), base + timedelta(minutes=45))
    rows = [row["verification"] for row in journal.cycle_history(200)]
    assert "MISSED" not in rows  # the night between was never due
    journal.claim_cycle(base + timedelta(minutes=75), base + timedelta(minutes=90))
    missed = [row["bar_open_utc"] for row in journal.cycle_history(200)
              if row["verification"] == "MISSED"]
    assert sorted(missed) == [(base + timedelta(minutes=45)).isoformat(),
                              (base + timedelta(minutes=60)).isoformat()]  # inside the session
