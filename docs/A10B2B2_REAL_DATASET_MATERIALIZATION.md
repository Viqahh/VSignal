# A10B2B2 — Real Dataset Materialization

**A10B2B2A status: `DONE / ACCEPTED` (D150).** Final external review:
**PASS — P0 = 0 · P1 = 0 · P2 = 0.** Accepted head
`674d2230c8a7ebc97e94794a2d3054cbdc979ef3` (D149) with CI run
`35744715400` green on `engine` and `web`.

**A10B2B2B status: `DONE / ACCEPTED` (D155).** Final external review:
**PASS — P0 = 0 · P1 = 0 · P2 = 0.** The production dataset was
materialized and verified twice in D151 (see §8); D152, D153 and D154 were
documentation-consistency passes, and **D155 is the acceptance**. Accepted
head `c01e3c9f3e895519e3bf4d29df656f93c4948107` (D154) with CI run
`35812884723` green on `engine` and `web`. This accepts the dataset's
materialization and **identity only** — the hash
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` over
28/28 canonical series and **8,342,336 candles** — never performance.
A10B2B2B's acceptance completes **A10B2B2**, **A10B2B** and **A10B2**;
**A10 remains `ACTIVE / NOT COMPLETE`**, and the next A10B implementation
slice, historical replay over the accepted dataset, is now
`UNLOCKED / NEXT` and has not started.

**No full production dataset was downloaded in D149 or D150** — the only
live call across those two tasks was a single five-minute preflight that
persisted nothing. **D151 then materialized the real dataset**; its
evidence is in §8. No replay has run and no historical performance result
has been generated in any of these tasks.

## 1. Why A10B2B2 is split

The accepted dataset is ~1.6 M `M1` candles per symbol across 28 series
and three years. That download is long, one-way and externally rate
limited, so it should not begin until two separate things have been
reviewed: **the operator path** (where the data lands, how a run resumes,
what counts as evidence) and **this machine's actual Binance
connectivity**.

- **A10B2B2A (D149)** — the operator runner plus one controlled live
  preflight.
- **A10B2B2B** — the real materialization run, held **LOCKED** until
  A10B2B2A was externally accepted. That acceptance landed in D150, which
  unlocked it, and **D151 then ran it** — the dataset is materialized and
  verified (§8) and is `REAL DATASET MATERIALIZED /
  EXTERNAL_REVIEW_PENDING`.

## 2. Operator commands

`services/engine/scripts/materialize_a10_historical_dataset.py` is a thin
command layer over the accepted A10B2B1 functions. It decides *where* and
*when*; it reimplements no acquisition, persistence, gap or verification
semantics.

```
preflight                      one live Binance klines request; persists nothing
materialize --root <PATH>      acquire the dataset, then verify it
verify      --root <PATH>      verify an existing persisted dataset
status      --root <PATH>      operational progress only; not verification
```

A command is required — there is no implicit action, least of all a
download.

## 3. The external-root rule

`--root` is **required on every root command, with no default.** The real
dataset is millions of candles and must never land inside the repository,
where a stray `git add -A` could sweep it up. `resolve_root` resolves the
path and refuses the repository root and anything beneath it — which
covers `services/engine`, `apps/`, `services/` and `research/` by
construction rather than by an easily-stale list.

Recommended operator location for the later real run:

```
../VSignal-data/a10/historical-dataset-v0.1
```

relative to the repository root. **This directory was deliberately not
created in D149.**

A pre-existing root is reusable only when it is empty or already holds a
`snapshot.json`; an unrelated non-empty directory is refused rather than
adopted. There is no `--force` and no destructive reset — recovery runs
through the accepted checkpoints alone.

## 4. Resumability and interruption

`materialize` calls the accepted `acquire_production_dataset` and then the
accepted `verify_persisted_dataset`, in that order, and nothing else.
Materialization means **acquisition plus dataset verification** — no
replay, no metrics, no win rate.

`KeyboardInterrupt` is deliberately **not** caught: an interrupted run
exits as interrupted, never as success, leaving the accepted durable
checkpoint intact. Re-running the same command resumes through the
accepted A10B2B1 behaviour; the operator owns no second resume
implementation, and the accepted `acquire_production_dataset` signature
was not reopened to add progress callbacks.

## 5. Operational status is not verification

`status` reads `snapshot.json`, the 28 `state.json` checkpoints and file
sizes to answer *"how far did the download get?"* — per series
`NOT_STARTED` / `IN_PROGRESS` / `COMPLETE`, with committed candle counts,
byte offsets, next cursor and last open time, plus run totals.

It prints **`OPERATIONAL STATUS — NOT DATASET VERIFICATION`** and cannot
answer *"is this dataset valid?"*. Validity, the dataset hash, gap
correctness — none of it is inferable from a checkpoint. Only `verify`
establishes dataset evidence, by re-reading every candle through the
accepted pass-1 scanner and sealed pass-2 hasher. A test asserts `status`
never calls the verifier and never constructs a provider.

## 6. Live preflight evidence (D149)

One request, through `settings.binance_base_url` — no second hardcoded
URL, no API key, no account, futures, order or WebSocket endpoint.

| | |
| --- | --- |
| Run at (UTC) | `2026-09-22T15:01:43.954970+00:00` |
| Base URL | `https://api.binance.com` |
| Symbol / timeframe | `BTCUSDT` / `M1` |
| Range (half-open) | `[2022-01-01T00:00:00Z, 2022-01-01T00:05:00Z)` |
| Binance HTTP requests | **1** |
| Rows returned | 5 |
| First / last open time | `2022-01-01T00:00:00Z` / `2022-01-01T00:04:00Z` |
| Parser (`parse_kline_row`) | OK — 5 candles |
| Validator (`validate_candle`) | OK — 5 candles |
| Dataset files created | **none** |
| Result | **PASS** |

