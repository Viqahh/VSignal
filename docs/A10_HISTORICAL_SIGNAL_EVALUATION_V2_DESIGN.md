# A10A — Historical Signal Evaluation v2: Design & Protocol Freeze

**D129 design freeze, hardened by external review in D130 and D131,
accepted in D132.**

**Status: `DONE / ACCEPTED` (D132) — DESIGN ACCEPTANCE ONLY.** Accepting
A10A accepts the *protocol*, not an implementation.

> **State at the D132 acceptance point** (recorded here as the accepted
> historical record): A10 runtime had not started, no A10 runtime
> existed, no historical evaluation had been run, no dataset had been
> downloaded, and no historical performance number had been produced.
> D132 itself made zero provider calls and zero runtime changes.

> **Current status annotation (added D136, not part of the accepted
> design):** **A10B1 = `DONE / ACCEPTED` (D135)** — the
> `app/historical_evaluation/` outcome core, implemented in D133 and
> hardened in D134. *(At D136, A10B2 was `UNLOCKED / NEXT` and not
> started; it has since been implemented and **accepted — A10B2 =
> `DONE / ACCEPTED` (D155)**, and the production dataset
> `historical-dataset-v0.1` now exists: 28/28 canonical series, 8,342,336
> candles, hash
> `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` —
> dataset identity only, never performance.)* **A10 = `ACTIVE / NOT
> COMPLETE`.** Still true today: **no historical replay has run and no
> historical performance result has been generated.** *The protocol
> semantics in this document remain accepted and unchanged.*

`A10 = ACTIVE` · `A10A = DONE / ACCEPTED` (D132) ·
`A10B = ACTIVE / IMPLEMENTATION` · `A10B1 = DONE / ACCEPTED` (D135) ·
`A10B2 = DONE / ACCEPTED` (D155) ·
`A9 = DONE / ACCEPTED` (unchanged) · `A11-A14 = LOCKED / FUTURE`

**D130 external review:** P0 = 0, P1 = 4, P2 = 3 — all seven closed here.
P1-1 split the causal model into two stages (§4); P1-2 fixed the
outcome-eligibility/reconciliation contradiction (§10.3-§10.5); P1-3
added the date/time-window breakdown and the observation stream
(§14.1, §15); P1-4 replaced the incorrect "structurally unresolvable"
classification with the partial-horizon rule (§5.3). P2-1 froze a
finest-first lower-timeframe map (§9.4); P2-2 froze manual NEWS
population semantics (§17.2); P2-3 separated the deterministic
`ReportCore` from the non-authoritative envelope (§14.3). D129's open
questions are now frozen decisions (§21).

**D131 final hardening** (P0 = 0, P1 = 4, P2 = 1 — all closed):
**P1-1** rejected D130's proposal to modify Phase 7 — `app/backtest` is a
guard-frozen legacy path, so A10 now owns its own seven-timeframe
resolver under a mechanical parity contract (§9.3, §9.3.1, §9.6);
**P1-2** split partial-horizon evidence validation from full-base-candle
ambiguity escalation (§5.3.2); **P1-3** moved warm-up exclusions into a
pre-opportunity tier so the population equations are consistent (§10.5);
**P1-4** separated an evaluated `RISK_REJECTED` outcome from
"risk unavailable" (§10.3.1); **P2-1** froze bar inclusion mechanically
(§5.3.1). **No open design items remain** — F-1 is resolved (§21.7).

**D132 acceptance.** Final design source review: architecture/semantics
**PASS**, **P0 = 0 / P1 = 0 / P2 = 0**. The single remaining D131-era P2
was documentation consistency only — stale D129-era wording in
`reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md` — reconciled in D132
with no runtime design change. **A10A is `DONE / ACCEPTED`; A10B
implementation is `UNLOCKED / NEXT` and has not started.** The frozen
design semantics in this document are unchanged by D132.

## 1. Purpose and scope

A10 answers exactly one question:

> If VSignal's accepted product analysis logic had been applied
> historically under a frozen, causal, reproducible protocol, what
> historical **simulated** signal outcomes would have resulted?

Every A10 output carries `evidence_class = HISTORICAL_SIMULATED`.

**A10 is not**, and its output must never be presented as: forward-observed
performance; actual trading performance; realized account P&L; proof of
profitability; validation of an autonomous trading system; a single global
"VSignal accuracy" number; ML research; probability calibration; or the A12
Performance UI.

A10 owns `HISTORICAL_SIMULATED` only. `FORWARD_OBSERVED` is A11's and is
out of scope (§21). The user-facing Performance surface is A12's (§22).

## 2. Protected-research boundary

Unchanged and untouched by this design:

- `R2C = LOCKED / DO NOT RUN`
- `Phase 12B = LOCKED / DO NOT RUN`
- `2025 MODEL PERFORMANCE = UNCONSUMED`
- `2026 EXTERNAL HOLDOUT = UNTOUCHED`

A10 is a **product** historical-evaluation protocol. Unlocking it is
**not** authorization to resume predictive-model research. The future
implementation must never consume a protected research dataset, read a
protected result, or copy a research-generated performance number into a
product metric. No file under `services/engine/research/` was read while
producing this design, and A10's runtime must not import from it — §20 test 27
freezes a mechanical guard for this.

## 3. Version identities to freeze

Names are frozen here **as design intent**; no runtime constant is created
in D129.

| Concept | Frozen intended identity | Notes |
| --- | --- | --- |
| Historical evaluation protocol | `historical-evaluation-v0.2` | A10's own product identity. Deliberately **not** `backtest-v0.1` — see §11. |
| Historical dataset protocol | `historical-dataset-v0.1` | Plus a content hash per built dataset (§6). |
| Outcome policy | `historical-outcome-policy-v0.2` | Diverges from `backtest-v0.1`'s ambiguity policy — see §9.4. |
| Feature version | `features-v0.2` | Reused unchanged (accepted A8B). |
| Strategy versions | `trend-following-v0.1`, `mean-reversion-v0.1`, `breakout-v0.1`, `news-event-response-v0.1`, `systematic-quant-rules-v0.1` | Reused unchanged (accepted A9B/A9C). |
| Router version | `auto-router-v0.1` | Recorded whenever `AUTO` was requested. |
| Risk version | `risk-v0.3` | Reused unchanged (accepted A9C). |

`backtest-v0.1` and its `win_rate` field keep their existing meaning
untouched. A10 never reinterprets them.

## 4. Causal replay rule — the two-stage model (hardened D130)

D129 described a single "analysis snapshot" produced at `C_k` that also
carried risk geometry. That is **not mechanically coherent**: `risk-v0.3`
geometry is anchored to a reference entry, and the historical reference
entry is `k+1.open` (§8) — a future bar relative to `C_k`. A single-stage
snapshot would therefore either contain future information or make prefix
invariance untestable.

**D130 freezes two distinct causal stages.** Terminology is used
consistently throughout this document.

Let `T_k` be the **open time** of analysis candle `k` and `C_k` its
**close time**.

### Stage A — `HistoricalDecisionSnapshot` (produced at `C_k`)

The immutable decision artifact. It **may use only**:

- candles at indices `<= k`;
- the `FeatureRow` at `k`;
- the manual strategy evaluation, or `AUTO` routing;
- the resulting strategy decision;
- `requested_strategy_family` and `selected_strategy_family`;
- the routing audit when `AUTO`;
- analysis candle identity;
- version provenance.

It **must not** consume `k+1.open`, `k+1.high`, `k+1.low`, `k+1.close`,
`k+1.volume`, or any later candle — directly or transitively.

| Concept | Definition |
| --- | --- |
| **Analysis candle** | Candle `k`, already closed. |
| **Feature history cutoff** | `[k - W + 1 .. k]` inclusive, `W = required_closed_history_bars(timeframe)` (accepted `max(140, bars_per_24h+1)`). No index `> k` is read. |
| **Analysis / reference time** | `reference_time = C_k`, the single injected clock for Stage A, mirroring the accepted A9C single-request-clock discipline. |
| **Strategy evaluation time** | `C_k`. |

**Prefix invariance applies to Stage A, and only to Stage A.** A dataset
truncated immediately after candle `k` must produce a byte-identical
`HistoricalDecisionSnapshot` to the full dataset.

### Stage B — `HistoricalOutcomeSetup` (produced only after Stage A)

Created **after** an immutable `HistoricalDecisionSnapshot` exists. It
receives exactly two inputs:

