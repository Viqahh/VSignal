"""Provider-neutral chart-screenshot input envelope and validation.

Raw image bytes never cross into a persisted domain object: they are read
once here to compute `byte_length`/`content_digest`, then discarded. The
resulting `ChartImageInput` carries no bytes, so it is always safe to log,
repr, or embed in error text or result provenance.
"""

from __future__ import annotations

import hashlib

from pydantic import BaseModel

#: Frozen allowlist for chart screenshots. Reject unsupported MIME types
#: before provider invocation.
ALLOWED_CHART_IMAGE_MIME_TYPES: frozenset[str] = frozenset(
    {"image/png", "image/jpeg", "image/webp"}
)

#: Conservative internal A2 screenshot limit — deliberately below Gemini's
#: current inline multimodal request ceiling, and gives future A3 upload
#: handling bounded memory behavior.
MAX_CHART_IMAGE_BYTES = 8 * 1024 * 1024


class ChartImageInput(BaseModel):
    """A validated chart-image envelope. Never holds raw bytes — only the
    metadata needed for provider invocation and audit identity."""

    model_config = {"frozen": True}

    mime_type: str
    byte_length: int
    content_digest: str


class ChartImageValidationError(ValueError):
    """Raised when raw image bytes fail A2A's validation rules. The raised
    message never contains the raw bytes themselves."""


def build_chart_image_input(data: bytes, *, mime_type: str) -> ChartImageInput:
    """Validate raw chart-image bytes and return a byte-free envelope.

    Rejects (in this order): a zero-byte input, an over-limit input, and an
    unsupported MIME type. EXIF and filename metadata are never inspected
    or trusted."""
    if len(data) == 0:
        raise ChartImageValidationError("chart image is empty")
    if len(data) > MAX_CHART_IMAGE_BYTES:
        raise ChartImageValidationError(
            f"chart image exceeds the {MAX_CHART_IMAGE_BYTES}-byte limit"
        )
    if mime_type not in ALLOWED_CHART_IMAGE_MIME_TYPES:
        raise ChartImageValidationError(f"unsupported chart image mime_type: {mime_type!r}")

    digest = hashlib.sha256(data).hexdigest()
    return ChartImageInput(mime_type=mime_type, byte_length=len(data), content_digest=digest)
