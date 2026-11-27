from fastapi.testclient import TestClient

from app.main import app


def test_service_token_protects_public_api_without_blocking_health(monkeypatch):
    token = "test-secret-with-at-least-32-bytes"
    monkeypatch.setenv("VSIGNAL_SERVICE_API_TOKEN", token)
    client = TestClient(app)
    denied = client.get("/api/v1/cross-assets", follow_redirects=False)
    assert denied.status_code == 401
    assert denied.json()["detail"]["code"] == "SERVICE_UNAUTHORIZED"
    allowed = client.get("/api/v1/cross-assets", headers={"Authorization": f"Bearer {token}"})
    assert allowed.status_code == 200
    assert client.get("/health").status_code == 200


def test_short_service_token_fails_closed(monkeypatch):
    monkeypatch.setenv("VSIGNAL_SERVICE_API_TOKEN", "too-short")
    assert TestClient(app).get("/api/v1/cross-assets").status_code == 503
