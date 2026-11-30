from fastapi.testclient import TestClient

from app import main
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


def test_reference_source_requires_token_and_limits_requests(monkeypatch):
    monkeypatch.setenv("VSIGNAL_CROSS_ASSET_SOURCE", "MT5_REFERENCE")
    assert TestClient(app).get("/api/v1/cross-assets").status_code == 503
    token = "test-secret-with-at-least-32-bytes"
    monkeypatch.setenv("VSIGNAL_SERVICE_API_TOKEN", token)
    monkeypatch.setattr(main, "_REFERENCE_REQUEST_LIMIT", 1)
    main._reference_requests.clear()
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/cross-assets", headers=headers).status_code == 503
    assert client.get("/api/v1/cross-assets", headers=headers).status_code == 429
    main._reference_requests.clear()
