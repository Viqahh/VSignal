# Option A / A4 Review Checklist — Full Product Frontend

Starting reviewed HEAD: `fa6830a5dedc6c030731dc8e39570d029b7b7788` (A3
externally accepted, D93/D94). **Status: DONE / ACCEPTED (D98) — see
the "External-review acceptance (D98)" section at the end of this
file.**

## Scope discipline
- [x] Executable changes limited to `apps/web/` plus the web job of
      `.github/workflows/ci.yml`, plus tests/docs.
- [x] Zero executable change under `services/engine/app/` or
      `services/engine/research/` — verified via empty `git diff`
      against the starting HEAD.
- [x] No engine test modified to accommodate the frontend.
- [x] No Tailwind, Redux, React Query, Zustand, chart library, UI
      component suite, or animation library added — only `zod`
      (runtime) and the explicitly allowed testing dependencies.
- [x] No live Binance/Gemini request anywhere in this task — every
      automated test (Vitest + Playwright) is fully offline.
- [x] No auth, A5 History, A6 Scanner, or user-defined risk-calculator
      functionality implemented — future capabilities appear only as
      disabled "Segera hadir" nav items.

## Frontend architecture
- [x] `/` is the primary Analysis workbench — no marketing gate.
- [x] `/chart-review` is a dedicated, non-modal flow.
- [x] Business/state logic lives in dedicated hooks
      (`useAnalysisWorkflow`, `useChartReviewWorkflow`), not inline in
      `page.tsx`.
- [x] Desktop nav: Analisis / Review Chart, plus disabled
      `aria-disabled="true"` Riwayat/Scanner items (no fake routes, no
      fake data). Mobile: compact bottom navigation with the same
      items.

## Same-origin BFF
- [x] `app/api/analysis/[symbol]/route.ts`,
      `app/api/explanations/[symbol]/route.ts`,
      `app/api/chart-review/[symbol]/route.ts` are the only network
      path from the browser — no client component calls FastAPI
      directly.
- [x] `VSIGNAL_ENGINE_BASE_URL` is server-only, resolved at request
      time inside `lib/server/engineFetch.ts` (never at module load/
      build time) — `next build` succeeds with no engine running and
      no `GEMINI_API_KEY` set.
- [x] The engine base URL never appears in `.next/static/` (verified by
      direct grep of the built client bundle) — only in
      `.next/server/`.
- [x] `apps/web/.env.example` documents `VSIGNAL_ENGINE_BASE_URL` with
      no secret; `GEMINI_API_KEY` is never read or referenced anywhere
      in `apps/web/` (`boundaries.test.ts`).
- [x] Every BFF route forwards only `symbol`/`timeframe` (and, for
      chart review, the raw body + canonical Content-Type) — a spoofed
      `current_price`/`reference_entry`/`technical_bias`/
      `signal_strength`/`confidence`/`provider`/`risk_version`/`style`
      is never forwarded (`bff-analysis.test.ts`,
      `bff-explanation.test.ts`).
- [x] Every upstream `fetch()` uses `cache: "no-store"`; every BFF
      response sets `Cache-Control: no-store` (tested directly).
- [x] The accepted engine error shape is validated and passed through;
      a malformed/non-JSON upstream body becomes a fixed
      `ENGINE_UPSTREAM_ERROR`; a network failure becomes a sanitized
      502; a safety-ceiling timeout becomes a sanitized 504 (documented
      as a frontend ceiling only, not a provider SLO). The engine URL
      is never present in a BFF error body (tested with a rejected
      fetch).

## Runtime response validation
- [x] Every upstream success response is validated by a Zod schema
      under `lib/contracts/` before rendering; TypeScript types are
      derived via `z.infer<...>`.
- [x] Every schema mirrors the actual accepted backend model by direct
      inspection of `services/engine/app/analysis/models.py`,
      `market_data/models.py`, `features/models.py`, `signals/models.py`,
      `risk/models.py`, `api/ai_models.py`, `explanations/models.py`,
      `chart_review/models.py`.
- [x] Every Decimal-valued field stays a `decimalString` (proven:
      pydantic v2 serializes `Decimal` as a JSON string by default,
      verified empirically) — never parsed to a JS number as the
      canonical value.
