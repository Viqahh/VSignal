"""A3B3 AI provider *factory* dependencies.

Resolving these dependencies never constructs a provider client and never
makes a network request — each dependency simply returns the accepted
concrete provider *builder* function itself
(`app.explanations.gemini.build_gemini_provider` /
`app.chart_review.gemini.build_gemini_chart_vision_provider`, or their
OpenAI counterparts), which is only ever invoked later, by
`ai_service.py`, after deterministic analysis has already succeeded and
the corresponding A1/A2 context has already been built successfully. This
is deliberate: an invalid symbol, an invalid timeframe, a market-data
failure, or A3A's own explanation-context compatibility guard must all
cause zero provider constructions and zero provider API requests.

Which builder is returned is decided by the `AI_PROVIDER` switch, whose
default is unchanged: with nothing configured both surfaces resolve to
the Gemini builders, exactly as before the switch existed. The two
surfaces are switched together by one variable on purpose — running Chart
Review and Explanation on different vendors simultaneously would make
production evidence about either uninterpretable — while the *model* each
surface uses stays per-surface configuration inside that vendor's own
config module.

A misconfigured `AI_PROVIDER` resolves to a builder that returns `None`,
which both AI services already model as `UNAVAILABLE`. A provider typo
therefore disables the AI surfaces and reports that honestly; it never
silently selects a provider the operator did not ask for, and it never
fails the deterministic analysis request.
"""

from __future__ import annotations

from collections.abc import Callable

from app.ai_provider_config import AiProvider, resolve_ai_provider
from app.chart_review.gemini import build_gemini_chart_vision_provider
from app.chart_review.provider import ChartVisionProvider
from app.explanations.gemini import build_gemini_provider
from app.explanations.provider import ExplanationProvider


#: The OpenAI adapters are imported lazily, inside the OPENAI branch
#: only. `import openai` costs roughly 170-250 ms of interpreter time —
#: about a quarter of this application's whole import time — and while
#: Gemini is the default that would be paid on every cold start for a
#: provider nobody selected. Keeping the import behind the switch is what
#: makes "default unchanged" true of startup cost as well as of
#: behaviour. The cost is paid once per process when OpenAI *is*
#: selected, before any request reaches a provider.
def _no_explanation_provider() -> ExplanationProvider | None:
    """The fail-closed builder for an unusable `AI_PROVIDER`."""
    return None


def _no_chart_vision_provider() -> ChartVisionProvider | None:
    """The fail-closed builder for an unusable `AI_PROVIDER`."""
    return None


def get_explanation_provider_factory() -> Callable[[], ExplanationProvider | None]:
    """Every A3B3 explanation test overrides this dependency — see
    `test_ai_boundaries.py`'s structural guard proving it is never left
    wired to a real builder for any request the focused suite makes."""
    provider = resolve_ai_provider()
    if provider is AiProvider.OPENAI:
        from app.explanations.openai_provider import build_openai_provider

        return build_openai_provider
    if provider is AiProvider.GEMINI:
        return build_gemini_provider
    return _no_explanation_provider


def get_chart_vision_provider_factory() -> Callable[[], ChartVisionProvider | None]:
    """Every A3B3 chart-review test overrides this dependency — see
    `test_ai_boundaries.py`'s structural guard proving it is never left
    wired to a real builder for any request the focused suite makes."""
    provider = resolve_ai_provider()
    if provider is AiProvider.OPENAI:
        from app.chart_review.openai_vision import build_openai_chart_vision_provider

        return build_openai_chart_vision_provider
    if provider is AiProvider.GEMINI:
        return build_gemini_chart_vision_provider
    return _no_chart_vision_provider
