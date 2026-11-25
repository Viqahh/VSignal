"""Smart alerts: opt-in, one event one alert, and a failure that is recorded."""

from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform.alerts import (
    KINDS,
    OUTBOX,
    DeliveryFailed,
    MobileOutbox,
    Mt5MobileChannel,
    Outbox,
    RecordOnlyChannel,
    mobile_id_record,
    mobile_message,
    opted_in,
)
from app.platform.identity import Store


@pytest.fixture
def outbox(tmp_path: Path) -> Outbox:
    return Outbox(Store(tmp_path / "platform.db").open)


class Failing:
    """A channel that cannot deliver. Its reason must not reach the record."""

    name = "WEBHOOK"

    def __init__(self) -> None:
        self.attempts = 0

    def send(self, alert: dict) -> None:
        self.attempts += 1
        raise ConnectionError("https://hook.example.test/secret-path?token=abcdef")


class Sending:
    name = "WEBHOOK"

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, alert: dict) -> None:
        self.sent.append(alert)


def _record(outbox: Outbox, **overrides) -> int | None:
    body = {
        "user_id": "u1",
        "kind": "SIGNAL_ELIGIBLE",
        "dedupe_key": "signal:M15:2026-01-01T00:00:00+00:00",
        "subject": "M15 BUY verified",
        "detail": "A verified BUY was recorded.",
        "now": datetime.now(UTC),
    }
    return outbox.record(**{**body, **overrides})


def test_an_unknown_kind_cannot_be_written(outbox: Outbox):
    with pytest.raises(ValueError, match="unknown alert kind"):
        _record(outbox, kind="SOMETHING_ELSE")


def test_the_same_event_recorded_twice_is_one_alert(outbox: Outbox):
    assert _record(outbox) is not None
    assert _record(outbox) is None
    assert outbox.summary("u1")["total"] == 1


def test_the_same_key_for_a_different_account_is_a_different_alert(outbox: Outbox):
    assert _record(outbox) is not None
    assert _record(outbox, user_id="u2") is not None
    assert outbox.summary("u1")["total"] == 1
    assert outbox.summary("u2")["total"] == 1


def test_the_default_channel_records_and_sends_nothing(outbox: Outbox):
    alert_id = _record(outbox)
    assert alert_id is not None
    assert outbox.deliver(alert_id, RecordOnlyChannel()) == "RECORDED"
    stored = outbox.list("u1")[0]
    assert stored["channel"] == OUTBOX
    assert stored["delivery"] == "RECORDED"
    assert stored["attempts"] == 1
    assert stored["last_error"] is None


def test_a_delivery_failure_is_recorded_rather_than_raised(outbox: Outbox):
    alert_id = _record(outbox)
    assert alert_id is not None
    channel = Failing()
    assert outbox.deliver(alert_id, channel) == "FAILED"
    stored = outbox.list("u1")[0]
    assert stored["delivery"] == "FAILED"
    assert stored["attempts"] == 1
    # The type, never the message: a message can carry a URL or a token.
    assert stored["last_error"] == "ConnectionError"
    assert "hook.example.test" not in str(stored)
    assert "abcdef" not in str(stored)
    assert outbox.summary("u1")["failed"] == 1


def test_a_failed_alert_can_be_retried_and_the_attempts_accumulate(outbox: Outbox):
    alert_id = _record(outbox)
    assert alert_id is not None
    outbox.deliver(alert_id, Failing())
    assert outbox.deliver(alert_id, Failing()) == "FAILED"
    assert outbox.list("u1")[0]["attempts"] == 2
    sending = Sending()
    assert outbox.deliver(alert_id, sending) == "DELIVERED"
    assert outbox.list("u1")[0]["attempts"] == 3
    assert sending.sent[0]["subject"] == "M15 BUY verified"
    # Delivered is terminal: a later attempt does nothing.
    assert outbox.deliver(alert_id, sending) == "NOT_PENDING"
    assert len(sending.sent) == 1


