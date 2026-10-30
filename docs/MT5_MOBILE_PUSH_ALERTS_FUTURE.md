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

## MT5-PHASE-0 — source-of-truth / Manual–Auto alignment proposal (owner decision pending)

**Status: PROPOSED / NOT APPROVED.** Created to reconcile the actual cross-asset contracts with PR #36's broker-qualified monitoring design and this PR's user-facing Manual/Auto/mobile-delivery requirement. The next implementation phase is **blocked until the owner accepts these choices**, the affected design is independently reviewed, and required CI runs.

### 0A. Separate product capability from optional broker validation

**Recommendation: two distinct monitoring products with no implicit shared eligibility.**

1. **Canonical VSignal Monitoring** (proposed primary user experience): existing `CrossAssetAnalysis` (`cross-asset-analysis-v0.1`) on verified, **completed** Twelve Data `XAU/USD` M15/H1 candles is the *only* directional decision source. Final `BUY`/`SELL` and immutable top-level entry/SL/TP can become **decision-support notifications** only under a **new independently approved canonical-only alert-eligibility contract**. `NO_TRADE`, incomplete/out-of-date data, missing fresh generated decision event, and risk-rejected directions remain silent. Do not treat a request-time result as a new alert just because a page was refreshed; design a trusted new-closed-candle event boundary first. This mode must **not** claim Monex prices, broker-confirmed fills, independent execution, or guaranteed delivery. It requires appropriate provider data-use/licensing review.
2. **Optional Monex-Qualified Observation** (separate opt-in, currently blocked): read-only `Monex-Demo / XAUUSD.m` tick/bar health and independent same-interval comparison can be displayed only after the MT5-2B2 and UTC/DST/freshness/continuity gates pass. PR #36 presently defines a **dual-feed-gated** Gold smart-alert path. Preserve its fail-closed behavior in this broker-qualified scope. It is **not** an implicit dependency for the new canonical-only user monitoring, but the canonical-only path cannot borrow #36's approval: it needs its own policy design, independent audit and acceptance.
3. **MT5 Mobile Notifications** are an optional **delivery channel**, not a market-data source or signal engine. MetaQuotes ID is supplied by the user. Future terminal MQL5 delivery/relay must be authenticated, consented and device-bound; only terminal-confirmed sending and explicit user receipt confirmation may be claimed. A shared 4-ID terminal is not a general multi-user backend. No broker login/trade privileges.

**Why the split matters:** forcing every VSignal user to connect Monex conflates an optional broker observation with the current VSignal canonical decision. Conversely, deleting PR #36's dual-feed check without an explicit replacement policy would silently weaken its assurance. **Do neither.** In the next design-only update, either add a separately scoped canonical-alert specification or explicitly revise PR #36 **after owner approval and re-review**. No implementation may assume the canonical-alert path is already accepted.

### 0B. Manual and scheduled Auto UX contract

- **Manual / Check Now:** existing one-shot, user-triggered CrossAssetAnalysis request; presents the latest verified completed observation, final direction (including NO_TRADE) and freshness/unavailable status. Does **not** generate a push, enroll in a repeating session, or promise tick-by-tick live trading prices.
- **Manual / Start Monitoring–Stop:** later bounded, explicit user-started **read-only session** checking only for newly completed supported candles, using the *same* canonical decision authority. Every start/stop is visible. Crash, lost connection, stale/gapped data, permission loss, and browser/terminal shutdown stop or mark unavailable; no unapproved reconnect, persistent background worker or surprise delivery.
- **Auto / Scheduled Monitoring:** future **per-user authenticated and explicitly opted-in cloud schedule**, not a browser timer or a Wine-on-Mac daemon, if the requirement is to run while the user's device is closed. User chooses weekdays, start/end local times, named IANA timezone, M15/H1, and Pause/Resume/Stop. Handle overnight windows and daylight-saving transitions. No retrospective catch-up after a window closes, no duplicate dispatch on restart/overlap, respect market sessions. Proposed UI shows the next expected session. Default mode = Manual Check Now, monitoring OFF, notifications OFF.
- **Notifications are independent of mode:** monitoring may run without sending a push. Future destination toggles (in-app or verified MT5 Mobile) are separately opt-in. Throttle, dedupe, expire stale queued events, and label everything as decision-support information. AUTO means **automatic observation/scheduled notification only; NEVER auto BUY/SELL or order placement**.
- **No hidden cross-tenant state:** authenticated principal owns preferences, schedule, device-binding and delivery events. Use bounded budgets, explicit revocation and privacy review before persisting a device ID. Never embed screenshot identifiers, account values, secrets or balances in docs/fixtures/logs.