1. the immutable `HistoricalDecisionSnapshot`;
2. the authoritative historical `NEXT_BAR_OPEN` reference entry — that
   is, `k+1.open` **and nothing else from candle `k+1` or later**.

`risk-v0.3` is evaluated at this stage, from the accepted historical
decision context, the accepted analysis features/candle, the
`NEXT_BAR_OPEN` reference entry, and the accepted trading-style horizon.

| Concept | Definition |
| --- | --- |
| **Entry time** | `entry_time = k+1.open_time`. For a contiguous series `k+1.open_time == C_k`, but this remains a **second logical stage**, never part of Stage A. |
| **Risk creation time** | Stage B. Geometry depends on the snapshot plus `k+1.open`. |
| **Outcome observation start** | `entry_time`. |
| **Expiry time** | `expires_at = C_k + STYLE_HORIZON_SECONDS[trading_style]` (accepted: SCALPING 10 800 s, DAY_TRADE 43 200 s, SWING 432 000 s, POSITION 2 592 000 s). |

`k+1.open` is future information relative to the decision. It is **not**
part of the Decision Snapshot and must never be described as such.

### Stage C — outcome resolution

Runs only after Stage B, against candles from `entry_time` forward
(§9). Future bars are **outcome evidence only** and can never feed back
into Stage A or Stage B.

### Hard invariants

1. No candle with open time `> T_k` may influence Stage A in any way.
2. Only `k+1.open` may additionally influence Stage B.
3. Mutating `k+1.high`, `k+1.low`, `k+1.close`, `k+1.volume`, or any
   candle after `k+1`, must not alter the `HistoricalDecisionSnapshot`
   **or** the risk geometry.
4. Changing only `k+1.open` may alter the reference entry and therefore
   the risk geometry, but must **never** alter the already-produced
   strategy decision or `AUTO` selection.
5. No wall-clock read anywhere in pure evaluation; every boundary comes
   from the dataset or a frozen constant.

Invariants 3 and 4 are frozen as explicit tests (§20.1-§20.3).

## 5. Historical opportunity population

### 5.1 What counts as one opportunity

One opportunity is one tuple:

```
(symbol, timeframe, trading_style, requested_strategy_family, analysis_candle_open_time)
```

A candle `k` becomes a candidate analysis opportunity **iff**:

- it is closed (`is_closed = true`) and passes dataset validation (§6);
- at least `required_closed_history_bars(timeframe)` closed candles exist
  at indices `<= k` within the evaluation window;
- the resulting `FeatureRow` reports `is_ready = true`.

Candles failing the warm-up requirement are counted as
`warmup_excluded` and are **not** opportunities — they never enter any
denominator.

### 5.2 Which combinations are evaluated

All accepted combinations generate candidate opportunities: **4 symbols x
7 timeframes x 4 trading styles x 6 requested strategy families**. There
is no compatibility matrix; `StrategyFamily` is independent of
`TradingStyle` and `Timeframe`.

"Evaluated" here means *a candidate opportunity is generated and
accounted for*, which is not the same as *a directional signal with
target outcomes is produced*. Manual `NEWS` is the explicit case: those
opportunities exist and stay visible in coverage, but produce no
decision and no target outcomes under the accepted historical NEWS
disposition — see §17.2 for the exact frozen behaviour.

### 5.3 Partial-horizon observation (corrected D130)

D129 claimed that `SCALPING` on `H4`/`D1` was *structurally* unresolvable
because the style horizon expires before the first base-timeframe candle
closes. **That was wrong.** It described an artifact of Phase 7's
base-candle `close_time <= expires_at` scan, not an absence of
authoritative market evidence. A8 accepts every TradingStyle x Timeframe
pair, and A10 has authoritative lower-timeframe datasets available.

**Frozen historical v0.2 partial-horizon rule.** When expiry occurs
before the first complete base-timeframe candle closes, A10 must attempt
deterministic **lower-timeframe observation** over the evaluation
interval defined mechanically in §5.3.1, using authoritative accepted
lower-timeframe candles in the finest-first order frozen in §9.4.

Critically, this is **outcome evidence only**. A10 must **not** recompute
features, the strategy decision, `AUTO` routing, or risk geometry on the
lower timeframe. Stage A and Stage B (§4) remain bound to the base
timeframe; only Stage C consults finer data.

### 5.3.1 Mechanical bar inclusion (P2-1, frozen D131)

Ambiguous bracket notation is removed. A lower-timeframe candle is
included as outcome evidence **iff**:

```
candle.open_time  >= entry_time
AND
candle.close_time <= expires_at
```

Evidence occurring inside the final included candle, up to its close at
`expires_at`, is therefore part of the frozen horizon.

### 5.3.2 Two distinct evidence-validation modes (P1-2, frozen D131)

D130 required partial-horizon evidence to satisfy the accepted Phase 7
OHLC-reconstruction rule. **That is invalid when expiry precedes the base
candle's close** — there is no complete base candle to reconstruct. Two
separate modes are therefore frozen.

**Mode A — full-base-candle ambiguity escalation.** When a *complete*
base candle exists and its range contains both barriers, lower-timeframe
evidence may resolve the ordering only if the lower series **fully
reconstructs that complete base candle**:

- exact temporal coverage and expected bar count;
- `lower[0].open_time == base.open_time`;
- `lower[-1].close_time == base.close_time`;
- `lower[0].open == base.open`;
- `lower[-1].close == base.close`;
- `max(lower.high) == base.high`;
- `min(lower.low) == base.low`.

This preserves Phase 7's accepted consistency rule exactly.

**Mode B — partial-horizon observation.** When
`expires_at < first base candle close`, there is intentionally **no**
complete base candle. This path must **not** require OHLC reconstruction
against an unfinished base candle. Instead it requires authoritative
lower-timeframe evidence to cover the evaluation interval **exactly**:

- `first.open_time == entry_time`;
- `last.close_time == expires_at`;
- canonical interval spacing on every lower candle;
- no gaps;
- no overlap;
- all candles share the same symbol and provider;
- `expected_count == (expires_at - entry_time) / lower_timeframe_seconds`
  and the observed count equals it exactly.

Use the finest accepted timeframe that can represent the interval
exactly, preferring `M1`.

#### D134 implementation clarification — convention-aware exact count

*Added D134 by external review. This is a **formula clarification, not a
new outcome semantic**, and no version identity is bumped:
`historical-evaluation-v0.2`, `historical-dataset-v0.1` and
`historical-outcome-policy-v0.2` are unchanged. The accepted rule stands
exactly as written above — exact, gap-free authoritative coverage of the
whole evaluation horizon, otherwise `INSUFFICIENT_DATA`.*

The count formula written above,
`(expires_at - entry_time) / lower_timeframe_seconds`, is mechanically
incomplete for candle systems whose close time is inclusive:

```
close_time = open_time + interval - epsilon
```

The accepted `expires_at` is `analysis_candle.close_time + horizon`, so
with Binance's convention (`epsilon = 1 ms`) a 3-hour `SCALPING` horizon
spans `10 799.999 s`, not `10 800 s`, and the quotient is never a whole
number. Applied literally the rule would reject every partial horizon it
exists to resolve.

The convention-aware count is:

```
epsilon           = lower_candle_interval
                  - (first.close_time - first.open_time)
covered_duration  = (expires_at - entry_time) + epsilon

require  covered_duration % lower_interval == 0
expected_count   = covered_duration / lower_interval
```

together with the already-accepted structural requirements, all of which
still apply unchanged:

```
first.open_time == entry_time
last.close_time == expires_at
canonical interval spacing
no gaps
no overlap
same symbol / provider
observed count == expected_count
```

Notes:

- Binance's current epsilon is **1 ms**, but the runtime **derives it from
  the authoritative candles themselves**
  (`interval - (first.close_time - first.open_time)`) rather than
  hard-coding it, so the rule stays correct if the convention ever becomes
  `close_time = open_time + interval`.
- Exact gap-free coverage remains **mandatory**; any shortfall is
  `INSUFFICIENT_DATA`.

Implemented in A10B1 (D133) and accepted by external review in D134.

**Resolution rule (both modes).** If the required coverage holds, resolve
the barriers from that evidence. If it does not, the target state is
`INSUFFICIENT_DATA`. Never fabricate what happened inside an uncovered
interval.

