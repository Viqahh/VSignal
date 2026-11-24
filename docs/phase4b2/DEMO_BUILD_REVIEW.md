# Phase 4B-2 — Demo-capable build review (offline)

Source review only. Nothing here was compiled, installed, authorized or run against a broker.
**The reviewer also wrote this code. It is not an independent review; the owner still needs one.**

Build = approved commit + `demo-capable.patch` (two constants, nothing else) + EA compiled from
`mt5/VSigDemoBridge.mq5` (sha256 `aa8b4227…577df2`) with `VSIGNAL_DEMO_ORDER_SEND` defined and
`ReadOnlyOnly=false` set on the isolated chart only. `VSIGNAL_DEMO_MOBILE_SEND` stays undefined.

| Control | Evidence |
|---|---|
| Account binding | EA `Identity()` (login, DEMO mode, server, symbol, not tester) + command binding/login; host `session_permits`; engine `session_grant_state` |
| Session | three id/window/pause checks; EA re-checks immediately before the durable claim |
| Revocation | shared lock, EA file removed on End/cutoff; claimed calls are not recallable |
| Cash envelope | engine only (`envelope_refusal`); the EA re-checks per-order cash risk, lot, spread, SL/TP, deviation, not daily totals |
| Default OFF | constants False, EA macro absent, `ReadOnlyOnly=true`, launcher engages kill |

With the patch applied, platform Demo tests: 55 pass; the 3 failures are tests that assume the
capability is off (source assertion, a pre-capability `PermissionError`, and a fake backend with no
command endpoint). `tests/mt5`: 383 pass.

## Findings

1. Fixed: expired unreceipted commands consumed the `pending()` bound.
2. Fixed: the post-End check raised 500 when `demo_commands` is absent or pre-session (the real database has no such table yet).
3. Fixed: `refresh_runtime.py` required bridge `off` while a capable cold start requires `readonly`, and `check` always failed for a capable build.
4. Open, high: older send-capable binaries (`VSigDemoBridge_Send_342e58c.ex5`, `VSigDemoBridge_Send_5725e66.ex5`) sit in the isolated terminal's Experts folder. They predate `SessionAllows`; attaching one would remove the EA session check. Not touched.
5. Open, medium: `uat_only=1` commands skip the session check in host and EA and rely on the engine's one-order approval. A native session refuses to start beside such an approval.
6. Open, medium: after Stop VSignal and a restart the agent is off by config, so post-End reconciliation pauses until the bridge runs. Do not stop VSignal while an outcome is unresolved.
7. Open, low: a session command that never receives a receipt keeps the read-only reconciliation path open.
8. Not verified: EA compile, live EA/host timing, real broker fills.
