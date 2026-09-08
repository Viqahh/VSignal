# VSignal Testing Strategy

Full testing requirements are in
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §28. This file states
what is tested now and what is planned.

## Principles

- Tests check **behaviour and invariants**, not a mirror of the implementation.
- No test depends on a live external API; providers are exercised through
  recorded fixtures (from Phase 2).
- Numerical code is compared against independently verified reference values.
- Time-series evaluation never randomly shuffles observations.

## Current — Phase 1

| Area | Test | Location |
|---|---|---|
| Engine — health endpoint | `GET /health` returns `200` and the exact payload `{"status":"ok","service":"vsignal-engine"}`; response is identical across calls | `services/engine/tests/test_health.py` |
| Engine — configuration | `DATABASE_URL` defaults to `None`; `require_database_url()` raises `RuntimeError` when unset and returns the value from the environment when set | `services/engine/tests/test_config.py` |
| Engine — app import | `import app.main` succeeds | run in CI / dev (`python -c "import app.main"`) |
| Engine — symbol/timeframe validation | four supported symbols accepted, unsupported rejected; `M15`/`H1`/`H4` accepted, others rejected; exact `15m`/`1h`/`4h` mapping | `tests/market_data/test_symbols.py` |
| Engine — kline parsing | real-shape fixture parses; `Decimal` + UTC preserved; precision not lost to float; malformed row / bad decimal / bad timestamp / bool values rejected | `tests/market_data/test_parsing.py` |
| Engine — candle integrity | OHLC invariants (high/low vs open/close, high≥low), negative volume/quote_volume/trade_count, bad time ordering; sequence order, duplicates, gaps | `tests/market_data/test_validation.py` |
| Engine — closed-candle filter | historical closed retained, forming candle removed, boundary deterministic | `tests/market_data/test_closed_candle.py` |
| Engine — pagination | one page; multi-page with no duplicate boundary candle; sorted result; empty page / partial page / range completion termination; no-progress guard; hard page cap; non-integer open time rejected | `tests/market_data/test_pagination.py` |
| Engine — provider errors | timeout, connection error, `429`/`418`, `5xx`, unexpected status, non-JSON, non-array body; no retry on `429` | `tests/market_data/test_provider_errors.py` |
| Engine — market-data service | happy path normalization; exclusive-end/interval forwarded; unsupported symbol/timeframe; naive datetime; `start >= end`; oversized range rejected (not truncated); provider gap / broken OHLC rejected; forming candle excluded | `tests/market_data/test_service.py` |
| Engine — candle endpoint | success returns normalized candles (string decimals, no raw arrays); error → stable `{"detail":{"code","message"}}`, correct status, no stack trace; naive query param → 400; missing query param → 422; non-finite upstream number → 502 `MARKET_DATA_INVALID`, not 500 | `tests/market_data/test_api.py` |
| Engine — feature input/alignment | empty → `[]`; one row per candle; `open_time`/symbol/timeframe aligned; input not mutated; mixed symbol/timeframe, unclosed, duplicate, out-of-order, gap all rejected as `FeatureInputError`; non-finite Decimal (`NaN`/`sNaN`/`±Infinity`) and float-overflowing finite Decimal rejected as `FeatureInputError`; non-canonical (`"h1"`, `"btcusdt"`) and unsupported symbol/timeframe rejected as `FeatureInputError` | `tests/features/test_input.py` |
| Engine — feature causality | prefix invariance (rows `0..N-1` unchanged when `K` future candles appended); a huge current wick cannot move its own prior structure boundary | `tests/features/test_causality.py` |
| Engine — EMA / RSI / ATR / ADX | hand-computed seeds and recursion; constant-price / rising / falling / flat behaviour; frozen reference values; ADX first at index 26; bounds `[0,100]`; prefix invariance; a 30-bar non-trivial ADX **golden** sequence with independently-derived frozen `+DI14` / `-DI14` / first `ADX14` / subsequent `ADX14` values | `tests/features/test_ema.py`, `test_rsi.py`, `test_atr.py`, `test_adx.py` |
| Engine — Bollinger / volatility / structure / volume / returns | population std (`ddof=0`), 2σ, position 0.5 / >1 edge cases, width None on zero middle; return-vol population std, no annualization; structure excludes current, strict breakout `>`; volume z-score excludes current, None on zero std; returns 1/3/12 warm-up and zero-denominator; 24h mapping M15→96 / H1→24 / H4→6 | `tests/features/test_bollinger.py`, `test_structure.py`, `test_volume.py`, `test_returns.py` |
| Engine — feature readiness | earliest ready index is 99 (EMA100-bound) for each timeframe; `is_ready` never true while a required field is `None`; ready rows are all-finite; warm-up rows kept with `None` | `tests/features/test_readiness.py` |
| Engine — feature integration | Binance-shape rows → Phase 2 parse/validate → `Candle` sequence → `calculate_features`; aligned, finite once ready | `tests/features/test_integration.py` |
| Engine — signal input contract | `features-v0.1` required; wrong version, non-canonical/unsupported symbol & timeframe, ready row with `None`/`NaN`/`±Inf` scoring field, both breakout+breakdown true → `SignalInputError`; non-ready row → explicit `NO_TRADE` (not an error); `SignalDecision` frozen | `tests/signals/test_input.py` |
| Engine — score rules | trend full-stack `±3` with no partial double-count, partials `±2`, equality → 0; slope strict `>±0.0001`; RSI zones inclusive `55–70` / `30–45`; ADX inclusive `>=20` with EMA direction; breakout/breakdown; volume strict `>1.0` | `tests/signals/test_trend.py`, `test_slope.py`, `test_rsi.py`, `test_adx.py`, `test_breakout_volume.py` |
| Engine — RSI-extreme penalty & thresholds | `raw>0 & rsi>75 → −1`, `raw<0 & rsi<25 → +1`, exact 75/25 & raw 0 → no penalty, never flips past zero; thresholds applied to `technical_score` after penalty (`+4/−4` inclusive) | `tests/signals/test_rsi.py`, `test_thresholds.py` |
| Engine — signal strength & confidence | exact floor mapping `0,12,25,37,50,62,75,87,100` for `|score| 0..8` and symmetric negatives; `confidence` always `None`; non-ready → `signal_strength` / `confidence` `None` | `tests/signals/test_strength.py` |
| Engine — contribution audit | directional contributions sum to `raw_score`; incl. penalty sum to `technical_score`; deterministic order (trend→slope→RSI→ADX→breakout→volume→penalty); stable rule IDs; no zero-score, no duplicate contributions; explicit expected lists | `tests/signals/test_contributions.py` |
| Engine — NO_TRADE classes & symmetry | `FEATURES_NOT_READY` vs `SCORE_BELOW_BUY_SELL_THRESHOLD` (+ `RSI_EXTREME_REDUCED_CANDIDATE` when the penalty suppressed a raw candidate); paired long/short symmetry for every symmetric rule and the BUY/SELL threshold | `tests/signals/test_no_trade.py`, `test_symmetry.py` |
| Engine — strategy config | frozen `trend-baseline-v0.1` defaults; config immutable; §43 ordering invariants reject bad configs | `tests/signals/test_strategy_config.py` |
| Engine — signal integration & causality | Binance rows → Phase 2 → Phase 3 `FeatureRow` → `evaluate_signal`; aligned versions/`open_time`, valid direction, score/strength ranges, `confidence None`, deterministic repeat; **combined Phase 3 + Phase 4 prefix invariance** (row `N-1` decision identical for prefix `N` vs `N+K`) | `tests/signals/test_integration.py` |
| Engine — risk BUY / SELL math | hand-computed Decimal cases: ATR-minimum-dominated and structure-dominated; `structure_stop`, `minimum_stop`, `risk_distance`, `stop`, TP1/2/3, `rr` 2/3/4; distance form (`stop = entry ∓ risk_distance`) equals price form (`min`/`max` of the two stops); BUY↔SELL symmetry for mirrored inputs | `tests/risk/test_buy_math.py`, `test_sell_math.py` |
| Engine — structure buffer | BUY `structure_stop == structure_low20 − 0.25·ATR`; SELL `+ 0.25·ATR`; `min_stop_atr == 1.25` | `tests/risk/test_structure_buffer.py` |
| Engine — maximum-stop filter | `risk_distance < 3·ATR` accepted; `== 3·ATR` accepted (targets emitted); `> 3·ATR` → `NO_TRADE` / `STOP_TOO_WIDE` with diagnostics kept and no targets; BUY + SELL | `tests/risk/test_max_stop.py` |
| Engine — ATR validity | `ATR == 0` → `NO_TRADE` / `ATR_TOO_SMALL`; negative ATR → `RiskInputError`; `None` / `NaN` / `±Inf` ATR on a ready row → `RiskInputError` | `tests/risk/test_atr.py` |
| Engine — entry boundary | positive `Decimal` accepted; zero / negative → `RiskInputError`; `Decimal` `NaN` / `Infinity` → `RiskInputError`; `float` / `int` / `str` / `bool` → `RiskInputError` (Decimal only) | `tests/risk/test_entry.py` |
| Engine — alignment / versioning | fully aligned accepted; signal/feature symbol mismatch, signal/candle timeframe mismatch, `open_time` mismatch, unclosed analysis candle, unsupported `feature_version` / `strategy_version`, non-canonical lowercase / unsupported symbol & timeframe → `RiskInputError` | `tests/risk/test_alignment.py` |
| Engine — upstream NO_TRADE passthrough | `candidate_direction = direction = NO_TRADE`, `SIGNAL_NOT_DIRECTIONAL`, no `entry` / `stop` / `R` / targets, `confidence None`; not forced into a plan for weak / non-ready signals; Phase 4 `SignalDecision` not mutated | `tests/risk/test_no_trade.py` |
| Engine — target invariants & precision | accepted BUY / SELL ordering, `abs(TPk − entry) == R·rr_k`, `R == abs(entry − stop) == risk_distance`, all finite `Decimal`; small-price case proving `Decimal(str(atr_float))` (not `Decimal(atr_float)`); no Decimal `NaN` / `Inf` emitted | `tests/risk/test_targets.py`, `test_precision.py` |
| Engine — risk version lock | `risk_version == "risk-v0.1"`; public `evaluate_risk` has no `config` parameter (positional / keyword injection → `TypeError`); frozen `risk-v0.1` constants match docs; `RiskConfig` immutable; monkeypatching the module config changes output (proves the production path reads it) | `tests/risk/test_version_lock.py` |
| Engine — risk expiry horizon | frozen `M15→SCALPING/12`, `H1→DAY_TRADE/12`, `H4→SWING/30`; accepted BUY & SELL get exact `style` / `horizon_bars` / `expires_at == close_time + 3h/12h/5d`; every `NO_TRADE` (`SIGNAL_NOT_DIRECTIONAL` / `ATR_TOO_SMALL` / `STOP_TOO_WIDE`) keeps `style` but `horizon_bars = expires_at = None`; `style` derived from the timeframe, not the caller; deterministic; stop/R/TP math unchanged. **Reproducibility hardening:** the `MappingProxyType` mappings reject runtime mutation (`TypeError`); a naive / non-UTC-offset `analysis_candle.open_time` / `close_time` / `signal.analysis_open_time` / `features.open_time` → `RiskInputError`; canonical UTC accepted and `expires_at.utcoffset() == 0` | `tests/risk/test_expiry.py` |
| Engine — risk integration & causality | Binance rows → Phase 2 → Phase 3 → Phase 4 → `evaluate_risk` with a fixed `Decimal` entry; aligned versions / `open_time` / `analysis_price`, `candidate_direction == signal.direction`, valid direction, `confidence None`, deterministic repeat; **combined Phase 3 + 4 + 5 prefix invariance** (now also covers `style` / `horizon_bars` / `expires_at`) | `tests/risk/test_integration.py` |
| Engine — lifecycle rules (no DB) | frozen transition graph (allowed / rejected skips / terminal), `TP1→SL` & `TP2→SL` allowed, `status_after` / terminal-event, `SIGNAL_CREATED` not a lifecycle event, price required for TP/SL, temporal checks (before `generated_at`, backwards, after `expires_at`, `EXPIRED` before `expires_at` — exactly-at allowed), naive/non-UTC rejected; **graph is a `MappingProxyType` over `frozenset` values — item assignment / deletion / `.add` all raise, behaviour unchanged after the attempts**; URL normalisation | `tests/persistence/test_lifecycle_unit.py`, `test_db_config.py` |
| Engine — migration & schema (PostgreSQL) | `alembic upgrade head` from empty DB; the 3 Phase 6 tables + `backtest_runs` (`0002`), no `backtest_trades`; expected columns; UUID PKs; `NUMERIC` price + `JSONB` audit + `timestamptz` types; CHECK constraints + `uq_signals_identity` + FKs present; append-only trigger present; `downgrade base` → `upgrade head` round trip; **`downgrade 0001_phase6_initial` drops only `backtest_runs` and keeps every Phase 6 table**; **migration `0001` git diff is empty (frozen baseline)** | `tests/persistence/test_migration.py` |
| Engine — signal creation | accepted BUY & SELL → one signal `ACTIVE` (`closed_at` NULL) + one atomic `SIGNAL_CREATED` (price = entry, occurred_at = generated_at) + linked `generation_runs` SIGNAL; exact Decimal entry/SL/TP; versions/style/`expires_at`/`signal_strength` persisted; `confidence` NULL; contributions/reasons preserved; `market_data_as_of == candle.close_time` | `tests/persistence/test_signal_creation.py` |
| Engine — NO_TRADE persistence | Phase 4 weak score, Phase 5 `ATR_TOO_SMALL`, Phase 5 `STOP_TOO_WIDE` → `generation_runs` `NO_TRADE` only; no `signals`, no `signal_events` | `tests/persistence/test_no_trade.py` |
| Engine — duplicate signal | equivalent retry → same signal, one row, one `SIGNAL_CREATED`, a second `generation_runs` linked to it; different material payload on the same identity → `PersistenceConflict` (no overwrite, no orphan run); **audit payload is material — a changed `contributions` element, a reordered `contributions` list, changed `quality_reasons`, or changed `risk_reasons` under the same identity → `PersistenceConflict`, original row preserved** | `tests/persistence/test_duplicate_signal.py` |
| Engine — accepted-plan coherence (PostgreSQL) | a corrupted final `direction`, `candidate_direction`, `style`, `horizon_bars`, `expires_at` (`!= close_time + horizon_bars·timeframe_seconds`), or a non-empty `risk_reasons` on an accepted plan → `PersistenceInputError` and **zero** signals / events / runs written; a clean plan still persists | `tests/persistence/test_accepted_plan_coherence.py` |
| Engine — lifecycle transitions (PostgreSQL) | `ACTIVE→TP1→TP2→TP3` (ordered events, `closed_at` on TP3 only), `ACTIVE→SL_HIT`, `TP1→SL_HIT`, `TP1→TP2→SL_HIT`, event after terminal rejected, invalid skips rejected, `EXPIRED` at `expires_at` | `tests/persistence/test_lifecycle_transitions.py` |
| Engine — duplicate & temporal events (PostgreSQL) | exact retry idempotent (one row, same result, status unchanged); conflicting `occurred_at`/`price`/`metadata` → `PersistenceConflict`; before `generated_at` / backwards / after `expires_at` / `EXPIRED` early rejected; events read back as UTC | `tests/persistence/test_duplicate_events.py`, `test_temporal_events.py` |
| Engine — concurrency (PostgreSQL) | 4 threads recording the same event → exactly one row, others idempotent, status consistent, no hang; 2 threads with conflicting payload → one wins, one `PersistenceConflict` | `tests/persistence/test_concurrency.py` |
| Engine — retrieval (PostgreSQL) | `get_signal` / not-found; ordered `get_signal_events` / not-found; `list_signals` filters (symbol / timeframe / side / status); bounded limit (1–200); `generated_at DESC` order; unfiltered history includes an `SL_HIT` loss | `tests/persistence/test_retrieval.py` |
| Engine — generation error (PostgreSQL) | `ERROR` run persisted with `signal_id` NULL, no signal / event; rejects empty `error_code`, negative duration, naive/non-UTC `data_as_of`, non-canonical symbol/timeframe; **`error_code` must match `^[A-Z][A-Z0-9_]{0,99}$` — prose, `Bearer`-token strings, `HTTP 500 /foo`, `TRACE\n…`, lowercase, leading digit, hyphen, and > 100 chars all rejected; valid codes stored verbatim; `error_code` column is `VARCHAR(100)`** | `tests/persistence/test_generation_error.py` |
| Engine — persistence precision (PostgreSQL) | 8-dp `Decimal` prices round-trip exactly (`Decimal → NUMERIC → Decimal`, no float); event price round-trip; `JSONB` contribution order/types preserved; timestamps round-trip as UTC; `UPDATE`/`DELETE` on `signal_events` raise (`append-only` trigger) | `tests/persistence/test_precision.py` |
| Engine — backtest config (no DB) | frozen `backtest-v0.1` / `NEXT_BAR_OPEN` / `LOWER_TIMEFRAME_THEN_SL_FIRST`; default `fee/slippage/spread = 10/2/0`; `BacktestConfig` frozen; float / negative / `NaN` / `Inf` / `>= 10000` / `slippage+spread/2 >= 10000` rejected as `BacktestInputError`; derived rates Decimal; `as_canonical_dict` exposes assumptions | `tests/backtest/test_config.py` |
| Engine — dataset validation & hash (no DB) | `vsignal-dataset-v1:<64 hex>`; insertion-order-independent; `fetched_at` change → same hash; market-data change → different hash; numerically-equal Decimals hash equal; empty / non-canonical key / unsupported symbol / empty series / gap / unclosed / bad OHLC / candle-key mismatch → `BacktestInputError` (Phase 2 checks reused, nothing repaired) | `tests/backtest/test_dataset.py` |
| Engine — execution costs (no DB) | spec golden (`entry 100`, `exit 110`, `fee 10`, `slip 2`, `spread 4`): exact BUY `entry_fill 100.04` / `exit_fill 109.956` / `fee_cost 0.209996` / `net_pnl 9.706004`; SELL mirror; zero-cost → `net_r == gross_r`; every field `Decimal` | `tests/backtest/test_execution.py` |
| Engine — triple barrier (no DB) | BUY & SELL: target/stop intrabar, target-gap capped at target, stop-gap at candle open (may exceed −1R), inclusive equality boundaries, both-hit + no lower data → SL-first, complete lower series resolves target-first / stop-first, partial or misaligned lower data never used, lower candle still ambiguous → SL-first, H4 prefers complete M15 over H1, final-horizon barrier wins over expiry, full-horizon no-barrier → `EXPIRED` at final close, truncated horizon → `INSUFFICIENT_DATA` (not `EXPIRED`), barrier after `expires_at` ignored; BUY/SELL symmetry | `tests/backtest/test_barriers.py` |
| Engine — backtest metrics (no DB) | golden `net_r = [+2,−1,−1,+0.5,−0.25]` → wins/losses `2/3`, `win_rate 0.4`, mean `0.05`, median `−0.25`, net profit factor `2.5/2.25`, max drawdown `2`, losing streak `2`; `INSUFFICIENT_DATA` excluded from denominators; profit factor `None` without losses; empty group all `None`/`0`; breakdowns ordered (symbol sorted, timeframe `M15,H1,H4`, side `BUY,SELL`) and reconcile to overall evaluated | `tests/backtest/test_metrics.py` |
| Engine — backtest engine (no DB) | full replay of a synthetic uptrend; frozen identifiers; `dataset_version` format; 3 ordered target outcomes per trade; **no `id`/`created_at` in the pure report**; counter reconciliation (`opportunities == p4_no_trade + p4_directional`; `p4_directional == incomplete + p5_no_trade + accepted`); `signal_coverage` definition; deterministic-repeat `report == report`; input mapping order irrelevant; cost-config change → same dataset hash, different net metrics, zero-cost → `net_r == gross_r`; all trade arithmetic `Decimal` | `tests/backtest/test_engine.py` |
| Engine — no-lookahead audit (no DB) | mutate candles strictly after the decision **and** entry bar so the eventual outcome flips to WIN; recompute Phase 3/4/5 for that index → `FeatureRow` / `SignalDecision` / `RiskDecision` byte-for-byte identical; only Phase 7 outcomes / `dataset_version` change; `counters` unchanged | `tests/backtest/test_no_lookahead.py` |
| Engine — backtest persistence (PostgreSQL) | `persist_backtest_run(report)` → one `backtest_runs` row; versions / dataset hash / sorted symbols+timeframes / date range / canonical config JSON / compact metrics JSON stored; Decimals as canonical strings; `created_at` UTC; `backtest_version` and `start_date <= end_date` CHECK constraints; **`signals` / `signal_events` / `generation_runs` stay empty** | `tests/persistence/test_backtest_run_persistence.py` |
| Web — lint | `pnpm lint` (eslint-config-next) passes | CI + local |
| Web — typecheck | `pnpm typecheck` (`tsc --noEmit`) passes | CI + local |
| Web — build | `pnpm build` (`next build`) succeeds | CI + local |