**`structurally_unresolvable` is now reserved** for the case where *no*
accepted authoritative observation granularity can represent the frozen
horizon at all. With `M1` (60 s) as the finest accepted granularity and
`SCALPING` (10 800 s) as the shortest accepted horizon, **no accepted
combination is structurally unresolvable in
`historical-evaluation-v0.2`** — the category is retained as a defensive,
expected-zero coverage bucket, not as a classification of `SCALPING` on
`H4`/`D1`.

Consequently `SCALPING` + `H4` and `SCALPING` + `D1` are ordinary
evaluable combinations whose outcomes resolve from `M1`-grade evidence
where that evidence is complete, and report `INSUFFICIENT_DATA` where it
is not.

### 5.4 Duplicate prevention and opportunity identity

Deterministic opportunity identity, SHA-256 over a canonical string:

```
historical-opportunity-v0.1
<dataset_hash>
<symbol>
<timeframe>
<trading_style>
<requested_strategy_family>
<analysis_candle_open_time UTC isoformat timespec=seconds>
```

joined by `\n`. Properties:

- the same logical opportunity can never be counted twice, however many
  times the evaluation is re-run;
- `selected_strategy_family` is deliberately **excluded** from identity —
  it is an *outcome* of routing, not an input, so including it would let a
  routing change silently mint a "new" opportunity;
- `dataset_hash` is included so results from different datasets are never
  pooled by accident.

This is **historical-evaluation identity only**. It is explicitly **not**
the A11 production forward-signal identity, which A11 owns.

### 5.5 AUTO and manual are separate populations

A requested `AUTO` observation and a manually requested observation of the
same family at the same candle are **different opportunities** (they
differ in `requested_strategy_family`) and belong to **separate
populations**. They must never be pooled into one denominator: doing so
would double-count the same market moment and inflate sample size.

For `AUTO`, both identities are always retained:
`requested_strategy_family = AUTO` **and** `selected_strategy_family =
<the family that actually executed>`.

## 6. Dataset protocol (`historical-dataset-v0.1`)

A **new** product dataset, acquired fresh from authoritative Binance Spot
history. It must not consume any protected research dataset or result.

### 6.1 Frozen window

```
2022-01-01T00:00:00Z  (inclusive)
2025-01-01T00:00:00Z  (exclusive)
```

Three full UTC calendar years: 2022, 2023, 2024.

**Why this window.** It ends strictly before 2025, so it cannot consume
the protected 2025 model-performance material, and it is far clear of the
2026 external holdout. It is long enough to contain multiple market
regimes rather than one trend. The window is a **date range only** — A10
acquires its own candles directly from Binance and reads no research
artifact; any overlap with a research period is incidental and confers no
data reuse.

### 6.2 Frozen acquisition rules

- **Symbols:** `BTCUSDT`, `ETHUSDT`, `BNBUSDT`, `SOLUSDT`.
- **Timeframes:** `M1`, `M5`, `M15`, `M30`, `H1`, `H4`, `D1`.
- **Provider identity:** Binance Spot public klines, recorded explicitly
  in the dataset manifest. Substituting a different provider is
  forbidden.
- **Closed candles only.** Any candle whose close time is not strictly
  within the window, or which is not closed, is discarded.
- **Pagination:** ascending by open time, deterministic page size,
  half-open `[start, end)` request windows; the last open time of a page
  determines the next page's start. Re-requesting a page must not
  duplicate a candle.
- **Normalization/validation:** reuse the accepted
  `app.market_data` parsing/validation unmodified — exact UTC timestamps,
  `Decimal` prices, monotonically increasing open times, exact interval
  spacing.
- **Deterministic ordering:** `(symbol, timeframe, open_time)` ascending.
  Provider response ordering is never authoritative — the dataset is
  re-sorted canonically before hashing.

### 6.3 Gaps and discontinuities — never manufactured

A discontinuity (a missing expected candle) must be **exposed**, never
repaired. The protocol explicitly forbids: filling missing candles,
interpolating, forward-filling, manufacturing synthetic OHLCV, and
substituting another provider.

A detected gap is recorded in the manifest as
`(symbol, timeframe, expected_open_time, missing_bar_count)`.

**Contiguous segments (clarified D130).** The accepted `app.market_data`
sequence validation requires exact interval spacing, which a recorded gap
would otherwise violate. The two coexist as follows — the dataset builder
must:

- discover and record every discontinuity;
- partition each `(symbol, timeframe)` series into **contiguous validated
  segments** at those discontinuities;
- run the accepted candle validation **within each contiguous segment**,
  never across a gap;
- **never concatenate across a gap** for feature warm-up;
- **never** let an opportunity's warm-up window span a gap;
- **never** treat a later candle as if it were the missing next bar.

Downstream consequences:

- an opportunity whose warm-up window spans a gap is excluded as
  `warmup_excluded_gap` (its features would be computed on a
  discontinuous series);
- an opportunity whose reference entry falls in a gap is
  outcome-ineligible with `REFERENCE_ENTRY_UNAVAILABLE` (§8);
- for outcome evaluation crossing a gap: **if the missing interval could
  contain unobserved barrier evidence before the outcome resolves, the
  target state is `INSUFFICIENT_DATA`.** What happened inside a gap is
  never fabricated, and a gap is never silently treated as "no touch".

### 6.4 Dataset identity

```
dataset_hash = SHA-256 over:
  "historical-dataset-v0.1\n"
  provider identity
  window start / window end
  for each (symbol, timeframe) in canonical sorted order:
    symbol, timeframe, candle count, first open_time, last open_time,
    and the canonical serialization of every candle's
    (open_time, open, high, low, close, volume)
```

Prices are serialized as context-independent canonical `Decimal` strings
(reusing the accepted `app.backtest.canonical.canonical_decimal`
discipline), so hashing never depends on float formatting or `Decimal`
context. Identical input candles always produce an identical hash.

**D129 downloads nothing.** This is protocol design only.

## 7. Volume and sample-size expectations

Approximate per-symbol candle counts over the frozen 3-year window, so
sample sizes are understood before any run:

| Timeframe | ~candles / symbol | ~candles / 4 symbols |
| --- | --- | --- |
| `M1` | ~1 577 000 | ~6 300 000 |
| `M5` | ~315 400 | ~1 262 000 |
| `M15` | ~105 100 | ~420 000 |
| `M30` | ~52 600 | ~210 000 |
| `H1` | ~26 300 | ~105 000 |
| `H4` | ~6 600 | ~26 300 |
| `D1` | ~1 095 | ~4 400 |

`D1` yields a genuinely small population (~4 400 candidate candles before
warm-up, style and family fan-out). That is a real limitation of the data,
not a defect — and it is exactly why §10 makes sample size mandatory
next to every rate. The implementation may need batching/streaming for
`M1`; that is an engineering concern which must not change any frozen
semantic.

## 8. Historical reference-entry policy

**Reuse the accepted Phase 7 `NEXT_BAR_OPEN` policy.** It is already
externally reviewed and semantically correct for A10, and duplicating a
second ad-hoc execution/reference resolver is forbidden.

| Question | Frozen answer |
| --- | --- |
| Analysis happens at (Stage A) | `C_k`, the close time of analysis candle `k`. |
| Reference entry determined at (Stage B) | the **open of candle `k + 1`** (`NEXT_BAR_OPEN`), and nothing else from `k+1` or later. |
| Is `NEXT_BAR_OPEN` reused? | **Yes**, unchanged. |
| If candle `k + 1` is unavailable | the observation is **outcome-ineligible** with stable reason `REFERENCE_ENTRY_UNAVAILABLE`. It has **no** target outcomes at all — see §10.3. No substitute price is invented, and `candle.close` is never promoted into a reference entry. |
| Gaps | if candle `k + 1` is missing per §6.3, the same ineligible path applies. A gap is never bridged by using a later bar's open as if it were the next bar. |
| Price arithmetic | `Decimal` end to end. No float ever becomes a canonical price. |

**The simulated reference entry is not a user fill.** It models where a
decision taken at `C_k` would first have been actionable. It does not
assert that an order was placed, that this price was obtainable, or that
spread/slippage/liquidity/fees matched any assumption.

This differs from live A9C, where the reference entry is an authoritative
`ReferenceQuote` from the Binance last-trade endpoint. That live service
has no historical equivalent, so A10 substitutes `NEXT_BAR_OPEN` and must
**label the divergence explicitly** in every report (§11).

## 9. Outcome model (`historical-outcome-policy-v0.2`)

