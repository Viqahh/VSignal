import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import local_gold as gold_api
from app.local_gold import Journal
from tests.local_gold.demo_server import OWNER_TOKEN, create_demo

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from mt5.local_gold_scheduler import SYNTHETIC_MARKER, SYNTHETIC_PATH  # noqa: E402


def _isolated(monkeypatch) -> None:
    """Let `create_demo`'s environment and patches expire with the test.

    `create_demo` configures the owner-local engine through `os.environ` and
    module attributes, as it must for a demo process. Registering the same
    names with monkeypatch first means they are restored afterwards, so a demo
    built here cannot leave the local Gold API enabled for another test.
    """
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


def test_synthetic_browser_backend_has_no_delivery_or_live_gateway(monkeypatch, tmp_path: Path):
    _isolated(monkeypatch)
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


# ------------------------------- G8A synthetic-backend identity -------------
# The scheduler may only cycle a backend that says, itself, that it is the
# synthetic demo. These assert both sides of that distinction: the fixture
# answers, and a real owner-local engine has no such route to answer with.


def test_the_demo_declares_itself_synthetic_under_the_owner_guard(monkeypatch, tmp_path: Path):
    _isolated(monkeypatch)
    app = create_demo(tmp_path / "gold.db")
    route = f"{gold_api.router.prefix}{SYNTHETIC_PATH}"
    with TestClient(app, client=("127.0.0.1", 12345)) as client:
        assert client.get(route).status_code == 401  # The guard still applies.
        answer = client.get(route, headers={"Authorization": f"Bearer {OWNER_TOKEN}"})
        assert answer.status_code == 200
        body = answer.json()
        # The literal the scheduler requires, kept in step with the module.
        assert body["environment"] == SYNTHETIC_MARKER
        assert body["broker"] == body["provider"] == body["orders"] == "NONE"
        # It discloses nothing beyond the kind of environment this is.
        assert set(body) == {"environment", "prices", "broker", "provider", "orders"}


def test_a_real_owner_local_engine_has_no_synthetic_marker_route(monkeypatch, tmp_path: Path):
    _isolated(monkeypatch)
    create_demo(tmp_path / "gold.db")  # Only to configure the owner token.
    engine = FastAPI()
    engine.include_router(gold_api.router)
    with TestClient(engine, client=("127.0.0.1", 12345)) as client:
        answer = client.get(
            f"{gold_api.router.prefix}{SYNTHETIC_PATH}",
            headers={"Authorization": f"Bearer {OWNER_TOKEN}"},
        )
        # 404, so the scheduler refuses it before asking for a cycle. The route
        # lives on the fixture and must never be added to app/api/local_gold.py.
        assert answer.status_code == 404
