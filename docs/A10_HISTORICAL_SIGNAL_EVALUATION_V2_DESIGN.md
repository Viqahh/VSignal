# A10A — Historical Signal Evaluation v2: Design & Protocol Freeze (D129)

**Status: DESIGN / SPECIFICATION ONLY — submitted for external review,
not accepted.** No A10 runtime exists. No historical evaluation was run.
No dataset was downloaded. No historical performance number was
produced. Zero provider calls. Zero runtime changes.

`A10 = ACTIVE / DESIGN` · `A10 runtime = NOT STARTED` ·
`A9 = DONE / ACCEPTED` (unchanged) · `A11-A14 = LOCKED / FUTURE`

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
producing this design, and A10's runtime must not import from it — §12.13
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

## 4. Causal replay rule (no lookahead)

For every evaluation opportunity, the simulated analysis may use **only**
information available at its historical reference time. The following
timeline is frozen.

Let `T_k` be the **open time** of the analysis candle and `C_k` its
**close time**, for a timeframe of `interval` seconds.

| Concept | Historical definition |
| --- | --- |
| **Analysis candle** | Candle `k`, which must already be closed. The last candle usable at decision time. |
| **Feature history cutoff** | Candles `[k - W + 1 .. k]` inclusive, where `W = required_closed_history_bars(timeframe)` (accepted `max(140, bars_per_24h+1)`). No candle with index `> k` may be read. |
| **Analysis / reference time** | `reference_time = C_k` — the close time of the analysis candle. This is the single injected clock for the whole opportunity, mirroring the accepted A9C single-request-clock discipline. |
| **Strategy evaluation time** | `C_k`. Family selection (`AUTO`) and the family evaluator both run at `C_k` on features derived from `[.. k]` only. |
| **Risk creation time** | `C_k`. Geometry is computed from the analysis candle and the reference entry (§8). |
| **Outcome observation start** | Candle `k + 1` (the entry candle). The first bar that may contribute outcome evidence. |
| **Expiry time** | `expires_at = C_k + STYLE_HORIZON_SECONDS[trading_style]` (accepted: SCALPING 10 800 s, DAY_TRADE 43 200 s, SWING 432 000 s, POSITION 2 592 000 s). |

Hard invariants the implementation must satisfy:

1. No candle with open time `> T_k` may influence features, strategy
   selection, signal, risk geometry, or eligibility.
2. The immutable simulated analysis snapshot is produced **first**;
   outcome evaluation runs only afterwards, against candles `>= k + 1`.
3. Future bars are **outcome evidence only** — they can never feed back
   into the decision.
4. No wall-clock read anywhere in pure evaluation. Every boundary is
   derived from the dataset itself.

**Prefix invariance** is the mechanical test of this (§12.1): evaluating
an opportunity against the dataset truncated at `k` must produce a
byte-identical analysis snapshot to evaluating it against the full
dataset.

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

All accepted combinations are evaluated: **4 symbols x 7 timeframes x 4
trading styles x 6 requested strategy families**. There is no
compatibility matrix; `StrategyFamily` is independent of `TradingStyle`
and `Timeframe`.

### 5.3 Structurally unresolvable combinations — an honest finding

Some accepted combinations are valid *inputs* but cannot produce a
resolvable *historical outcome*, because the style horizon expires before
the first post-analysis candle closes:

```
resolvable iff  STYLE_HORIZON_SECONDS[style]  >=  interval_seconds[timeframe]
```

With the accepted values, `SCALPING` (10 800 s) on `H4` (14 400 s) and on
`D1` (86 400 s) is structurally unresolvable: the outcome horizon contains
zero candles, so Phase 7's resolver yields `INSUFFICIENT_DATA` every time.

The protocol must **expose this honestly**, not hide it:

- such opportunities are still generated and counted;
- their target outcomes are `INSUFFICIENT_DATA`;
- they are additionally tagged `structurally_unresolvable = true` and
  reported in their own coverage bucket;
- they must **never** be silently dropped, and never counted as a loss.

This flag is computed deterministically from frozen constants, never from
observed results.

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
`(symbol, timeframe, expected_open_time, missing_bar_count)`. Downstream:

- an opportunity whose warm-up window spans a gap is excluded as
  `warmup_excluded_gap` (its features would be computed on a
  discontinuous series);
