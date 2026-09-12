# R2A Candidate Universe Spec — Independent Full-Market Direction Dataset (`r2-full-market-dataset-v0.1`)

**Status: DONE / ACCEPTED.** Externally reviewed and accepted, after a
boundary-integrity hardening fix (see "2025 boundary integrity" below and
`docs/DECISIONS.md` D62). Accepted, frozen dataset:

```text
vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c
```

An earlier build,
`vsignal-r2-dataset-v1:38cd94a2ad85c26dd103b487dafcce2499b2f4f21d9c4237f20887781dfeecac`,
is **superseded and not accepted** — a late-2024 `UNAVAILABLE_BOUNDARY` row's
audit could contain a value derived from a 2025 candle before the hardening
fix. It is preserved here only as audit history of what was corrected, never
as an alternative accepted identity.

R2 hypothesis under test: the ML studies (Phase 12A, Phase 12R) may be
constrained because they only rank/filter candidates already selected by
`trend-baseline-v0.1`, whose candidate universe itself is economically
unsupported (`baseline-eval-v0.2`, `NOT_SUPPORTED`). This prompt implements
**R2A only** — building and freezing a new, independent candidate universe
and dataset. **R2A does not train a predictive model.** R2B (predictive-model
development over this accepted dataset) is **NEXT / LOCKED pending explicit
external kickoff**, not ACTIVE — no model family/decomposition/loss/
class-weighting/threshold/trade-mapping/economic-gate/hyperparameter
decision is made here.

## R2A removes Phase 4/Phase 5 gating

Every prior ML dataset (Phase 11, and by extension Phase 12A/12R) required an
accepted `trend-baseline-v0.1` BUY/SELL candidate plus an accepted `risk-v0.1`
trade plan for row inclusion. R2A removes that gate entirely: **every
closed, feature-ready candle in the approved 2022–2024 development window is
a prediction opportunity**, full stop. `research/r2_dataset/collector.py`
never imports or calls `app.signals.evaluate_signal()` or
`app.risk.evaluate_risk()` — this is verified both structurally (source
inspection) and empirically (a real test that breaks Phase 4/5 in the test
environment and shows R2A still produces the identical candidate rows).

## New dataset versions

```text
R2_DATASET_PROTOCOL_VERSION = "r2-full-market-dataset-v0.1"
R2_FEATURE_SCHEMA_VERSION   = "r2-market-features-v0.1"
R2_LABEL_VERSION            = "r2-first-touch-direction-v0.1"
R2_SPLIT_VERSION            = "r2-chronological-split-v0.1"
R2_DATASET_PREFIX           = "vsignal-r2-dataset-v1"
```

Accepted Phase 11 data/evidence is never modified. All accepted contracts
(`features-v0.1`, `trend-baseline-v0.1`, `risk-v0.1`, `backtest-v0.1`,
`baseline-eval-v0.2`, `baseline-diagnosis-v0.1`, `ml-dataset-v0.1`,
`ml-model-development-v0.1`, `ml-economic-target-v0.1`) are unchanged. R2A is
additive research code only, under `services/engine/research/r2_dataset/`.

## Source data

Reuses only the accepted Binance Spot Phase 8 v0.2 segmented snapshot
source: `phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec`
— 4 symbols (`BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`) × 3 timeframes
(`M15`/`H1`/`H4`), with the accepted 2023-03-24 exchange-incident exclusion
and `SEGMENT_A`/`SEGMENT_B` segmentation preserved exactly — the two
segments are never concatenated into one series. No interpolation, no
synthetic candles, no alternate provider. `R2A` re-derives this identity
directly from the local snapshot files (reusing the accepted Phase 8 hashing
code unmodified) before building anything, and compares it to the frozen
source id.

## Development period

R2A builds only `2022-01-01T00:00:00Z <= analysis_open_time <
2025-01-01T00:00:00Z`. No 2025 class balance, target distribution, labels,
predictions, or performance are computed. The 2025 period is reserved for a
future, separately reviewed R2 one-shot internal test. The 2026 external
holdout is untouched — no acquisition, no labels, no inspection.

## Full-market candidate universe

