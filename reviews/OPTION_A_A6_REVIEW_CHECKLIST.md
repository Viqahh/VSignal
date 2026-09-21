# Option A / A6 Review Checklist — Daily Market Scanner / Watchlist

Starting reviewed HEAD: `1d1070b785497506847c6d4a7e098261dfe02bb5` (A5
externally accepted, D102). **Status: DONE / ACCEPTED (D105).**

## Non-overlap discipline
- [x] A6 owns only: scanner domain (`app/scanner/`), scanner HTTP
      endpoint (`app/api/scanner.py`/`scanner_service.py`), same-origin
      scanner BFF (`app/api/scanner/route.ts`), `/scanner` frontend,
      scanner UI filtering/display, Scanner nav activation.
- [x] A3 (authoritative market acquisition, features, Technical Bias,
      Signal Strength, Risk Scenario, individual Analysis) untouched.
- [x] A4 (Analysis page, Chart Review page, existing frontend/BFF
      foundation) untouched.
- [x] A5 (saved History, historical artifact capture, journal,
      anonymous session, PostgreSQL persistence) untouched — no
      `SCANNER` added to `HistoryArtifactType`, no `history_entries`/
      `history_note_revisions`/`0003_a5_history_journal.py` change.
- [x] A7 scope (real auth/accounts, tenant identity, production
      scheduling/cron/workers, background scanner jobs, push
      notifications, publication jobs, operational dedup, rate
      limiting, production caching, SLOs, provider failover,
      monitoring, deployment, HTTPS/load/concurrency hardening) not
      started.

## Deliberate v0.1 rescope
- [x] No cron/APScheduler/Celery/Redis/Kafka/background daemon/Next.js
      cron endpoint/Vercel cron config/GitHub Actions schedule/server
      startup scheduler/scanner-publication DB table added.
- [x] `DailyScannerService` designed so a future A7 scheduler can call
      it directly without rewriting scanner logic.
- [x] No Add/Remove Watchlist, favorite/star persistence, watchlist
      database/`localStorage`, custom symbol list, or per-user
      watchlist added. "Watchlist" = the fixed four-symbol universe.

## Scope discipline
- [x] Zero diff against starting HEAD for `services/engine/app/
      persistence/`, `app/features/`, `app/signals/`, `app/risk/`,
      `app/market_data/`, `app/reference_quotes/`, `app/analysis/`,
      `app/explanations/`, `app/chart_review/`, `app/history/`.
- [x] Zero diff for `services/engine/alembic/` and
      `services/engine/research/` — no new migration, no guard scope
      change (existing guards ran unchanged and green).
- [x] `pyproject.toml` change limited to adding `app.scanner` to the
      package list.
- [x] Frontend scope limited to: `app/scanner/page.tsx`, `app/api/
      scanner/route.ts`, `components/scanner/*`, `lib/contracts/
      scanner.ts`, `lib/api/client.ts` (added `runScanner`),
      `lib/server/engineFetch.ts` (added `SCANNER_BFF_TIMEOUT_MS`),
      `components/app-shell/AppShell.tsx` (nav activation),
      `lib/product/constants.ts`/`disclosures.ts`/`copy.ts` (reused/
      extended), plus scanner tests. No unrelated Analysis/History/
      Chart page rewritten.

## Scanner domain
- [x] `SCANNER_VERSION = "daily-scanner-v0.1"`, carried in every public
      result; distinct from strategy/predictive-model/probability
      version.
- [x] Fixed four-symbol canonical universe
      (`BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`), explicit tuple order,
      each member asserted against `app.market_data.symbols.
      SUPPORTED_SYMBOLS` at import time.
- [x] Exactly one timeframe scanned per request (never 4×3=12
      analyses); `M15`/`H1`/`H4` via the existing canonical validator.
- [x] Exactly the four frozen v0.1 conditions
      (`TECHNICAL_BIAS_BUY`/`TECHNICAL_BIAS_SELL`/`BREAKOUT_HIGH20`/
      `BREAKDOWN_LOW20`), derived only from already-emitted A3A facts —
      no new score/weight/ranking.
- [x] No invented ADX/volatility/change-window threshold; `RSI14`/
      `ADX14` displayed as context only, never a match condition; no
      R2B/research import into `app/scanner`.
- [x] `qualifies` = "at least one condition matched," never a
      trade-quality/recommendation claim; `NO_TRADE` + breakout/
      breakdown still qualifies without inferring a direction.
- [x] All four canonical markets always returned, never only
      qualifying ones.

