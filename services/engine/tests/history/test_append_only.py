"""Append-only DB enforcement — DB-gated (§45).

Direct SQL `UPDATE`/`DELETE` against either A5 table must fail at the
database level (a `BEFORE UPDATE OR DELETE` trigger raising), not merely
be absent from the repository's own API surface.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.history import service
from app.history.models import HistoryArtifactType
from app.main import app
from app.persistence.db import get_engine

from .conftest import get_signed_analysis_response, requires_db

pytestmark = requires_db

OWNER = "a" * 64


def _saved_entry():
    client = TestClient(app, raise_server_exceptions=False)
    body, token = get_signed_analysis_response(client)
    return service.save_artifact(
        owner_key=OWNER,
        artifact_type=HistoryArtifactType.ANALYSIS,
        raw_artifact=body,
        capture_token=token,
        idempotency_key=uuid4(),
    )


def test_update_history_entries_rejected(signing_key):
    entry = _saved_entry()
    engine = get_engine()
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE history_entries SET symbol = 'ETHUSDT' WHERE id = :id"),
                {"id": entry.id},
            )


def test_delete_history_entries_rejected(signing_key):
    entry = _saved_entry()
    engine = get_engine()
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM history_entries WHERE id = :id"), {"id": entry.id})


def test_update_history_note_revisions_rejected(signing_key):
    entry = _saved_entry()
    note = service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="a note",
        idempotency_key=uuid4(),
    )
    engine = get_engine()
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE history_note_revisions SET note_text = 'tampered' "
                    "WHERE entry_id = :id"
                ),
                {"id": entry.id},
            )
    assert note.note_text == "a note"


def test_delete_history_note_revisions_rejected(signing_key):
    entry = _saved_entry()
    service.save_note(
        owner_key=OWNER,
        entry_id=entry.id,
        expected_revision=0,
        note_text="a note",
        idempotency_key=uuid4(),
    )
    engine = get_engine()
    with pytest.raises(DBAPIError):
        with engine.begin() as conn:
            conn.execute(
                text("DELETE FROM history_note_revisions WHERE entry_id = :id"), {"id": entry.id}
            )
