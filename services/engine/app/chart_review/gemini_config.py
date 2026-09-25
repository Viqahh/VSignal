"""Frozen Gemini chart-vision provider configuration and secret handling.

Provider configuration lives here, not in the frozen legacy
``services/engine/app/config.py`` — A2B is a new, separately reviewed
product-track concern. This module is deliberately independent of A1B's
``app.explanations.gemini_config`` (no import from ``app.explanations``,
matching A2A's own self-contained pattern, e.g. ``claims.py``) even though
it resolves the *same* ``GEMINI_API_KEY`` environment variable name — reuse
of the secret name, not a second key, and not shared code with A1B.
"""

from __future__ import annotations

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

GEMINI_CHART_PROVIDER_VERSION = "gemini-chart-interactions-v0.1"
GEMINI_CHART_MODEL = "gemini-3.8-flash"
GEMINI_CHART_FALLBACK_MODEL = "gemini-3.5-flash-lite"
GEMINI_CHART_MODEL_SEQUENCE = (GEMINI_CHART_MODEL, GEMINI_CHART_FALLBACK_MODEL)
GEMINI_CHART_ATTEMPT_TIMEOUT_SECONDS = 20.0
GEMINI_CHART_FALLBACK_BACKOFF_SECONDS = 1.0
GEMINI_CHART_THINKING_LEVEL = "low"
GEMINI_CHART_MEDIA_RESOLUTION = "high"
GEMINI_CHART_STORE_INTERACTION = False
GEMINI_CHART_MAX_OUTPUT_TOKENS = 4096
#: Intended SDK-level attempt count for the Interactions bridge: 0 extra
#: retries. D164's adapter-level two-model cascade is the only fallback
#: owner; the SDK must never silently multiply attempts.
#:
#: Same verified `google-genai==2.23.0` defect as A1B's
#: `GEMINI_SDK_RETRY_ATTEMPTS` (see `docs/A1B_GEMINI_PROVIDER.md`/
#: `docs/DECISIONS.md` D72 for the full empirical trace, independently
#: re-verified here for the chart-vision client): `_api_client.py`'s
#: `retry_args()` helper (built for the legacy tenacity-based
#: `Models`/`Files` retry path) is called unconditionally during
#: `BaseApiClient.__init__` and mutates the *shared* `HttpRetryOptions`
#: object in place, coercing `attempts=0` -> `attempts=1` before the
#: lazily-constructed Interactions bridge (`client.aio.interactions`,
#: built on first access) ever reads it. The only verified way to make the
#: Interactions bridge's resolved `RetryConfig.max_retries == 0` is to
#: correct `client._api_client._http_options.retry_options.attempts` back
#: to this value *after* `genai.Client(...)` construction and *before*
#: `client.aio.interactions` is first accessed. See
#: `build_gemini_chart_vision_provider()` in `gemini.py`.
GEMINI_CHART_SDK_RETRY_ATTEMPTS = 0


class GeminiChartSettings(BaseSettings):
    """Resolves ``GEMINI_API_KEY`` explicitly — never relied on ambiguous
    environment precedence inside the adapter itself. ``SecretStr`` keeps
    the key out of ``repr()``/logs by construction; callers must use
    ``get_secret_value()`` explicitly to read it."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: SecretStr | None = None
