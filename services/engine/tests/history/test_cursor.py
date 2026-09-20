"""Opaque keyset-pagination cursor — fully offline."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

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


def _cursor_for_saved_at(saved_at_raw: str, entry_id: str | None = None) -> str:
    import base64
    import json

    raw = json.dumps({"saved_at": saved_at_raw, "id": entry_id or str(uuid4())}).encode("utf-8")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def test_canonical_utc_offset_timestamp_accepted():
    """D100 Finding 5: an exact `+00:00` offset timestamp is accepted."""
    entry_id = str(uuid4())
    cursor = _cursor_for_saved_at("2026-01-01T00:00:00+00:00", entry_id)
    decoded = decode_cursor(cursor)
    assert decoded is not None
    assert decoded[1] == UUID(entry_id)


def test_z_suffix_timestamp_accepted():
    """D100 Finding 5: Python's `datetime.fromisoformat` (3.11+) treats a
    `Z` suffix as exactly UTC, so it must be accepted."""
    entry_id = str(uuid4())
    cursor = _cursor_for_saved_at("2026-01-01T00:00:00Z", entry_id)
    decoded = decode_cursor(cursor)
    assert decoded is not None
    assert decoded[0] == datetime(2026, 1, 1, tzinfo=UTC)


def test_nonzero_utc_offset_timestamp_rejected():
    """D100 Finding 5: a timezone-aware but non-UTC offset must be
    rejected outright, never silently normalized to UTC."""
    cursor = _cursor_for_saved_at("2026-01-01T07:00:00+07:00")
    assert decode_cursor(cursor) is None


def test_negative_nonzero_utc_offset_timestamp_rejected():
    cursor = _cursor_for_saved_at("2025-12-31T19:00:00-05:00")
    assert decode_cursor(cursor) is None


def test_padded_cursor_rejected():
    """D100 Finding 5: cursor decoding uses the same strict base64url
    decoder as capture tokens -- standard padding must be rejected."""
    import base64
    import json

    raw = json.dumps(
        {"saved_at": "2026-01-01T00:00:00+00:00", "id": str(uuid4())},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    unpadded = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    padded = unpadded + "=" * (-len(unpadded) % 4 or 4)
    assert decode_cursor(padded) is None


def test_standard_base64_alphabet_cursor_rejected():
    """D100 Finding 5: a standard-alphabet (`+`/`/`) re-encoding of a
    valid cursor payload must be rejected."""
    import base64
    import json

    raw = json.dumps(
        {"saved_at": "2026-01-01T00:00:00+00:00", "id": str(uuid4())},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    standard = base64.b64encode(raw).decode("ascii")
    if "+" not in standard and "/" not in standard:
        return  # this particular payload happened not to need the standard alphabet
    assert decode_cursor(standard) is None


def test_extra_keys_in_payload_rejected():
    import base64
    import json

    raw = json.dumps(
        {"saved_at": "2026-01-01T00:00:00+00:00", "id": str(uuid4()), "owner": "someone"}
    ).encode("utf-8")
    cursor = base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")
    assert decode_cursor(cursor) is None