Every candle was additionally checked for `BINANCE`/`CRYPTO`,
`BTCUSDT`/`M1`, closed-ness, containment in the requested half-open
range, and ascending unique open times.

The rows are disposable connectivity evidence: they were not persisted,
not committed, and no `snapshot.json`, `state.json`, `candles.ndjson` or
`manifest.json` was created anywhere.

### What this evidence does and does not prove

It proves that this operator's environment could reach the accepted
endpoint at that moment, and that the five returned rows satisfied the
accepted parser and validator boundary.

It does **not** prove that the full 2022–2024 dataset exists locally, that
all 28 series will download successfully, anything about uninterrupted
Binance availability, dataset completeness, a production dataset hash,
replay correctness, or historical performance. **A one-request preflight
is not a provider SLA.**

### Configuration and secrets, stated accurately

The operator reuses the accepted `app.config.settings.binance_base_url`
surface. That is a Pydantic `BaseSettings` field, so configuration **is**
loaded from the environment and `.env` in the normal way — this document
does not claim otherwise. The narrower and true security properties are:
the operator never manually opens or dumps `.env`; it never prints
environment variables, database URLs, API keys, cookies or auth headers;
Binance public historical klines require no API key; and the only
configuration value it intentionally displays is the public Binance base
URL.

## 7. What remained true after D149 (superseded by §8)

*As of D149 — D151 materialized the dataset; see §8.* No real production
dataset existed. No production dataset hash existed. None of the 28
production series had been materialized. Replay has not run, and no historical metrics, win rate, Signal Coverage, profitability
or accuracy figure exists. Protected research is untouched: `R2C` and
`Phase 12B` remain `LOCKED / DO NOT RUN`, 2025 model performance remains
`UNCONSUMED`, and the 2026 external holdout remains `UNTOUCHED`.

## 8. D151 — production dataset materialization evidence

**A10B2B2B status at D151: `REAL DATASET MATERIALIZED / EXTERNAL_REVIEW_PENDING`; accepted in D155 — see the header.**

This section records the first real production materialization. It is
**dataset-identity evidence only**: no replay ran, and no performance,
win rate, Signal Coverage, profitability or accuracy figure was produced.