### 9.1 Target-level states

`TP1`, `TP2` and `TP3` are evaluated **separately**; a signal is never
reduced to one WIN/LOSS field. Allowed states:

```
OPEN
TP_HIT
SL_HIT
EXPIRED
AMBIGUOUS
INSUFFICIENT_DATA
```

`OPEN` is **not** expected in A10: a historical evaluation over a closed
window always has a determinate horizon. It exists in the state set for
symmetry with A7/A11 and must be reported as `0` rather than omitted.

### 9.2 Frozen transition semantics

For one target price `P`, stop `S`, side, entry index `k + 1`, expiry
`expires_at`, scanning candles forward from `k + 1` while
`close_time <= expires_at`:

| Situation | State |
| --- | --- |
| Horizon contains no candle | `INSUFFICIENT_DATA` |
| A candle touches `P` before any candle touches `S` | `TP_HIT` |
| A candle touches `S` before any candle touches `P` | `SL_HIT` |
| One candle's range spans **both** `P` and `S`, and a fully covering lower-timeframe series resolves the order | `TP_HIT` / `SL_HIT` per the lower-timeframe evidence |
| One candle spans both, and ordering **cannot** be established | **`AMBIGUOUS`** |
| No barrier touched, and the dataset fully covers `expires_at` | `EXPIRED` |
| No barrier touched, and the dataset is truncated before `expires_at` | `INSUFFICIENT_DATA` |

TP1/TP2/TP3 resolve independently against the same stop, so
`TP1 = TP_HIT, TP2 = SL_HIT, TP3 = SL_HIT` is a normal, expected result.

### 9.3 A10 owns its historical resolver (resolved D131)

D129/D130 assumed `app.backtest.barriers.resolve_target()` could be
reused directly. **It cannot** — see §9.6. `historical-outcome-policy-v0.2`
therefore owns its own seven-timeframe historical resolver inside the
future sibling package, in `historical_evaluation/outcomes.py`.

This is an intentional, versioned A10 policy component. It is **not** an
in-place change to `backtest-v0.1`, and Phase 7 remains byte-identical.

The A10 resolver:

- supports all seven accepted timeframes (`M1`, `M5`, `M15`, `M30`,
  `H1`, `H4`, `D1`) using the accepted
  `app.trading_modes.domain.TIMEFRAME_SECONDS_V2`;
- preserves the accepted open-first barrier semantics wherever A10 has
  not explicitly diverged;
- **must not** import private Phase 7 functions (`_scan`,
  `_covering_slice`, `_resolve_ambiguous`);
- **must not** monkey-patch `TIMEFRAME_SECONDS`;
- **must not** mutate Phase 7 in any way.

It may reuse stable **public** primitives: `Candle`,
`TIMEFRAME_SECONDS_V2`, canonical `Decimal` serialization, and the
accepted strategy/risk public contracts. Importing a public symbol is
read-only and alters no frozen file.

### 9.3.1 Phase 7 parity contract

Because A10 owns its resolver, the future implementation must prove
**mechanical parity** with `app.backtest.barriers.resolve_target()` for
the overlapping legacy semantics — differential tests over `M15`, `H1`
and `H4` where no intentional A10 divergence applies. Exact parity is
required for:

| Case | Requirement |
| --- | --- |
| BUY target intrabar | exact parity |
| SELL target intrabar | exact parity |
| Stop intrabar | exact parity |
| Target gap | exact parity |
| Stop gap | exact parity |
| Expiration | exact parity |
| Insufficient data | exact parity |
| Lower-timeframe target resolution | exact parity |
| Lower-timeframe stop resolution | exact parity |

Exactly **three** intentional divergences are permitted, each explicit
and test-isolated:

1. **Unresolved ambiguity** — Phase 7 yields `AMBIGUOUS_SL_FIRST` /
   `LOSS`; A10 yields `AMBIGUOUS` (§9.4).
2. **Expanded timeframes** — A10 additionally supports `M1`, `M5`,
   `M30`, `D1`.
3. **Partial-horizon observation** — A10 can resolve before a base candle
   closes (§5.3).

**No other semantic divergence is permitted.** An implementation that
cannot prove this parity fails review.

### 9.4 Two explicit, required divergences from `backtest-v0.1`

**Divergence 1 — `AMBIGUOUS` becomes a first-class state.**
`backtest-v0.1`'s frozen `LOWER_TIMEFRAME_THEN_SL_FIRST` policy collapses
unresolvable ambiguity into `Outcome.LOSS`, carrying
`Resolution.AMBIGUOUS_SL_FIRST`. That is correct for a conservative
research backtest, but for a **product** win-rate statistic it would
silently convert "we do not know" into "a loss", biasing `TP-vs-SL Win
Rate` downward and violating A7's rule that an unevaluable result must
never be coerced into a resolved outcome.

`historical-outcome-policy-v0.2` therefore maps `Outcome.LOSS` carrying
`Resolution.AMBIGUOUS_SL_FIRST` to **`AMBIGUOUS`**, and excludes it from
the `TP-vs-SL` denominator. All other resolutions map directly:

| Phase 7 `Outcome` / `Resolution` | A10 target state |
| --- | --- |
| `WIN` (any resolution) | `TP_HIT` |
| `LOSS` with `STOP_INTRABAR` / `STOP_GAP` / `LOWER_TIMEFRAME_STOP` | `SL_HIT` |
| `LOSS` with `AMBIGUOUS_SL_FIRST` | **`AMBIGUOUS`** |
| `EXPIRED` | `EXPIRED` |
| `INSUFFICIENT_DATA` | `INSUFFICIENT_DATA` |

`backtest-v0.1` itself is **not** modified. This mapping lives entirely in
A10 and is the reason A10 needs its own outcome-policy version. A7 §6.8
explicitly anticipated this.

**Divergence 2 — the lower-timeframe preference map must cover seven
timeframes, finest-first.** Phase 7's frozen `LOWER_TIMEFRAME_PREFERENCE`
covers only `H4`/`H1`/`M15` — its three-timeframe universe. A10 spans
seven, so it declares its own frozen map (an immutable
`MappingProxyType` over tuples, mirroring the accepted precedent).

**The order is finest-first, and that ordering is load-bearing.** Phase 7's
`_resolve_ambiguous()` iterates the candidates, and on the **first
fully-covering candidate** it returns immediately — including when that
candidate is *itself* ambiguous at its own granularity, in which case the
result is `AMBIGUOUS_SL_FIRST`. It does **not** continue descending to
finer data. A coarse-first order (as proposed in D129) would therefore
lock in the coarsest usable granularity and forfeit resolution that finer
data could have provided. Frozen map:

```
D1  -> (M1, M5, M15, M30, H1, H4)
H4  -> (M1, M5, M15, M30, H1)
H1  -> (M1, M5, M15, M30)
M30 -> (M1, M5, M15)
M15 -> (M1, M5)
M5  -> (M1,)
M1  -> ()
```

This order is for **outcome evidence only** — it never affects features,
strategy, routing, or risk geometry.

A candidate is usable only when the accepted coverage requirements pass:
exact expected bar count, first lower open == base open time, final lower
close == base close time, and exact OHLC reconstruction
(`lower[0].open == base.open`, `lower[-1].close == base.close`,
`max(high) == base.high`, `min(low) == base.low`). If the finest
candidate is unavailable or inconsistent, the next candidate may be
tried. `M1` has no lower timeframe, so `M1` ambiguity is irreducible and
resolves to `AMBIGUOUS` — reported honestly, never guessed.

Phase 7's own map is left untouched.

### 9.6 Integration finding F-1 — RESOLVED (D131)

**Finding.** `app/backtest/barriers.py` resolves
`base_seconds = TIMEFRAME_SECONDS[base_timeframe]` from
`app.market_data.symbols.TIMEFRAME_SECONDS`, the frozen **v1
three-timeframe** map `{M15: 900, H1: 3600, H4: 14400}`. Calling
`resolve_target()` with a base timeframe of `M1`, `M5`, `M30` or `D1` —
or with any of those as a lower candidate — raises `KeyError` the moment
ambiguity escalation triggers.

**D130 recommended injecting an optional `timeframe_seconds` mapping into
the Phase 7 resolver. That recommendation is REJECTED (D131); it was
wrong.**

