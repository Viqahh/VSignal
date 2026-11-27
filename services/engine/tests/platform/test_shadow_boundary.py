"""Only one explicit local account may read the local collector."""

from app.platform import config
from research.shadow import summary


def test_shadow_requires_session_local_binding_and_real_deployment(account, second_account, client, monkeypatch):
    shown = account.dashboard()["account_id"]
    def read(acct, selected):
        return acct.client.get("/api/platform/shadow", headers={
            "Authorization": f"Bearer {acct.session}", "X-VSignal-Account": selected})

    assert client.get("/api/platform/shadow").status_code == 401
    assert account.get("/shadow").status_code == 409
    assert read(account, second_account.dashboard()["account_id"]).status_code == 409
    assert read(account, shown).status_code == 404
    monkeypatch.setenv("VSIGNAL_SHADOW_ACCOUNT_ID", shown)
    assert read(account, shown).status_code == 404  # synthetic deployment
    monkeypatch.setenv(config.SYNTHETIC_ENV, "false")
    monkeypatch.setattr(summary, "view", lambda: {"state": "UNAVAILABLE"})
    assert read(second_account, second_account.dashboard()["account_id"]).status_code == 404
    assert read(account, shown).json() == {"state": "UNAVAILABLE"}
    added = account.post("/accounts", {"label": "Other demo"})
    assert added.status_code == 200
    other = added.json()["broker_accounts"][-1]["id"]
    assert account.post("/accounts/activate", {"account_id": other}).status_code == 200
    assert read(account, shown).status_code == 409
    assert read(account, other).status_code == 404