### 8.1 Start gate

HEAD `ac07f48e6c90d59b6d4341ffe020bd05754a091d` with a clean tree; D150 CI
run `35747709136` `completed`/`success` on both `engine` and `web`.
Repository status confirmed `A10B2B1 = DONE / ACCEPTED`,
`A10B2B2A = DONE / ACCEPTED`, `A10B2B2B = UNLOCKED / NEXT`,
`A10 = ACTIVE / NOT COMPLETE`.

### 8.2 Pre-run safety

| | |
| --- | --- |
| Dataset root | `../VSignal-data/a10/historical-dataset-v0.1` (relative to the repository root) |
| Resolved | outside the repository; not a symlink back into it; absent before the run |
| Free space before | **15.59 GiB** (threshold 15.00 GiB — **PASS**) |
| Pre-run status | 0/28 complete, 0 in progress, 28 not started, 0 candles, 0 bytes, snapshot missing |

**A first D151 execution halted at this gate** with only 2.74 GiB
available and started nothing — no root, no request, no commit. Space was
freed and the gate re-checked before this run proceeded.

### 8.3 Materialization run

| | |
| --- | --- |
| Attempts | **1** |
| Command | the accepted operator's `materialize --root …`, under foreground `caffeinate -im`, one process |
| Start (UTC) | `2026-09-22T16:04:50Z` |
| End (UTC) | `2026-09-22T17:00:49Z` |
| Duration | ~56 minutes |
| Exit | `0` |
| Interruptions / resumes | **none** — no transient failure, no KeyboardInterrupt, no resume |
| Provider | Binance Spot public historical klines via `settings.binance_base_url` (`https://api.binance.com`), no API key |
| Other providers | Alpha Vantage 0, Gemini 0, Vercel 0 |

Success required **both** `acquire_production_dataset` returning and
`verify_persisted_dataset` returning an accepted
`HistoricalDatasetManifest`. Both happened inside this single invocation.

### 8.4 Final operational status

28/28 COMPLETE, 0 in progress, 0 not started — **8,342,336 candles**,
**3,235,539,223 committed bytes**.

Root inspected read-only: 28 canonical series directories, 28
`candles.ndjson`, 28 `state.json`, **0 `*.partial`**, `snapshot.json`
present, `manifest.json` present. On-disk size **3.1 GiB**; free space
afterwards **13.63 GiB**.

### 8.5 Verified dataset — both passes

| | First verification (inside `materialize`) | Second, provider-free `verify` |
| --- | --- | --- |
| dataset_version | `historical-dataset-v0.1` | `historical-dataset-v0.1` |
| provider_identity | `BINANCE_SPOT_PUBLIC_KLINES` | `BINANCE_SPOT_PUBLIC_KLINES` |
| window | `[2022-01-01T00:00:00Z, 2025-01-01T00:00:00Z)` | same |
| series | 28 | 28 |
| candles | 8,342,336 | 8,342,336 |
| dataset_hash | `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` | identical |

The second run (`2026-09-22T17:01:14Z` → `17:17:06Z`, ~16 minutes) made
**zero Binance requests** — it re-read all 8.3 M persisted candles through
the accepted pass-1 scanner and sealed pass-2 hasher.

