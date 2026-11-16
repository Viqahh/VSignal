"""Gemini-specific system instruction, sanitized structured-output schema,
and deterministic multimodal input construction for the chart-vision
adapter.

The frozen content order is **text, then image** — one text content item
carrying the deterministic, already-approved request metadata, followed by
exactly one inline image content item. This order is frozen and tested
(`test_gemini.py`); it is not re-negotiated per call.

The base64-encoded image bytes are built and returned only inside the
content list this module constructs for immediate use in one Interactions
call — never returned from any helper intended for logging, never included
in an exception message, never retained beyond the call that needs it, and
mechanically hidden from `repr()` (see `_SensitiveBase64`) even though the
underlying string value transmitted over the wire is unchanged.
"""

from __future__ import annotations

import base64
import json
from typing import Any

from .gemini_config import GEMINI_CHART_MEDIA_RESOLUTION
from .image import ChartImagePayload
from .models import ChartReading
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

For every image-observation object (any field with value/source/\
authoritative), provide only the extracted "value". Do not invent or \
promote your own "source" or "authoritative" fields — those are assigned \
mechanically by VSignal after your response is parsed, not authored by \
you.

market_structure, level_zones, indicator_readings and \
conditional_scenarios are structured interpretation. The response schema \
requires all four keys, so a block cannot be left out: when the \
screenshot does not support one, return null for market_structure and an \
empty array [] for level_zones, indicator_readings and \
conditional_scenarios. An empty array is the correct answer for something \
you cannot see, never a failure.
Fill a block whenever the screenshot does support it. If you can point at \
the price action, the drawn line, the legend value or the candles that \
show it, report it — a support or resistance level you can see belongs in \
level_zones, and a chart that visibly could resolve either way belongs in \
conditional_scenarios. Returning an empty array for something the chart \
plainly shows is as wrong as inventing one.
Every structural claim, zone, indicator interpretation and scenario must \
cite what you actually saw in its evidence. An evidence item is a short \
phrase of at least eight characters naming the visible feature, for \
example "rejected twice at this line" — never "x", "n/a" or a bare \
number. A claim whose evidence is missing or is only a placeholder is \
rejected, so either write what you saw or leave that claim out.
Interpret an indicator only when its value is legible on screen. If an \
indicator is not present or not readable, leave it out — never infer EMA, \
RSI, MACD or volume from price action alone.
A conditional scenario is an educational observation about what the chart \
would have to do next, stated as a condition. It is not a forecast, not a \
prediction of price, and not a trade recommendation, entry, stop, target \
or position size: the rule above against predicting price does not stop \
you describing a condition the chart itself makes visible. State both the \
trigger that would activate it and the condition that would invalidate \
it. Provide at most one bullish and one bearish scenario, and never rank \
them or imply either is more likely.
Never output a probability, confidence, win rate, expectancy or any other \
numeric likelihood in any field.

Return only the requested structured JSON.\
"""


class _SensitiveBase64(str):
    """A base64-encoded inline image string that behaves exactly like
    `str` for equality, hashing, and JSON serialization — the SDK
    transmits the identical underlying character data — but whose
    `repr()` is redacted, so a stray `repr(content)`/`repr(kwargs)`/log
    statement can never expose the inline image data. Never converted
    back into a plain `str` before it reaches the SDK; only ever
    constructed once, immediately before being placed on the image
    content item."""

    def __repr__(self) -> str:  # noqa: D105 - intentional redaction, not a doc gap
        return "<redacted-inline-image>"


#: JSON-Schema keywords `ChartReading.model_json_schema()` can emit that
#: are outside Gemini's documented Interactions structured-output subset
#: (`const`/`default` come from `ImageObservation.source`/`.authoritative`
#: `Literal` fields and their defaults; `pattern` comes from the Decimal
#: string-validation branch). Stripped recursively, everywhere they occur
#: — never any other keyword, and never a property name (no field in
#: `ChartReading` is named `const`/`default`/`pattern`). Structural
#: keywords are all preserved verbatim: `$defs`/`$ref`/`type`/`format`/
#: `title`/`description`/`enum`/`items`/`prefixItems`/`minItems`/
#: `maxItems`/`minimum`/`maximum`/`anyOf`/`oneOf`/`properties`/
#: `additionalProperties`/`required`.
_UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS = frozenset({"const", "default", "pattern"})


def _strip_unsupported_schema_keywords(node: Any) -> Any:
    if isinstance(node, dict):
        return {
            key: _strip_unsupported_schema_keywords(value)
            for key, value in node.items()
            if key not in _UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS
        }
    if isinstance(node, list):
        return [_strip_unsupported_schema_keywords(item) for item in node]
    return node


def build_gemini_chart_response_schema() -> dict[str, Any]:
    """Derive a Gemini-Interactions-compatible response schema
    deterministically from the accepted `ChartReading.model_json_schema()`
    — `ChartReading` itself is never modified. Only
    `_UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS` are removed, recursively,
    everywhere they appear; no structural constraint is weakened.
    `ChartReviewService` (via `ChartReading.model_validate()`) remains the
    final authoritative validator of whatever Gemini actually returns —
    this sanitized schema only shapes the request sent to Gemini, it does
    not relax runtime validation of the response."""
    return _strip_unsupported_schema_keywords(ChartReading.model_json_schema())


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
    the image travels inline as base64, wrapped in `_SensitiveBase64` so a
    stray repr of this content list (or the kwargs it is embedded in)
    never exposes the encoded screenshot."""
    text_content = {
        "type": "text",
        "text": build_gemini_chart_text_prompt(request),
    }
    image_content = {
        "type": "image",
        "data": _SensitiveBase64(base64.b64encode(payload.data).decode("utf-8")),
        "mime_type": payload.envelope.mime_type,
        "resolution": GEMINI_CHART_MEDIA_RESOLUTION,
    }
    return [text_content, image_content]
