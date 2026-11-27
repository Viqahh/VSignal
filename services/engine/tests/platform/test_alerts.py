"""Smart alerts: opt-in, one event one alert, and a failure that is recorded."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.platform.alerts import (
    OPTABLE,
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
        "Victory AI · SIGNAL ELIGIBLE · M15 BUY verified"
    )
    assert queue.prepare("u1", 1, "SIGNAL_ELIGIBLE", "M15 BUY verified", now) == "HELD"
    assert queue.prepare("u1", 1, "SIGNAL_ELIGIBLE", "M15 BUY verified", now) == "ALREADY_PREPARED"
    assert [queue.prepare("u1", i, "SIGNAL_ELIGIBLE", "M15 BUY verified", now)
            for i in range(2, 12)] == ["HELD"] * 10
    assert queue.prepare("u2", 1, "SIGNAL_ELIGIBLE", "H1 SELL verified", now) == "HELD"
    with outbox._connect() as db:
        held = db.execute("SELECT COUNT(*) FROM mobile_prepared WHERE state='HELD'").fetchone()[0]
        assert held == 12


def test_only_handed_over_mobile_alerts_spend_hourly_budget(outbox: Outbox):
    queue = MobileOutbox(outbox._connect)
    now = datetime.now(UTC)
    for i in range(10):
        assert queue.prepare("u", i, "SIGNAL_ELIGIBLE", "subject", now) == "HELD"
    assert queue.prepare("u", 10, "SIGNAL_ELIGIBLE", "subject", now) == "HELD"
    with outbox._connect() as db:
        db.execute("UPDATE mobile_prepared SET attempts=1, dispatched_utc=?, "
                   "state='TERMINAL_ACCEPTED_UNVERIFIED' WHERE user_id='u' AND alert_id<10",
                   (now.isoformat(),))
    assert queue.prepare("u", 11, "SIGNAL_ELIGIBLE", "subject", now) == "RATE_LIMITED"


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
    row = pending["alerts"][0]
    for _ in range(2):  # a repeated answer is the same answer
        assert _answer(account, row, False, code=4515).json()["state"] == "FAILED_NO_RETRY"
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


def _grant(**values):
    """A stand-in wider than any real grant, so the queue rules are tested on their own."""
    from types import SimpleNamespace

    now = datetime.now(UTC)
    return SimpleNamespace(**{
        "scope": "STUB", "grant_id": "cd" * 16, "max_messages": 1000, "kinds": tuple(OPTABLE), "valid_from_utc": now - timedelta(minutes=1),
        "valid_until_utc": now + timedelta(days=1), **values})


def _open(monkeypatch, account=None):
    """Both the static gate and the owner's grant, stubbed on for one test."""
    monkeypatch.setattr("app.platform.alerts.MOBILE_SEND_AUTHORIZED", True)
    if account is not None:
        monkeypatch.setattr("app.api.platform._mobile_grant",
                            lambda _ws, _now: (_grant(device_id=account.device), ""))


def _ready(account) -> None:
    """What the host and terminal report once the ID is held and the notify-only EA runs."""
    store = Store(Path(os.environ["VSIGNAL_PLATFORM_DB"]))
    user = account.dashboard()["account_id"]
    pairing = store.setting(user, "mobile:pairing_id")
    assert account.client.post("/api/platform/agent/heartbeat", json={
        "status": "RUNNING", "host": {"mobile_gate": True, "mobile_pairing": pairing or None}},
        headers=account.agent_headers()).status_code == 200
    _book(account)


def _book(account, at=None, **ea) -> None:
    import json

    from app.platform.identity import Principal
    from app.platform.workspace import Workspace

    facts = dict(order_code=False, notify_code=True, notify_enabled=True, terminal_push=True,
                 read_only=True)
    facts.update(ea)
    user = account.dashboard()["account_id"]
    workspace = Workspace.of(Principal(user_id=user, kind="SESSION", email=""))
    workspace.demo_state_path().write_text(json.dumps({
        "read_at_utc": (at or datetime.now(UTC)).isoformat(), "ea": facts}))


def _agent(account, path, body=None):
    return account.client.request(
        "GET" if body is None else "POST", f"/api/platform/agent/mobile/{path}", json=body,
        headers=account.agent_headers())


def _pending(account) -> dict:
    """Status, then a lease: what the host does when it holds no message."""
    status = _agent(account, "status").json()
    if status["state"] != "READY":
        return {**status, "alerts": []}
    return {**status, **_agent(account, "lease", {"pairing_id": status["pairing_id"]}).json()}


def _answer(account, row, accepted, **extra):
    return _agent(account, "receipt", {
        **{name: row[name] for name in ("alert_id", "attempt", "pairing_id")},
        "accepted": accepted, **extra})


