# VSignal — Option A Product Track A1B Prompt
## Gemini 3.8 Flash Provider Adapter — Production-Grade Structured Explanation Integration

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Expected starting HEAD:
`6bb17ca6b6ef9abbbee3c1e13f5c04f82595492d`

External review accepts A1A after the D70 hardening pass.

Current product state:

```text
A0  = DONE / ACCEPTED
A1  = ACTIVE
A1A = DONE / ACCEPTED
A1B = ACTIVE
A2+ = LOCKED / FUTURE
```

Research state remains:

```text
R2B = DONE / ACCEPTED
      NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH

R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN

2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

This task implements **A1B only**: a concrete Gemini adapter behind the
already-accepted `ExplanationProvider` protocol.

Do NOT:
- add a public explanation API route;
- start A2;
- implement frontend;
- add authentication yet;
- add a DB migration;
- alter Phase 2–7 frozen engine logic;
- modify accepted research evidence;
- move historical research baseline SHAs;
- access 2025 model performance;
- access 2026.

---

# 1. Provider choice

Freeze the first concrete provider as:

```text
Provider: Google Gemini API
SDK: google-genai
API: Interactions API
Model: gemini-3.8-flash
```

Current reviewed production baseline:

```text
GEMINI_PROVIDER_VERSION = "gemini-interactions-v0.1"
GEMINI_MODEL = "gemini-3.8-flash"
GEMINI_THINKING_LEVEL = "low"
GEMINI_STORE_INTERACTION = false
```

`gemini-3.8-flash` is a stable/GA production model.

The adapter must use the **Interactions API**, not the legacy
`generateContent` path.

---

# 2. Dependency

Add the Google GenAI Python SDK to the engine.

For this reviewed slice, pin:

```text
google-genai==2.23.0
```

Do not add:

```text
google-generativeai
openai
anthropic
```

Do not add an agent framework.

Do not use LangChain/LlamaIndex.

The adapter should remain thin and domain-specific.

---

# 3. Package layout

Keep the accepted A1A core intact.

Add provider-specific files under:

```text
services/engine/app/explanations/
```

Recommended:

```text
gemini.py
gemini_config.py
gemini_prompt.py
```

Exact names may differ if cleaner.

Do not put Gemini SDK types into the provider-neutral domain models.

The following accepted core files should require no semantic weakening:

```text
context.py
facts.py
models.py
grounding.py
claims.py
service.py
provider.py
```

If an adapter incompatibility requires changing the accepted provider-neutral
contract, STOP and report the exact mismatch before broadening scope.

---

# 4. Configuration and secrets

Do not modify the frozen legacy:

```text
services/engine/app/config.py
```

Provider configuration belongs inside the new explanation package.

Use Pydantic settings / SecretStr or an equally safe mechanism.

Required secret:

```text
GEMINI_API_KEY
```

Rules:

```text
- never hardcode a key;
- never commit .env;
- never print or log the key;
- never include the key in repr/error/failure_detail;
- never include it in a provider request payload;
- no API key in tests;
```

Prefer explicit client construction with the resolved secret rather than
relying on ambiguous environment precedence.

If no API key is configured, the provider factory should return/produce an
unconfigured state compatible with the accepted A1A:

```text
ExplanationStatus.UNAVAILABLE
```

Do not crash application startup merely because Gemini is unavailable.

---

# 5. Stateless privacy contract

The Gemini Interactions API stores interactions by default.

VSignal explanations are single-turn, server-built analyses and do not need
Gemini-side conversation history.

Every production provider call MUST therefore set:

```text
store = false
```

Do not send:

```text
previous_interaction_id
background=true
```

Do not persist Gemini interaction state for A1B.

This is mandatory for the initial production privacy posture.

---

# 6. No external grounding/tools

The explanation provider may explain only VSignal's server-owned fact catalog.

Do NOT enable any Gemini tool:

```text
Google Search
URL Context
Code Execution
File Search
Maps
Function Calling
Computer Use
```

Do not use web grounding.

Do not ask Gemini to fetch current prices.

The authoritative market source remains VSignal's backend market data.

The Gemini call is:

```text
structured facts in
structured explanation out
```

nothing else.

---

# 7. Deterministic provider input

Implement a deterministic adapter serializer from:

```text
ExplanationProviderRequest
```

to the Gemini interaction.

The adapter may use:

```text
system_instruction
input
```

but the semantics must be fixed and versioned.

The input must include only the already-approved request fields:

```text
contract_version
prompt_version
schema_version
Technical Bias terminology
positioning constraints
fact_catalog
allowed_fact_ids
required_output_sections
```

Do not add research metrics or product/user data not present in
`ExplanationProviderRequest`.

Use canonical JSON serialization where appropriate:

```text
sorted keys
stable separators
UTF-8
```

No internal object repr.

---

# 8. System instruction

Add a provider-specific static system instruction that reinforces, but does
not replace, A1A's mechanical validation.

It must tell Gemini, in substance:

```text
You are VSignal's decision-support explanation layer.

