# A4 — Full Product Frontend

Status: **DONE / ACCEPTED** — D95 implementation, D96 and D97
external-review hardening, accepted D98 on that evidence. See
`docs/DECISIONS.md` D95/D96/D97/D98 and
`reviews/OPTION_A_A4_REVIEW_CHECKLIST.md`.

## Purpose

A4 builds the usable VSignal decision-support frontend for the
capabilities A3 already exposes: Market/Technical Analysis, System Risk
Scenario, AI Explanation, and AI Chart Review. It consumes the accepted
A3 HTTP APIs directly — no mock data, no fabricated capability. Login/
session, History/Journal (A5), Daily Scanner (A6), a user-defined risk
calculator, and production hardening (A7) are explicitly out of scope
and appear, where shown at all, only as disabled "Segera hadir" future
navigation items.

## Route architecture

```text
apps/web/app/
  page.tsx                          # "/" -- the Analysis workbench
  chart-review/page.tsx             # "/chart-review"
  api/
    analysis/[symbol]/route.ts      # BFF -> GET /api/v1/analysis/{symbol}
    explanations/[symbol]/route.ts  # BFF -> POST /api/v1/explanations/{symbol}
    chart-review/[symbol]/route.ts  # BFF -> POST /api/v1/chart-review/{symbol}
```

`/` is the primary product surface — no marketing landing page gates it.
Both pages are driven by dedicated hooks
(`components/analysis/useAnalysisWorkflow.ts`,
`components/chart-review/useChartReviewWorkflow.ts`) that own all
request/state logic, keeping `page.tsx` files thin.

## Same-origin BFF architecture

The browser never calls the FastAPI engine directly and never learns its
base URL. Every product network call goes through a same-origin Next.js
Route Handler, which is the single validation/sanitization boundary:

```text
Client Component -> same-origin /api/* -> server-only FastAPI engine
```

- `VSIGNAL_ENGINE_BASE_URL` is a **server-only** environment variable
  (never `NEXT_PUBLIC_*`), resolved at request time inside
  `lib/server/engineFetch.ts` — never at module load / build time, so
  `next build` never requires a live engine and the value is never baked
  into a client bundle (verified: it appears only in `.next/server/`,
  never in `.next/static/`). A documented `http://127.0.0.1:8000`
  local-development/test default applies only when unset **and**
  `NODE_ENV !== "production"`. In production (`NODE_ENV === "production"`),
  a missing or blank `VSIGNAL_ENGINE_BASE_URL` **fails closed** (D96):
  `resolveEngineBaseUrl()` throws a sanitized `ENGINE_UPSTREAM_ERROR`/503
  *before* any `AbortController`/`fetch()` is constructed, so a
  misconfigured production deployment performs zero upstream network
  calls rather than silently trying (and failing against) `localhost`. A
  real request against a reachable-but-unresponsive engine still fails
  as a sanitized `ENGINE_UPSTREAM_ERROR`/502 like any other unreachable
  upstream.
- `apps/web/.env.example` documents the variable (no secret). The engine
  Gemini API key remains engine-side only — the frontend never reads or
  references `GEMINI_API_KEY`.
- Every BFF route forwards only `symbol` (route segment) and `timeframe`
  (query string) to the engine — no other client-supplied query
  parameter, header, or JSON body ever reaches it. A spoofed
  `current_price`/`reference_entry`/`technical_bias`/`signal_strength`/
  `confidence`/`provider`/`risk_version`/`style` is silently dropped, not
  forwarded and not trusted.
- Every upstream `fetch()` uses `cache: "no-store"`; every BFF response
  sets `Cache-Control: no-store`. Trading/analysis data is never served
  from an accidental Next cache.
