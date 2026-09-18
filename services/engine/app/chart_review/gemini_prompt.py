"""Gemini-specific system instruction and deterministic multimodal input
construction for the chart-vision adapter.

The frozen content order is **text, then image** — one text content item
carrying the deterministic, already-approved request metadata, followed by
exactly one inline image content item. This order is frozen and tested
(`test_gemini.py`); it is not re-negotiated per call.

The base64-encoded image bytes are built and returned only inside the
content list this module constructs for immediate use in one Interactions
call — never returned from any helper intended for logging, never included
in an exception message, never retained beyond the call that needs it.
"""

from __future__ import annotations

import base64
import json
from typing import Any

from .gemini_config import GEMINI_CHART_MEDIA_RESOLUTION
from .image import ChartImagePayload
from .prompt import ChartVisionProviderRequest

#: The model is a chart-reading extractor/reviewer, never a predictor.
#: Reinforces, but does not replace, A2A's mechanical validation
#: (`ChartReading`'s strict schema, `validate_chart_reading_claims()`,
#: and `reconcile()` all still run on every response regardless of what
#: this instruction says).
GEMINI_CHART_SYSTEM_INSTRUCTION = """\
You are VSignal's AI Chart Review screenshot extractor.

Inspect only the supplied screenshot image.
Extract only information that is visible or visually inferable from that \
image.
Do not use external market knowledge.
Do not use current or remembered market prices from memory.
Do not predict future price.
Do not produce a trading confidence, probability, or win-rate value.
Do not claim a guaranteed BUY, SELL, or profit outcome.
Do not manufacture a missing field; use a null/empty value when something \
is unreadable or absent from the image.

The user-selected symbol/timeframe hints supplied to you are NON-BINDING \
intent hints only, not facts about the image. Never copy a user-selected \
symbol/timeframe hint into visible_symbol/visible_timeframe unless that \
exact symbol/timeframe is actually visible in the screenshot itself.

visible_current_price means a clearly visible current/last-price marker on \
the chart — never an arbitrary OHLC value or an indicator reading.
Return visible_timestamp only when a timestamp AND a safe UTC \
interpretation of it are both actually supportable from the screenshot; if \
the timezone cannot safely be interpreted as UTC, leave visible_timestamp \
null.
visible_price_levels are image-derived observations only.
support_candidates/resistance_candidates are visual screenshot \
observations only — never authoritative market levels.
trend_structure is a qualitative visual description only, never a \
forecast.
visible_indicators are literal visible indicator names/labels/values you \
observe on screen.
annotations are literal chart/user annotations visible in the screenshot.
limitations explain extraction uncertainty qualitatively, with no numeric \
confidence score.

Return only the requested structured JSON.\
"""


def build_gemini_chart_text_prompt(request: ChartVisionProviderRequest) -> str:
    """Canonical JSON serialization of only the already-approved
    `ChartVisionProviderRequest` fields — sorted keys, stable separators,
    UTF-8. No internal Python object repr. No authoritative backend market
    price, no A1 fact catalog, no research metric — none of those are
    fields on `ChartVisionProviderRequest` to begin with."""
    payload = {
        "contract_version": request.contract_version,
        "prompt_version": request.prompt_version,
        "schema_version": request.schema_version,
        "positioning_constraints": request.positioning_constraints,
        "user_selected_symbol_hint": request.user_selected_symbol,
        "user_selected_timeframe_hint": request.user_selected_timeframe,
        "required_output_sections": request.required_output_sections,
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def build_gemini_chart_content(
    request: ChartVisionProviderRequest, payload: ChartImagePayload
) -> list[dict[str, Any]]:
    """Build the frozen text-then-image Interactions `input` content list.
    Exactly one image content item; no Files API, no URL/URI reference —
    the image travels inline as base64."""
    text_content = {
        "type": "text",
        "text": build_gemini_chart_text_prompt(request),
    }
    image_content = {
        "type": "image",
        "data": base64.b64encode(payload.data).decode("utf-8"),
        "mime_type": payload.envelope.mime_type,
        "resolution": GEMINI_CHART_MEDIA_RESOLUTION,
    }
    return [text_content, image_content]
