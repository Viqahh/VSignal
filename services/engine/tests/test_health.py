from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_returns_deterministic_payload():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "vsignal-engine"}


def test_health_is_stable_across_calls():
    first = client.get("/health").json()
    second = client.get("/health").json()
    assert first == second
