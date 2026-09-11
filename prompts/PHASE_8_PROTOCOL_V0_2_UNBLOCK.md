# VSignal — Phase 8 Protocol v0.2 Unblock Prompt

Use **Ponytail FULL**.

Repository:
`Viqahh/VSignal`

Current reviewed HEAD:
`8cd29a0ffbda73279bea799bb49f6d36ffdf63bd`

Phase 8 research harness is implemented and CI-green, but the official
`baseline-eval-v0.1` experiment is correctly BLOCKED by a real Binance Spot
historical discontinuity on 2023-03-24.

External review approves a **new evaluation protocol**:

```text
baseline-eval-v0.2
```

Do **not** reinterpret or overwrite `baseline-eval-v0.1`.
Preserve its blocked evidence exactly.

Do **not** begin Phase 9.

---

## 1. External-review decision

Use a **documented exchange-halt exclusion with segmented evaluation**.

Do NOT:

- fill missing candles;
- interpolate prices;
- synthesize flat candles;
- substitute another exchange;
- switch to a different provider;
- shorten the multi-year window just to avoid the incident;
- modify `backtest-v0.1`;
- relax Phase 7's gap-free/canonical-candle requirements.

The official 2022–2025 research window stays unchanged.

The provider stays:

```text
BINANCE / CRYPTO
```

The strategy/features/risk/backtest versions stay unchanged.

---

## 2. Why this is the chosen unblock

Binance's 2023-03-24 incident is an externally documented exchange-wide Spot
trading interruption.

The previous acquisition also observed a provider-history discontinuity around
that incident, including missing M15 opens and a truncated pre-gap M15 candle.

A simple "allow five missing M15 candles" exception is **not sufficient**,
because accepted `backtest-v0.1` requires:

- gap-free series;
- canonical candle close timestamps;
- consistent lower-timeframe ambiguity data.

Therefore v0.2 must never feed a gapped/truncated full series into Phase 7.

Instead, exclude one fixed H4-aligned incident interval and run the accepted
backtester on two clean contiguous segments.

This is conservative and predeclared before any baseline performance numbers
are observed.

---

## 3. Frozen incident exclusion

Freeze:

```text
incident_id:
BINANCE_SPOT_2023_03_24

excluded interval:
[2023-03-24T08:00:00Z,
 2023-03-24T16:00:00Z)
```

Why these boundaries:

- they fully enclose the externally documented Spot outage period;
- they align exactly to H4 boundaries;
- therefore M15, H1 and H4 can all use identical segment boundaries;
- no H4 base candle straddles the incident;
- lower-timeframe ambiguity data remains internally aligned within each segment.

Do not tighten or widen this interval after seeing strategy results.

The incident exclusion is a protocol rule, not a data-cleaning heuristic.

---

## 4. Official v0.2 segments

Keep the same overall official research window:

```text
2022-01-01T00:00:00Z
to
2026-01-01T00:00:00Z
```

Evaluate two official segments:

```text
SEGMENT_A:
[2022-01-01T00:00:00Z,
 2023-03-24T08:00:00Z)

SEGMENT_B:
[2023-03-24T16:00:00Z,
 2026-01-01T00:00:00Z)
```

Never concatenate them into one Phase 7 series.

Each segment must independently satisfy Phase 7:

- canonical UTC;
- gap-free;
- canonical close-time;
- exact timeframe spacing;
- no fabricated candles.

---

## 5. Frozen expected counts for v0.2

The exclusion removes exactly 8 hours per symbol:

```text
M15: 32 scheduled bars excluded
H1 :  8 scheduled bars excluded
H4 :  2 scheduled bars excluded
```

Freeze v0.2 expected counts per symbol:

```text
M15 = 140224
H1  =  35056
H4  =   8764

per symbol total = 184044
all 4 symbols    = 736176
```

These counts describe the **official included evaluation intervals**.

Do not describe the intentionally excluded 168 cross-symbol/timeframe bars as
"missing data".