### 0C. Approved-existing vs proposed-new boundaries

| Capability | Current repo evidence | Phase-0 classification |
| --- | --- | --- |
| One-shot CrossAssetAnalysis for XAUUSD | Existing canonical analysis path in merged main | **Existing; audit UX only**, do not rewrite |
| Monex manual snapshot | Merged MT5-2A one-shot script | Existing **unverified-time observation**, not continuous/live |
| Monex comparator | Draft PR #35 | Not merged; no real UTC/time approval |
| Monex local monitoring design | Draft PR #36 | Design only; dual-feed alert guard still applies |
| Synthetic monitoring lifecycle | Draft PR #37 | No actual MT5 connection, scheduler or notification |
| Manual Start/Stop production monitor | No accepted implementation | **Future** after design/CI/health tests |
| Canonical-only new decision alert stream | No accepted event stream/policy | **Proposed new branch of scope; blocked until approved** |
| Per-user Auto schedule/cloud worker | Not implemented; A13G gates apply | **Future** after identity, abuse-budget, idempotent durable jobs |
| Per-user MT5 Mobile push | Draft PR #42 design only | **Future**; prove terminal-side delivery/consent first |

### Phase-0 exit checklist (do not skip)

- Owner signs off: (a) canonical-only VSignal alert path independent of Monex, (b) Monex data as *optional* separate observation, (c) user Manual Check Now/Start-Stop and scheduled Auto behavior, (d) default-off per-channel notifications, (e) server-backed scheduled monitoring if device-off support is wanted, and (f) no auto trading.
- Independent reviewer verifies exact real `CrossAssetAnalysis` fields, decision-creation event source, source freshness/time and full NO_TRADE guard; checks product-access/provider licensing/identity dependencies; confirms existing PR #36 contract is **not** bypassed.
- Make the **minimal approved** design amendment/addendum (no algorithm/production changes) and run required CI on exact latest SHA. PRs #35–#37 remain Draft until their own validation/approval.
- Only then proceed to dependency CI/merge gate (Phase 1). **No live monitoring, notifications, web UI, scheduler, MT5 terminal changes or broker/network calls** are permitted by Phase 0.

## Sequenced delivery roadmap — no phase skipping

**Definition first:** "live monitoring" means repeated checks of **new completed, verified candles** and final VSignal decisions; it does not mean guaranteed fresh ticks, account execution or auto-trading. The two data systems are separate:

- **Canonical VSignal signal path:** `Twelve Data XAU/USD` closed candles → existing `CrossAssetAnalysis` final risk-approved decision. This is the only presently accepted decision authority. On-demand `Check Now` is conceptually available through existing analysis, not a continuously running monitor.
- **Optional local broker observation:** `Monex-Demo XAUUSD.m` MT5 reader/comparator is read-only evidence/health, **not** an alternate source of signal direction, price, execution or model performance. Existing Draft PR #36 currently requires verified Monex feed/time for the proposed Gold smart-alert path. If product alerts are to rely **only on canonical VSignal data**, that is a **new explicit contract/policy decision** requiring independent revision/review of #36; do not bypass its present fail-closed gate.
- **MT5 mobile:** a **delivery destination**, not the feed that generates VSignal decisions. Official `SendNotification` operates in an MT5 terminal with locally configured MetaQuotes IDs, not as an established direct public web push API.

**Sequence and acceptance gates:**

