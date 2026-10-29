# MT5-2A: local Monex demo snapshot

`VSigMonexSnapshot.mq5` is a one-shot **Script** for manual observation only. It reads the exact `Monex-Demo` demo account's `XAUUSD.m` symbol, one current Bid/Ask tick, symbol specifications, trading sessions, and the latest completed M15 and H1 bars. The output retains broker timestamps. UTC alignment, DST, quote freshness, and feed equivalence remain unverified. Nothing is sent to VSignal or Twelve Data.

## Install and run on macOS/Wine

1. In the already-running MT5 terminal, confirm the server is exactly `Monex-Demo`, the account is **Demo**, and `XAUUSD.m` is available. Keep SAS StarEA and its chart untouched.
2. Use **File → Open Data Folder** in that terminal. Open `MQL5/Scripts` and copy `VSigMonexSnapshot.mq5` there. This terminal command is safer than assuming a Wine prefix path, which can differ between installations.
3. Open that file in MetaEditor and compile it. Resolve any compile error before running. In MT5 Navigator, refresh **Scripts**.
4. Open a **separate** `XAUUSD.m` chart with no EA attached. Drag the script from Navigator onto that chart once. Do not enable trading, DLL imports, or WebRequest for it. A Script runs once and exits.
5. Use **File → Open Data Folder** again and open `MQL5/Files`. Look for `VSignal_MT5_2A_XAUUSD_m_<tick_time_msc>.txt`. This is the terminal-local folder, not `Terminal/Common/Files`. A repeated run with the same tick timestamp refuses to overwrite the first file.
6. If the Experts/Journal tab reports a refusal, no valid snapshot was produced. Do not treat a prior file as current. Share only the snapshot and redacted terminal evidence; check the file before sharing. Never share account numbers, credentials, orders, positions, balances, or personal identifiers.

The script cannot establish the quote's age against trusted UTC time or the broker's timezone/DST rule. Those require separate evidence before any same-bar comparison. Its `session.*` values are raw broker session seconds, and `M15/H1.running_open_server` is recorded solely to show which bar was excluded.