- an opportunity whose outcome horizon spans a gap still resolves, but the
  target outcome is downgraded to `INSUFFICIENT_DATA` if the gap could
  have contained the decisive barrier touch.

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
| Analysis happens at | `C_k`, the close time of analysis candle `k`. |
| Reference entry determined at | the **open of candle `k + 1`** (`NEXT_BAR_OPEN`). |
| Is `NEXT_BAR_OPEN` reused? | **Yes**, unchanged. |
| If candle `k + 1` is unavailable | the opportunity is **not** outcome-eligible: `reference_entry_unavailable`, every target `INSUFFICIENT_DATA`. No substitute price is invented, and `candle.close` is never promoted into a reference entry. |
| Gaps | if candle `k + 1` is missing per §6.3, the same unavailable path applies. A gap is never bridged by using a later bar's open as if it were the next bar. |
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

### 9.3 Reuse of Phase 7 machinery

`app.backtest.barriers.resolve_target()` is reused for scanning, gap
capping, and lower-timeframe escalation. It is pure, `Decimal`-only,
deterministic, and already externally reviewed. A10 must **not** fork it.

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
timeframes.** Phase 7's frozen `LOWER_TIMEFRAME_PREFERENCE` covers only
`H4`/`H1`/`M15` — its three-timeframe universe. A10 spans seven, so it
must declare its own frozen map (an immutable `MappingProxyType` over
tuples, mirroring the accepted precedent), proposed as:

```
D1  -> (H1, H4)
H4  -> (M15, H1)
H1  -> (M15,)
M30 -> (M5, M15)
M15 -> (M5,)
M5  -> (M1,)
M1  -> ()
```

`M1` has no lower timeframe, so `M1` ambiguity is irreducible and resolves
to `AMBIGUOUS` — reported honestly, never guessed. Phase 7's own map is
left untouched.

### 9.5 Never guess

No ambiguity is ever resolved by assumption, by a model, or by an LLM. If
ordering cannot be established from authoritative candles, the state is
`AMBIGUOUS`.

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
Signal Coverage = actionable_outcome_eligible / total_candidate_opportunities
```

Each obeys the same zero-denominator rule.

### 10.3 Mandatory population counts

Every displayed rate must be paired directly with its sample size. The
report must carry at minimum:

```
total_candidate_opportunities
warmup_excluded
warmup_excluded_gap
analysis_available
analysis_unavailable
no_trade
actionable_directional
outcome_eligible
outcome_ineligible
reference_entry_unavailable
structurally_unresolvable
per target level (TP1/TP2/TP3):
  tp_hit
  sl_hit
  expired
  ambiguous
  insufficient_data
  open
```

**Reconciliation is mandatory** (§12.16): for each target level,
`tp_hit + sl_hit + expired + ambiguous + insufficient_data + open` must
equal `outcome_eligible`, and the coverage counts must sum to
`total_candidate_opportunities`. A report that cannot reconcile is a
failure, not a warning.

A high rate over a tiny sample must never be presented as equivalent to a
large-sample result. A10 does not own presentation (A12 does), but A10
must emit enough counts to make honest presentation possible — and must
never emit a rate without its `n`.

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

**Reuse by import, never by copy.** The implementation must import and
reuse unmodified: `app.market_data` (parsing/validation/provider),
`app.trading_modes` (`features-v0.2`, timeframe domain, warm-up rule),
`app.multi_strategy` (strategy families, `AUTO` router, `risk-v0.3`), and
`app.backtest.barriers` / `app.backtest.canonical`. It must **not** fork
feature formulas, strategy formulas, the `AUTO` router, risk formulas, or
barrier resolution. The only permitted divergences are the two documented
in §9.4, and both live in A10 code without modifying Phase 7.

Packaging must add exactly one `[tool.setuptools] packages` entry with an
offline import regression, mirroring the accepted A8B/A9B precedent.

## 14. Report contract (design only — no serialization in D129)

```
evidence_class = "HISTORICAL_SIMULATED"        (fixed Literal)
historical_evaluation_version
outcome_policy_version
dataset_version
dataset_hash
evaluation_identity                             (deterministic, see below)
evaluation_window_start / evaluation_window_end (UTC)
symbols / timeframes / trading_styles / requested_strategy_families
feature_version / strategy_versions / risk_version / router_version
reference_entry_policy = "NEXT_BAR_OPEN"        (+ divergence label, §8)

population counts                               (§10.3)
coverage counts                                 (§10.3)

tp1_vs_sl: { win_rate: Decimal|null, tp_hit, sl_hit, sample_size }
tp2_vs_sl: { ... }
tp3_vs_sl: { ... }
resolution_rate / expired_rate / ambiguous_rate  (each + sample size)
signal_coverage                                  (+ sample size)

breakdowns                                       (§15)
warnings / degradations                          (gaps, truncation, structurally unresolvable)
news_historical_support_disposition              (§17)
```

`evaluation_identity` is derived deterministically from
`(historical_evaluation_version, outcome_policy_version, dataset_hash,
window, and the sorted selection universe)` — **not** from a wall clock,
so re-running the same evaluation yields the same identity. A separate
`generated_at` may be recorded as non-authoritative metadata that is
excluded from the identity and from every hash.

Every rate field is `Decimal | None` and is structurally paired with its
`sample_size` in the same object, so a rate can never be serialized,
transported, or displayed without its `n`.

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
```

