# VSignal — A1B External Review Hardening Prompt
## Fix Interactions Error Translation + True SDK Retry Disable + Live-Smoke Gate

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Starting HEAD:
`d3100492c511bd0ea77d1c58e869ff00502de8c9`

Current state:

```text
A0  = DONE / ACCEPTED
A1  = ACTIVE
A1A = DONE / ACCEPTED
A1B = REVIEW_PENDING
A2  = LOCKED
```

A1B is directionally correct and CI-green, but external review of the actual
`google-genai==2.23.0` source found two SDK-integration defects that must be
fixed before A1B can be accepted.

This is an **A1B hardening task only**.

Do NOT:
- start A2;
- add a public explanation endpoint;
- implement frontend/auth/database changes;
- modify accepted A1A semantics except where strictly necessary to preserve its
  existing retry/fallback contract;
- modify frozen Phase 2–7 engine logic;
- modify accepted research evidence;
- move historical research baseline SHAs;
- access 2025 predictive-model performance;
- access 2026.

---

# 1. Finding A — the adapter catches the wrong exception hierarchy

Current A1B code imports and catches:

```python
from google.genai._gaos.errors import GenAiError

except GenAiError:
    ...
except httpx.TimeoutException:
    ...
except httpx.TransportError:
    ...
```

That is NOT the exception surface seen by calls through the public:

```python
client.aio.interactions.create(...)
```

in `google-genai==2.23.0`.

The pinned SDK's actual bridge:

```text
google/genai/_gaos/google_genai.py
```

wraps `AsyncGeminiNextGenInteractions.create(...)` with:

```text
async_wrap_sdk_call(...)
```

and:

```text
google/genai/_gaos/lib/compat_errors.py
```

translates:
- raw `GenAiError` -> compatibility `APIError` / status-code subclasses;
- raw `httpx.TimeoutException` -> `APITimeoutError`;
- raw `httpx.HTTPError` -> `APIConnectionError`.

Therefore the current adapter's `GenAiError` / raw-httpx catches are bypassed
for real public Interactions calls.

Consequences today:

```text
429 / 5xx can fall into A1A's generic unexpected-Exception boundary
-> PROVIDER_ERROR
-> treated non-retryable

transport timeout/connection errors can do the same

the adapter's intended sanitized status mapping is not actually the real
public-call path
```

The existing unit tests missed this because they inject raw `GenAiError`
directly into the fake resource rather than exercising the SDK compatibility
wrapper.

## Required correction

Make the adapter classify the exception objects that the public Interactions
resource ACTUALLY raises in the pinned SDK.

Prefer a robust compatibility mapper that does not depend unnecessarily on a
private raw generated exception.

At minimum handle:

```text
status-bearing Interactions API errors:
400
401
403
404
408
409
422
429
5xx

timeout/connection compatibility errors
```

Required VSignal policy remains:

```text
retryable:
408
429
5xx
transport timeout
transport connection failure

non-retryable:
400
401
403
404
409
422
other deterministic 4xx
```

Use status/code attributes from the real raised object, not error-message
substring matching.

Preserve sanitized `ProviderError` messages. Never place:
- raw response body;
- headers;
- API key;
- request body;
- Gemini output;
- raw exception repr
into `ProviderError.message`.

Unknown ordinary exceptions should continue to reach A1A's already-accepted
D70 fallback boundary unless there is a clearly justified adapter-level
mapping.

Do not catch `BaseException`.

---

# 2. Finding B — `HttpRetryOptions(attempts=1)` does NOT disable retries for the pinned Interactions bridge

A1B currently freezes:

```python
GEMINI_SDK_RETRY_ATTEMPTS = 1
```

and tests only:

```text
provider._client._api_client._http_options.retry_options.attempts == 1
```

That checks the parent option but not the retry configuration actually used by
the generated Interactions resource.

In `google-genai==2.23.0`, the pinned source:

```text
google/genai/_gaos/google_genai.py::_translate_retry_config
```

does:

```python
attempts = options.attempts
max_retries = attempts
...
RetryConfig(..., max_retries=max_retries)
```

while:

```text
google/genai/_gaos/utils/retries.py
```

defines `max_retries` as the maximum NUMBER OF RETRIES, not total attempts.

Therefore:

```text
attempts=1
-> generated max_retries=1
-> one SDK retry is still allowed
-> up to 2 SDK calls per A1A attempt
-> with A1A MAX_ATTEMPTS=2, up to 4 provider HTTP calls
```