The report must distinguish:

```text
provider-history incident
vs
protocol-excluded interval
vs
official included candle count
```

---

## 6. Preserve the blocked v0.1 evidence

Do not delete or rewrite:

```text
services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md
```

Preserve the fact that:

```text
baseline-eval-v0.1 = BLOCKED
```

Create separate v0.2 evidence, preferably:

```text
services/engine/research/phase8/results/baseline-eval-v0.2/
```

with:

```text
DATASET_MANIFEST.json
RUN_MANIFEST.json
BASELINE_EVALUATION.json
BASELINE_EVALUATION.md
LEAKAGE_REVIEW.md
```

Raw candles remain gitignored.

---

## 7. Versioned protocol

Do not silently mutate the historical identity of v0.1.

Preferred implementation:

```text
research/phase8/protocol_v0_1.py
research/phase8/protocol_v0_2.py
```

or an equally simple versioned arrangement.

v0.2 freezes:

```text
BASELINE_EVALUATION_VERSION = "baseline-eval-v0.2"
PHASE8_DATASET_PREFIX       = "phase8-dataset-v2"
```

Keep unchanged:

```text
BENCHMARK_VERSION = "mirror-direction-v0.1"
official outer window = 2022-01-01 .. 2026-01-01
symbols = BTCUSDT ETHUSDT BNBUSDT SOLUSDT
timeframes = M15 H1 H4
cost scenarios
sample guardrails
calendar-year buckets
TP1/TP2/TP3 gates
```

Do not create a generic protocol registry/framework.

---

## 8. Segmented acquisition

Use the existing accepted Phase 2:

```text
MarketDataService
BinanceSpotProvider
```

Acquire each symbol/timeframe separately for:

```text
SEGMENT_A
SEGMENT_B
```

Use the same deterministic chunk cap and fixed reference time.

Recommended snapshot names:

```text
BTCUSDT_M15_SEGMENT_A.jsonl.gz
BTCUSDT_M15_SEGMENT_B.jsonl.gz
...
```

Validate every segment independently.

Required:

- exact requested segment boundaries;
- no overlap;
- no cross-incident candle;
- no gaps within a segment;
- canonical close times;
- exact expected segment counts;
- final total equals v0.2 expected count.

Do not fetch the excluded interval and then selectively delete bad rows.
Prefer requesting the two approved ranges directly.

---

## 9. Segmented Phase 7 evaluation

For each symbol, run accepted `run_backtest()` twice:

```text
SEGMENT_A:
M15 + H1 + H4

SEGMENT_B:
M15 + H1 + H4
```

In each run all three timeframes remain both:

- legitimate base timeframes;
- available lower-timeframe ambiguity data.

Do not run a gapped combined dataset.

Do not alter Phase 7.

Collect the resulting trades/counters from both segments and aggregate them
deterministically before Phase 8 analysis.

Stable global trade ordering:

```text
analysis_open_time ASC
symbol ASC
timeframe ASC
side ASC
```

---

## 10. Segment-boundary consequences must be visible

A segmented evaluation naturally has two conservative effects:

1. Phase 3 warm-up restarts at the beginning of SEGMENT_B.
2. Signals near the end of SEGMENT_A may become Phase 7
   `INSUFFICIENT_DATA` because their full holding horizon would cross the
   incident boundary.

Do not hide either effect.

Report at minimum:

```text
segment A decision opportunities
segment B decision opportunities

segment A accepted signals
segment B accepted signals

segment-boundary incomplete entries
segment-boundary INSUFFICIENT_DATA outcomes

post-incident warm-up excluded rows
```

Do not manually carry indicator state across the outage.
Do not fabricate continuity.

---

## 11. Phase 7 dataset identities

Because evaluation is now segmented, record Phase 7 dataset versions per:

```text
symbol + segment
```

Expected:

