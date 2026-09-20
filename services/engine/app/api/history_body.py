"""Bounded, streaming JSON body reading for the A5 History API.

Mirrors `app/api/chart_upload.py`'s bounded-streaming technique (frozen
counter, never `await request.body()`/`request.json()` before enforcing
the limit) for JSON request bodies instead of raw image bytes. A direct
engine caller bypassing the Next.js browser UI must not be able to force
this process to materialize an arbitrarily large body before any size
check runs.
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import Request

#: Frozen (D99 §26): the History artifact-save endpoint's absolute
#: request-body ceiling.
MAX_HISTORY_ARTIFACT_BYTES = 1 * 1024 * 1024

#: Frozen (D99 §27): the note-mutation endpoint's absolute request-body
#: ceiling — deliberately much smaller than the artifact-save ceiling.
#: The note's own semantic maximum (`MAX_NOTE_LENGTH` Unicode characters)
#: is enforced separately by `app.history.models.SaveNoteRequest`; this
#: is a defense-in-depth transport bound so a multi-megabyte body is
#: rejected before JSON deserialization even runs.
MAX_HISTORY_NOTE_BODY_BYTES = 16 * 1024


class HistoryBodyError(Exception):
    code = "HISTORY_BODY_ERROR"
    http_status = 400


class HistoryArtifactTooLargeBody(HistoryBodyError):
    code = "HISTORY_ARTIFACT_TOO_LARGE"
    http_status = 413


class HistoryEmptyBody(HistoryBodyError):
    code = "INVALID_HISTORY_ARTIFACT"
    http_status = 422


class HistoryInvalidJsonBody(HistoryBodyError):
    code = "INVALID_HISTORY_ARTIFACT"
    http_status = 400


def _parse_content_length(raw: str) -> int | None:
    try:
        value = int(raw.strip())
    except ValueError:
        return None
    return value if value >= 0 else None


async def read_bounded_json(request: Request, *, max_bytes: int) -> dict[str, Any]:
    """Stream the request body, aborting as soon as more than `max_bytes`
    has been received. A present `Content-Length` header is only an
    early, defense-in-depth check — the streaming byte counter remains
    authoritative regardless of whether it is absent, understates the
    real size, or lies."""
    content_length_header = request.headers.get("content-length")
    if content_length_header is not None:
        content_length = _parse_content_length(content_length_header)
        if content_length is not None and content_length > max_bytes:
            raise HistoryArtifactTooLargeBody("request body exceeds the maximum allowed size")

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            raise HistoryArtifactTooLargeBody("request body exceeds the maximum allowed size")
        chunks.append(chunk)

    data = b"".join(chunks)
    if len(data) == 0:
        raise HistoryEmptyBody("request body is empty")
    try:
        parsed = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HistoryInvalidJsonBody("request body is not valid JSON") from exc
    if not isinstance(parsed, dict):
        raise HistoryInvalidJsonBody("request body must be a JSON object")
    return parsed
