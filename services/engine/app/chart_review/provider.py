"""Provider-neutral Chart Vision provider interface.

No concrete provider (Gemini or otherwise) is implemented here — a concrete
multimodal adapter is a separately reviewed A2B slice. This module receives
no database access, no research objects, and no HTTP request objects.
Separate from A1's `ExplanationProvider` by design (A2 has a distinct
provider-neutral contract, not a numeric-grounding one).

`generate()` takes the byte-free `ChartVisionProviderRequest` AND a
separate `ChartImagePayload` carrying the actual raw image bytes — the
payload is deliberately never merged into the pydantic request object, so
the request stays safe to log/serialize while a concrete A2B adapter still
has the real bytes it needs to send to a vision API.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from app.ai_failures import AiProviderFailureReason

if TYPE_CHECKING:
    from .image import ChartImagePayload
    from .models import ChartVisionProviderResponse
    from .prompt import ChartVisionProviderRequest


class ChartVisionProviderError(Exception):
    """Raised by a concrete provider adapter when chart-reading generation
    fails.

    `retryable` distinguishes a transient failure (worth a bounded retry)
    from a definitive one (reported as `PROVIDER_ERROR` immediately).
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
class ChartVisionProvider(Protocol):
    async def generate(
        self, request: ChartVisionProviderRequest, payload: ChartImagePayload
    ) -> ChartVisionProviderResponse: ...
