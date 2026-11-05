"""End-to-end parity: `ExplanationService` driven by the real OpenAI
adapter over an offline transport must reach the same statuses, and run
the same grounding/claims validators, as it does with Gemini.

This is the test that matters most for the migration: the adapter is
only a transport, so every A1A safeguard — fact-reference validation,
numeric grounding, the claims check, the public projection — must still
decide the outcome. A provider swap that quietly bypassed one of them
would pass every adapter-level test and still be unsafe.

Fully offline: `httpx2.MockTransport`, placeholder key, no network.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Callable

import httpx2
import pytest
from openai import AsyncOpenAI

from app.ai_failures import AiProviderFailureReason
from app.api.ai_models import map_internal_explanation_allowlist
from app.explanations.facts import build_fact_catalog
from app.explanations.models import ExplanationStatus
from app.explanations.openai_config import OPENAI_MODEL, OPENAI_SDK_RETRY_ATTEMPTS
from app.explanations.openai_provider import OpenAiExplanationProvider
from app.explanations.service import ExplanationService

from .conftest import make_context, valid_output_payload

_USAGE = {
    "input_tokens": 10,
    "output_tokens": 5,
    "total_tokens": 15,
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
        "model": OPENAI_MODEL,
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


def _explain(handler: Callable[[httpx2.Request], httpx2.Response]):
    context = make_context()

    async def scenario():
        client = AsyncOpenAI(
            api_key="sk-placeholder-not-a-real-key",
            max_retries=OPENAI_SDK_RETRY_ATTEMPTS,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
        )
        provider = OpenAiExplanationProvider(client)
        try:
            return await ExplanationService(provider).explain(context)
        finally:
            await provider.aclose()

    return run(scenario()), context


def _grounded_payload():
    context = make_context()
    return valid_output_payload(tuple(f.fact_id for f in build_fact_catalog(context)))


# --- the happy path still goes through every validator ----------------


def _grounded_handler():
    body = _body(json.dumps(_grounded_payload()))
    return lambda _: httpx2.Response(200, json=body)


def test_a_grounded_response_is_available():
    result, _ = _explain(_grounded_handler())
    assert result.status is ExplanationStatus.AVAILABLE
    assert result.sections is not None


def test_provenance_records_the_openai_provider_and_model():
    result, _ = _explain(_grounded_handler())
    assert result.provider == "OPENAI"
    assert result.model == OPENAI_MODEL


# --- the validators still decide the outcome --------------------------


def test_an_ungrounded_number_is_still_rejected():
    """The safeguard that stops an LLM inventing a price: it must fire
    identically regardless of which vendor produced the text."""
    payload = _grounded_payload()
    payload["market_context"] = "Price is exactly 123456.789 right now."
    result, _ = _explain(lambda _: httpx2.Response(200, json=_body(json.dumps(payload))))
    assert result.status is ExplanationStatus.GROUNDING_FAILURE
    assert result.sections is None


def test_an_unknown_fact_reference_is_still_rejected():
    payload = _grounded_payload()
    payload["supporting_evidence"] = [
        {"statement": "Supported by nothing real.", "fact_refs": ["FACT_DOES_NOT_EXIST"]}
    ]
    result, _ = _explain(lambda _: httpx2.Response(200, json=_body(json.dumps(payload))))
    assert result.status is ExplanationStatus.GROUNDING_FAILURE


def test_a_schema_violating_response_is_invalid_not_available():
    result, _ = _explain(
        lambda _: httpx2.Response(200, json=_body(json.dumps({"unexpected": "shape"})))
    )
    assert result.status is ExplanationStatus.INVALID_RESPONSE
    assert result.sections is None


def test_a_prohibited_claim_is_still_rejected():
    payload = _grounded_payload()
    payload["market_context"] = "This setup offers guaranteed profit."
    result, _ = _explain(lambda _: httpx2.Response(200, json=_body(json.dumps(payload))))
    assert result.status is ExplanationStatus.INVALID_RESPONSE
    assert result.sections is None


def test_negative_safety_wording_is_still_allowed():
    """The claims check is narrow by design: a denial that merely
    contains a prohibited phrase must not be rejected. A provider swap
    must not coarsen it."""
    payload = _grounded_payload()
    payload["market_context"] = "This is not guaranteed profit."
    result, _ = _explain(lambda _: httpx2.Response(200, json=_body(json.dumps(payload))))
    assert result.status is ExplanationStatus.AVAILABLE


# --- failure statuses -------------------------------------------------


@pytest.mark.parametrize(
    ("status_code", "reason"),
    [
        (401, AiProviderFailureReason.AUTH_CONFIG),
        (429, AiProviderFailureReason.RATE_LIMITED),
        (500, AiProviderFailureReason.TRANSIENT),
    ],
)
def test_provider_errors_surface_as_classified_failures(status_code, reason):
    result, _ = _explain(lambda _: httpx2.Response(status_code, json={"error": "x"}))
    assert result.status is ExplanationStatus.PROVIDER_ERROR
    assert result.failure_code is reason
    assert result.sections is None


def test_a_refusal_surfaces_as_a_provider_error_without_its_text():
    secret = "sentinel-refusal-text"
    result, _ = _explain(
        lambda _: httpx2.Response(200, json=_body(secret, content_type="refusal"))
    )
    assert result.status is ExplanationStatus.PROVIDER_ERROR
    assert secret not in repr(result)


def test_a_truncated_response_never_yields_a_partial_explanation():
    body = _body('{"market_context": "trunc', status="incomplete")
    body["incomplete_details"] = {"reason": "max_output_tokens"}
    result, _ = _explain(lambda _: httpx2.Response(200, json=body))
    assert result.status is ExplanationStatus.PROVIDER_ERROR
    assert result.sections is None


def test_the_public_projection_never_exposes_a_failure_detail():
    """A3B3's allowlist projection has no `failure_detail` field; a new
    provider must not become a way to leak one. The internal result does
    carry a sanitized detail, so this also proves the projection — not
    the adapter alone — is what keeps it out of the response."""
    result, _ = _explain(lambda _: httpx2.Response(500, json={"error": "raw provider text"}))
    assert result.failure_detail is not None
    public = map_internal_explanation_allowlist(result)
    assert "failure_detail" not in type(public).model_fields
    assert "raw provider text" not in repr(public)
    assert public.sections is None
    assert public.provider is None