`services/engine/app/backtest` is an explicitly frozen legacy production
path. It appears in `_FROZEN_LEGACY_PRODUCTION_PATHS`, asserted
identically by six independent research guard modules
(`research/ml_model/verify.py`, `research/r2_model/verify.py`,
`research/ml_economic_target/verify.py`, `research/r2_dataset/leakage.py`,
and the `baseline_diagnosis` / `ml_dataset` no-production-change guards),
and pinned by `services/engine/tests/test_historical_guard_scope.py`.
Adding a parameter to `resolve_target()` — even a backwards-compatible
one — would change a guarded file and either break those guards or force
a baseline-SHA move. **Neither is acceptable.**

**Frozen resolution.** A10 owns its own historical resolver in
`historical_evaluation/outcomes.py` (§9.3), under a mechanical Phase 7
parity contract (§9.3.1). Consequently:

- **no change** to `services/engine/app/backtest/`;
- **no change** to `services/engine/tests/backtest/`;
- **no change** to any historical guard or baseline SHA;
- Phase 7 remains **byte-identical** and the historical research guards
  stay green.

This supersedes D130 §9.6 and D130 §21.7 in full.

## 10. Metrics, denominators and coverage

### 10.1 TP-vs-SL Win Rate

The accepted A7 semantic is preserved **exactly**:

```
TP-vs-SL Win Rate = tp_hits / (tp_hits + sl_hits)
```

Reported separately per target level: **TP1-vs-SL**, **TP2-vs-SL**,
**TP3-vs-SL**, each with its own sample size.

It is **not** accuracy, model accuracy, prediction probability,
profitability probability, or confidence, and must never be labeled as
any of those.

**Excluded from the denominator, always:** `NO_TRADE`, `UNAVAILABLE`,
`OPEN`, `EXPIRED`, `AMBIGUOUS`, `INSUFFICIENT_DATA`, and any
non-outcome-eligible analysis. A signal missing any field required by the
outcome policy is not outcome-eligible.

**Zero denominator returns `null` / unavailable** — never `0%`, never
`100%`, never `NaN`, never a division by zero. This is a typed
`Optional`, not a sentinel number.

### 10.2 Supporting rates

```
Resolution Rate = (tp_hits + sl_hits) / (tp_hits + sl_hits + expired + ambiguous)
Expired Rate    = expired  / (tp_hits + sl_hits + expired + ambiguous)
Ambiguous Rate  = ambiguous / (tp_hits + sl_hits + expired + ambiguous)
Signal Coverage = outcome_eligible / total_candidate_opportunities
```

Each obeys the same zero-denominator rule. Signal Coverage is specified
in full in §10.6; `total_evaluation_slots` is never its denominator.

### 10.3 Outcome eligibility and Stage-B classification (hardened D131)

An observation is classified exactly once, into mutually exclusive
buckets. Two corrections from D130 are frozen here.

**Correction 1 (P1-3).** D130 both said warm-up exclusions are *not*
opportunities and included them in `total_candidate_opportunities`. Those
contradict. Warm-up exclusions are now kept in a separate
pre-opportunity tier (§10.5).

**Correction 2 (P1-4).** D130 conflated *a risk evaluation that
legitimately rejected a setup* with *risk unavailable*. They are
different: the accepted `risk-v0.3` returning a non-actionable plan with
a stable reason such as `ATR_TOO_SMALL` or `STOP_TOO_WIDE` is a
**successful** risk evaluation, not an unavailable one.

### 10.3.1 Frozen Stage-B classification

For an **analysis-available, directional** strategy decision:

1. **If `NEXT_BAR_OPEN` does not exist** → `REFERENCE_ENTRY_UNAVAILABLE`.
2. **Else run accepted `risk-v0.3`.** If the final risk decision is
   directional and carries every required authoritative field — `entry`,
   `stop`, `TP1`, `TP2`, `TP3`, `expires_at` — then
   **`outcome_eligible = true`**.
3. **If `risk-v0.3` returns a legitimate non-actionable plan** — final
   risk direction `NO_TRADE`, and/or an accepted rejection reason such as
   `ATR_TOO_SMALL` / `STOP_TOO_WIDE` — classify as **`RISK_REJECTED`**,
   preserving the exact accepted risk reason code. This is: analysis
   available, strategy directional, risk **evaluated successfully**,
   outcome ineligible. It is **not** "risk unavailable".
4. **Manual `NEWS` and true analysis-unavailable remain separate**
   (`HISTORICAL_NEWS_UNSUPPORTED`, §17.2).

**`NO_TRADE` produced by the strategy itself** is `strategy_no_trade` and
must **never** be misclassified as `RISK_REJECTED`.

**`RISK_SCENARIO_UNAVAILABLE` is removed as a routine bucket.** It may be
reintroduced only if a genuinely distinct deterministic failure mode is
identified and explicitly justified — never merely because the risk
engine returned `NO_TRADE`.

### 10.3.2 Target states belong only to eligible observations

An outcome-ineligible observation:

- remains visible in coverage counts;
- has **absent / `None`** TP1/TP2/TP3 states — never
  `INSUFFICIENT_DATA`;
- contributes **no** target-state count;
- enters **no** `TP-vs-SL` or target-state denominator.

Target-level `INSUFFICIENT_DATA` is reserved for an observation that *is*
outcome-eligible — decision, reference entry and full risk geometry all
exist — but whose future authoritative evidence is incomplete (truncated
horizon, uncovered gap, or incomplete partial-horizon coverage per
§5.3.2).

### 10.4 Mandatory population counts

```
# pre-opportunity tier (diagnostic)
total_evaluation_slots
  warmup_excluded
  warmup_excluded_gap
  total_candidate_opportunities

# decision-opportunity tier
total_candidate_opportunities
  analysis_unavailable
    historical_news_unsupported
  analysis_available
    strategy_no_trade
    strategy_directional
      reference_entry_unavailable
      risk_rejected            (+ accepted risk reason code retained)
      outcome_eligible

per target level (TP1/TP2/TP3):
  tp_hit
  sl_hit
  expired
  ambiguous
  insufficient_data
  open                          (expected 0 in a closed historical window)
```

### 10.5 Frozen reconciliation equations

Mutually exclusive partitions; every identity must hold **exactly**. A
report that cannot reconcile is a **failure**, not a warning.

**(1) Pre-opportunity tier**

```
total_evaluation_slots
  = warmup_excluded
  + warmup_excluded_gap
  + total_candidate_opportunities
```

`total_evaluation_slots` is an **optional diagnostic** count. Warm-up
exclusions remain auditable and are reported, but they are **not**
decision opportunities and never enter the Signal Coverage or `TP-vs-SL`
denominators.

**(2) Candidate opportunities**

```
total_candidate_opportunities
  = analysis_unavailable
  + analysis_available
```

**(3) Available analyses**

```
analysis_available
  = strategy_no_trade
  + strategy_directional
```

**(4) Directional strategy decisions**

```
strategy_directional
  = reference_entry_unavailable
  + risk_rejected
  + outcome_eligible
```

**(5) Global ineligible count (if retained)**

```
outcome_ineligible
  = analysis_unavailable
  + strategy_no_trade
  + reference_entry_unavailable
  + risk_rejected
```

**(6) The closing identity**

```
total_candidate_opportunities
  = outcome_eligible
  + outcome_ineligible
```

**(7) Target outcome population — per target level, independently**

```
tp_hit + sl_hit + expired + ambiguous + insufficient_data + open
  = outcome_eligible
```

Equations (1)-(7) are mutually possible precisely because warm-up
exclusions sit in the pre-opportunity tier and outcome-ineligible
observations contribute no target states.

### 10.6 Signal Coverage

```
Signal Coverage = outcome_eligible / total_candidate_opportunities
```

This is the accepted A7 concept — "the proportion of decision
opportunities that actually produced an actionable, outcome-eligible
signal" — expressed with A10's exact frozen names. The denominator is
`total_candidate_opportunities`; **`total_evaluation_slots` must never be
used as the Signal Coverage denominator.**

A zero denominator returns **`null`**. Signal Coverage is always reported
paired with its explicit `numerator`, `denominator` and count context,
never as a bare percentage.

## 11. Risk geometry — measurement, not optimization

A10 evaluates the **currently accepted** A9/A8 risk semantics
(`risk-v0.3` over `STYLE_HORIZON_SECONDS`) unchanged.

