from pathlib import Path

from fastapi.testclient import TestClient

from app.api import local_gold as gold_api
from app.local_gold import Journal
from tests.local_gold.demo_server import OWNER_TOKEN, create_demo


def test_synthetic_browser_backend_has_no_delivery_or_live_gateway(monkeypatch, tmp_path: Path):
    for name in (
        "VSIGNAL_LOCAL_GOLD_ENABLED",
        "VSIGNAL_LOCAL_GOLD_OWNER_TOKEN",
        "VSIGNAL_LOCAL_GOLD_BRIDGE_TOKEN",
        "VSIGNAL_LOCAL_GOLD_DB",
        "VSIGNAL_LOCAL_GOLD_APPROVED_POLICY",
    ):
        monkeypatch.setenv(name, "")
    monkeypatch.setattr(gold_api, "_policy", gold_api._policy)
    monkeypatch.setattr(
        gold_api, "LiveCrossAssetMarketDataGateway", gold_api.LiveCrossAssetMarketDataGateway
    )
    db = tmp_path / "gold.db"
    app = create_demo(db)
    headers = {"Authorization": f"Bearer {OWNER_TOKEN}"}
    with TestClient(app, client=("127.0.0.1", 12345)) as client:
        initial = client.get("/api/local/gold", headers=headers).json()
        assert initial["verification"] == "UNAVAILABLE"
        checked = client.post("/api/local/gold/check", headers=headers)
        assert checked.status_code == 200
        body = checked.json()
        assert body["verification"] == "VERIFIED"
        assert body["decision"]["direction"] == "BUY"
        assert body["alert"] == "SUPPRESSED"
        assert body["delivery"] == "DISABLED"
        assert client.post("/api/local/gold/start", headers=headers).json()["running"] is True
        assert client.post("/api/local/gold/stop", headers=headers).json()["running"] is False
        assert client.get("/api/local/gold").status_code == 401
        assert client.get("/api/v1/cross-assets/analysis", headers=headers).status_code == 404
    with Journal(db).open() as connection:
        assert connection.execute("SELECT COUNT(*) FROM alerts").fetchone()[0] == 0
