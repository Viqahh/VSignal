"""`/api/v1/history*` HTTP boundary — DB-gated end-to-end tests (§72).

Drives the real routes via `TestClient`, with genuine capture tokens
obtained from the real accepted A3 routes.
"""

from __future__ import annotations

import asyncio
import json
import threading
import uuid

import httpx
from fastapi.testclient import TestClient

from app.history import service as history_service
from app.history.errors import HistoryUnavailable
from app.main import app

from .conftest import get_signed_analysis_response, make_session_header, requires_db

pytestmark = requires_db


def _client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def _save(
    client: TestClient,
    *,
    session: str,
    body: dict,
    token: str | None,
    idempotency_key: str | None = None,
    artifact_type: str = "ANALYSIS",
):
    headers = {"X-VSignal-History-Session": session}
    if token is not None:
        headers["X-VSignal-History-Capture"] = token
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    return client.post(
        "/api/v1/history",
        json={"artifact_type": artifact_type, "artifact": body},
        headers=headers,
    )


def test_save_then_list_then_detail(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()

    save_resp = _save(
        client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4())
    )
    assert save_resp.status_code == 200, save_resp.text
    entry_id = save_resp.json()["id"]

    list_resp = client.get("/api/v1/history", headers={"X-VSignal-History-Session": session})
    assert list_resp.status_code == 200
    ids = {item["id"] for item in list_resp.json()["items"]}
    assert entry_id in ids

    detail_resp = client.get(
        f"/api/v1/history/{entry_id}", headers={"X-VSignal-History-Session": session}
    )
    assert detail_resp.status_code == 200
    assert detail_resp.json()["artifact"]["market_overview"]["symbol"] == "BTCUSDT"


def test_save_without_capture_token_rejected(signing_key):
    client = _client()
    body, _token = get_signed_analysis_response(client)
    session = make_session_header()

    resp = _save(client, session=session, body=body, token=None, idempotency_key=str(uuid.uuid4()))
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "INVALID_HISTORY_CAPTURE"


