"""Phase 4B-2 (offline): owner-facing execution status, authorization view, lot preview.

Every route here is the real HTTP route under a real session. The broker is the
SIMULATED adapter; no Demo order, send gate or terminal command is involved.
"""

from __future__ import annotations

from fastapi import HTTPException

from app.api import platform as platform_api
from app.api.platform import execution_status
from app.local_gold_exec import ExecSettings


def status(account) -> dict:
    return account.dashboard()["execution"]["status"]


def test_execution_defaults_off_with_no_demo_authorization(account):
    execution = account.dashboard()["execution"]
    assert execution["status"]["state"] == "OFF"
    assert execution["settings"]["mode"] == "DISABLED"
    assert execution["settings"]["auto_execute"] is False
    assert execution["authorization"] is None
    assert execution["live_send"]["state"] == "DISABLED"


def test_start_pause_start_stop_and_kill_are_reflected_in_one_state(account):
    account.arm_execution()
    assert status(account)["state"] == "RUNNING"

    assert account.post("/exec/control", {"action": "PAUSE"}).status_code == 200
    assert status(account)["state"] == "PAUSED"
    assert account.dashboard()["execution"]["settings"]["auto_execute"] is False

    assert account.post("/exec/control", {"action": "START"}).status_code == 200
    assert status(account)["state"] == "RUNNING"

    # Engaging the kill switch also disarms the mode: OFF, and it says why.
    assert account.post("/exec/kill", {"engaged": True}).status_code == 200
    assert status(account)["state"] == "OFF"
    assert "kill switch is engaged" in status(account)["reason"]
    assert account.dashboard()["execution"]["settings"]["auto_execute"] is False

    assert account.post("/exec/control", {"action": "STOP"}).status_code == 200
    execution = account.dashboard()["execution"]
    assert execution["status"]["state"] == "OFF"
    assert execution["settings"]["mode"] == "DISABLED"


def test_one_owner_pausing_never_changes_another_owner(account, second_account):
    account.arm_execution()
    second_account.arm_execution()
    account.post("/exec/control", {"action": "PAUSE"})

    assert status(account)["state"] == "PAUSED"
    assert status(second_account)["state"] == "RUNNING"


def test_demo_mode_without_operator_approval_is_blocked_not_ready():
    demo = ExecSettings(mode="MT5_DEMO", auto_execute=True)
    blocked = execution_status(demo, killed=False, paused=False, broker_ready=True,
                               broker_detail=None, demo_ready=False)
    assert blocked["state"] == "BLOCKED"
    assert "operator approval" in blocked["reason"]
    killed = execution_status(ExecSettings(mode="SIMULATED", auto_execute=True), killed=True,
                              paused=False, broker_ready=True, broker_detail=None,
                              demo_ready=False)
    assert killed["state"] == "BLOCKED"
    # A RUNNING label needs every condition; a missing broker is BLOCKED too.
    assert execution_status(ExecSettings(mode="SIMULATED"), killed=False, paused=False,
                            broker_ready=False, broker_detail="no account",
                            demo_ready=False)["state"] == "BLOCKED"


def test_lot_preview_uses_the_broker_grid_and_refuses_below_minimum(account):
    account.arm_execution()
    orders_before = account.dashboard()["execution"]["orders"]

    sized = account.post("/exec/lot-preview", {"capital": "100000"})
    assert sized.status_code == 200, sized.text
    body = sized.json()
    assert body["lot"] == "1.00" and body["blocked"] is False
    assert body["divisor"] == 100000

    small = account.post("/exec/lot-preview", {"capital": "500"}).json()
    assert small["lot"] is None and small["blocked"] is True
    assert "below the broker minimum" in small["detail"]

    # A preview places nothing and saves nothing.
    assert account.dashboard()["execution"]["orders"] == orders_before


def test_lot_preview_needs_a_session_a_broker_and_a_clean_body(client, account):
    assert client.post("/api/platform/exec/lot-preview",
                       json={"capital": "1000"}).status_code == 401
    assert account.post("/exec/lot-preview", {"capital": "1000"}).status_code == 409
    account.arm_execution()
    assert account.post("/exec/lot-preview", {"capital": "-1"}).status_code == 422
    assert account.post("/exec/lot-preview",
                        {"capital": "1000", "lot": "5"}).status_code == 422


def test_a_refused_start_leaves_the_pause_record_untouched(account, monkeypatch):
    account.arm_execution()
    account.post("/exec/control", {"action": "PAUSE"})
    assert status(account)["state"] == "PAUSED"

    def refuse(_request, _settings):
        raise HTTPException(403, "refused for this test")

    monkeypatch.setattr(platform_api, "save_exec_settings", refuse)
    assert account.post("/exec/control", {"action": "START"}).status_code == 403
    assert status(account)["state"] == "PAUSED"
    assert account.dashboard()["execution"]["settings"]["auto_execute"] is False


def test_armed_execution_is_never_reported_as_verified_sending():
    demo = execution_status(ExecSettings(mode="MT5_DEMO", auto_execute=True), killed=False,
                            paused=False, broker_ready=True, broker_detail=None,
                            demo_ready=True)
    assert demo["state"] == "RUNNING" and demo["armed"] is True
    assert demo["send"]["engine_verified"] is True
    assert demo["send"]["host_and_ea_verified"] is False
    assert "not proof" in demo["send"]["detail"]

    simulated = execution_status(ExecSettings(mode="SIMULATED", auto_execute=True),
                                 killed=False, paused=False, broker_ready=True,
                                 broker_detail=None, demo_ready=False)
    assert simulated["send"]["path"] == "SIMULATED"
    assert simulated["send"]["engine_verified"] is False
    assert execution_status(ExecSettings(), killed=True, paused=False, broker_ready=False,
                            broker_detail=None, demo_ready=False)["armed"] is False


def test_the_lot_preview_is_hypothetical_and_never_changes_sizing(account):
    account.arm_execution(lot_mode="MANUAL", manual_lot="0.02")
    before = account.dashboard()["execution"]["settings"]

    body = account.post("/exec/lot-preview", {"capital": "250000"}).json()

    assert body["hypothetical"] is True
    assert "does not change order sizing" in body["note"]
    assert body["lot"] == "2.50"
    after = account.dashboard()["execution"]["settings"]
    assert after == before and after["manual_lot"] == "0.02"
