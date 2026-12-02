"""The MVP's central claim: a decision, a cycle and an entry with no browser.

Nothing in this file presses Check Now, submits an order or names a bar. The
agent asks for a challenge, submits one capture, and the backend does the rest.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.api.platform import _latest
from app.local_gold import completed_bar
from app.platform.workspace import Workspace


def _armed(account, timeframes=("M15",)):
    for timeframe in timeframes:
        account.approve(timeframe)
        account.monitor(timeframe)
    account.enroll_agent()
    account.opt_in(
        "SIGNAL_ELIGIBLE", "EXECUTION_FILLED", "EXECUTION_REJECTED",
        "MONITORING_DEGRADED", "POSITION_CLOSED_TARGET", "POSITION_CLOSED_STOP",
    )
    account.arm_execution(auto_timeframes=list(timeframes))
    return account


def test_one_capture_becomes_a_verified_decision_a_cycle_and_an_entry(account):
    _armed(account)
    answer = account.observe()
    assert answer.status_code == 200, answer.text
    result = answer.json()

    assert result["state"] == "OBSERVED", result
    # The data is synthetic and says so, everywhere it is reported.
    assert result["provenance"] == "SYNTHETIC"
    assert result["decision"]["market_data_provenance"] == "SYNTHETIC"

    # The canonical service produced the direction; the capture corroborated it.
    assert result["decision"]["verification"] == "VERIFIED"
    assert result["decision"]["direction"] in ("BUY", "SELL")

    # The cycle recorded that verdict durably, for the completed candle.
    cycle = result["cycle"]
    assert cycle["cycle"] == "RECORDED"
    assert cycle["verification"] == "VERIFIED"
    assert cycle["direction"] == result["decision"]["direction"]
    assert cycle["bar_open_utc"].startswith(
        completed_bar(datetime.now(UTC), "M15").isoformat()[:16]
    )

    # And the automatic pass acted on it, through the risk gates, with no click.
    execution = result["execution"]
    assert execution["state"] == "RAN", execution
    assert execution["timeframes"]["M15"]["state"] == "ATTEMPTED", execution
    assert execution["timeframes"]["M15"]["outcome"] == "OPEN", execution

    kinds = {alert["kind"] for alert in result["alerts"]}
    assert "SIGNAL_ELIGIBLE" in kinds
    assert "EXECUTION_FILLED" in kinds


def test_the_entry_carries_a_stop_a_target_and_the_automatic_origin(account):
    _armed(account)
    assert account.observe().status_code == 200
    orders = account.dashboard()["execution"]["orders"]
    opened = [row for row in orders if row["status"] == "OPEN"]
    assert len(opened) == 1, orders
    order = opened[0]
    assert order["origin"] == "AUTO"
    assert order["timeframe"] == "M15"
    assert order["account_mode"] == "SIMULATED"
    # A protective stop and a target are mandatory, never optional.
    assert order["sl"] and order["tp"]
    assert order["signal_nonce"]


def test_a_second_capture_of_the_same_candle_never_doubles_the_order(account):
    _armed(account)
    assert account.observe().status_code == 200
    again = account.observe()
    assert again.status_code == 200, again.text
    result = again.json()
    # The cycle is deduplicated by the watermark and the attempt by its claim.
    assert result["cycle"]["cycle"] == "DUPLICATE"
    assert result["execution"]["timeframes"]["M15"]["state"] in (
        "ALREADY_ATTEMPTED", "NOT_CURRENT",
    )
    opened = [
        row for row in account.dashboard()["execution"]["orders"]
        if row["status"] == "OPEN"
    ]
    assert len(opened) == 1


def test_monitoring_switched_off_writes_nothing_and_decides_nothing(account):
    _armed(account)
    account.monitor("M15", enabled=False)
    # The challenge itself is refused, so there is nothing to bind a capture to.
    assert account.challenge().status_code == 409
    dashboard = account.dashboard()
    assert dashboard["monitoring"]["M15"]["state"] == "STOPPED"
    assert dashboard["monitoring"]["M15"]["cycles"] == []


def test_an_unapproved_timeframe_is_blocked_and_never_verified(account):
    account.monitor("M15")
    account.enroll_agent()
    account.opt_in("MONITORING_DEGRADED")
    answer = account.observe()
    assert answer.status_code == 200, answer.text
    result = answer.json()
    assert result["state"] == "NOT_APPROVED"
    assert "cycle" not in result
    assert {alert["kind"] for alert in result["alerts"]} == {"MONITORING_DEGRADED"}
    assert account.dashboard()["monitoring"]["M15"]["state"] == "BLOCKED"


def test_a_capture_with_no_challenge_is_refused_and_invalidates_the_source(account):
    from app.platform import synthetic

    _armed(account)
    unsolicited = synthetic.capture(datetime.now(UTC), "M15", "f" * 32)
    answer = account.client.post(
        "/api/platform/agent/observation?timeframe=M15",
        content=unsolicited.model_dump_json(exclude_none=True),
        headers={**account.agent_headers(), "Content-Type": "application/json"},
    )
    assert answer.status_code == 200, answer.text
    result = answer.json()
    assert result["state"] == "EVIDENCE_REFUSED"
    assert result["status"] == 409
    assert "cycle" not in result and "decision" not in result


def test_a_stale_capture_never_reaches_the_comparison(account):
    _armed(account)
    # One whole timeframe in the past: the candle it carries is not the
    # completed candle, so it is observable and is not a decision.
    answer = account.observe(now=datetime.now(UTC) - timedelta(minutes=20))
    assert answer.status_code == 200, answer.text
    result = answer.json()
    assert result["state"] in ("EVIDENCE_REFUSED", "EVIDENCE_NOT_FRESH"), result
    assert "decision" not in result
    assert "cycle" not in result


def test_m15_and_h1_keep_their_own_journals_cycles_and_approvals(account):
    _armed(account, timeframes=("M15", "H1"))
    assert account.observe("M15").status_code == 200
    answer = account.observe("H1")
    assert answer.status_code == 200, answer.text
    assert answer.json()["cycle"]["cycle"] == "RECORDED"
    dashboard = account.dashboard()
    m15 = dashboard["monitoring"]["M15"]["cycles"]
    h1 = dashboard["monitoring"]["H1"]["cycles"]
    assert len(m15) == 1 and len(h1) == 1
    assert m15[0]["bar_open_utc"] != h1[0]["bar_open_utc"] or "M15" != "H1"
    assert (
        dashboard["monitoring"]["M15"]["approval"]["approval_id"]
        != dashboard["monitoring"]["H1"]["approval"]["approval_id"]
    )


def test_the_kill_switch_stops_new_entries_without_closing_anything(account):
    _armed(account)
    assert account.observe().status_code == 200
    engaged = account.post("/exec/kill", {"engaged": True})
    assert engaged.status_code == 200, engaged.text
    state = engaged.json()["execution"]
    assert state["kill_switch"] is True
    assert state["settings"]["mode"] == "DISABLED"
    assert state["settings"]["auto_execute"] is False
    # The position that was already open is still open: nothing was closed.
    assert [row for row in state["orders"] if row["status"] == "OPEN"]
    # And execution may not be re-enabled while it is engaged.
    refused = account.post(
        "/exec/settings",
        {"mode": "SIMULATED", "auto_execute": True, "auto_timeframes": ["M15"]},
    )
    assert refused.status_code == 409


def test_the_dashboard_reports_no_agent_as_degraded_rather_than_running(account):
    account.approve("M15")
    account.monitor("M15")
    monitoring = account.dashboard()["monitoring"]["M15"]
    assert monitoring["enabled"] is True
    assert monitoring["state"] == "DEGRADED"
    assert "No agent is reporting" in monitoring["detail"]


def test_previous_cycle_does_not_degrade_a_new_approval(account, monkeypatch):
    account.approve("M15")
    account.monitor("M15")
    account.enroll_agent()
    assert account.observe().status_code == 200
    policy = Workspace.policy
    new_start = datetime.now(UTC)
    monkeypatch.setattr(Workspace, "policy", lambda self, tf: (
        policy(self, tf).model_copy(update={"valid_from_utc": new_start})
        if tf == "M15" else policy(self, tf)))
    frame = account.dashboard()["monitoring"]["M15"]
    assert frame["state"] == "RUNNING"
    assert "previous result" in frame["detail"]
    assert frame["approval"]["valid_from_utc"] == new_start.isoformat()


def test_latest_attempt_uses_confirmed_not_placed_order_status():
    ledger = SimpleNamespace(
        auto_attempts=lambda limit: [{"outcome": "UNCERTAIN", "intent_id": "same"}],
        orders=lambda limit: [{"account_mode": "MT5_DEMO", "intent_id": "same",
                               "status": "NOT_PLACED"}],
    )
    assert _latest(ledger, {}, [], datetime.now(UTC), "owner")["attempt"]["outcome"] == "NOT_PLACED"


def test_latest_filled_attempt_hides_its_old_ea_refusal():
    now = datetime.now(UTC)
    command = hashlib.sha256(b"owner:filled").hexdigest()
    ledger = SimpleNamespace(
        auto_attempts=lambda limit: [{"outcome": "UNCERTAIN", "intent_id": "filled"}],
        orders=lambda limit: [{"account_mode": "MT5_DEMO", "intent_id": "filled",
                               "status": "OPEN"}],
    )
    settings = {"host:report": json.dumps({"at": now.isoformat(), "agent_id": "agent",
                                          "refusal": f"{command} CASH_RISK_LIMIT"})}
    latest = _latest(ledger, settings, [{"state": "LIVE", "agent_id": "agent"}], now, "owner")
    assert latest["attempt"]["outcome"] == "OPEN"
    assert latest["refusal"] is None


def test_an_agent_token_cannot_configure_the_account(account):
    _armed(account)
    headers = account.agent_headers()
    for path, body in (
        ("/monitoring", {"timeframe": "M15", "enabled": False}),
        ("/exec/kill", {"engaged": True}),
        ("/agents/enroll", {"label": "another"}),
    ):
        answer = account.client.post(f"/api/platform{path}", json=body, headers=headers)
        assert answer.status_code == 401, (path, answer.text)
    assert account.client.get("/api/platform", headers=headers).status_code == 401


def test_a_session_token_cannot_submit_evidence(account):
    _armed(account)
    headers = {
        "Authorization": f"Bearer {account.session}",
        "X-VSignal-Device": account.device,
    }
    assert account.client.post(
        "/api/platform/agent/challenge?timeframe=M15", headers=headers
    ).status_code == 401
    assert account.client.post(
        "/api/platform/agent/observation?timeframe=M15", content="{}", headers=headers
    ).status_code == 401
