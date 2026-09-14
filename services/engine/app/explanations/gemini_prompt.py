"""Deterministic Gemini input serialization and static system instruction.

The Gemini call is: structured facts in, structured explanation out —
nothing else. Only the already-approved `ExplanationProviderRequest` fields
ever reach the model; no research metric or product/user data outside that
request is ever added here.
"""

from __future__ import annotations

import json

from .prompt import ExplanationProviderRequest

GEMINI_PROMPT_VERSION = "gemini-explanation-prompt-v0.1"

#: Reinforces, but does not replace, A1A's mechanical validation
#: (grounding/claims checks still run on every response regardless of what
#: this instruction says).
GEMINI_SYSTEM_INSTRUCTION = """\
You are VSignal's decision-support explanation layer.

Use only the supplied authoritative facts.

Do not predict future price.
Do not claim profitability.
Do not output confidence/win probability.
Do not invent or modify market/risk numbers.
Do not use outside knowledge or current-market information.
Every supporting/contradicting evidence item must cite fact_refs from the \
supplied allowlist.
Always address contradicting evidence.
If risk.status is not AVAILABLE, do not invent risk levels.
Return only the requested structured JSON.\
"""


def build_gemini_input(request: ExplanationProviderRequest) -> str:
    """Canonical JSON serialization of the approved request fields only —
    sorted keys, stable separators, UTF-8. No internal Python object repr."""
    payload = request.model_dump(mode="json")
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
