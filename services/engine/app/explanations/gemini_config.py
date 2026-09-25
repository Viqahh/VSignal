"""Frozen Gemini provider configuration and secret handling.

Provider configuration lives here, not in the frozen legacy
``services/engine/app/config.py`` — A1B is a new, separately reviewed
product-track concern, not a change to the Phase 1 application settings.
"""

from __future__ import annotations

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

GEMINI_PROVIDER_VERSION = "gemini-interactions-v0.1"
GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_FALLBACK_MODEL = "gemini-3.5-flash-lite"
GEMINI_MODEL_SEQUENCE = (GEMINI_MODEL, GEMINI_FALLBACK_MODEL)
GEMINI_ATTEMPT_TIMEOUT_SECONDS = 15.0
GEMINI_FALLBACK_BACKOFF_SECONDS = 1.0
GEMINI_THINKING_LEVEL = "low"
GEMINI_STORE_INTERACTION = False
#: Intended SDK-level attempt count for the Interactions bridge: 0 extra
#: retries (exactly one HTTP attempt per model attempt). D164's adapter-level
#: two-model cascade is the only fallback owner; the SDK must never silently
#: multiply attempts.
#:
#: This value is NOT simply passed to `HttpRetryOptions(attempts=...)` at
#: `genai.Client` construction, because `google-genai==2.23.0` has a verified
#: defect: `_api_client.py`'s `retry_args()` helper (built for the legacy
#: tenacity-based `Models`/`Files` retry path) is called unconditionally
#: during `BaseApiClient.__init__` and mutates the *shared*
#: `HttpRetryOptions` object in place, coercing `attempts=0` -> `attempts=1`
#: before the lazily-constructed Interactions bridge (`client.aio.
#: interactions`, built on first access via `_translate_retry_config()`)
#: ever reads it. Passing `attempts=1` at construction does not help either:
#: it resolves to `RetryConfig.max_retries=1` (one retry), not 0.
#:
#: The only verified way to make the Interactions bridge's resolved
#: `RetryConfig.max_retries == 0` is to correct
#: `client._api_client._http_options.retry_options.attempts` back to this
#: value *after* `genai.Client(...)` construction (once the SDK's one-time
#: coercion has already run) and *before* `client.aio.interactions` is first
#: accessed. See `build_gemini_provider()` in `gemini.py`.
GEMINI_SDK_RETRY_ATTEMPTS = 0
#: Bounded output budget for the frozen explanation schema.
GEMINI_MAX_OUTPUT_TOKENS = 4096


class GeminiSettings(BaseSettings):
    """Resolves ``GEMINI_API_KEY`` explicitly — never relied on ambiguous
    environment precedence inside the adapter itself. ``SecretStr`` keeps the
    key out of ``repr()``/logs by construction; callers must use
    ``get_secret_value()`` explicitly to read it."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: SecretStr | None = None
