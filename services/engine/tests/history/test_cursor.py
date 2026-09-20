"""Opaque keyset-pagination cursor — fully offline."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from app.history.cursor import decode_cursor, encode_cursor


def test_round_trip():
    saved_at = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    entry_id = uuid4()
    cursor = encode_cursor(saved_at, entry_id)
    decoded = decode_cursor(cursor)
    assert decoded is not None
    decoded_saved_at, decoded_id = decoded
    assert decoded_saved_at == saved_at
    assert decoded_id == entry_id


def test_invalid_base64_rejected():
    assert decode_cursor("not-valid-base64!!!") is None


def test_wrong_json_shape_rejected():
    import base64
    import json

    raw = json.dumps({"unexpected": "shape"}).encode("utf-8")
    cursor = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    assert decode_cursor(cursor) is None


def test_naive_timestamp_rejected():
    import base64
    import json
    from uuid import uuid4 as _uuid4

    raw = json.dumps({"saved_at": "2026-01-01T00:00:00", "id": str(_uuid4())}).encode("utf-8")
    cursor = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    assert decode_cursor(cursor) is None


def test_invalid_uuid_rejected():
    import base64
    import json

    raw = json.dumps({"saved_at": "2026-01-01T00:00:00+00:00", "id": "not-a-uuid"}).encode(
        "utf-8"
    )
    cursor = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    assert decode_cursor(cursor) is None


def test_oversized_cursor_rejected():
    assert decode_cursor("a" * 10_000) is None


def test_empty_cursor_rejected():
    assert decode_cursor("") is None


def test_encode_requires_timezone_aware_datetime():
    import pytest

    with pytest.raises(ValueError):
        encode_cursor(datetime(2026, 1, 1), uuid4())