Use only the supplied authoritative facts.

Do not predict future price.
Do not claim profitability.
Do not output confidence/win probability.
Do not invent or modify market/risk numbers.
Do not use outside knowledge or current-market information.
Every supporting/contradicting evidence item must cite fact_refs from the
supplied allowlist.
Always address contradicting evidence.
If risk.status is not AVAILABLE, do not invent risk levels.
Return only the requested structured JSON.
```

Do not put secrets or user identifiers in this instruction.

---

# 9. Structured output

Use Gemini's native structured-output support through Interactions API.

Set:

```text
response_format.type = "text"
response_format.mime_type = "application/json"
response_format.schema = ProviderExplanationOutput.model_json_schema()
```

Do not parse free-form Markdown as the primary production path.

No code fences should be needed.

The adapter should extract:

```text
interaction.output_text
```

then JSON-decode it into the raw dict expected by A1A's existing:

```text
ProviderResponse.output
```

The final schema validation still belongs to the accepted A1A
`ExplanationService`.

Do not bypass A1A validation merely because Gemini claims to obey the JSON
schema.

---

# 10. Generation configuration

Use:

```text
model = "gemini-3.8-flash"
thinking_level = "low"
store = false
```

Do not request thought summaries.

Do not expose internal thought content.

Use a bounded output budget suitable for the frozen explanation schema.

Recommended initial ceiling:

```text
max_output_tokens = 4096
```

If SDK/API inspection shows this is unsafe for valid structured output, document
the reason before changing it.

Do not use background generation.

---

# 11. SDK retries must not multiply A1A retries

A1A already owns the reviewed retry policy:

```text
MAX_ATTEMPTS = 2
TIMEOUT_SECONDS = 10.0
```

The Google SDK must not silently perform five internal attempts and then be
wrapped by two A1A attempts.

Inspect `google-genai==2.23.0` retry configuration and explicitly disable SDK
HTTP retries for this adapter, preferably with semantics equivalent to:

```text
HttpRetryOptions(attempts=1)
```

A1A remains the single retry owner.

Do not change A1A's frozen:

```text
MAX_ATTEMPTS
TIMEOUT_SECONDS
```

without a separate review.

---

# 12. Gemini error mapping

Inspect the actual SDK exception hierarchy from the pinned version.

Translate expected Gemini transport/API failures into A1A's existing:

```text
ProviderError(message, retryable=...)
```

Use status/code semantics, not fragile message substring matching.

Expected policy:

```text
retryable:
- request timeout / connection/transient transport failure
- HTTP 408
- HTTP 429
- HTTP 5xx

non-retryable:
- malformed request / 400
- auth / 401
- permission / 403
- model/resource not found / 404
- other deterministic 4xx
```

A1A's outer service will perform the reviewed retry.

Unexpected ordinary adapter exceptions are already caught by A1A's D70
safety boundary.

Do not catch `BaseException`.

---

# 13. Error-message sanitization

`ProviderError` may eventually feed `failure_detail`.

Therefore do not place raw Gemini response bodies, headers, request payloads,
API keys, full exception reprs, or provider-returned content into
`ProviderError.message`.

Use stable, sanitized messages such as:

```text
gemini rate limited (429)
gemini authentication failed (401)
gemini transient server error (503)
gemini connection error
gemini malformed structured response
```

Detailed provider diagnostics can be added later to protected server logs under
a separately reviewed observability contract.

---

# 14. Provider metadata

On a successful call return an A1A:

```text
ProviderResponse
```

with:

```text
provider = "GEMINI"
model = actual model identifier used
output = decoded JSON object
token_usage = total token usage when available
```

Do not let Gemini generate its own provider/model metadata.

Read usage from the SDK response object.

If usage is unavailable, keep:

```text
token_usage = None
```

Do not invent a value.

---

# 15. Interaction completion checks

Inspect the actual Interactions SDK response type.

A successful adapter result requires:

```text
interaction completed successfully
non-empty output_text
JSON object decoded successfully
```

If interaction status is incomplete/failed or output is missing, map it to a
sanitized non-success provider outcome.

Do not return partial/truncated text as an AVAILABLE provider response.

A1A's strict schema/grounding/claims checks remain mandatory afterward.

---

# 16. Client lifecycle

Do not create a brand-new HTTP client for every `generate()` call.

The provider should own/reuse one Gemini client/async client instance.

Provide explicit cleanup semantics suitable for later FastAPI lifespan
integration, e.g.:

```text
await provider.aclose()
```

or an equivalent clear lifecycle API.

A3 will wire lifecycle into application startup/shutdown.

No public API wiring in A1B.

---

# 17. Concurrency

The provider adapter must have no mutable per-request shared state.

Concurrent `generate()` calls must not overwrite:

```text
request payload
model metadata
token accounting
output
```

Add an offline concurrency test using a fake Gemini client/transport.

Do not add application-wide locks around generation unless the SDK contract
requires it and the reason is documented.

---

# 18. Offline tests

CI must never require a Gemini key or network.

Use dependency injection / a fake async Gemini client to test the adapter.

Cover at minimum:

```text
configuration with key
configuration without key -> disabled/unavailable factory path
secret not exposed by repr

