"""MVP2-C: the automatic per-candle reservation, and the dashboard's own data.

Synthetic and offline. The clock is injected and the autouse fixture from the
MVP2-A suite still makes the gateway and the analysis service explode, so no
test here can acquire anything: the reservation is built only from the decision
a manual Check Now already recorded.
"""

from __future__ import annotations

import threading
from datetime import timedelta
from pathlib import Path

from app.api import local_gold as gold_api
from app.local_gold import CYCLE_VIEW_LIMIT, Journal, completed_bar, view_binding
from app.local_gold_cycle import EVALUATION_FAILED_REASON, reserve, run_cycle
from tests.local_gold.test_local_gold import NOW, alert_policy, build, evidence
from tests.local_gold.test_monitor_cycle import (  # noqa: F401 - autouse fixture
    BAR,
    VERIFIED_REASON,
    alerts,
    armed,
    checked,
    claim,
    cycles,
    no_acquisition,
)

CLOCK = lambda: NOW  # noqa: E731 - the injected simulated clock


# --------------------------------------------------------------- reservation


def test_an_automatic_cycle_reserves_once_per_candle(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["alert"] == "RESERVED_DISABLED"
    assert [row[1] for row in alerts(journal)] == ["DISABLED"]
    # One alert per candle is durable in SQLite: a repeated attempt for the
    # same candle is refused and adds nothing, whatever asks for it.
    again, row = reserve(journal, alert_policy(), "VERIFIED", "BUY", BAR, NOW)

    assert (again, row) == ("DUPLICATE_OR_COOLDOWN", None)
    assert len(alerts(journal)) == 1


def test_without_a_bound_device_the_alert_stays_suppressed(tmp_path: Path):
    journal = Journal(tmp_path / "gold.db")
    assert journal.ingest(evidence())
    journal.set_running(True, NOW, 1200)
    journal.set_consent(True)  # consented, but no owner-attested binding
    checked(journal)

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["verification"] == "VERIFIED"
    assert outcome["direction"] == "BUY"
    assert outcome["alert"] == "SUPPRESSED"
    assert outcome["delivery"] == "DISABLED"
    assert alerts(journal) == []


def test_revoked_consent_suppresses_the_automatic_reservation(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    journal.set_consent(False)

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["alert"] == "SUPPRESSED"
    assert alerts(journal) == []


def test_a_stopped_monitor_reserves_nothing(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    journal.set_running(False)

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["alert"] == "SUPPRESSED"
    assert cycles(journal)[0][5] == "STOPPED"
    assert alerts(journal) == []


def test_an_invalidated_check_leaves_no_decision_to_reserve_from(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    journal.clear_view()  # what a failed Check Now does

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["alert"] == "NONE"
    assert journal.last_analysis() is None
    assert alerts(journal) == []


def test_an_invalidated_source_reserves_nothing(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    journal.invalidate_source()

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["alert"] == "NONE"
    assert alerts(journal) == []


def test_a_decision_for_another_candle_is_never_reused(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal, bar=BAR - timedelta(minutes=15))  # the previous candle's

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["alert"] in ("NONE", "SUPPRESSED")
    assert alerts(journal) == []


def test_no_approved_policy_reserves_nothing(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)

    outcome = run_cycle(journal, lambda: None, clock=CLOCK)

    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["alert"] == "NONE"
    assert alerts(journal) == []


def test_a_cooldown_refuses_the_next_candle_without_inventing_a_verdict(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    assert run_cycle(journal, alert_policy, clock=CLOCK)["alert"] == "RESERVED_DISABLED"

    later = NOW + timedelta(minutes=15)
    journal.set_running(True, later, 1200)
    checked(journal, bar=completed_bar(later))
    outcome = run_cycle(journal, alert_policy, clock=lambda: later)

    assert outcome["verification"] in ("VERIFIED", "STALE", "UNAVAILABLE")
    assert outcome["alert"] != "RESERVED_DISABLED"
    assert len(alerts(journal)) == 1


# ------------------------------------------------------------- dashboard data


def test_the_status_view_carries_the_cycle_audit_and_monitor_health(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    run_cycle(journal, alert_policy, clock=CLOCK)

    status = gold_api._monitor(journal, NOW)

    assert status["cycles"][0]["bar_open_utc"] == BAR.isoformat()
    assert status["cycles"][0]["verification"] == "VERIFIED"
    assert status["cycles"][0]["reason"] == VERIFIED_REASON
    assert status["cycles"][0]["alert"] == "RESERVED_DISABLED"
    monitor = status["monitor"]
    assert monitor["last_processed_bar_utc"] == BAR.isoformat()
    assert monitor["latest"] == status["cycles"][0]
    assert monitor["cycles_recorded"] == 1
    assert monitor["gaps"] == 0
    assert monitor["interrupted"] == 0
    assert monitor["last_cycle_utc"] == status["cycles"][0]["recorded_utc"]
    # The manual session is reported as itself, never as a scheduler heartbeat,
    # and the engine attests no capture provenance it cannot see.
    assert monitor["manual_session"] == "LIVE"
    assert monitor["scheduler"] == "NONE"
    assert monitor["provenance"] == "UNVERIFIED"
    assert monitor["notification"] == "DISABLED"
    assert "stopped" not in monitor and "source" not in monitor


def test_a_stopped_manual_session_is_visible_in_the_status_view(tmp_path: Path):
    journal = armed(tmp_path)
    journal.set_running(False)

    monitor = gold_api._monitor(journal, NOW)["monitor"]

    assert monitor["manual_session"] == "STOPPED"
    assert monitor["scheduler"] == "NONE"
    assert monitor["latest"] is None
    assert monitor["last_cycle_utc"] is None
    assert monitor["last_processed_bar_utc"] is None
    assert monitor["notification"] == "DISABLED"  # D6 pending: nothing notifies


def test_unusable_candles_are_counted_as_gaps(tmp_path: Path):
    journal = armed(tmp_path)  # no saved view, so every candle fails closed
    run_cycle(journal, alert_policy, clock=CLOCK)

    monitor = gold_api._monitor(journal, NOW)["monitor"]

    assert monitor["gaps"] == 1
    assert monitor["cycles_recorded"] == 1


def test_a_corrupt_watermark_is_reported_and_never_read_as_absent(tmp_path: Path):
    journal = armed(tmp_path)
    with journal.open() as db:
        db.execute("INSERT OR REPLACE INTO state VALUES ('last_processed_bar','nonsense')")

    monitor = gold_api._monitor(journal, NOW)["monitor"]

    assert monitor["last_processed_bar_utc"] == "UNREADABLE"


def test_the_audit_the_view_carries_is_capped(tmp_path: Path):
    journal = armed(tmp_path)
    rows = CYCLE_VIEW_LIMIT + 5
    with journal.open() as db:
        for index in range(rows):
            db.execute(
                "INSERT INTO cycles "
                "(bar_open,recorded,verification,reason,direction,alert,session) "
                "VALUES (?,?,'UNAVAILABLE','No broker evidence','NONE','NONE','LIVE')",
                ((BAR - timedelta(minutes=15 * index)).isoformat(), NOW.isoformat()),
            )

    history = gold_api._monitor(journal, NOW)["cycles"]

    assert len(history) == CYCLE_VIEW_LIMIT
    assert history[0]["bar_open_utc"] == (BAR - timedelta(minutes=15 * (rows - 1))).isoformat()


# ------------------------------------------------- audit corrections (pre-push)


def test_a_policy_that_cannot_be_read_resolves_the_claim_as_unavailable(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)

    def exploding_policy():
        raise OSError("approved policy unreadable")

    outcome = run_cycle(journal, exploding_policy, clock=CLOCK)

    assert outcome["cycle"] == "RECORDED"
    assert outcome["verification"] == "UNAVAILABLE"
    assert outcome["reason"] == EVALUATION_FAILED_REASON
    assert outcome["alert"] == "NONE"
    # Never left CLAIMED, and the claim is released.
    assert cycles(journal)[0][1] == "UNAVAILABLE"
    assert claim(journal) is None
    assert alerts(journal) == []


def test_a_decision_is_bound_to_the_view_it_came_from(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    stored = journal.last_analysis()
    assert stored is not None

    # A newer view with the same shape but a different check: the older
    # decision must not be reservable against it.
    view = journal.last_view() or {}
    view["checked_at_utc"] = (NOW + timedelta(seconds=1)).isoformat()
    journal.save_view(view)

    assert journal.last_analysis() is None
    assert reserve(journal, alert_policy(), "VERIFIED", "BUY", BAR, NOW) == ("SUPPRESSED", None)
    assert alerts(journal) == []


def test_a_half_written_or_corrupt_decision_is_never_reservable(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    with journal.open() as db:
        db.execute("INSERT OR REPLACE INTO state VALUES ('last_analysis','not json')")

    assert journal.last_analysis() is None

    with journal.open() as db:
        db.execute("DELETE FROM state WHERE key='last_view'")

    assert journal.last_analysis() is None


def test_concurrent_readers_never_pair_an_old_decision_with_a_new_view(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    analysis, _ = build()
    seen: list[bool] = []
    served: list[bool] = []
    stop = threading.Event()

    def read():
        while not stop.is_set():
            current = journal.last_analysis()
            view = journal.last_view() or {}
            served.append(current is not None)
            # Whatever the interleaving, a decision that is handed out always
            # belongs to the view that is current with it.
            seen.append(
                current is None
                or view_binding(view) is not None
                and current.latest_observation
                == (view.get("decision") or {}).get("latest_observation")
            )

    reader = threading.Thread(target=read)
    reader.start()
    try:
        for index in range(40):
            later = NOW + timedelta(seconds=index + 1)
            view = {
                **(journal.last_view() or {}),
                "checked_at_utc": later.isoformat(),
            }
            journal.save_checked(view, analysis)
    finally:
        stop.set()
        reader.join(timeout=30)
        assert not reader.is_alive()

    assert seen and all(seen)
    # Not vacuous: the reader did see bound decisions, not only refusals.
    assert any(served)


def test_a_lost_claim_leaves_no_orphan_reservation(monkeypatch, tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    original = Journal.resolve_cycle

    def hijacked(self, *args, **kwargs):
        # The claim is taken over between the reservation and the resolution.
        original(self, *args, **kwargs)
        return False

    monkeypatch.setattr(Journal, "resolve_cycle", hijacked)

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["cycle"] == "INTERRUPTED"
    assert outcome["alert"] == "NONE"
    # The reservation this cycle made is withdrawn, not left pending.
    assert [row[1] for row in alerts(journal)] == ["CANCELLED"]


def test_a_cycle_that_no_longer_holds_its_claim_reserves_nothing(
    monkeypatch, tmp_path: Path
):
    journal = armed(tmp_path)
    checked(journal)
    monkeypatch.setattr(Journal, "holds_claim", lambda self, row_id: False)

    outcome = run_cycle(journal, alert_policy, clock=CLOCK)

    assert outcome["alert"] == "SUPPRESSED"
    assert alerts(journal) == []


def test_expiry_is_judged_when_the_reservation_is_attempted(tmp_path: Path):
    journal = armed(tmp_path)
    checked(journal)
    policy = alert_policy()
    expired = NOW + timedelta(minutes=15, seconds=policy.alert_expiry_seconds + 1)
    readings = iter([NOW, NOW, expired])

    # The candle is current when the cycle starts and expired by the time the
    # reservation is attempted, so nothing is reserved.
    outcome = run_cycle(journal, alert_policy, clock=lambda: next(readings))

    assert outcome["verification"] == "VERIFIED"
    assert outcome["alert"] == "DUPLICATE_OR_COOLDOWN"
    assert alerts(journal) == []