```text
BTCUSDT / SEGMENT_A
BTCUSDT / SEGMENT_B
ETHUSDT / SEGMENT_A
ETHUSDT / SEGMENT_B
BNBUSDT / SEGMENT_A
BNBUSDT / SEGMENT_B
SOLUSDT / SEGMENT_A
SOLUSDT / SEGMENT_B
```

Eight Phase 7 dataset versions total.

Do not invent one synthetic Phase 7 hash for the discontinuous full period.

The Phase 8 v0.2 manifest identity must incorporate:

- both segment boundaries;
- all per-series canonical content hashes;
- incident exclusion ID;
- provider/market/symbol/timeframe;
- protocol version.

---

## 12. Correct incident wording

Update the blocked/evaluation documentation so it does not equate:

```text
exchange outage duration
```

with:

```text
number of absent M15 kline opens
```

State separately:

- Binance externally documented a Spot trading interruption on 2023-03-24;
- the VSignal acquisition observed its own concrete kline discontinuity around
  the incident;
- the v0.2 exclusion is deliberately H4-aligned and broader than the raw
  missing-open set.

Do not write "the exchange was down for ~90 minutes" unless a source actually
supports that exact duration.

---

## 13. Fix Phase 8 outlier removal before the official run

Current `outlier_row()` implements:

```text
expectancy_without_top_1pct_positive_trades
```

by slicing the top `k` trades from the sorted sequence.

That can incorrectly remove zero/negative trades if fewer than `k` positive
trades exist.

Fix the implementation to remove:

```text
up to k highest positive net-R observations only
```

where:

```text
k = max(1, ceil(evaluated_signals * 0.01))
remove_count = min(k, number_of_positive_trades)
```

If there are zero positive trades:

```text
remove_count = 0
```

and the "without top 1% positive" expectancy must equal the original expectancy.

Add tests for:

- no positive trades;
- fewer positive trades than k;
- exactly k positives;
- more than k positives;
- duplicates among top positives.

Never remove losing observations for this diagnostic.

---

## 14. Remove binary-float comparisons from Phase 8 interpretation

Current Markdown/eight-question narrative converts canonical Decimal strings
through `float(...)` for positivity checks.

Replace all empirical sign/threshold comparisons with:

```text
Decimal(...)
```

or existing Decimal helper functions.

Do not use float to decide:

- positive year;
- positive expectancy;
- gate/narrative status;
- concentration/outlier interpretation.

Display formatting may round text for readability, but decisions must stay
Decimal-exact.

Add boundary tests around values extremely close to zero.

---

## 15. Wire the real leakage result into the gate

Current evaluation calls:

```text
policy_gate(... leakage_has_fail=False)
overall_disposition(... leakage_critical_fail=False)
```

Do not hardcode leakage success in the official v0.2 run.

Create one deterministic leakage-evidence object/function used by both:

- the gate/disposition;
- `LEAKAGE_REVIEW.md`.

It must derive actual status from the run evidence, including:

- official segment counts validated;
- per-series hashes recorded;
- Phase 7 dataset hashes recorded;
- frozen production-code audit passed;
- no parameter search;
- accepted no-lookahead test evidence;
- no forbidden source substitution.

If any leakage-critical check fails:

```text
SUPPORTED is impossible
overall positive disposition is impossible
```

Do not let the report say "no leakage" from a hardcoded Boolean.

---

## 16. Frozen production-code audit

Continue to require zero semantic/code diff from accepted Phase 7 SHA:

```text
faf2569c76edef7e65054cbe48fa47c362f5c619
```

under:

```text
services/engine/app/features/
services/engine/app/signals/
services/engine/app/risk/
services/engine/app/backtest/
services/engine/alembic/versions/0001_phase6_initial.py
services/engine/alembic/versions/0002_phase7_backtest_runs.py
```

Phase 8 research code may change.
Production trading/backtest contracts may not.

---

## 17. Cost sensitivity

Keep exactly the already-frozen scenarios:

