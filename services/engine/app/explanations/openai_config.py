"""Frozen OpenAI explanation-provider configuration and secret handling.

Deliberately parallel to, and independent of, ``gemini_config.py``: the
Gemini adapter stays byte-for-byte unchanged and remains the default
provider, so the two configurations never share mutable state and a
change here cannot perturb Gemini's accepted behaviour.

Model choice is per surface, not global. This surface runs **Luna**
(cheapest vision-capable GPT-6 tier) because the explanation request is
text-only, the output schema is small and fully enumerated, and every
numeric claim is re-validated mechanically afterwards by A1A's grounding
and claims validators — model strength is not what makes the output safe.
Chart Review runs a different, stronger model for the genuinely harder
screenshot-extraction task; see
``app/chart_review/openai_config.py``.
"""

from __future__ import annotations

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

OPENAI_PROVIDER_VERSION = "openai-responses-v0.2"

#: Appended to — never a replacement for — the shared system instruction.
#: Phase 3 Gate C observed every live OpenAI explanation repeating the
#: fact ids inline in prose ("... and low of 99. [market.symbol, ...]")
#: although only the `fact_refs` field asks for them, and once using the
#: same brackets for free commentary. That is user-visible text on
#: `/signal-ai`. Gemini is the production provider and its accepted
#: instruction and `GEMINI_PROMPT_VERSION` are deliberately left
#: untouched, so this correction lives on the OpenAI surface alone until
#: a Gemini baseline establishes whether the behaviour is shared.
#: Presentation only: `fact_refs` stays required, and grounding, claims
#: validation and the strict schema are unaffected by this text.
OPENAI_CITATION_INSTRUCTION = """\
Citation placement (presentation):
Cite facts only in the fact_refs field of an evidence item.
Never write a fact identifier, or a bracketed list of fact identifiers, \
into any prose string - not in market_context, why_technical_bias_exists, \
an evidence statement, risk_invalidation, what_would_change_interpretation, \
or a limitation.
Never put commentary of any kind inside square brackets in prose.\
"""

#: Names both halves of what the OpenAI surface actually sends, so an
#: evaluation can tell which instruction produced an output. It moves
#: whenever either half moves; `GEMINI_PROMPT_VERSION` keeps its own
#: meaning for the shared text.
#: v0.2: the shared half moved to `gemini-explanation-prompt-v0.2`, which
#: added the English requirement and the textual-fidelity rules for cited
#: numbers and timestamps. The citation block below is unchanged, but what
#: this surface sends is no longer what v0.1 sent.
OPENAI_INSTRUCTION_VERSION = "openai-explanation-instruction-v0.2"
OPENAI_MODEL = "gpt-6-luna"

#: One entry: the provider-side fallback cascade is **off** for the
#: initial OpenAI rollout. Gemini's two-model cascade stays as it is;
#: this surface deliberately makes exactly one model attempt so the first
#: production evidence about OpenAI reliability is not blurred by a
#: second, different model silently rescuing the first. The adapter still
#: supports a two-entry sequence, so enabling a fallback later is a
#: one-line configuration change and not a code change.
OPENAI_MODEL_SEQUENCE = (OPENAI_MODEL,)

#: Unchanged from the accepted Gemini value. The outer
#: `ExplanationService` deadline (`TIMEOUT_SECONDS = 32.0`) is not
#: touched, and no timeout anywhere is raised to accommodate OpenAI.
OPENAI_ATTEMPT_TIMEOUT_SECONDS = 15.0
OPENAI_FALLBACK_BACKOFF_SECONDS = 1.0

#: `none` eliminates reasoning-token spend, which is what makes the
#: output budget below safe: on the Responses API `max_output_tokens`
#: covers reasoning tokens as well as visible output, so a reasoning
#: model with a small budget can burn the entire allowance before
#: emitting any JSON. Luna supports `none` (Astra rejects it with HTTP
#: 400, Sol supports neither `none` nor `minimal`) — which is part of why
#: this surface is on Luna. The adapter still treats a truncated
#: response as an explicit, classified failure rather than trusting this
#: setting; see `_INCOMPLETE_*` handling in `openai_provider.py`.
OPENAI_REASONING_EFFORT = "none"

#: Identical to the Gemini budget for the identical output schema: this
#: is a provider swap, not a capability change.
OPENAI_MAX_OUTPUT_TOKENS = 4096

#: Stateless: the request and the generated explanation are not stored as
#: a retrievable response object, so nothing here is listable or
#: fetchable by id later. This is **not** a guarantee of zero retention —
#: the provider may still retain request data for its own abuse
#: monitoring unless the organization is under Zero Data Retention.
OPENAI_STORE_RESPONSE = False

#: Zero SDK-level retries — exactly one HTTP attempt per model attempt.
#: The adapter's own bounded model sequence is the only fallback owner.
#: Unlike `google-genai==2.23.0`, `openai==3.46.0` honours
#: `max_retries=0` directly at client construction with no in-place
#: coercion to work around; `test_openai_sdk_compat.py` pins that.
OPENAI_SDK_RETRY_ATTEMPTS = 0

#: Name sent with the strict `json_schema` response format. Stable, so a
#: given schema is recognised across requests (OpenAI processes a new
#: schema once, on first use).
OPENAI_RESPONSE_SCHEMA_NAME = "vsignal_explanation"


class OpenAiSettings(BaseSettings):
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