Explicitly forbidden in A10: retuning stop distance, ATR buffers, TP
multiples, holding horizons, or strategy thresholds because historical
results look better or worse. **Historical evaluation is measurement, not
parameter optimization.** Any parameter change is a separate,
externally-reviewed strategy/risk decision with its own version bump — it
is never a byproduct of looking at A10 output.

Every historical observation preserves full provenance:
`feature_version`, `strategy_version`, `risk_version`,
`router_version` (when `AUTO`), `historical_evaluation_version`,
`outcome_policy_version`, `dataset_hash`, plus the
`NEXT_BAR_OPEN`-vs-`ReferenceQuote` divergence label from §8.

## 12. Determinism and reproducibility

Frozen requirements for the future implementation:

1. **Stable iteration order** — canonical sort by
   `(symbol, timeframe, trading_style, requested_strategy_family, analysis_candle_open_time)`.
   Never dict/set iteration order, never provider response order.
2. **Stable hashing** — SHA-256 over canonical UTF-8 strings;
   `Decimal` serialized context-independently.
3. **Stable dataset identity** — §6.4.
4. **UTC only** — every timestamp timezone-aware UTC; a naive or
   non-UTC datetime is an error, not silently coerced.
5. **Decimal-safe price math** — no float in any price path.
6. **No wall-clock dependence** in pure evaluation; every boundary comes
   from the dataset or a frozen constant.
7. **Injectable/frozen evaluation boundaries** — window, expiry and
   reference time are inputs, never ambient state.
8. **Same input => same output**, byte-identical, across processes and
   machines.

## 13. A10 package boundary (design only)

Proposed sibling package, consistent with the accepted A8/A9 precedent of
a new sibling rather than edits to frozen packages:

```
services/engine/app/historical_evaluation/
  domain.py       evidence class, version identities, frozen enums/policies
  dataset.py      acquisition + validation + manifest + hashing protocol
  opportunities.py opportunity generation, identity, warm-up/eligibility
  replay.py       causal per-opportunity replay (analysis snapshot)
  outcomes.py     target-level resolution; Phase 7 reuse + the v0.2 mapping
  aggregation.py  deterministic counts, rates, breakdowns, reconciliation
  report.py       the report contract (§14)
  errors.py       stable error codes
```

`outcomes.py` owns `historical-outcome-policy-v0.2`, including the A10
resolver (§9.3) and the finest-first lower-timeframe map (§9.4).

**Reuse by import, never by copy.** The implementation must import and
reuse unmodified: `app.market_data` (parsing/validation/provider),
`app.trading_modes` (`features-v0.2`, timeframe domain, warm-up rule,
`TIMEFRAME_SECONDS_V2`), `app.multi_strategy` (strategy families, `AUTO`
router, `risk-v0.3`), and the public
`app.backtest.canonical.canonical_decimal`. It must **not** fork feature
formulas, strategy formulas, the `AUTO` router, or risk formulas.

**One explicitly justified exception (D131).** Barrier resolution is
**not** reused from Phase 7 and is instead owned by `outcomes.py`. This
is forced, not preferred: `services/engine/app/backtest` is a frozen
legacy production path guarded by six research modules, so it cannot be
extended to the seven-timeframe domain (§9.6). The exception is bounded
by the mechanical Phase 7 parity contract in §9.3.1, which permits
exactly three intentional divergences and no others. `outcomes.py` must
not import Phase 7 private functions (`_scan`, `_covering_slice`,
`_resolve_ambiguous`), must not monkey-patch `TIMEFRAME_SECONDS`, and
must not mutate or depend on any private Phase 7 implementation detail.

Packaging must add exactly one `[tool.setuptools] packages` entry with an
offline import regression, mirroring the accepted A8B/A9B precedent.

## 14. Artifact contract (design only — no serialization implemented)

D130 splits the artifact into a **deterministic observation stream**, a
**deterministic report core**, and a **non-authoritative envelope**.

### 14.1 `HistoricalObservation` — the deterministic source record

Aggregates are derived **from** this stream, never the other way round.
Retaining observations (rather than pre-materializing every possible
window combination) is what makes arbitrary future A12 sub-window
filtering possible **without rerunning the evaluation and without
changing any strategy decision**.

```
observation_id                      (= the opportunity identity, §5.4)
evidence_class = "HISTORICAL_SIMULATED"

# temporal identity (UTC, mandatory - P1-3)
analysis_candle_open_time           (T_k)
analysis_reference_time             (C_k)
entry_time                          (k+1.open_time, when Stage B exists)
expires_at

symbol / timeframe / trading_style
requested_strategy_family / selected_strategy_family
direction                           (BUY / SELL / NO_TRADE)
analysis_status                     (AVAILABLE / UNAVAILABLE + stable reason)

outcome_eligible                    (bool)
outcome_ineligible_reason           (stable code or None, §10.3.1:
                                     HISTORICAL_NEWS_UNSUPPORTED |
                                     STRATEGY_NO_TRADE |
                                     REFERENCE_ENTRY_UNAVAILABLE |
                                     RISK_REJECTED)
risk_reason_code                    (the exact accepted risk-v0.3 reason,
                                     e.g. ATR_TOO_SMALL / STOP_TOO_WIDE,
                                     retained when RISK_REJECTED)

tp1 / tp2 / tp3                     (target state, or ABSENT when ineligible)

feature_version / strategy_version / risk_version / router_version
outcome_policy_version / historical_evaluation_version / dataset_hash
```

Every timestamp is timezone-aware UTC. Because `analysis_reference_time`
is retained per observation, any UTC sub-window can be aggregated later
by filtering the stream.

### 14.2 `HistoricalEvaluationReportCore` — deterministic canonical content

```
evidence_class = "HISTORICAL_SIMULATED"        (fixed Literal)
historical_evaluation_version
outcome_policy_version
dataset_version / dataset_hash
evaluation_identity
evaluation_window_start / evaluation_window_end (UTC)
symbols / timeframes / trading_styles / requested_strategy_families
feature_version / strategy_versions / risk_version / router_version
reference_entry_policy = "NEXT_BAR_OPEN"        (+ divergence label, §8)

population counts                               (§10.4)
total_evaluation_slots                          (optional diagnostic, §10.5)
reconciliation results                          (§10.5, equations 1-7)
signal_coverage                                 (+ numerator/denominator, §10.6)

tp1_vs_sl: { win_rate: Decimal|null, tp_hit, sl_hit, sample_size }
tp2_vs_sl: { ... }
tp3_vs_sl: { ... }
resolution_rate / expired_rate / ambiguous_rate  (each + sample size)

breakdowns                                       (§15)
warnings / degradations                          (gaps, truncation, partial-horizon shortfalls)
news_historical_support_disposition              (§17)
```

`evaluation_identity` is derived deterministically from
`(historical_evaluation_version, outcome_policy_version, dataset_hash,
evaluation window, sorted selection universe)` — **never** from a wall
clock — so re-running the same evaluation yields the same identity.

Every rate field is `Decimal | None` and is structurally paired with its
`sample_size` in the same object, so a rate can never be serialized,
transported, or displayed without its `n`.

### 14.3 `HistoricalEvaluationEnvelope` — non-authoritative metadata (P2-3)

```
core: HistoricalEvaluationReportCore
generated_at: datetime | None       (operational metadata only)
```

D129 simultaneously demanded byte-identical reports and permitted a
non-deterministic `generated_at`. D130 separates the two concepts:

- **the reproducibility assertion applies to `ReportCore` only** — same
  input must produce byte-identical `ReportCore` serialization;
- `evaluation_identity`, the dataset hash, and every report hash are
  computed over **CORE only**;
- `generated_at` must never influence the evaluation identity, any
  metric, or any hash, and is explicitly **not** part of the
  reproducibility assertion;
- implementations that do not need operational metadata may omit the
  envelope and `generated_at` entirely.

## 15. Required breakdowns

Deterministic aggregation along the accepted product dimensions:

```
symbol
timeframe
trading_style
requested_strategy_family
selected_strategy_family
direction              (BUY / SELL)
target level           (TP1 / TP2 / TP3)
date/time window       (UTC — see below)
```

**Date/time window is a required breakdown/filter dimension** (accepted
A7). A10 satisfies it by retaining `analysis_reference_time` on every
`HistoricalObservation` (§14.1), so any arbitrary UTC sub-window can be
aggregated later from the same frozen observations — without rerunning
the evaluation and without changing any strategy decision. The summary
report **may** additionally carry fixed UTC calendar-year breakdowns for
`2022`, `2023` and `2024`, but those are a convenience, **never** a
substitute for retaining per-observation timestamps. A10 does not
pre-materialize every possible window combination, and D130 builds no
A12 UI.

