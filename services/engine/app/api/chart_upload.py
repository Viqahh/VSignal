"""Bounded, streaming raw chart-image upload handling for A3B3's Chart
Review endpoint.

The request body is the raw image bytes (no `multipart/form-data`, no
filename, no new dependency) — the browser/frontend POSTs the selected
`File`/`Blob` directly with its own `Content-Type`. Every check here runs
*before* `build_chart_image_payload()` (the accepted A2 builder) is ever
called, and *before* any market-data or AI-provider work, per the
required "reject invalid input before spending external-provider work"
rule.

Reuses (never duplicates) A2's own `MAX_CHART_IMAGE_BYTES`/
`ALLOWED_CHART_IMAGE_MIME_TYPES`.
"""

from __future__ import annotations

from fastapi import Request

from app.chart_review.image import ALLOWED_CHART_IMAGE_MIME_TYPES, MAX_CHART_IMAGE_BYTES

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_JPEG_SIGNATURE = b"\xff\xd8\xff"
_WEBP_RIFF = b"RIFF"
_WEBP_TAG = b"WEBP"


class ChartUploadError(Exception):
    """Base class for every sanitized A3B3 chart-upload failure. The
    message is always a fixed, safe string — never a raw header value,
    raw image bytes, or a client-controlled MIME token."""

    code = "CHART_UPLOAD_ERROR"
    http_status = 400


class UnsupportedImageMediaType(ChartUploadError):
    code = "UNSUPPORTED_IMAGE_MEDIA_TYPE"
    http_status = 415


class InvalidContentLength(ChartUploadError):
    code = "INVALID_CONTENT_LENGTH"
    http_status = 400


class ImageTooLarge(ChartUploadError):
    code = "IMAGE_TOO_LARGE"
    http_status = 413


class EmptyImage(ChartUploadError):
    code = "EMPTY_IMAGE"
    http_status = 422


class InvalidImageContent(ChartUploadError):
    code = "INVALID_IMAGE_CONTENT"
    http_status = 422


def normalize_chart_mime_type(content_type: str | None) -> str:
    """Parse the HTTP `Content-Type` media token safely: strip any
    `; charset=...`-style parameters, normalize whitespace/ASCII case,
    and require membership in the frozen allowlist. Never echoes the raw
    header value in an error. A filename is never present in this
    raw-body contract and is never used to infer trust."""
    if content_type is None or not content_type.strip():
        raise UnsupportedImageMediaType("missing Content-Type header")
    token = content_type.split(";", 1)[0].strip().lower()
    if token not in ALLOWED_CHART_IMAGE_MIME_TYPES:
        raise UnsupportedImageMediaType("unsupported image media type")
    return token


def _parse_content_length(raw: str) -> int:
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise InvalidContentLength("invalid Content-Length header") from exc
    if value < 0:
        raise InvalidContentLength("invalid Content-Length header")
    return value


async def read_bounded_chart_image(
    request: Request, *, max_bytes: int = MAX_CHART_IMAGE_BYTES
) -> bytes:
    """Stream the request body, aborting as soon as more than `max_bytes`
    has been received — never materializing an arbitrarily large body
    before enforcing the limit. A present `Content-Length` header is used
    only as an early, defense-in-depth check (invalid/negative -> `400`,
    `> max_bytes` -> `413` before any body iteration, `0` -> `422`); the
    streaming byte counter below remains authoritative regardless of
    whether `Content-Length` is absent, understates the real body size,
    or is otherwise untrustworthy."""
    content_length_header = request.headers.get("content-length")
    if content_length_header is not None:
        content_length = _parse_content_length(content_length_header)
        if content_length > max_bytes:
            raise ImageTooLarge("chart image exceeds the maximum allowed size")
        if content_length == 0:
            raise EmptyImage("chart image is empty")

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > max_bytes:
            raise ImageTooLarge("chart image exceeds the maximum allowed size")
        chunks.append(chunk)

    data = b"".join(chunks)
    if len(data) == 0:
        raise EmptyImage("chart image is empty")
    return data


def _matches_signature(mime_type: str, data: bytes) -> bool:
    if mime_type == "image/png":
        return data.startswith(_PNG_SIGNATURE)
    if mime_type == "image/jpeg":
        return data.startswith(_JPEG_SIGNATURE)
    if mime_type == "image/webp":
        return len(data) >= 12 and data[0:4] == _WEBP_RIFF and data[8:12] == _WEBP_TAG
    return False  # unreachable: mime_type is already allowlist-checked


def validate_chart_image_signature(mime_type: str, data: bytes) -> None:
    """Minimal format-signature consistency check (not full image
    decoding, no Pillow/image-decoding dependency added). A
    client-controlled `Content-Type` alone is not trusted evidence of the
    actual byte format."""
    if not _matches_signature(mime_type, data):
        raise InvalidImageContent("declared image media type does not match image content")