A candidate opportunity exists when the analysis candle is closed,
`FeatureRow.is_ready == true`, and the row belongs to an approved 2022–2024
source segment — i.e. **every feature-ready closed candle in-window**. It
does not additionally require a next-bar entry candle or an
inside-boundary horizon to exist as a *precondition* for the row existing:
those conditions instead determine whether the row resolves to a training
class (`BUY`/`SELL`/`NO_TRADE`) or to an audit-only `UNAVAILABLE` row
(`UNAVAILABLE_NO_ENTRY`, `UNAVAILABLE_BOUNDARY`, `UNAVAILABLE_TRUNCATED`,
`UNAVAILABLE_AMBIGUOUS`, `UNAVAILABLE_INVALID_BARRIER`) — so
`candidate_opportunity_count` is exactly the feature-ready count, and every
opportunity produces exactly one row.

`evaluate_signal()` is never called to decide whether a row exists. Phase 4
direction and Phase 5 risk acceptance are never required.

## Model-input schema

Categorical context: `symbol`, `timeframe` (no `side` — R2A has no
baseline-derived direction).

23 numeric/boolean causal market-state features (`R2_FEATURE_COLUMNS_V0_1`,
candle-`t` only, no absolute raw price):

```text
close_vs_ema20, close_vs_ema50, close_vs_ema100, ema20_slope, ema50_slope,
rsi14, atr14_pct, bb_position20, bb_width20, return_volatility20, adx14,
plus_di14, minus_di14, distance_to_structure_high20,
distance_to_structure_low20, breakout_high20, breakdown_low20,
volume_change_1, volume_zscore20, return_1, return_3, return_12,
return_24h_equivalent
```

Explicitly excluded from X — `side`, `raw_score`, `technical_score`,
`signal_strength` (R2 is specifically testing whether the old baseline-gated
candidate universe was the bottleneck; reintroducing baseline score/side
into X would weaken that independence). R2A prefers not to call Phase 4 at
all during dataset generation, and it does not. A larger prohibited-field
set (`PROHIBITED_MODEL_FEATURE_FIELDS`) also excludes every future/audit
field (`reference_entry`, `upper_barrier`, `lower_barrier`,
`barrier_distance`, `label_expires_at`, `direction_class`, `resolution`,
`occurred_at`, absolute price levels) — an allowlist loader, never "all
numeric columns except label."

## Direction label

Prediction happens after candle `t` closes and before candle `t+1` opens.
Only information available through candle `t` may enter X. For label
construction only, `reference_entry = next base candle open` (the accepted
Phase 7 next-bar-open convention) — future information relative to
prediction time, never a model feature.

Causal `ATR14(t)` sets a symmetric barrier:

```text
D = ATR14(t) * R2_DIRECTION_BARRIER_ATR   (R2_DIRECTION_BARRIER_ATR = 1.0)
upper_barrier = reference_entry + D
lower_barrier = reference_entry - D
```

requiring `ATR14(t) > 0`, `reference_entry > 0`, `lower_barrier > 0`
(otherwise `UNAVAILABLE_INVALID_BARRIER`). The frozen horizon reuses the
accepted temporal-style bar counts (`M15`→12, `H1`→12, `H4`→30 bars),
computing a deterministic `label_expires_at` from the analysis candle
close — identical to `risk-v0.1`'s own `TIMEFRAME_HORIZON_BARS`, reused here
as a frozen, independent R2 constant so a future production risk-config
change can never silently move this label's horizon.

### 2025 boundary integrity (hardened)

`label_expires_at` is a pure function of the analysis candle's own close
time and the frozen horizon — it needs no future read at all. `_build_row()`
computes and checks it **before** `series[index + 1]` (the next-bar entry
candle), `reference_entry`, the entry-derived barrier computation, or
`resolve_direction()`'s future horizon scan is ever touched: a row whose
`label_expires_at >= DEVELOPMENT_END` returns `UNAVAILABLE_BOUNDARY`
immediately, with `reference_entry`/`upper_barrier`/`lower_barrier`/
`barrier_distance`/`occurred_at` all `null` in its audit record. `atr14` is
the one exception retained in a boundary row's audit, and only because it
is already causally available from the analysis `FeatureRow` itself (a
dedicated `_causal_atr14()` helper reads only `row.atr14`, never
`series[index + 1]`). An earlier build order — checking the boundary
*after* reading the next-bar entry — let a late-2024 row's audit record a
value derived from an actual 2025 candle before being marked unavailable;
external review caught this before acceptance, and the dataset was
regenerated (see `docs/DECISIONS.md` D62). `tests/r2_dataset/
test_boundary_hardening.py` proves the corrected order directly, including
a sentinel next-bar candle that raises if ever touched.

