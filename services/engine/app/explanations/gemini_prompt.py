"""Deterministic Gemini input serialization and static system instruction.

The Gemini call is: structured facts in, structured explanation out —
nothing else. Only the already-approved `ExplanationProviderRequest` fields
ever reach the model; no research metric or product/user data outside that
request is ever added here.
"""

from __future__ import annotations

import json

from .prompt import ExplanationProviderRequest

GEMINI_PROMPT_VERSION = "gemini-explanation-prompt-v0.2"

#: Reinforces, but does not replace, A1A's mechanical validation
#: (grounding/claims checks still run on every response regardless of what
#: this instruction says). A1A's numeric grounding contract requires every
#: prose number to equal an authoritative fact_catalog value byte-for-byte
#: (via Decimal equality) and checks a percent-suffixed number only against
#: a fact explicitly carrying unit="percent" — the current fact_catalog has
#: none, by design (see docs/A1B_GEMINI_PROVIDER.md), so any rescaling,
#: rounding, unit conversion, or percent conversion the model performs on a
#: supplied number is guaranteed to fail grounding. The instruction below
#: exists to stop that failure mode at the source, not to change what
#: grounding accepts.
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
Use exact fact identifiers from allowed_fact_ids; never invent a reference.
Preserve supplied direction, strategy, signal strength, and risk levels verbatim.
Do not discuss news unless news facts are supplied.
Do not claim historical performance.
Always address contradicting evidence.
If risk.status is not AVAILABLE, do not invent risk levels.

Numeric rendering rules (mechanical, not stylistic):
Any numeric value you write in prose must already exist, exactly as given, \
as an authoritative numeric value in fact_catalog.
Do not rescale, round, convert, normalize, or change the unit of any \
supplied number.
Never convert a fraction or ratio into a percentage.
Never append a "%" sign to a number unless the specific fact you are citing \
itself explicitly has unit="percent" in fact_catalog.
The current fact_catalog contains no fact with unit="percent" — therefore \
do not output any percent-suffixed numeric claim at all.
Keep identifiers that contain digits as identifiers, not as numbers: EMA20 \
stays "EMA20", RSI14 stays "RSI14", M15/H1/H4 stay "M15"/"H1"/"H4". Never \
rewrite them as "20-period", "14-period", "15-minute", "1-hour", or \
"4-hour" numeric prose.
signal_strength is a deterministic score, not a confidence, probability, or \
percentage — describe it only as a score.
If a natural, readable explanation would require transforming a supplied \
number in any way, omit the transformed number and describe that point \
qualitatively instead, citing the relevant fact_id.
Do not invent period lengths, percentages, ratios, prices, thresholds, or \
any other numeric interpretation from an identifier or fact name that is \
not itself a supplied numeric fact value.
Reproduce the exact textual representation the fact catalog gives: \
character for character, the same digits in the same order.
Never insert a thousands separator - a five-digit price is written 63250.75, \
never 63,250.75 and never 63 250.75.
Never use a comma as a decimal separator.
Never round, truncate, or drop or add a digit.
Never append a unit, a currency symbol, or any other suffix to a number.
Cite a timestamp fact in full, exactly as supplied, or describe it \
qualitatively instead - never write a part of it such as the date alone.

Language:
Write every prose string in natural, clear English. Keep it specific and \
readable: explain what the supplied facts mean and why they matter, rather \
than restating identifiers.
The JSON field names and the fact identifiers themselves stay exactly as \
given, in every case.

Return only the requested structured JSON.\
"""


def build_gemini_input(request: ExplanationProviderRequest) -> str:
    """Canonical JSON serialization of the approved request fields only —
    sorted keys, stable separators, UTF-8. No internal Python object repr."""
    payload = request.model_dump(mode="json")
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