Runner: `pytest` for the engine (config in `services/engine/pyproject.toml`).
**666 tests** with a PostgreSQL test database (460 through the Phase 5 hardening
patches, +127 for Phase 6 persistence incl. its hardening patch, +79 for Phase 7
backtesting); **578 + 88 skipped** without one — the Phase 6/7 integration tests
skip cleanly when `VSIGNAL_TEST_DATABASE_URL` is unset, and Phases 1–5 stay green
either way. HTTP is faked with `httpx.MockTransport`; feature / signal / risk /
backtest tests use small deterministic synthetic-candle / controlled-`FeatureRow`
/ aligned-input factories with fixed reference times, so the suite is
deterministic and **never calls Binance**. Persistence integration tests run
Alembic against a **disposable** `VSIGNAL_TEST_DATABASE_URL` (never the
application `DATABASE_URL`) and `TRUNCATE` the Phase 6/7 tables between tests; CI
starts a `postgres:16` service. A live smoke check against `api.binance.com` is run
manually and is not a CI dependency. There is no web test runner yet — the web
app is a placeholder page, so lint, typecheck, and build are the meaningful
checks.

## Planned (later phases)

Marked planned — not implemented.

- **Outcome-evaluation tests** — triple-barrier classification, ambiguous-bar
  policy, expectancy metrics. (Phases 7–8). Candle validation and provider
  fixture tests are done (Phase 2); indicator/feature reference tests are done
  (Phase 3); score-rule tests are done (Phase 4); SL/TP and R-multiple invariant
  tests are done (Phase 5); PostgreSQL persistence, lifecycle, duplicate-event
  safety, and concurrency tests are done (Phase 6).
- **Backtest regression tests** — a small frozen dataset: same strategy version +
  same dataset + same config produces identical results. (Phase 7)
- **ML leakage tests** — train/test time boundaries; no null/inf feature
  leakage; deterministic seed; saved-model load/inference; feature-order
  consistency; probability bounds; calibration. (Phases 11–13)
- **LLM schema tests** — for the Gemini API explanation layer: schema validity;
  prohibited numeric mutation; symbol/timeframe consistency; response length;
  graceful failure/fallback. Ordinary CI does not call the live API or depend on
  exact natural-language wording. A zero-shot LLM prediction benchmark, if run,
  is research-only and is not a CI gate. (Phase 9)
