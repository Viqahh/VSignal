"""Per-user read-only MT5 account relay, entirely from a local fixture."""

import os
from datetime import UTC, datetime
from pathlib import Path

from mt5.account_export import broker_snapshot, observe

from app.platform import config
from app.platform.identity import Store
from app.platform.workspace import Workspace

FIXTURE = (
    Path(__file__).resolve().parents[4]
    / "tests/mt5/fixtures/monex_account_2026-11-10_redacted.txt"
)


def test_agent_account_export_is_read_only_and_isolated(client, account, deployment, monkeypatch):
    from conftest import Account

    other = Account(client, "other-account@example.test")
    account.enroll_agent()
    source = deployment / "account.txt"
    source.write_bytes(FIXTURE.read_bytes())
    os.utime(source, None)
    snapshot = broker_snapshot(observe(source, now=datetime.now(UTC)))
    route = "/api/platform/agent/account-readonly"
    assert client.post(route, json=snapshot, headers=account.agent_headers()).status_code == 403
    monkeypatch.delenv(config.SYNTHETIC_ENV)
    sent = client.post(route, json=snapshot, headers=account.agent_headers())
    assert sent.status_code == 200, sent.text
    assert sent.json()["state"] == "READ_ONLY_OBSERVED"
    assert client.post(route, json=snapshot, headers={}).status_code == 401
    assert account.post("/exec/connect", {"kind": "MT5_LOCAL"}).status_code == 200
    own = account.dashboard()
    assert own["execution"]["connection"]["kind"] == "MT5_LOCAL"
    assert own["execution"]["live_send"]["state"] == "DISABLED"
    assert other.dashboard()["execution"]["account"] is None
    store = Store(config.database())
    principal = store.session_principal(account.session, datetime.now(UTC))
    assert principal is not None
    assert Workspace.of(principal).mt5_account_path().is_file()
    assert client.post(route, json={**snapshot, "password": "secret"},
                       headers=account.agent_headers()).status_code == 422
    unverified = {**snapshot["mt5_export_unverified"], "trade_readiness": "READY"}
    assert client.post(route, json={**snapshot, "mt5_export_unverified": unverified},
                       headers=account.agent_headers()).status_code == 422
