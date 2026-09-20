"""Owner isolation — DB-gated (§43)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.history import service
from app.history.errors import HistoryNotFound
from app.history.models import HistoryArtifactType
from app.main import app

from .conftest import get_signed_analysis_response, requires_db

pytestmark = requires_db

OWNER_A = "a" * 64
OWNER_B = "b" * 64


def _client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def _save(owner_key: str, client: TestClient):
    body, token = get_signed_analysis_response(client)
    return service.save_artifact(
        owner_key=owner_key,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )


def test_owner_a_list_sees_only_owner_a(signing_key):
    client = _client()
    entry_a = _save(OWNER_A, client)
    _save(OWNER_B, client)

    result = service.list_entries(
        owner_key=OWNER_A, symbol=None, timeframe=None, artifact_type=None, cursor=None, limit=None
    )
    ids = {item.id for item in result.items}
    assert entry_a.id in ids
    assert len(result.items) == 1


def test_owner_b_list_sees_only_owner_b(signing_key):
    client = _client()
    _save(OWNER_A, client)
    entry_b = _save(OWNER_B, client)

    result = service.list_entries(
        owner_key=OWNER_B, symbol=None, timeframe=None, artifact_type=None, cursor=None, limit=None
    )
    ids = {item.id for item in result.items}
    assert entry_b.id in ids
    assert len(result.items) == 1


def test_owner_a_cannot_fetch_owner_b_detail(signing_key):
    client = _client()
    entry_b = _save(OWNER_B, client)

    with pytest.raises(HistoryNotFound):
        service.get_detail(owner_key=OWNER_A, entry_id=entry_b.id)


def test_owner_a_cannot_write_note_to_owner_b_entry(signing_key):
    client = _client()
    entry_b = _save(OWNER_B, client)

    with pytest.raises(HistoryNotFound):
        service.save_note(
            owner_key=OWNER_A,
            entry_id=entry_b.id,
            expected_revision=0,
            note_text="attempted cross-owner write",
            idempotency_key=uuid4(),
        )


def test_nonexistent_entry_also_returns_not_found():
    with pytest.raises(HistoryNotFound):
        service.get_detail(owner_key=OWNER_A, entry_id=uuid4())


def test_cross_owner_and_nonexistent_are_indistinguishable_error_code(signing_key):
    client = _client()
    entry_b = _save(OWNER_B, client)

    try:
        service.get_detail(owner_key=OWNER_A, entry_id=entry_b.id)
        raise AssertionError("expected HistoryNotFound")
    except HistoryNotFound as exc_cross_owner:
        code_cross_owner = exc_cross_owner.code

    try:
        service.get_detail(owner_key=OWNER_A, entry_id=uuid4())
        raise AssertionError("expected HistoryNotFound")
    except HistoryNotFound as exc_nonexistent:
        code_nonexistent = exc_nonexistent.code

    assert code_cross_owner == code_nonexistent == "HISTORY_NOT_FOUND"


def test_owner_key_is_deterministic_and_differs_across_sessions():
    from app.history.principal import derive_owner_key, validate_session_token_syntax

    from .conftest import make_session_header

    session_1 = make_session_header()
    session_2 = make_session_header()
    decoded_1 = validate_session_token_syntax(session_1)
    decoded_2 = validate_session_token_syntax(session_2)
    assert derive_owner_key(decoded_1) == derive_owner_key(decoded_1)
    assert derive_owner_key(decoded_1) != derive_owner_key(decoded_2)
