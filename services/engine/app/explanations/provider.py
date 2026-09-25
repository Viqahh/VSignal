"""Provider-neutral explanation provider interface.

No concrete provider (Gemini, OpenAI, or otherwise) is implemented here — a
concrete adapter is a separately reviewed A1B slice. This module receives no
database access, no research objects, and no HTTP request objects; it only
ever sees an ``ExplanationProviderRequest``.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from app.ai_failures import AiProviderFailureReason

from .models import ProviderResponse
from .prompt import ExplanationProviderRequest


class ProviderError(Exception):
    """Raised by a concrete provider adapter when generation fails.

    ``retryable`` distinguishes a transient failure (worth a bounded retry)
    from a definitive one (reported as ``PROVIDER_ERROR`` immediately).
    """

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        reason: AiProviderFailureReason = AiProviderFailureReason.PROVIDER_ERROR,
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.reason = reason


@runtime_checkable
class ExplanationProvider(Protocol):
    async def generate(self, request: ExplanationProviderRequest) -> ProviderResponse: ...