- Upstream failures are sanitized before ever reaching the browser: the
  engine's own stable `{"detail":{"code","message"}}` shape is validated
  and passed through as-is; a malformed/non-JSON upstream body becomes a
  fixed `ENGINE_UPSTREAM_ERROR`/502; a network failure becomes a
  sanitized 502; a request exceeding the BFF's own safety-ceiling
  timeout becomes a sanitized `ENGINE_UPSTREAM_TIMEOUT`/504. The BFF
  ceiling is **route-specific, not one shared value** (D96), because
  each route sits in front of a differently-bounded accepted backend
  orchestration and must never fire before that orchestration's own
  graceful degradation can complete: `ANALYSIS_BFF_TIMEOUT_MS = 30_000`,
  `EXPLANATION_BFF_TIMEOUT_MS = 60_000` (A1's `ExplanationService`
  accepts one 32s outer attempt over the bounded model cascade, plus deterministic
  analysis acquisition beforehand), `CHART_REVIEW_BFF_TIMEOUT_MS =
  60_000` (A2's `ChartReviewService` accepts
  `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=42.0`, plus deterministic analysis
  acquisition beforehand). These are frontend transport safety ceilings
  only — **not** provider availability/latency SLOs, retry budgets, or
  deployment execution limits; A7 owns formal SLO/deployment timeout
  policy. A backend `TIMEOUT`/`PROVIDER_ERROR` degradation that
  completes within its route's ceiling still reaches the browser as
  HTTP 200 with deterministic/authoritative data intact — the BFF
  ceiling never preempts that accepted invariant. Each route's safety
  ceiling covers the **complete** upstream network operation —
  `fetch()` settling (request/response headers) *and* response-body
  consumption — not just `fetch()` resolving (D97): the single
  `AbortController` timer is only cleared once `response.text()` has
  also settled, so a server that returns headers promptly and then
  stalls or slow-streams the body cannot escape the ceiling and hang
  indefinitely. The engine URL, any traceback, and any raw provider/
  Gemini/Binance content are never included in a BFF error.

## Runtime response validation

Every upstream success response is validated against a hand-written Zod
schema under `lib/contracts/` (`analysis.ts`, `explanation.ts`,
`chartReview.ts`, `common.ts`) before it is ever exposed to a component —
TypeScript types are derived via `z.infer<...>`, never hand-maintained
separately. Every schema mirrors the actual accepted backend model by
direct inspection of `services/engine/app/analysis/models.py`,
`market_data/models.py`, `features/models.py`, `signals/models.py`,
`risk/models.py`, `api/ai_models.py`, `explanations/models.py`, and
`chart_review/models.py` — no field is guessed. Every schema is `.strict()`
so an unexpected new field fails loudly rather than being silently
ignored, giving early warning of contract drift.

**Decimal fields.** Every pydantic `Decimal`/`DecimalStr` field (prices,
quantities, stop/target levels) serializes as a JSON **string** by
pydantic v2's own default JSON-mode behavior — verified empirically, not
assumed. Every such field uses the `decimalString` schema and is *never*
parsed to a JS number as the canonical value. `lib/format/decimal.ts`
formats a display **copy** (thousands separators, trimmed insignificant
trailing zeros, a sensible display precision) without ever mutating the
source string.

## Supported market selection

Symbols: `BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`. Timeframes: `M15`/`H1`/
`H4`, displayed with a derived style label (`M15 — Scalping`, `H1 — Day
Trade`, `H4 — Swing`) — `style` is display metadata only, never sent to
the backend as a separate parameter (the accepted A3B1 endpoint accepts
only `symbol`/`timeframe`). Default selection is `BTCUSDT`/`H1`; no
market or AI request is ever made automatically on initial page load —
the user must press "Analisis Sekarang".

## Analysis information hierarchy

Preserved exactly per the accepted architecture (`docs/
PRODUCT_ARCHITECTURE.md` §8): Market facts -> Technical Bias -> Rule
contributions/Quality Notes -> System Risk Scenario -> AI Explanation.
The AI Explanation card is always rendered below/after the deterministic
sections, tagged `AI · Non-authoritative`, and never visually
outranks them.

## AI Explanation: manual trigger only, snapshot replacement

`POST /api/v1/explanations/{symbol}` is never called automatically after
a successful analysis — only via an explicit "Jelaskan dengan AI" click,
enabled only once a valid deterministic analysis exists. This bounds
latency, provider cost, and respects user intent.

