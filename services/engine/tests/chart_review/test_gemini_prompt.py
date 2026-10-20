"""Gemini chart-vision input construction: deterministic text prompt,
frozen text-then-image content order, base64 fidelity, and the system
instruction's required constraints."""

from __future__ import annotations

import base64
import json

from app.chart_review.gemini_prompt import (
    _UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS,
    GEMINI_CHART_SYSTEM_INSTRUCTION,
    build_gemini_chart_content,
    build_gemini_chart_response_schema,
    build_gemini_chart_text_prompt,
)
from app.chart_review.image import build_chart_image_payload
from app.chart_review.models import ChartReading

from .conftest import make_image_payload


def _walk_schema_keys(node):
    """Yield every dict key anywhere in a JSON-schema tree, recursively."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _walk_schema_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_schema_keys(item)


def _request(**overrides):
    from app.chart_review.prompt import build_chart_vision_request

    payload = overrides.pop("payload", make_image_payload())
    return build_chart_vision_request(
        payload.envelope,
        user_selected_symbol=overrides.pop("user_selected_symbol", "BTCUSDT"),
        user_selected_timeframe=overrides.pop("user_selected_timeframe", "H1"),
    )


def test_text_prompt_is_deterministic():
    request = _request()
    first = build_gemini_chart_text_prompt(request)
    second = build_gemini_chart_text_prompt(request)
    assert first == second


def test_text_prompt_is_canonical_json():
    request = _request()
    serialized = build_gemini_chart_text_prompt(request)
    parsed = json.loads(serialized)
    canonical = json.dumps(parsed, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert serialized == canonical
    assert parsed["contract_version"] == request.contract_version


def test_text_prompt_carries_only_approved_request_fields():
    request = _request()
    parsed = json.loads(build_gemini_chart_text_prompt(request))
    expected_keys = {
        "contract_version",
        "prompt_version",
        "schema_version",
        "positioning_constraints",
        "user_selected_symbol_hint",
        "user_selected_timeframe_hint",
        "required_output_sections",
    }
    assert set(parsed.keys()) == expected_keys


def test_text_prompt_hints_are_labeled_as_hints_not_facts():
    request = _request(user_selected_symbol="ETHUSDT", user_selected_timeframe="M15")
    parsed = json.loads(build_gemini_chart_text_prompt(request))
    assert parsed["user_selected_symbol_hint"] == "ETHUSDT"
    assert parsed["user_selected_timeframe_hint"] == "M15"


def test_no_authoritative_price_or_research_markers_in_text_prompt():
    request = _request()
    serialized = build_gemini_chart_text_prompt(request).lower()
    for marker in ("research", "r2b", "wilson", "hit_rate", "backtest", "fact_catalog"):
        assert marker not in serialized


def test_content_order_is_text_then_image():
    payload = make_image_payload()
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    assert len(content) == 2
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image"


def test_exactly_one_image_content_item():
    payload = make_image_payload()
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    image_items = [item for item in content if item["type"] == "image"]
    assert len(image_items) == 1


def test_image_content_carries_resolution_high():
    payload = make_image_payload()
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    image_item = content[1]
    assert image_item["resolution"] == "high"


def test_image_content_mime_type_matches_payload_exactly():
    payload = build_chart_image_payload(b"jpeg-bytes-here", mime_type="image/jpeg")
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    assert content[1]["mime_type"] == "image/jpeg"
    assert content[1]["mime_type"] == payload.envelope.mime_type


def test_base64_decodes_to_exact_payload_bytes():
    data = b"exact chart screenshot bytes for base64 round-trip"
    payload = build_chart_image_payload(data, mime_type="image/png")
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    decoded = base64.b64decode(content[1]["data"])
    assert decoded == data


def test_no_file_api_or_url_reference_in_image_content():
    payload = make_image_payload()
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    image_item = content[1]
    assert "file_id" not in image_item
    assert "uri" not in image_item
    assert "url" not in image_item
    assert set(image_item.keys()) == {"type", "data", "mime_type", "resolution"}


def test_raw_bytes_never_appear_literally_in_content_repr():
    marker = b"MARKER_RAW_BYTES_NEVER_LITERAL_IN_REPR"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    assert marker not in repr(content).encode()


def test_base64_encoded_image_never_appears_literally_in_content_repr():
    marker = b"MARKER_BASE64_NEVER_LITERAL_IN_REPR_5566"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    b64_marker = base64.b64encode(marker).decode("utf-8")
    assert b64_marker not in repr(content)
    image_item = content[1]
    assert b64_marker not in repr(image_item)
    assert "<redacted-inline-image>" in repr(image_item)
    # The full base64 string is still the real value used for JSON/HTTP
    # serialization -- only repr() is redacted.
    assert image_item["data"] == b64_marker
    assert str(image_item["data"]) == b64_marker


def test_sensitive_base64_serializes_identically_to_plain_str_in_json():
    import json

    marker = b"MARKER_JSON_ROUNDTRIP_CHECK_778899"
    payload = build_chart_image_payload(marker, mime_type="image/png")
    request = _request(payload=payload)
    content = build_gemini_chart_content(request, payload)
    image_item = content[1]
    serialized = json.dumps(image_item)
    b64_marker = base64.b64encode(marker).decode("utf-8")
    assert f'"data": "{b64_marker}"' in serialized or f'"data":"{b64_marker}"' in serialized
    assert "<redacted-inline-image>" not in serialized


# --- sanitized structured-output schema ------------------------------------


def test_sanitized_schema_contains_no_unsupported_gemini_keywords():
    """Recursively walks the ACTUAL schema built for Gemini and proves no
    unsupported keyword remains anywhere in the tree."""
    schema = build_gemini_chart_response_schema()
    keys = set(_walk_schema_keys(schema))
    assert not keys & _UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS
    assert _UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS == {"const", "default", "pattern"}


def test_raw_chart_reading_schema_still_contains_unsupported_keywords():
    """Proves ChartReading itself is unmodified and the sanitizer is doing
    real, necessary work -- not sanitizing an already-clean schema.

    The contract is that the raw schema carries *some* keyword Gemini
    rejects, not that Pydantic emits a particular set of them. Which
    keywords appear is Pydantic's representation detail and it legitimately
    changes: 2.13 emitted ``pattern`` for the ``Decimal`` field and 2.14
    does not. ``const`` (from the ``ImageObservation`` Literal fields) and
    ``default`` are stable across both, so they stay asserted by name;
    requiring ``pattern`` would encode an upstream implementation detail as
    a VSignal contract.
    """
    raw_keys = set(_walk_schema_keys(ChartReading.model_json_schema()))
    present_unsupported = raw_keys & _UNSUPPORTED_GEMINI_SCHEMA_KEYWORDS
    assert present_unsupported
    assert "const" in raw_keys
    assert "default" in raw_keys


def test_sanitized_schema_preserves_structural_keywords():
    schema = build_gemini_chart_response_schema()
    keys = set(_walk_schema_keys(schema))
    preserved = {
        "$defs",
        "$ref",
        "type",
        "title",
        "description",
        "properties",
        "additionalProperties",
        "required",
        "anyOf",
    }
    assert preserved & keys == preserved


def test_sanitized_schema_is_deterministic():
    first = build_gemini_chart_response_schema()
    second = build_gemini_chart_response_schema()
    assert first == second


def test_sanitized_schema_does_not_mutate_chart_reading_schema():
    before = ChartReading.model_json_schema()
    build_gemini_chart_response_schema()
    after = ChartReading.model_json_schema()
    assert before == after


# --- system instruction ----------------------------------------------------


def test_system_instruction_forbids_prediction_and_confidence_claims():
    lowered = GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
    for required in (
        "inspect only the supplied screenshot",
        "do not use external market knowledge",
        "do not use current or remembered market prices from memory",
        "do not predict future price",
        "do not produce a trading confidence, probability, or win-rate value",
        "do not claim a guaranteed buy, sell, or profit outcome",
        "do not manufacture a missing field",
    ):
        assert required in lowered


def test_system_instruction_labels_hints_as_non_binding():
    lowered = GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
    assert "non-binding" in lowered
    assert "never copy a user-selected symbol/timeframe hint" in lowered


def test_system_instruction_defines_visible_current_price_strictly():
    lowered = GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
    assert (
        "visible_current_price means a clearly visible current/last-price marker" in lowered
    )
    assert "never an arbitrary ohlc value" in lowered


def test_system_instruction_requires_safe_utc_timestamp_interpretation():
    lowered = GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
    assert "safe utc interpretation" in lowered
    assert "leave visible_timestamp null" in lowered


def test_system_instruction_labels_support_resistance_as_non_authoritative():
    lowered = GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
    assert "never authoritative market levels" in lowered


def test_system_instruction_labels_trend_structure_qualitative_not_forecast():
    lowered = GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
    assert "trend_structure is a qualitative visual description only, never a forecast" in lowered


def test_system_instruction_has_no_secret_or_user_identifier():
    for forbidden in ("api_key", "GEMINI_API_KEY", "user_id", "session"):
        assert forbidden.lower() not in GEMINI_CHART_SYSTEM_INSTRUCTION.lower()