```text
ZERO_COST_DIAGNOSTIC = 0 / 0 / 0
BASE                 = 10 / 2 / 0
STRESS_MEDIUM        = 10 / 5 / 2
STRESS_HIGH          = 20 / 10 / 5
```

Continue using accepted Phase 7 `execute()` for repricing.

Do not rerun Phase 3/4/5 just because costs change.

Preserve the equivalence test:

```text
Phase 8 repricing == full Phase 7 alternate-config result
```

---

## 18. Calendar-year analysis

Still report:

```text
2022
2023
2024
2025
```

based on accepted trade `analysis_open_time`.

2023 must explicitly disclose the incident exclusion.

Do not drop 2023 from the report.

Do not reset annual metrics based on arbitrary subwindows.

Aggregate SEGMENT_A + SEGMENT_B trades into the correct calendar year.

---

## 19. Benchmark

Keep:

```text
mirror-direction-v0.1
```

unchanged.

Evaluate benchmark observations over the exact same included segment data and
opportunities.

No random benchmark.
No new benchmark after seeing VSignal performance.

---

## 20. Gate criteria

Keep the previously frozen TP-level gate unchanged:

A TP policy is `SUPPORTED` only if:

```text
1. evaluated_signals >= 100
2. BASE net_expectancy_r > 0
3. BASE net_profit_factor > 1
4. net_expectancy_r > 0 in at least 3 of 4 calendar years
5. STRESS_MEDIUM net_expectancy_r > 0
6. VSignal BASE net_expectancy_r > mirror benchmark net expectancy
7. leakage review has no FAIL
```

`NOT_SUPPORTED` and `INCONCLUSIVE` semantics remain unchanged.

Do not change the gate based on the resulting numbers.

---

## 21. Official empirical run remains mandatory

After v0.2 implementation, actually:

1. acquire SEGMENT_A + SEGMENT_B for all 12 symbol/timeframe combinations;
2. validate all expected v0.2 counts;
3. write v0.2 dataset manifest;
4. run Phase 7 per symbol per segment;
5. aggregate;
6. run cost sensitivity;
7. run yearly stability;
8. run concentration;
9. run corrected outlier analysis;
10. run mirror benchmark;
11. run actual leakage checks;
12. generate v0.2 Markdown + JSON evidence.

Do not mark Phase 8 REVIEW_PENDING on tests alone.

If a new unexpected provider gap exists inside either approved segment:

```text
Phase 8 remains BLOCKED
```

Do not invent another exception automatically.

---

## 22. v0.2 dataset sanity summary

Before evaluation, print/record:

```text
baseline-eval-v0.2
incident exclusion: 2023-03-24 08:00Z -> 16:00Z

expected included candles:
M15 = 140224 per symbol
H1  = 35056 per symbol
H4  = 8764 per symbol
all symbols = 736176

actual included candles = ...

segment count checks = PASS/FAIL
gap checks = PASS/FAIL
canonical close checks = PASS/FAIL
```

Do not call protocol-excluded bars "missing".

---

## 23. Tests

Add focused tests for:

### Protocol
- v0.1 remains identifiable as BLOCKED;
- v0.2 exact incident interval frozen;
- exact v0.2 expected counts;
- two official segment boundaries;
- segment boundaries H4-aligned.

### Acquisition
- request ranges never enter excluded incident interval;
- exact counts per segment;
- no cross-segment concatenation into Phase 7;
- gapped/truncated incident candle is never supplied to Phase 7;
- another unexpected in-segment gap still blocks.

### Evaluation
- two segment reports aggregate deterministically;
- symbol processing order does not matter;
- segment processing order does not matter;
- post-incident warm-up is not carried from pre-incident state;
- boundary INSUFFICIENT_DATA remains visible;
- yearly 2023 aggregation includes both valid portions.

### Outliers
- top-1%-positive removal never removes a non-positive trade.

### Decimal interpretation
- no float sign decision;
- tiny positive/negative Decimal strings classify correctly.

### Leakage
- actual failing leakage check prevents SUPPORTED;
- actual passing evidence reaches gate;
- report and gate use the same leakage object.