**REAL PRODUCTION DATASET HASH =
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`**

This establishes **dataset identity under the accepted protocol only**. It
is not accuracy, win rate, profitability, Signal Coverage or historical
performance.

### 8.6 Manifest sidecar

`manifest.json` records the same hash and carries **no pass-two seal** — it
was read as audit metadata and not deserialized into trusted evidence. The
second `verify` is the authority, and the sidecar agreed with it.

### 8.7 Per-series verification summary

| Symbol | TF | candles | first_open | last_open | gaps | segments |
| --- | --- | ---: | --- | --- | ---: | ---: |
| BNBUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 | 1 | 2 |
| BNBUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 | 1 | 2 |
| BNBUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 | 1 | 2 |
| BNBUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 | 1 | 2 |
| BNBUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 | 1 | 2 |
| BNBUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 | 0 | 1 |
| BNBUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 | 0 | 1 |
| BTCUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 | 1 | 2 |
| BTCUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 | 1 | 2 |
| BTCUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 | 1 | 2 |
| BTCUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 | 1 | 2 |
| BTCUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 | 1 | 2 |
| BTCUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 | 0 | 1 |
| BTCUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 | 0 | 1 |
| ETHUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 | 1 | 2 |
| ETHUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 | 1 | 2 |
| ETHUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 | 1 | 2 |
| ETHUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 | 1 | 2 |
| ETHUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 | 1 | 2 |
| ETHUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 | 0 | 1 |
| ETHUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 | 0 | 1 |
| SOLUSDT | M1 | 1,578,160 | 2022-01-01 00:00 | 2024-12-31 23:59 | 1 | 2 |
| SOLUSDT | M5 | 315,632 | 2022-01-01 00:00 | 2024-12-31 23:55 | 1 | 2 |
| SOLUSDT | M15 | 105,211 | 2022-01-01 00:00 | 2024-12-31 23:45 | 1 | 2 |
| SOLUSDT | M30 | 52,606 | 2022-01-01 00:00 | 2024-12-31 23:30 | 1 | 2 |
| SOLUSDT | H1 | 26,303 | 2022-01-01 00:00 | 2024-12-31 23:00 | 1 | 2 |
| SOLUSDT | H4 | 6,576 | 2022-01-01 00:00 | 2024-12-31 20:00 | 0 | 1 |
| SOLUSDT | D1 | 1,096 | 2022-01-01 00:00 | 2024-12-31 00:00 | 0 | 1 |

Totals: **8,342,336 candles**, **20 gap records**, **48 contiguous
segments**.

### 8.8 Gap evidence

The 20 recorded gaps all fall in the same place. The **observed
persisted-data gap runs approximately 12:40–14:00 UTC on 2023-03-24**,
appears consistently across all four symbols, and its missing-bar counts
scale exactly by interval — per symbol: `M1` 80, `M5` 16, `M15` 5, `M30`
2, `H1` 1, `H4` 0, `D1` 0. `H4` and `D1` record no gap because the
interruption was shorter than one bar of those timeframes, which is why
those series hold a single contiguous segment while the others hold two.

Binance publicly documented a Spot trading interruption that day,
**beginning at 11:27 UTC with normal spot trading resuming at 14:00
UTC**. The observed gap is **consistent with** that documented outage.
Note the distinction: the missing-candle interval starts later than the
documented start, so **the gap interval alone does not establish the
exact full maintenance duration** — it records only where closed candles
are absent from the dataset.

That internal consistency is what makes it market evidence rather than an
acquisition defect. Nothing was filled, interpolated or repaired: under
the accepted protocol a gap is recorded evidence, and the verifier
accepted it. **Gaps are not a trading-performance signal and are not
interpreted as one here.**

### 8.9 Boundaries

No dataset file or raw candle entered Git — the repository was searched
for `candles.ndjson`, `candles.ndjson.partial`, `snapshot.json` and
production `manifest.json` copies and is clean, with the working tree
showing no dataset paths. No executable or test file changed: the diff
against D150 over `services/engine/app`, `services/engine/scripts`,
`services/engine/tests`, `services/engine/research` and `apps/web` is
empty.

Protected research untouched: `R2C = LOCKED / DO NOT RUN`,
`Phase 12B = LOCKED / DO NOT RUN`, `2025 MODEL PERFORMANCE = UNCONSUMED`,
`2026 EXTERNAL HOLDOUT = UNTOUCHED`. The dataset came from fresh Binance
Spot public history alone.

**No replay ran.** No `HistoricalDecisionSnapshot` replay, Stage A/B/C
evaluation, `risk-v0.3` replay, TP-vs-SL evaluation, aggregation, win
rate, Signal Coverage, profitability or performance report was created.
Those belong to later A10 slices.
