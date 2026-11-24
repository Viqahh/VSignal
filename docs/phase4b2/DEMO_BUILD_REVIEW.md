# Phase 4B-2 — Demo-capable build review (offline)

Source review only. Nothing here was compiled, installed, authorized or run against a broker.
**The reviewer also wrote this code. It is not an independent review; the owner still needs one.**

Build = approved commit + `demo-capable.patch` (two constants, nothing else; sha256
`ed299bea9990e5ab301541d3b39ba0c9ab71d7f8b14cf15d2d40fb81ccf80e09`) + EA compiled from
`mt5/VSigDemoBridge.mq5` (sha256 `8ba07083249f196e8d0a6fbccf872be1fe1c272e0f3d87a33e07690d64a04188`) with `VSIGNAL_DEMO_ORDER_SEND` defined and
`ReadOnlyOnly=false` set on the isolated chart only. `VSIGNAL_DEMO_MOBILE_SEND` and
`VSIGNAL_DEMO_UAT_SEND` stay undefined.

| Control | Evidence |
|---|---|
| Account binding | EA `Identity()` (login, DEMO mode, server, symbol, not tester) + command binding/login; host `session_permits`; engine `session_grant_state` |
| Session | three id/window/pause checks; EA re-checks immediately before the durable claim |
| Revocation | shared lock, EA file removed on End/cutoff; claimed calls are not recallable |
| Cash envelope | engine only (`envelope_refusal`); the EA re-checks per-order cash risk, lot, spread, SL/TP, deviation, not daily totals |
| Default OFF | constants False, EA macro absent, `ReadOnlyOnly=true`, launcher engages kill |

With the patch applied, platform Demo tests: 57 pass; the 3 failures are tests that assume the
capability is off (source assertion, a pre-capability `PermissionError`, and a fake backend with no
command endpoint). `tests/mt5`: 384 pass (default build).

## Findings

1. Fixed: expired unreceipted commands consumed the `pending()` bound.
2. Fixed: the post-End check raised 500 when `demo_commands` is absent or pre-session (the real database has no such table yet).
3. Fixed: `refresh_runtime.py` required bridge `off` while a capable cold start requires `readonly`, and `check` always failed for a capable build.
4. Open, high until removed: `VSigDemoBridge_Send_342e58c` and `_Send_5725e66` (.ex5 and .mq5) predate `SessionAllows`. Verified inactive: not loaded since the terminal started, in no chart, not open. Copied with `SHA256SUMS` to `archived-send-eas-20261124` in the isolated instance, outside the terminal; the originals are still in Experts until the owner removes them.
5. Fixed: `uat_only=1` no longer rides on the ordinary capability. It needs `DEMO_UAT_SEND_REVIEW_ID` (engine), `HOST_DEMO_UAT_REVIEW_ID` (host), each naming that exact review, and the EA macro `VSIGNAL_DEMO_UAT_SEND`. All are off, and the launcher refuses a runtime that sets either id. The transport smoke now needs that macro too.
6. Fixed: after Stop and restart the launcher brings the read-only reporting agent back while a session outcome is unresolved (`demo_session.py unresolved`). It restores no grant and the command feed stays 403. If that check cannot run, the agent stays off.
7. Open, low: a session command that never receives a receipt keeps the read-only reconciliation path open and the agent wanted on restart.
8. Not verified: EA compile, live EA/host timing, real broker fills.