All previous 803 tests must remain green.

No live Binance in pytest.

---

## 24. Documentation

Update:

```text
CURRENT_PHASE.md
README.md
docs/BASELINE_EVALUATION.md
docs/DECISIONS.md
docs/TESTING_STRATEGY.md
docs/DATA_SOURCES.md
```

Document:

- `baseline-eval-v0.1` remains BLOCKED historical evidence;
- external review selected segmented incident exclusion;
- `baseline-eval-v0.2` is the active protocol;
- same outer 2022–2025 window;
- same Binance provider;
- exact incident exclusion;
- expected included counts;
- segmentation/warm-up/incomplete-horizon caveat;
- no fill/interpolation/provider substitution.

Do not rewrite the Phase 7 methodology document as though Phase 7 changed.

---

## 25. Phase state

During implementation:

```text
Phase 0–7 = DONE
Phase 8   = ACTIVE
Phase 9   = LOCKED
```

If the v0.2 official empirical experiment completes successfully:

```text
Phase 8 = REVIEW_PENDING
Phase 9 = LOCKED
```

If acquisition still fails:

```text
Phase 8 = ACTIVE / BLOCKED
Phase 9 = LOCKED
```

Do not begin Phase 9.

---

## 26. Validation

Run:

```bash
./.venv/bin/ruff check .
./.venv/bin/pytest -q
```

With PostgreSQL configured, preserve:

- Phase 6 concurrency tests;
- migrations;
- Phase 7 persistence;
- frozen migration SHA tests.

Also run the real v0.2 acquisition/evaluation outside pytest.

Verify frozen production-code diff vs `faf2569...` is empty.

---

## 27. Git

Do not amend:

```text
8cd29a0
```

That commit is valid evidence that v0.1 was blocked.

Create a new commit only after either:

- the real v0.2 empirical run succeeds and official evidence is generated; or
- implementation is complete but another genuine blocker is encountered.

Preferred successful commit:

```text
research: complete VSignal phase 8 baseline-eval-v0.2
```

Push to `origin/main`.
No force push.

Verify CI.

---

## 28. Required final report

Return:

# VSignal Phase 8 v0.2 Report

## Status
PASS / FAIL / BLOCKED

## External-review resolution
Explain why v0.2 uses a segmented exchange-halt exclusion instead of fill,
provider substitution, or changing the full research window.

## Protocol
- baseline-eval-v0.2
- phase8-dataset-v2
- incident id
- excluded interval
- segment A/B
- expected included counts

## Frozen contracts
Confirm Phase 3/4/5/7 and migrations unchanged.

## Dataset
- expected/actual included candles
- per-segment/per-series counts
- hashes
- eight Phase 7 segment dataset versions
- no raw data committed

## Boundary effects
- warm-up reset
- incomplete entries
- INSUFFICIENT_DATA near segment boundary

## Baseline results
TP1 / TP2 / TP3.

## Cost sensitivity

## Period stability
2022 / 2023 / 2024 / 2025.

## Concentration

## Outliers
Confirm corrected top-1%-positive implementation.

## Naive benchmark

## Leakage review
Confirm gate consumed the actual leakage result.

## Research disposition
TP1 / TP2 / TP3 + overall.

## Tests
- ruff
- pytest
- Phase 8 v0.2 tests
- PostgreSQL
- no-lookahead
- concurrency
- migration freezes

## Frozen-code audit
Exact diff result vs `faf2569...`.

## Dependencies
Expected: None.

## Git
- SHA
- message
- working tree
- push

## CI
Exact run.

## Scope
Answer:

`Did you implement any Phase 9+ functionality?`

Expected:

`No.`

## Review handoff

If successful, end exactly:

`Phase 8 baseline-eval-v0.2 is ready for external research review. Phase 9 remains locked until review approval.`

If blocked, state the exact new blocker and keep Phase 8 ACTIVE.

Do not begin Phase 9.