def test_an_alert_carries_only_what_was_recorded(outbox: Outbox):
    alert_id = _record(outbox, context={"bar_open_utc": "2026-01-01T00:00:00+00:00"})
    assert alert_id is not None
    outbox.deliver(alert_id, RecordOnlyChannel())
    stored = outbox.list("u1")[0]
    assert stored["kind"] == "SIGNAL_ELIGIBLE"
    assert stored["severity"] == KINDS["SIGNAL_ELIGIBLE"]
    assert stored["context"] == {"bar_open_utc": "2026-01-01T00:00:00+00:00"}


def test_nothing_is_opted_in_by_default(outbox: Outbox):
    assert not any(opted_in({}, kind) for kind in KINDS)
    assert not opted_in({"alert:SIGNAL_ELIGIBLE": "on"}, "SIGNAL_ELIGIBLE")
    assert opted_in({"alert:SIGNAL_ELIGIBLE": "ON"}, "SIGNAL_ELIGIBLE")


def test_mobile_adapter_is_disabled_even_with_an_id():
    digest, suffix = mobile_id_record("ABCD1234")
    assert suffix == "1234" and "ABCD1234" not in digest
    with pytest.raises(DeliveryFailed, match="does not match"):
        Mt5MobileChannel(digest, "WRONG123").send({"subject": "M15 signal"})
    with pytest.raises(DeliveryFailed, match="separate approval"):
        Mt5MobileChannel(digest, "ABCD1234").send({"subject": "M15 signal"})


def test_mobile_id_is_per_account_and_never_returned(account, deployment):
    from conftest import Account

    other = Account(account.client, "other-mobile@example.test")
    response = account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"})
    assert response.status_code == 200
    dashboard = account.dashboard()
    assert dashboard["alerts"]["mobile"] == {
        "enabled": True, "id_suffix": "1234", "state": "PREPARED_DISABLED",
    }
    assert "ABCD1234" not in str(dashboard)
    assert other.dashboard()["alerts"]["mobile"]["state"] == "OFF"
    assert "ABCD1234" not in Path(os.environ["VSIGNAL_PLATFORM_DB"]).read_bytes().decode(
        "latin1"
    )
    assert account.get("/alerts").json()["alerts"] == []
    invalid = account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "bad id"})
    assert invalid.status_code == 422
    assert account.post("/alerts/mobile", {"enabled": False}).status_code == 200
    assert account.dashboard()["alerts"]["mobile"]["id_suffix"] is None


def test_mobile_preparation_deduplicates_and_limits_without_sending(outbox: Outbox):
    queue = MobileOutbox(outbox._connect)
    now = datetime.now(UTC)
    assert mobile_message("SIGNAL_ELIGIBLE", "M15 BUY verified\n") == (
        "VSignal · SIGNAL ELIGIBLE · M15 BUY verified"
    )
    assert queue.prepare("u1", 1, "SIGNAL_ELIGIBLE", "M15 BUY verified", now) == "HELD"
    assert queue.prepare("u1", 1, "SIGNAL_ELIGIBLE", "M15 BUY verified", now) == "ALREADY_PREPARED"
    assert [queue.prepare("u1", i, "SIGNAL_ELIGIBLE", "M15 BUY verified", now)
            for i in range(2, 12)] == ["HELD"] * 9 + ["RATE_LIMITED"]
    assert queue.prepare("u2", 1, "SIGNAL_ELIGIBLE", "H1 SELL verified", now) == "HELD"
    with outbox._connect() as db:
        held = db.execute("SELECT COUNT(*) FROM mobile_prepared WHERE state='HELD'").fetchone()[0]
        assert held == 11


def test_mobile_preparation_failure_cannot_repeat_a_trade(account, monkeypatch):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.arm_execution()
    account.opt_in("EXECUTION_FILLED")
    enabled = account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"})
    assert enabled.status_code == 200
    monkeypatch.setattr(MobileOutbox, "prepare", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        RuntimeError("offline mobile failure")))
    assert account.observe().status_code == 200
    assert len([row for row in account.dashboard()["execution"]["orders"]
                if row["status"] == "OPEN"]) == 1


