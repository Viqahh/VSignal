# A10B2B2A — Operator Runner + Live Preflight Review Checklist (D149, accepted D150)

**Status: `DONE / ACCEPTED` (D150).**

**Final external review: PASS · P0 = 0 · P1 = 0 · P2 = 0.**

*At this acceptance (D150), A10B2B2B was `UNLOCKED / NEXT` and had not
started. **D151 has since materialized the real dataset** — see
`reviews/OPTION_A_A10B2B2B_MATERIALIZATION_REVIEW_CHECKLIST.md`.*

D149 was an implementation submission, not acceptance; until D150 this
slice was `LIVE PREFLIGHT COMPLETE / EXTERNAL_REVIEW_PENDING` with its
final acceptance gate unchecked and A10B2B2B locked. **D150 completed
that gate.** Those earlier states are history, preserved below.

**No full dataset materialization occurred during D149 or D150.** The only
live call in either task was D149's single Binance Spot historical-klines
request covering five minutes of 2022 data, which persisted nothing. At
D150 no production dataset existed, no production dataset hash existed and
none of the 28 production series had been materialized; **D151 has since
materialized all 28 series**. No replay has run and no historical
performance result has been generated in any of these tasks.

Accepted head `674d2230c8a7ebc97e94794a2d3054cbdc979ef3` (D149), with CI
run `35744715400` `completed`/`success` on both `engine` and `web` for
exactly that SHA as the acceptance gate.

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

## External review of the D149 implementation — CONFIRMED

### Root safety
- [x] `--root` is required on every root command with **no default**, and
      the repository root and everything beneath it are genuinely refused.
- [x] The recommended external location resolves outside this checkout.
- [x] A pre-existing root is adopted only when empty or already carrying
      `snapshot.json`; an unrelated non-empty directory is refused.
- [x] No `--force`, no destructive reset, no deletion path exists.

### Orchestration and trust boundaries
- [x] `materialize` calls the accepted `acquire_production_dataset` and
      then the accepted `verify_persisted_dataset`, in that order, and
      computes no metric of its own.
- [x] `verify` calls only the accepted two-pass verifier and never
      constructs a provider or repairs data.
- [x] `status` is operational only: it labels itself, never verifies, and
      cannot infer dataset validity, hash, gap correctness or
      performance.
- [x] The accepted `acquire_production_dataset` signature was not reopened
      for progress callbacks, and the operator owns no second resume
      implementation.
- [x] `KeyboardInterrupt` is not caught, so an interrupted run cannot read
      as success.

### Live preflight
- [x] Exactly one HTTP request, to the configured base URL, with no second
      hardcoded production URL anywhere in the script.
- [x] No API key, account, futures, order or WebSocket endpoint is used or
      required. The configuration surface is Pydantic `BaseSettings`, so it
      *does* load from the environment and `.env` as normal; confirm the
      narrower claim — the operator never manually opens or dumps `.env`,
      never prints environment variables, database URLs, API keys, cookies
      or auth headers, and displays only the public Binance base URL.
- [x] The requested range sits inside the frozen window and is far below
      the 1000-row page cap.
- [x] Rows are validated through the accepted `parse_kline_row` and
      `validate_candle`, plus provider/market, symbol/timeframe,
      containment, closed-ness and ascending-unique checks.
- [x] Preflight persists nothing and creates no `snapshot.json`,
      `state.json`, `candles.ndjson` or `manifest.json`.
- [x] Output carries no secret, header, key or connection string.

### Scope and claims
- [x] The accepted A10B2B1 and A10B2A contracts are unchanged.
- [x] The frozen dataset contract — `historical-dataset-v0.1`, the
      2022–2024 window, the 28 canonical series,
      `BINANCE_SPOT_PUBLIC_KLINES`, `BINANCE`/`CRYPTO` — is untouched.
- [x] Offline tests make zero network calls.
- [x] No documentation implies a dataset, hash, replay or performance
      result exists.

## Final acceptance gate — COMPLETE (D150)

Independent external review of D149 returned **PASS**, **P0 = 0 · P1 = 0 ·
P2 = 0**. No additional runtime hardening is required.

- [x] *(external review)* Independent read of the operator script against
      the accepted A10B2B1 boundaries.
- [x] *(external review)* Independent confirmation of root safety and of
      the status-versus-verification distinction.
- [x] *(external review)* Independent confirmation that the live preflight
      was a single request that persisted nothing.
- [x] *(external review)* **Final result: PASS — P0 = 0, P1 = 0, P2 = 0.**
- [x] *(product owner)* **A10B2B2A = `DONE / ACCEPTED`**, and **A10B2B2B
      (the real multi-million-candle materialization run) is now
      `UNLOCKED / NEXT`** — not started.

## What the live preflight does and does not prove

Stated precisely, because a single request is easy to over-read.

**It proves**: this operator's local environment could reach the accepted
Binance Spot historical-klines endpoint at that moment, and the five rows
that came back satisfied the accepted parser and validator boundary.

**It does not prove**: that the full 2022–2024 dataset exists locally;
that all 28 series will download successfully; anything about
uninterrupted Binance availability; dataset completeness; a production
dataset hash; replay correctness; or historical performance. **A
one-request preflight is not a provider SLA**, and the five returned rows
are disposable connectivity evidence, not the production dataset.

## Frozen accepted contracts

**Operator surface** — `preflight`, `materialize --root`,
`verify --root`, `status --root`. No implicit command, no default dataset
root, no `--force`, no destructive reset.

**Root safety** — the root is explicitly supplied and must resolve outside
the repository: the repository root and every descendant are rejected; an
external path is accepted; an unrelated non-empty external directory with
no `snapshot.json` is rejected; an empty external directory and an
existing resumable A10 snapshot root are allowed. Recommended real-run
root is `../VSignal-data/a10/historical-dataset-v0.1`. *(No production
dataset root existed at D150; **D151 created and populated one** at that
recommended external location.)*

**Materialization** — `materialize` does exactly the accepted
`acquire_production_dataset(...)` then the accepted
`verify_persisted_dataset(...)`. It owns no dataset, pagination,
checkpoint, gap or hash semantics, and no replay, TP/SL outcome, win rate,
Signal Coverage, performance or accuracy computation. The accepted
A10B2B1 layer remains authoritative.

**verify vs status** — `verify` performs the accepted two-pass persisted
verification, makes no Binance fetch, and can produce trusted
`HistoricalDatasetManifest` evidence only through the accepted sealed
path. `status` reads operational checkpoint and file metadata only, labels
itself **OPERATIONAL STATUS — NOT DATASET VERIFICATION**, may show
progress counts and bytes, and never establishes validity, hash, gap
correctness or performance.

**Interruption and resume** — `KeyboardInterrupt` is not converted into
success. An interrupted real materialization leaves the accepted A10B2B1
durable checkpoint as the recovery boundary, and re-running the same
`materialize --root` against the same external root uses the accepted
resume behaviour. The operator owns no second resume implementation.