That violates the accepted contract that A1A is the sole retry owner.

## Required correction

For this pinned SDK/Interactions bridge, configure the option that actually
produces:

```text
generated Interactions retry_config.max_retries == 0
```

Based on the inspected 2.23.0 implementation, this is expected to require:

```text
HttpRetryOptions(attempts=0)
```

but verify against the ACTUAL installed pinned SDK before freezing the change.

Update the constant/comment/docs accordingly.

Do NOT rely on generic `HttpRetryOptions` prose alone; verify the translated
Interactions retry configuration.

A1A remains:

```text
MAX_ATTEMPTS = 2
TIMEOUT_SECONDS = 10.0
```

unchanged.

---

# 3. Mandatory real-SDK compatibility tests

Do not test only against `FakeInteractionsResource`.

Add tests using real OFFLINE-constructed pieces of the pinned
`google-genai==2.23.0` compatibility layer to prove the adapter matches the
public Interactions behavior.

No external network.

At minimum:

## A. Error translation test

Prove that the SDK compatibility wrapper converts a raw generated
`GenAiError` into the public/compat status-bearing exception that
`client.aio.interactions.create()` exposes.

Then prove the VSignal adapter maps that translated exception correctly.

Cases:

```text
400 -> non-retryable
401 -> non-retryable
403 -> non-retryable
404 -> non-retryable
408 -> retryable
409 -> non-retryable
422 -> non-retryable
429 -> retryable
500 -> retryable
502 -> retryable
503 -> retryable
504 -> retryable
```

Do not make raw `GenAiError` injection the only test of error mapping.

## B. Transport translation test

Exercise or construct the pinned compat timeout/connection exception path and
prove:

```text
timeout -> retryable ProviderError
connection -> retryable ProviderError
```

after compatibility translation.

## C. Retry-config translation test

Inspect the generated Interactions resource actually created by:

```python
build_gemini_provider(...)
```

and assert its effective retry configuration resolves to:

```text
max_retries == 0
```

or the exact equivalent "no internal retry" state used by 2.23.0.

Do not merely assert the parent `HttpOptions.attempts` field.

## D. Request-count regression test

Using a controlled offline transport/resource, prove one VSignal
`GeminiExplanationProvider.generate()` invocation causes at most ONE SDK HTTP
attempt when the SDK sees a retryable response/error.

Then separately prove A1A owns retry behavior.

---

# 4. Keep the good A1B invariants unchanged

Retain:

```text
google-genai==2.23.0
Interactions API
gemini-3.8-flash
thinking_level=low
store=false
max_output_tokens=4096
native structured JSON
no tools
no external grounding
no previous_interaction_id
no background mode
SecretStr API-key handling
one reused async client
explicit aclose()
no public endpoint
```

Do not weaken A1A schema/grounding/claim validation.

---

# 5. Structured-output path

Keep:

```python
response_format={
    "type": "text",
    "mime_type": "application/json",
    "schema": ProviderExplanationOutput.model_json_schema(),
}
```

This matches the current Interactions API structured-output contract.

Continue extracting:

```text
interaction.output_text
```

and JSON decoding before passing the raw object into the accepted A1A service.

Do not treat Gemini schema enforcement as a replacement for A1A validation.

---

# 6. CI-count documentation correction

The previous A1B report said:

```text
local full suite = 1244 passed, 89 skipped
```

That may be correct locally without PostgreSQL integration activation.

Actual GitHub CI for commit:

```text
d3100492c511bd0ea77d1c58e869ff00502de8c9
run 34831725528
```

executed:

```text
1333 passed, 33 warnings
```

with PostgreSQL available.

Update docs only if they currently conflate local and CI counts.

Do not treat this as an implementation defect.

---

# 7. Live smoke remains a required acceptance gate

A1B introduced a real external provider.

Given the final product requirement is a real multi-user production app, A1B
must NOT be marked `DONE / ACCEPTED` solely on fake-client tests.

Keep the gated script:

```text
services/engine/scripts/smoke_gemini_explanation.py
```

After this hardening:

- if `GEMINI_API_KEY` is NOT available:
  - do not fabricate one;
  - normal CI must remain green;
  - report `LIVE_SMOKE = NOT_RUN_NO_KEY`;
  - keep `A1B = REVIEW_PENDING`.

