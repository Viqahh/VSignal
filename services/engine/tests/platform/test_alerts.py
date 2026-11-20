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
    from app.platform import alerts as mobile

    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    account.arm_execution()
    account.opt_in("SIGNAL_ELIGIBLE")
    account.post("/alerts/mobile", {"enabled": True, "metaquotes_id": "ABCD1234"})
    assert account.observe().status_code == 200
    monkeypatch.setattr(mobile, "MOBILE_SEND_AUTHORIZED", True)
    pending = account.client.get("/api/platform/agent/mobile/pending",
                                 headers=account.agent_headers()).json()
    assert pending["state"] == "READY" and len(pending["alerts"]) == 1
    alert_id = pending["alerts"][0]["alert_id"]
    receipt = {"alert_id": alert_id, "accepted": False}
    first = account.client.post("/api/platform/agent/mobile/receipt", json=receipt,
                                headers=account.agent_headers())
    assert first.json()["state"] == "FAILED_NO_RETRY"
    assert account.client.post("/api/platform/agent/mobile/receipt", json=receipt,
                               headers=account.agent_headers()).status_code == 200
    assert account.client.get("/api/platform/agent/mobile/pending",
                              headers=account.agent_headers()).json()["alerts"] == []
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
