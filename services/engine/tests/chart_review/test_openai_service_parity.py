"""End-to-end parity and real-SDK compatibility for the OpenAI
chart-vision adapter.

A genuine `openai.AsyncOpenAI` client wired to an `httpx2.MockTransport`
drives `ChartReviewService`, so the request passes through the actual
pinned SDK's own multimodal serialization and the response through its
own parsing, while A2A's deterministic reconciliation decides the
outcome. Nothing reaches the network: `MockTransport` answers every
request in-process and the API key is a literal placeholder.

`openai==3.46.0` builds on `httpx2`, not on the engine's own `httpx`.

The point of this file is that the adapter is only a transport: the
authoritative market snapshot, the reconciliation classification and the
no-partial-reading rule must all behave exactly as they do with Gemini.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
from collections.abc import Callable

import httpx2
import pytest
from openai import AsyncOpenAI

from app.ai_failures import AiProviderFailureReason
from app.chart_review.models import ChartReviewStatus, ReconciliationClassification
from app.chart_review.openai_config import (
    OPENAI_CHART_MODEL,
    OPENAI_CHART_SDK_RETRY_ATTEMPTS,
)
from app.chart_review.openai_vision import OpenAiChartVisionProvider
from app.chart_review.service import ChartReviewService

from .conftest import make_context, make_image_payload, readable_reading_payload

SCREENSHOT = b"\x89PNG-parity-screenshot-bytes"

_USAGE = {
    "input_tokens": 1200,
    "output_tokens": 80,
    "total_tokens": 1280,
    "input_tokens_details": {"cached_tokens": 0},
    "output_tokens_details": {"reasoning_tokens": 0},
}


def run(coro):
    return asyncio.run(coro)


def _body(text: str, *, status: str = "completed", content_type: str = "output_text") -> dict:
    part: dict = {"type": content_type}
    if content_type == "output_text":
        part["text"] = text
        part["annotations"] = []
    else:
        part["refusal"] = text
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "status": status,
        "model": OPENAI_CHART_MODEL,
        "output": [
            {
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [part],
            }
        ],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "usage": _USAGE,
    }


def _review(handler: Callable[[httpx2.Request], httpx2.Response]):
    """Run one `ChartReviewService.review()` and return
    `(result, requests)`."""
    requests: list[httpx2.Request] = []

    def recording(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return handler(request)

    payload = make_image_payload(SCREENSHOT)

    async def scenario():
        client = AsyncOpenAI(
            api_key="sk-placeholder-not-a-real-key",
            max_retries=OPENAI_CHART_SDK_RETRY_ATTEMPTS,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(recording)),
        )
        provider = OpenAiChartVisionProvider(client)
        try:
            return await ChartReviewService(provider).review(
                make_context(),
                payload,
                user_selected_symbol="BTCUSDT",
                user_selected_timeframe="H1",
            )
        finally:
            await provider.aclose()

    return run(scenario()), requests


def _ok_handler(reading: dict | None = None):
    payload = reading if reading is not None else readable_reading_payload()
    return lambda _: httpx2.Response(200, json=_body(json.dumps(payload)))


# --- deterministic authority is untouched -----------------------------


def test_a_readable_reading_reconciles_as_match():
    result, _ = _review(_ok_handler())
    assert result.status is ChartReviewStatus.AVAILABLE
    assert result.classification is ReconciliationClassification.MATCH


def test_the_authoritative_snapshot_comes_from_the_engine_not_the_model():
    """The model claims a wildly different symbol and price; the
    authoritative snapshot must be unaffected."""
    result, _ = _review(
        _ok_handler(
            readable_reading_payload(
                visible_symbol={"value": "ETHUSDT"},
                visible_current_price={"value": "999999"},
            )
        )
    )
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"
    assert result.classification is not ReconciliationClassification.MATCH


def test_the_authoritative_snapshot_survives_a_provider_failure():
    """Deterministic output must remain available when the AI fails."""
    result, _ = _review(lambda _: httpx2.Response(500, json={"error": "boom"}))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.ai_chart_reading is None
    assert result.authoritative_market_snapshot.symbol == "BTCUSDT"


def test_image_provenance_stays_non_authoritative_through_the_real_sdk():
    """The strict schema pins `source`/`authoritative`; this proves the
    pinned values survive the whole round trip into the parsed reading."""
    result, _ = _review(_ok_handler())
    assert result.ai_chart_reading is not None
    assert result.ai_chart_reading.provider == "OPENAI"
    assert result.ai_chart_reading.model == OPENAI_CHART_MODEL
    observation = result.ai_chart_reading.reading.visible_symbol
    assert observation is not None
    assert observation.authoritative is False
    assert observation.source == "IMAGE_EXTRACTION"


# --- real-SDK request serialization -----------------------------------


def test_the_serialized_request_carries_the_screenshot_inline():
    _, requests = _review(_ok_handler())
    body = json.loads(requests[0].content)
    parts = body["input"][0]["content"]
    assert [part["type"] for part in parts] == ["input_text", "input_image"]
    encoded = parts[1]["image_url"].split(",", 1)[1]
    assert hashlib.sha256(base64.b64decode(encoded)).digest() == hashlib.sha256(SCREENSHOT).digest()


def test_the_serialized_request_is_stateless_toolless_and_strict():
    _, requests = _review(_ok_handler())
    body = json.loads(requests[0].content)
    assert body["store"] is False
    assert body["stream"] is False
    assert "tools" not in body
    assert body["text"]["format"]["strict"] is True
    schema = body["text"]["format"]["schema"]
    assert schema["required"] == list(schema["properties"])


def test_the_serialized_request_pins_image_detail():
    _, requests = _review(_ok_handler())
    body = json.loads(requests[0].content)
    assert body["input"][0]["content"][1]["detail"] == "high"


# --- retry ownership on this surface ----------------------------------


def test_exactly_one_http_attempt_on_a_retryable_status():
    _, requests = _review(lambda _: httpx2.Response(500, json={"error": "boom"}))
    assert len(requests) == 1


def test_exactly_one_http_attempt_on_a_rate_limit():
    result, requests = _review(lambda _: httpx2.Response(429, json={"error": "slow"}))
    assert len(requests) == 1
    assert result.status is ChartReviewStatus.PROVIDER_ERROR


# --- failure statuses -------------------------------------------------


@pytest.mark.parametrize(
    ("status_code", "reason"),
    [
        (401, AiProviderFailureReason.AUTH_CONFIG),
        (413, AiProviderFailureReason.PROVIDER_ERROR),
        (429, AiProviderFailureReason.RATE_LIMITED),
        (503, AiProviderFailureReason.TRANSIENT),
    ],
)
def test_provider_errors_surface_as_classified_failures(status_code, reason):
    result, _ = _review(lambda _: httpx2.Response(status_code, json={"error": "x"}))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.failure_code is reason
    assert result.ai_chart_reading is None


def test_a_refusal_never_yields_a_reading_or_leaks_its_text():
    secret = "sentinel-refusal-text"
    result, _ = _review(lambda _: httpx2.Response(200, json=_body(secret, content_type="refusal")))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.ai_chart_reading is None
    assert secret not in repr(result)


def test_a_truncated_response_never_yields_a_partial_reading():
    body = _body('{"readable": tr', status="incomplete")
    body["incomplete_details"] = {"reason": "max_output_tokens"}
    result, _ = _review(lambda _: httpx2.Response(200, json=body))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.ai_chart_reading is None


def test_a_schema_violating_reading_is_invalid_not_available():
    result, _ = _review(
        lambda _: httpx2.Response(
            200, json=_body(json.dumps({"readable": True, "smuggled": "field"}))
        )
    )
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.ai_chart_reading is None


def test_a_smuggled_authoritative_flag_is_rejected():
    """`ImageObservation` makes `authoritative=True` mechanically
    impossible. The strict schema pins it too, but the model is not the
    thing that enforces it — the parser is."""
    reading = readable_reading_payload(
        visible_symbol={"value": "BTCUSDT", "authoritative": True}
    )
    result, _ = _review(lambda _: httpx2.Response(200, json=_body(json.dumps(reading))))
    assert result.status is ChartReviewStatus.INVALID_RESPONSE
    assert result.ai_chart_reading is None


def test_screenshot_bytes_never_leak_into_a_failure_result():
    result, _ = _review(lambda _: httpx2.Response(400, json={"error": "bad"}))
    assert SCREENSHOT not in repr(result).encode()
    assert base64.b64encode(SCREENSHOT).decode() not in repr(result)


# --- `response.status` is genuinely untrusted --------------------------


def test_an_unrecognized_status_from_the_real_sdk_never_reaches_the_result():
    secret = "sentinel-status-must-not-leak"
    result, _ = _review(lambda _: httpx2.Response(200, json=_body("{}", status=secret)))
    assert result.status is ChartReviewStatus.PROVIDER_ERROR
    assert result.ai_chart_reading is None
    assert secret not in repr(result)
