# Controlled MT5 Demo UAT — held for PM approval

**State:** local engineering preparation only. Do not run this against a terminal yet. `REAL_CAPTURE_AUTHORIZED`, `DEMO_SEND_AUTHORIZED`, `MOBILE_SEND_AUTHORIZED`, and the MQL notification compile gate remain off. The G2 redacted 2026-10-29 snapshot is a regression fixture, not current authorization or proof of broker time.

## 1. Approval record before touching the Demo terminal

PM and the account owner must record separate, current, scoped approvals for (a) reading Monex-Demo `XAUUSD.m`, (b) one broker-native Demo order, and (c) one MT5 Mobile notification. Each record needs the owner/account and bound device, permitted timeframes, expiry, explicit maximum volume/loss, revocation method, and reviewer. Do not carry forward a G2 approval. Verify source rights for automated Monex capture. Verify the host clock, broker chart/server UTC and DST rule, M15/H1 completed-bar mapping, quote timestamp/freshness, symbol tick and stop levels, spread/session policy, and approved D3-D5 comparison bounds with new dated evidence. Reconcile any conflict with `docs/RESEARCH_AND_SYSTEM_SPEC.md` and `CURRENT_PHASE.md` before changing a gate.

## 2. Local host preflight (read only)

1. On the owner's isolated Demo terminal, record build, server, demo mode, masked login, exact symbol, and terminal-local `MQL5/Files` path. Confirm the StarEA files, chart, magic number, and orders are untouched.
2. Record `XAUUSD.m` digits, point/tick size and value, contract size, minimum/step/maximum lot, permitted filling modes, stops/freeze levels, spread, margin, commission, session schedule, and current Bid/Ask with tick timestamp. Do not infer omitted values from the account aggregate export.
3. At two independently recorded UTC instants including a DST boundary, capture broker chart/server time and completed/running M15 and H1 opens. Have the reviewer sign the offset rule and reject ambiguous periods.
4. Enroll this host from `/account`; keep its token only in the host environment. Confirm that another user's token or device cannot submit for this account, and that revocation takes effect. Never put passwords or the full account number in a screenshot, file, log, browser, or API body.
5. With real capture separately authorized, run the existing G2 read-only snapshot EA on both timeframes. The agent writes a distinct one-use challenge file for each timeframe, observes only a new matching snapshot, and sends the host observation window and monotonic duration. Record the accepted nonce, broker-native bar open, mapped UTC open, running-bar open, tick age, and backend verification. A mismatch, stale tick, missing frame, expired approval, host clock anomaly, or failed comparison must yield no executable decision. Use the scheduler's durable state; do not recover or replay a bar to obtain an order.

## 3. One-order Demo exercise (separate authorization)

**Engineering gate still required:** implement and independently review a broker-native MT5 terminal command/receipt transport and complete position plus order/deal history export. The current account export exposes aggregate positions only and cannot prove an order absent. Keep Demo auto-entry disabled until this is complete and tested; `PreparedMt5DemoExecutor` intentionally refuses sends.

1. Freeze and review the exact execution policy in `/gold`: direction, manual or equity-based lot, SL/TP mode and distances, maximum spread/exposure/concurrent positions, daily profit/loss/trade caps, cooldown, re-entry, session, kill switch, and M15/H1 selection. Confirm the MT5 account is Demo and `trade_allowed` is true from the terminal immediately before sending. The account's read-only diagnostic export deliberately reports `trade_allowed=false` and is never order authority.
2. Produce one fresh canonical `VERIFIED` BUY or SELL cycle for the current completed bar and current approval. The order identity must bind account, timeframe, direction, bar open, decision nonce and magic/comment. NO_TRADE or a merely historical VERIFIED view must not send.
3. Review the exact `MqlTradeRequest` against current broker quote, tick/stop levels, volume step, margin and approved spread. Capture the request fingerprint and one durable reservation before the terminal call. Engage the kill switch and demonstrate that no pending order can pass it; reset only under the owner's approval.
4. Authorize **one** bounded Demo order. Save the terminal request/result retcode, order/deal/position tickets, full position enumeration and complete history window. Reconcile the backend intent with broker evidence before treating it as open or closed. A timeout, disconnect, unknown retcode or missing history remains `UNCERTAIN`, occupies risk, and must never be retried as another order.
5. Exercise a second attempted send of the same bar/nonce, a reconnect/restart, price movement, spread spike, a crossed daily limit, an opposite signal, cooldown after TP and re-entry after SL. Confirm each refusal in the ledger and terminal history. Verify two users' ledgers and device tokens remain isolated. Stop immediately on any unexplained broker order or position.

## 4. MT5 Mobile (separate opt-in)

The user enters their own MetaQuotes ID in `/gold`; the backend stores only a salted fingerprint and masked suffix. The adapter is disabled by default and sends nothing. After a separate handset/terminal pairing approval, verify the matching ID on the owner's device, permit one non-sensitive test alert, record a delivery receipt and failure behavior, then revoke it. Do not send account details, tokens or order instructions in a push.

## 5. Acceptance bundle and rollback

Keep a redacted, timestamped bundle with approval IDs and expiries, host/device fingerprint, source-rights decision, broker time/DST proof, both timeframe captures and challenges, comparison/freshness verdicts, exact policy and request, terminal result and full reconciliation evidence, negative-risk cases, one handset receipt if separately approved, and browser/engine test logs. The reviewer compares hashes and account identity before accepting. To stop, engage the kill switch, stop the host agent, revoke the device and each approval, and disable mobile opt-in. An unresolved intent remains visible and blocked until complete broker history settles it; do not delete the ledger to clear it.