- if a real key IS available:
  - run exactly one controlled smoke;
  - no live Binance;
  - synthetic trusted AnalysisContext only;
  - expect final `ExplanationStatus.AVAILABLE`;
  - provider = `GEMINI`;
  - model = `gemini-3.8-flash`;
  - `store=false`;
  - no secret/full payload printed.

A live smoke failure must block A1B acceptance and be investigated rather than
worked around.

---

# 8. Smoke-output safety cleanup

Review the current smoke failure path.

It currently prints:

```python
result.failure_detail
```

A1A's `failure_detail` may include schema-validation diagnostics containing
provider-generated invalid values.

For a production-provider smoke helper, do not print arbitrary full
`failure_detail` text.

Replace it with a short safe failure category/status, or explicitly sanitize /
truncate it so raw provider output cannot be dumped to terminal/CI logs.

This is a manual developer script, but keep the same defensive discipline.

---

# 9. Tests

Retain all existing A1A + A1B tests.

Add focused tests for:

```text
real Interactions compat error hierarchy
real translated status mapping
translated timeout/connection mapping
effective retry config = zero SDK retries
one SDK HTTP attempt per provider.generate call
409/422 classification
safe smoke failure output
```

Run:

```bash
cd services/engine
./.venv/bin/ruff check .
./.venv/bin/pytest -q tests/explanations
./.venv/bin/pytest -q
```

Normal CI stays offline.

---

# 10. Documentation

Update as needed:

```text
docs/A1B_GEMINI_PROVIDER.md
docs/A1_STRUCTURED_AI_EXPLANATION.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
CURRENT_PHASE.md
reviews/OPTION_A_A1B_REVIEW_CHECKLIST.md
```

Save this prompt as:

```text
prompts/OPTION_A_A1B_EXTERNAL_REVIEW_HARDENING_PROMPT.md
```

Do NOT mark A1B accepted yet if the real live smoke has not passed.

---

# 11. Scope audit

Expected implementation changes:

```text
services/engine/app/explanations/gemini.py
services/engine/app/explanations/gemini_config.py
services/engine/tests/explanations/
services/engine/scripts/smoke_gemini_explanation.py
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

Historical baseline SHAs unchanged.

---

# 12. Git

Create a separate commit on top of:

```text
d3100492c511bd0ea77d1c58e869ff00502de8c9
```

Preferred message:

```text
fix: harden Gemini Interactions error and retry handling
```

No amend.
No force push.

Push to:

```text
origin/main
```

Verify CI.

---

# 13. Required final report

Return:

# VSignal A1B External Review Hardening Report

## Status
PASS / FAIL / BLOCKED_LIVE_SMOKE

## Interactions exception surface
Explain the actual 2.23.0 public async Interactions exception translation and
what the adapter catches after the fix.

## Error mapping
List exact status retryability and transport mapping.

## SDK retry ownership
Report:
- configured `HttpRetryOptions.attempts`;
- effective generated Interactions `max_retries`;
- proof that one `provider.generate()` causes one SDK HTTP attempt;
- A1A remains sole retry owner.

## Structured output/privacy
Confirm unchanged:
- model;
- Interactions API;
- `store=false`;
- no tools;
- schema;
- thinking level.

## Smoke safety
Confirm arbitrary raw `failure_detail` is no longer printed.

## Tests
Report:
- focused A1B tests;
- total explanations tests;
- local full engine;
- exact CI full-engine count;
- ruff.

## Live smoke
Report exactly one:
```text
PASS
NOT_RUN_NO_KEY
FAIL
```

If PASS, report only:
- model;
- final status;
- latency;
- token usage;
- timestamp.

## Scope
Confirm no endpoint/frontend/auth/DB/frozen-engine/research changes and no
2025/2026 access.

## Git
- full SHA;
- commit message;
- push;
- clean tree.

## Project state

If live smoke has NOT passed:

```text
A0  = DONE / ACCEPTED
A1  = ACTIVE
A1A = DONE / ACCEPTED
A1B = REVIEW_PENDING
A2  = LOCKED
```

If live smoke PASSED and all external findings are fixed, still report
`A1B = REVIEW_PENDING` until final external review.

End exactly:

`A1B hardening is ready for external review. The adapter now matches the real google-genai 2.23.0 Interactions exception surface, SDK-level retries are truly disabled so A1A remains the sole retry owner, and A1B remains review-pending until the live Gemini smoke gate is satisfied and externally accepted.`
