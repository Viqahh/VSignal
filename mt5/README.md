# MT5-2A: local Monex demo snapshot

## MT5-2C1 synthetic offline simulator

`offline_monitor.py` has no MT5 or provider adapter. Drive `Monitor` with an
injected monotonic clock, synthetic `Snapshot` values, a fake sink, and a
caller-owned journal shared across simulated restarts. `interrupt("SLEEP_WAKE")`
models sleep/wake; other failures arise from `poll`. `UNAVAILABLE` requires
manual `stop()` and `start()` before another poll. `last_good` is historical
only. Each accepted poll sends an `Observation` with fresh Bid/Ask; its
`new_bars` contains only newly completed timeframes and may be empty. The raw
integer bar/tick times have no verified UTC/DST meaning.

The journal is an in-memory test stand-in, not durable storage. The sink is an
injected test callback, not a file writer. No live monitoring, alerts, or
broker-time validation is provided. Run the focused offline check with
`python3 -m unittest discover -s tests/mt5 -p 'test_*.py'`.

`VSigMonexSnapshot.mq5` is a one-shot **Script** for manual observation only. It reads the exact `Monex-Demo` demo account's `XAUUSD.m` symbol, one current Bid/Ask tick, symbol specifications, trading sessions, and the latest completed M15 and H1 bars. The output retains broker timestamps. UTC alignment, DST, quote freshness, and feed equivalence remain unverified. Nothing is sent to VSignal or Twelve Data.

## Install and run on macOS/Wine

1. In the already-running MT5 terminal, confirm the server is exactly `Monex-Demo`, the account is **Demo**, and `XAUUSD.m` is available. Keep SAS StarEA and its chart untouched.
2. Use **File → Open Data Folder** in that terminal. Open `MQL5/Scripts` and copy `VSigMonexSnapshot.mq5` there. This terminal command is safer than assuming a Wine prefix path, which can differ between installations.
3. Open that file in MetaEditor and compile it. Resolve any compile error before running. In MT5 Navigator, refresh **Scripts**.
4. Open a **separate** `XAUUSD.m` chart with no EA attached. Drag the script from Navigator onto that chart once. Do not enable trading, DLL imports, or WebRequest for it. A Script runs once and exits.
5. Use **File → Open Data Folder** again and open `MQL5/Files`. Look for `VSignal_MT5_2A_XAUUSD_m_<tick_time_msc>.txt`. This is the terminal-local folder, not `Terminal/Common/Files`. A repeated run with the same tick timestamp refuses to overwrite the first file.
6. If the Experts/Journal tab reports a refusal, no valid snapshot was produced. Do not treat a prior file as current. Share only the snapshot and redacted terminal evidence; check the file before sharing. Never share account numbers, credentials, orders, positions, balances, or personal identifiers.

`local_gold_bridge.py` relays a capture whose completed and running M15 candles
are not adjacent, carrying the snapshot's raw session schedule so the backend can
test whether the broker's own schedule shuts every missing candle. A gap is
explicit evidence that never verifies and never alerts; an unscheduled missing
candle is still refused. This tests raw broker times against raw broker session
seconds and establishes no UTC offset or DST rule.

The script cannot establish the quote's age against trusted UTC time or the broker's timezone/DST rule. Those require separate evidence before any same-bar comparison. Its `session.*` values are raw broker session seconds, and `M15/H1.running_open_server` is recorded solely to show which bar was excluded.

## MVP2-B2 W1: the offline runner (`local_gold_runner.py`)

`monitor()` always issued one challenge per M15 window and bound one capture
to it; nothing passed it an issuer, a submitter or a cycle trigger, so no
configuration could accept a capture. `local_gold_runner.py` is that caller
and adds no rule of its own: it uses `/challenge`, `/evidence`, `/failure` and
`/cycle` exactly as the engine defines them, with the bridge token for the
first three and the owner token for the cycle.

**W1 is an offline integration scaffold, not an operational end-to-end run.**
It proves the wiring against fixtures; it has never spoken to the owner's
backend, a terminal or a broker. The `Backend` transport is disabled outright:
every call refuses before a request exists, whatever opener it was handed, and
`run` refuses a `Backend` by type — a subclass included — before the first
challenge. An injected opener is a transport, not a permission, so nothing a
caller passes re-enables it. The accepting orchestration is driven by
in-process fakes that answer the four calls and touch no socket. Approval
identifiers in a file, synthetic or otherwise, change none of this — the
authorization they would need is G6, which is NOT GRANTED, and sending is
exactly what G6 authorizes.

Without an approvals file it only observes: nothing is issued, so nothing can
be bound and nothing is sent. An accepting run needs every approval named
explicitly — approved bounds (D5), the approved session calendar (D4), the
approved broker UTC offset (G3) and the authorized window (G6) — and all of
them are **unapproved today**, so no accepting run is authorized. It is not a
scheduler: one run watches the bounded number of windows it was given and
exits. A crashed run leaves its challenge behind; the next run refuses to
overwrite a challenge it did not write, and the owner clears it first.

Two contracts must change before W1 could ever become an operational run, and
neither is changed here:

1. **Host-observed evidence.** The monitor loop submits what `collect` read,
   which carries no host observation window and no terminal capture claim the
   engine will trust. Against the real `/evidence` handler that capture is
   accepted and then judged `UNAVAILABLE`, so no cycle can follow. MVP 1's
   `--watch` path uses `observe`, which witnesses the file's arrival; the
   monitor path would need the same evidence before anything could verify.
2. **Bar-scoped `/cycle`.** The endpoint takes no candle: it reads the
   engine's own clock and processes whatever bar is complete then, so the
   binding to the candle just accepted cannot be guaranteed by the contract,
   only checked afterwards against the `bar_open_utc` it reports. The cycle
   path is therefore disabled by default and a fixture that enables it also
   requires the window not to have moved.
