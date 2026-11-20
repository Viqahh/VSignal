"""Two accounts on one deployment, with nothing shared between them.

Acceptance criterion 6. Isolation here is structural rather than checked: no
route takes a user identifier, so these tests prove that the paths, ledgers,
settings and alerts a principal reaches are only ever its own, and that a
credential from one account reaches nothing of the other's.
"""

from __future__ import annotations

import os
import stat

from app.platform import config


def _running(account, timeframe: str = "M15"):
    account.approve(timeframe)
    account.monitor(timeframe)
    account.enroll_agent()
    assert account.heartbeat().status_code == 200
    account.opt_in("SIGNAL_ELIGIBLE", "EXECUTION_FILLED")
    account.arm_execution()
    return account


def test_each_account_gets_its_own_workspace_directory_owner_only(account, second_account):
    root = config.workspaces()
    directories = sorted(entry.name for entry in root.iterdir() if entry.is_dir())
    assert len(directories) == 2 and directories[0] != directories[1]
    for name in directories:
        mode = stat.S_IMODE((root / name).stat().st_mode)
        assert mode == 0o700, (name, oct(mode))
        assert (root / name).stat().st_uid == os.getuid()


def test_two_accounts_observe_and_execute_without_touching_each_other(
    account, second_account
):
    _running(account)
    _running(second_account)

    assert account.observe().json()["state"] == "OBSERVED"
    first = account.dashboard()
    second = second_account.dashboard()

    # One observed; the other has not, and says so rather than borrowing.
    assert first["monitoring"]["M15"]["counts"]["verified"] == 1
    assert second["monitoring"]["M15"]["cycles"] == []
    assert [row for row in first["execution"]["orders"] if row["status"] == "OPEN"]
    assert second["execution"]["orders"] == []
    assert first["alerts"]["summary"]["total"] >= 1
    assert second["alerts"]["summary"]["total"] == 0

    # Then the second one observes, and the first is unchanged by it.
    assert second_account.observe().json()["state"] == "OBSERVED"
    assert len(account.dashboard()["execution"]["orders"]) == len(
        first["execution"]["orders"]
    )
    assert [
        row for row in second_account.dashboard()["execution"]["orders"]
        if row["status"] == "OPEN"
    ]


def test_settings_policies_and_the_kill_switch_are_per_account(account, second_account):
    _running(account)
    _running(second_account)
    account.post("/exec/kill", {"engaged": True})
    assert account.dashboard()["execution"]["kill_switch"] is True
    assert second_account.dashboard()["execution"]["kill_switch"] is False

    second_account.post(
        "/exec/settings",
        {"mode": "SIMULATED", "direction": "SELL_ONLY", "auto_timeframes": ["M15"]},
    )
    assert account.dashboard()["execution"]["settings"]["direction"] == "BOTH"
    assert second_account.dashboard()["execution"]["settings"]["direction"] == "SELL_ONLY"

    account.monitor("M15", enabled=False)
    assert account.dashboard()["monitoring"]["M15"]["enabled"] is False
    assert second_account.dashboard()["monitoring"]["M15"]["enabled"] is True


def test_an_agent_token_only_reaches_its_own_accounts_workspace(account, second_account):
    _running(account)
    _running(second_account)
    assert account.observe().json()["state"] == "OBSERVED"

    # The second account's agent observes into the second account's journal,
    # whatever the first account has already recorded.
    assert second_account.observe().json()["cycle"]["cycle"] == "RECORDED"
    assert account.dashboard()["monitoring"]["M15"]["counts"]["verified"] == 1
    assert second_account.dashboard()["monitoring"]["M15"]["counts"]["verified"] == 1


def test_one_accounts_agent_token_with_another_accounts_device_is_refused(
    account, second_account
):
    _running(account)
    _running(second_account)
    crossed = {
        "Authorization": f"Bearer {account.agent_token}",
        "X-VSignal-Device": second_account.device,
    }
    assert account.client.post(
        "/api/platform/agent/challenge?timeframe=M15", headers=crossed
    ).status_code == 401
    assert account.client.post(
        "/api/platform/agent/heartbeat", json={"status": "RUNNING"}, headers=crossed
    ).status_code == 401