## Scanner orchestration
- [x] Reuses the accepted `AnalysisHttpService` per symbol — no
      candle/feature/signal/risk reimplementation.
- [x] `quote_service` always explicitly `None` — zero `ReferenceQuote`/
      Binance-last-trade calls, proven by a structural spy test on
      every `AnalysisHttpService` construction.
- [x] Server clock called exactly once per scan; every symbol's
      analysis shares the same `scan_reference_time` via a frozen
      wrapper clock.
- [x] Four symbols scanned sequentially inside one worker thread — no
      async fanout, no per-symbol thread pool, no per-symbol provider
      client.
- [x] `GET /api/v1/scanner` is `async def`; the whole synchronous
      `DailyScannerService.scan()` call is offloaded via
      `starlette.concurrency.run_in_threadpool` — proven by a
      structural spy test and a deterministic (non-sleep)
      `threading.Event`-based concurrency test showing an unrelated
      concurrent `/health` request completes promptly while a scan is
      deliberately blocked; both verified to fail against a route that
      calls `service.scan()` directly.
- [x] One market's failure degrades only that item to `UNAVAILABLE`
      with a fixed sanitized reason — never a raw exception/provider
      body/URL/stack trace; the whole scan still returns `200`.
- [x] All-four-unavailable still returns `200` with
      `available_markets = 0` — a valid result, no fabricated data.
- [x] No scanner table/migration/`DATABASE_URL` dependency — proven
      with `DATABASE_URL` unset.

## HTTP contract
- [x] `GET /api/v1/scanner?timeframe=H1` accepts only `timeframe`; an
      invalid/missing timeframe is rejected before any provider/network
      call; a `symbols=`/`markets=`/`universe=` query parameter has no
      effect on which markets are scanned.
- [x] Response contract invariants hold: `total_markets == 4`,
      `available_markets + unavailable_markets == 4`,
      `qualifying_markets` matches the actual qualifying count, item
      order is exactly canonical.
- [x] No confidence/probability/`reference_entry`/stop/target/AI field
      anywhere in the public contract.
- [x] No raw diagnostic ever leaks in an error response.

## Same-origin BFF
- [x] `GET /api/scanner` forwards only `timeframe`, validated against
      the same `M15`/`H1`/`H4` contract before any upstream fetch; a
      `symbols`/`confidence`/`min_score`/`sort`/`provider`/
      `current_price` spoof parameter is never forwarded.
- [x] `cache: "no-store"` upstream, `Cache-Control: no-store` to the
      browser — no scanner caching introduced.
- [x] `SCANNER_BFF_TIMEOUT_MS = 60_000` reuses the accepted D97
      `callEngine()` complete fetch+body lifecycle — no alternative
      fetch helper.
- [x] Strict Zod response validation (`lib/contracts/scanner.ts`,
      `.strict()`), mirroring the engine contract field-for-field.
- [x] The browser never learns `VSIGNAL_ENGINE_BASE_URL`; the scanner
      route never touches the A5 History session cookie.

