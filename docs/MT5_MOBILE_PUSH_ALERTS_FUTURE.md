# MT5 Mobile Push Alerts — future opt-in delivery note

**Status:** product requirement / design note only; NOT IMPLEMENTED, NOT ACTIVATED, and not an amendment to the unmerged MT5-2C0 design (Draft PR #36). Source baseline: merged main `92262276b58b2c93e8ae055ff3b3752ddac1d51b`. No trading, market-provider calls, installation, notification transmission or data access is authorized by this document.

## User request / expected experience

VSignal should eventually allow a user to receive **final accepted market-condition alerts** in their **MetaTrader 5 iOS or Android** application's Messages/Notifications, using a **MetaQuotes ID** that **the user supplies/configures themself**. The identifier is **not** their broker login, trading account number, password, or a generic Client ID; it identifies an installation of MT5 mobile, not an authenticated VSignal customer.

The supplied screenshot depicts MT5 desktop `Tools > Options > Notifications` with `Enable Push notifications` and the MetaQuotes ID field. **Never copy/publish the screenshot, account number, balance or visible MetaQuotes ID into source, tests, logs, PRs, screenshots or sample configurations.** Use entirely invented IDs in fixtures.

## Verified official MT5 integration semantics

- MT5 desktop supports specifying MetaQuotes IDs under `Tools > Options > Notifications` and the user can select `Test`. The iOS/Android app exposes its MetaQuotes ID under `Messages`; the user must enable device app notifications. A desktop terminal MQL5 Expert Advisor/script can call `SendNotification(text)` to the IDs configured in **that terminal**. Official references: https://www.metatrader5.com/en/terminal/help/startworking/settings ; https://www.metatrader5.com/en/mobile-trading/iphone/help/settings_messages ; https://www.metatrader5.com/en/mobile-trading/android/help/messages ; https://www.mql5.com/en/docs/network/sendnotification .
- `SendNotification` supports at most **255 characters**, max **2 calls/s** and **10 calls/min**, with errors for incorrect settings and rate limits. The desktop platform documents a maximum of **4 MetaQuotes IDs configured per terminal**. These are per-terminal limits, **not a scalable server API** that can address arbitrary customer IDs. No direct public VSignal-Web-to-MT5-mobile push endpoint is established by the official documentation.
- A successful `SendNotification` return means the terminal reported **send success**; it is not proof that the destination handset displayed or acknowledged it. Delivery depends on online terminal/relay, MetaQuotes infrastructure, mobile connectivity and device notifications.

## Owner-selected monitoring modes — planned UX, not implemented

The user should be able to choose **MANUAL** or **AUTO (scheduled observation and optional notification only)**. **AUTO never means automatic buy/sell, order placement or position management.** VSignal monitoring and MetaQuotes mobile delivery are separate opt-in controls.

| Mode | User-facing interaction | Runtime meaning |
| --- | --- | --- |
| **Manual — Check Now** | Select Gold/timeframe and click **Check Now** for one on-demand analysis; refresh deliberately to request another. | One bounded request, display source, closed-candle timestamp, freshness and unavailable reason. No periodic scheduling and no auto-alert on future candles. |
| **Manual — Start/Stop Monitoring** | Click **Start Monitoring**, view an obvious active badge and **Stop** control; optional alerts toggle independently. | One bounded read-only local session, never silently restarts on crash/sleep/disconnect. Requires independently approved 2C live read and new-decision gates. Not the same as the already implemented on-demand VSignal Scanner. |
| **Auto — Scheduled Monitoring** | Toggle Auto on; set **days of week**, **start time**, **end time**, **explicit IANA timezone**, allowed **M15/H1** timeframe(s), and **notifications on/off**. Show the next planned session and visible **Pause/Resume**. | The schedule activates observation only in permitted windows and emits an eligible alert only after a **new verified closed candle** and final accepted signal. It never trades or creates alerts from stale/no-trade/unknown data. |

**Recommended default:** Manual **Check Now**, with monitoring and notifications off. In Auto, the user may choose a window such as **Mon–Fri 08:00–17:00 Asia/Jakarta**; this is only an example, **not** a hard-coded default. Explicitly handle windows crossing midnight, weekdays vs overnight, timezone DST and market sessions. An out-of-window, missed, expired, duplicate, gap-tainted or unverifiable event is **not** sent later as a catch-up alert. The user can always pause Auto and disable delivery.

**Separate preferences:** mode = when VSignal observes; notification preference = whether/how the user is notified; delivery channel = VSignal UI (future separately approved) or MT5 mobile through verified MetaQuotes ID/relay. A manual Check Now never silently enrolls the user in monitoring or push. Even in Auto mode, notify only final, nonexpired, deduplicated, risk-accepted decisions; do not send every poll or every tick. Device-ID ownership, terminal-only push limits, confirmed-delivery semantics and user consent remain required.

**Execution gate:** A schedule needs a durable, idempotent, resource-bounded runtime with session/freshness policies and explicit deployment/ownership review. A local Wine/MT5 terminal that is closed or asleep **cannot guarantee scheduled monitoring or delivery**. Persistent cloud monitoring and scalable MT5 mobile delivery are additional separately reviewed architecture choices; neither is provided by the existing local synthetic simulator or MT5 desktop notification settings. This note authorizes no scheduler, live polling, background launch, UI, or push implementation.

## Proposed minimal manual-first product flow

1. **Target UX:** in a future authenticated VSignal account, the user may **enter their own MT5 mobile MetaQuotes ID** in a dedicated opt-in alert setting, verify the device and revoke it later. **First feasible MVP:** user manually configures that ID in **their own MT5 desktop terminal** and checks its native Test button; no VSignal-hosted ID field is implemented now. VSignal must not request broker passwords or trading-account credentials. A hosted ID collection form is allowed **only after** an independently reviewed authenticated, consented, per-user delivery architecture exists—storing an ID alone cannot push to arbitrary devices.
2. User follows MT5's own `Test` flow and checks `Messages` on their iOS/Android app. For future VSignal verification, produce a **single-use, non-sensitive challenge** from a bound terminal session; user manually confirms the matching challenge received. Do not equate this with long-term guaranteed delivery.
3. VSignal creates an **accepted and explicitly eligible** alert event using the audited source contract (see MT5-2C0, Draft PR #36); only then may a separate, read-only local delivery bridge consume it. No rejected/no-trade technical candidate becomes a BUY/SELL alert.
4. A future terminal-side MQL5 relay with no trade permissions may call `SendNotification` after user opt-in and readiness checks. Its design must specify authenticated/isolated event transport, source validation, queue bounds, idempotency and throttling. **Do not interfere with SAS StarEA or place/modify orders.** Notifications are informational, not instructions to trade.
5. Track `QUEUED`, `REJECTED`, `SENT_FROM_TERMINAL`, `SEND_FAILED`, `USER_CONFIRMED` distinctly; never claim `DELIVERED` or `READ` solely because the send function returns true. One user may have multiple installations/IDs; no identifier-sharing or fan-out without explicit consent. Reinstalling mobile may replace the ID.

## Failure and security gates

- At minimum: terminal offline, wrong/empty MetaQuotes ID, push setting disabled, mobile notifications disabled, bad/missing permission, rate limit, expired signal, duplicate event, stale/missing/ambiguous market evidence, disconnected bridge, and user opt-out must fail closed and be observable without leaking IDs.
- Do not log MetaQuotes IDs, broker account credentials, account history, balances or full signal payload by default. Redact logs, use authenticated principal-to-device ownership binding and opt-out/revocation; test cross-user delivery isolation before any cloud-scale feature. A single terminal's 4-ID cap makes one shared desktop terminal **unsuitable** as a general many-user delivery service.
- Until read-only monitoring, validated broker time/feed, alert eligibility/deduplication, access control, provider rights, supported delivery architecture, manual opt-in and delivery tests are independently accepted, this remains **future scope**, not part of PERF-AB0/A10 reporting.

## Separate future review steps

**MT5-PUSH-D0:** decide per-user terminal bridge versus an actually supported third-party/MetaQuotes relay, and inspect authorization, id ownership, delivery observability, quotas, privacy, consent and cost. **MT5-PUSH-D1:** implement synthetic/offline delivery-state tests without sending pushes. **MT5-PUSH-D2:** separately authorized one-device manual send/receive test, then bounded multi-user tests. Each step needs explicit owner approval; no automatic trading.
