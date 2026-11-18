# Phase 3 Full Auto Trading Demo — offline handoff

**State:** READY FOR LIVE DEMO UAT on `codex/phase2-unified`. This is an
offline engineering result, not a live Demo PASS. Phase 2 live monitoring PASS
and its recovered one-bar M15 miss remain accepted at the Phase 2 checkpoint.

## Integrated result

- The authenticated platform keeps the existing FastAPI engine, Next.js UI,
  device-bound agent, MT5 history/capture path, scheduler, ledger and risk
  guards. `CrossAssetAnalysisService` remains the BUY/SELL/NO_TRADE authority.
- A separately installed `broker-first-execution-approval.json` binds user,
  device, masked account, server, symbol, M15/H1, target mode, time window,
  maximum lot and at most two positions. It is checked against a fresh Demo
  terminal book or read-only account export before Start and each entry.
  `BROKER_VERIFIED` stays labelled as such. Missing, stale, revoked or wrong
  account evidence blocks entries.
- Settings support independent M15/H1, Buy/Sell/Both, manual lot or balance
  divided by 100000 rounded down to the broker step, manual SL/TP or ATR14
  exits from 15 consecutive closed candles, daily profit/loss and entry
  limits, trading hours, bounded SL re-entry, 60-minute TP cooldown, maximum
  two managed positions, optional owned-only close after 24 hours, and
  Start/Pause/Stop plus the emergency kill switch. Every entry requires a
  broker-side protective stop.
- The existing account-wide intent ledger claims each bar/nonce, reconciles
  receipts and the terminal book, retains uncertain outcomes as occupied
  risk, handles partial fills, and resumes safely after restart. Timed close
  commands target only the matching VSignal position ticket, magic and
  comment; unrelated positions, including StarEA, are untouched.
- The Indonesian dark-theme account page shows connected balance, equity,
  broker positions, running and realized P/L, execution history, and
  per-timeframe forward performance. Paper and Demo outcomes stay labelled
  separately. Paths and state are environment-configured for a future Windows
  VPS move; the host agent already uses a single-instance lock and device
  lease. No VPS was deployed.

## Offline evidence (2026-11-18)

- **216 targeted engine tests passed** across execution, broker-only checks,
  Demo bridge, risk/restart, automatic pipeline and agent HTTP integration.
  The extended real HTTP agent journey uses actual 900s/3600s M15/H1 candle
  boundaries, automatic history publication, `BROKER_VERIFIED` cycles, a
  separate bound approval, two paper entries (one per timeframe), protective
  exits, account isolation, Pause and Stop. The broker-first focused journey
  checks ATR exits, one-entry deduplication and an owned 24-hour close with an
  accelerated clock.
- **1 Chromium end-to-end browser journey passed** against local FastAPI and
  Next.js servers with real session cookies and agent CLI: login, M15/H1
  approvals and monitoring, automatic verified cycles, two paper positions
  with SL/TP, dashboard history, Pause and Stop. **14 account UI tests passed**
  and TypeScript typecheck passed.
- All tests used synthetic or file-backed broker evidence. External provider
  calls, notifications and actual Demo orders: **zero**. Engine and host Demo
  send constants remain false; EA order-send macro remains undefined. No EA
  compilation or installation occurred. StarEA was untouched.

## Gate 4A–4C live Demo UAT requirements

Each gate needs a separate owner authorization and a time-bounded review ID.
Do not infer a later gate from an earlier one.
Use the existing local web `:3017` and engine `:8018`, with a new approved
UAT window. Revalidate the Phase 2 broker/session/M15/H1/D5 bounds for
execution; attest host-clock drift at no more than 2 seconds and each host
observation at no more than 120 seconds. Execution stays off and the kill
switch on until the applicable gate is explicitly authorized.

1. **Gate 4A — transport and account proof:** approve the isolated Demo
   terminal, account binding, server/symbol, broker volume/stop/fill rules,
   commission and session calendar, host clock drift and fresh full terminal
   book. Review the send-enabled host and EA source, compile and install only
   in that isolated terminal after explicit approval. Keep live-money accounts
   excluded, StarEA separate, and the kill switch engaged until the test.
2. **Gate 4B — one controlled Demo order:** approve one exact canonical
   BUY/SELL decision, timeframe, bar, nonce, price, lot, SL/TP, cash loss,
   spread, account and short expiry. Observe one broker receipt and complete
   order/deal/position reconciliation, including rejection or unknown outcome
   handling. Authorize the send separately from the 4A installation.
3. **Gate 4C — autonomous Demo run:** approve a bounded M15/H1 window,
   maximum two managed positions, daily limits, SL re-entry and TP cooldown,
   24-hour close behavior, Stop, expiry and device revocation. Attest the host
   clock, observation bound and broker session policy before Start. Verify
   multiple real candle cycles, no duplicate orders across timeframes/restart,
   balance/equity/positions/P&L/dashboard updates, and safe teardown. Zero
   paid data calls and notifications unless separately authorized.

**Unresolved live-only work:** EA compilation/install, terminal-specific
stop/fill behavior, real Demo receipts and autonomous live acceptance have
not been performed or authorized. Do not call Phase 3 live PASS until all
three gates pass on the isolated Demo terminal.
