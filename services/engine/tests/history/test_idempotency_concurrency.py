"""Save/note idempotency and concurrency — DB-gated (§44)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.history import service
from app.history.errors import HistoryIdempotencyConflict, HistoryNoteConflict
from app.history.models import HistoryArtifactType
from app.main import app

from .conftest import get_signed_analysis_response, requires_db

pytestmark = requires_db

OWNER = "a" * 64


def _client() -> TestClient:
    return TestClient(app, raise_server_exceptions=False)


def test_same_key_same_artifact_returns_same_entry(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)
    key = uuid4()

    first = service.save_artifact(
        owner_key=OWNER,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=key,
    )
    second = service.save_artifact(
        owner_key=OWNER,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=key,
    )
    assert first.id == second.id


def test_same_key_different_artifact_conflicts(signing_key):
    client = _client()
    body_a, token_a = get_signed_analysis_response(client, symbol="BTCUSDT")
    body_b, token_b = get_signed_analysis_response(client, symbol="ETHUSDT")
    key = uuid4()

    service.save_artifact(
        owner_key=OWNER,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body_a,
        capture_token=token_a,
        idempotency_key=key,
    )
    with pytest.raises(HistoryIdempotencyConflict):
        service.save_artifact(
            owner_key=OWNER,
            artifact_type=HistoryArtifactType.ANALYSIS,
            raw_artifact=body_b,
            capture_token=token_b,
            idempotency_key=key,
        )


def test_two_intentional_different_keys_produce_two_records(signing_key):
    client = _client()
    body, token = get_signed_analysis_response(client)

    first = service.save_artifact(
        owner_key=OWNER,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    second = service.save_artifact(
        owner_key=OWNER,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )
    assert first.id != second.id


def test_concurrent_same_key_writes_yield_one_durable_entry(signing_key):
    """Two threads racing the same idempotency key must converge on the
    same durable row -- the DB unique constraint plus
    `on_conflict_do_nothing` guarantees this regardless of thread
    interleaving."""
    import threading

    client = _client()
    body, token = get_signed_analysis_response(client)
    key = uuid4()
    results: list = []
    errors: list = []

    def _worker():
        try:
            results.append(
                service.save_artifact(
                    owner_key=OWNER,
                    artifact_type=HistoryArtifactType.ANALYSIS,
                    raw_artifact=body,
                    capture_token=token,
                    idempotency_key=key,
                )
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, errors
    assert len({r.id for r in results}) == 1


# --------------------------------------------------------------------------- #
# Notes
# --------------------------------------------------------------------------- #


def _saved_entry(client: TestClient):
    body, token = get_signed_analysis_response(client)
    return service.save_artifact(
        owner_key=OWNER,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )


def test_first_note_revision_is_1(signing_key):
    client = _client()
    entry = _saved_entry(client)
    note = service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="first note",
        idempotency_key=uuid4(),
    )
    assert note.revision == 1


def test_second_note_with_expected_revision_1_becomes_revision_2(signing_key):
    client = _client()
    entry = _saved_entry(client)
    service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="first",
        idempotency_key=uuid4(),
    )
    note = service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=1,
        note_text="second",
        idempotency_key=uuid4(),
    )
    assert note.revision == 2


def test_stale_expected_revision_conflicts(signing_key):
    client = _client()
    entry = _saved_entry(client)
    service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="first",
        idempotency_key=uuid4(),
    )
    with pytest.raises(HistoryNoteConflict):
        service.save_note(
            owner_key=OWNER,
            entry_id=entry.id,
            expected_revision=0,
            note_text="stale attempt",
            idempotency_key=uuid4(),
        )


def test_duplicate_note_retry_returns_same_revision(signing_key):
    client = _client()
    entry = _saved_entry(client)
    key = uuid4()
    first = service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="idempotent note",
        idempotency_key=key,
    )
    second = service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="idempotent note",
        idempotency_key=key,
    )
    assert first.revision == second.revision == 1


def test_same_idempotency_key_different_text_conflicts(signing_key):
    client = _client()
    entry = _saved_entry(client)
    key = uuid4()
    service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="original text",
        idempotency_key=key,
    )
    with pytest.raises(HistoryIdempotencyConflict):
        service.save_note(
            owner_key=OWNER,
            entry_id=entry.id,
            expected_revision=0,
            note_text="different text",
            idempotency_key=key,
        )


def test_concurrent_note_writers_never_duplicate_revision_numbers(signing_key):
    import threading

    client = _client()
    entry = _saved_entry(client)
    results: list = []
    errors: list = []

    def _worker(i: int):
        try:
            results.append(
                service.save_note(
                    owner_key=OWNER,
                    entry_id=entry.id,
                    expected_revision=0,
                    note_text=f"attempt {i}",
                    idempotency_key=uuid4(),
                )
            )
        except HistoryNoteConflict:
            pass
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors, errors
    # Exactly one writer should have won revision 1; the rest conflict.
    assert len(results) == 1
    assert results[0].revision == 1
