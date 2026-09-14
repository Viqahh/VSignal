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
GEMINI_THINKING_LEVEL = "low"
GEMINI_STORE_INTERACTION = False
#: 1 attempt = no SDK-level retry (per `HttpRetryOptions` semantics: "if 0 or
#: 1, it means no retries"). A1A (`MAX_ATTEMPTS`/`TIMEOUT_SECONDS`) is the
#: single retry owner — the SDK must never silently multiply attempts.
GEMINI_SDK_RETRY_ATTEMPTS = 1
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