| Order | Phase / output | Must pass before moving on |
| --- | --- | --- |
| **0** | **Clear source and UX contract, design only.** Reconcile PR #36's local Monex/time requirement with the proposed VSignal-web Manual/Auto canonical-signal product, select whether broker verification is mandatory for notifications, and define two user modes: Manual Check Now/Start–Stop versus Auto scheduled observation. Keep no-trade silent and delivery opt-in independently toggled. | Owner approves source-of-truth, session surface (per-user browser/local vs cloud), supported timeframes, alert identity, privacy boundary and whether this replaces/amends the unmerged #36 design. No code before this decision. |
| **1** | **Dependency-scoped review/CI gates.** Independently review the approved Phase-0 canonical-only specification and PR #42; separately validate PR #35 (Monex comparator), #36 (broker-qualified design) and #37 (Monex synthetic simulator) on exact HEAD SHA. Do **not** make optional Monex acceptance a prerequisite for canonical-only Check Now/Manual work; do **not** borrow approval from broker-qualified PR #36 for canonical alerts. Each PR stays Draft until its own CI/owner acceptance. | Every implementation uses only accepted direct dependencies; executed unit/static/E2E CI green, independent review PASS and explicit owner authorization before merge. Zero-step failure is not a test verdict. |
| **2** | **Manual MVP.** Verify existing Check Now responses/candle timestamps; implement a bounded read-only Start/Stop observation session behind an internal flag, with health/Stop/restart behavior. Where Monex local observation is involved, independently verify its UTC/DST/session/freshness and avoid touching SAS StarEA. No notifications or unattended scheduler. | Synthetic lifecycle tests and exact-identity/time/freshness/no-trade/gap/failure tests PASS; one explicitly authorized bounded manual smoke; no broker order/position access. |
| **3** | **New-decision alert event core, offline then manual.** From an accepted final `CrossAssetAnalysis` on a **new verified closed candle**, create an immutable, non-execution alert candidate; reject `NO_TRADE`, stale, expired and duplicates. Add per-session budget, cooldown, provenance and a disabled-by-default in-app/manual preview. | Deterministic unit/integration tests incl. identical-bar dedup, restart, gap, stale, risk rejection, multiple user separation and no data leakage; owner approves alert wording and TTL. |
| **4** | **MT5 mobile channel feasibility before promising service.** Freeze per-user terminal relay vs independent approved delivery provider; confirm exact terms, rate limits, receiver binding and redaction. Test synthetic delivery states first; then an explicitly approved single-device manual `SendNotification` smoke with a user-entered MetaQuotes ID, visible handset confirmation and opt-out. | One user/device delivery evidence + error/expiry limits + consent/revocation/security review. A terminal's send success is not proof of mobile receipt; max 4 IDs/terminal is not scalable fan-out. Cloud multi-user MT5 delivery remains blocked if no supported relay. |
| **5** | **Auto Scheduled Monitoring**, using the same accepted source and event pipeline, not a second signal engine. Per-user authenticated/authorized server-side schedule with user-selected days, `start/end`, IANA timezone, crossing-midnight support, timeframe M15/H1, Pause/Resume/Stop, market-session checks, strict limits and default-off notifications. If it must run when the browser/Mac is closed, use an approved durable cloud worker/lease, not Wine on a sleeping laptop. | Test schedule crossing midnight/DST, missing candles, duplicate worker/restart, out-of-window events, delivery unavailability, opt-out and provider quota/cost ceilings. No catch-up for old signals. Auto **never** places trades. |
| **6** | **Limited multi-user rollout**, after auth, deployment isolation, provider/licensing review, monitoring and explicit risk-owner release approvals. | Staged security/CI/E2E, notification consent and channel isolation, customer-visible failure states, kill switch and rollback validated; public release separately authorized. |

**Do not conflate tracks:** PRs #38–#41 concern performance/Win Rate and can remain parked. No Win Rate calculation, trade execution, MetaQuotes ID collection, live notification or unattended background job is authorized by this planning note. Future code changes require separate owner-selected implementation prompts/PRs, each reviewed before the next phase.

## Separate future review steps

**MT5-PUSH-D0:** decide per-user terminal bridge versus an actually supported third-party/MetaQuotes relay, and inspect authorization, id ownership, delivery observability, quotas, privacy, consent and cost. **MT5-PUSH-D1:** implement synthetic/offline delivery-state tests without sending pushes. **MT5-PUSH-D2:** separately authorized one-device manual send/receive test, then bounded multi-user tests. Each step needs explicit owner approval; no automatic trading.
