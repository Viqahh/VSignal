# Phase 8 v0.2 Review Checklist — segmented exchange-halt exclusion

Prompt: `prompts/PHASE_8_PROTOCOL_V0_2_UNBLOCK.md`
Evidence: `services/engine/research/phase8/results/baseline-eval-v0.2/`

## Protocol identity
- [ ] `baseline-eval-v0.1` preserved verbatim and still identifiable as BLOCKED
      (`research/phase8/protocol.py` docstring; `results/DATASET_ACQUISITION_BLOCKED.md`
      kept — only the unsourced "duration" wording corrected per §12).
- [ ] `research/phase8/protocol_v0_2.py`: `BASELINE_EVALUATION_VERSION =
      "baseline-eval-v0.2"`, `PHASE8_DATASET_PREFIX = "phase8-dataset-v2"`;
      `BENCHMARK_VERSION = "mirror-direction-v0.1"` unchanged; outer window,
      symbols, timeframes, cost scenarios, guardrails, calendar buckets, TP
      gates inherited unchanged from v0.1.
- [ ] `INCIDENT_ID = BINANCE_SPOT_2023_03_24`; excluded `[2023-03-24T08:00Z,
      2023-03-24T16:00Z)`; H4-aligned; import-time asserts prove counts.
- [ ] `SEGMENT_A [2022-01-01T00:00Z, 2023-03-24T08:00Z)`,
      `SEGMENT_B [2023-03-24T16:00Z, 2026-01-01T00:00Z)`; never concatenated.
- [ ] Expected included counts per symbol `M15 140224`, `H1 35056`,
      `H4 8764` (per-segment 42944/10736/2684 + 97280/24320/6080);
      total `736176`. Protocol-excluded bars are **not** called "missing".

## Segmented acquisition
- [ ] Only Phase 2 `MarketDataService` / `BinanceSpotProvider`; deterministic
      chunk cap 45000; fixed `reference_time = 2026-01-01T00:00:00Z`.
- [ ] A requested range that touches the excluded interval is rejected; no
      candle inside the interval is ever supplied to Phase 7; the excluded
      interval is never fetched-then-deleted.
- [ ] Per-segment: exact requested boundaries, exact expected count,
      `validate_sequence` (no in-segment gap), canonical close times.
- [ ] Total equals `736176`. Another unexpected in-segment gap still returns
      BLOCKED.

## Segmented Phase 7 evaluation
- [ ] Per symbol, `run_backtest()` runs **twice** (SEGMENT_A, SEGMENT_B), each
      with M15+H1+H4 as base and lower-timeframe ambiguity data. No gapped
      combined dataset. Phase 7 unchanged.
- [ ] Eight Phase 7 dataset versions total (symbol × segment).
- [ ] Aggregation deterministic; symbol and segment order irrelevant; global
      order `analysis_open_time, symbol, timeframe, side`.

## Boundary effects visible (§10)
- [ ] Per-segment decision opportunities / accepted signals reported.
- [ ] `post_incident_warmup_excluded_rows` reported (Phase 3 warm-up restarts at
      SEGMENT_B; indicator state never carried across the outage).
- [ ] Segment-boundary incomplete entries + segment-boundary `INSUFFICIENT_DATA`
      (SEGMENT_A signals whose horizon would cross the incident) reported per TP.

## §13 outlier fix
- [ ] `expectancy_without_top_1pct_positive_trades` removes up to
      `min(k, n_positive)` of the **highest positive** net-R observations only;
      `remove_count = 0` when there are no positives → equals base expectancy.
      Never removes a loss. Tests: none / fewer-than-k / exactly-k / more /
      duplicates.

## §14 Decimal interpretation
- [ ] No `float(...)` sign/threshold decision anywhere in
      `analysis.py` / `evaluate.py` / `report.py`; `_is_pos` is Decimal-exact;
      near-zero boundary tested.

## §15 real leakage gate
- [ ] One `LeakageEvidence` object built from run evidence (official counts,
      per-series + per-symbol/segment Phase 7 hashes, live frozen-code audit vs
      `faf2569…`, no parameter search, no-lookahead test, no forbidden source).
- [ ] Both the gate (`policy_gate(leakage_has_fail=…)` /
      `overall_disposition(leakage_critical_fail=…)`) and `LEAKAGE_REVIEW.md`
      consume the same object. A real FAIL makes `SUPPORTED` and a positive
      overall disposition impossible. No hardcoded Boolean.

## Frozen production code
- [ ] `git diff faf2569c76edef7e65054cbe48fa47c362f5c619 --` empty under
      `app/features`, `app/signals`, `app/risk`, `app/backtest`, migrations
      `0001`/`0002`. Frozen migration SHA tests green.

## Evidence + validation
- [ ] `results/baseline-eval-v0.2/{DATASET_MANIFEST,RUN_MANIFEST,
      BASELINE_EVALUATION.json,BASELINE_EVALUATION.md,LEAKAGE_REVIEW.md}`.
      Raw candles gitignored, not staged.
- [ ] TP1/TP2/TP3 all shown; cost sensitivity (W/L/E identical across
      scenarios); 2022–2025 stability (2023 discloses the exclusion);
      concentration; corrected outliers; mirror benchmark with the limitation
      stated; reconciliation all-ok.
- [ ] `ruff check .` clean; `pytest -q` green (Phase 6 concurrency, PostgreSQL
      migration + freeze, Phase 7 no-lookahead preserved); CI green; real v0.2
      experiment run outside pytest.