`AUTO` observations retain **both** `requested_strategy_family = AUTO` and
`selected_strategy_family = <actual family>`. They must never be collapsed
into an opaque `AUTO` bucket that hides what actually executed; a consumer
must always be able to see, for example, "AUTO routed to BREAKOUT 412
times, TP1-vs-SL 58.2% (n=213)".

Every breakdown carries its own full count set and obeys the same
zero-denominator and sample-size rules. Breakdown sums must reconcile to
the totals (§10.5).

**No global "VSignal accuracy" number is produced**, at any level.

## 16. AUTO historical semantics

Historical `AUTO` replay preserves the accepted A9B router exactly:

```
NEWS -> BREAKOUT -> TREND_FOLLOWING -> MEAN_REVERSION -> SYSTEMATIC_QUANT
```

with accepted **select-once / evaluate-once** semantics: family selection
happens exactly once per opportunity, and a selected available family
returning `NO_TRADE` **never** falls through to a lower-priority family.
`NEWS` unavailability is the one accepted degradation exception, handled
by the accepted router, not by a new historical rule.

Each historical `AUTO` observation records:
`router_version`, `selection_reason`, `news_status`,
`news_degradation_reason`, `requested_strategy_family = AUTO`, and
`selected_strategy_family`.

**No LLM may select a strategy historically.** Routing is deterministic
and server-owned.

## 17. NEWS historical-support disposition

### Disposition: **UNSUPPORTED in `historical-evaluation-v0.2`.**

A reproducible authoritative historical NEWS event archive cannot
currently be guaranteed, so manual `NEWS` historical metrics must **not**
be produced. Reasons, stated honestly:

1. **No reproducibility guarantee.** The live provider is a current-news
   API, not a frozen archive. A query for a past window issued today can
   return a different set than the same query issued tomorrow as articles
   are added, amended, removed, or re-URLed. A10 requires
   same-input/same-output (§12).
2. **Event identity is not stable enough.** The accepted deterministic
   `event_id` is derived from `symbol + url + published_at`. A changed or
   redirected URL mints a different identity for the same article,
   breaking dataset hashing.
3. **`fetched_at` cannot be honest.** The accepted A9C contract sets
   `fetched_at` to the single injected reference time. Fetching today for
   a 2022 window would either record a false historical `fetched_at` or
   admit that the snapshot provenance is not historical. Neither is
   acceptable.
4. **No proof of the `published_at <= T` visibility guarantee.** A10 would
   have to prove that analysis at time `T` saw only events published at or
   before `T` *and* that no later-published event influenced the archive
   contents. The second half cannot be demonstrated from a current API.

Never permitted, under any disposition: using an LLM to invent historical
news; using current provider sentiment as a future direction.

### 17.2 Exact frozen population semantics (hardened D130)

D129 left an ambiguity: it said every 4x7x4x6 combination is evaluated
while manual `NEWS` metrics are absent. The exact behaviour is now frozen.

**Manual `NEWS` requests still create candidate historical
opportunities.** For each such opportunity:

```
requested_strategy_family  = NEWS
selected_strategy_family   = NEWS      (required by the accepted
                                        manual-request identity contract:
                                        requested == selected for a
                                        manual request)
analysis status            = UNAVAILABLE
stable reason              = HISTORICAL_NEWS_UNSUPPORTED
directional decision       = none
risk scenario              = none
outcome_eligible           = false
target outcomes            = absent (no TP1/TP2/TP3 states)
TP-vs-SL contribution      = none
```

They remain visible in `total_candidate_opportunities`,
`analysis_unavailable`, and `outcome_ineligible`, so **coverage stays
honest** — the reader can see exactly how much of the population NEWS
accounts for, rather than it silently vanishing.

**`AUTO`** uses the accepted provider-neutral `NewsRoutingContext` with:

```
status             = UNAVAILABLE
eligible_for_auto  = false
degradation_reason = HISTORICAL_NEWS_UNSUPPORTED
```

and the resulting population is explicitly labeled
**`AUTO_NEWS_UNAVAILABLE`**. The accepted `AUTO` router is **not
modified**; this is exactly its already-accepted NEWS-unavailable
degradation path.

Such `AUTO` results must **never** be presented as equivalent to a
historical replay with fully available NEWS. The label travels with the
numbers into every breakdown and every downstream consumer.

Manual `NEWS` historical metrics are **not fabricated** and **not
reported**; the report records the disposition explicitly rather than
emitting a misleading zero.

### Upgrade path (a future, separately-reviewed decision)

`NEWS` historical support could become `SUPPORTED` only if a future
revision freezes a reproducible authoritative event dataset carrying, at
minimum: provider identity, event identity, source, title, URL,
`published_at`, symbol relevance, and fetch/snapshot provenance — **and**
mechanically proves the `published_at <= T` visibility guarantee. That
would be a new outcome/dataset version and a new external review, not an
in-place change to `historical-evaluation-v0.2`.

## 18. Claim boundaries

**`SYSTEMATIC_QUANT`** remains deterministic, rules-based systematic
analysis. Historical TP/SL outcomes do **not** transform it into an "AI
model", "ML model", "validated quant edge", or "predictive profitability
model", however favorable the numbers look.

**Signal Strength is not a probability**, and signal-strength
breakdown is **OUT OF SCOPE for `historical-evaluation-v0.2`** (frozen by
external review, D130). D129's proposed bins are removed: v0.2 defines no
signal-strength bins and produces no signal-strength breakdown.

A later, separately-reviewed version may add them — but only by
predeclaring deterministic bins **before** seeing any result for that
version, never by tuning bins against results already observed.

**Economic/profitability boundary.** Signal outcome performance is the
primary evidence. Profitability is never the headline metric. A10 must not
claim real account return, realized user P&L, guaranteed profit, expected
future profit, or a validated trading edge. If any simulated R/economic
statistic is retained from reused Phase 7 machinery it must be explicitly
labeled **simulated** and **secondary**, and **no optimization may be
performed against it in A10**.

## 19. Out of scope

- **A11 (`FORWARD_OBSERVED`)**: forward signal persistence, outcome
  workers, observation scheduler, forward lifecycle database, production
  signal dedup, forward metrics. A10 output is **never** labeled
  `FORWARD_OBSERVED`.
- **A12**: the user-facing Performance page. A10 may define the report
  contract A12 consumes (§14), but implements no UI. `/signal-ai` is not
  redesigned.

## 20. Test plan (design only — no tests implemented in D129, D130 or D131)

