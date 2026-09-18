"""Provider-neutral chart-screenshot input envelope, ephemeral raw-byte
payload, and validation.

Two distinct objects exist deliberately:

- `ChartImageInput` — the SAFE metadata envelope (`mime_type`/
  `byte_length`/`content_digest`). Never holds raw bytes. Always safe to
  log, repr, serialize, or embed in error text/result provenance — it is
  the only image-derived object that ever crosses into
  `ChartReviewResult`/`ChartReviewProvenance`. `extra="forbid"` rejects
  any additional field.
- `ChartImagePayload` — an ephemeral, provider-bound carrier of the raw
  bytes plus its `envelope`. It exists only for the duration of one
  `ChartReviewService.review()` call, is passed directly to
  `ChartVisionProvider.generate()` as a second, separate argument (never
  merged into the pydantic `ChartVisionProviderRequest`, so it can never
  be swept into a `model_dump()`/JSON serialization of that request), and
  is never stored, returned, or persisted anywhere. Its raw bytes are
  hidden from `repr()`/`str()` mechanically (a dataclass field with
  `repr=False`), not merely by convention.

  `envelope` is NOT a constructor parameter (`field(init=False)`) — it is
  always derived from `data`/`mime_type` inside `__post_init__`, which
  runs `build_chart_image_input()`'s own validation (non-empty,
  `<= MAX_CHART_IMAGE_BYTES`, MIME allowlist) and computes the digest from
  the actual bytes on `self`. A caller therefore cannot construct a
  `ChartImagePayload` whose `envelope` describes different bytes than
  `data`, and cannot bypass validation by constructing one directly —
  `ChartImagePayload(mime_type=..., data=...)` and
  `build_chart_image_payload(data, mime_type=...)` are equivalent; the
  latter exists only for call-site readability.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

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

    model_config = {"frozen": True, "extra": "forbid"}

    mime_type: str
    byte_length: int
    content_digest: str


class ChartImageValidationError(ValueError):
    """Raised when raw image bytes fail A2A's validation rules. The raised
    message never contains the raw bytes themselves."""


def build_chart_image_input(data: bytes, *, mime_type: str) -> ChartImageInput:
    """Validate raw chart-image bytes and return a byte-free envelope
    computed from those exact bytes.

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


@dataclass(frozen=True)
class ChartImagePayload:
    """Ephemeral service->provider carrier of the actual raw image bytes.

    `envelope` is derived, never supplied — see module docstring. `data`
    is excluded from the dataclass-generated `__repr__` (and, since no
    `__str__` is defined, from the default `str()` too) by
    `field(repr=False)` — a mechanical guarantee, not a comment. This
    object is never a pydantic model field, so it can never be swept into
    any `model_dump()`/JSON serialization, and it is never assigned to any
    `ChartReviewResult`/`ChartReviewProvenance` field."""

    mime_type: str
    data: bytes = field(repr=False)
    envelope: ChartImageInput = field(init=False)

    def __post_init__(self) -> None:
        envelope = build_chart_image_input(self.data, mime_type=self.mime_type)
        object.__setattr__(self, "envelope", envelope)


def build_chart_image_payload(data: bytes, *, mime_type: str) -> ChartImagePayload:
    """Validate raw chart-image bytes and return an ephemeral payload
    carrying both the derived, safe envelope and the raw bytes themselves
    — the only object in A2A that legitimately holds raw image bytes.
    Equivalent to `ChartImagePayload(mime_type=mime_type, data=data)`;
    provided for call-site readability."""
    return ChartImagePayload(mime_type=mime_type, data=data)
