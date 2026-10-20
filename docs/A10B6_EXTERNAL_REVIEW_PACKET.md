# A10B6 — external review evidence packet

**This is an evidence packet, not an acceptance.** A10B6 is an external
review and acceptance gate. Nothing here marks `A10B6 = ACCEPTED` or
`A10 = COMPLETE`; those are external-review decisions.

Every check below is **read-only**. No sealed production artifact, dataset,
runtime contract, version, threshold or protected research/holdout artifact
was modified, and the production replay was not rerun. The only file added
by this slice is this packet.

**External verdict: `PASS WITH DOCUMENTATION FIX`.** The sealed evidence
itself is accepted — reconciliation PASS, reproducibility PASS, metric
recomputation PASS, claim-boundary architecture PASS, with no production
rerun and no evidence, runtime or version change required.

One documentation hazard was found (§5.7), a wording/presentation defect in
an accepted docs artifact. Its exact minimal diff was approved and **has
been applied** (§9), together with two accuracy corrections to this packet
itself (the non-monotonic resolution claim in §5.3 and a version count in
§4) and the A10B5 evidence boundary added to
`docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1. The open questions in §8 were
all decided by the review. No source, runtime or evidence change was made.

---

## 1. Evidence identities

| field | value |
| --- | --- |
| production root | `/Users/viqahhh/VSignal-data/a10b5-production-v04` |
| report | `report.json`, 7,372,048 bytes |
| report status | `COMPLETE` |
| `report_hash` | `bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973` |
| `run_identity` | `39241ffb95606686e0c6207f1f4a49806913ba549bde2d5abc45f0c03dd65eaf` |
| `plan_identity` | `4778230ca14c24f080d1dc5f0b1873e63814b4997397e905eda417dfdf20a88d` |
| `declared_units_digest` | `688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013` |
| `completed_units_digest` | `688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013` |
| crypto dataset hash | `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` |
| cross-asset composite hash | `c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c` |
| lower-evidence availability digest | `46fa6ad886827f92919ef7f0d2e9108033f0147989b1dda7ad59076db12d0e09` |
| evaluation window | `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)`, years 2022-2024 |
| evidence class | `HISTORICAL_SIMULATED` |
| entry policy | `NEXT_BAR_OPEN` |
| observation rows | 263,533,606 |

### Versions

`historical-evaluation-v0.4` · `a10b4-multi-market-replay-core-v0.3` ·
`a10b5-full-replay-aggregation-v0.1` · `a10b5-observation-shard-v0.1` ·
`historical-opportunity-v0.1` · `a10b5-lower-evidence-cursor-v0.1` ·
`historical-outcome-policy-v0.2` · `historical-dataset-v0.2` ·
`historical-cross-asset-component-v0.1` ·
`a10-cross-asset-session-policy-v0.2`

---

## 2. Reconciliation audit — **PASS**

Verified independently from the sealed report, not from the runner.

| check | expected | observed | result |
| --- | --- | --- | --- |
| `report_hash` vs recomputed content hash | match | match | PASS |
| `execution_units_declared` | 2886 | 2886 | PASS |
| `execution_units_completed` | 2886 | 2886 | PASS |
| `source_units` length | 2886 | 2886 | PASS |
| unique unit identities | 2886 | 2886 | PASS |
| declared vs completed digest | equal | equal | PASS |
| digest of IDs **in listed order** | = declared digest | = declared digest | PASS |
| declared by family | CROSS_ASSET 870 / CRYPTO 2016 | same | PASS |
| completed by family | CROSS_ASSET 870 / CRYPTO 2016 | same | PASS |
| family counts **recounted from `source_units`** | 870 / 2016 | 870 / 2016 | PASS |
| units with a sealed observation shard | 2886 | 2886 | PASS |
| `observation_count` vs sum of per-unit counts | equal | 263,533,606 both | PASS |
| reconciliation equations | all hold | **412 / 412**, none false | PASS |

### Target totals reconciled independently

For each population, `tp_hit + sl_hit + expired + ambiguous +
insufficient_data + open` was recomputed and compared to that policy's
`outcome_eligible`:

| population | states sum | policy eligible | result |
| --- | --- | --- | --- |
| `CROSS_ASSET_PRIMARY_TARGET/PRIMARY` | 33,656,658 | 33,656,658 | PASS |
| `risk-v0.3/TP1` | 19,368,224 | 19,368,224 | PASS |
| `risk-v0.3/TP2` | 19,368,224 | 19,368,224 | PASS |
| `risk-v0.3/TP3` | 19,368,224 | 19,368,224 | PASS |

`open = 0` in all four. Eligible-by-policy sums to the global
`outcome_eligible` of 53,024,882.

### Every published metric recomputed

**541 metrics** — `signal_coverage` on every breakdown row plus
`tp_vs_sl`, `resolution_rate`, `expired_rate` and `ambiguous_rate` on every
target-breakdown row — were recomputed from their own counts and compared
to the published operands and values. **0 discrepancies.** For every
population `resolution_rate + expired_rate + ambiguous_rate` sums to
exactly `1.000000000000`.

Every dimension's rows sum to their declared population: all nine
dimensions sum to `outcome_eligible = 53,024,882`, and to
`total_candidate_opportunities = 263,533,606` — except `direction`, which
sums to `strategy_directional = 106,833,158` by contract (see §5.7).

### On-disk evidence re-verified

`verify_full_replay_report` was re-run against the report, the observation
root and the checkpoint root:

```
report_hash_verified   = True
execution_units        = 2886
reconciliation_all_hold= True
evidence_verified      = OBSERVATIONS+CHECKPOINTS+UNIT_SEALS
```

**No count or equation failed. Reconciliation does not block acceptance.**

---

## 3. Claim-boundary audit — **PASS**

### Sealed report

Scanned the raw report for every forbidden term. Hits for `win rate`,
`PnL`, `Sharpe`, `expectancy` and `VSignal accuracy` resolve to **one
disclaimer sentence** in `limitations[8]`:

> "This measures the frozen feature/strategy/risk policy. No parameter was
> tuned, and no win rate, PnL, Sharpe, expectancy or global VSignal
> accuracy figure is produced."

These are negations, not claims. Zero hits for `profitab*`, `expected
profit`, `profit factor`, `global accuracy`, `live accuracy`, `predictive
accuracy`, `future performance`, `out-of-sample`.

The report computes exactly five metric families and nothing else:
`signal_coverage` globally and per breakdown, and `tp_vs_sl`,
`resolution_rate`, `expired_rate`, `ambiguous_rate` per target population.
`evidence_class = HISTORICAL_SIMULATED`.

### Target separation holds structurally

```
CRYPTO       -> risk-v0.3                  : TP1, TP2, TP3
CROSS_ASSET  -> CROSS_ASSET_PRIMARY_TARGET  : PRIMARY
```

Four separate populations, each with `reconciles_to` naming its own
policy's eligible count. `tp_vs_sl` is emitted **only** per population —
the accepted contract documents this as the mechanism preventing any
average across them, and no global TP-vs-SL field exists anywhere in the
report. No TP2/TP3 exists for cross-asset and no PRIMARY exists for crypto.

### Repository surfaces

- No current-state document asserts a win rate, profitability, expected
  profit, profit factor, Sharpe or global accuracy. The only matches are in
  archived `prompts/` and are themselves prohibitions.
- **No 2022-2024 evidence is described as out-of-sample or future
  validation.** Every `out-of-sample` match is a *requirement for future
  work* in `PRD.md`, `RISK_SPEC.md`, `SIGNAL_SPEC.md`,
  `RESEARCH_AND_SYSTEM_SPEC.md` or research docs, none referring to A10B5.
- **No product or API surface exposes these metrics today.** Zero matches
  for `tp_vs_sl`, `signal_coverage` or `resolution_rate` under `apps/web`
  or `services/engine/app/api`.
- `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13 already prohibits exposing
  research metrics from Phase 8, R1, 12A, 12R, R2A and R2B as selling
  points. **A10B5 metrics are a new category that §13 does not cover** —
  see the display contract in §6.

