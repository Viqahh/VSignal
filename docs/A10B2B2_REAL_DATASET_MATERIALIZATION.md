# A10B2B2 — Real Dataset Materialization

**A10B2B2A status: `DONE / ACCEPTED` (D150).** Final external review:
**PASS — P0 = 0 · P1 = 0 · P2 = 0.** Accepted head
`674d2230c8a7ebc97e94794a2d3054cbdc979ef3` (D149) with CI run
`35744715400` green on `engine` and `web`.

**A10B2B2B status: `UNLOCKED / NEXT`, not started.**

**No full production dataset was downloaded in D149 or D150.** The only
live call across both tasks was a single Binance Spot historical-klines
request covering five minutes of 2022 data, which persisted nothing. No production dataset exists, no
production dataset hash exists, no replay has run, and no historical
performance result has been generated.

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
  A10B2B2A was externally accepted. That acceptance landed in D150, so
  A10B2B2B is now `UNLOCKED / NEXT` and has not started.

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

## 7. What remains true after D149

No real production dataset exists. No production dataset hash exists.
None of the 28 production series has been materialized. Replay has not
run, and no historical metrics, win rate, Signal Coverage, profitability
or accuracy figure exists. Protected research is untouched: `R2C` and
`Phase 12B` remain `LOCKED / DO NOT RUN`, 2025 model performance remains
`UNCONSUMED`, and the 2026 external holdout remains `UNTOUCHED`.
