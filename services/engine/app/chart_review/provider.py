"""Provider-neutral Chart Vision provider interface.

No concrete provider (Gemini or otherwise) is implemented here — a concrete
multimodal adapter is a separately reviewed A2B slice. This module receives
no database access, no research objects, and no HTTP request objects; it
only ever sees a `ChartVisionProviderRequest`. Separate from A1's
`ExplanationProvider` by design (A2 has a distinct provider-neutral
contract, not a numeric-grounding one).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from .models import ChartVisionProviderResponse
    from .prompt import ChartVisionProviderRequest


class ChartVisionProviderError(Exception):
    """Raised by a concrete provider adapter when chart-reading generation
    fails.

    `retryable` distinguishes a transient failure (worth a bounded retry)
    from a definitive one (reported as `PROVIDER_ERROR` immediately).
    """

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


@runtime_checkable
class ChartVisionProvider(Protocol):
    async def generate(
        self, request: ChartVisionProviderRequest
    ) -> ChartVisionProviderResponse: ...