**Critical snapshot-consistency rule:** the Explanation endpoint
recomputes analysis server-side on every call, and its response includes
the exact `DecisionSupportAnalysis` the AI actually explained — which may
differ from an earlier `GET /analysis` result (a different fresh
`ReferenceQuote` may have been resolved in between). On every successful
Explanation response, the frontend **replaces** the currently displayed
deterministic analysis with `response.analysis` — even when the AI
status is non-`AVAILABLE` — before pairing/displaying the AI result. If
the replaced snapshot actually differs from what was shown before
(compared on `risk_scenario.reference_entry`/
`market_overview.market_data_as_of`), a subtle informational note
("Analisis diperbarui agar sesuai dengan snapshot yang digunakan untuk
Penjelasan AI.") is shown. An AI explanation is never paired with a
stale earlier analysis snapshot.

## AI Explanation degraded states

Every accepted status maps to safe, understandable Indonesian copy
(`lib/product/copy.ts::EXPLANATION_REASON_COPY`):
`PROVIDER_UNAVAILABLE`, `CONTEXT_UNAVAILABLE` (A3A's own explanation-
context compatibility guard), `TIMEOUT`, `INVALID_RESPONSE`,
`GROUNDING_FAILURE`, `PROVIDER_ERROR`. `PublicExplanationResult` has no
`failure_detail` field at all in its Zod schema — mirroring the accepted
public backend model exactly — so it structurally cannot be rendered.
Every degraded state keeps the deterministic analysis fully visible and
offers a manual "Coba Lagi" — never an automatic retry.

## Chart Review: raw upload, bounded BFF, authoritative-first display

The chart-image request body is raw bytes (`image/png`/`image/jpeg`/
`image/webp`, no `multipart/form-data`, no filename). Client-side
pre-validation (`lib/product/chartImageValidation.ts`) checks MIME
allowlist and an 8 MiB size ceiling before any request is even made — the
backend remains authoritative regardless.

**BFF bounded-body reader (`lib/server/boundedBody.ts`).** Mirrors the
accepted engine's own `app/api/chart_upload.py` hardening: the BFF route
never calls `await request.arrayBuffer()` on an unbounded body and only
checks size afterward — that would let a malicious client force the Next
server to materialize an arbitrarily large body before any limit is
enforced. Instead, a present `Content-Length` is an early defense-in-depth
check, and the body is then read via its own `ReadableStream` in bounded
chunks, aborting as soon as more than 8 MiB (`MAX_CHART_IMAGE_BYTES`,
reused from the constant mirroring the accepted engine's own limit) has
been received — the streaming byte counter remains authoritative
regardless of whether `Content-Length` is absent, understates the real
size, or lies. MIME/byte-signature consistency (PNG/JPEG/WEBP magic
bytes) is checked before the request is ever forwarded upstream. The
engine's own identical hardening remains defense-in-depth after this.

**Display order:** authoritative `authoritative_market_snapshot` first,
then reconciliation classification/warnings, then the AI chart reading —
never the reverse, and an image-extracted value never overwrites or sits
above authoritative data. Every image-derived group is tagged "Dari
gambar · non-authoritative". Reconciliation copy follows the accepted UX
guide exactly (`docs/PRODUCT_UX_CONTENT_GUIDE.md` §3); `MATCH` is
rendered as "no conflict detected in the checks available", never "fully
verified" — a `MATCH` result may still carry a warning that some
comparison was unavailable, and warnings are always surfaced, never
hidden behind a success icon.

**Extraction rendering completeness (D96).** `ChartReviewResultView.tsx`
renders every accepted `ChartReading` field when present and non-empty:
Simbol/Timeframe/Waktu/Harga Terlihat, Struktur Tren, **Level Harga
Terlihat** (`visible_price_levels`), **Kandidat Support**
(`support_candidates`), **Kandidat Resistance**
(`resistance_candidates`), **Indikator Terlihat** (`visible_indicators`),
**Anotasi** (`annotations`), and Keterbatasan. The three Decimal-array
fields use the existing `formatDecimalOrDash` display formatter. An
empty array never fabricates a row, and none of these fields are ever
rendered inside — or promoted into — the authoritative snapshot
section.

## Degraded/failure states summary

| Domain | States handled |
|---|---|
| Deterministic analysis | Stable backend/BFF error codes mapped to safe Indonesian copy, manual retry, no auto-retry |
| System Risk Scenario | `UNAVAILABLE_NO_REFERENCE_ENTRY` (no fabricated entry/stop/targets) and `AVAILABLE` (including the `AVAILABLE` + `NO_TRADE` edge case, rendered as a completed evaluation, never as "unavailable") |
| AI Explanation | `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`GROUNDING_FAILURE`/`PROVIDER_ERROR` + `CONTEXT_UNAVAILABLE` |
| AI Chart Review | `AVAILABLE` (with all seven reconciliation classifications) /`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/`PROVIDER_ERROR` |

## Race safety

Every async workflow (`useAnalysisWorkflow`, `useChartReviewWorkflow`)
carries a monotonically increasing request ID per resource and an
`AbortController`; a response is only applied to state if its ID still
matches the latest request for that resource, and every in-flight
request is aborted on symbol/timeframe change. An `AbortError` never
surfaces as a user-visible error. Changing the symbol/timeframe mid-flight
clears incompatible result state immediately (never showing a stale
result under a new selection); Chart Review's own state is completely
isolated from the Analysis page's state (a Chart Review selection change
clears only Chart Review results, never the main Analysis snapshot).

## Accessibility baseline

Semantic `header`/`main`/`nav`; one `h1` per page; labeled selects and
file input; visible focus rings (never removed); `aria-busy`/`aria-live`
on async status and errors; BUY/SELL/NO_TRADE always carry a text label
(color is supplemental only); a real accessible `<input type="file">`
(visually hidden but keyboard/label-reachable) alongside drag-and-drop;
future nav items (`Riwayat`, `Scanner`) render `aria-disabled="true"`,
never a fake clickable route; `prefers-reduced-motion` disables the
skeleton shimmer animation; the result heading receives focus after a
successful analysis so screen-reader users are notified of the new
content; 44px minimum touch targets throughout.

## Responsive contract

Audited at 320/375/768/1024/1440px — no horizontal overflow at any width
(verified by Playwright). Desktop navigation collapses to a bottom
navigation bar under 768px; the main content area is single-column on
mobile and multi-card on desktop, with a ~1240px max content width and
responsive side padding.

## Testing approach

- **Vitest unit/component tests** (`apps/web/tests/unit/`): contract
  parsing (valid/invalid/strict-extra-field/Decimal-stays-string),
  formatting helpers, copy mapping + a copy-regression test banning
  forbidden affirmative labels, a source-boundary test proving no
  frontend file imports the engine/research packages or references a
  direct Binance/Gemini host, BFF route handler tests (mocked
  `global.fetch`, no real network), and full component tests for both
  pages (React Testing Library + `userEvent`) covering the required
  matrices in this document.
- **Playwright E2E** (`apps/web/tests/e2e/`): all network intercepted via
  `page.route` against local fixtures — no real FastAPI/Binance/Gemini
  call is possible, and no developer `.env` can make these tests hit a
  real engine. `reuseExistingServer: false` (D96) so a local port
  collision fails the test run visibly rather than silently testing an
  unrelated pre-existing local process. Covers desktop analysis success,
  AI-unavailable degradation, Explanation snapshot replacement, a Chart
  Review `SYMBOL_MISMATCH` scenario, a full-extraction Chart Review
  DOM-order/non-promotion scenario (D96), a server-identity check (D96),
  320/375px responsive checks, and a keyboard-navigation flow.

## Explicit future scope (not built here)

- **Auth/session** — no login/register/profile UI; no fake account
  state.
- **A5 History/Journal** — no save-analysis, no `localStorage`/
  IndexedDB journal, no fake analysis IDs. Shown only as a disabled
  "Riwayat — Segera hadir" nav item.
- **A6 Daily Scanner** — no frontend-computed scanner, no looping over
  the four symbols pretending to be an accepted scanner. Shown only as
  a disabled "Scanner — Segera hadir" nav item.
- **User-defined risk calculator** — the architecture's proposed future
  concept has no accepted A3 endpoint yet; A4 renders only the accepted
  system Risk Scenario returned by analysis.
- **A7 production hardening** — no rate limiting, no circuit breaker,
  no production deployment configuration, no formal provider SLOs (the
  BFF's per-route timeouts — 30s/60s/45s, D96 — are frontend transport
  safety ceilings only).

## Scope discipline

No engine executable code was modified (`services/engine/app/` and
`services/engine/research/` are byte-for-byte unchanged, verified via
`git diff`, across D95/D96/D97). No Tailwind or new UI/state/chart
library added — plain global CSS tokens and native React state/fetch,
per the task's dependency constraints. No live Binance/Gemini request
anywhere in D95/D96/D97 — every automated test is fully offline. A4 is
**DONE / ACCEPTED** (D98) on the D95 implementation plus D96/D97
external-review hardening evidence.