def test_mobile_terminal_failure_is_recorded_once_without_order_retry(account, monkeypatch):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.arm_execution()
    account.opt_in("SIGNAL_ELIGIBLE")
    _paired_and_verified(account, monkeypatch)
    assert account.observe().status_code == 200
    pending = _pending(account)
    assert pending["state"] == "READY" and len(pending["alerts"]) == 1
    alert_id = pending["alerts"][0]["alert_id"]
    for _ in range(2):  # a repeated answer is the same answer
        assert _answer(account, alert_id, False, code=4515).json()["state"] == "FAILED_NO_RETRY"
    assert _pending(account)["alerts"] == []
    assert len([row for row in account.dashboard()["execution"]["orders"]
                if row["status"] == "OPEN"]) == 1


def test_alerts_older_than_the_retention_window_are_pruned(outbox: Outbox):
    old = datetime.now(UTC) - timedelta(days=40)
    assert _record(outbox, now=old) is not None
    assert _record(outbox, dedupe_key="recent") is not None
    assert outbox.prune(datetime.now(UTC)) == 1
    assert outbox.summary("u1")["total"] == 1


# --- through the live platform ------------------------------------------------


def test_an_alert_the_user_did_not_opt_into_is_never_recorded(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.arm_execution()
    result = account.observe().json()
    assert result["state"] == "OBSERVED"
    assert result["alerts"] == []
    assert account.dashboard()["alerts"]["summary"]["total"] == 0


def test_opting_in_records_the_signal_and_the_entry(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("SIGNAL_ELIGIBLE", "EXECUTION_FILLED")
    account.arm_execution()
    account.observe()
    listed = account.get("/alerts").json()
    kinds = {alert["kind"] for alert in listed["alerts"]}
    assert kinds == {"SIGNAL_ELIGIBLE", "EXECUTION_FILLED"}
    assert all(alert["delivery"] == "RECORDED" for alert in listed["alerts"])
    assert listed["opted_in"] == ["EXECUTION_FILLED", "SIGNAL_ELIGIBLE"]


def test_the_dashboard_states_that_no_sending_channel_is_enabled(account):
    delivery = account.dashboard()["alerts"]["delivery"]
    assert delivery["channel"] == OUTBOX
    assert delivery["state"] == "RECORD_ONLY"
    assert "No push, email or webhook delivery is enabled" in delivery["detail"]


def test_an_unknown_alert_kind_cannot_be_opted_into(account):
    assert account.post(
        "/alerts/opt", {"kind": "ANYTHING", "enabled": True}
    ).status_code == 422


def test_a_source_failure_reported_by_the_agent_is_recorded_and_fails_closed(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("MONITORING_DEGRADED")
    reported = account.client.post(
        "/api/platform/agent/failure",
        json={"reason": "SOURCE_UNAVAILABLE", "timeframe": "M15"},
        headers=account.agent_headers(),
    )
    assert reported.status_code == 200, reported.text
    alerts = account.get("/alerts").json()["alerts"]
    assert {alert["kind"] for alert in alerts} == {"MONITORING_DEGRADED"}
    assert "SOURCE_UNAVAILABLE" in alerts[0]["detail"]
    # Reporting the same failure again is the same event, so it is one alert.
    assert account.client.post(
        "/api/platform/agent/failure",
        json={"reason": "SOURCE_UNAVAILABLE", "timeframe": "M15"},
        headers=account.agent_headers(),
    ).status_code == 200
    assert len(account.get("/alerts").json()["alerts"]) == 1


def test_stopping_monitoring_is_itself_an_alert(account):
    account.approve("M15")
    account.monitor("M15")
    account.opt_in("MONITORING_STOPPED")
    account.monitor("M15", enabled=False)
    alerts = account.get("/alerts").json()["alerts"]
    assert [alert["kind"] for alert in alerts] == ["MONITORING_STOPPED"]
    assert "M15" in alerts[0]["subject"]
    assert "no entry will be considered" in alerts[0]["detail"].lower()


def test_a_host_that_went_silent_is_recorded_when_it_reports_again(account, deployment):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("AGENT_NOT_REPORTING")
    # The host is seen, then says nothing for far longer than the heartbeat
    # window. Nothing observes that silence as it happens; the gap is a fact
    # only the next request can establish.
    assert account.heartbeat().status_code == 200
    silent_since = datetime.now(UTC) - timedelta(hours=3)
    store = Store(Path(os.environ["VSIGNAL_PLATFORM_DB"]))
    with store.open() as db:
        db.execute("UPDATE agents SET last_seen=?", (silent_since.isoformat(),))

    assert account.heartbeat().status_code == 200
    alerts = account.get("/alerts").json()["alerts"]
    assert [alert["kind"] for alert in alerts] == ["AGENT_NOT_REPORTING"]
    assert "nothing was entered" in alerts[0]["detail"]
    # The same gap reported twice is one alert, and a prompt report is none.
    assert account.heartbeat().status_code == 200
    assert len(account.get("/alerts").json()["alerts"]) == 1


def test_a_silent_host_raises_nothing_while_the_account_is_not_monitoring(account, deployment):
    account.enroll_agent()
    account.opt_in("AGENT_NOT_REPORTING")
    assert account.heartbeat().status_code == 200
    store = Store(Path(os.environ["VSIGNAL_PLATFORM_DB"]))
    with store.open() as db:
        db.execute(
            "UPDATE agents SET last_seen=?",
            ((datetime.now(UTC) - timedelta(hours=3)).isoformat(),),
        )
    assert account.heartbeat().status_code == 200
    # Monitoring is off: the host was not meant to be observing anything, so
    # its silence is not a failure.
    assert account.get("/alerts").json()["alerts"] == []


# --- handset delivery: every external step below is the test's own stand-in ----


def _pending(account, **headers) -> dict:
    return account.client.get("/api/platform/agent/mobile/pending",
                              headers={**account.agent_headers(), **headers}).json()


def _answer(account, alert_id, accepted, **extra):
    return account.client.post(
        "/api/platform/agent/mobile/receipt",
        json={"alert_id": alert_id, "accepted": accepted, **extra},
        headers=account.agent_headers())


def _paired_and_verified(account, monkeypatch) -> int:
    from app.platform import alerts as mobile

    monkeypatch.setattr(mobile, "MOBILE_SEND_AUTHORIZED", True)
    assert account.post(
        "/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"}).status_code == 200
    account.heartbeat()
    assert account.post("/alerts/mobile/test").status_code == 200
    test = _pending(account)["alerts"][0]
    assert test["message"].startswith("VSignal · MOBILE TEST · TEST · Notification test")
    assert account.post("/alerts/mobile/confirm",
                        {"alert_id": test["alert_id"]}).status_code == 409
    accepted = _answer(account, test["alert_id"], True).json()
    assert accepted == {"state": "TERMINAL_ACCEPTED_UNVERIFIED", "handset_confirmed": False}
    assert account.dashboard()["alerts"]["readiness"]["handset_verified_at"] is None
    assert account.post("/alerts/mobile/confirm",
                        {"alert_id": test["alert_id"]}).status_code == 200
    assert account.dashboard()["alerts"]["readiness"]["state"] == "READY"
    return test["alert_id"]


def test_sending_is_refused_with_reasons_while_unauthorized(account):
    account.enroll_agent()
    account.heartbeat()
    account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"})
    refused = account.post("/alerts/mobile/test")
    assert refused.status_code == 409 and "ENGINE_AUTHORIZED" in refused.text
    ready = account.dashboard()["alerts"]["readiness"]
    assert ready["state"] == "DISABLED" and not ready["can_test"]
    assert {g["code"] for g in ready["gates"] if g["state"] == "UNKNOWN"} == {
        "HOST_AUTHORIZED", "EA_READY"}
    assert _pending(account) == {"state": "DISABLED", "alerts": []}


def test_nothing_but_a_test_leaves_before_the_handset_is_confirmed(account, monkeypatch):
    from app.platform import alerts as mobile

    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("SIGNAL_ELIGIBLE")
    monkeypatch.setattr(mobile, "MOBILE_SEND_AUTHORIZED", True)
    account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"})
    account.observe()
    assert _pending(account)["alerts"] == []
    assert account.post("/alerts/mobile/confirm", {"alert_id": 1}).status_code == 409


def test_revocation_and_a_new_pairing_withdraw_everything(account, monkeypatch):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("SIGNAL_ELIGIBLE")
    test_id = _paired_and_verified(account, monkeypatch)
    account.observe()
    account.post("/alerts/mobile", {"enabled": False})
    assert _pending(account) == {"state": "DISABLED", "alerts": []}
    account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "WXYZ9876"})
    assert _pending(account)["alerts"] == []
    assert account.dashboard()["alerts"]["readiness"]["handset_verified_at"] is None
    assert account.post("/alerts/mobile/confirm", {"alert_id": test_id}).status_code == 409