**One observation for external awareness, not a finding.** The repository
does contain code that computes `win_rate` and `profit factor` — the
accepted Phase 6 `backtest` metrics module, exercised by golden tests in
`docs/TESTING_STRATEGY.md`, and the Phase 8 / 12A / 12R / R2B research
documents, which report those figures as **negative** results (profit
factor < 1, gates FAILED). None of it is part of A10B5, none of it is
reachable from the A10B5 report, and none of it is product-facing. It is
noted so that a reviewer grepping the repository for `profit factor` is not
surprised, and because §13's extension should keep those two worlds
separate.

---

## 4. Reproducibility / provenance audit — **PASS, with two caveats**

| item | result |
| --- | --- |
| report hash, run identity, plan identity, declared-units digest | recorded in §1, all verified |
| crypto + cross-asset dataset hashes | unchanged from the accepted values |
| lower-evidence availability digest | `46fa6ad8…b12d0e09`, `unopenable = []`, `units_with_lower_evidence = 2886` |
| all version identifiers | unchanged (§1) |
| evaluation window | `[2022-01-01Z, 2025-01-01Z)` as declared |
| finalization | reused 2,886 / replayed 0 / blocked 0 / tracebacks 0 |
| ordering correction redefined no accepted identity | **confirmed** — see below |
| protected research / holdout | **untouched** — `git diff` over `services/engine/research` across the entire producing span is empty |