- [x] Schemas are `.strict()`; an unexpected new field fails parsing
      (`contracts.test.ts`).

## Decimal display
- [x] `formatDecimalDisplay`/`formatDecimalOrDash` never mutate the
      source string; thousands separators and trimmed trailing zeros
      are display-only.
- [x] Covered for `"80380.01000000"`, `"0.000012340000"`, large values,
      and negative values (`format.test.ts`).

## Supported market selection
- [x] Exactly BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT and M15/H1/H4, matching
      the accepted backend `SUPPORTED_SYMBOLS`/`TIMEFRAME_SECONDS`.
- [x] Style label is derived client-side only; no separate `style`
      parameter is ever sent to the backend.
- [x] Default BTCUSDT/H1; no automatic request on initial page load —
      proven directly (`analysisPage.test.tsx`).

## Product positioning / disclosures
- [x] `signal_strength` is rendered as "N / 100", never Confidence/Win
      Probability/Probability of Profit/AI Confidence.
- [x] No AI Prediction/Guaranteed Signal/Predicted Price/Proven Edge
      anywhere in shipped copy — proven by a repository-wide copy scan
      (`copyRegression.test.ts`) that still allows the required
      negative "jaminan" disclosures.
- [x] All four mandatory disclosures (Technical Analysis, AI
      Explanation, System Risk Scenario, Chart Review) are rendered
      verbatim, unconditionally, in the same view — never behind a
      tooltip/settings/first-use modal.

## Analysis information hierarchy
- [x] Market Overview -> Technical Analysis -> System Risk Scenario ->
      AI Explanation, in that order; the AI card is tagged
      `AI · Non-authoritative` and never rendered above the
      deterministic sections.

## Analysis control panel / error UX
- [x] Symbol/timeframe selects plus "Analisis Sekarang"; "Menganalisis..."
      + `aria-busy` while loading; no auto-retry/auto-poll/automatic
      Gemini call.
- [x] Stable backend/BFF error codes map to safe Indonesian copy with a
      manual "Coba Lagi" — never the raw backend message.

## Market Overview
- [x] Shows symbol, timeframe/style, latest closed candle close
      (labeled "Harga Penutupan Terakhir", never "Live Price"), open/
      high/low/volume/trade count, candle open/close time, provider,
      `market_data_as_of`.

## Indicator context
- [x] EMA20/50/100, RSI14, ATR14, ADX14, +DI14/-DI14 shown by default;
      an expandable "Detail indikator" surfaces secondary fields.
- [x] `null` renders as "—", never fabricated.

## Technical Analysis
- [x] Technical Bias (BUY/SELL/NO_TRADE, text always visible, color
      supplemental), Technical Score, Signal Strength.
- [x] Rule contributions rendered with a safe readable fallback for an
      unknown future `rule_id`.
