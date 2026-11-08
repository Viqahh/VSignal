"""OpenAI-specific strict response schema and deterministic multimodal
input construction for the chart-vision adapter.

The system instruction and the canonical text payload are imported
unchanged from `gemini_prompt.py`: their content is provider-neutral
(what the model may and may not extract from a screenshot), A2A's
`ChartReading` validation, `validate_chart_reading_claims()` and
`reconcile()` all still run on the response regardless of provider, and
sending byte-identical instructions is what makes an OpenAI-vs-Gemini
comparison mean anything. One prompt, one source of truth; the module
name is historical.

The frozen content order is **text, then image** — one text content item
carrying the deterministic, already-approved request metadata, followed
by exactly one inline image content item — matching the Gemini adapter so
the two providers see the same thing in the same order.

The base64-encoded image bytes are built and returned only inside the
content list this module constructs for immediate use in one Responses
call — never returned from any helper intended for logging, never
included in an exception message, never retained beyond the call that
needs it, and mechanically hidden from `repr()` via the same
`_SensitiveBase64` wrapper the Gemini adapter uses. That wrapper is
imported rather than reimplemented: it is a security control, and one
tested implementation is safer than two.
"""

from __future__ import annotations

import base64
from typing import Any

from app.ai_schema import build_strict_openai_schema

from .gemini_prompt import _SensitiveBase64, build_gemini_chart_text_prompt
from .image import ChartImagePayload
from .models import ChartReading
from .openai_config import OPENAI_CHART_IMAGE_DETAIL
from .prompt import ChartVisionProviderRequest


def build_openai_chart_response_schema() -> dict[str, Any]:
    """Derive an OpenAI-strict-compatible response schema
    deterministically from the accepted `ChartReading.model_json_schema()`
    — `ChartReading` itself is never modified.

    The adaptation is performed by the shared, provider-neutral
    `app.ai_schema.build_strict_openai_schema`, which completes every
    object's `required` list, pins `additionalProperties: false`, and
    converts `const` to a single-value `enum` so
    `ImageObservation.source`/`.authoritative` stay mechanically pinned
    rather than becoming model-authored. No structural constraint is
    weakened, and no field's nullability is changed: a field that may be
    null or empty in `ChartReading` may still be null or empty here.

    `ChartReviewService` (via `ChartReading.model_validate()`) remains the
    final authoritative validator of whatever OpenAI actually returns —
    this schema only shapes the request.
    """
    return build_strict_openai_schema(ChartReading.model_json_schema())


def build_openai_chart_input(
    request: ChartVisionProviderRequest, payload: ChartImagePayload
) -> list[dict[str, Any]]:
    """Build the frozen text-then-image Responses `input` message.

    Exactly one image content item; no Files API, no URL reference — the
    screenshot travels inline as a base64 `data:` URL, wrapped in
    `_SensitiveBase64` so a stray repr of this input (or of the kwargs it
    is embedded in) never exposes the encoded screenshot. The wire value
    is unchanged: `_SensitiveBase64` is a `str` subclass that only
    redacts `repr()`.
    """
    data_url = _SensitiveBase64(
        f"data:{payload.envelope.mime_type};base64,"
        + base64.b64encode(payload.data).decode("utf-8")
    )
    return [
        {
            "role": "user",
            "content": [
                {
                    "type": "input_text",
                    "text": build_gemini_chart_text_prompt(request),
                },
                {
                    "type": "input_image",
                    "image_url": data_url,
                    "detail": OPENAI_CHART_IMAGE_DETAIL,
                },
            ],
        }
    ]