### The ordering correction did not redefine identities

`declared_units_digest` and `plan_identity` are byte-identical to the
accepted pre-correction values. The fix changed only how *completed* units
are ordered before hashing, so it binds the declared set **and** the
declared order — strictly stronger than the previous set-only check. The
forensic record, computed read-only before any edit, was: canonically
ordered digest `688bd11b…043013` (equal to accepted), lexicographic digest
`c8ba854de82d7c628394b06734f06452aaa8679ed8e92f6866d1d701b1bb7d2c`,
completed and declared **sets identical**, 0 missing seals.

### Source lineage

The 2,886 sealed units were produced under one unchanged evaluation
identity (`historical-evaluation-v0.4`) across three source SHAs:

| SHA | role |
| --- | --- |
| `4045d2f` | serial execution of the v0.4 run |
| `1210692` | parallel runner (`workers=4`) after the authorized switch |
| `832dacc` | finalization, with the ordering fix and the CI constraints fix |

Every identity-bearing contract version —
`AGGREGATION_CONTRACT_VERSION`, `MULTI_MARKET_EVALUATION_VERSION`,
`OPPORTUNITY_IDENTITY_VERSION`, `REPLAY_CONTRACT_VERSION`,
`LOWER_EVIDENCE_CURSOR_VERSION`, `OBSERVATION_SHARD_VERSION` — were
verified **unchanged** between `4045d2f` and `39a4b8a`.

> **Caveat R1 (for external judgement).** Unit seals were written by three
> source SHAs rather than one. Mitigations: the evaluation contract and all
> identity versions were unchanged across the span; the parallel runner was
> proven artifact-equivalent to serial down to sealed NDJSON bytes; and at
> finalization **all 2,886 units were re-verified and reused with 0
> replayed**, so every seal was revalidated under the final SHA. External
> review may still wish to record whether a single-SHA production run is
> required for future acceptances.

### Provider-free replay

No provider class is instantiated or called anywhere in the replay path;
all `.get(` occurrences in the replay modules are dictionary lookups. The
replay reads only sealed local files under the two verified dataset roots.

> **Caveat R2 (P2, no action proposed in B6).** Provider-freeness rests on
> behaviour, not on import isolation. Importing
> `app.historical_evaluation.full_replay` transitively loads `httpx`,
> because `crypto_replay.py:58` imports the single pure function
> `required_closed_history_bars` from `app.trading_modes.acquisition`,
> whose module header imports `BinanceSpotProvider`. The helper is pure
> arithmetic (`max(140, bars_per_24h(tf) + 1)`) and nothing in the replay
> touches the provider, but a live HTTP client is reachable in the module
> graph of a provider-free component. A future hardening could move that
> helper into a provider-free module. **No source change is proposed here**
> — B6 is read-only.

---

## 5. Metric / subgroup sanity findings

`docs/A10B5_PRODUCTION_RESULTS.md` was checked against `report.json`. The
document body is **byte-identical** to a fresh extraction from the sealed
report, so every printed numerator, denominator and percentage is a
faithful rendering of verified report values.

### 5.1 INSUFFICIENT_DATA is excluded from every published denominator

The accepted contract (`target_metrics_for`) defines
`settled = tp_hit + sl_hit + expired + ambiguous` and reports
`tp_vs_sl = tp_hit / (tp_hit + sl_hit)`,
`resolution_rate = (tp_hit + sl_hit) / settled`, and `expired_rate` /
`ambiguous_rate` over `settled`. So:

- **INSUFFICIENT_DATA** is excluded from all four denominators;
- **AMBIGUOUS** is included in the `settled` denominator but excluded from
  both sides of `tp_vs_sl`;