def test_another_account_and_another_host_cannot_receive_or_answer(
    account, second_account, monkeypatch,
):
    account.enroll_agent()
    second_account.enroll_agent()
    test_id = _paired_and_verified(account, monkeypatch)
    second_account.heartbeat()
    assert _pending(second_account)["state"] == "DISABLED"
    assert _answer(second_account, test_id, True).status_code == 422
    agent = account.dashboard()["agents"][0]["agent_id"]
    assert second_account.post("/alerts/mobile", {
        "enabled": True, "metaquotes_id": "ABCD1234", "agent_id": agent}).status_code == 422
    assert second_account.post("/alerts/read", {"ids": [test_id], "read": True}).json() == {
        "changed": 0}
    # A revoked host closes delivery for the account that owned it.
    account.post("/agents/revoke", {"agent_id": agent})
    assert not account.dashboard()["alerts"]["readiness"]["can_test"]


def test_read_state_and_timeframe_choice_persist(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("SIGNAL_ELIGIBLE")
    account.observe()
    alerts = account.dashboard()["alerts"]
    assert alerts["summary"]["unread"] == 1 and alerts["recent"][0]["read_utc"] is None
    assert account.post("/alerts/read", {"read": True}).json()["changed"] == 1
    assert account.dashboard()["alerts"]["summary"]["unread"] == 0
    account.post("/alerts/read", {"ids": [alerts["recent"][0]["id"]], "read": False})
    assert account.dashboard()["alerts"]["summary"]["unread"] == 1
    account.post("/alerts/timeframe", {"timeframe": "H1", "enabled": False})
    account.approve("H1")
    account.monitor("H1")
    account.observe("H1")
    assert account.dashboard()["alerts"]["timeframes"] == {"M15": True, "H1": False}
    assert account.dashboard()["alerts"]["summary"]["total"] == 1


def _store_account(tmp_path):
    from app.platform.workspace import Workspace

    store = Store(tmp_path / "platform.db")
    user = store.create_user("sweep@example.test", "correct-horse-battery", datetime.now(UTC))
    root = tmp_path / "workspace"
    root.mkdir(mode=0o700)
    workspace = Workspace.__new__(Workspace)
    object.__setattr__(workspace, "user_id", user)
    object.__setattr__(workspace, "root", root)
    return store, user, workspace


def _row(workspace, now, **values):
    body = dict(intent_id="i1", created=now.isoformat(), trade_day="2026-01-01",
                account_mode="MT5_DEMO", direction="BUY", lot="0.01", entry="2700",
                status="OPEN", timeframe="M15", origin="AUTO", closed=None, exit_price=None,
                exit_reason=None, net=None, refusals="[]")
    body.update(values)
    with workspace.store()._connect() as db:
        db.execute(f"INSERT OR REPLACE INTO exec_orders ({','.join(body)}) "
                   f"VALUES ({','.join('?' * len(body))})", tuple(body.values()))


def test_order_alerts_follow_the_ledger_and_name_their_evidence(tmp_path):
    from app.platform.alert_events import sweep

    store, user, workspace = _store_account(tmp_path)
    for kind in ("EXECUTION_FILLED", "EXECUTION_REJECTED", "POSITION_CLOSED_STOP"):
        store.set_setting(user, f"alert:{kind}", "ON")  # choices saved before the new kinds
    now = datetime.now(UTC)
    outbox = Outbox(store.open)

    def kinds():
        return {row["kind"]: row["context"].get("evidence") for row in outbox.list(user)}

    # A broker answer still in flight is not an alert, and is never called a rejection.
    _row(workspace, now, status="UNCERTAIN")
    sweep(store, workspace, now)
    assert kinds() == {}
    sweep(store, workspace, now + timedelta(minutes=3))
    assert kinds() == {"EXECUTION_UNCERTAIN": "ATTEMPTED"}
    _row(workspace, now)
    for _ in range(2):
        sweep(store, workspace, now + timedelta(minutes=4))
    assert kinds()["EXECUTION_FILLED"] == "BROKER_CONFIRMED" and len(outbox.list(user)) == 2
    # A time-limit close is neither a target nor a stop.
    _row(workspace, now, status="CLOSED", closed=now.isoformat(), exit_price="2701",
         exit_reason="TIME_LIMIT", net="1.00")
    _row(workspace, now, intent_id="i2", account_mode="SIMULATED")
    _row(workspace, now, intent_id="i3", status="BLOCKED")
    _row(workspace, now - timedelta(days=3), intent_id="old")
    sweep(store, workspace, now + timedelta(minutes=5))
    rows = outbox.list(user)
    assert kinds()["POSITION_CLOSED_OTHER"] == "BROKER_CONFIRMED"
    assert "POSITION_CLOSED_STOP" not in kinds()
    assert {r["context"]["evidence"] for r in rows if r["context"]["intent_id"] == "i2"} == {
        "SIMULATED"}
    assert kinds()["EXECUTION_REJECTED"] == "PLANNED_NOT_SENT"
    assert not any(r["context"]["intent_id"] == "old" for r in rows)


def test_risk_alerts_need_the_limit_itself(tmp_path):
    from app.local_gold_exec import trading_day
    from app.platform.alert_events import sweep

    store, user, workspace = _store_account(tmp_path)
    for kind in ("RISK_LIMIT_REACHED", "MAX_POSITIONS_REACHED", "TP_COOLDOWN"):
        store.set_setting(user, f"alert:{kind}", "ON")
    now = datetime.now(UTC)
    ledger = workspace.store()
    ledger.save_settings(ledger.settings().model_copy(update={
        "mode": "SIMULATED", "auto_timeframes": ["M15"], "max_concurrent": 1,
        "daily_limit_unit": "USD"}))
    day = trading_day(now).isoformat()
    outbox = Outbox(store.open)

    def kinds():
        return {row["kind"] for row in outbox.list(user)}

    closed = dict(trade_day=day, status="CLOSED", closed=now.isoformat(), account_mode="SIMULATED")
    _row(workspace, now, **closed, exit_reason="SL", net="-0.01")
    sweep(store, workspace, now)
    assert kinds() == set()  # down on the day is not a limit reached
    limit = ledger.settings().daily_loss_limit_usd
    _row(workspace, now, **closed, exit_reason="SL", net=str(-limit))
    _row(workspace, now, intent_id="t", **closed, exit_reason="TP", net="0.00")
    _row(workspace, now, intent_id="o", trade_day=day, account_mode="SIMULATED")
    sweep(store, workspace, now)
    assert kinds() >= {"RISK_LIMIT_REACHED", "MAX_POSITIONS_REACHED", "TP_COOLDOWN"}


def test_switch_transitions_are_seen_whoever_made_them(tmp_path):
    from app.platform.alert_events import sweep

    store, user, workspace = _store_account(tmp_path)
    for kind in ("KILL_SWITCH_ENGAGED", "MONITORING_STARTED", "MONITORING_STOPPED"):
        store.set_setting(user, f"alert:{kind}", "ON")
    now = datetime.now(UTC)
    outbox = Outbox(store.open)
    ledger = workspace.store()
    ledger.set_killed(False)
    sweep(store, workspace, now)
    assert outbox.list(user) == []  # the first look is a baseline, not an event
    ledger.set_killed(True)  # as the launcher's cutoff does, outside any request
    store.set_setting(user, "monitoring:M15", "ON")
    for _ in range(2):
        sweep(store, workspace, now)
    store.set_setting(user, "monitoring:M15", "OFF")
    sweep(store, workspace, now)
    assert sorted(row["kind"] for row in outbox.list(user)) == [
        "KILL_SWITCH_ENGAGED", "MONITORING_STARTED", "MONITORING_STOPPED"]


def test_a_native_session_that_is_over_is_one_alert(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from app.platform import workspace as module
    from app.platform.alert_events import sweep

    store, user, workspace = _store_account(tmp_path)
    store.set_setting(user, "alert:SESSION_EXPIRED", "ON")
    now = datetime.now(UTC)
    grant = SimpleNamespace(valid_from_utc=now - timedelta(minutes=1),
                            valid_until_utc=now + timedelta(minutes=5))
    monkeypatch.setattr(module.Workspace, "read_only_full_book_approval", lambda _self: grant)
    sweep(store, workspace, now)
    for _ in range(2):
        sweep(store, workspace, now + timedelta(minutes=6))
    rows = Outbox(store.open).list(user)
    assert [row["kind"] for row in rows] == ["SESSION_EXPIRED"]


def test_gaps_expiry_recovery_and_the_optional_summary_come_from_the_journal():
    from types import SimpleNamespace

    from app.platform.alert_events import observed_cycle

    now = datetime(2026, 1, 5, 3, 0, tzinfo=UTC)
    bar = now - timedelta(minutes=15)

    def cycle(minutes, verification, direction, recorded=now):
        return {"bar_open_utc": (bar - timedelta(minutes=minutes)).isoformat(),
                "verification": verification, "direction": direction,
                "recorded_utc": recorded.isoformat()}

    history = [cycle(0, "VERIFIED", "NO_TRADE"), cycle(15, "MISSED", "NONE"),
               cycle(30, "VERIFIED", "BUY"),
               cycle(45, "VERIFIED", "NO_TRADE", now - timedelta(days=1))]
    journal = SimpleNamespace(cycle_history=lambda limit: history[:limit])
    import tempfile

    store = Store(Path(tempfile.mkdtemp()) / "platform.db")
    outbox = Outbox(store.open)
    outbox.set_state("u1", "degraded:M15", "2026-01-05T02:00:00+00:00")
    seen = []
    result = {"cycle": "RECORDED", "verification": "VERIFIED", "direction": "NO_TRADE"}
    observed_cycle(journal, "M15", bar, result, now, outbox=outbox, user_id="u1",
                   emit=lambda **event: seen.append(event["kind"]))
    assert seen == ["CANDLE_MISSED", "SIGNAL_EXPIRED", "MONITORING_RECOVERED", "NO_TRADE_SUMMARY"]
    seen.clear()
    observed_cycle(journal, "M15", bar, {**result, "cycle": "DUPLICATE"}, now, outbox=outbox,
                   user_id="u1", emit=lambda **event: seen.append(event["kind"]))
    assert seen == []


def test_a_repeated_candle_is_not_reported_as_degraded(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("MONITORING_DEGRADED")
    account.observe()
    account.observe()
    assert account.get("/alerts").json()["alerts"] == []


def test_stale_ambiguous_and_retryable_messages(outbox: Outbox):
    queue = MobileOutbox(outbox._connect)
    now = datetime.now(UTC)
    # Stale: a signal whose candle has passed, or an event found late, never leaves.
    assert queue.prepare("u", 1, "SIGNAL_ELIGIBLE", "M15 BUY", now,
                         expires=now - timedelta(seconds=1)) == "EXPIRED"
    assert queue.prepare("u", 2, "EXECUTION_FILLED", "M15 BUY", now,
                         occurred=now - timedelta(hours=1)) == "EXPIRED"
    assert queue.prepare("u", 3, "SIGNAL_ELIGIBLE", "M15 BUY", now,
                         expires=now + timedelta(minutes=2)) == "HELD"
    assert queue.lease("u", "a", now + timedelta(minutes=2), test_only=False) == []
    # A row from before expiry existed is never treated as current.
    with outbox._connect() as db:
        db.execute("INSERT INTO mobile_prepared (user_id, alert_id, created_utc, message, state) "
                   "VALUES ('u', 4, ?, 'VSignal · old', 'HELD')", (now.isoformat(),))
    assert queue.lease("u", "a", now, test_only=False) == []
    # Critical first; one in flight; a lost answer is unknown and is never sent again.
    queue.prepare("u", 5, "EXECUTION_FILLED", "M15 BUY", now)
    queue.prepare("u", 6, "KILL_SWITCH_ENGAGED", "Kill switch", now)
    assert queue.lease("u", "a", now, test_only=False)[0]["alert_id"] == 6
    assert MobileOutbox(outbox._connect).lease("u", "a", now, test_only=False) == []  # restart
    later = now + timedelta(minutes=6)
    assert queue.lease("u", "a", later, test_only=False)[0]["alert_id"] == 5
    with pytest.raises(ValueError):
        queue.receipt("u", "other", 6, True, later)
    assert queue.receipt("u", "a", 6, False, later, code=4518) == "FAILED_NO_RETRY"
    # Definitely not sent: bounded retries, each a new attempt, never early.
    for attempt in (1, 2):
        assert queue.receipt("u", "a", 5, False, later, attempt=attempt, code=4518) == "HELD"
        assert queue.lease("u", "a", later, test_only=False) == []
        later += timedelta(minutes=attempt, seconds=1)
        assert queue.lease("u", "a", later, test_only=False)[0]["attempt"] == attempt + 1
    assert queue.receipt("u", "a", 5, False, later, attempt=3, code=4518) == "FAILED_NO_RETRY"


def test_repeating_conditions_cool_down_and_critical_keeps_its_room(outbox: Outbox):
    queue = MobileOutbox(outbox._connect)
    now = datetime.now(UTC)

    def prepare(i, kind, at=now, timeframe="M15"):
        return queue.prepare("u", i, kind, "subject", at, timeframe=timeframe)

    assert prepare(1, "BROKER_DATA_STALE") == "HELD"
    assert prepare(2, "BROKER_DATA_STALE") == "COOLDOWN"
    assert prepare(3, "BROKER_DATA_STALE", timeframe="H1") == "HELD"
    assert prepare(4, "BROKER_DATA_STALE", now + timedelta(minutes=16)) == "HELD"
    assert [prepare(i, "EXECUTION_FILLED") for i in range(5, 13)][-1] == "RATE_LIMITED"
    assert prepare(20, "EXECUTION_UNCERTAIN") == "HELD"
    # Dispatch stays under the terminal's ten calls a minute.
    sent = 0
    for _ in range(15):
        for row in queue.lease("u", "a", now, test_only=False):
            sent += 1
            queue.receipt("u", "a", row["alert_id"], True, now)
    assert sent == 6


def test_an_interrupted_record_is_finished_after_a_restart(tmp_path):
    from app.platform.alert_events import sweep

    store, user, workspace = _store_account(tmp_path)
    now = datetime.now(UTC)
    outbox = Outbox(store.open)
    assert _record(outbox, user_id=user, now=now - timedelta(minutes=2)) is not None
    sweep(store, workspace, now)
    assert outbox.list(user)[0]["delivery"] == "RECORDED"


def test_an_older_database_gains_the_new_columns_and_keeps_its_rows(tmp_path):
    store = Store(tmp_path / "platform.db")
    with store.open() as db:
        db.executescript("""
            CREATE TABLE alert_outbox (id INTEGER PRIMARY KEY, user_id TEXT NOT NULL,
              created TEXT NOT NULL, kind TEXT NOT NULL, severity TEXT NOT NULL,
              dedupe_key TEXT NOT NULL, subject TEXT NOT NULL, detail TEXT NOT NULL,
              context TEXT NOT NULL DEFAULT '{}', channel TEXT NOT NULL, delivery TEXT NOT NULL,
              attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT, UNIQUE (user_id, dedupe_key));
            INSERT INTO alert_outbox VALUES (1,'u','2026-01-01T00:00:00+00:00','EXECUTION_FILLED',
              'INFO','k','s','d','{}','OUTBOX','RECORDED',1,NULL);
            CREATE TABLE mobile_prepared (user_id TEXT NOT NULL, alert_id INTEGER NOT NULL,
              created_utc TEXT NOT NULL, message TEXT NOT NULL, state TEXT NOT NULL,
              PRIMARY KEY(user_id, alert_id));""")
    for _ in range(2):
        assert Outbox(store.open).list("u")[0]["read_utc"] is None


def test_notification_code_cannot_reach_order_execution():
    import ast

    import app.platform.alert_events as events
    import app.platform.alerts as alerts

    for module in (alerts, events):
        tree = ast.parse(Path(module.__file__).read_text())
        names = {alias.name for node in ast.walk(tree)
                 if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
        assert not names & {"submit", "auto_tick", "order_send", "Mt5DemoBroker", "DemoCommands"}
        calls = {node.func.attr for node in ast.walk(tree)
                 if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
        assert not calls & {"order_send", "set_killed", "save_settings", "reserve_intent", "mark"}
    assert alerts.MOBILE_SEND_AUTHORIZED is False
