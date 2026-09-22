# A10B2B2A — Operator Runner + Live Preflight Review Checklist (D149)

**D149 is an implementation submission, NOT acceptance.** A10B2B2A is
`LIVE PREFLIGHT COMPLETE / EXTERNAL_REVIEW_PENDING`. The final acceptance
gate at the end is deliberately left unchecked, and **A10B2B2B (full
production dataset materialization) stays LOCKED until it is checked.**

Reference: `docs/A10B2B2_REAL_DATASET_MATERIALIZATION.md`.

## D149 submission — author-completed

- [x] Hard start gate verified: clean tree, HEAD exactly
      `e89f4703ee4dbeba7878eb7d8162f9759d69c92f`, CI run `35738812438`
      `completed`/`success` on both `engine` and `web`.
- [x] **The full dataset was NOT materialized.** `materialize` was never
      invoked, `acquire_production_dataset` was never called against the
      live provider, and no dataset root was created.
- [x] **Exactly one** live Binance Spot historical-klines request, through
      `settings.binance_base_url`. Alpha Vantage = 0, Gemini = 0,
      Vercel = 0. No second request "for confidence".
- [x] Preflight PASS: 5 rows, parser OK, `validate_candle` OK, all rows
      inside the requested half-open range, all closed, ascending and
      unique — and **no dataset file created**.
- [x] One thin operator script and one offline test module are the only
      executable additions. `services/engine/app/historical_evaluation/`,
      `app/market_data/`, `app/trading_modes/`, `app/backtest/`,
      `tests/backtest/`, `research/` and `apps/web/` are byte-identical
      to the starting SHA.
- [x] No correctness blocker was discovered in the accepted A10B2B1
      foundation, so none was "quietly fixed" here.
- [x] `ruff check .` clean; `tests/historical_evaluation` **437 passed**;
      `test_historical_guard_scope` **14 passed**; full engine **2846
      passed / 151 skipped / 0 failed**.
- [x] Four deliberate breakages confirmed the new tests bite — removing
      repository-root safety (1 failure), making `status` verify (2),
      skipping preflight candle validation (1), and allowing `materialize`
      without an explicit root (3) — all restored.

## Required external review

### Root safety
- [ ] `--root` is required on every root command with **no default**, and
      the repository root and everything beneath it are genuinely refused.
- [ ] The recommended external location resolves outside this checkout.
- [ ] A pre-existing root is adopted only when empty or already carrying
      `snapshot.json`; an unrelated non-empty directory is refused.
- [ ] No `--force`, no destructive reset, no deletion path exists.

### Orchestration and trust boundaries
- [ ] `materialize` calls the accepted `acquire_production_dataset` and
      then the accepted `verify_persisted_dataset`, in that order, and
      computes no metric of its own.
- [ ] `verify` calls only the accepted two-pass verifier and never
      constructs a provider or repairs data.
- [ ] `status` is operational only: it labels itself, never verifies, and
      cannot infer dataset validity, hash, gap correctness or
      performance.
- [ ] The accepted `acquire_production_dataset` signature was not reopened
      for progress callbacks, and the operator owns no second resume
      implementation.
- [ ] `KeyboardInterrupt` is not caught, so an interrupted run cannot read
      as success.

### Live preflight
- [ ] Exactly one HTTP request, to the configured base URL, with no second
      hardcoded production URL anywhere in the script.
- [ ] No API key, account, futures, order or WebSocket endpoint is used or
      required; no `.env` or environment variable is read or printed.
- [ ] The requested range sits inside the frozen window and is far below
      the 1000-row page cap.
- [ ] Rows are validated through the accepted `parse_kline_row` and
      `validate_candle`, plus provider/market, symbol/timeframe,
      containment, closed-ness and ascending-unique checks.
- [ ] Preflight persists nothing and creates no `snapshot.json`,
      `state.json`, `candles.ndjson` or `manifest.json`.
- [ ] Output carries no secret, header, key or connection string.

### Scope and claims
- [ ] The accepted A10B2B1 and A10B2A contracts are unchanged.
- [ ] The frozen dataset contract — `historical-dataset-v0.1`, the
      2022–2024 window, the 28 canonical series,
      `BINANCE_SPOT_PUBLIC_KLINES`, `BINANCE`/`CRYPTO` — is untouched.
- [ ] Offline tests make zero network calls.
- [ ] No documentation implies a dataset, hash, replay or performance
      result exists.

## Final acceptance gate — do NOT check until a genuine external review
## of this implementation has been performed

- [ ] *(external review)* Independent read of the operator script against
      the accepted A10B2B1 boundaries.
- [ ] *(external review)* Independent confirmation of root safety and of
      the status-versus-verification distinction.
- [ ] *(external review)* Independent confirmation that the live preflight
      was a single request that persisted nothing.
- [ ] *(external review)* Final PASS/FAIL with P0/P1/P2 counts.
- [ ] *(external review)* A10B2B2A may then be marked `DONE / ACCEPTED`,
      and **only then may A10B2B2B (the real multi-million-candle
      materialization run) be unlocked.**