- **AMBIGUOUS counts as unresolved** — `resolution_rate`'s numerator is
  `tp_hit + sl_hit` only.

This matches the contract exactly. One nuance worth recording: `settled`
equals `outcome_eligible − insufficient_data` **only because `open = 0`**
in this run. The published denominator is `settled`, not
`eligible − insufficient_data`; they coincide here and would diverge if any
target were ever left open.

### 5.2 M1 dominates — global figures are not equal-weight across timeframes

| timeframe | candidates | share of all | eligible | share of eligible |
| --- | --- | --- | --- | --- |
| M1 | 200,782,790 | **76.19%** | 39,640,968 | **74.76%** |
| M5 | 40,162,366 | 15.24% | 8,699,374 | 16.41% |
| M15 | 12,858,248 | 4.88% | 2,783,950 | 5.25% |
| M30 | 6,112,968 | 2.32% | 1,263,452 | 2.38% |
| H1 | 2,864,790 | 1.09% | 526,738 | 0.99% |
| H4 | 617,952 | 0.23% | 75,672 | 0.14% |
| D1 | 134,492 | 0.05% | 34,728 | 0.07% |

**Material caveat.** M1 also has the highest resolution rate of any
timeframe (99.84% PRIMARY / 99.63% TP1), so the global resolution rate of
97.88% / 95.58% is substantially an M1 figure. Any reader treating a global
rate as representative of H1, H4 or D1 behaviour would be badly misled. The
global numbers are candidate-weighted, which is correct for the contract
but must never be presented as a per-timeframe expectation.

### 5.3 Resolution generally declines and expiry rises at coarser timeframes

| timeframe | PRIMARY resolution / expiry | TP1 resolution / expiry | TP1 resolved n |
| --- | --- | --- | --- |
| M1 | 99.84% / 0.07% | 99.63% / 0.32% | 13,530,442 |
| M5 | 94.83% / 5.07% | 93.87% / 6.11% | 3,207,010 |
| M15 | 77.34% / 22.55% | 81.49% / 18.48% | 1,051,384 |
| M30 | 92.39% / 7.48% | 72.36% / 27.63% | 483,787 |
| H1 | 84.73% / 15.08% | 62.09% / 37.91% | 201,512 |
| H4 | — (no cross-asset H4 by policy) | 44.76% / 55.24% | 33,730 |
| D1 | 47.28% / 52.59% | 23.74% / 76.26% | **2,418 ⚠** |

**The trend is directional, not monotonic, and only crypto TP1 is
monotonic.** Crypto `risk-v0.3/TP1` does decline at every step
(M1 -> M5 -> M15 -> M30 -> H1 -> H4 -> D1: 99.63% -> 93.87% -> 81.49% ->
72.36% -> 62.09% -> 44.76% -> 23.74%). Cross-asset
`CROSS_ASSET_PRIMARY_TARGET/PRIMARY` is **not** monotonic: resolution falls
to 77.34% at M15 and then **rises** to 92.39% at M30 before declining
again. Any statement that resolution degrades monotonically with coarser
timeframes would be wrong for cross-asset PRIMARY, so the accurate claim is
that resolution generally declines and expiry generally rises at coarser
timeframes, especially for crypto TP1, while cross-asset PRIMARY is
non-monotonic.

At H4 and D1, **more than half** of eligible opportunities never resolve
within their horizon. A TP-vs-SL figure at those timeframes describes a
minority of the population and must always be shown with its resolution
rate. PRIMARY and TP1 columns are **different populations** (cross-asset vs
crypto) and must not be compared with each other.

### 5.4 INDEX / SPX / DJI — small samples and very high expiry

| group | candidates | eligible | resolved n | resolution | expiry | TP-vs-SL |
| --- | --- | --- | --- | --- | --- | --- |
| INDEX | 13,880 | 8,132 | **3,035 ⚠** | 37.52% | 62.48% | 25.24% |
| SPX | 6,940 | 4,162 | **1,579 ⚠** | 38.08% | 61.92% | 28.82% |
| DJI | 6,940 | 3,970 | **1,456 ⚠** | 36.94% | 63.06% | 21.36% |

These cells are D1-only, so their candidate populations are four orders of
magnitude smaller than the crypto M1 cells. ~62% of eligible opportunities
expire unresolved. **DJI's 21.36% and SPX's 28.82% differ by 7.5
percentage points on roughly 1,500 resolved outcomes each** — a spread that
sampling noise alone could plausibly produce. Neither should be quoted as a
per-symbol characteristic.