correct model ID
store=false always
thinking_level=low
max_output_tokens exact
no tools
no background mode
no previous_interaction_id

structured response schema passed to Gemini
deterministic serialized request
no research fields

valid JSON -> ProviderResponse
provider/model metadata exact
token usage mapping

400 -> non-retryable ProviderError
401 -> non-retryable ProviderError
403 -> non-retryable ProviderError
404 -> non-retryable ProviderError
408 -> retryable ProviderError
429 -> retryable ProviderError
500/502/503/504 -> retryable ProviderError
transport timeout/connection -> retryable ProviderError

sanitized errors contain no API key/request body/raw output
SDK retries disabled
adapter does not independently retry

missing output
malformed JSON
incomplete/failed interaction

client reused across requests
client close/aclose behavior
concurrent generate isolation
```

Retain all accepted A1A tests.

---

# 19. Live smoke test — manual/gated only

Create a manual smoke path, for example:

```text
scripts/smoke_gemini_explanation.py
```

or an equivalent module.

It MUST be opt-in and never run in normal CI.

Requirements:

```text
- requires GEMINI_API_KEY;
- uses a synthetic/trusted AnalysisContext only;
- invokes ExplanationService through GeminiExplanationProvider;
- confirms final ExplanationStatus == AVAILABLE;
- confirms provider == GEMINI;
- confirms model == gemini-3.8-flash;
- prints no secret;
- prints no full request payload;
- reports latency/token usage/status only plus a short safe explanation preview.
```

Do not call live Binance for this smoke.

If no real API key is available during this task:

```text
do not fabricate one;
do not fail normal CI;
report LIVE_SMOKE = NOT_RUN_NO_KEY.
```

A1B may remain `REVIEW_PENDING` until external review decides whether the
manual smoke must be completed before final acceptance.

If a key is available, run exactly one controlled smoke request after all
offline tests pass.

---

# 20. Production cost/latency evidence

For a successful live smoke, record only operational metadata:

```text
model
status
latency_ms
token_usage
timestamp
```

Do not record API key.
Do not store raw market facts as a new research artifact.
Do not turn one smoke response into model-quality research.

This is a provider integration smoke test, not a predictive experiment.

---

# 21. Privacy

Because Interactions defaults to stored interactions, tests and code must prove
that every Gemini explanation call sets:

```text
store=False
```

This is non-negotiable for A1B.

Do not rely only on project-level AI Studio logging settings.

---

# 22. No public endpoint

A1B still MUST NOT add:

```text
POST /api/v1/explanations
```

or any explanation route.

The provider is used only through the internal:

```text
ExplanationService
```

A3 will build trusted server orchestration and decide the HTTP surface.

---

# 23. No user-auth scope creep

The final VSignal product is a public multi-user application, but A1B is not
the authentication phase.

Do not add:

```text
users
sessions
JWT
OAuth
login pages
tenant tables
```

in A1B.

Those must be designed as part of A3/A4/A5 production orchestration and
multi-user persistence work.

---

# 24. Research boundaries

Do not import or expose anything from:

```text
services/engine/research/
```

Do not include:

```text
R2B hit rates
Wilson bounds
ML probabilities
backtest outcomes
```

in Gemini inputs.

Keep:

```text
R2C = LOCKED / DO NOT RUN
Phase 12B = LOCKED / DO NOT RUN
2025 MODEL PERFORMANCE = UNCONSUMED
2026 EXTERNAL HOLDOUT = UNTOUCHED
```

---

# 25. A1A compatibility notes for later A3

Do not redesign these in A1B, but document them for A3 orchestration review:

1. A system risk scenario must only be constructed after the server obtains an
   authoritative reference entry.
2. If `risk-v0.1` rejects a directional candidate, A3 must expose the final
   risk outcome/reasons honestly and must not present a rejected stop geometry
   as an accepted trade plan.
3. Provider `failure_detail` is internal diagnostic information; A3's public
   API must not blindly expose raw internal failure details to clients.
4. Public/multi-user auth and authorization are mandatory before product
   launch, but are not part of A1B.

Do not modify frozen risk-v0.1.

---

# 26. Documentation

Create:

```text
docs/A1B_GEMINI_PROVIDER.md
```

Document:

```text
provider/version/model
SDK/API
stateless store=false contract
structured output
thinking level
retry ownership
error mapping
secret handling
client lifecycle
offline test strategy
live smoke procedure
A1B limitations
```

Update:

```text
CURRENT_PHASE.md
README.md
docs/ROADMAP.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
docs/A1_STRUCTURED_AI_EXPLANATION.md
reviews/OPTION_A_A1A_REVIEW_CHECKLIST.md
```

Create:

```text
reviews/OPTION_A_A1B_REVIEW_CHECKLIST.md
```

Save this prompt:

```text
prompts/OPTION_A_A1B_GEMINI_PROVIDER_PROMPT.md
```

---

# 27. State after implementation

Before external review:

```text
A0  = DONE / ACCEPTED
A1  = ACTIVE
A1A = DONE / ACCEPTED
A1B = REVIEW_PENDING
A2  = LOCKED pending A1 completion/review
```

Do not mark all A1 DONE yet.

---

# 28. Scope audit

Expected changes:

```text
services/engine/app/explanations/          # Gemini adapter/config only
services/engine/tests/explanations/        # Gemini adapter tests
services/engine/pyproject.toml             # google-genai pin
optional gated smoke script
docs/prompts/reviews
```

Expected unchanged:

```text
services/engine/research/*/results/
services/engine/alembic/
apps/web/
services/engine/app/market_data/
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/persistence/
services/engine/app/backtest/
services/engine/app/api/
services/engine/app/main.py
services/engine/app/config.py
```

Historical baseline SHAs remain unchanged.

---

# 29. Validation

Run:

```bash
cd services/engine
./.venv/bin/ruff check .
./.venv/bin/pytest -q tests/explanations
./.venv/bin/pytest -q
```

Normal CI:
- no Gemini key;
- no external network;
- no live Binance.

If a real Gemini smoke is run, do it only after normal validation is green.

---

# 30. Git

Only after offline tests and scope audit pass:

Preferred commit:

```text
feat: integrate Gemini explanation provider
```

Push:

```text
origin/main
```

No amend.
No force push.

Verify CI.

---

# 31. Required final report

Return:

# VSignal A1B Gemini Provider Report

## Status
PASS / FAIL / BLOCKED_LIVE_SMOKE

## Phase state
Confirm:

```text
A0  = DONE / ACCEPTED
A1  = ACTIVE
A1A = DONE / ACCEPTED
A1B = REVIEW_PENDING
```

## Provider
Report:
- provider version
- SDK + exact version
- API
- model
- thinking level
- store flag

## Configuration/security
Confirm secret handling and disabled/no-key behavior.

## Privacy
Confirm every Interaction uses `store=false`.

## Structured output
Confirm exact response schema path and JSON parsing behavior.

## Retry ownership
Confirm SDK retries are disabled and A1A remains sole retry owner.

## Error mapping
Show retryable/non-retryable status mapping and sanitized errors.

## Client lifecycle/concurrency
Explain reuse, cleanup, and concurrent-call safety.

## Offline tests
Report A1B-focused tests + retained A1A tests.

## Live smoke
Report exactly one of:

```text
PASS
NOT_RUN_NO_KEY
FAIL
```

If PASS:
- model
- status
- latency
- token usage
- no secret/raw payload printed

## Full validation
Report:
- ruff
- full engine pytest
- web CI
- exact CI run

## Scope
Confirm:
- no public explanation endpoint
- no frontend
- no DB migration
- no auth yet
- no frozen legacy engine changes
- no accepted research-result changes
- no 2025 model-performance access
- no 2026 access

## Git
- full SHA
- commit message
- push
- working tree

## Deferred
Confirm:
- A2 not started
- A3 will own trusted public orchestration, auth boundary planning,
  risk-outcome presentation, and public error redaction.

End exactly:

`A1B is ready for external review. Gemini 3.8 Flash is integrated behind the accepted provider-neutral explanation core with stateless structured output, bounded retry ownership, sanitized failure handling, and no public endpoint; A2 remains locked pending A1 acceptance.`
