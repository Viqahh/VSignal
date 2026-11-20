# Removing the broker-only cold start

Baseline `integration/am1c-auto-monitoring` @ eadf155. Offline only: no live
capture, no provider call, no order, no notification, **no change to the
approved installed EA**, no push, merge or deploy.

## 1. Why there was no existing path to reuse

Searched first, as instructed. There is none:

| Candidate | What it actually is |
|---|---|
| `app/history/` | The audit-history service — signed records, cursors, principals. Not market data. |
| `mt5/local_gold_export.py` | Exports **one alert** into terminal Files. Not candles. |
| `mt5/account_export.py` | The account book relay. Not candles. |
| `VSigGoldAutoSnapshot.mq5` | `CopyRates(SYMBOL, period, 0, **2**, …)` — the running bar and one completed bar. |
| `VSigMonexSnapshot.mq5` | The same two bars. |

Both EAs read exactly two bars, so **no installed artefact can produce
history**, and the analysis needs 60 consecutive completed bars.

## 2. The source that needs no new gate

MetaTrader exports a chart's own bars to a text file **from its own UI**. That
is an owner action in a terminal they already operate:

- no EA is compiled → **G1 not engaged**
- no EA is installed, attached or modified → **G2 not engaged**
- no code runs in the terminal, and no broker permission is added
- nothing is captured live, and no network is reached

So the bootstrap is independently safe work, and it is complete. A new EA that
exported N bars *would* have needed G1 and G2; that route was not taken.

```bash
python -m mt5.local_gold_history JOURNAL.db EXPORT.csv POLICY.json --attestation-id OWNER-2026-11-16
```

The export carries only dates and prices. **Identity comes from the approved
policy** — broker, symbol, timeframe, UTC offset — so the file is never asked
to say what it is, and is instead checked for being consistent with what the
approval says it should be.

## 3. Bootstrapped bars are history, never evidence

This is the whole safety argument, and it rests on something already true: a
live capture is challenge-bound and host-witnessed, while an exported file is
attested by the owner and nothing more. So the two are kept apart.

| Rule | Where |
|---|---|
| Every bar carries its origin, `CAPTURE` or `BOOTSTRAP` | `candles.origin`, migrated in place |
| The **newest** bar must be a live capture, or the gateway refuses | `NEWEST_BAR_NOT_LIVE` |
| The decision candle must equal the live capture's OHLC exactly | `verify_broker_only` (unchanged) |
| A live capture replaces a bootstrapped bar; never the reverse | `Journal.ingest` |
| A bootstrapped bar never overwrites a captured one | `Journal.ingest_history` |
| An export contradicting any live capture refuses the **whole** import | `local_gold_history.bootstrap` |
| The owner is told the split, every check | `candle_history` in the view and on `/gold` |

So bootstrapped history can only ever sit *behind* the bar being decided on,
and the bar being decided on is always one this engine witnessed itself.

### What the import validates

Closed bars only (a bar whose period has not finished in broker time is
refused); boundary-aligned to the approved timeframe; strictly increasing, no
duplicates, gaps only in whole periods; `high`/`low` containing `open`/`close`;
finite positive prices; raw broker time with no timezone; the journal's own
broker scope; the approval's timeframe; a non-empty owner attestation id; and
a bounded row count. One transaction — the whole import lands or none of it.
Re-importing an overlapping export writes nothing and changes nothing.

Provenance recorded on every import: the file's SHA-256, the attestation id,
the bar range, and how many rows were read against how many written.

## 4. Preserved, and tested as preserved

Real-time capture, the single-use challenge, evidence deduplication, the
ordering rules, the journal scope binding, fail-closed refusals, and
`BROKER_VERIFIED ≠ VERIFIED` are all unchanged. `candidate()` still admits
only `VERIFIED`, so a bootstrapped broker-only decision reaches no order, and
`test_a_bootstrapped_deployment_decides_and_updates_gold` asserts that in the
same pass that asserts the decision.

Broker-agnostic: neither new module names a broker, a symbol, a suffix, a
contract size or a server offset. All four come from the approved policy.

## 5. Tests

| Suite | Result |
|---|---|
| `tests/local_gold` + `tests/platform` + `tests/cross_asset` | **1317 passed** |
| `tests/mt5` | included above |
| `apps/web` unit, `tsc --noEmit` | **53 passed**, clean |

New: `tests/local_gold/test_broker_history.py` (25) — one live capture plus an
export deciding immediately; the live bar never replaced; a later capture
upgrading a bootstrapped bar; bootstrapped history alone refusing to decide;
re-import changing nothing; a contradicting export refused whole with nothing
written; incomplete candles; malformed, misaligned, mis-ordered, implausible
and oversized files; another broker's export; another timeframe's approval; an
unattested import; the headerless comma format; the recorded provenance; that
`parse` never writes; the bootstrapped end-to-end `check()` with a provider
double that raises if constructed; and the reduced approval surface.

Ruff: engine **29**, mt5 **14** — both identical to the baseline, none in the
lines changed here.

One pre-existing test, `tests/cross_asset/test_ctrader.py::test_no_trading_payload_type_exists_in_the_adapter`,
reads `app/cross_asset/ctrader.py` by relative path and so fails unless pytest
is run from `services/engine`. It passes there. Not related to this work.

## 6. Runtime authorization for a live broker-only run

Re-derived from the spec's own rule — *"Each gate applies to its own action
and to nothing else"* — rather than carried forward:

| Gate | Applies? | Why |
|---|---|---|
| **G1** compile | **No** | Nothing is compiled. The bootstrap is a MetaTrader UI export. |
| **G2** install/attach | **No**, if the terminal is untouched | AM1E granted it, the owner installed and attached the approved 5-second EA, and that is the EA a broker-only run uses. Needed again only if the EA is moved, replaced or re-attached. |
| **G3** comparison policy | **No** | Nothing is compared. The reference-basis requirement does not arise. |
| **G4** quote/spread policy | **No** | Nothing is alerted. `quote_eligibility` is reported as `UNAPPROVED` and nothing asks for more. |
| **G5** device binding | **No** | Nothing is delivered. |
| **G6** one authorized real-broker monitoring window | **YES** | This is monitoring on real broker data. |
| **G7** handset send | **No** | Nothing is sent. |
| **D4/D4a** session calendar | **No**, for a window inside a trading session | Only `session_gap` evidence consults it. |
| **D5** bounds | **No** | `max_provider_calls_per_day` is moot with no provider. |

A broker-only approval is also **smaller** than the full one, which
`test_a_broker_only_policy_needs_neither_a_reference_basis_nor_a_quote_policy`
pins: no `reference_price_basis`, no `quote_policy_id`. It does still need the
**host-clock proof group** (`host_clock_proof_id`,
`max_host_observation_seconds`, `max_host_clock_drift_seconds`), because the
bridge never lets a capture state its own terminal time, so the host
observation is the only thing bounding when the capture happened.

## 7. The single next action for live UAT

**Owner grants G6: one authorized real-broker monitoring window, with an
approved broker-only M15 (or H1) policy and `VSIGNAL_LOCAL_GOLD_MARKET_DATA=BROKER`.**

Within that window the sequence is: export the chart's history from
MetaTrader, import it with `mt5.local_gold_history`, start the bridge, and the
first completed candle captured live produces a `BROKER_VERIFIED` decision on
`/gold`. No 15-hour wait, no provider call, no alert and no order.