### 5.5 Subgroups flagged for small denominators

Every subgroup whose resolved denominator is under 10,000:

| subgroup | population | resolved n | TP-vs-SL |
| --- | --- | --- | --- |
| `timeframe=D1` | `risk-v0.3/TP3` | 1,968 | 11.13% |
| `timeframe=D1` | `risk-v0.3/TP2` | 2,085 | 16.64% |
| `timeframe=D1` | `risk-v0.3/TP1` | 2,418 | 29.86% |
| `instrument=DJI` | PRIMARY | 1,456 | 21.36% |
| `instrument=SPX` | PRIMARY | 1,579 | 28.82% |
| `asset_class=INDEX` | PRIMARY | 3,035 | 25.24% |
| `trading_style=POSITION` | PRIMARY | 9,569 | 34.09% |

**These are the percentages most at risk of looking impressive or poor for
reasons unrelated to signal behaviour.** D1 TP3 at 11.13% on 1,968
outcomes is the clearest example: it could read as a severe weakness and is
simply a thin sample at the hardest target on the coarsest timeframe.
`trading_style=POSITION` PRIMARY is a thin cross-asset slice (9,569) while
crypto POSITION is ~4.8M — the same style label spans populations differing
by a factor of 500.

### 5.6 CRYPTO Signal Coverage ~9.7% is an outcome funnel, not accuracy

| stage | count | share of crypto candidates |
| --- | --- | --- |
| candidates | 199,777,536 | 100.00% |
| `analysis_unavailable` | 33,307,356 | 16.67% |
| `strategy_no_trade` | 93,353,132 | 46.73% |
| `risk_rejected` | 53,748,588 | 26.90% |
| `reference_entry_unavailable` | 236 | 0.00% |
| **`outcome_eligible`** | **19,368,224** | **9.69%** |

The funnel closes exactly to 199,777,536. Coverage is the share of
candidates that reached an evaluable outcome — **it says nothing about
whether those outcomes were good.** Describing 9.69% as accuracy, hit rate
or quality would be a category error.

**Notable:** 33,296,256 of the 33,307,356 `analysis_unavailable` candidates
— **99.97%** — are manual NEWS marked `HISTORICAL_NEWS_UNSUPPORTED`, which
is by design, not a failure. Only **11,100** candidates are the genuine
zero-volume `ANALYSIS_UNAVAILABLE` disposition from the 2023-03-24 Binance
no-trade window. Any summary of "16.67% analysis unavailable" without that
split overstates the technical gap by three orders of magnitude.

### 5.7 NEWS behaves exactly as designed — and the `direction` dimension needs a docs fix

`requested_strategy=NEWS` and `selected_strategy=NEWS` each show 33,296,256
candidates, **0 outcome eligible**, 33,296,256 `HISTORICAL_NEWS_UNSUPPORTED`,
and **no target rows at all**. Correct by contract: no historical news is
fetched or reconstructed, so NEWS can never produce a target outcome.

**The `direction` dimension is where documentation could mislead a reader.**
Investigated as requested. It is a **dimension-semantics property, not a
reconciliation defect**:

| key | candidates | eligible | risk rejected | directional | `reconciles_to` |
| --- | --- | --- | --- | --- | --- |
| BUY | **0** | 26,215,668 | 27,643,958 | 53,890,198 | `strategy_directional` |
| SELL | **0** | 26,809,214 | 26,104,778 | 52,942,960 | `strategy_directional` |

A direction exists only once Stage A has produced a directional decision,
so this dimension is populated over `strategy_directional`, never over
candidates. `total_candidate_opportunities = 0` and `strategy_no_trade = 0`
are therefore structurally correct — a candidate with no direction cannot
be filed under BUY or SELL. The sums confirm it:

- BUY + SELL directional = 106,833,158 = global `strategy_directional` ✓
- BUY + SELL eligible = 53,024,882 = global `outcome_eligible` ✓
- BUY + SELL risk-rejected = 53,748,736 = global `risk_rejected` ✓
- `direction.sums_to_directional` and `direction.eligible_sums_to_policy`
  both hold ✓

`signal_coverage` is correctly `null` with denominator 0 — undefined rather
than fabricated.

