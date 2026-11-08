"""Which AI provider the AI surfaces resolve to.

Provider-neutral and top-level, like ``app/ai_failures.py``: both
``app.explanations`` and ``app.chart_review`` are selected by the same
switch, and the accepted structural boundary forbids
``app/chart_review/*`` from importing ``app.explanations``.

The switch is a single environment variable, ``AI_PROVIDER``, and its
default is **unchanged**: with nothing configured, both AI surfaces
resolve to the accepted Gemini adapters exactly as before this module
existed. OpenAI is opt-in.

The value is read once per dependency resolution and never cached across
requests, so flipping it does not require a different build — only a
restart-free configuration change in whatever environment is being
validated.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic_settings import BaseSettings, SettingsConfigDict


class AiProvider(StrEnum):
    """The AI providers with a reviewed, tested adapter.

    An unknown value is *not* a member, which is what lets
    ``resolve_ai_provider()`` treat a misconfiguration as "AI off" rather
    than as a half-configured provider.
    """

    GEMINI = "GEMINI"
    OPENAI = "OPENAI"


#: The accepted default. Named explicitly so a test can assert the
#: default is Gemini without hard-coding the string in two places.
DEFAULT_AI_PROVIDER = AiProvider.GEMINI


class AiProviderSettings(BaseSettings):
    """Resolves ``AI_PROVIDER`` explicitly — never relied on ambiguous
    environment precedence inside a dependency.

    The field is typed as ``str`` rather than ``AiProvider`` on purpose:
    an unparseable value must be *detectable and handled*, not raise
    during settings construction deep inside a FastAPI dependency, where
    it would turn a provider typo into a failed analysis request. See
    ``resolve_ai_provider()``.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ai_provider: str = DEFAULT_AI_PROVIDER.value


def resolve_ai_provider(settings: AiProviderSettings | None = None) -> AiProvider | None:
    """Return the configured provider, or ``None`` when the configuration
    is unusable.

    ``None`` means "no AI provider", which the AI surfaces already model
    as ``UNAVAILABLE`` — deterministic analysis is unaffected. This is
    the deliberate failure mode for a typo: a misconfigured
    ``AI_PROVIDER`` disables the AI surfaces and says so honestly in the
    response status, instead of either silently falling back to a
    provider the operator did not ask for or breaking the whole analysis
    request with a 500. Blank/whitespace is treated as unset, and
    matching is case-insensitive after stripping.
    """
    settings = settings or AiProviderSettings()
    raw = settings.ai_provider.strip()
    if not raw:
        return DEFAULT_AI_PROVIDER
    try:
        return AiProvider(raw.upper())
    except ValueError:
        return None
