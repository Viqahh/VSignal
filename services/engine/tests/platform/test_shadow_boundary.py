"""Only one explicit local account may read the local collector."""

from app.platform import config
from research.shadow import summary


def test_shadow_requires_session_local_binding_and_real_deployment(account, second_account, client, monkeypatch):
    assert client.get("/api/platform/shadow").status_code == 401
    assert account.get("/shadow").status_code == 404
    monkeypatch.setenv("VSIGNAL_SHADOW_ACCOUNT_ID", account.dashboard()["account_id"])
    assert account.get("/shadow").status_code == 404  # synthetic deployment
    monkeypatch.setenv(config.SYNTHETIC_ENV, "false")
    monkeypatch.setattr(summary, "view", lambda: {"state": "UNAVAILABLE"})
    assert second_account.get("/shadow").status_code == 404
    assert account.get("/shadow").json() == {"state": "UNAVAILABLE"}