**Finding D1 (documentation, PASS WITH FIX).** The published table in
`docs/A10B5_PRODUCTION_RESULTS.md` renders this as
`BUY | 0 | 26,215,668 | n/a (0/0) | 0 | …` with no explanation. A reader
can reasonably conclude that zero BUY candidates were evaluated, or that
Signal Coverage is broken. The document explains that Signal Coverage is
candidate-based but never states that `direction` has no candidate
population.

---

## 6. Product display recommendation — contract only, **not implemented**

No UI, API or product surface exposes these metrics today, and B6
implements none. This defines what VSignal **may later** display.

### Permitted metrics

Only these four, always together, always per target population:

1. **Signal Coverage** — `outcome_eligible / total_candidate_opportunities`
2. **TP-vs-SL** — `tp_hit / (tp_hit + sl_hit)`
3. **Resolution Rate** — `(tp_hit + sl_hit) / settled`
4. **Sample size** — the resolved denominator, displayed as a number, never
   hidden behind a percentage

Expired Rate, Ambiguous Rate and Insufficient-Data counts may be shown as
supporting detail. **Nothing else may be computed or displayed** — no PnL,
Sharpe, expectancy, profit factor, win rate, annualized return, equity
curve, or any global accuracy number.

### Mandatory display rules

- **Target population is a required selector, never a default aggregate.**
  A card must show exactly one of `CROSS_ASSET_PRIMARY_TARGET/PRIMARY`,
  `risk-v0.3/TP1`, `risk-v0.3/TP2` or `risk-v0.3/TP3`. Any UI state that
  could average across them is prohibited.
- **Every TP-vs-SL must render its Resolution Rate and sample size
  adjacently.** TP-vs-SL alone is not a permitted display.
- **Every percentage shows `numerator / denominator` on demand.**
- **Never label TP-vs-SL a win rate**, and never label Signal Coverage
  accuracy or quality.

### Permitted filters

`asset family` · `symbol` · `timeframe` · `trading style` ·
`requested strategy` · `selected strategy` · `direction` · `target`

Two filter-specific rules:

- **`direction` must not display Signal Coverage** — it has no candidate
  population (§5.7). Show eligible count and target outcomes only.
- **`timeframe` must be visible whenever a global figure is shown**, with a
  note that globals are candidate-weighted and ~76% M1.

### Required warning labels

| label | applies when |
| --- | --- |
| **historical-simulation label** | **always**, on every card without exception — `HISTORICAL_SIMULATED`, 2022-2024, frozen policy, not live or forward-tested performance, not an out-of-sample predictive result |
| **low-sample warning** | resolved denominator < 10,000. Today: `D1` TP1/TP2/TP3, `SPX`, `DJI`, `INDEX`, cross-asset `POSITION` |
| **insufficient-resolution warning** | Resolution Rate < 90%. Today: `M15`, `M30` (TP1), `H1`, `H4`, `D1`, `INDEX`, `SPX`, `DJI`, and cross-asset `POSITION` (79.62%) |
| **by-design-unavailable note** | any NEWS slice — 0 eligible by contract, not a failure |
| **funnel note** | wherever crypto Signal Coverage appears, stating it is an outcome funnel and that 99.97% of crypto `analysis_unavailable` is NEWS by design |

A subgroup that triggers **both** low-sample and insufficient-resolution
should be suppressed from headline cards and reachable only through
explicit drill-down.

### Extend the existing prohibition

`docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13 forbids exposing research
metrics from Phase 8, R1, 12A, 12R, R2A and R2B as selling points. A10B5
metrics are a **new category** it does not cover. §13 should be extended to
state that A10B5 historical-simulated outcomes may be displayed **only**
under the contract above, and never as a marketing accuracy claim.

---

## 7. Material caveats

1. **Global rates are candidate-weighted and ~76% M1** (§5.2). They are not
   per-timeframe expectations.
2. **H4 and D1 leave the majority of eligible opportunities unresolved**
   (§5.3) — 55% and 76% expiry at TP1. Resolution *generally* declines at
   coarser timeframes and is monotonic only for crypto TP1; cross-asset
   PRIMARY is non-monotonic (77.34% at M15, 92.39% at M30).
3. **Seven subgroups rest on fewer than 10,000 resolved outcomes** (§5.5).
4. **Crypto Signal Coverage is a funnel, not quality** (§5.6), and its
   `analysis_unavailable` is 99.97% NEWS-by-design.
5. **TP-vs-SL excludes EXPIRED, AMBIGUOUS and INSUFFICIENT_DATA** (§5.1) and
   carries no cost, slippage, sizing or sequencing. It is **not** a win rate
   and no profitability conclusion follows from it.
6. **Units were sealed by three source SHAs** under one unchanged evaluation
   contract (Caveat R1).
7. **A live HTTP client is reachable in the replay module graph** although
   never used (Caveat R2).
8. **PRIMARY and TP1/TP2/TP3 are different populations** and must never be
   compared to one another, even informally.

---

## 8. Open questions — resolved by external review

All five questions raised in this packet were answered by the external
A10B6 review. Recorded here as decisions, not proposals.

1. **R1 — multiple producing SHAs: ACCEPTABLE for this run.** The
   evaluation identity and version contracts remained unchanged,
   serial/parallel artifact equivalence was proven, and finalization
   re-verified and reused all 2,886 units with 0 replayed. For future
   production runs the producing SHA lineage must be recorded explicitly; a
   single-SHA run is operationally preferable but is **not** an acceptance
   invariant when sealed identities and final re-verification hold.
2. **R2 — provider import isolation: NON-BLOCKING P2 hardening.**
   Provider-free means no provider or network call occurs during replay,
   which holds. The transitive `httpx` / provider import is undesirable
   architecture but does not invalidate this evidence, and is **not** to be
   fixed inside A10B6.
3. **Low-sample threshold: keep `< 10,000` resolved** as a conservative
   **display warning** threshold, explicitly **not** a claim of statistical
   significance. A future confidence-interval-based threshold may replace
   it under a separate contract.
4. **XAUUSD M30/H1: unchanged.** They remain `SEALED / REPLAY_INELIGIBLE /
   REPLAY_SESSION_CONTINUITY_UNVERIFIED`. No session-policy change in
   A10B6.
5. **Finding D1: apply now.** The documentation fix was applied as part of
   this correction pass — see §9.

## 9. Documentation fix — **applied under external approval**

One docs-only change was required and has now been applied to
`docs/A10B5_PRODUCTION_RESULTS.md` following external approval. **No metric
value changed**, and no source, runtime, evidence or version change was
involved.

**Finding D1 — the `direction` breakdown table can mislead (§5.7).**

Applied diff, inserted immediately before the
`## Breakdown — direction` table:

```diff
 ## Breakdown — direction

+> The `direction` dimension is populated over **directional decisions**
+> (`reconciles_to: strategy_directional`), not over candidate
+> opportunities: a direction exists only once Stage A has produced a
+> directional decision. `candidates = 0` and `no-trade = 0` are therefore
+> structurally correct rather than missing data, and Signal Coverage is
+> undefined here (`n/a (0/0)`) because this dimension has no candidate
+> denominator. BUY + SELL directional decisions sum to 106,833,158, which
+> is the global `strategy_directional`, and BUY + SELL eligible sum to
+> 53,024,882, the global `outcome_eligible`.
+
 | key | candidates | eligible | Signal Coverage | no-trade | risk rejected | analysis unavail. | ref-entry unavail. |
```

Nothing else in the document requires correction: its body is
byte-identical to a fresh extraction from the sealed report.

---

## 10. Scope confirmation

- **Read-only.** No sealed production artifact was modified: `report.json`
  remains 7,372,048 bytes at its original mtime, with 3,756 checkpoint
  files, 2,886 observation headers and 0 temporaries.
- **No production rerun.** The replay was not executed; only the read-only
  verifier was run.
- **No tuning.** No strategy, feature, risk, target or threshold was
  changed.
- **Protected research untouched.** `R2C = LOCKED`,
  `Phase 12B = LOCKED`, `2025 MODEL PERFORMANCE = UNCONSUMED`,
  `2026 EXTERNAL HOLDOUT = UNTOUCHED`. No 2025/2026 artifact was opened.
- **No PR merged.** PR #15, #16 and #17 all remain open and unmerged.
- **Not self-accepted.** This packet was prepared as evidence, never as an
  acceptance. The verdict was issued by the **external** A10B6 review, which
  accepted the evidence and set `A10B6 = COMPLETE / ACCEPTED` and
  `A10 = COMPLETE / ACCEPTED` (D167) after the documentation fixes in §9
  and the branch CI gate. That acceptance covers historical-simulated
  evidence quality and claim discipline only — never profitability,
  forward-observed performance, or any global "VSignal accuracy" number.