Every future candle is evaluated open-first: an open at/beyond a barrier is
a gap resolution (`UPPER_GAP`/`LOWER_GAP`, timestamped at `open_time`);
otherwise a high/low touch is an intrabar resolution
(`UPPER_INTRABAR`/`LOWER_INTRABAR`, timestamped at `close_time`) —
identical gap/intrabar-timestamp conventions to the accepted Phase 7 scan.
Label classes:

- **BUY** — upper barrier reached before lower barrier within the complete
  horizon.
- **SELL** — lower barrier reached before upper barrier within the complete
  horizon.
- **NO_TRADE** — neither barrier reached before expiry, full horizon
  present (`TIME_EXPIRED`).
- **UNAVAILABLE** — no defensible class can be assigned: missing next-bar
  entry, truncated horizon, unresolved same-bar ambiguity, a forbidden
  2023-segment or 2025-boundary crossing, or invalid barrier inputs.
  `UNAVAILABLE` is audit-only, never a training class.

A truncated future horizon is always `UNAVAILABLE_TRUNCATED`, never
silently converted into `NO_TRADE`.

## Ambiguity policy

Phase 7's terminal `AMBIGUOUS_SL_FIRST` fallback is appropriate for
conservative trade P&L, but would bias a symmetric direction label — R2A
never reuses it and never modifies `app/backtest/barriers.py`. A dedicated,
research-only resolver (`research/r2_dataset/resolver.py`) implements
`LOWER_TIMEFRAME_THEN_UNAVAILABLE`: if one base candle touches both
barriers, R2A attempts the accepted lower-timeframe hierarchy (`H4`→`M15`,
then `H1`; `H1`→`M15`; `M15`→none) with the exact accepted
temporal-completeness + OHLC-reconstruction coverage contract (full bar
count, exact open/close bounds, exact high/low reconstruction of the base
candle) — a lower slice that is temporally complete but does not reconstruct
the base candle's OHLC exactly is unusable. If a covering lower-timeframe
series resolves unambiguously, that becomes the label
(`LOWER_TIMEFRAME_UPPER`/`LOWER_TIMEFRAME_LOWER`). If the finest usable
candle is still ambiguous, or no covering series is available, the row is
`UNAVAILABLE_AMBIGUOUS` — **R2A never guesses a direction.**

## Chronological splits

`r2-chronological-split-v0.1` — WF1 (`train [2022-01-01,2023-01-01)` /
`validation [2023-01-01,2024-01-01)`) and WF2 (`train
[2022-01-01,2024-01-01)` / `validation [2024-01-01,2025-01-01)`). Fold
eligibility requires `analysis_open_time` inside the window,
`label_available`, and the *theoretical* `label_expires_at` inside the
window — conservative purging at every fold boundary, using strict
inequalities throughout (`>=`/`<` boundaries never silently relaxed to
`<=`). No 2025 fold exists in R2A; the 2025 internal-test period is
reserved for a future, separately reviewed R2 protocol.

## Leakage discipline

A 30-item leakage audit (`research/r2_dataset/leakage.py`) covers source
identity, symbol/timeframe/window restriction, the 2025/2026 boundary
guards, Phase 4/5 independence, the exact 23+2 feature contract,
FeatureRow causality, the ATR-only barrier, the never-guess ambiguity
policy, OHLC-consistent lower-timeframe resolution, incident segmentation,
truncated-horizon discipline, purge-boundary correctness, dataset/row-id
determinism (verified by a real second build), and an unchanged
production/prior-evidence diff. Any critical FAIL blocks R2A.

## Real dataset build and evidence

The real R2A build runs twice (for determinism) over the full 4-symbol ×
3-timeframe × 2-segment candidate universe; both runs are required to
produce an identical dataset hash, row IDs, row order, features, labels,
resolutions, unavailable reasons, class distribution, and split manifest —
including with source-symbol processing order reversed. Evidence is
committed under `services/engine/research/r2_dataset/results/`; raw rows
are gitignored under `services/engine/research/r2_dataset/data/`. See
`CURRENT_PHASE.md` for the real build's numbers.

## No profitability claim

The R2A label means "first ±1 ATR direction within horizon" — nothing more.
It is a research label, not a production recommendation, and class balance
alone never supports a claim of profitability, a validated edge, or
positive expectancy. No R2 model is trained in R2A; R2B (predictive-model
development over this accepted dataset) is next but remains locked pending
explicit external kickoff.
