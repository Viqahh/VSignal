"""Opaque keyset-pagination cursor for `GET /api/v1/history`.

Encodes only `(saved_at, id)` — the exact tie-broken ordering key the
list query already uses (`saved_at DESC, id DESC`). Owner identity is
never encoded in the cursor: owner scoping is applied independently,
server-side, from the validated session on every request, so a cursor
cannot be used to read another owner's page even if intercepted.
"""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime
from uuid import UUID

MAX_CURSOR_LENGTH = 512


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes | None:
    if any(c in "+/=" for c in text):
        return None
    padding = "=" * (-len(text) % 4)
    try:
        return base64.urlsafe_b64decode(text + padding)
    except Exception:  # noqa: BLE001
        return None


def encode_cursor(saved_at: datetime, entry_id: UUID) -> str:
    if saved_at.tzinfo is None:
        raise ValueError("encode_cursor requires a timezone-aware saved_at")
    payload = {
        "saved_at": saved_at.astimezone(UTC).isoformat(),
        "id": str(entry_id),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return _b64url_encode(raw)


def decode_cursor(cursor: str) -> tuple[datetime, UUID] | None:
    """Returns `(saved_at, id)` on success, `None` for anything
    malformed. Never raises; the caller maps `None` to
    `InvalidHistoryCursor`. No SQL text or raw exception is ever derived
    from this parse."""
    if not isinstance(cursor, str) or not cursor or len(cursor) > MAX_CURSOR_LENGTH:
        return None
    raw = _b64url_decode(cursor)
    if raw is None:
        return None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(payload, dict) or set(payload.keys()) != {"saved_at", "id"}:
        return None
    saved_at_raw = payload["saved_at"]
    id_raw = payload["id"]
    if not isinstance(saved_at_raw, str) or not isinstance(id_raw, str):
        return None
    try:
        saved_at = datetime.fromisoformat(saved_at_raw)
    except ValueError:
        return None
    if saved_at.tzinfo is None:
        return None
    try:
        entry_id = UUID(id_raw)
    except ValueError:
        return None
    return saved_at.astimezone(UTC), entry_id