def _valid(account, row) -> bool:
    return _agent(account, "validate", {
        name: row[name] for name in ("alert_id", "attempt", "pairing_id")}).json()["valid"]


def _queue(connect, user="u", agent="a"):
    """A queue whose account is paired, confirmed and opted in, with sending stubbed on."""
    queue = MobileOutbox(connect)
    pairing = "ab" * 16
    with connect() as db:
        db.execute("INSERT INTO agents (id, user_id, label, device_id, token_hash, created) "
                   "VALUES (?, ?, 'host', 'device', 'hash', '')", (agent, user))
    queue.pair(user, {"id_hash": "x", "agent_id": agent}, datetime.now(UTC))
    with connect() as db:
        db.executemany("INSERT OR REPLACE INTO user_settings VALUES (?, ?, ?)", [
            (user, "mobile:pairing_id", pairing), (user, "mobile:verified_pairing", pairing),
            *[(user, f"alert:{kind}", "ON") for kind in KINDS]])
    return queue, pairing


def _paired_and_verified(account, monkeypatch) -> dict:
    _open(monkeypatch, account)
    assert account.post(
        "/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"}).status_code == 200
    account.heartbeat()
    _ready(account)
    assert account.post("/alerts/mobile/test").status_code == 200
    test = _pending(account)["alerts"][0]
    assert test["message"].startswith("Victory AI · MOBILE TEST · TEST · Notification test")
    assert account.post("/alerts/mobile/confirm",
                        {"alert_id": test["alert_id"]}).status_code == 409
    accepted = _answer(account, test, True).json()
    assert accepted == {"state": "TERMINAL_ACCEPTED_UNVERIFIED", "handset_confirmed": False}
    assert account.dashboard()["alerts"]["readiness"]["handset_verified_at"] is None
    assert account.post("/alerts/mobile/confirm",
                        {"alert_id": test["alert_id"]}).status_code == 200
    assert account.dashboard()["alerts"]["readiness"]["state"] == "READY"
    return test


def test_sending_is_refused_with_reasons_while_unauthorized(account):
    account.enroll_agent()
    account.heartbeat()
    account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"})
    refused = account.post("/alerts/mobile/test")
    assert refused.status_code == 409 and "ENGINE_AUTHORIZED" in refused.text
    ready = account.dashboard()["alerts"]["readiness"]
    assert ready["state"] == "DISABLED" and not ready["can_test"]
    assert {g["code"] for g in ready["gates"] if g["state"] == "UNKNOWN"} == {
        "HOST_AUTHORIZED", "HOST_ID_HELD", "EA_READY"}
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
    test = _paired_and_verified(account, monkeypatch)
    account.observe()
    account.post("/alerts/mobile", {"enabled": False})
    assert _pending(account) == {"state": "DISABLED", "alerts": []}
    account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "WXYZ9876"})
    assert _pending(account)["alerts"] == []
    assert account.dashboard()["alerts"]["readiness"]["handset_verified_at"] is None
    assert account.post("/alerts/mobile/confirm", {"alert_id": test["alert_id"]}).status_code == 409