def test_one_accounts_session_token_reaches_only_its_own_dashboard(
    account, second_account
):
    _running(account)
    assert account.observe().json()["state"] == "OBSERVED"
    # There is no parameter in which to name another account, so the proof is
    # that each token's own dashboard carries only its own identity and state.
    assert account.dashboard()["email"] == "first@example.test"
    assert second_account.dashboard()["email"] == "second@example.test"
    assert second_account.dashboard()["execution"]["orders"] == []


def test_a_revoked_agent_is_refused_immediately(account):
    _running(account)
    assert account.observe().json()["state"] == "OBSERVED"
    agents = account.get("/agents").json()["agents"]
    assert len(agents) == 1 and agents[0]["state"] == "LIVE"
    revoked = account.post("/agents/revoke", {"agent_id": agents[0]["agent_id"]})
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["agents"][0]["state"] == "REVOKED"
    assert account.challenge().status_code == 401
    assert account.heartbeat().status_code == 401


def test_one_account_cannot_revoke_another_accounts_agent(account, second_account):
    _running(account)
    _running(second_account)
    victim = second_account.get("/agents").json()["agents"][0]["agent_id"]
    refused = account.post("/agents/revoke", {"agent_id": victim})
    assert refused.status_code == 404
    assert second_account.get("/agents").json()["agents"][0]["state"] == "LIVE"
    assert second_account.challenge().status_code == 200


def test_a_revoked_session_reaches_nothing(account):
    _running(account)
    assert account.get("").status_code == 200
    assert account.post("/auth/logout").status_code == 200
    assert account.get("").status_code == 401
    assert account.post("/monitoring", {"timeframe": "M15", "enabled": False}).status_code == 401
    # The agent is unaffected: signing out of a browser is not revoking a host.
    assert account.challenge().status_code == 200


def test_revoking_every_session_ends_this_one_too(account):
    _running(account)
    assert account.post("/auth/revoke-all").status_code == 200
    assert account.get("").status_code == 401


def test_an_enrollment_code_is_single_use_and_device_bound(account):
    issued = account.post("/agents/enroll", {"label": "host"})
    code = issued.json()["enrollment_code"]
    first = account.client.post(
        "/api/platform/agent/enroll",
        json={"enrollment_code": code, "device_id": "device-one-0123456789"},
    )
    assert first.status_code == 200, first.text
    again = account.client.post(
        "/api/platform/agent/enroll",
        json={"enrollment_code": code, "device_id": "device-two-0123456789"},
    )
    assert again.status_code == 401
    # And the token the first redemption returned works only with its device.
    token = first.json()["agent_token"]
    assert account.client.post(
        "/api/platform/agent/challenge?timeframe=M15",
        headers={"Authorization": f"Bearer {token}", "X-VSignal-Device": "device-two-0123456789"},
    ).status_code == 401


def test_an_unknown_or_tampered_credential_reaches_nothing(account):
    _running(account)
    for token in ("", "not-a-token", account.agent_token, f"{account.session}x"):
        assert account.client.get(
            "/api/platform", headers={"Authorization": f"Bearer {token}"}
        ).status_code == 401


def test_the_platform_is_inert_unless_it_is_switched_on(monkeypatch, client):
    monkeypatch.delenv(config.ENABLED_ENV, raising=False)
    assert client.post(
        "/api/platform/auth/login", json={"email": "a@b.test", "password": "x" * 12}
    ).status_code == 404
    assert client.get("/api/platform").status_code == 404


def test_a_non_loopback_caller_is_refused_while_the_default_holds(deployment):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app, base_url="http://10.0.0.5", client=("10.0.0.5", 51000)) as remote:
        answer = remote.post(
            "/api/platform/auth/register",
            json={"email": "remote@example.test", "password": "correct-horse-battery"},
        )
    assert answer.status_code == 403
