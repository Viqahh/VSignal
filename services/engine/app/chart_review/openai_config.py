"""Frozen OpenAI chart-vision provider configuration and secret handling.

Deliberately parallel to, and independent of, ``gemini_config.py``, and —
matching A2A's self-contained pattern and the accepted structural
boundary — it imports nothing from ``app.explanations`` even though it
resolves the *same* ``OPENAI_API_KEY`` environment variable name. That is
reuse of the secret's name, not a second key and not shared code.

Model choice is per surface. This surface runs **Terra**, a stronger tier
than the explanation surface's Luna: reading a chart screenshot is the
harder task (small axis labels, indicator legends, a price marker that
must not be confused with an arbitrary OHLC value), a misread here feeds
A2A's reconciliation rather than a prose paragraph, and image tokens
dominate the cost of this call anyway, so the per-token price difference
between tiers moves the total far less than it does on the text-only
explanation surface.
"""

from __future__ import annotations

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

OPENAI_CHART_PROVIDER_VERSION = "openai-chart-responses-v0.1"
OPENAI_CHART_MODEL = "gpt-6.1-terra"

#: One entry: the provider-side fallback cascade is **off** for the
#: initial OpenAI rollout, so exactly one model attempt is made and the
#: first production evidence about OpenAI reliability is not blurred by a
#: second, different model silently rescuing the first. The adapter still
#: supports a two-entry sequence, so enabling a fallback later is a
#: configuration change, not a code change.
OPENAI_CHART_MODEL_SEQUENCE = (OPENAI_CHART_MODEL,)

#: Unchanged from the accepted Gemini chart value. The outer
#: `ChartReviewService` deadline (`TIMEOUT_SECONDS = 42.0`) is not
#: touched, and no timeout anywhere is raised to accommodate OpenAI.
OPENAI_CHART_ATTEMPT_TIMEOUT_SECONDS = 20.0
OPENAI_CHART_FALLBACK_BACKOFF_SECONDS = 1.0

#: `none` eliminates reasoning-token spend, which is what makes the
#: output budget below safe: on the Responses API `max_output_tokens`
#: covers reasoning tokens as well as visible output. Terra supports
#: `none` (Astra rejects it with HTTP 400, Sol supports neither `none`
#: nor `minimal`) — which is part of why this surface is on Terra. The
#: adapter still treats a truncated response as an explicit, classified
#: failure rather than trusting this setting.
OPENAI_CHART_REASONING_EFFORT = "none"

#: Identical to the Gemini chart budget for the identical output schema.
OPENAI_CHART_MAX_OUTPUT_TOKENS = 4096

#: Stateless: the request and the generated reading are not stored as a
#: retrievable response object, so nothing here is listable or fetchable
#: by id later. This is **not** a guarantee of zero retention — the
#: provider may still retain request data for its own abuse monitoring
#: unless the organization is under Zero Data Retention. Treat the
#: screenshot as having left the system.
OPENAI_CHART_STORE_RESPONSE = False

#: `high` is the documented standard-fidelity setting and the closest
#: equivalent to Gemini's `media_resolution: "high"`, so the screenshot
#: is read at comparable fidelity across providers.
#:
#: Two separate limits apply, and they behave differently:
#:
#: * `high` caps the image at the model's `high` patch budget, and the
#:   provider **resizes the image down proportionally** to fit it. A
#:   large screenshot is therefore read at reduced resolution rather than
#:   at its native one — fine detail (small axis labels, a thin price
#:   marker) can be lost silently, with no error.
#: * Above the absolute per-image patch cap the image is **rejected
#:   outright**, not resized.
#:
#: So the existing 8 MiB `MAX_CHART_IMAGE_BYTES` ceiling in `image.py` is
#: a byte bound, not a dimension bound: it prevents neither silent
#: downscaling nor outright rejection. Bounding dimensions remains open
#: work (recorded as P1-1, deliberately out of scope here).
OPENAI_CHART_IMAGE_DETAIL = "high"

#: Zero SDK-level retries — exactly one HTTP attempt per model attempt.
OPENAI_CHART_SDK_RETRY_ATTEMPTS = 0

#: Name sent with the strict `json_schema` response format.
OPENAI_CHART_RESPONSE_SCHEMA_NAME = "vsignal_chart_reading"


class OpenAiChartSettings(BaseSettings):
    """Resolves ``OPENAI_API_KEY`` explicitly — never relied on ambiguous
    environment precedence inside the adapter itself. ``SecretStr`` keeps
    the key out of ``repr()``/logs by construction; callers must use
    ``get_secret_value()`` explicitly to read it."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    openai_api_key: SecretStr | None = None