## Frontend
- [x] `/scanner` renders "Daily Market Scanner" (with "Scanner Pasar
      Harian" Indonesian subtitle); `Scanner` navigation activated
      (desktop + mobile), replacing the disabled placeholder — no other
      nav restructuring.
- [x] No scan on initial mount; the user must press `Jalankan Scanner`;
      no `setInterval`/polling/auto-refresh timer anywhere in A6.
- [x] Race-safe: monotonic request ID + `AbortController` exactly like
      `useAnalysisWorkflow`; changing timeframe aborts the in-flight
      request and clears the incompatible result; a stale response can
      never overwrite a newer one — verified to fail when the
      request-ID guard is removed.
- [x] A rescan replaces the entire snapshot only after success; no
      partial merge between two scan generations; all summary counts
      derive from the same result instance.
- [x] All four canonical cards always render, in canonical order —
      never sorted by Signal Strength/Technical Score/BUY-first/
      condition count.
- [x] Optional client-side display filter never triggers another
      backend scan and is never persisted.
- [x] Mandatory scanner disclosure renders unconditionally with every
      result — never tooltip/modal-only.
- [x] No automatic per-card `/api/analysis` drill-down after a scan
      (no N+1 browser network pattern); no "Simpan ke Riwayat" on the
      scanner page.
- [x] Accessibility: one h1, labeled timeframe control, keyboard-
      accessible button, `aria-busy`/`aria-live` on the result region,
      Technical Bias never color-only, unavailable cards readable
      without color. Responsive at 320/375/768/1024/1440, no horizontal
      overflow, single-column mobile cards.

## Copy regression
- [x] No forbidden affirmative label (`Signal Harian`/`Signal Feed`/
      `Profitable Signal`/`High Confidence`/`Confidence`/`Win
      Probability`/`Probability of Profit`/`Best Trade`/`Guaranteed`)
      anywhere in scanner source — verified by the existing whole-tree
      `copyRegression.test.ts` guard, extended with these labels.
- [x] The required negative disclosure ("bukan sinyal yang tervalidasi")
      is explicitly exempted from the naive word-ban and asserted
      present.

## Network/coupling boundaries
- [x] Zero `ReferenceQuoteService.fetch_reference_quote` calls (scanner
      structural test).
- [x] Zero Gemini provider construction; browser `/scanner` never calls
      `/api/explanations`/`/api/chart-review` (Playwright Scenario 6).
- [x] Zero History DB calls; no `app.history`/`app.persistence` import
      in scanner domain/API modules (structural AST-based test,
      mirroring A3B1/A3B2's own `test_no_forbidden_imports_in_
      analysis_api_modules`/`test_no_persistence_import_by_full_
      module_path`).
- [x] Opening `/scanner` makes zero requests to `/api/history` and
      needs no `vsignal_history_session` cookie.

## Tests
- [x] Engine: `tests/scanner/test_engine.py` (15 pure condition tests),
      `tests/api/test_scanner.py` (26 service/HTTP/structural/
      concurrency tests) — 41 new, all offline.
- [x] `tests/test_historical_guard_scope.py` unchanged and green — no
      guard scope loosening was required or performed.
- [x] Full engine `pytest -q` — **2024 passed** (was 1983), 0 failed,
      33 warnings, against a real disposable PostgreSQL 16 container.
- [x] Web: `tests/unit/scanner-contracts.test.ts` (14),
      `tests/unit/bff-scanner.test.ts` (14),
      `tests/unit/scannerPage.test.tsx` (13, race-safety test verified
      to fail when the request-ID guard is removed), plus 5 new
      `copyRegression.test.ts` cases — `pnpm test:run` **230 passed**
      (19 files, was 184).
- [x] 6 new Playwright scenarios in `tests/e2e/scanner.spec.ts` — full
      suite **21 passed** (was 15).
- [x] `pnpm lint`/`pnpm typecheck`/`pnpm build` all clean.
- [x] No live Binance/Gemini request anywhere in A6.

## Git
- [x] One implementation + self-hardening commit directly on
      `1d1070b785497506847c6d4a7e098261dfe02bb5`.
- [x] Pushed to `origin/main`, no amend, no force push.
- [x] CI verified — see `docs/DECISIONS.md` D103 for the run URL/result.
- [x] `A6` marked `REVIEW_PENDING` — **not** accepted by this task.

## D104 external-review hardening (findings 1–2)

A second external review found the accepted response contract validated
only plausible primitive types (not full semantic invariants) and that
breakout/breakdown state was only indirectly visible. Both fixed in one
consolidated hardening commit. See `docs/DECISIONS.md` D104 and
`docs/A6_DAILY_SCANNER.md`'s "D104" section for full detail.

- [x] **Finding 1** — `app/scanner/models.py`'s `ScannerItem`/
      `DailyScannerResult` now use `@model_validator`s enforcing: exact
      `Literal` symbol/timeframe enums; `AVAILABLE` field-presence and
      `UNAVAILABLE` field-absence invariants; condition/qualification
      consistency against the frozen v0.1 mapping; exact canonical
      universe/item order; every item's `timeframe` matching the
      result's own; and exact count consistency
      (`total_markets`/`available_markets`/`unavailable_markets`/
      `qualifying_markets`). Both models are `extra="forbid"`. No
      scanner calculation was duplicated or altered — the real builder
      already produced valid objects (all 76 pre-existing scanner
      service/API/domain tests pass unchanged).
      `apps/web/lib/contracts/scanner.ts` mirrors every invariant via
      Zod `.superRefine()`; a semantically malformed (HTTP 200,
      structurally-JSON) upstream response is rejected and mapped to a
      sanitized `502 ENGINE_UPSTREAM_ERROR`, never forwarded. Tests:
      `tests/scanner/test_model_invariants.py` (+35, engine),
      `tests/unit/scanner-contracts.test.ts` (+25),
      `tests/unit/bff-scanner.test.ts` (+5) — every new test proves both
      that a genuinely valid object still passes and that each listed
      contradiction is rejected.
- [x] **Finding 2** — `ScannerMarketCard.tsx` now renders explicit
      "Breakout 20-bar" / "Breakdown 20-bar" facts (`Terdeteksi`/`Tidak
      terdeteksi`) for every `AVAILABLE` card, alongside the unchanged
      matched-condition tags — a `false` state is no longer silently
      absent. Factual state display only, no recommendation/ranking
      language. Tests: `tests/unit/scannerPage.test.tsx` (+4, covering
      true/false for both breakout and breakdown, a `NO_TRADE` market,
      and absence of recommendation wording); the existing Playwright
      Scenario 1 extended to assert the visible state at browser level.
- [x] Every new/modified test verified to fail against the pre-D104
      code and pass against the fix.
- [x] Zero diff against the D103 head for the full frozen scope
      (`app/analysis/`, `app/features/`, `app/signals/`, `app/risk/`,
      `app/market_data/`, `app/reference_quotes/`, `app/explanations/`,
      `app/chart_review/`, `app/history/`, `app/persistence/`,
      `alembic/`, `research/`); `app/api/scanner_service.py` untouched
      (no builder defect was found).
- [x] No A7 capability introduced (no scheduler, personalized
      watchlist, persistence, auth, caching, rate limiting, monitoring,
      or deployment work).
- [x] One consolidated hardening commit directly on
      `9c392fde73ad846fa9084e09ab5062069f4af9af`
      (`fix: harden scanner response contract`), pushed to
      `origin/main`; CI green on both `engine` and `web` jobs — see
      `docs/DECISIONS.md` D104 for the run URL/result.
- [x] `A6` remains `REVIEW_PENDING` — **no acceptance decision was made
      in this hardening task.**

## D105 — external-review acceptance evidence

Final external review of the full A6 implementation history completed
with result **PASS**. No remaining P0/P1/P2 A6 acceptance blocker was
found after D104. **A6 (Daily Market Scanner / Watchlist) is `DONE /
ACCEPTED`.**

- [x] **D103** implementation:
      `9c392fde73ad846fa9084e09ab5062069f4af9af`.
- [x] **D104** external-review hardening (response-contract semantic
      invariants + visible breakout/breakdown state):
      `dd9f00bf381466bb40ea6381aeaf001a732db219`.
- [x] Final CI: run `35533901803` — `engine` = success, `web` = success.
- [x] Final engine: 2059 passed, 33 warnings, 0 failed (real disposable
      PostgreSQL 16); scanner-focused: 50 domain tests, 26 API tests, 14
      historical-guard tests. Final web: 264 Vitest passed (19 files),
      21 Playwright passed, lint/typecheck/build all clean.
- [x] No live Binance request. No live Gemini request, in D103, D104,
      or this acceptance closeout.
- [x] This acceptance task itself is docs/status-only: zero diff under
      `services/engine/app/`, `services/engine/tests/`,
      `services/engine/research/`, `services/engine/alembic/`,
      `apps/web/app/`, `apps/web/components/`, `apps/web/lib/`,
      `apps/web/tests/`, and `.github/`.
- [x] **Result: ACCEPTED.**
- [x] Accepted meaning confirmed: fixed four-market on-demand scanner,
      deterministic A3 reuse, one shared `scan_reference_time`,
      per-market failure degradation, frozen explicit condition mapping,
      mechanically validated response semantics at both engine and BFF
      boundaries, visible true/false breakout/breakdown state, no
      recommendation/confidence semantics, race-safe manual-trigger
      frontend, full offline CI green.
- [x] Explicitly does NOT prove: scanner profitability, predictive
      edge, scheduled operation, notification delivery, personalized
      watchlists, production scalability/reliability/SLO, or
      authenticated multi-user operation.
- [x] Validation-vs-business-logic distinction recorded: the D104
      Pydantic/Zod condition mirrors validate internal consistency of
      already-produced scanner artifacts only — the one accepted
      scanner calculation remains `app.scanner.engine`/
      `app.api.scanner_service`; D104 did not create a second scanner
      calculation or recommendation engine.
- [x] A5 non-overlap confirmed: no History capture token, no
      `HistoryArtifactType` change, no `history_entries`/
      `history_note_revisions` write, no "Simpan ke Riwayat" for scanner
      results.
- [x] A7 non-overlap confirmed: no auth, no scheduler/background job,
      no personalized watchlist, no persistence, no caching/rate
      limiting, no monitoring/deployment work — all remain A7 or later
      separately-approved scope.
- [x] Accepting A6 unlocks **A7 (Production Hardening) —
      `UNLOCKED / NEXT`** (not implemented in this task).
