# D165 — Signal AI Parity and English UI

Status: **IMPLEMENTED / REVIEW_PENDING**.

D165 closes the crypto Signal AI product gap without changing deterministic
analysis, strategy, risk, market-data, NEWS, Scanner, Chart Review, or A10
semantics.

- `POST /api/v3/explanations/{symbol}` builds the exact authoritative
  `DecisionSupportAnalysisV3`, projects an explicit v3 fact allowlist, and
  reuses the accepted grounded Explanation service and D164 Gemini adapter.
- D164 remains unchanged: `gemini-3.5-flash-lite` is primary,
  `gemini-3.8-flash` is fallback, SDK retries are disabled, and one operation
  makes at most two real Gemini generation calls.
- History uses the explicit `ANALYSIS_V3` artifact type. Validation,
  canonicalization, capture-token binding, owner isolation, idempotent retry,
  and stale-save generation guards remain fail closed. No migration is needed
  because the accepted storage schema persists validated canonical payloads.
- Crypto and cross-asset Signal AI share the same non-authoritative Explanation
  hierarchy. A rejected cross-asset AI response still becomes the accepted
  deterministic fallback; schema, fact-reference, numeric-grounding, and claim
  validation are unchanged.
- Active Analysis, Signal AI, Scanner, History, Chart Review, navigation,
  actions, errors, notices, disclosures, and metadata presentation now use
  consistent English copy. Internal enums and persisted contracts are
  unchanged.

All implementation validation is offline. Live Gemini and market-provider
requests made by D165: **0**.
