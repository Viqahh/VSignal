# D164 — Gemini Reliability & Bounded Model Fallback

Production evidence showed healthy authoritative BTCUSDT H1 acquisition and
Chart Review context while Gemini returned HTTP 429. D164 keeps that backend
truth independent from the optional AI layer.

- Primary model: `gemini-3.5-flash-lite`.
- Fallback model: `gemini-3.8-flash`.
- This order favors the current Free Tier limits and can be revisited if the
  project moves to a higher billing tier.
- Fallback eligibility: HTTP 408/429/5xx, SDK timeout, application timeout,
  or connection/transport failure.
- No fallback: HTTP 400/401/403/404/409/422, invalid application/image input,
  unsupported capability, content-policy rejection, malformed structured
  output, or VSignal grounding/claim/reconciliation failure.
- Maximum Interactions API calls per user operation: **2**.
- Backoff before fallback: **1 second**; tests inject a no-wait sleeper.
- Per-model ceilings: Explanation 15 seconds, Chart Review 20 seconds.
- Outer service ceilings: Explanation 32 seconds, Chart Review 42 seconds;
  both services make exactly one provider invocation, which owns at most two
  model-generation calls. Chart Review's BFF ceiling is 60 seconds so the
  bounded engine degradation can finish.
- SDK retries remain disabled (`max_retries == 0`). Both model attempts share
  one client and the same request/context/image; model order is request-local.
- Successful provenance reports the model that actually produced the result.
- Sanitized client states distinguish rate limit, timeout/transient,
  auth/configuration, and generic provider failure without raw provider text.

Deterministic analysis and the authoritative Chart Review snapshot remain the
source of truth. AI failure never changes a signal, risk result, market data,
reconciliation rule, or History signing/idempotency behavior.

No live Gemini/provider request was made during D164 implementation.
