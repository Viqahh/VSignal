# D165.2 — Fast Analyze and Snapshot-Bound AI Explanation

## Status

Implemented on `d165-2-fast-analyze-ai-reliability`. This is a runtime UX and
AI-boundary hardening change, not a signal, risk, provider, or research change.

## Production evidence

The pre-implementation production audit found that deterministic Analysis and
Signal AI results were waiting on roughly 2.6–4.0 seconds of exposed Gemini
generation time. Some valid HTTP 200 Gemini responses were also rejected by
the existing grounding or structured-output gates. A10 and historical data are
not involved in this latency path.

## Architecture

Analysis, crypto Signal AI v3, and cross-asset Signal AI now return and render
their authoritative deterministic artifact first. Each deterministic response
also carries a short-lived, server-signed explanation snapshot token. The web
then submits that exact artifact and token to an additive explanation endpoint.
The explanation endpoint validates the public schema and signature before it
builds facts or constructs an AI provider. It performs no candle, quote, news,
strategy, risk, or other market-data acquisition.

The token is domain-separated from History signing, bound to the artifact type
and canonical bytes, and expires after 300 seconds. History tokens cannot be
used for explanations, and explanation tokens cannot be used for History. The
web keeps explanation tokens only in React memory; they are never placed in
storage, cookies, URLs, or logs.

The existing combined explanation endpoints remain available for compatibility.
Crypto History remains immediately eligible from the deterministic
`ANALYSIS_V3` artifact. Cross-asset History becomes eligible only after the
final generated or deterministic-fallback artifact is signed, preserving old
`CROSS_ASSET_ANALYSIS` artifacts and D163C.1 save semantics.

## Failure independence and observability

The deterministic result remains visible while AI is generating and if AI is
unavailable, rate limited, timed out, malformed, ungrounded, or rejected for an
unsupported claim. Request generations, abort signals, and exact artifact/token
pairs prevent stale AI completions from attaching to a newer result.

Internal logging records only stable outcome categories and the product surface;
it never logs provider payloads, signing tokens, credentials, authorization
headers, or secret-bearing URLs. Prompt wording was tightened to require exact
fact identifiers and authoritative numeric values. Structured-output, fact
reference, numeric-grounding, and claim validators were not weakened, and no
automatic grounding or invalid-response retry was added.

## Frozen boundaries

D164 remains unchanged: `gemini-3.5-flash-lite` is primary,
`gemini-3.8-flash` is transient-only fallback, SDK retries stay disabled, and
there are at most two real Gemini calls per operation. No market-data cache was
added. Chart Review, Scanner, History persistence/ownership, provider evidence,
signal/risk logic, and A10 remain separate and unchanged. Implementation-time
live provider requests: **0**.