def test_save_with_tampered_body_rejected(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    tampered = dict(body)
    tampered["market_overview"] = dict(body["market_overview"])
    tampered["market_overview"]["symbol"] = "ETHUSDT"
    session = make_session_header()

    resp = _save(
        client, session=session, body=tampered, token=token, idempotency_key=str(uuid.uuid4())
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "INVALID_HISTORY_CAPTURE"


def test_wrong_artifact_type_token_rejected(signing_key):
    """An ANALYSIS-signed token cannot authorize an EXPLANATION save."""
    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()

    resp = _save(
        client,
        session=session,
        body=body,
        token=token,
        idempotency_key=str(uuid.uuid4()),
        artifact_type="EXPLANATION",
    )
    assert resp.status_code in (400, 422)


def test_missing_session_rejected():
    client = _client()
    resp = client.get("/api/v1/history")
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "INVALID_HISTORY_SESSION"


def test_save_with_signing_key_unavailable_returns_503(signing_key, monkeypatch):
    """D100 Finding 1: when `VSIGNAL_HISTORY_SIGNING_KEY` is unset, save
    must fail as a SERVER unavailability (503 HISTORY_UNAVAILABLE), never
    as a client capture-token error -- even when the client supplies a
    token that was genuinely valid under a previously-configured key."""
    client = _client()
    body, token = get_signed_analysis_response(client)
    assert token is not None
    session = make_session_header()

    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    resp = _save(
        client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4())
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "HISTORY_UNAVAILABLE"

    list_resp = client.get("/api/v1/history", headers={"X-VSignal-History-Session": session})
    assert list_resp.status_code == 200
    assert list_resp.json()["items"] == []


def test_save_with_signing_key_unavailable_and_no_token_still_returns_503(
    signing_key, monkeypatch
):
    """The server-unavailable check must run before the missing-token
    check -- a misconfigured server must never tell a client its (absent)
    capture token was invalid."""
    client = _client()
    body, _token = get_signed_analysis_response(client)
    session = make_session_header()

    monkeypatch.delenv("VSIGNAL_HISTORY_SIGNING_KEY", raising=False)
    resp = _save(client, session=session, body=body, token=None, idempotency_key=str(uuid.uuid4()))
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "HISTORY_UNAVAILABLE"


def test_save_with_blank_signing_key_returns_503(signing_key, monkeypatch):
    """A present-but-blank/too-short signing key must be treated the same
    as an absent one -- SERVER unavailability, not a client error."""
    client = _client()
    body, token = get_signed_analysis_response(client)
    assert token is not None
    session = make_session_header()

    monkeypatch.setenv("VSIGNAL_HISTORY_SIGNING_KEY", "short")
    resp = _save(
        client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4())
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "HISTORY_UNAVAILABLE"


def test_missing_idempotency_key_rejected(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()

    resp = _save(client, session=session, body=body, token=token, idempotency_key=None)
    assert resp.status_code == 400


def test_oversized_save_body_rejected(signing_key):
    client = _client()
    session = make_session_header()
    huge_artifact = {"padding": "x" * (2 * 1024 * 1024)}
    resp = client.post(
        "/api/v1/history",
        content=json.dumps({"artifact_type": "ANALYSIS", "artifact": huge_artifact}),
        headers={
            "X-VSignal-History-Session": session,
            "Idempotency-Key": str(uuid.uuid4()),
            "content-type": "application/json",
        },
    )
    assert resp.status_code == 413
    assert resp.json()["detail"]["code"] == "HISTORY_ARTIFACT_TOO_LARGE"


def test_invalid_cursor_rejected(signing_key):
    client = _client()
    session = make_session_header()
    resp = client.get(
        "/api/v1/history",
        params={"cursor": "not-a-valid-cursor"},
        headers={"X-VSignal-History-Session": session},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "INVALID_HISTORY_CURSOR"


def test_cursor_pagination_returns_next_cursor_and_pages_correctly(signing_key):
    client = _client()
    session = make_session_header()
    for _ in range(3):
        body, token = get_signed_analysis_response(client)
        _save(client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4()))

    first_page = client.get(
        "/api/v1/history", params={"limit": 2}, headers={"X-VSignal-History-Session": session}
    )
    assert first_page.status_code == 200
    first_json = first_page.json()
    assert len(first_json["items"]) == 2
    assert first_json["next_cursor"] is not None

    second_page = client.get(
        "/api/v1/history",
        params={"limit": 2, "cursor": first_json["next_cursor"]},
        headers={"X-VSignal-History-Session": session},
    )
    assert second_page.status_code == 200
    second_json = second_page.json()
    assert len(second_json["items"]) == 1
    first_ids = {i["id"] for i in first_json["items"]}
    second_ids = {i["id"] for i in second_json["items"]}
    assert first_ids.isdisjoint(second_ids)


def test_detail_for_nonexistent_id_returns_404(signing_key):
    client = _client()
    session = make_session_header()
    resp = client.get(
        f"/api/v1/history/{uuid.uuid4()}", headers={"X-VSignal-History-Session": session}
    )
    assert resp.status_code == 404
    assert resp.json()["detail"]["code"] == "HISTORY_NOT_FOUND"


def test_note_save_and_conflict(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()
    save_resp = _save(
        client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4())
    )
    entry_id = save_resp.json()["id"]

    note_resp = client.post(
        f"/api/v1/history/{entry_id}/notes",
        json={"expected_revision": 0, "note_text": "hello"},
        headers={"X-VSignal-History-Session": session, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert note_resp.status_code == 200
    assert note_resp.json()["revision"] == 1

    conflict_resp = client.post(
        f"/api/v1/history/{entry_id}/notes",
        json={"expected_revision": 0, "note_text": "stale"},
        headers={"X-VSignal-History-Session": session, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert conflict_resp.status_code == 409
    assert conflict_resp.json()["detail"]["code"] == "HISTORY_NOTE_CONFLICT"


def test_note_xss_text_stored_and_returned_verbatim_as_plain_text(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()
    save_resp = _save(
        client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4())
    )
    entry_id = save_resp.json()["id"]

    payload = "<script>alert(1)</script>"
    note_resp = client.post(
        f"/api/v1/history/{entry_id}/notes",
        json={"expected_revision": 0, "note_text": payload},
        headers={"X-VSignal-History-Session": session, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert note_resp.status_code == 200
    assert note_resp.json()["note_text"] == payload

    detail_resp = client.get(
        f"/api/v1/history/{entry_id}", headers={"X-VSignal-History-Session": session}
    )
    assert detail_resp.json()["latest_note"]["note_text"] == payload


def test_save_history_entry_delegates_through_run_in_threadpool(signing_key, monkeypatch):
    """D101 Finding A: `service.save_artifact` (a synchronous DB
    transaction) must never be invoked directly on the async route's
    coroutine -- it must be offloaded via `run_in_threadpool`. This is a
    structural proof: it fails against the pre-D101 route, which calls
    `service.save_artifact` directly and never touches
    `run_in_threadpool` at all."""
    from starlette.concurrency import run_in_threadpool as real_run_in_threadpool

    import app.api.history as history_api

    offloaded_funcs = []

    async def spy_run_in_threadpool(func, *args, **kwargs):
        offloaded_funcs.append(func)
        return await real_run_in_threadpool(func, *args, **kwargs)

    monkeypatch.setattr(history_api, "run_in_threadpool", spy_run_in_threadpool)

    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()

    resp = _save(
        client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4())
    )
    assert resp.status_code == 200, resp.text
    assert history_service.save_artifact in offloaded_funcs


def test_save_history_note_delegates_through_run_in_threadpool(signing_key, monkeypatch):
    """D101 Finding A: same structural proof as above for
    `service.save_note` on the notes route."""
    from starlette.concurrency import run_in_threadpool as real_run_in_threadpool

    import app.api.history as history_api

    offloaded_funcs = []

    async def spy_run_in_threadpool(func, *args, **kwargs):
        offloaded_funcs.append(func)
        return await real_run_in_threadpool(func, *args, **kwargs)

    monkeypatch.setattr(history_api, "run_in_threadpool", spy_run_in_threadpool)

    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()
    save_resp = _save(
        client, session=session, body=body, token=token, idempotency_key=str(uuid.uuid4())
    )
    entry_id = save_resp.json()["id"]

    note_resp = client.post(
        f"/api/v1/history/{entry_id}/notes",
        json={"expected_revision": 0, "note_text": "D101 threadpool proof"},
        headers={"X-VSignal-History-Session": session, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert note_resp.status_code == 200, note_resp.text
    assert history_service.save_note in offloaded_funcs


def test_save_history_entry_does_not_block_the_event_loop(signing_key, monkeypatch):
    """D101 Finding A (behavioral): while a synchronous
    `service.save_artifact` call is deliberately blocked mid-flight (via
    a `threading.Event`, no sleep-based timing), an unrelated concurrent
    request on the same event loop must still be served promptly. Against
    the pre-D101 route -- which runs `service.save_artifact` directly on
    the event loop's own thread -- the blocking call also blocks the
    entire thread, so the concurrent GET below can never even be
    scheduled and this test times out."""
    entered = threading.Event()
    release = threading.Event()

    def blocking_save(**kwargs):
        entered.set()
        assert release.wait(timeout=5), "release event was never set (test bug, not app bug)"
        raise HistoryUnavailable("deliberately blocked for D101 concurrency proof")

    monkeypatch.setattr(history_service, "save_artifact", blocking_save)

    client = _client()
    body, token = get_signed_analysis_response(client)
    session = make_session_header()

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
            save_task = asyncio.create_task(
                ac.post(
                    "/api/v1/history",
                    json={"artifact_type": "ANALYSIS", "artifact": body},
                    headers={
                        "X-VSignal-History-Session": session,
                        "X-VSignal-History-Capture": token,
                        "Idempotency-Key": str(uuid.uuid4()),
                    },
                )
            )

            entered_in_time = await asyncio.to_thread(entered.wait, 5)
            assert entered_in_time, "blocking_save was never entered"

            # The event loop must remain free to schedule and complete an
            # unrelated request while the save above is still blocked.
            list_resp = await asyncio.wait_for(
                ac.get("/api/v1/history", headers={"X-VSignal-History-Session": session}),
                timeout=2.0,
            )
            assert list_resp.status_code == 200

            release.set()
            save_resp = await asyncio.wait_for(save_task, timeout=5.0)
            assert save_resp.status_code == 503

    asyncio.run(scenario())


def test_error_responses_never_leak_diagnostics(signing_key):
    client = _client()
    session = make_session_header()
    resp = client.get(
        f"/api/v1/history/{uuid.uuid4()}", headers={"X-VSignal-History-Session": session}
    )
    text = resp.text
    assert "psycopg" not in text.lower()
    assert "traceback" not in text.lower()
    assert "sqlalchemy" not in text.lower()
    assert "postgres" not in text.lower()