| # | Test | Must prove |
| --- | --- | --- |
| 1 | DecisionSnapshot prefix invariance, independent of `k+1` | `HistoricalDecisionSnapshot` from a dataset truncated immediately after `k` is byte-identical to the full-dataset snapshot |
| 2 | `k+1` H/L/C/V mutation is inert | Mutating `k+1.high`/`low`/`close`/`volume` and every later candle alters neither the DecisionSnapshot nor the risk geometry |
| 2b | Risk geometry depends only on snapshot + `k+1.open` | Changing only `k+1.open` may alter reference entry/risk geometry, but never the strategy decision or `AUTO` selection |
| 3 | Dataset hash determinism | Same candles, shuffled input order => same hash |
| 4 | Opportunity identity determinism | Stable across runs; no duplicate identity for one logical opportunity |
| 5 | All 4 symbols | Each evaluated and reported |
| 6 | All 7 timeframes | Each evaluated and reported |
| 7 | All 4 trading styles | Each evaluated; horizons from accepted constants |
| 8 | All technical families | TREND_FOLLOWING, MEAN_REVERSION, BREAKOUT, SYSTEMATIC_QUANT |
| 9 | AUTO requested vs selected | Both identities retained; selected never `AUTO` |
| 10 | AUTO select-once/no-fallback | Selected family `NO_TRADE` never falls through |
| 11 | NEWS unsupported disposition | Manual NEWS metrics absent, not zero; `AUTO_NEWS_UNAVAILABLE` labeled |
| 12 | NO_TRADE exclusion | Never enters a TP-vs-SL denominator |
| 13 | UNAVAILABLE exclusion | Never coerced into a win or loss |
| 14 | TP1/TP2/TP3 outcomes | Resolve independently; mixed states supported |
| 15 | SL-first outcomes | Stop before target => `SL_HIT` |
| 16 | Expiry | No touch + full coverage => `EXPIRED` |
| 17 | Ambiguity | Unresolvable same-bar => `AMBIGUOUS`, never `SL_HIT` |
| 18 | Insufficient data | Truncated horizon => `INSUFFICIENT_DATA`, never `EXPIRED` |
| 19 | Partial-horizon resolution | SCALPING on `H4`/`D1` resolves from lower-timeframe evidence over `[entry_time, expires_at]`; never classified structurally unresolvable |
| 19b | Incomplete partial-horizon coverage | Partial horizon not fully covered => `INSUFFICIENT_DATA`, never a guess |
| 19c | Finest-first preference honoured | The finest usable candidate is chosen; an unavailable/inconsistent candidate falls through to the next |
| 20 | Reference entry unavailable | Missing next bar => outcome-ineligible with `REFERENCE_ENTRY_UNAVAILABLE`; close never substituted |
| 20b | Ineligible observations have no target outcomes | Outcome-ineligible observations carry absent TP1/TP2/TP3 and contribute no target-state counts |
| 20c | Target-state reconciliation excludes ineligibles | Equation (2) of §10.5 holds exactly against `outcome_eligible` |
| 21 | Zero denominator | Returns `null`, never `0%`/`100%`/`NaN` |
| 22 | Sample-size pairing | No rate can be emitted without its `n` |
| 23 | Breakdown reconciliation | Each breakdown's counts internally consistent |
| 24 | Sum-of-breakdowns reconciliation | Breakdown sums equal totals |
| 25 | Deterministic ordering | Canonical order independent of input/provider order |
| 26 | Same input => same output | Byte-identical `ReportCore` across runs |
| 26b | Deterministic core despite envelope | Two runs differing only in envelope `generated_at` produce identical `ReportCore`, `evaluation_identity`, and hashes |
| 26c | Arbitrary time-window aggregation | Sub-window aggregates derived from retained `analysis_reference_time` match a direct evaluation over that sub-window, with no strategy decision changing |
| 26d | Contiguous-segment / gap handling | Validation runs per segment; warm-up never spans a gap; a gap that could hide barrier evidence yields `INSUFFICIENT_DATA` |
| 26e | Full uniform 2022-2024 window identity | All seven timeframes share the identical frozen window; dataset identity reflects it |
| 26f | Manual NEWS opportunity semantics | Manual `NEWS` creates opportunities with `analysis_status = UNAVAILABLE`, reason `HISTORICAL_NEWS_UNSUPPORTED`, no decision/risk/targets, visible in coverage |
| 26g | `AUTO_NEWS_UNAVAILABLE` semantics | `AUTO` degrades via the accepted `NewsRoutingContext` (`UNAVAILABLE`, `eligible_for_auto = false`, `HISTORICAL_NEWS_UNSUPPORTED`) and is labeled; the accepted router is unmodified |
| 27 | Protected research guard | Structural proof that no A10 module imports `app...research` or reads `services/engine/research/` |
| 28 | Decimal safety | No float in any price path |
| 29 | UTC enforcement | Naive/non-UTC datetime rejected, never coerced |
| 30 | Phase 7 non-modification | `backtest-v0.1` files byte-identical; its `win_rate` untouched |
| 31 | A10 resolver seven-timeframe support | No `KeyError` for `M1`/`M5`/`M30`/`D1` ambiguity cases |
| 32 | Historical research guards green | `test_historical_guard_scope.py` and every research no-production-change guard still pass; no baseline SHA moved |
| 33 | A10-vs-Phase 7 parity | Exact parity on all nine shared non-divergent cases over `M15`/`H1`/`H4` (§9.3.1) |
| 34 | Explicit AMBIGUOUS divergence | Test-isolated: Phase 7 `AMBIGUOUS_SL_FIRST`/`LOSS` vs A10 `AMBIGUOUS` |
| 35 | No private Phase 7 imports | Structural guard: A10 imports no `_scan`/`_covering_slice`/`_resolve_ambiguous` and never patches `TIMEFRAME_SECONDS` |
| 36 | Partial-horizon exact `M1` coverage | Mode B resolves when first open == `entry_time`, last close == `expires_at`, exact expected count, no gaps/overlap |
| 37 | Partial-horizon incomplete coverage | Any shortfall => `INSUFFICIENT_DATA` |
| 38 | Partial horizon requires no base reconstruction | Mode B must not demand OHLC reconstruction of an unfinished base candle |
| 39 | Mode A preserves reconstruction | Full-base-candle escalation still requires exact OHLC reconstruction |
| 40 | Warm-up excluded from opportunities | `warmup_excluded`/`warmup_excluded_gap` never enter `total_candidate_opportunities` |
| 41 | `total_evaluation_slots` reconciliation | Equation (1) of §10.5 holds exactly |
| 42 | Candidate-opportunity reconciliation | Equations (2)-(6) hold exactly, including the closing identity |
| 43 | `STOP_TOO_WIDE` => `RISK_REJECTED` | Classified `RISK_REJECTED`, accepted reason code retained |
| 44 | `ATR_TOO_SMALL` => `RISK_REJECTED` | Classified `RISK_REJECTED`, accepted reason code retained |
| 45 | Strategy `NO_TRADE` != `RISK_REJECTED` | `strategy_no_trade` never misclassified as a risk rejection |
| 46 | Manual NEWS != risk rejection | `HISTORICAL_NEWS_UNSUPPORTED` stays distinct from `RISK_REJECTED` |
| 47 | Signal Coverage denominator | Uses `total_candidate_opportunities`, never `total_evaluation_slots`; zero denominator => `null` |

## 21. External-review decisions — frozen (D130 + D131)

D129's open questions were resolved by external review and are now
**frozen design decisions**, not options.

| # | Question | Frozen decision |
| --- | --- | --- |
| A | Dataset window | **KEEP one uniform window for all seven timeframes**: `2022-01-01T00:00:00Z` inclusive to `2025-01-01T00:00:00Z` exclusive. `M1` is **not** shortened separately — a single evidence window across timeframes avoids result-dependent narrowing and incomparable per-timeframe populations. The `M1` volume is handled by streaming / chunking / bounded-memory aggregation, never by materializing the Cartesian fan-out in memory. That is an **engineering optimization only**; semantics are identical. |
| B | `AMBIGUOUS` | **ACCEPTED.** Unknown ordering is excluded from `TP-vs-SL` rather than coerced into a loss. `backtest-v0.1` remains unchanged. |
| C | Lower-timeframe map | **Finest-first**, per §9.4. |
| D | Structurally unresolvable | **Replaced** by the partial-horizon rule, §5.3. `SCALPING` on `H4`/`D1` is no longer so classified. |
| E | Signal-strength bins | **OUT OF SCOPE** for `historical-evaluation-v0.2`; the proposed bins are removed (§18). A later separately-reviewed version may add them before seeing that version's results. |
| F | Historical NEWS | **`UNSUPPORTED` accepted.** Manual NEWS is unavailable per §17.2; `AUTO` uses the explicit historical NEWS degradation path. |

### 21.7 Integration finding F-1 — RESOLVED (D131)

D130 raised F-1 and recommended injecting a `timeframe_seconds` mapping
into Phase 7's resolver. **That recommendation is rejected.**
`services/engine/app/backtest` is a frozen legacy production path
guarded by six research modules and pinned by
`tests/test_historical_guard_scope.py`, so it must remain
byte-identical. A10 instead owns its own seven-timeframe resolver in
`historical_evaluation/outcomes.py`, bounded by the mechanical Phase 7
parity contract (§9.3, §9.3.1, §9.6). **No open design items remain.**

### 21.8 D131 external-review decisions — frozen

| Finding | Resolution |
| --- | --- |
| **P1-1** | Phase 7 must not be modified; A10 owns its resolver (§9.3, §9.6). |
| **P1-2** | Two distinct evidence-validation modes; partial horizon does not require reconstruction of an unfinished base candle (§5.3.2). |
| **P1-3** | Warm-up exclusions moved to a pre-opportunity tier; `total_candidate_opportunities = analysis_unavailable + analysis_available` (§10.5). |
| **P1-4** | `RISK_REJECTED` separated from risk-unavailable; `RISK_SCENARIO_UNAVAILABLE` removed as a routine bucket (§10.3.1). |
| **P2-1** | Bar inclusion frozen mechanically; bracket notation removed (§5.3.1). |
