# Gold broker-only live UAT — readiness, the session-gap finding, and the G6 request

Baseline `dbcd1e0`. Offline only: nothing here called a provider, placed an
order, sent a notification, touched StarEA, pushed, merged or deployed. The
readiness checks below are read-only observations of an already-running
terminal.

## 1. Native MT5 CSV is compatible — no new export format

MetaTrader's own chart export (Charts -> Save As, or the History Center
export) is already accepted by `app/local_gold_history.parse`:

| Native trait | How the parser handles it |
|---|---|
| `<DATE>\t<TIME>\t<OPEN>...` header row | `_HEADER` skips any leading `<?date` line, case-insensitive |
| tab, comma or semicolon separators | `_SPLIT = re.compile(r"[\t,;]")` |
| date and time in **two** fields | `split_stamp` detects `":" in fields[1] and ":" not in fields[0]`, then reads `fields[2:6]` |
| date and time in **one** field | same code path reads `fields[1:5]` |
| naive broker-server timestamps | required; a timezone suffix is refused |
| trailing TICKVOL / VOL / SPREAD columns | ignored |

So the owner exports from the terminal and runs the existing CLI:

```
python -m mt5.local_gold_history JOURNAL.db EXPORT.csv POLICY.json --attestation-id <owner id>
```

No EA change, no new broker permission, and no G1/G2 exercise: the export is a
terminal UI action on data the terminal already holds.

## 2. The real blocker found: H1 could never reach 60 bars

`BrokerCandleGateway` requires `MINIMUM_BROKER_CANDLES = 60` bars ending at a
live `CAPTURE`. Until this phase it required them **strictly contiguous**.

Measured against the Monex-Demo schedule the EA itself exported
(`MONDAY..FRIDAY: [[3660, 86340]]`, i.e. 01:01-23:59, no weekend):

| Timeframe | Bars over 9 days | Longest strictly-contiguous run | 60 reachable? |
|---|---|---|---|
| M15 | 644 | **92** | yes |
| H1 | 161 | **23** | **no** |

The daily 23:59->01:01 closure interrupts every run, so under a strict no-gap
rule **H1 monitoring could never produce a decision** — on any broker with a
daily break, not only this one. That is a genuine blocker, and it was fixed
offline.

### The fix, which invents no closure rule

`_contiguous` was replaced by `_run_to_newest`, which walks back from the
newest bar and accepts a gap **only** when the pre-existing
`scheduled_gap(earlier, later, sessions, timeframe)` says the broker's own
exported session schedule shuts every candle that is missing. The schedule
comes from the capture in the journal (`journal.latest()`), not from a
constant: no session table is hardcoded, and a journal with no captured
schedule falls back to the old strict behaviour, where any gap ends the run.

The comparison is done in raw broker server time, which is what the session
table is expressed in. The resulting series is the same one the broker's own
`CopyRates` would return, which is the point.

Still enforced, unchanged:

- the newest bar must be `CAPTURE`, not `BOOTSTRAP` (`NEWEST_BAR_NOT_LIVE`);
- fewer than 60 bars in the run still refuses with `INSUFFICIENT_HISTORY`;
- an **unscheduled** gap still breaks the run;
- misaligned bars are dropped before the run is built.

Covered by `tests/local_gold/test_broker_sessions.py` (7 tests, including the
measurement above) and the native-format cases added to
`test_broker_history.py`.

## 3. Read-only readiness evidence

Observed, not changed:

| Check | Observation |
|---|---|
| Isolated VSignal MT5 terminal | running; StarEA terminal untouched |
| EAs attached | `VSigGoldAutoSnapshot` on XAUUSD.m M15 and H1, both writing snapshots |
| Latest snapshot identity | `account_mode=DEMO`, `server=Monex-Demo`, `symbol=XAUUSD.m`, `chart_price_basis=BID` |
| Captured sessions | `3660,86340` Mon-Fri |
| Web dashboard :3017 | HTTP 200 |
| Platform engine :8018 | responding |
| Port 8000 (local gold engine) | no listener — expected, started per UAT |
| launchd leftovers | none |
| Broker history available | ~31 MB of 2026 XAUUSD.m history downloaded in the terminal |

## 4. The bounded M15/H1 live workflow, once G6 is granted

1. Export XAUUSD.m M15 and H1 history from the isolated terminal (UI action).
2. Bootstrap each journal with `mt5.local_gold_history` under an owner
   attestation id. Rows land as `BOOTSTRAP`; a later live capture of the same
   bar upgrades it to `CAPTURE` without losing the live reading.
3. Start the engine with `VSIGNAL_LOCAL_GOLD_MARKET_DATA=BROKER` and the
   broker-only approved policies for M15 and H1, journals on distinct paths.
4. Start the host agent and bridge for the authorized window only.
5. Watch `/gold`: each completed bar should produce `BROKER_VERIFIED` with
   `reference_status = NOT_COMPARED`, and `candle_history` should show the
   `BOOTSTRAP`/`CAPTURE` split moving toward `CAPTURE`.
6. Exercise Start/Stop, a replayed capture (expect 409), and expiry.
7. Stop the agent and bridge, detach, teardown.

Throughout: automatic execution **OFF**, kill switch **ON**, Algo Trading OFF,
no paid provider configured, no notification target configured.
`BROKER_VERIFIED` is not execution `VERIFIED` and reaches no execution gate.

## 5. What is still not granted

| Gate | Needed for this UAT? | Status |
|---|---|---|
| G6 — one authorized real-broker monitoring window, with a start time and a duration | **yes, the only blocker** | NOT GRANTED |
| G2 — install/attach an EA | no; the approved EAs are already attached and are reused as-is | n/a this window |
| G1 — compile | no; nothing is rebuilt | n/a this window |
| G3 — approved comparison policy incl. reference basis | no; broker-only monitoring never calls `compare()` | NOT GRANTED, not required here |
| G4 — quote/spread policy | required only if the quote gate is exercised; broker-only decisions do not need it | NOT GRANTED |
| G7 — handset send | no; no notification is sent | NOT GRANTED |

Offline work is complete. The single next action is the owner granting **G6**
with an explicit start time and window length (one H1 bar plus margin, so
roughly 90 minutes, is enough to see both timeframes decide).