`AUTO` observations retain **both** `requested_strategy_family = AUTO` and
`selected_strategy_family = <actual family>`. They must never be collapsed
into an opaque `AUTO` bucket that hides what actually executed; a consumer
must always be able to see, for example, "AUTO routed to BREAKOUT 412
times, TP1-vs-SL 58.2% (n=213)".

Every breakdown carries its own full count set and obeys the same
zero-denominator and sample-size rules. Breakdown sums must reconcile to
the totals (§12.16).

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

### Consequences of the UNSUPPORTED disposition

- Manual `NEWS` historical metrics are **not fabricated** and **not
  reported**. The report records the disposition explicitly rather than
  emitting an empty-looking zero.
- `AUTO` historical evaluation proceeds using the accepted
  **NEWS-unavailable degradation path**, with
  `news_status = UNAVAILABLE` and a recorded degradation reason. This
  population is explicitly labeled `AUTO_NEWS_UNAVAILABLE`.
- Such `AUTO` results must **never** be presented as equivalent to a
  historical replay with fully available NEWS. The label travels with the
  numbers into every breakdown and every downstream consumer.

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

**Signal Strength is not a probability.** A10 *may* break observations
down by signal strength, but only with **predeclared deterministic bins**
frozen before any result is seen. If included:

- proposed bins: `[0-19] [20-39] [40-59] [60-79] [80-100]`;
- `NEWS` null strength stays `null` / not-applicable and forms no bin —
  it is never bucketed as `0`;
- bins must not imply calibrated probabilities;
- **bins must never be re-tuned after seeing results.**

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

## 20. Test plan (design only — no tests implemented in D129)

| # | Test | Must prove |
| --- | --- | --- |
| 1 | Causality / prefix invariance | Snapshot from dataset truncated at `k` is byte-identical to full-dataset snapshot |
| 2 | No future candle use | Mutating candles `> k` cannot change the analysis snapshot |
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
| 19 | Structurally unresolvable | SCALPING on H4/D1 flagged, counted, never a loss |
| 20 | Reference entry unavailable | Missing next bar => ineligible; close never substituted |
| 21 | Zero denominator | Returns `null`, never `0%`/`100%`/`NaN` |
| 22 | Sample-size pairing | No rate can be emitted without its `n` |
| 23 | Breakdown reconciliation | Each breakdown's counts internally consistent |
| 24 | Sum-of-breakdowns reconciliation | Breakdown sums equal totals |
| 25 | Deterministic ordering | Canonical order independent of input/provider order |
| 26 | Same input => same output | Byte-identical report across runs |
| 27 | Protected research guard | Structural proof that no A10 module imports `app...research` or reads `services/engine/research/` |
| 28 | Decimal safety | No float in any price path |
| 29 | UTC enforcement | Naive/non-UTC datetime rejected, never coerced |
| 30 | Phase 7 non-modification | `backtest-v0.1` files byte-identical; its `win_rate` untouched |

## 21. Open questions for external review

1. **Window length vs. `M1` volume.** The frozen 2022-2024 window yields
   ~6.3 M `M1` candles across 4 symbols; with style/family fan-out the
   `M1` opportunity count is very large. Should `M1` keep the full window,
   or should A10 freeze a shorter `M1` sub-window? Any such narrowing must
   be frozen **now**, before results exist — not chosen later.
2. **`AMBIGUOUS` mapping.** §9.4 diverges from `backtest-v0.1` by
   surfacing `AMBIGUOUS` instead of SL-first. Reviewers should confirm
   this is the right product semantic, given it raises the reported win
   rate relative to the research convention by removing unknowns from the
   denominator rather than counting them as losses.
3. **Lower-timeframe preference map.** §9.4's proposed seven-timeframe map
   requires acquiring lower-timeframe series purely for ambiguity
   resolution, materially increasing dataset size. Confirm the map, or
   accept more `AMBIGUOUS`.
4. **Structurally unresolvable combinations.** Confirm that SCALPING on
   `H4`/`D1` should still be generated and reported as flagged
   `INSUFFICIENT_DATA`, rather than excluded from generation entirely.
5. **Signal-strength bins.** Confirm whether §18's bins are in scope for
   v0.2 at all, since they are optional.
6. **NEWS disposition.** Confirm `UNSUPPORTED` is accepted, and that the
   `AUTO_NEWS_UNAVAILABLE` labeled population is the right fallback.