def test_another_account_and_another_host_cannot_receive_or_answer(
    account, second_account, monkeypatch,
):
    account.enroll_agent()
    second_account.enroll_agent()
    test = _paired_and_verified(account, monkeypatch)
    second_account.heartbeat()
    assert _pending(second_account)["state"] == "DISABLED"
    assert _answer(second_account, test, True).json()["state"] == "REFUSED"
    assert not _valid(second_account, test)
    agent = account.dashboard()["agents"][0]["agent_id"]
    assert second_account.post("/alerts/mobile", {
        "enabled": True, "metaquotes_id": "ABCD1234", "agent_id": agent}).status_code == 422
    assert second_account.post("/alerts/read", {"ids": [test["alert_id"]], "read": True}).json() == {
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
    import tempfile

    journal = SimpleNamespace(cycle_history=lambda limit: history[:limit],
                              path=Path(tempfile.mkdtemp()) / "journal-M15.db")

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


def test_a_candle_the_broker_was_closed_for_is_not_reported_as_missed():
    import tempfile
    from types import SimpleNamespace

    from app.platform.alert_events import observed_cycle

    # Sunday 23:15 UTC: the published week opens Monday 01:01 at UTC+2.
    now = datetime(2026, 1, 4, 23, 15, tzinfo=UTC)
    bar = now - timedelta(minutes=15)
    history = [{"bar_open_utc": (bar - timedelta(minutes=15 * n)).isoformat(),
                "verification": "MISSED", "direction": "NONE", "recorded_utc": now.isoformat()}
               for n in range(1, 90)]
    folder = Path(tempfile.mkdtemp())
    (folder / "mt5-demo-state.json").write_text(json.dumps({
        "broker_utc_offset_seconds": 7200, "symbol_spec": {"sessions": "MON:3660-86340;"}}))
    seen = []
    store = Store(folder / "platform.db")
    observed_cycle(SimpleNamespace(cycle_history=lambda limit: history[:limit],
                                   path=folder / "journal-M15.db"), "M15", bar,
                   {"cycle": "RECORDED", "verification": "BROKER_VERIFIED",
                    "direction": "NO_TRADE"}, now, outbox=Outbox(store.open), user_id="u1",
                   emit=lambda **event: seen.append(event["kind"]))
    assert seen == []


def test_a_bounded_alert_grant_releases_only_its_kinds_and_count_after_a_confirmed_test(
        tmp_path, monkeypatch):
    from app.platform.mobile_grant import MobileAlertsGrant

    monkeypatch.setattr("app.platform.alerts.MOBILE_SEND_AUTHORIZED", True)
    store, user, _ = _store_account(tmp_path)
    now = datetime.now(UTC)
    device = "vsignal-test-device-0123456789"
    store.redeem_enrollment(store.create_enrollment(user, "mac", now), device, now)
    agent = store.agents(user, now)[0]["agent_id"]
    queue = MobileOutbox(store.open)
    queue.pair(user, {"id_hash": "x", "id_suffix": "YZ", "agent_id": agent}, now)
    pairing = store.settings(user)["mobile:pairing_id"]
    for kind in ("BROKER_SIGNAL_OBSERVED", "KILL_SWITCH_ENGAGED"):
        store.set_setting(user, f"alert:{kind}", "ON")
    grant = MobileAlertsGrant(
        scope="MOBILE_ALERTS_BOUNDED", grant_id="ab" * 16, review_id="ALERTS-0001", user_id=user,
        device_id=device, account_binding="cd" * 16, account_masked="****123",
        valid_from_utc=now - timedelta(minutes=1), valid_until_utc=now + timedelta(hours=8),
        max_messages=2, kinds=("BROKER_SIGNAL_OBSERVED",))
    put = lambda n, kind: queue.prepare(user, n, kind, "x", now, pairing_id=pairing)  # noqa: E731
    put(1, "BROKER_SIGNAL_OBSERVED")
    put(2, "KILL_SWITCH_ENGAGED")
    lease = lambda: queue.lease(user, agent, pairing, now, grant)  # noqa: E731
    assert lease() == []  # nothing but a test before the handset is confirmed
    put(3, "MOBILE_TEST")
    assert [row["alert_id"] for row in lease()] == [3]
    queue.receipt(user, agent, 3, True, now, pairing_id=pairing)
    assert lease() == []
    assert queue.confirm_test(user, 3, now)
    assert [row["alert_id"] for row in lease()] == [1]  # never the kind the owner did not name
    queue.receipt(user, agent, 1, True, now, pairing_id=pairing)
    put(4, "BROKER_SIGNAL_OBSERVED")
    assert lease() == []  # the count is spent


@pytest.mark.parametrize("change", [
    {"max_messages": 51}, {"kinds": ()}, {"kinds": ("MOBILE_TEST",)}, {"scope": "MOBILE_TEST_ONLY"},
    {"hours": 25}])
def test_an_alert_grant_is_bounded(change):
    from pydantic import ValidationError

    from app.platform.mobile_grant import MobileAlertsGrant

    now = datetime.now(UTC)
    hours = change.pop("hours", 24)
    with pytest.raises(ValidationError):
        MobileAlertsGrant(**{
            "scope": "MOBILE_ALERTS_BOUNDED", "grant_id": "ab" * 16, "review_id": "ALERTS-0001",
            "user_id": "ab" * 16, "device_id": "vsignal-test-device", "account_binding": "cd" * 16,
            "account_masked": "****123", "valid_from_utc": now,
            "valid_until_utc": now + timedelta(hours=hours), "max_messages": 1,
            "kinds": ("BROKER_SIGNAL_OBSERVED",), **change})


def test_a_repeated_candle_is_not_reported_as_degraded(account):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("MONITORING_DEGRADED")
    account.observe()
    account.observe()
    assert account.get("/alerts").json()["alerts"] == []


def test_stale_ambiguous_and_retryable_messages(outbox: Outbox, monkeypatch):
    _open(monkeypatch)
    queue, pairing = _queue(outbox._connect)
    now = datetime.now(UTC)
    # Stale: a signal whose candle has passed, or an event found late, never leaves.
    assert queue.prepare("u", 1, "SIGNAL_ELIGIBLE", "M15 BUY", now, pairing_id=pairing,
                         expires=now - timedelta(seconds=1)) == "EXPIRED"
    assert queue.prepare("u", 2, "EXECUTION_FILLED", "M15 BUY", now, pairing_id=pairing,
                         occurred=now - timedelta(hours=1)) == "EXPIRED"
    assert queue.prepare("u", 3, "SIGNAL_ELIGIBLE", "M15 BUY", now, pairing_id=pairing,
                         expires=now + timedelta(minutes=2)) == "HELD"
    assert queue.lease("u", "a", pairing, now + timedelta(minutes=2), _grant()) == []
    # A row from before expiry existed is never treated as current.
    with outbox._connect() as db:
        db.execute("INSERT INTO mobile_prepared (user_id, alert_id, created_utc, message, state) "
                   "VALUES ('u', 4, ?, 'VSignal · old', 'HELD')", (now.isoformat(),))
    assert queue.lease("u", "a", pairing, now, _grant()) == []
    # Critical first; one in flight; a lost answer is unknown and is never sent again.
    queue.prepare("u", 5, "EXECUTION_FILLED", "M15 BUY", now, pairing_id=pairing)
    queue.prepare("u", 6, "KILL_SWITCH_ENGAGED", "Kill switch", now, pairing_id=pairing)
    assert queue.lease("u", "a", pairing, now, _grant())[0]["alert_id"] == 6
    assert MobileOutbox(outbox._connect).lease("u", "a", pairing, now, _grant()) == []  # restart
    later = now + timedelta(minutes=6)
    assert queue.lease("u", "a", pairing, later, _grant())[0]["alert_id"] == 5
    with pytest.raises(ValueError):
        queue.receipt("u", "other", 6, True, later, pairing_id=pairing)
    assert queue.receipt("u", "a", 6, False, later, code=4518, pairing_id=pairing) == "FAILED_NO_RETRY"
    # Definitely not sent: bounded retries, each a new attempt, never early.
    for attempt in (1, 2):
        assert queue.receipt("u", "a", 5, False, later, attempt=attempt, code=4518, pairing_id=pairing) == "HELD"
        assert queue.lease("u", "a", pairing, later, _grant()) == []
        later += timedelta(minutes=attempt, seconds=1)
        assert queue.lease("u", "a", pairing, later, _grant())[0]["attempt"] == attempt + 1
    assert queue.receipt("u", "a", 5, False, later, attempt=3, code=4518, pairing_id=pairing) == "FAILED_NO_RETRY"


def test_repeating_conditions_cool_down_and_critical_keeps_its_room(outbox: Outbox, monkeypatch):
    _open(monkeypatch)
    queue, pairing = _queue(outbox._connect)
    now = datetime.now(UTC)

    def prepare(i, kind, at=now, timeframe="M15"):
        return queue.prepare("u", i, kind, "subject", at, timeframe=timeframe,
                             pairing_id=pairing)

    assert prepare(1, "BROKER_DATA_STALE") == "HELD"
    assert prepare(2, "BROKER_DATA_STALE") == "COOLDOWN"
    assert prepare(3, "BROKER_DATA_STALE", timeframe="H1") == "HELD"
    assert prepare(4, "BROKER_DATA_STALE", now + timedelta(minutes=16)) == "HELD"
    assert [prepare(i, "EXECUTION_FILLED") for i in range(5, 13)][-1] == "HELD"
    assert prepare(20, "EXECUTION_UNCERTAIN") == "HELD"
    # Dispatch stays under the terminal's ten calls a minute.
    sent = 0
    for _ in range(15):
        for row in queue.lease("u", "a", pairing, now, _grant()):
            sent += 1
            queue.receipt("u", "a", row["alert_id"], True, now, pairing_id=pairing)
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


# --- pairing generations, present choices and lease isolation -------------------


def _pair(account, metaquotes_id):
    answer = account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": metaquotes_id})
    assert answer.status_code == 200
    return answer.json()


def test_an_old_pairings_answer_never_authorizes_the_new_one(account, monkeypatch):
    _open(monkeypatch, account)
    account.enroll_agent()
    _pair(account, "ABCD1234")
    account.heartbeat()
    _ready(account)
    account.post("/alerts/mobile/test")
    old = _pending(account)["alerts"][0]
    # It is already with the terminal: that is said, not hidden.
    assert _pair(account, "WXYZ9876")["in_flight_not_recallable"] == 1
    assert not _valid(account, old)
    status = _agent(account, "status").json()
    assert status["pairing_id"] != old["pairing_id"]
    # The late answer is recorded as what it is, under its own pairing only.
    forged = {**old, "pairing_id": status["pairing_id"]}
    assert _answer(account, forged, True).json()["state"] == "REFUSED"
    assert _answer(account, old, True).json()["state"] == "TERMINAL_ACCEPTED_UNVERIFIED"
    assert account.post("/alerts/mobile/confirm",
                        {"alert_id": old["alert_id"]}).status_code == 409
    alerts = account.dashboard()["alerts"]
    assert alerts["readiness"]["state"] == "NOT_READY"
    assert alerts["last_test"]["current_pairing"] is False
    # The same ID paired again is a new generation too, and confirmation ends with it.
    account.post("/alerts/mobile", {"enabled": False})
    _pair(account, "ABCD1234")
    assert account.post("/alerts/mobile/confirm",
                        {"alert_id": old["alert_id"]}).status_code == 409
    assert _agent(account, "lease", {"pairing_id": old["pairing_id"]}).json() == {"alerts": []}


def test_a_not_sent_answer_after_revocation_is_not_queued_again(account, monkeypatch):
    _open(monkeypatch, account)
    account.enroll_agent()
    _pair(account, "ABCD1234")
    account.heartbeat()
    _ready(account)
    account.post("/alerts/mobile/test")
    old = _pending(account)["alerts"][0]
    account.post("/alerts/mobile", {"enabled": False})
    assert _answer(account, old, False, code=4518).json()["state"] == "REVOKED"


@pytest.mark.parametrize("change", [
    ("/alerts/opt", {"kind": "SIGNAL_ELIGIBLE", "enabled": False}),
    ("/alerts/timeframe", {"timeframe": "M15", "enabled": False}),
    ("/alerts/mobile", {"enabled": False}),
])
@pytest.mark.parametrize("dispatched", [False, True])
def test_a_changed_choice_wins_over_a_queued_message(account, monkeypatch, change, dispatched):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("SIGNAL_ELIGIBLE")
    _paired_and_verified(account, monkeypatch)
    account.observe()
    row = None
    if dispatched:
        row = _pending(account)["alerts"][0]
        assert _valid(account, row)
    assert account.post(*change).status_code == 200
    state = account.dashboard()["alerts"]["recent"][0]["mobile_state"]
    if dispatched:
        assert not _valid(account, row) and state == "DISPATCHED"  # not claimed as recalled
        assert _answer(account, row, False, code=90002).json()["state"] == "REVOKED"
    else:
        assert state == "REVOKED" and _pending(account)["alerts"] == []
    if change[1].get("kind"):  # opting in again does not revive it
        account.opt_in("SIGNAL_ELIGIBLE")
        assert _pending(account)["alerts"] == []


def test_a_choice_changed_outside_the_api_still_stops_the_lease(outbox: Outbox, monkeypatch):
    _open(monkeypatch)
    queue, pairing = _queue(outbox._connect)
    now = datetime.now(UTC)
    queue.prepare("u", 1, "EXECUTION_FILLED", "M15 BUY", now, pairing_id=pairing)
    with outbox._connect() as db:
        db.execute("UPDATE user_settings SET value='OFF' WHERE key='alert:EXECUTION_FILLED'")
    assert queue.lease("u", "a", pairing, now, _grant()) == []
    with outbox._connect() as db:
        assert db.execute("SELECT state FROM mobile_prepared").fetchone()[0] == "REVOKED"
        db.execute("UPDATE agents SET revoked=1")
    queue.prepare("u", 2, "KILL_SWITCH_ENGAGED", "Kill", now, pairing_id=pairing)
    assert queue.lease("u", "a", pairing, now, _grant()) == []


def test_checking_a_message_leases_nothing_and_ends_with_its_lease(outbox: Outbox, monkeypatch):
    _open(monkeypatch)
    queue, pairing = _queue(outbox._connect)
    now = datetime.now(UTC)
    for i in (1, 2):
        queue.prepare("u", i, "EXECUTION_FILLED", "M15 BUY", now, pairing_id=pairing)
    queue.lease("u", "a", pairing, now, _grant())
    late = now + timedelta(minutes=6)
    for moment, expected in ((now, True), (late, False), (late, False)):
        assert MobileOutbox(outbox._connect).valid("u", "a", pairing, 1, 1, moment) is expected
    with outbox._connect() as db:
        states = [row[0] for row in db.execute("SELECT state FROM mobile_prepared ORDER BY 1")]
    assert states == ["DISPATCHED", "HELD"]  # the check moved neither
    # After a restart the lease has lapsed: unknown, and only a late answer settles it.
    assert queue.lease("u", "a", pairing, late, _grant())[0]["alert_id"] == 2
    assert not queue.valid("u", "a", pairing, 1, 1, late)
    assert queue.receipt("u", "a", 1, True, late,
                         pairing_id=pairing) == "TERMINAL_ACCEPTED_UNVERIFIED"


def test_a_newer_candle_withdraws_only_the_older_signal(account, monkeypatch):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("SIGNAL_ELIGIBLE")
    _paired_and_verified(account, monkeypatch)
    account.observe()
    assert account.dashboard()["alerts"]["recent"][0]["mobile_state"] == "HELD"
    queue = MobileOutbox(Store(Path(os.environ["VSIGNAL_PLATFORM_DB"])).open)
    now = datetime.now(UTC)
    with queue.connect() as db:
        user = db.execute("SELECT user_id FROM mobile_prepared").fetchone()[0]
    queue.withdraw(user, "SIGNAL_ELIGIBLE", "M15", now)
    assert account.dashboard()["alerts"]["recent"][0]["mobile_state"] == "EXPIRED"


# --- owner-approved broker-first observation: monitoring only, off by default ------


def _signal(**values):
    from types import SimpleNamespace

    return SimpleNamespace(**{
        "verification": "BROKER_VERIFIED", "direction": "BUY", "timeframe": "M15",
        "bar_open_utc": datetime(2026, 1, 5, 3, 0, tzinfo=UTC), **values})


def test_the_broker_observation_is_off_until_the_user_opts_in(account, monkeypatch):
    from app.platform import alerts

    kind = "BROKER_SIGNAL_OBSERVED"
    # The approval covers this alert and nothing else.
    assert alerts.BROKER_SIGNAL_ALERT_APPROVED is True
    assert alerts.MOBILE_SEND_AUTHORIZED is False
    # Every other choice ON, SIGNAL_ELIGIBLE included, does not turn it on.
    account.opt_in(*[name for name in alerts.OPTABLE if name != kind])
    listed = account.dashboard()["alerts"]
    assert kind not in listed["opted_in"] and listed["proposed"] == []
    account.opt_in(kind)
    assert kind in account.dashboard()["alerts"]["opted_in"]
    assert account.dashboard()["execution"]["kill_switch"] is True
    # Withdrawing the contract closes it whatever the user saved.
    monkeypatch.setattr(alerts, "BROKER_SIGNAL_ALERT_APPROVED", False)
    assert kind not in account.dashboard()["alerts"]["opted_in"]
    assert account.post("/alerts/opt", {"kind": kind, "enabled": True}).status_code == 409


def test_the_broker_observation_is_monitoring_only_deduplicated_and_expires(tmp_path):
    from types import SimpleNamespace

    from app.platform import alert_events

    store, user, _ = _store_account(tmp_path)
    outbox = Outbox(store.open)
    now = datetime(2026, 1, 5, 3, 16, tzinfo=UTC)
    policy = SimpleNamespace(server="Any-Demo", symbol="XAUUSD.x")

    def observe(signal, at=now, policy=policy, frame="M15"):
        alert_events.broker_signal(signal, policy, frame, at, lambda **event: alert_events.record(
            outbox, user_id=user, settings=store.settings(user), now=at, **event))

    observe(_signal())
    assert outbox.list(user) == []  # not opted in
    store.set_setting(user, "alert:BROKER_SIGNAL_OBSERVED", "ON")
    for signal in (_signal(verification="VERIFIED"), _signal(direction="NO_TRADE"),
                   _signal(timeframe="H1")):
        observe(signal)
    observe(_signal(), now + timedelta(minutes=14))  # its candle is no longer the current one
    assert outbox.list(user) == []
    for _ in range(2):
        observe(_signal())
    row, = outbox.list(user)
    assert row["kind"] == "BROKER_SIGNAL_OBSERVED"
    assert row["context"]["evidence"] == "MONITORING_ONLY"
    assert row["context"]["execution_authorized"] is False
    assert row["context"]["expires_utc"] == "2026-01-05T03:30:00+00:00"
    assert "execution not authorized" in row["subject"]
    # Another broker's server or symbol, or another timeframe, is another event.
    observe(_signal(), policy=SimpleNamespace(server="Other-Demo", symbol="XAUUSD.x"))
    observe(_signal(), policy=SimpleNamespace(server="Any-Demo", symbol="GOLD"))
    observe(_signal(timeframe="H1"), frame="H1")
    assert len(outbox.list(user)) == 4
    text = mobile_message(row["kind"], row["subject"], evidence="MONITORING_ONLY", occurred=now)
    assert text == ("Victory AI · MONITORING ONLY · XAUUSD.x M15 BUY observed; execution not authorized"
                    " · 05/01 10:16 WIB")


# --- the owner's native one-message authorization ---------------------------------


def _native(workspace, monkeypatch, now, **values):
    """A real grant file and a matching read-only session, as the launcher writes them."""
    import json
    from types import SimpleNamespace

    from app.platform import mobile_grant
    from app.platform import workspace as module

    body = dict(scope="MOBILE_TEST_ONLY", grant_id="ef" * 16, review_id="review-0001",
                user_id=workspace.user_id, device_id="device-0123456789",
                account_binding="ab" * 16, account_masked="****123",
                valid_from_utc=now.isoformat(),
                valid_until_utc=(now + timedelta(minutes=30)).isoformat(), max_messages=1)
    body.update(values)
    path = workspace.root / mobile_grant.NAME
    path.unlink(missing_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT, 0o600)
    os.write(fd, json.dumps(body).encode())
    os.close(fd)
    session = SimpleNamespace(account_binding="ab" * 16, device_id="device-0123456789",
                              current=lambda _now: True)
    monkeypatch.setattr(module.Workspace, "read_only_full_book_approval", lambda _self: session)
    return path, session


def test_the_native_grant_is_bound_bounded_and_refused_beside_orders(tmp_path, monkeypatch):
    from app.platform import demo_bridge, mobile_grant

    _, user, workspace = _store_account(tmp_path)
    now = datetime.now(UTC)
    ledger = workspace.store()
    ledger.set_killed(True)
    assert mobile_grant.permitted(workspace, now) == (None, "NO_GRANT")  # default OFF
    path, session = _native(workspace, monkeypatch, now)

    def why(at=now):
        return mobile_grant.permitted(workspace, at)[1]

    assert why() == ""
    assert why(now - timedelta(seconds=1)) == why(now + timedelta(minutes=30)) == "NOT_CURRENT"
    path.chmod(0o644)
    assert why() == "NO_GRANT"
    for bad in ({"valid_until_utc": (now + timedelta(minutes=31)).isoformat()},
                {"max_messages": 2}, {"scope": "ANY"}, {"extra": 1}):
        _native(workspace, monkeypatch, now, **bad)
        assert why() == "NO_GRANT"
    _native(workspace, monkeypatch, now, user_id="f" * 32)
    assert why() == "BINDING_MISMATCH"
    path, session = _native(workspace, monkeypatch, now)
    session.account_binding = "cd" * 16
    assert why() == "NO_READ_ONLY_SESSION"
    session.account_binding = "ab" * 16
    for name in mobile_grant.ORDER_CONSTANTS:
        with monkeypatch.context() as patch:
            patch.setattr(demo_bridge, name, True)
            assert why() == "ORDER_CAPABILITY_PRESENT"
    for order in (workspace.demo_approval_path(), workspace.demo_session_grant_path()):
        order.write_text("{}")
        assert why() == "ORDER_CAPABILITY_PRESENT"
        order.unlink()
    ledger.set_killed(False)
    assert why() == "EXECUTION_NOT_OFF"
    ledger.set_killed(True)
    assert why() == ""
    path.unlink()  # revoked
    assert why() == "NO_GRANT"


def test_a_grant_releases_one_test_once_across_restarts(outbox: Outbox, monkeypatch):
    _open(monkeypatch)
    queue, pairing = _queue(outbox._connect)
    now = datetime.now(UTC)
    grant = _grant(scope="MOBILE_TEST_ONLY", valid_until_utc=now + timedelta(minutes=2))
    queue.prepare("u", 1, "KILL_SWITCH_ENGAGED", "Kill", now, pairing_id=pairing)
    queue.prepare("u", 2, "MOBILE_TEST", "Notification test", now, pairing_id=pairing)
    queue.prepare("u", 3, "MOBILE_TEST", "Notification test", now, pairing_id=pairing)
    row, = queue.lease("u", "a", pairing, now, grant)
    # Only a test, even though the handset was confirmed; and never past the grant's end.
    assert row["alert_id"] == 2 and row["expires_epoch"] <= grant.valid_until_utc.timestamp()
    # A certainly-unsent answer may retry the same message; a second one never leaves.
    queue.receipt("u", "a", 2, False, now, pairing_id=pairing, code=4518)
    later = now + timedelta(seconds=61)
    again, = MobileOutbox(outbox._connect).lease("u", "a", pairing, later, grant)
    assert (again["alert_id"], again["attempt"]) == (2, 2)
    queue.receipt("u", "a", 2, True, later, pairing_id=pairing, attempt=2)
    for _ in range(2):
        assert MobileOutbox(outbox._connect).lease("u", "a", pairing, later, grant) == []
    # A test queued before the window opened does not count as asked for in it.
    fresh = _grant(scope="MOBILE_TEST_ONLY", grant_id="aa" * 16, valid_from_utc=later)
    assert queue.lease("u", "a", pairing, later, fresh) == []


def test_without_the_native_grant_every_mobile_route_stays_closed(account, monkeypatch):
    monkeypatch.setattr("app.platform.alerts.MOBILE_SEND_AUTHORIZED", True)
    account.enroll_agent()
    _pair(account, "ABCD1234")
    account.heartbeat()
    ready = account.dashboard()["alerts"]["readiness"]
    assert ready["grant_refusal"] == "NO_GRANT" and not ready["can_test"]
    assert account.post("/alerts/mobile/test").status_code == 409
    assert _agent(account, "status").json() == {"state": "DISABLED"}
    assert _agent(account, "lease", {"pairing_id": "ab" * 16}).json() == {"alerts": []}
    assert not _valid(account, {"alert_id": 1, "attempt": 1, "pairing_id": "ab" * 16})
    # No route writes a grant.
    from app.main import app

    assert not [path for path in app.openapi()["paths"] if "grant" in path]
    root = Path(__file__).resolve().parents[2] / "app"
    writers = [path.name for path in root.rglob("*.py") if "mobile-test-grant" in path.read_text()]
    assert writers == ["mobile_grant.py"] and "write" not in (
        root / "platform/mobile_grant.py").read_text().lower().replace("written", "")


def test_one_test_per_grant_and_only_on_its_own_host(account, monkeypatch):
    _open(monkeypatch, account)
    account.enroll_agent()
    _pair(account, "ABCD1234")
    account.heartbeat()
    _ready(account)
    assert account.post("/alerts/mobile/test").status_code == 200
    assert account.post("/alerts/mobile/test").status_code == 429
    monkeypatch.setattr("app.api.platform._mobile_grant",
                        lambda _ws, _now: (_grant(device_id="another-device-0000"), ""))
    assert _agent(account, "status").json() == {"state": "DISABLED"}
    assert _agent(account, "lease", {"pairing_id": "ab" * 16}).json() == {"alerts": []}


def test_an_early_or_incomplete_request_spends_nothing(account, monkeypatch):
    _open(monkeypatch, account)
    account.enroll_agent()
    _pair(account, "ABCD1234")
    account.heartbeat()

    def blocked():
        answer = account.post("/alerts/mobile/test")
        assert answer.status_code == 409, answer.text
        ready = account.dashboard()["alerts"]["readiness"]
        assert not ready["can_test"]
        return {gate["code"] for gate in ready["gates"] if gate["state"] != "PASS"}

    # Pressed before the host holds the ID: the P1 failure. Nothing is queued or spent.
    assert {"HOST_ID_HELD", "EA_READY"} <= blocked()
    _ready(account)
    for fact in ({"notify_code": False}, {"notify_enabled": False}, {"terminal_push": False},
                 {"read_only": False}, {"order_code": True}):
        _book(account, **fact)
        assert "EA_READY" in blocked()
    _book(account, at=datetime.now(UTC) - timedelta(minutes=2))
    assert "EA_READY" in blocked()
    # The same ID again changes nothing; another one is a new device the host must match.
    _pair(account, "ABCD1234")
    _book(account)
    assert account.dashboard()["alerts"]["readiness"]["can_test"]
    _pair(account, "WXYZ9876")
    _book(account)
    assert "HOST_ID_HELD" in blocked()
    assert account.dashboard()["alerts"]["last_test"] is None
    _ready(account)
    assert account.post("/alerts/mobile/test").status_code == 200
    assert account.post("/alerts/mobile/test").status_code == 429  # one is waiting
    # Withdrawn before any hand-over, it spent nothing; handed over, it is spent for good.
    _pair(account, "QRST4567")
    _ready(account)
    assert account.post("/alerts/mobile/test").status_code == 200
    row = _pending(account)["alerts"][0]
    _answer(account, row, True)
    _pair(account, "MNOP2345")
    _ready(account)
    assert account.post("/alerts/mobile/test").status_code == 429


def test_an_old_or_foreign_host_report_is_no_report(account):
    from app.platform.alerts import host_report

    now = datetime.now(UTC)
    raw = ('{"agent_id": "a", "at": "%s", "mobile_pairing": "x"}' % now.isoformat())
    assert host_report({"host:report": raw}, "a", now)["mobile_pairing"] == "x"
    assert host_report({"host:report": raw}, "b", now) == {}
    assert host_report({"host:report": raw}, "a", now + timedelta(minutes=3)) == {}
    assert host_report({"host:report": "{"}, "a", now) == {}


def test_the_journey_names_the_next_step_and_never_invents_one(account):
    def steps():
        view = account.dashboard()
        return {item["code"]: item for item in view["journey"]}, view

    first, view = steps()
    assert view["observation_only"] is True
    assert [c for c, i in first.items() if i["state"] == "OK"] == []
    assert first["EA_BUILD"]["state"] == "UNKNOWN" and first["APPROVAL"]["reason"] == "NONE"
    account.enroll_agent()
    account.approve("M15")
    account.approve("H1")
    account.monitor("M15")
    account.client.post("/api/platform/agent/heartbeat", json={
        "status": "BLOCKED", "host": {"profile": "second", "terminal_fault": "wrong binding"}},
        headers=account.agent_headers())
    _book(account, order_code=True)
    now, _ = steps()
    assert now["HOST_REPORTING"] == {"code": "HOST_REPORTING", "state": "OK", "profile": "second"}
    assert now["TERMINAL"]["fault"] == "wrong binding" and now["TERMINAL"]["state"] == "TODO"
    assert now["APPROVAL"]["state"] == "OK" and now["EA_BUILD"]["state"] == "WARN"
    assert account.client.post("/api/platform/agent/heartbeat", json={
        "status": "RUNNING", "host": {"login": "1234"}},
        headers=account.agent_headers()).status_code == 422