- [x] Quality Notes labeled "Catatan Kualitas" (never "Invalidation
      Conditions"), with known codes mapped to Indonesian and an
      unknown code falling back safely, never crashing.
- [x] The mandatory Technical Analysis disclosure is always visible.

## System Risk Scenario
- [x] `UNAVAILABLE_NO_REFERENCE_ENTRY`: clear non-error copy, only
      `analysis_price` ("Harga Analisis") shown — no fabricated entry/
      stop/targets/risk distance from `candle.close`
      (`analysisPage.test.tsx`).
- [x] `AVAILABLE`: Harga Analisis and Reference Entry kept visually
      separate, plus entry_source/entry_as_of/candidate_direction/
      final direction/style/stop/risk_distance/structure_reference/
      targets/horizon_bars/expires_at/risk_reasons where present.
      Targets rendered as "TP{n} — {rr}R", never "Predicted Price"/
      "Guaranteed Target".
- [x] `AVAILABLE` + `direction = NO_TRADE` is rendered as a completed
      evaluation ("Evaluasi risiko tersedia... arah final adalah
      NO_TRADE"), never as "risk unavailable" — explicit test
      (`analysisPage.test.tsx`).
- [x] The mandatory Risk Scenario disclosure is always visible.

## AI Explanation
- [x] Manual trigger only ("Jelaskan dengan AI"), enabled only once a
      valid deterministic analysis exists; never called automatically
      after analysis (proven directly).
- [x] **Snapshot-consistency rule**: on every successful Explanation
      response, the displayed deterministic analysis is replaced with
      `response.analysis` before the AI result is shown, even for a
      non-`AVAILABLE` status; an informational note appears when the
      snapshot actually changed. Proven end-to-end (component test +
      Playwright E2E) with `analysisEntry: X` vs. `Y`.
- [x] `AVAILABLE` renders all seven accepted sections; evidence
      statements are shown without reinterpretation; provider/model
      shown only as a small secondary footer.
- [x] All six degraded states plus `CONTEXT_UNAVAILABLE` map to safe
      Indonesian copy; the deterministic result remains visible in
      every case; manual "Coba Lagi" only, no auto-retry.
- [x] `PublicExplanationResult`'s Zod schema has no `failure_detail`
      field at all — it cannot be rendered even in principle
      (`contracts.test.ts`, `analysisPage.test.tsx`).

## Chart Review upload
- [x] Client-side pre-validation (MIME allowlist, <= 8 MiB, zero-byte
      rejected) before any BFF request — backend remains authoritative
      regardless.
- [x] A real, keyboard/label-accessible `<input type="file">` alongside
      a drag-and-drop enhancement — never a div-only pseudo-button.
- [x] Object-URL preview lifecycle: created on selection, revoked on
      file change and on unmount — proven directly
      (`chartReviewPage.test.tsx`).
- [x] No base64 image storage, no `localStorage`/IndexedDB persistence,
      no upload before the user presses Review.

## Next BFF chart size boundary
- [x] `lib/server/boundedBody.ts` never calls `request.arrayBuffer()`
      on an unbounded body — reads via `ReadableStream` in bounded
      chunks, aborting once > `MAX_CHART_IMAGE_BYTES` (8 MiB).
- [x] A present `Content-Length` is checked early (invalid/negative ->
      400, `> max` -> 413 **before any chunk is read**, `0` -> 422);
      the streaming counter remains authoritative when `Content-Length`
      is absent or understates the real body — proven directly
      (`bff-chart-review.test.ts`, including a fake body whose
      `getReader` is proven never called when Content-Length alone
      already exceeds the limit).
- [x] MIME/byte-signature consistency (PNG/JPEG/WEBP magic bytes)
      checked before forwarding upstream; unsupported MIME rejected
      before any byte is read.

## Chart Review authoritative-first display
- [x] Render order: `authoritative_market_snapshot` -> reconciliation
      classification/warnings -> AI chart reading — proven via DOM
      position assertions in the Playwright E2E mismatch scenario.
- [x] Every image-derived group tagged "Dari gambar ·
      non-authoritative"; an extracted value never overwrites or
      appears above the authoritative snapshot.
- [x] Reconciliation copy matches `docs/PRODUCT_UX_CONTENT_GUIDE.md`
      §3 exactly; `MATCH` is never described as "fully verified";
      non-empty `warnings` are always surfaced, even alongside `MATCH`.
- [x] All five non-`AVAILABLE` Chart Review statuses map to safe
      Indonesian copy with the authoritative snapshot still visible;
      `failure_detail` is never surfaced as user-facing diagnostic
      text (only the fixed, mechanically-restricted literal already
      accepted by A2A ever reaches the wire, and the UI never renders
      it directly).

## Request race safety
- [x] Monotonic request IDs + `AbortController` for Analysis,
      Explanation, and Chart Review independently.
- [x] Changing symbol/timeframe mid-flight discards the stale response
      and clears incompatible state — explicit test
      (`analysisPage.test.tsx`: BTC/H1 request left in flight, ETHUSDT
      selected and re-analyzed, late BTC response proven never to
      overwrite the ETH view).
- [x] `AbortError` never surfaces as a user-visible error.
- [x] Chart Review state is fully isolated from Analysis-page state; a
      Chart Review selection change clears only Chart Review results.

## Trust/security
- [x] The browser never receives `VSIGNAL_ENGINE_BASE_URL` (verified in
      the built client bundle) and never calls
      `api.binance.com`/`googleapis.com` directly (`boundaries.test.ts`).
- [x] No production mock/demo-data fallback exists anywhere — a backend
      failure always renders an error, never fixture data.
- [x] No hidden authoritative client input reaches the backend (BFF
      route tests + Analysis/Chart Review spoofing coverage).
- [x] No raw provider/backend error (traceback, `repr()`, raw SDK
      error, raw Gemini/Binance body, environment value, engine URL)
      ever reaches the browser.

## Accessibility
- [x] Semantic `header`/`main`/`nav`; one `h1` per page; labeled
      selects and file input; visible focus rings (never removed);
      `aria-live`/`aria-busy` on async status; BUY/SELL/NO_TRADE always
      carry a text label; future nav items use `aria-disabled="true"`;
      `prefers-reduced-motion` disables the skeleton shimmer; the
      result heading receives focus after a successful analysis
      (Playwright keyboard scenario); 44px minimum touch targets.

## Responsive
- [x] Audited at 320/375/768/1024/1440px; no horizontal overflow at any
      width (Playwright `responsive.spec.ts`, 320px and 375px
      explicitly asserted via `scrollWidth`/`clientWidth`).
- [x] Desktop nav collapses to a bottom nav below 768px; single-column
      result flow on mobile.

## Loading UX
- [x] Lightweight skeleton surfaces, not a full-screen spinner; the
      deterministic result stays visible while AI Explanation/Chart
      Review loads.

## Pre-commit self-review (per the task's own §69)
- [x] A. No market/AI call before Analyze is pressed.
- [x] B. Analyze creates only the deterministic-analysis BFF request.
- [x] C. AI Explanation requires an explicit click.
- [x] D. Chart AI requires an explicit upload + click.
- [x] E. No production mock fallback exists anywhere in the frontend.
- [x] F. An unavailable `ReferenceQuote` never becomes a fake entry.
- [x] G. Signal Strength is never displayed as confidence.
- [x] H. AI Explanation stays visually below the deterministic sections.
- [x] I. The Explanation-returned analysis replaces the earlier
      snapshot, proven end-to-end.
- [x] J. Chart-extracted values never overwrite the authoritative
      snapshot.
- [x] K. Chart MATCH + a warning is never described as "fully
      verified".
- [x] L. Changing symbol during an in-flight request cannot show the
      old result.
- [x] M. Mobile (320px/375px) has no horizontal overflow.
- [x] N. The keyboard flow (Tab through selectors/Analyze, Enter to
      submit, result focus) works.
- [x] O. The app builds with no `GEMINI_API_KEY` set (verified
      directly).
- [x] P. The browser never receives `VSIGNAL_ENGINE_BASE_URL` (verified
      directly in the built client bundle).

## Tests
- [x] Vitest: 88 tests across 9 files (contracts, format, copy
      regression, source boundaries, 3 BFF route suites, 2 full-page
      component suites).
- [x] Playwright E2E: 8 scenarios, all network mocked via `page.route`
      — no real FastAPI/Binance/Gemini call possible.
- [x] `pnpm lint`/`pnpm typecheck`/`pnpm build` all clean.
- [x] Full local validation green (see `docs/DECISIONS.md` D95 for the
      exact counts).

## Documentation
- [x] `docs/A4_PRODUCT_FRONTEND.md` created.
- [x] `CURRENT_PHASE.md`, `README.md`, `docs/ROADMAP.md`,
      `docs/DECISIONS.md` (new decision entry D95),
      `docs/PRODUCT_UX_CONTENT_GUIDE.md` updated to mark A4 =
      `REVIEW_PENDING`.
- [x] `prompts/OPTION_A_A4_PRODUCT_FRONTEND_PROMPT.md` saved.
- [x] Research status unchanged: R2C = `LOCKED / DO NOT RUN`; Phase 12B =
      `LOCKED / DO NOT RUN`; 2025 MODEL PERFORMANCE = `UNCONSUMED`; 2026
      EXTERNAL HOLDOUT = `UNTOUCHED`.

## Git
- [x] One implementation/hardening commit directly on top of
      `fa6830a5dedc6c030731dc8e39570d029b7b7788`.
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified — see `docs/DECISIONS.md` D95 for the run URL/result.
- [x] `A4` marked `REVIEW_PENDING` — **not** accepted by this task.

## D96 — external-review hardening addendum (this task, on top of D95)

Starting reviewed HEAD for this addendum:
`195c8843df4d4b1229e15f0c9106ebb069f292b2` (A4 D95 implementation,
`REVIEW_PENDING`). **Status remains REVIEW_PENDING — this task hardens
D95, it does not accept A4.**

- [x] Finding 1 (P1): `callEngine(...)` now requires a route-specific
      `timeoutMs` — no shared default.
      `ANALYSIS_BFF_TIMEOUT_MS=30_000`/`EXPLANATION_BFF_TIMEOUT_MS=60_000`/
      `CHART_REVIEW_BFF_TIMEOUT_MS=45_000` frozen. Proven with fake-timer
      Vitest tests (`tests/unit/bff-timeouts.test.ts`) that a delayed
      backend `TIMEOUT` payload within each route's ceiling reaches the
      browser as HTTP 200 with deterministic/authoritative data intact,
      and that exceeding the ceiling still produces a sanitized
      `ENGINE_UPSTREAM_TIMEOUT`/504 with no raw upstream data/URL
      leaked. A1/A2 timeout values, retry policy, and engine code
      untouched; no frontend retries added.
- [x] Finding 2 (P1/P2): `ChartReviewResultView.tsx` now renders
      `visible_price_levels`, `support_candidates`,
      `resistance_candidates`, `visible_indicators`, and `annotations`
      when non-empty, using the existing Decimal formatter for the
      three Decimal-array fields — proven via a full-extraction fixture
      (`buildChartReviewFullExtractionFixture`), a component test
      (`tests/unit/chartReviewPage.test.tsx`) proving every group
      renders and empty arrays fabricate no rows, and a Playwright E2E
      spec proving authoritative -> reconciliation -> extraction DOM
      order and that an extracted support/resistance value never
      appears in the authoritative section.
- [x] Finding 3 (P2): `resolveEngineBaseUrl()` fails closed — missing
      or blank `VSIGNAL_ENGINE_BASE_URL` under `NODE_ENV==="production"`
      throws before any `fetch()` call, verified by
      `tests/unit/bff-production-config.test.ts` (zero fetch calls, no
      localhost/env-var-name leak in the response). Dev/test default
      unchanged. `pnpm build` verified green with no
      `VSIGNAL_ENGINE_BASE_URL` set. `process.env` stubbed/restored per
      test (`vi.stubEnv`/`vi.unstubAllEnvs` for `NODE_ENV`, manual
      save/restore for `VSIGNAL_ENGINE_BASE_URL`).
- [x] Finding 4 (test-integrity, P2): `playwright.config.ts`'s
      `reuseExistingServer` set to `false` unconditionally. Port 3155
      unchanged. `tests/e2e/identity.spec.ts` added, asserting the page
      title, the Analysis-workbench "Analisis Sekarang" control, and the
      absence of any "smartin" text — directly motivated by this
      session's real Browser-pane preview contamination incident (see
      `docs/DECISIONS.md` D96).
- [x] No regression in same-origin BFF boundary, Decimal-as-string
      discipline, race-safe request cancellation, risk semantics,
      mandatory disclosures, or "no production mocks" — verified by the
      88 pre-existing D95 tests continuing to pass unchanged.
- [x] Full validation: `pnpm lint`/`pnpm typecheck`/`pnpm test:run`
      (101 tests, 11 files)/`pnpm build`/`pnpm test:e2e` (10 scenarios)
      all clean, run from `apps/web`.
- [x] Zero executable change under `services/engine/app/`,
      `services/engine/tests/`, `services/engine/research/` — verified
      via empty `git diff` against `195c8843df4d4b1229e15f0c9106ebb069f292b2`.
- [x] `docs/DECISIONS.md` D96 entry added (D95's historical evidence not
      rewritten); `docs/A4_PRODUCT_FRONTEND.md` updated; this checklist
      addendum added; `CURRENT_PHASE.md` updated.
- [x] One hardening commit on top of
      `195c8843df4d4b1229e15f0c9106ebb069f292b2`, pushed to
      `origin/main`.
- [x] `A4` remains `REVIEW_PENDING` — **not** accepted by this task.

## D97 — end-to-end BFF transport deadline hardening addendum (this task, on top of D96)

Starting reviewed HEAD for this addendum:
`c38801e89f6219e44b80a0cc3e6dd8805035f727` (A4 D96 hardening,
`REVIEW_PENDING`). **Status remained REVIEW_PENDING at the time — this
task hardened D96 further, it did not accept A4.**

- [x] Closed the remaining transport-deadline gap: `callEngine()`'s
      safety-ceiling timer was cleared right after `fetch()` resolved,
      before `response.text()` consumed the body — a server returning
      headers promptly and then stalling the body could hang past the
      route's ceiling. Fixed by keeping the timer active through both
      `fetch()` and body consumption, clearing only once both settle.
- [x] Proof: a new `stalledBodyFetchMock` in
      `tests/unit/bff-timeouts.test.ts` (headers resolve immediately,
      body stalls via a `ReadableStream` that errors on abort) — 4 new
      tests proving Explanation/Chart Review/Analysis body stalls past
      each ceiling produce a sanitized `ENGINE_UPSTREAM_TIMEOUT`/504,
      and an Analysis body completing within 30s still returns 200.
      Verified empirically that the 3 stall-past-ceiling tests **fail
      against the pre-D97 code** (200 instead of 504), proving they
      exercise the real gap.
- [x] All D96 timeout tests preserved and passing unchanged; ceilings
      (30s/60s/45s), retry policy, and production fail-closed behavior
      unaffected.
- [x] Full validation: `pnpm lint`/`pnpm typecheck`/`pnpm test:run`
      (105 tests, 11 files)/`pnpm build`/`pnpm test:e2e` (10 scenarios)
      all clean, run from `apps/web`.
- [x] Zero executable change under `services/engine/` — verified via
      empty `git diff` against `c38801e89f6219e44b80a0cc3e6dd8805035f727`.
      Executable scope limited to exactly
      `apps/web/lib/server/engineFetch.ts` and
      `apps/web/tests/unit/bff-timeouts.test.ts`.
- [x] `docs/DECISIONS.md` D97 entry added (D95/D96 historical evidence
      not rewritten); `docs/A4_PRODUCT_FRONTEND.md` updated.
- [x] One hardening commit
      (`0333c5f7fd42cc9ac363847b4ece925c72baca4d`) on top of
      `c38801e89f6219e44b80a0cc3e6dd8805035f727`, pushed to
      `origin/main`.
- [x] `A4` remained `REVIEW_PENDING` — **not** accepted by that task.

## External-review acceptance (D98)

External review of A4's full implementation history has completed.
**Result: ACCEPTED.**

- Implementation: `195c8843df4d4b1229e15f0c9106ebb069f292b2`
  (D95 — `feat: build decision-support frontend`).
- D96: `c38801e89f6219e44b80a0cc3e6dd8805035f727`
  (`fix: harden frontend integration boundaries`).
- D97: `0333c5f7fd42cc9ac363847b4ece925c72baca4d`
  (`fix: bound complete BFF response lifecycle`).
- Final CI: [35508560212](https://github.com/Viqahh/VSignal/actions/runs/35508560212)
  at head `0333c5f7fd42cc9ac363847b4ece925c72baca4d` — `web` = success,
  `engine` = success (105 Vitest tests, 10 Playwright scenarios, 1864
  engine tests passed).
- Result: **ACCEPTED**.

This acceptance covers exactly the surface exercised by the D95/D96/D97
automated evidence above: the Analysis workbench, AI Explanation,
Chart Review, the same-origin BFF trust boundary, Zod runtime
validation, Decimal-as-string preservation, `no-store` cache
discipline, request/state race safety, risk semantics, production
fail-closed engine configuration, finite end-to-end BFF transport
deadlines, and Playwright server isolation. It does **not** claim that
authentication/session, tenant isolation, persisted history/journal,
a scanner/watchlist, or any production deployment/hardening concern
(HTTPS, rate limiting, abuse controls, AI/market-data SLOs,
concurrency/load capacity) were tested or implemented — those remain
A5-A7 scope and were not touched by this acceptance closeout.
