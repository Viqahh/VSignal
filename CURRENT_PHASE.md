# Current Phase

**P7 — Windows configuration readiness = `IMPLEMENTED / LOCALLY VERIFIED, NATIVE WINDOWS UNVERIFIED, AWAITING OWNER REVIEW` (owner authorization by name, 1 Dec 2026).** Prompt: `prompts/P7_WINDOWS_CONFIGURATION_READINESS_PROMPT.md`; runbook: `docs/P5_WINDOWS_INSTALL.md#provider-secrets-and-the-history-database`. The VPS engine gets the provider, AI, signing-key and company History database settings. Secrets are held in DPAPI and exported to the engine process only; `MigrateHistory` takes the company database to `0007`. `VENDOR`, the MT5 certification gates and every send gate are unchanged. Not merged; not executed on Windows.

**P6 — Victory AI final production readiness and IT handover MVP = `RELEASED` (owner authorization by name, 30 Nov 2026; owner-approved merge of PR #116 as `7c803f3`, deployed to Vercel production 30 Nov 2026).** Prompt: `prompts/P6_PRODUCTION_READINESS_PROMPT.md`; handover entrypoint and P6 acceptance matrix: `docs/IT_HANDOVER.md`. It does not claim P5 external acceptance or change any accepted phase status. Merging `main` triggers the Vercel production deployment, so every merge is a deployment action. History hotfix PR #118 (`773a8f9`) released 1 Dec 2026 and production database migrated `0004`→`0007` (`docs/IT_HANDOVER.md` section 12b).

**P5 — Victory AI integrated market data and Windows VPS MVP = `RELEASED — MERGED IN PR #116 (7c803f3, 30 Nov 2026); NATIVE WINDOWS ACCEPTANCE, BROKER CERTIFICATION, LIVE UAT AND 24 H SOAK PENDING (P7)` (29 Nov 2026).** The owner authorized one integrated P5 branch and PR #116 based on released main `81df10c`, with no production deployment, merge, order or notification authorization. The implementation branch is `codex/p5-victory-data-vps`. Its code adds an opt-in, read-only MT5 reference adapter and optional server-to-server authentication; Binance and vendor paths remain selected by default. The owner approved an isolated Demo reference login for local historical UAT. Actual XAUUSD and EURUSD intraday exports were observed. The native Windows host/workspace port, authenticated owner-session and independent cutoff implementation, and executable installation and terminal setup scripts are present. Native Windows execution, broker UTC/DST and exceptional-session proof, and end-to-end source validation remain pending. **30 Nov 2026: implementation FEATURE FROZEN** after the final acceptance run and the reviewed exceptional-closure contract (`docs/P5_ACCEPTANCE_MATRIX.md`). No MT5 pair has validated on genuine broker evidence yet; native Windows and company VPS acceptance are outstanding. This is **not a P5 acceptance checkpoint**. Dupoin H1 remains UNAVAILABLE under the unchanged 60-bar rule, and the P4 24-hour soak remains DEFERRED. See `docs/P5_IMPLEMENTATION_STATUS.md` and `docs/P5_WINDOWS_INSTALL.md`.

**Product Development P4 extension — Self-service Auto Trading Demo, multi-broker, Smart Alerts = `PARALLEL NON-RELEASE / FEATURE FROZEN, EXISTING LIVE MONITORING ACCEPTED, CONDITIONAL OWNER ACCEPTANCE / DUPOIN H1 TEMPORARILY UNAVAILABLE` (owner authorization by name, 25 Nov 2026).** Prompt: `prompts/SELF_SERVICE_TRADING_P4X_PROMPT.md`; final checkpoint: `docs/SELF_SERVICE_TRADING_P4X.md`. Every send flag stays off in the release; a derived build exists only while an owner's native authorization stands. Two owner-approved Demo entries were filled on 25 Nov 2026; the 26 Nov one-hour M15/H1 session verified all five expected captures and deadline expiry. Extended reliability validation belongs to the P4 24-hour soak, DEFERRED until Windows VPS deployment; it has not passed. Dupoin M15 monitoring and owner-native Demo arm/end passed on 27 Nov; H1 correctly remains UNAVAILABLE because broker history has only 17 consecutive bars against the unchanged 60-bar minimum. The owner explicitly authorized PR #111 merge and Vercel production deployment after final English standardization on 27 Nov 2026; P5 remains separately gated. Phase 4B-2 stays the active phase and its acceptance status is unchanged.

**Product Development P4 — Continuous operation, desktop control panel, operational readiness = `PARALLEL NON-RELEASE / MERGED AND INSTALLED, SHORT LIVE VERIFICATION PASSED, 24 H SOAK DEFERRED UNTIL WINDOWS VPS` (owner authorization by name, 25 Nov 2026).** Prompt: `prompts/CONTINUOUS_OPERATION_P4_PROMPT.md`; checkpoint: `docs/CONTINUOUS_OPERATION_P4.md`. Read-only; every send flag stays off; contract changes are additive; Phase 4B-2 stays the active phase with its acceptance status unchanged.

**Product Development P3 — Self-service operation = `PARALLEL NON-RELEASE / COMPLETE, INSTALLED, OWNER JOURNEY AND ONE HANDSET TEST LIVE_VERIFIED` (owner authorization by name, 25 Nov 2026).** Prompt: `prompts/SELF_SERVICE_P3_PROMPT.md`; checkpoint: `docs/SELF_SERVICE_P3.md`. Every send flag stays off, execution approvals stay Monex-only, and Phase 4B-2 stays the active phase with its acceptance status unchanged.

**Product Development P2 — Multi-Broker MT5 = `PARALLEL NON-RELEASE / MERGED, INSTALLED, LIVE_READONLY_VERIFIED` (owner authorization by name, 25 Nov 2026).** Prompt: `prompts/MULTI_BROKER_P2_PROMPT.md`; checkpoint: `docs/MULTI_BROKER_P2.md`. Observation only; every execution approval stays Monex-only and off. Markets4you Demo is observed through its own isolated terminal, logged in by the owner; its site is nationally filtered here and nothing was bypassed. Phase 4B-2 stays the active phase and its acceptance status is unchanged.

**Product Development P1 — Smart Alerts and MT5 Mobile = `PARALLEL NON-RELEASE / MERGED AND INSTALLED, ONE HANDSET TEST LIVE_VERIFIED (review UAT-20261125-1435)` (owner authorization by name, 25 Nov 2026).** Prompt: `prompts/SMART_ALERTS_P1_PROMPT.md`; checkpoint and UAT procedure: `docs/SMART_ALERTS_P1.md`. Every send gate is off in the default build; exactly one owner-authorized test message was sent and confirmed. Contract changes are additive. Phase 4B-2 stays the active phase and its acceptance status is unchanged; strategy research, owner policy, installed runtime and the shadow collector are untouched. Roadmap P1–P6 (P2 multi-broker MT5: Monex plus Markets4you): `docs/ADAPTIVE_MVP_CHECKPOINT.md`.

**Strategy Intelligence V2 MVP = `PARALLEL NON-RELEASE / COMPLETED, MERGE DECISION PENDING` (owner authorization by name, 25 Nov 2026).** Prompt: `prompts/STRATEGY_INTELLIGENCE_V2_PROMPT.md`; report: `docs/STRATEGY_INTELLIGENCE_V2_REPORT.md`. Result: `NO_CANDIDATE_PASSED`; the consolidated discovery that followed is `NO_GO` (`docs/QUANT_DISCOVERY_REPORT.md`), accepted by the owner. Research track: Q1 and Q2 COMPLETED (`NO_CANDIDATE_PASSED`), Q3 COMPLETED (`NO_GO`), Q4 DEFERRED (insufficient qualifying evidence), Q5 RUNNING (frozen H1 forward shadow), Q6 BLOCKED (no validated candidate). V1 (`prompts/STRATEGY_INTELLIGENCE_MVP_PROMPT.md`, PR 99, `6e2c33f`) is closed without merge, `NO_CANDIDATE_PASSED`, its evidence carried here. Adaptive 2022-25 figures corrected for an M1 data defect; verdict unchanged. Offline research plus one read-only data notice in Kinerja: no production decision, policy, collector, candidate or runtime change. Phase 4B-2 below stays the active phase and its acceptance status is unchanged.

**Gold Monitor UI/UX MVP = `PARALLEL NON-RELEASE / MERGED AND INSTALLED` (owner authorization by name, 24 Nov 2026).** Prompt: `prompts/GOLD_MONITOR_UI_UX_MVP_PROMPT.md`; checkpoint: `docs/GOLD_MONITOR_UI_UX_CHECKPOINT.md`. PR 97 merged as `7d50ed0`, owner-local runtime refreshed to it with state verified unchanged; PR 96 closed as superseded. Web presentation only: no engine, contract, strategy, policy or collector change. Execution DISABLED, kill ON, no grants. Phase 4B-2 below stays the active phase and its acceptance status is unchanged. Next roadmap phase: Strategy Intelligence MVP (not started, not authorized here). Full roadmap (20 items): `docs/ADAPTIVE_MVP_CHECKPOINT.md`.

**Adaptive Auto Trading MVP = `PARALLEL NON-RELEASE / PR REVIEW` (owner authorization by name, 24 Nov 2026).** Prompt: `prompts/ADAPTIVE_TRADING_MVP_PROMPT.md`; checkpoint: `docs/ADAPTIVE_MVP_CHECKPOINT.md`. Research result: no strategy passed the frozen gates, so none is promoted; the settings changes are additive and default to the previous behavior. Phase 4B-2 below stays the active phase and its acceptance status is unchanged.

**Phase 4B-2 — Controlled Demo Auto Trading = `OFFLINE READY / NATIVE SESSION INTEGRATION` (owner authorization, 24 Nov 2026; offline only — no live Demo order, send-enabled EA, live session, deployment or merge).** Phase prompts: `prompts/PHASE_4B2_DEMO_AUTO_OFFLINE_PROMPT.md`; evidence: `docs/PHASE_4B2_DEMO_AUTO_OFFLINE.md` (PR #91, merged) and `docs/PHASE_4B2_NATIVE_DEMO_SESSION.md`. Owner-operated, time-bounded (≤ 90 min) Demo execution sessions from VSignal.app: an owner-provisioned `DemoExecutionPolicy`, a launchd cutoff confirmed before any grant, a narrower `DemoSessionGrant` enforced independently by engine, host and EA (same session id, binding, expiry, pause), Pause/End/cutoff revocation that never closes or forgets positions or uncertain intents, and a Gold Monitor session view with engine/host/EA readiness (host and EA `UNKNOWN` until verified live). Static send capabilities stay off in the default build; a separately reviewed Demo-capable build and the policy need explicit owner provisioning before any live UAT. Kill ON, execution DISABLED, no grants.

**Phase 4B-1C — Self-Service Monitoring & Session Reliability = `CLOSED / FUNCTIONAL PASS WITH DOCUMENTED EXCEPTIONS` (owner acceptance, 24 Nov 2026).** Phase prompt: `prompts/PHASE_4B1C_SELF_SERVICE_MONITORING_PROMPT.md`; implemented in PR #88 (`ff234a0`) and PR #89 (`80a3bc84`: 500 ms EA challenge timer, launch logging, missed-bar regression fix). Final targeted read-only UAT, session `20261123T163930Z` on the isolated Monex-Demo ****258 XAUUSD.m terminal, operated by the owner from `~/Applications/VSignal.app`: native self-service Start and End **PASS** (independent cutoff verified 23:39:31.638 WIB before grants written 23:39:32.460; End logged at 00:02:33 WIB and recorded `OWNER_ENDED` at 00:02:45); fresh `BROKER_VERIFIED` M15 candles at the 23:45 and 00:00 WIB closes and H1 at the 00:00 close; Check Now **PASS** (`POST /check-now?timeframe=M15` 200); no missed bars and no new `EVIDENCE_NOT_FRESH` / `CAPTURE_FAILED`; zero orders and zero auto-attempts, kill ON and execution DISABLED throughout; all grants revoked, monitoring OFF, agent stopped and the cutoff job removed at End. Exceptions: activation at 23:39:30 WIB was 30 seconds before the authorized 23:40–23:45 window (owner accepted); automatic deadline expiry was **not live-tested** in this session (covered by offline session tests only). Cosmetic backlog: after a new session starts, the agent status keeps the previous session's last outcome (`EVIDENCE_NOT_FRESH`) as its label until the first successful capture; no capture is taken or failed. Raw evidence stays owner-local outside Git (`~/Library/Application Support/VSignal/readonly-sessions.jsonl`, `phase4b1-checkpoint.md`). Sessions remain capped at 90 minutes.

**Next roadmap priorities (separate phases, none authorized yet):** (1) Phase 4B-2 — controlled Demo Auto Trading; (2) 24-hour / 24-7 read-only monitoring with safe rolling approvals (READ_ONLY_FULL_BOOK is capped at 8 h by its accepted contract); (3) Phase 4C — VPS / online infrastructure.

**VSignal Phase 2 LIVE PASS and Phase 3 Gate 4C LIVE PASS (20 Nov 2026).**
The accepted 19 Nov autonomous Monex-Demo session produced two natural AUTO
M15 SELL fills, both closed at broker TP: tickets 111092384 and 111097691,
immutable receipts `FILLED / DONE 10009`, and reconciled net P/L USD +12.08.
The max-two exposure cap, TP cooldown and 21:55 WIB independent safe pause
worked. The 20 Nov owner-authorized read-only isolated-terminal recovery test
restored a fresh account-bound EA book and engine relay after a terminal-only
restart, then recorded unique `BROKER_VERIFIED` M15 cycles at 10:00/10:15 WIB
and one H1 cycle at 11:00 WIB. NTP drift was 0.128 s. There were zero new
intents, commands, orders or broker deals. At 11:03:30 WIB the test paused:
monitoring OFF, kill ON, execution DISABLED, approvals revoked, agent stopped
and Demo account flat. Phase 3 live acceptance is PASS on the combined evidence;
this does not authorize deployment or future Demo execution. Raw proof remains
outside Git under `../Phase3-Demo-UAT-Evidence-20261118/`, including
`gate4c-readonly-h1-final-20261120.private.json`,
`gate4c-readonly-recovery-20261120.private.jsonl`, and
`gate4c-evening-pause-1103.private.json`.

**A2C — Chart Review Interpretation v0.2 = `AUTHORIZED / IMPLEMENTATION
(PARALLEL NON-RELEASE WORKSTREAM)` (owner authorization, 2026-11-16).**
Phase prompt:
`prompts/OPTION_A_A2C_CHART_REVIEW_INTERPRETATION_PROMPT.md`;
specification basis: `docs/RESEARCH_AND_SYSTEM_SPEC.md` §19 (§19.5-§19.7).
A2C adds a **strictly additive, versioned** `chart-reading-schema-v0.2` /
`chart-review-v0.2` / `chart-review-prompt-v0.3` carrying structured
interpretation — market structure, support/resistance zones,
visible-indicator interpretation and conditional bullish/bearish
scenarios — plus the re-hierarchized Chart Review UI. Every
interpretation claim must carry a substantive written justification or
it is refused as `INVALID_RESPONSE`; that check is **structural only**,
and **no semantic or image-level grounding is claimed or implemented** —
nothing re-reads the screenshot, so a fluent fabrication passes schema
validation and is rendered as the provider's non-authoritative claim.
A pre-A2C History capture token still verifies: the canonical payload is
now built at the schema version the artifact declares, with the v0.2
fields dropped only when empty, so a v0.1 label carrying v0.2 content
still fails closed.
The prompt is at `v0.3` after UAT-1: the first live run returned a
grounded market structure but empty zones and scenarios, because the
instruction told the provider to omit a block that OpenAI strict mode
requires, and the evidence rule lived only in a validator the provider
never sees. The correction is instruction and schema-description text
only — no block became mandatory, the reading schema and review
contract stay at v0.2, and no stored artifact or minted token is
affected. See `reviews/OPTION_A_A2C_REVIEW_FINDINGS.md`.

**This changes no decision authority:** the deterministic engine remains
the sole BUY / SELL / NO_TRADE source, reconciliation and `chart-reconciliation-v0.2`
are untouched, and `MISSING_CONTEXT` / `Not Verified` stays fail-closed
without a UTC timestamp. **Explicitly out of scope:** pixel/coordinate
annotation overlay, any probability/confidence/win-rate value, any trade
recommendation from an image, and any change to strategy, risk, NEWS,
monitoring, provider selection or production defaults.

**A2C does not alter the release lineage.** **A12 remains the active
closeout** (`CLOSEOUT / INDEPENDENT ACCEPTANCE PENDING`) and A2C neither
advances nor claims any part of it; **A13 remains `LOCKED / FUTURE`**;
and the **A2A/A2B acceptances are untouched** — `chart-reading-schema-v0.1`
remains a valid, supported, replayable contract, which is why every v0.2
field is nullable or empty-defaulted. A2C is a **non-release** workstream:
local implementation and local verification only, with no push, merge or
deployment authorized by this entry.

**Historical Gate 4C offline recovery checkpoint (20 Nov 2026): PARTIAL; live execution
remains stopped.** The 19 Nov evening session's two natural AUTO M15 SELLs
closed at TP; immutable broker receipts report `FILLED / DONE 10009`, and
broker history and ledger agree on tickets 111092384 and 111097691 and net
USD +12.08. The ledger's mutable `retcode` was corrected from
`QUEUED_UNCONFIRMED` to `DONE 10009` for both rows after checking receipt,
VSignal comment, broker position ID, TP deal and unchanged gross/fees/net.
Future reconciliation now performs this transition after a confirmed receipt,
including CLOSED rows left by a restart. Raw repair proof is outside Git in
`../Phase3-Demo-UAT-Evidence-20261118/gate4c-retcode-repair.private.json`.

During MT5 disconnection, the EA book aged beyond the backend's 30-second
observation bound and bridge relay attempts returned 422. The host bridge now
checks account binding and both export/tick timestamps on every read, avoids
relaying a stale book, and retries only a newer EA publication. The 21:30 and
21:45 M15 captures failed the unchanged five-second capture age limit: the
agent armed its challenge at boundary +1 s, while the EA published near +5–6 s.
The MT5 agent now defaults to a +3 s challenge grace; the existing CLI remains
explicitly configurable, and missing/delayed publications still fail closed.
The 21:49 collector web-session expiry now invokes the independent local safe
pause instead of retrying 401 indefinitely. This does not renew Demo authority.
Targeted offline broker-state, scheduler, capture freshness, agent and receipt
tests passed. No live revalidation, order, runtime restart or authorization
was performed. A separately authorized Gate 4C session must prove the repaired
recovery with real EA timing before PASS.

**Quote readiness repair (19 Nov 2026, read-only):** A five-minute isolated
Monex-Demo timing probe collected 299 samples and 15 bound state relays with
zero relay errors. Broker tick age was 0.91–5.883 s (median 3.459 s); 53
samples exceeded the unchanged five-second execution guard. Every EA export
contained a tick in the same whole second, so market inactivity was not the
cause. EA file publication followed its whole-second `read_at_utc` by about
0.904 s; agent pickup of the latest file took 0.806 s median, 4.91 s max;
engine persistence after relay began took 5.71 ms median, 14.62 ms max.
The background relay ran every ~20.1 s because the 15 s bridge throttle was
checked on a 10 s host loop. The execution-cycle path already bypasses that
throttle; the failed one-shot startup preflight caught the EA timer just
before its next five-second publication. Startup now waits up to 120 s for a
fresh, account-bound tick and relays that exact book before kill can be
released. Timeout or invalid evidence fails closed. The live five-second
execution guard, observation bound and order safeguards are unchanged. Probe
cleanup restored kill ON, execution DISABLED, and no approvals or command.
Raw timing evidence is outside Git in
`../Phase3-Demo-UAT-Evidence-20261118/gate4c-quote-probe.private.jsonl`.
Gate 4C remains PARTIAL pending a new authorized live session.

**Latest Gate 4C checkpoint (19 Nov 2026, after mandatory 15:45 WIB pause):
PARTIAL; live execution remains stopped.** The independent pause engaged kill,
disabled execution and monitoring, and removed Demo approvals at 15:44:45 WIB.
The bound Monex-Demo account `****258` was flat with no pending order or
VSignal command. No Gate 4C order reached MT5. The agent has been stopped;
engine and web remain available only for offline checks. Do not resume live
execution until the owner confirms arrival home and authorizes a new session.

From 13:36 to the pause, eight M15 candles were `BROKER_VERIFIED NO_TRADE` and
two H1 candles were `BROKER_VERIFIED SELL`. Both H1 AUTO intents were refused
before command publication because the engine's Demo quote was over five
seconds old. There were zero Gate 4C fills, closures or P/L changes. The
apparently reversed stop/target distances in those ledger rows were a display
error: `entry` held a conservative risk anchor two price units away from the
broker quote. Actual planning used stop 4 and target 6 for both sides. The
ledger now stores and shows the planned quote separately; no risk bound changed.
The bridge refreshes the latest EA book before cycle observation; the five
second quote guard remains. Agent degradation logs now carry timestamps and
reason codes. Old logs lack both, so individual `CycleUnavailable` entries
cannot all be assigned to the active window; the approved 15:45 revocation
explains post-pause refusals. The three collector errors coincided with brief
terminal account unavailability and did not create an in-session missed bar.
Existing dashboard MISSED records all precede 13:36; the active agent's D5
counters ended at zero missed bars and zero consecutive unhealthy cycles.
The Next local origin and login error handling are repaired and confirmed in
browser checks. Raw evidence remains outside Git in
`../Phase3-Demo-UAT-Evidence-20261118/`. Gate 4C live acceptance has not passed.

## Earlier checkpoints (retained for lineage)

**Phase 3 Gate 4B LIVE PASS, Gate 4C preparation pending (earlier 19 Nov 2026).** The
isolated Monex-Demo account filled one approved 0.01-lot XAUUSD.m SELL at
3728.80 (order/position 110963412, deal 109422442, FOK/DONE 10009), with
broker-side SL 3733.06 and TP 3723.06. The owner manually closed only that
position at 3729.05 (deal 109422802). Full broker history and the authenticated
ledger now agree: flat account, `CLOSED`, exit `OTHER`, gross −USD 0.25, actual
entry+exit fees USD 0.10, net −USD 0.35. The balance fell by USD 0.35.
No duplicate command or order. Kill ON, execution DISABLED, approvals revoked,
engine and agent stopped, no-send EA attached, Algo Trading OFF. Raw evidence
remains outside Git in `../Phase3-Demo-UAT-Evidence-20261118`.

**Gate 4C calibration required:** the live broker charged USD 0.05 per side
for 0.01 lot, equivalent to USD 5.00 per lot per side. The Gate 4B input of
USD 1.00 per lot understated fees; the actual trade still stayed within the
approved USD 6.02 planned loss cap. Update the owner-approved broker fee and
compile the 342e58c send build before autonomous Demo authorization. Natural
eligible M15/H1 signals only; no Gate 4C execution has started.

**19 Nov Gate 4B preparation:** The exact no-send and send-gated 5725e66 EA
builds compiled with zero errors and warnings; the send build is attached
only to the isolated Demo chart. The authenticated engine and agent ran with
kill ON, execution DISABLED and D5 3/2/1. Two fresh approvals produced no
terminal command or broker order: G was refused for a stale engine snapshot;
H was blocked by the durable per-user claim from an earlier `NOT_PLACED`
attempt. Both intents have complete flat-history/no-command evidence and
are reconciled `NOT_PLACED` or `REFUSED_BY_ADAPTER`; both approvals are
consumed. The private one-use script now publishes a fresh terminal state
before submit. Durable claims now key by unique review ID, preserve legacy
claims, and refuse a fresh claim while a prior command is in flight. Targeted
claim tests pass. A fresh Gate 4B approval is required; Gate 4C remains closed.

**19 Nov price-contract repair, offline only:** Gate 4B remains PARTIAL. The
last command was refused `QUOTE_MOVED` before claim after 3.279 s from engine
queue to EA; fixed 20 points covered only 0.20 price units. The engine,
agent and EA now share an owner-configured two-hop point bound, broker tick
grid/mode/spread checks and worst-case protective-stop cash risk. Moving-quote
and targeted HTTP tests pass. The revised EA has not been compiled or
installed: the local Wine compiler failed to start (`server_mach_port`).
Execution remains disabled, kill ON, and no approval or order was reused.
Compile the exact revision before requesting new Gate 4B order authority.

**Phase 3 Full Auto Trading Demo: LIVE UAT PARTIAL (2026-11-19).**
Gate 4A passed on the isolated Monex-Demo terminal. Gate 4B has no broker
execution proof: six bounded transport intents were reconciled as
`NOT_PLACED` after command expiry, complete flat broker history and absent
durable EA claims. In the first five, the last two commands reached the EA but
were not claimed. The pre-claim cause was proven offline: all five
intents requested IOC while the broker reports FOK-only filling flags (`1`).
The bridge now exports filling and stop rules, plans supported FOK, and records
explicit refusal codes. Both read-only and send-gated EA builds compiled with
zero errors or warnings; no-send contract checks cover fresh and stale ticks.
On 19 November a separately approved bounded SELL produced one FOK command;
the EA recorded `QUOTE_MOVED` before its durable claim. No order, deal or
position appeared. Complete flat history through command expiry supported
`NOT_PLACED`; no retry occurred. Gate 4C remains unauthorized and unstarted. The
kill switch is ON, the send EA and diagnostic sample command are removed, and
the isolated terminal, engine and agent are stopped. The read-only EA and
startup files are restored. A fresh one-order approval is required before
any new Gate 4B submission. Raw evidence stays outside Git in
`../Phase3-Demo-UAT-Evidence-20261118`; see
`docs/HANDOFF_CODEX_PHASE3_DEMO.md` for sanitized details.

**Offline implementation checkpoint (2026-11-18):**
The canonical `codex/phase2-unified` lineage now contains the Gate 4A–4C
implementation in one engine, web UI, scheduler, device-bound MT5 agent and
account-wide execution ledger. The separate broker-first Demo execution
approval does not change a `BROKER_VERIFIED` monitoring verdict into
`VERIFIED`. New accounts start with execution off and the kill switch on.
M15/H1 paper execution, risk guards, reconciliation, restart safety, owned
24-hour closes and authenticated Start/Pause/Stop are verified offline, with
real HTTP and browser journeys. Default Demo sending remains disabled in the
engine, host bridge and EA source; no order was sent. See
`docs/HANDOFF_CODEX_PHASE3_DEMO.md` for the evidence and the consolidated
live Gate 4A–4C authorization requirements. Phase 2 live PASS below remains
accepted; this checkpoint authorizes no push, merge, VPS deployment, or live
Demo order.

**Phase 2 Auto Monitoring: LIVE ACCEPTANCE PASS (2026-11-17, owner accepted).**
Canonical branch `codex/phase2-unified`, accepted implementation SHA
`165ffee17143fc4f5f049e17978e5aad1618c9e2`. The authorized read-only
Monex-Demo UAT used web `:3017`, engine `:8018`, email/password login, the
device-bound MT5 agent, and real M15/H1 candle boundaries. Automatic history
bootstrap imported 191 M15 and 197 H1 bars; 7 M15 and 3 H1 distinct bars
received `BROKER_VERIFIED` monitoring cycles. Check Now, dashboard refresh,
account isolation, policy expiry, Stop, and agent revocation were observed.
Host-clock offset was 0.020 s and the longest recorded observation was 4.97 s
against the approved 120 s bound. One M15 bar was marked `MISSED`; later
automatic cycles recovered and the count stayed within the D5 limit of 2
(other D5 limits: 3 consecutive mismatches, 1 provider call/day; actual
external provider calls: 0). Execution remained disabled, kill switch on;
zero orders, auto-order attempts, and notifications. The isolated terminal
and local runtimes were stopped. Sanitized details are in
`docs/HANDOFF_CODEX_PHASE2.md`; raw evidence is in the restricted local
`../Phase2-UAT-Evidence-20261117` directory, outside Git. This acceptance
authorizes no merge or deployment.

**Latest merged-main handoff (A13A design only):** A12B–A12F are merged
through `df4b03e1baf89d891bc3f89f079c567a982db398`; older A12
phase labels below are historical snapshots. A13A's focused source audit
and phased proposal is in `docs/A13A_PRODUCTION_HARDENING_DESIGN.md` and
is **DESIGN / INDEPENDENT REVIEW PENDING**. No A13 runtime feature,
schema change, protected-analytics activation or public metric
publication is authorized by it. The public Showcase remains UI-only.

**MVP 1 — Verified Gold Manual + Smart Alerts + MT5 Mobile =
`ENGINEERING ACCEPTED / NOT LIVE OPERATIONAL READY` (2026-11-04).** Stages
1A–1D are merged at `1008c56228592c126ece4672c0a622e4f2ea9bbe` with
post-merge CI green on `engine`, `web` and `mt5-static`. Acceptance covers
the **offline owner-local implementation only**: the synthetic end-to-end
run (browser at desktop and mobile widths, plus the backend-only alert,
expiry, deduplication and withdrawal paths) and the production web safety
gates, confirmed by read-only smoke — public routes `200`, `/gold` and
`/api/local-gold/*` `404`, no Gold navigation and no owner token in the
served HTML. `CrossAssetAnalysisService` remains the sole
BUY/SELL/NO_TRADE authority; broker evidence may only corroborate or
block it, and no trading order is ever sent. **Live broker authorization
and MT5 Mobile push are explicitly `NOT VERIFIED`**: broker UTC/DST rule,
host-clock proof, source rights, freshness and comparison bounds,
Bid/Ask/spread policy and handset pairing are all unapproved, the MQL
sender stays compile-disabled (`VSIGNAL_LIVE_SEND` undefined), and no
`VSIGNAL_LOCAL_GOLD_*` variable exists in any deployed environment. The
remaining approvals and the MT5 Mobile push UAT are recorded in
`docs/LOCAL_GOLD_MVP1.md`.

**A10 — Historical Signal Evaluation v2 = `COMPLETE / ACCEPTED` (D167).**
The external A10B6 review accepted the sealed A10B5 production evidence on
a read-only audit — historical-simulated evidence quality and claim
discipline only, never profitability or forward-observed performance. **A11A design is `COMPLETE / ACCEPTED` (D168), A11B — the identity and
persistence core — is `COMPLETE / ACCEPTED` (D172), and A11C — the pure
resolver, lifecycle and forward session policy — is `COMPLETE / ACCEPTED`
(D179); A11D — the runtime capture, acquisition and ingestion wiring — is
`COMPLETE / ACCEPTED` (D187); A11E — the controlled forward smoke — is
`COMPLETE / ACCEPTED` (D197), accepted for **forward-observation
machinery only**, with Run #2 Attempt 1's lost event store as a documented
historical exception and crypto v3 plus live coverage/gap/conflict/
provenance retained as untested; **A11 overall is `COMPLETE / ACCEPTED`
(D197)**, A12 is `CLOSEOUT / INDEPENDENT ACCEPTANCE PENDING` — A12A
design (D199) accepted, **A12B merged** (PR #25, merge commit
`76bb5ecabea51571cef20718ccba6b77957ca887`), **A12C merged** (PR #26,
merge commit `3071504e83d42632fff707071cba8a63c53e317e`, post-merge
Vercel web and engine success), and **A12D — integration, hardening and
closeout — `IMPLEMENTED / INDEPENDENT ACCEPTANCE PENDING` (D205)**,
with both analytics gates still default-off and **no public exposure
authorized** — and A13 remains `LOCKED / FUTURE` and owns the
authentication, access and publication policy A12 depends on**.

**A11A — Forward Signal Lifecycle & Outcome Tracking = `COMPLETE / ACCEPTED` (D168).** External review returned **CORE CONTRACT = PASS** on the revision-4 design and accepted it after one documentation-consistency pass. A **design and contract acceptance only** — at D168 no runtime code, migration, job, API, UI or provider request existed for A11, and the design acceptance authorized none; the identity and persistence core that followed was authorized and accepted separately as A11B (D169/D170/D171/D172). The contract is frozen across twelve findings: the causal cut (`first_admissible_market_key`, whole bars only, no straddling bar and no slicing), two identity preimages (`forward-signal-v0.1` binding real target prices, `forward-opportunity-v0.1` with source-native `BAR_OPEN_UTC` / `SESSION_DATE` / `OBSERVED_DATE` anchors so no date is ever converted to midnight), one canonical decimal format, a six-state lifecycle with no invented `CANCELLED`/`INVALID`, market-time-ordered resolution with certified-gap blocking, `forward-session-policy-v0.1` (A11 never reuses A10's 2022-2024-frozen calendars), `forward-outcome-policy-v0.1` resolving on the signal's own timeframe only with same-bar conflicts reported `AMBIGUOUS`, and three durable stores so A12 can reconstruct a forward coverage denominator from facts rather than inference. At that point **A11B was `NOT STARTED / NEXT`**; it is now `COMPLETE / ACCEPTED` (D172), and **A11C is `COMPLETE / ACCEPTED`** (D179, implemented in D173 and hardened through D174/D175/D176/D177/D178); and **A11D is `COMPLETE / ACCEPTED`** (D187; D181 implementation, hardened in D182/D183/D184, corrected in D186). **A11E = `COMPLETE / ACCEPTED`** (D197, for forward-observation machinery only). **A11 = `COMPLETE / ACCEPTED`** (D197); **A12 = `DESIGN / UNLOCKED`** and **A13 remains `LOCKED / FUTURE`**. A11 records raw forward facts and computes no rate, preserving the A10B6 claim boundary and `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1. See `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md`.

**A11E — Controlled Forward Smoke = `COMPLETE / ACCEPTED` (D197; owner acceptance and merge of PR #23 at `8603b8b0488578a25cfd0ee92b60f3f05fad6f04` on 2026-10-27, post-merge CI 40534850136 success).** The acceptance covers **forward-observation machinery only** — one live Twelve Data `EURUSD M5` observation, 11 closed bars ingested and 3 evaluated, `RESOLVED / PRIMARY: SL_HIT`, a 27-event export with a reproducible digest, and a Run #2 budget of 6/12. **Documented historical exception:** Run #2 Attempt 1 lost its authoritative event store to the destructive test fixture, so that evidence is **not reproducible and is not claimed**; the defect was corrected in D195/D196 with regressions. **Explicitly untested and retained as such:** crypto v3 live observation (`api.binance.com` unreachable, no endpoint substituted) and live `ACQUISITION_COVERAGE`, `GAP_RECORDED`, `EVIDENCE_CONFLICT` and mixed provenance. **No predictive accuracy, win rate, profitability or production readiness is claimed.** Run #1 was `BLOCKED — EVIDENCE INCOMPLETE` (D188, hardened in D189-D193) and **Run #2 (D194) produced a real resolved forward outcome**.** A bounded operator, `services/engine/scripts/a11e_controlled_forward_smoke.py`, with `plan`/`preflight`/`replay` offline and `observe`/`advance` live behind an explicit `--live` and a positive `--budget`. It reuses the accepted A11D capture, acquisition, ingestion and replay and **adds no provider**: the accepted `BinanceSpotProvider` and `TwelveDataCrossAssetProvider` are given an injected counted client. The outbound ceiling of **12 requests for the whole run** is charged **inside the httpx transport** before each request is sent, so a 429, a timeout and each internal pagination page all cost budget, and spend persists to a ledger because every subcommand is its own process. The smoke database is read only from `VSIGNAL_SMOKE_DATABASE_URL` and refused unless its **host** is disposable and local, so the ambient production `DATABASE_URL` is never read; the ledger records method, host, path and outcome only, never a query string, header or exception message. **What the live run established:** one genuine cross-asset `TRACKED_SIGNAL` sealed from a real decision (`EURUSD M5`, signal `581375ef…ffcf8a63`), a correct and observable causal cut (analysis bar closes 17:40, sealed 17:44:31, first admissible key 17:45:00), the `WAITING / NOT_DUE` rule confirmed **live** — a pre-close `advance` made zero provider requests and wrote nothing — an idempotent retry, a gapless replay reconstructing every state offline with published digests, and **12 of 12 requests with the ceiling never exceeded**. **What it did not establish:** crypto v3 was never observed, because `api.binance.com` is unreachable from the authorized environment (TLS blocked at the network level while DNS resolves and general egress works) and **no endpoint was substituted**, since a Binance regional mirror would have been exactly the capability substitution A11E forbids; and **no real closed bar was ingested, evaluated or resolved** on any surface, because the provider returned no bar for the owed key, which the resolver correctly recorded as `SESSION_UNVERIFIED` with no coverage, no gap and no fabricated outcome. No `ACQUISITION_COVERAGE`, `GAP_RECORDED`, `EVIDENCE_CONFLICT` or mixed provenance was observed live, and the cTrader cells are untested for the same unreachability reason. One defect was found by test and fixed: `BudgetExhausted` was an `Exception`, so the accepted `except Exception` acquisition handler absorbed it into a durable `EVIDENCE_UNAVAILABLE` event; it is now a `BaseException` and leaves no event behind. **No migration, schema change, scheduler, worker, polling loop, UI, analytics, metric or public API, and no accuracy, profitability, PnL or TP-vs-SL figure.** A second authorized run with a fresh budget is required. **Hardened in D189** after external review returned `P1=2 / P2=2`: the budget reservation is now appended, `fsync`ed and committed **before** the transport runs, under an exclusive `flock`, because the original in-memory-then-flush design lost an interrupted attempt and let two concurrent operator processes each claim the same remaining budget — proved with real contending subprocesses, and the proof fails if the lock is removed. A **second database gate** was added, since a local hostname is not evidence: `127.0.0.1` is exactly what a tunnel to managed production looks like, so the instance must also expose no managed-provider settings, carry an operator-stamped marker table that no migration creates, and have empty accepted production stores, each failing closed. The evidence digest now binds **every** persisted event fact — the original covered only the stream's shape, so a changed price, provider, coverage window or target state hashed identically; as a result the two digests published in the D188 report are superseded and are **not** recomputed, because the disposable instance was destroyed and re-deriving them would need an unauthorized live request. And the claim that the ambient `DATABASE_URL` is "never read" was **inaccurate** — `app.config.settings` loads it at import like any engine command; what holds is that nothing ever connects to it, and `preflight` no longer touches it at all. **No further live request was made and the exhausted 12/12 budget was neither reset nor replenished.** **D190 closed the last blocker:** D189's instance checks — no managed-provider settings, an operator-stamped marker, empty production stores — are all satisfied by an **empty, non-Neon production database behind a port forward**, which `init-marker` would then have stamped. Every predicate described the database's *state*; none identified it. The disposable instance is now provisioned with a one-time token as a **server start parameter** (`-c a11e.instance_token=…`) and must present it back, matched in constant time against `VSIGNAL_SMOKE_INSTANCE_TOKEN`: a custom server parameter cannot be set by connecting, by writing a row or by running a migration, so only whoever launched the process can supply it. All five database-touching subcommands reach the gate before any read, write or client, and the marker is never created on an unverified instance — proved with a stub that fails on any DDL. The token is never printed, only a 12-character fingerprint. Verified against three real containers: token-provisioned (accepted), empty-and-fully-migrated but token-less (refused, with no marker created), and mismatched token (refused). The 2026-10-26 live run **predates** this gate and its container carried no token, which is recorded rather than implied. **D191 corrected D190's identity gate, which external review refuted.** D190 claimed a custom PostgreSQL configuration parameter could only be set at server launch; it cannot — PostgreSQL accepts two-part custom placeholders and a client can supply them via `SET`, `set_config()` or `PGOPTIONS`. Reproduced against a real token-less PostgreSQL 16 container, where the D190 gate accepted a server never launched with the parameter. The identity proof is now **out-of-band Docker Engine provenance**, consulted before the first database connection: the named container must exist, be running, carry `com.vsignal.a11e.disposable=true`, run an approved `postgres:` image — so a `socat`, `pgbouncer` or SSH container publishing 5432 is refused — and publish the exact localhost port the smoke URL targets. Unverifiable provenance is a refusal, never a pass, and no client-controlled SQL, GUC or connection parameter influences the decision. The GUC token survives only as a supplementary correlation field. Verified against real containers across seven scenarios, with no provider request. **D192 closed one more hole in that gate.** D191's container check matched only the **port**, while the endpoint check still accepted `*.test` and `*.localhost` — so a URL naming `other.test:55010` passed both while the approved container published `127.0.0.1:55010`, and the connection went wherever the resolver sent it. A matching port is not a matching destination. The URL must now name the **literal address `127.0.0.1`** with an explicit port (a name is refused even when it looks local, and `[::1]` too, leaving no address-family ambiguity); Docker's published `HostIp:HostPort` must match that endpoint exactly, so a wildcard `-p 55010:5432` bind is refused as reachable from other interfaces; and the Docker daemon must be a **local `unix://` context**, since a remote one would describe a container unrelated to the loopback socket this process connects to. The endpoint check precedes any Docker call and the context check precedes the inspect, both asserted. Verified against real containers across eight scenarios. **D193 fixed the precedence that gate rested on.** `require_local_docker_context()` returned **early** on a `DOCKER_HOST` that looked like a unix socket — but Docker documents `DOCKER_CONTEXT` as overriding `DOCKER_HOST`, so a remote context alongside a local `DOCKER_HOST` passed the locality check while `docker inspect` would have used the remote daemon. Probing the local CLI showed the documented and observed precedence actually **disagree**: each variable alone resolved to itself, yet with both set `DOCKER_HOST` won, not the context. A gate that must guess which wins is not a gate. The effective endpoint is therefore now resolved by Docker itself — `docker context inspect` run with the same environment `docker inspect` will use — and **both variables set is refused outright** as ambiguous, before `docker` is even located. Verified against real Docker with a temporary remote context that was never contacted and was removed afterwards. **Run #2 (2026-10-27, D194) obtained real forward evidence.** Within 6 of 12 authorized requests, all metered at the transport, a `TRACKED_SIGNAL` was sealed from a live `EURUSD M5` cross-asset decision (`0a9b7977…`, BUY, causal cut correct: anchor closes 12:55, sealed 12:55:37, first admissible 13:00), **11 genuine Twelve Data closed bars were ingested**, three were evaluated, and the signal reached **`RESOLVED` with `PRIMARY: SL_HIT`** — verified against the real 13:10 bar, whose low 1.11474 breached the sealed stop 1.1148943 while its high 1.11526 never reached the target 1.1163103, so there is no same-bar ambiguity. Four accepted rules were demonstrated on live data rather than fixtures: **market-time ordering** (13:00 arrived after 13:05–13:25 yet evaluation ran chronologically), **a blocking absence not becoming a gap** (`SESSION_UNVERIFIED` for the absent 13:00 key, no coverage, no `GAP_RECORDED`, cleared when the provider backfilled), the terminal resolution itself, and **late evidence never reopening a terminal state** (8 × `LATE_EVIDENCE_IGNORED`). Replay reconstructs every state offline with a gapless 1..27 sequence and digest `59b310a1…` identical across three replays. **This is one observation of machinery correctness, not a performance result** — no accuracy, profitability, expectancy or TP-vs-SL figure is published. Attempt 1's evidence was **destroyed by implementer error** (the focused suite was pointed at the live smoke database, whose fixtures truncate the forward stores); that is recorded as destroyed rather than claimed, and the operator now structurally refuses an endpoint that is also `VSIGNAL_TEST_DATABASE_URL`. **Still untested:** crypto v3 (`api.binance.com` unreachable, no endpoint substituted), and live `ACQUISITION_COVERAGE`, `GAP_RECORDED`, `EVIDENCE_CONFLICT` and mixed provenance. **D195 made that evidence independently verifiable.** External audit noted that the repository published a 27-event digest nothing in it could recompute — only a prose summary. The Run #2 PostgreSQL store **was recoverable**: its anonymous Docker volume had survived the container's removal, and it was copied before inspection so the original was never mutated. New operator `export` / `verify-export` subcommands write every persisted field of the signal and all 27 events deterministically and recompute the digest **offline, with no database and no provider**: the committed export reproduces `59b310a1…` exactly and re-derives `RESOLVED / PRIMARY: SL_HIT` from the file alone. Nothing was reconstructed from prose and no provenance was invented. Export-then-verify is now required **before any container cleanup**. D195 also moved the protection into the destructive fixture itself — `tests/forward_tracking/conftest.py` now refuses a database carrying a non-empty `a11e_disposable_marker` before migrating or truncating, deleting no row and dropping no marker, proved with a real pytest subprocess in which both the marker and a seeded signal survive. And it corrected an inverted comparison in the D194 prose: the candle **low 1.11474 is below the stop 1.1148943** and the **high 1.11526 is below the target 1.1163103** — the prices, observation and `SL_HIT` outcome are unchanged. **D196 made that fixture guard fail-closed.** D195's version ended in `except Exception: return False`, so any failure to inspect — unreachable server, permission error, malformed URL — was read as "not a smoke database" and therefore *authorized* the migration and `TRUNCATE`, in exactly the circumstances where the guard could not see. It also keyed on row count, so a stamped instance whose rows were cleared looked safe. Absence must now be **positively established**: existence is read from PostgreSQL's catalog via `to_regclass`, which needs **no `SELECT` privilege on the marker table** (verified against a role denied `SELECT` that still sees it); **the table existing at all disqualifies**, empty or not; and every failure or ambiguity aborts before any migration or truncation, deleting nothing. Regressions cover marker-present, marker-**empty**, **insufficient privilege** and inspection failure, each running a real pytest subprocess and asserting the seeded signal and marker **survived**; a marker-free database is still accepted. **Not self-accepted** — see `docs/A11E_CONTROLLED_FORWARD_SMOKE.md` and `reviews/OPTION_A_A11E_CONTROLLED_FORWARD_SMOKE_REVIEW_CHECKLIST.md`.

**A12F — Interactive Performance showcase = `IMPLEMENTED / INDEPENDENT
REVIEW PENDING` (D209).** A12E's preview showed the accepted layout with
every value absent and **inert** controls, on the reasoning that a
live-looking control would imply the absent values had been queried. The
concern was real; the remedy was not. A dead control does not explain
itself either, and it makes the page a screenshot rather than a
demonstration. **The honest answer is to say what operating a control
does** — the page is structurally incapable of fetching evidence in this
mode, so a selection cannot imply a query it cannot make.

The change is small because the page already read `evidence`, `target`
and `dimension` from the query string: removing `disabled` makes the
existing `GET` form work, so the selection travels in the URL, the
server re-renders, and refreshing or sharing the link reproduces the
view — no JavaScript, no client state, no new route. Historical ↔
Forward switches the section without ever showing both; the target is
reflected in the evidence header; **Group Results By** retitles the
breakdown panel and its first column and is **absent for forward**,
which has no disclosable breakdown dimension, showing decision
dispositions there instead. No breakdown row is invented, and every KPI,
count and provenance value stays an em dash. The notice now reads
**"Interactive UI Preview — No analytics data loaded"**.

**Nothing about the isolation changed.** The showcase branch still
returns **before either evidence loader is reached**, three-state mode
resolution and the D208 raw-value conflict refusal are untouched, and
**query parameters change the preview's selection only, never the
authorization mode** — exercised directly with `?mode=authorized`,
`?VSIGNAL_PERFORMANCE_UI_ENABLED=true`, `?showcase=false` and
`?authorized=1`. Verification **extends** A12E's infrastructure: the
same showcase build and the same request-counting spy with its positive
control, which **reads exactly zero after every interaction**. Web lint,
typecheck and build clean; **584 unit** and **101 Playwright** tests
pass; axe still reports zero WCAG 2.1 A/AA violations. No engine,
backend, schema or deployment change; both gates remain default-off.

**A12E — Public Performance UI showcase = `IMPLEMENTED / INDEPENDENT
REVIEW PENDING` (D207, corrected at D208).** A presentation slice so the finished interface
can be demonstrated on the public site **without exposing any
analytics**. `/performance` now has three environment-decided states:
`authorized` (unchanged, real evidence behind the D201 gate), `showcase`
(`VSIGNAL_PERFORMANCE_SHOWCASE=true` — the accepted layout with every
value absent) and `off` (the default for both flags, a framework 404).
**Both flags set is refused rather than resolved**, because guessing
which an operator meant is how a preview ends up serving the real thing.

**Isolation is the absence of a fetch, not a filter over one:** the page
returns before either evidence loader is reached, so no query parameter,
crafted route or client script has a request to influence. The preview
renders the accepted A12C layout — reusing the same components — with
**every value an em dash**, no provenance values, and controls that are
present but `disabled` and say so, because a live-looking control would
imply the absent values were asked for and came back empty. A test
asserts there is **no digit anywhere on the page**.

**25 new regressions.** 20 unit tests cover mode resolution — including
the six-case conflict matrix — the never-called loaders across seven
query permutations, the preview label, the absence of digits and
provenance, and the inert controls. 6 Playwright tests build the
showcase deployment **the way that deployment would be built** and prove
it on its own terms.

**Three corrections at D208**, all to the *evidence* rather than the
feature. The end-to-end test had asserted zero server-side calls by
checking the Next process's stdout, but the stub engine does not log, so
the assertion held whether or not it called out; a dedicated
request-**counting** spy now supplies the engine URL, the tally must be
exactly zero, and a **positive control** proves the counter works before
a zero is trusted. The conflict check read the showcase flag against
`isPerformanceUiEnabled()`, which a `.env` declaration already makes
false — so both flags set *plus* a tripped dotenv guard fell through to
the preview; the raw values are now compared first. And the sidebar
assertion was passing on the shared build's baked-in authorized state,
so the suite now makes a **separate build with showcase on and
authorized off**, into its own `distDir`. Web lint, typecheck and build
clean; **579 unit** and **95 Playwright** tests pass.

**Both analytics gates remain default-off**, no backend, schema,
provider or deployment configuration was touched, and **the public site
shows nothing until an operator sets the showcase flag** — the one
remaining step, and the owner's to take.

**A12D — A12 Integration, Hardening and Closeout = `IMPLEMENTED /
INDEPENDENT ACCEPTANCE PENDING` (D205, corrected at D206).** No feature: A12D proves what
A12B and A12C built, against **real artifacts** instead of fixtures, and
records honestly what it could not prove.

**Historical, against the authentic sealed A10B5 report** (mounted
read-only, never copied into the repository): eleven proofs through the
**mounted router** — both digests recomputed from the bytes on disk and
matched against the response's provenance *and* the accepted constants
(`6c362468…d912a8c`, `bcb7d477…a0ea8973`, 7,372,048 bytes); the fixed
`[2022-01-01, 2025-01-01)` window and the three policy versions read
from the artifact; every rate's value, numerator and denominator and the
whole `target_counts` map equal to the report's across TP1/TP2/TP3/
PRIMARY; the §13.1 pairing walked over seven real dimensions and every
published row; and the failure modes — missing, unset, truncated, wrong
hash, wrong core digest, remote URL, and **one flipped byte at identical
length**, which takes the surface down rather than serving a wrong
claim. **On a machine without the artifact these skip as a named
`NOT_RUN`, which is never reported as a pass.**

**Forward, against real persisted A11 facts** in a disposable
PostgreSQL: ten proofs through the whole path — SQL snapshot, model
validation, resolver replay, disclosure floor, response model, JSON —
covering target-level identity (the same evidence resolves TP1 hit while
TP2 and TP3 stay open), denominator semantics, pending counted but never
rated, a genuine zero distinguishable from a withheld rate, provenance
read from the persisted signals, and a read that mutates nothing. Three
are disclosure proofs: a 29-signal population returns 403 with **no
count, instrument, outcome or signal field in the body**; narrowing
filters stay closed even for a disclosable population; and a breakdown
containing a 3-row slice is **refused whole**, because parent minus
visible siblings would reconstruct the hidden one.

**Backend ↔ frontend contract parity on real evidence:** six real
historical responses — six dimensions across all four populations,
**26 published rows** — validated against the web's Zod contract.
Captured outside the repository and discarded, so **no historical metric
is committed to Git**.

**The boundary from the browser's side:** twelve guessed paths all 404
**with the surface enabled**, `/performance/` a 308 canonicalisation
rather than a second handler, **zero requests to the engine origin and
zero analytics requests at all**, and no engine address, gate variable,
report path or database URL in the served HTML.

**One real §13.1 gap, found and fixed.** A breakdown row may combine
observations from more than one timeframe, which §13.1 forbids reading
as representative of each timeframe, and nothing said so. A static note
now appears on every dimension except `timeframe`. **Corrected at D206
after independent review:** the first wording claimed every such slice
pools *all seven* timeframes and is *dominated by the finest* — false
for the instruments whose accepted cells are a single timeframe (SPX and
DJI are `D1` only), and a restatement of §13.1's *global* candidate
population as a property of every subgroup. It also implied the
timeframe breakdown would filter the selected row, which it never does.
The note now asserts no timeframe count, dominant timeframe, weighting
or share, quotes no research figure and adds no metric. **One deviation
recorded rather than fixed:** *empty* and *insufficient* share one
presentation for forward evidence, because the backend refuses an empty
and a 29-signal population identically — and must, since distinguishing
them would disclose which case applies.

**Checks.** `ruff` clean; engine **4,712 passed, 0 skipped** with the
database and the authentic report both mounted; web lint, typecheck and
build clean; **559 unit** and **89 Playwright** tests; axe over six
states **zero WCAG 2.1 A/AA violations**. Zero provider requests, no
production database or retained smoke evidence touched, and **no gate
enabled anywhere**. Deliverables: `docs/A12D_EVIDENCE_REPORT.md` and
`reviews/OPTION_A_A12_FINAL_REVIEW_CHECKLIST.md`, whose external
acceptance boxes are deliberately unchecked. **A12 is not marked
accepted by its author.**

**A12C — Performance UI = `MERGED` (PR #26, merge commit `3071504`; D200,
remediated in D201, D202, D203 and D204; independent review accepted the
redesign visually and semantically).**
One new page, `/performance`, and one navigation entry, over the existing
shell, primitives, dark/gold palette and type scale. No new design
system, no chart library, no new dependency.

**The exposure boundary is the shape of the implementation, not a note
attached to it.** The page is a **server component** and there is
deliberately **no `apps/web/app/api/performance/**` proxy**: the browser
never addresses the engine's analytics endpoints, because no endpoint
exists for it to address. Selectors travel as query parameters on the
page's own URL and are answered by a server render. A second,
independent web-side gate (`VSIGNAL_PERFORMANCE_UI_ENABLED`, never
`NEXT_PUBLIC_`) is **off unless the value is exactly `"true"`**, and a
disabled surface is a framework `404` from `notFound()` — not a hidden
link and not an empty page — so no path variant reaches a renderer.
**Corrected at D201.** The first version claimed that reading
`process.env` directly kept a `.env` file from enabling the surface;
external review rejected that, and a regression against Next's own
`@next/env` loader proves it false — Next loads `.env*` into
`process.env` before any application code runs, so the D182 engine-side
lesson did not transfer. Activation now requires two independent facts:
the exact value **and** that no `.env*` file in the project root
declares the variable, established by reading them, with any failure to
establish absence refusing as well. **The residual limitation is
recorded rather than solved:** this establishes the activation's
provenance, not the environment's reachability — an operator who
exports the variable in a publicly reachable deployment still enables
the surface, and restricting reachability stays an operator and A13
responsibility. The engine's own
`VSIGNAL_FORWARD_ANALYTICS_EXPOSED` gate is unchanged and neither gate
is derived from the other. **No publicly reachable deployment is
enabled by this work, and none is authorized to be.**

**Evidence discipline.** `HISTORICAL_SIMULATED` and `FORWARD_OBSERVED`
are structurally separate — one selected population at a time, their own
headings, badges, windows, tables and provenance, with no combined
option offered and no total shared. Crypto `TP1/TP2/TP3` and cross-asset
`PRIMARY` are reported separately and never averaged; the stored target
levels (`"1"`, `"2"`, `"3"`, `PRIMARY`) are published as themselves and
`TP1` is only a display label. The historical window is the sealed
report's fixed `2022-01-01 → 2025-01-01`; there is no arbitrary date
filter. Every metric card carries its numerator, denominator and sample
size, and TP-vs-SL is rendered only by the group that also renders
Resolution Rate and its sample size. A suppressed rate shows words and
counts — never `0%`, never a bar, never a colour-only cue — and a
genuine zero shows `0.0%` with its denominator, so *insufficient*,
*zero* and *pending* stay three distinct presentations. No performance
value is computed in the browser; a payload that fails the accepted
contract is discarded rather than partially rendered. **No win rate,
accuracy, profitability, Sharpe, expectancy or predictive claim appears
anywhere, and no illustrative value is rendered at runtime in any
state, including loading.**

**Forward narrowing filters are absent, not broken.** The A12B endpoint
fails those closed with `403` for disclosure safety, so the page offers
no control that would produce one, and a withheld population renders as
a valid outcome of the evidence discipline — with **no counts** — rather
than as an application error.

**Checks.** Web lint, typecheck and build clean; **553 unit tests** (36
files) and **83 Playwright tests** pass, including 28 A12C specs — 20
behaviour and 8 accessibility. **D203** then rebuilt the presentation
to the owner's approved layout reference — a segmented evidence switch,
a compact filter bar, four headline cards including Evidence Status, and
a responsive two-column Breakdown / Outcome Distribution area — while
refusing the parts of that reference the backend cannot support: no
market/timeframe/style/strategy filter bar (those fail closed with 403),
no TP-vs-SL expressed as a multiple (A10 defines it as a percentage),
and no donut or share column (a share is a rate the engine never
published). Two further accessibility findings were fixed, not excluded:
scrollable table regions are now keyboard reachable and named.
**D204** then fixed the last CI failure — the new segmented evidence
switch was `inline-flex` with non-wrapping segments, giving it a ~334px
intrinsic floor that cleared 390px on macOS but not on CI's wider Linux
metrics — and renamed the selectors (Market & Target, Group Results By,
View Details), showing closed-vocabulary keys as words while the exact
backend key remains what travels in every request, option value and
saved selection. The axe-core pass over five page
states plus the mobile drawer reports **zero WCAG 2.1 A/AA violations
with no rule disabled and nothing allowlisted**. **D202** then fixed a
CI-only layout defect: at 1024px, where the sidebar first narrows the
content column, the breakdown table's layout overflow propagated past
its own scroll container and widened the *document* by 155px on Linux
Chromium. `contain: paint` on the two A12C table wrappers stops the
propagation while leaving the internal scroll, the table semantics and
every cell intact; the Notes labels may now wrap; no assertion was
weakened and no content clipped. The latent condition exists for the
accepted Scanner and History tables too and is recorded as a finding
rather than fixed here; it found one
pre-existing contrast defect in the shared app shell
(`text-muted-foreground`, 3.6:1), fixed in that one element, and the
token remains below AA wherever else it carries text — recorded as a
finding for a separate pass rather than broadened into one here.
**No engine, schema, provider, trading, risk or deployment change** —
the engine diff against the A12B merge is empty. **Not merged, A12D/A13
not started, analytics not activated publicly.**

**A11D — Forward Runtime Ingestion = `COMPLETE / ACCEPTED` (D187; D181 implementation, hardened through D182/D183/D184, corrected in D186).** The accepted pure A11 core wired to the current runtime, in `app/forward_tracking/runtime/`: pure capture adapters turning the published `decision-support-analysis-v0.3` and `cross-asset-analysis-v0.1` artifacts into the five frozen dispositions without re-running features, strategy, AUTO routing or risk; one-transaction capture so a `TRACKED_SIGNAL` opportunity can never exist without its sealed signal; and provider-backed evidence acquisition that **adds no provider** -- crypto reuses the accepted Binance Spot stack, cross-asset dispatches only through the accepted capability registry for the exact verified instrument/timeframe cell, and an unverified cell contacts no provider at all. Evidence is always at the signal's own timeframe; there is no lower-timeframe path. `advance_forward_signal()` is a **callable** -- no scheduler, worker or polling loop -- performing the provider call outside any transaction, then appending the successful `ACQUISITION_COVERAGE` **first** so the gap it justifies is lower-sequence (P1-37), and committing the resolver delta atomically under A11B's existing `FOR UPDATE` gapless sequencing. A provider timeout, rate limit, auth failure, malformed payload or outage advances no watermark, emits no coverage, certifies no gap and cannot produce a negative outcome. **The public response bodies and schemas are unchanged** -- a byte-comparison test proves the v3 artifact is identical with tracking on and off, and tracking is gated on an explicit, default-off `VSIGNAL_FORWARD_TRACKING_ENABLED` rather than being inferred from a configured `DATABASE_URL`. **No migration or schema change.** 647 focused forward-tracking tests; full engine suite **4,565 passed, 0 skipped**; every provider transport a fake, so **zero live requests and zero quota consumed**. External review returned **CHANGES REQUIRED** and D182 closed all four P1 findings: the write transaction takes the signal row lock **before** reloading the stream; `ACQUISITION_COVERAGE` is keyed to one server-owned identity per real provider call; the write-enable flag reads the **process environment only**, so a shared local `.env` can never turn an ordinary test run into a production write; and coverage was narrowed to what a provider actually proves. **D182's coverage fix was itself wrong and D183 corrected it:** writing the returned span into `requested_window_start`/`_end` redefined frozen A11A/A11C source-of-truth fields, whose accepted meaning is the first and last canonical bar-open keys **requested**, both inclusive — so it did change P1-35 semantics, contrary to the D182 record. D183 restores that meaning and reaches the conservative outcome the right way: crypto persists the genuinely bounded request verbatim (the one accepted boundary that supports explicit start/end) with the watermark still the newest key proven, while every count-only cross-asset adapter now emits **no `ACQUISITION_COVERAGE` at all** — its bars are still ingested with their provenance, and owed keys it did not answer stay `EVIDENCE_UNAVAILABLE`, so no cross-asset gap can be certified. D183 also fixed a real production-path bug: the frozen `fetch_klines()` contract is `[start_ms, end_ms)` end-**exclusive**, so passing an inclusive final key dropped the last wanted bar and, for a single-key range, issued **zero** provider requests; the inclusive range is now translated by one canonical interval at the call site, with `BinanceSpotProvider` unchanged and the proofs driven against the real provider over a mock HTTP transport. **D184 then closed the last P1:** a `WAITING / NOT_DUE` key now makes **zero** provider calls. `_window()` began at the owed key and advanced only for *later* closed bars, so a poll one millisecond before bar close still issued a bounded request for a still-forming bar -- the forming row was filtered out afterwards, so the durable stream stayed safe, but the request contradicted `WAITING / NOT_DUE` and spent quota before any evidence could exist. `advance_forward_signal()` now returns on A11C's own `WAITING` answer with no provider call, no `acquisition_request_id`, no coverage, no event and no second transaction, and the acquisition boundary refuses a not-due key outright so no path can reach a provider for one. The exact close instant **is** due, matching `classify_absence()`. External review returned **PASS** with `P0=0 / P1=0 / P2=0` against `f4c375759fee47862a092c2ff4aea1fd49ceada7` on CI run 40351708180 (engine 4,565 passed / 0 skipped; web 463 unit + 55 Playwright; Vercel engine and web both success), and acceptance was recorded in **D185**. The acceptance covers the runtime **machinery** only — automatic decision capture at the two A11 v0.1 observed surfaces, signal/opportunity atomicity, the internal route side effects, the process-env-only write-enable boundary, the callable `advance_forward_signal()` ingestion, `WAITING / NOT_DUE` costing zero provider calls, the bounded crypto acquisition with frozen request-window semantics, the conservative count-only cross-asset behaviour, provider-failure containment, one row per acquisition, concurrent-ingestion locking and mixed provenance. It explicitly does **not** cover a live provider smoke, real provider availability, latency, SLOs, quota or entitlement behaviour in any deployment, any scheduler, worker or autonomous polling, automatic lifecycle advancement over time, operational monitoring, circuit breakers, production caching, notification delivery, controlled forward-observation evidence, A11E, analytics, Signal Coverage, TP-vs-SL, Resolution Rate, PnL, expectancy, Sharpe, profitability, any global VSignal accuracy number, live predictive accuracy, UI, a public performance API, or A12/A13. **A11D acceptance says the machinery is correct enough to proceed to controlled A11E validation; it does not say forward performance has been established.** **A11 = `COMPLETE / ACCEPTED`** (D197), **A12 = `DESIGN / UNLOCKED`** and A13 remains `LOCKED / FUTURE`. **Correction (D186).** An independent source re-review after D185 was committed found three unresolved issues, so **that PASS was not technically valid as it stood**: a terminal signal re-polled at the instant it resolved raised `ForwardTrackingError` instead of being a no-op (a defect introduced by D184, whose guard tested the resolver's `waiting_for_market_key` field rather than the not-due condition it expresses — the resolver stops at a terminal state before classifying the next key); a cross-asset capability rejection minted an `acquisition_request_id` and reported `provider_called` true although no transport was touched; and the A11D gate in the design document still demanded degrade-open sealing. All three were closed in **D186**, and D185's record is retained with a superseding note rather than rewritten. **Accepted (D187).** External re-review returned **PASS** with `P0=0 / P1=0 / P2=0` against `aff1bd175d20d2ffcf67027a8178c52447f926f4` on CI run 40361926603 (engine 4,565 passed / 0 skipped; web 463 unit + 55 Playwright; Vercel engine and web both success), confirming all three D186 fixes, and **D187 is the authoritative acceptance record**. The acceptance covers the runtime **machinery** only. It explicitly does **not** cover a controlled live provider smoke, production provider reliability or availability, provider quotas, latency or SLOs, production entitlement behaviour, autonomous polling, any scheduler or worker, automatic lifecycle advancement over time, operational monitoring, circuit breakers, production caching, notification delivery, controlled forward-observation evidence, A11E, metrics, analytics, Signal Coverage, TP-vs-SL, Resolution Rate, PnL, expectancy, Sharpe, profitability, any global VSignal accuracy number, live predictive accuracy, forward performance of any kind, UI, any public performance API, A12 or A13. **No claim is made that production forward tracking is enabled** — the flag is default-off and process-environment-only. **A11D acceptance says the machinery is correct enough to proceed to controlled A11E validation; it does not say forward performance has been established.** **A11E = `COMPLETE / ACCEPTED`** (D197; two authorized live runs, accepted for forward-observation machinery only with the exception and untested scope recorded below); **A11 = `COMPLETE / ACCEPTED`** (D197), **A12 = `DESIGN / UNLOCKED`** and A13 remains `LOCKED / FUTURE`.

**A11C — Forward Resolver + Lifecycle + Session Semantics = `COMPLETE / ACCEPTED` (D179).** The pure resolver: `forward-outcome-policy-v0.1` evaluating barriers in **market-time order on the exact UTC bar clock, never arrival order** (the frozen P1-3 counterexample is a regression -- SL at 10:05 beats TP at 10:10 even when the TP bar arrives first), on the signal's **own timeframe only**, so one bar holding both barriers is `AMBIGUOUS` with no finer timeframe fetched or inferred; the frozen six-state lifecycle graph, routed through `ACTIVE` and with no state ever leaving a terminal one; and `forward-session-policy-v0.1`, which **does not** reuse A10's 2022-2024 frozen calendars as the forward authority and fails closed as `SESSION_UNVERIFIED` rather than guessing a closure. Absence is three distinct states, not one: `WAITING / NOT_DUE` emits nothing and is recomputed from the supplied reference time, `EVIDENCE_UNAVAILABLE` blocks as uncertainty, and `GAP_RECORDED` requires an acquisition watermark proving coverage **beyond** the missing key -- so a provider outage can never become a market gap or a loss. `EXPIRED` requires durable proof that evidence was complete through the horizon; anything else is `INSUFFICIENT_DATA`, including the `PARTIALLY_RESOLVED -> INSUFFICIENT_DATA` case. `rebuild()` reproduces every persisted state, first-touch ordering, certified gap and coverage relationship **from the event stream alone with no provider access**, which is why `forward_signal_state` stays deferred. OQ-2's narrow extraction was taken as a pure move: the generic session primitives now live in the provider-neutral `app/market_sessions.py`, A10 keeps its own wrapper, calendars and `a10-cross-asset-session-policy-v0.2` untouched, and all 955 A10 tests stay green. **No migration or schema change was required.** At D173 that slice landed with 343 focused forward-tracking tests and a 4,255 suite; after the hardening passes it stands at **475 focused forward-tracking tests; full engine suite 4,387 passed, 0 skipped** (D174 closed P1-25..P1-30, D175 P1-31..P1-35, D176 P1-36..P1-38, D177 P1-39..P1-40 and D178 P1-41). External review returned **PASS** with `P0=0 / P1=0 / P2=0` against `4704258ea7ccb2b2f3bac8514d8add62002014b0` on CI run 40089673773, and the acceptance covers the **pure, offline** resolver, lifecycle and session semantics **only** — not provider acquisition, real forward acquisition behaviour, runtime analysis hooks, automatic opportunity capture, signal sealing in live routes, any worker, scheduler or polling, forward provider availability or SLOs, live-provider session/calendar correctness, a controlled forward smoke, API, BFF, UI, analytics, Signal Coverage, TP-vs-SL, Resolution Rate, PnL, expectancy, Sharpe, profitability, any global VSignal accuracy number, or live predictive accuracy. **At D179, A11D was `NOT STARTED / NEXT`** and was authorized only by that acceptance; A11D is now `COMPLETE / ACCEPTED` (D187; D181/D182/D183/D184/D186) and A11E is now `COMPLETE / ACCEPTED` (D197); **A11 = `COMPLETE / ACCEPTED`** (D197), **A12 = `DESIGN / UNLOCKED`** and A13 remains `LOCKED / FUTURE`.

**A11B — Forward Identity + Persistence Core = `COMPLETE / ACCEPTED` (D172).** The pure, offline core of the accepted A11A contract, in a new sibling package `app/forward_tracking/`: the A11-owned `FORWARD_OBSERVED` evidence class (`historical_evaluation.EvidenceClass` keeps its single member, so A10 still cannot emit a forward class), both frozen identity digests (`forward-signal-v0.1` binding the real target **prices** and not merely the labels, `forward-opportunity-v0.1` with source-native `BAR_OPEN_UTC` / `SESSION_DATE` / `OBSERVED_DATE` anchors so **no date is converted to midnight**), one canonical decimal format where `1`/`1.0`/`1.00` collapse to a single identity and non-finite values are rejected, the per-surface version adapter emitting literal `NONE` for the `strategy_version`/`router_version` fields cross-asset genuinely does not expose, the `first_admissible_market_key` derivation from `causal_cut = max(sealed_at, analysis_bar_close_time)` as the **only** live admissibility threshold, the frozen disposition and event vocabularies, and the **three** source-of-truth stores (`forward_decision_opportunities`, `forward_signals`, `forward_outcome_events`) under one additive migration `0006_a11b_forward_tracking`. `forward_signal_state` is **not** created (OQ-4). **Identity and persistence only** — no resolver, lifecycle engine, session policy, provider call, acquisition job, API route, UI or metric, each asserted mechanically. A boundary test proves the package reaches **no HTTP client and no `historical_evaluation` module**: the two analysis contract versions are declared locally, because importing `app.cross_asset.runtime` for a string would pull in the provider adapters and `httpx` -- the A10B6 Caveat R2 defect -- and a separate test pins them to the runtime so they cannot drift. At D169 that core landed with 105 focused tests and a full engine suite of 4,017 passed, with migration upgrade and downgrade both verified against a real disposable Postgres, additive-only with the accepted A5 History/Journal schema untouched. **External review then returned seven findings (P1-13..P1-19), all closed in D170.** Exact context-independent decimals (`normalize()` was silently rounding a 34-digit price to 28), the stored causal key now recomputed so it can never precede `sealed_at`, repository writes taking validated models that recompute every identity digest rather than trusting a caller, append-only triggers on all three stores, an enforced six-value target-state vocabulary with a test-only parity pin, mandatory frozen evidence and coverage payloads, canonical target ordering so input order cannot change an identity, and a gapless event sequence serialised by a `FOR UPDATE` lock. **A second review returned five remaining invariants (P1-20..P1-24), all closed in D171, and external acceptance was recorded in D172.** The bar duration is now derived from the canonical accepted timeframe and `timeframe_seconds` exists nowhere -- not as a parameter, a model field or a column -- so no caller can make `M5` behave as a 600-second bar; the frozen A11A §1.4 tracked-surface matrix is enforced, so cross-asset `D1`, a cross-asset plan carrying crypto's `1/2/3`, a crypto plan carrying `PRIMARY` and a surface borrowing the other surface's analysis contract are all refused; each observed surface cell has exactly one honest anchor, and a `TRACKED_SIGNAL` opportunity is proved to reference **its own** signal field-by-field and by decision slot rather than merely an existing one, so a BTC opportunity can no longer satisfy a plain FK with an ETH signal; the remaining rebuild-carrying events must carry what a replay needs, with `TARGET_RESOLVED` restricted to a terminal state; and each identity version stamp must equal the version its digest was produced under. 242 focused tests; full engine suite **4,154 passed, 0 skipped**. External review returned **PASS** with `P0=0 / P1=0` against `00df9e9b1a3f9e52756b1fd1ebebc234164aa738` on CI run 39627738317, and the acceptance covers identity and persistence **only** — not the outcome resolver, lifecycle transition semantics, session policy implementation, provider acquisition, runtime ingestion, analytics, Signal Coverage, TP-vs-SL, Resolution Rate, UI, scheduler or any profitability or live accuracy claim. **A11C = `COMPLETE / ACCEPTED`** (D179; D173 implementation, hardened through D174/D175/D176/D177/D178); **A11D = `COMPLETE / ACCEPTED`** (D187; D181/D182/D183/D184/D186) and A11E is now `COMPLETE / ACCEPTED` (D197); **A11 = `COMPLETE / ACCEPTED`** (D197), **A12 = `DESIGN / UNLOCKED`** and A13 remains `LOCKED / FUTURE`. See `docs/A11_FORWARD_SIGNAL_LIFECYCLE_DESIGN.md`.

*Status convention: paragraphs below are per-slice records written at their
own pass, so one closing an earlier slice may still read "A10 remains
`ACTIVE / NOT COMPLETE`". That was true when written; the authoritative
current status is the line above.*

**A3 — Decision-Support API Orchestration: DONE / ACCEPTED (D93).**
Split into two reviewed slices, both now fully accepted: **A3A —
Decision-Support Analysis Orchestration Core** (provider-neutral/
internal composition of the already-accepted `features`/`signals`/
`risk` engines plus server-owned A1/A2 context building; no HTTP
endpoint; **DONE / ACCEPTED**, see D85 for the acceptance basis) and
**A3B — public FastAPI boundary + AI/chart-review HTTP orchestration**
(**DONE / ACCEPTED**, D93 — split into **A3B1** — deterministic
analysis HTTP boundary, **DONE / ACCEPTED**, see D88 for the acceptance
basis — **A3B2** — concrete authoritative `ReferenceQuote` integration,
**DONE / ACCEPTED** (D89 implementation, D90 external-review hardening,
accepted D91 on that evidence plus one controlled live-provider smoke)
— and **A3B3** — AI Explanation + Chart Review HTTP orchestration,
**DONE / ACCEPTED** (D92 implementation, accepted D93 on that
evidence)). **A0 — Decision-Support Product
Specification (`decision-support-v0.1`) is DONE / ACCEPTED**, **A1 —
Structured AI Explanation (A1A + A1B) is DONE / ACCEPTED** (see D75 for
the A1B acceptance basis), and **A2 — Chart Review (A2A + A2B) is DONE /
ACCEPTED** (see D79 for the A2A acceptance basis and D82 for the A2B/A2
acceptance basis — real-image Gemini Vision evidence). **A2 is DONE /
ACCEPTED. A2A is DONE / ACCEPTED. A2B is DONE / ACCEPTED. A3 is DONE /
ACCEPTED. A3A is DONE / ACCEPTED. A3B is DONE / ACCEPTED. A3B1 is
DONE / ACCEPTED. A3B2 is DONE / ACCEPTED. A3B3 is DONE / ACCEPTED. A4 —
Full Product Frontend — is DONE / ACCEPTED** (D95 implementation, D96
and D97 external-review hardening, accepted D98 on that evidence — see
D98 for the acceptance basis). **A5 (Analysis History / Journal) — DONE
/ ACCEPTED** (D99 implementation, D100/D101 external-review hardening,
accepted D102 on that evidence — see D102 for the acceptance basis).
**A6 (Daily Market Scanner / Watchlist) — DONE / ACCEPTED** (D103
implementation, D104 external-review hardening, accepted D105 on that
evidence — see D105 for the acceptance basis): a deterministic,
on-demand market-condition scanner over the fixed four-symbol canonical
universe, deliberately excluding background scheduling, personalized
watchlists, AI, risk/`ReferenceQuote`, and persistence (all A7 scope).
**A7 (Product Contract Rebaseline: Accuracy, Trading Modes & Evidence
Semantics) is DONE / ACCEPTED** (D106 rebaseline, D107 external-review
hardening, accepted D108 on that evidence — see D108 for the acceptance
basis) — documentation/specification only, resequencing the
previously-planned "A7 — Production Hardening" intact to **A13** after
a new supervisor requirement arrived post-A6-acceptance. **A8
(Expanded-Timeframe + Trading-Style Engine v2) is DONE / ACCEPTED** — A8A
(technical design freeze, D109 design, D110 hardening, accepted D111),
A8B (Expanded-Timeframe Foundation, D112 implementation, accepted D113),
and A8C (Trading-Style Risk + Analysis v2, D114 implementation, D115
hardening, accepted D116) are all `DONE / ACCEPTED`. A8C delivered
`trend-baseline-v0.2`, `risk-v0.2` with `RiskDecisionV2`/frozen style
horizons (an immutable `MappingProxyType`-backed `Mapping`, D115),
`decision-support-analysis-v0.2`, the accepted `ReferenceQuoteService`
reused unmodified, and the new `GET /api/v2/analysis/{symbol}` route
registered only via `app/main.py`, with exact v0.1 signal/risk parity
proven and the accepted v1 regression set unaffected. Accepting A8C
completes A8 as a whole. **A9 (Multi-Strategy Engine + Deterministic
Auto Router) is DONE / ACCEPTED — A9A (technical design freeze) is DONE /
ACCEPTED (D117 design, D118 hardening, accepted D119)** — a new sibling
package `app/multi_strategy/`, the `StrategyFamily` enum (kept strictly
separate from `TradingStyle`/`Timeframe`), requested-vs-selected
strategy identity, the `trend-following-v0.1`/`mean-reversion-v0.1`/
`breakout-v0.1`/`news-event-response-v0.1`/`systematic-quant-rules-v0.1`/
`auto-router-v0.1`/`risk-v0.3`/`decision-support-analysis-v0.3` version
identities, deterministic MEAN_REVERSION/BREAKOUT/SYSTEMATIC_QUANT
policies, the Alpha Vantage NEWS_SENTIMENT provider boundary, the
deterministic AUTO router, and the new `GET /api/v3/analysis/{symbol}`
boundary alongside the untouched v2 route. **A9B (Multi-Strategy Core +
AUTO Router) is DONE / ACCEPTED (D120 implementation, D121
documentation hardening, accepted D122)** — the new sibling package
`app/multi_strategy/` (`domain.py`/`models.py`/`errors.py`/
`strategies.py`/`router.py`), `StrategyFamily`, `StrategyDecision`, the
`TREND_FOLLOWING` compatibility wrapper around the accepted
`evaluate_signal_v2`, `MEAN_REVERSION`/`BREAKOUT`/`SYSTEMATIC_QUANT`
v0.1, the deterministic `AUTO` router with select-once/no-fallback
semantics mechanically proven, and mechanical policy immutability —
final external review PASS, P0=0/P1=0/P2=0. **A9C (NEWS + Risk/Analysis
v3 Integration) is DONE / ACCEPTED (D123 implementation, D124
single-clock hardening, D125 controlled live provider evidence, D126
documentation-consistency hardening, accepted D127)** — the
provider-neutral NEWS domain and deterministic Alpha Vantage
`NEWS_SENTIMENT` adapter, the pure post-publication `news_reaction_return`
evaluator (`NEWS` always scoreless), `AUTO` reuse with select-once/
no-double-fetch, `risk-v0.3` (TREND_FOLLOWING parity against `risk-v0.2`
mechanically proven), `decision-support-analysis-v0.3` (no
`technical_analysis` field), and the new `GET /api/v3/analysis/{symbol}`
boundary. **D125 performed the required controlled
live Alpha Vantage `NEWS_SENTIMENT` smoke (exactly one real request,
`AVAILABLE`, 12 events, every `fetched_at` equal to the single injected
`reference_time`) and it PASSED** —
`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`. **D127 accepted A9C** on that
lineage (final external review PASS, P0=0/P1=0/P2=0; accepted A9C head
`e3ad6016722160c0fd526086b83739fb8bf387d7`; CI `35624057945` green on
`engine`/`web`), **which completes A9 as a whole** — integration,
determinism, and contract correctness only, **not** autonomous-trading
validation, **not** profitability, **not** a global "VSignal accuracy"
claim. **A10 (Historical Signal Evaluation v2) is ACTIVE** —
**A10A = `DONE / ACCEPTED`** (design/protocol freeze),
**A10B = `ACTIVE / IMPLEMENTATION`**, **A10B1 = `DONE / ACCEPTED`
(D135)**, **A10B2 = `ACTIVE / IMPLEMENTATION`** (A10B2A accepted D140; A10B2B1 accepted
D147; A10B2B2A accepted D150; **A10B2B2B = `REAL DATASET MATERIALIZED /
EXTERNAL_REVIEW_PENDING`** since D151), and **A10
overall is not complete**. *The D129-D132 account that follows records
the design-freeze lineage as it stood at each decision point; the current
status is the line above, and the D133-D135 record below.* D129 froze
the historical-evaluation
protocol before any historical result existed: the
`historical-evaluation-v0.2`/`historical-dataset-v0.1`/
`historical-outcome-policy-v0.2` identities, the causal no-lookahead
replay timeline, the opportunity population/identity, the frozen
`2022-01-01Z..2025-01-01Z` dataset window, reuse of the Phase 7
`NEXT_BAR_OPEN` entry policy (D131 later established that Phase 7's
`resolve_target()` itself cannot be reused, so A10 owns its own resolver
under a parity contract), the exact `TP-vs-SL` denominator and
sample-size semantics, the required
breakdowns, AUTO replay semantics, and a **NEWS `UNSUPPORTED`**
disposition. **D130** closed the external-review findings
(P0=0/P1=4/P2=3): a two-stage causal model separating the decision
snapshot from `NEXT_BAR_OPEN`/`risk-v0.3`, corrected
outcome-eligibility/reconciliation equations, a date/time-window
breakdown over a retained observation stream, a lower-timeframe
partial-horizon rule replacing the incorrect "structurally unresolvable"
claim for `SCALPING` on `H4`/`D1`, a finest-first lower-timeframe map,
frozen manual-NEWS population semantics, and a deterministic
`ReportCore` split from a non-authoritative envelope — **D131** closed the final findings: Phase 7 stays
byte-identical (`app/backtest` is a guard-frozen legacy path) and A10
owns its own seven-timeframe resolver under a parity contract;
partial-horizon evidence validation is separated from full-base-candle
escalation; the population denominators are split into a pre-opportunity
tier and a decision-opportunity tier; and an evaluated `RISK_REJECTED` is
distinguished from risk-unavailable. No open design items remain.
**D132 accepted A10A** after reconciling six stale D129-era review-checklist
statements — final review PASS, P0=0/P1=0/P2=0, no runtime design change.
A10A acceptance is a **design** acceptance only. **D133 implemented
A10B1**, the first A10 runtime slice: the
`services/engine/app/historical_evaluation/` package with the frozen
identities and the seven-timeframe `historical-outcome-policy-v0.2`
resolver (first-class `AMBIGUOUS`, finest-first lower-timeframe policy,
Mode A reconstruction, Mode B partial-horizon observation) under a
mechanical nine-case Phase 7 parity contract — 62 focused tests, full
engine suite 2471 passed/151 skipped, Phase 7 and `research/`
byte-identical, zero provider calls. **D134** then closed the external-review findings
(P0=0/P1=2/P2=2): `AMBIGUOUS` no longer asserts a stop exit, UTC is
enforced at the pure input boundary and in the domain model, the Mode B
close-time clarification was accepted and documented without a version
bump, and parity was broadened with an `M15`/`H1`/`H4` matrix — 97
focused tests, full engine suite 2506 passed/151 skipped. **D135 accepted A10B1** on a final
external review PASS (P0=0/P1=0/P2=0), with D134 CI `35704197020` green
on `engine`/`web` for the exact accepted SHA as the acceptance gate.
**A10B1 = `DONE / ACCEPTED`** — an acceptance of the outcome core's
runtime semantics only. **A10B2 = `ACTIVE / IMPLEMENTATION`**:
**A10B2A (D137)** implemented the pure, offline dataset core for
`historical-dataset-v0.1` (frozen universe, bounded-memory streaming
scanner, gap/segment detection, manifest, deterministic canonical hash;
zero provider calls, Phase 7 and `research/` byte-identical), and **D138** external-review hardening then closed both P1 findings (P0=0/P1=2/P2=0) — a required `dataset_hash`, an unparameterized frozen production finalizer, full relational scan/manifest reconciliation, and a pass 2 that re-validates every candle and matches the pass-1 segment/gap topology, via a single shared topology tracker and without buffering (272 focused tests, full engine 2681 passed/151 skipped); **D139** then closed the remaining manifest trust-boundary findings (P0=0/P1=2/P2=0): `HistoricalDatasetManifest` is now itself the production boundary (frozen window/provider/28 canonical series, all non-empty, metadata re-validated) and is bound to a seal minted only by a successful pass-2 hasher run, synthetic artifacts moved to a distinct `SyntheticDatasetManifest`, and segment spans and gap positions/counts are now exact rather than merely reconciling (320 focused tests, full engine 2729 passed/151 skipped)**. **Accepted (D140)** — final external review PASS, **P0=0/P1=0/P2=0**, with D139 CI `35715529229` green on `engine`/`web` for the exact accepted SHA `8d3eaf940818e9a0c4eaa25b9a253b8c837a1b50` as the acceptance gate. **A10B2A = `DONE / ACCEPTED`** — an acceptance of the pure dataset protocol and core only.
**A10B2B = `ACTIVE / IMPLEMENTATION`**, split deliberately: **A10B2B1 (D145)** built the acquisition and persistence foundation offline — an unparameterized production entry point over the frozen 28-series universe and window, bounded half-open Binance page windows (≤ 1000 expected bars per request), an empty-page rule that crosses a long exchange gap, a bounded retry policy for transient provider faults only, NDJSON candle storage with lossless decimals and canonical timestamps, a checkpoint that can never lead its durable bytes, crash-tail truncation and narrow completion recovery, and two-pass verification through the accepted A10B2A scanner and sealed hasher with the manifest sidecar as audit metadata only (392 focused tests, full engine 2801 passed/151 skipped, zero provider calls). At D145, before D147 acceptance, it was **`EXTERNAL_REVIEW_HARDENED / REVIEW_PENDING`**; **D146** external-review hardening then closed the completion trust boundary and pre-commit candle validation (P0=0/P1=2/P2=0, both closed), and **D147 accepted it** on a final external review PASS, **P0=0/P1=0/P2=0**, with D146 CI `35734836978` green on `engine`/`web` for the exact accepted SHA `36189f5192d1af755dad19173774e71910c9d433` as the acceptance gate. **A10B2B1 = `DONE / ACCEPTED` (D147)** — an acceptance of the acquisition/persistence infrastructure only; no dataset existed at that point. **A10B2B2 = `ACTIVE / IMPLEMENTATION`**, split so a multi-million-candle download cannot begin before the operator path and this machine's actual Binance connectivity are both reviewed: **A10B2B2A (D149)** added the thin operator runner over the accepted A10B2B1 functions (`preflight`, `materialize`, `verify`, `status`; a required external `--root` with no default that refuses the repository and everything under it; no `--force` or destructive reset; `status` labelled OPERATIONAL STATUS — NOT DATASET VERIFICATION and unable to infer validity or hash; `KeyboardInterrupt` uncaught so an interrupted run never reads as success) and ran **exactly one** live Binance Spot historical-klines request — `BTCUSDT`/`M1` over `[2022-01-01T00:00:00Z, 2022-01-01T00:05:00Z)`, 5 rows, parser and `validate_candle` both OK, **nothing persisted** — **PREFLIGHT PASS**. **Accepted (D150)** — final external review PASS, **P0=0/P1=0/P2=0**, with D149 CI `35744715400` green on `engine`/`web` for the exact accepted SHA `674d2230c8a7ebc97e94794a2d3054cbdc979ef3` as the acceptance gate. **A10B2B2A = `DONE / ACCEPTED`** — an acceptance of the operator surface and the one-request connectivity preflight only; the preflight is not a provider SLA and no dataset existed at that point. **A10B2B2B (D151)** then materialized the real dataset: the accepted operator acquired all 28 canonical series of fresh Binance Spot public history into one explicit external root in a single ~56-minute run with no interruption, and the accepted two-pass verification passed — **8,342,336 candles**, 3.1 GiB on disk, 28/28 COMPLETE with zero partial files. A second provider-free verification re-read the persisted dataset and reproduced the identical hash, giving the first **real production dataset hash `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`** — **dataset-identity evidence only**, not accuracy, win rate, Signal Coverage, profitability or performance. The 20 recorded gaps are one genuine exchange-wide outage on 2023-03-24, recorded as evidence and never repaired. **Accepted (D155)** — final external review PASS, **P0=0/P1=0/P2=0**, with D154 CI `35812884723` green on `engine`/`web` for the exact accepted SHA `c01e3c9f3e895519e3bf4d29df656f93c4948107` as the acceptance gate. **A10B2B2B = `DONE / ACCEPTED`**, completing **A10B2B2**, **A10B2B** and **A10B2 = `DONE / ACCEPTED`** — an acceptance of the production dataset's materialization and **identity only**, never performance. **The next A10B implementation slice — historical replay over the accepted dataset, including the replay timeline and the opportunity population/identity — is now `UNLOCKED / NEXT` and has not started; no slice number beyond A10B2 is defined yet. A10 remains `ACTIVE / NOT COMPLETE`.** **No replay has run and no historical performance result, win rate, Signal Coverage, profitability or global “VSignal accuracy” number exists.**

**Cross-Asset Supervisor MVP Foundation = `DONE / ACCEPTED` (D158).** A
controlled priority insertion requested by the supervisor, taken *before*
historical replay continues: FOREX, METAL (Gold/Silver), ENERGY (WTI,
Brent) and INDEX (S&P 500, Nasdaq 100, Dow Jones, DAX 40) now exist as
twelve canonical VSignal instruments with a provider-neutral data
boundary (`services/engine/app/cross_asset/`), a server-owned catalog at
`GET /api/v1/cross-assets`, and a grouped market selector on
`/signal-ai`. **No cross-asset signal exists**: no BUY/SELL, direction,
strength, entry, stop loss, take profit or risk level, because
cross-asset strategy and risk calibration has not been validated and
**none of the accepted crypto thresholds is reused**. Energy and index
vendor mappings are deliberately **unresolved rather than guessed**, and
an ETF is never substituted for an index. **Historical replay =
`PAUSED / STILL UNLOCKED`** — D155 unlocked it and it has not started.
This does **not** invalidate the accepted crypto dataset: `A10B2` remains
`DONE / ACCEPTED` (D155), `historical-dataset-v0.1` and its hash
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7` are
untouched, and A10 was **`ACTIVE / NOT COMPLETE`** at that point. **D157** closed the D156 external review (**P0=0/P1=7/P2=2**, all nine): the A9 E2E contract was updated to the grouped "Pasar" selector rather than reverting the UI; `CrossAssetCandle` now enforces canonical instrument/asset-class/timeframe, aware-UTC normalization, finite decimals, full OHLC relations and forbidden volume at **model level**; Twelve Data `D1` fails closed as an unverified provider capability while remaining a canonical product timeframe; closedness is derived against an **injected clock** and the running bar is dropped; `DATA_CONNECTED` became `PROVIDER_CONFIGURED` because configuration is not connectivity; cash indices became `NO_EXCHANGE_VOLUME`; and a whitespace-only credential now counts as missing. **Accepted (D158)** on a final external review of the D156 + D157 lineage — PASS, **P0=0/P1=0/P2=0**, with D157 CI `35819269901` green on `engine`/`web` for the exact accepted SHA `be6b746829f1960a96df8e9b9bf5d15a248be874` as the acceptance gate. **Cross-Asset Supervisor MVP Foundation = `DONE / ACCEPTED`** — an acceptance of **the market-universe foundation only**: the canonical 12-instrument universe unchanged, and the provider-neutral boundary. It is **not** acceptance of any signal or evidence: **no cross-asset BUY/SELL signal exists**, **no cross-asset historical performance exists**, and **Twelve Data live connectivity has NOT been tested or accepted** — every test in the lineage ran against a mocked transport and made zero provider requests, so `PROVIDER_CONFIGURED` stays a configuration statement, never a connectivity claim. **Forex/Gold/Silver provider setup and connectivity is now `UNLOCKED / NEXT`** and has not started; **energy and index provider mappings remain unresolved by design** — not a defect closed by this acceptance — and no ETF may ever substitute for an index. **Historical replay remains `PAUSED / STILL UNLOCKED`; `A10B2 = DONE / ACCEPTED` (D155); `A10 = ACTIVE / NOT COMPLETE`; the accepted crypto production dataset and its hash remain untouched.** See
`docs/CROSS_ASSET_SUPERVISOR_MVP.md`.

**Zero-Cost Cross-Asset Data Capability = `DONE / ACCEPTED` (D162).** D162 closed the remaining web/BFF P2 by rejecting evidence whose instrument differs from its parent catalog entry, then ran one controlled free-tier pass: **6 requests total (Alpha Vantage 6, Twelve Data 0, FMP 0)**. New D162 evidence is exactly `XAUUSD / ALPHA_VANTAGE / SPOT_QUOTE / timeframe=None`, plus fresh `WTIUSD` and `BRENTUSD / ALPHA_VANTAGE / DAILY_REFERENCE / timeframe=None`; the older D159 oil evidence remains preserved. XAG spot and both metals histories were `BLOCKED` by the free daily limit; Twelve Data and FMP were `CREDENTIAL_MISSING` and made zero calls. No mapping was promoted: XAU is quote-only, oil remains reference-only, and indices were not contacted. This is provider/data capability acceptance only—**not** cross-asset BUY/SELL analysis, calibrated strategy/risk, historical performance, seven-timeframe availability, or OHLC for all 12 instruments. Spend remains **$0/month**, with no substitution and no secret leakage. **A10 remains `ACTIVE / NOT COMPLETE`; historical replay remains `PAUSED / STILL UNLOCKED`.** See `docs/CROSS_ASSET_ZERO_COST_DATA.md`.

**D163A — Zero-Cost OHLC Provider Unlock = `IMPLEMENTED / CI_PENDING`.** One fixed free-tier preflight spent **18 requests (Twelve Data 8, Alpha Vantage 6, FMP 4)**, sequentially with no retry. FMP verified genuine date-keyed `D1_CANDLES` for **SPX (`^GSPC`)** and **DJI (`^DJI`)** only; both exact mappings are promoted and stored as `D163A` evidence. NDX and DAX40 returned HTTP 402 (`ENTITLEMENT_UNAVAILABLE`) and remain unresolved. All eight Twelve Data M15 probes were `BLOCKED` at the free request limit, so Forex, metals and oil gained no candle evidence. Existing XAU spot and WTI/BRENT daily-reference evidence remains valid but is not OHLC. **Only SPX and DJI are OHLC-data-ready, at D1 only; no instrument is signal-ready. D163B has not started.** Spend remains `$0/month`; no substitute instrument, dataset, secret or price was used or recorded.

**D163A.1 — Twelve Data Free-Window Confirmation = `IMPLEMENTED / CI_PENDING`.** After a fresh credit minute plus safety margin, exactly six sequential Twelve Data M15 requests were made, with zero Alpha/FMP requests and no retry: `EURUSD`, `GBPUSD`, `USDJPY`, `AUDUSD` and `XAUUSD` PASSed with four validated closed candles each; `XAGUSD` was `BLOCKED`. The five PASS results are stored as `D163A1` evidence and prove M15 only. The four Forex mappings and XAUUSD mapping are now live-verified at M15. The exact OHLC-ready set is **EURUSD/GBPUSD/USDJPY/AUDUSD/XAUUSD at M15 plus SPX/DJI at D1**. XAGUSD, Oil, NDX and DAX40 remain without verified OHLC; no signal work or D163B started.

**D163B + D163C — Cross-Asset Supervisor Runtime = `IMPLEMENTED / EXTERNAL_REVIEW_PENDING`.** A dedicated `POST /api/v1/cross-assets/analysis` boundary derives runtime support only from verified capability evidence and never routes cross-assets through crypto v3. Runtime-ready data shapes are **M15 OHLC** for `EURUSD`, `GBPUSD`, `USDJPY`, `AUDUSD`, `XAUUSD`; **D1 OHLC** for `SPX`, `DJI`; and **daily reference series** for `WTIUSD`, `BRENTUSD`. D163C rejects stale M15/D1/reference data before signal generation, wires grounded Gemini explanation after the deterministic decision with fully usable fallback, and seals canonical instrument-to-asset-class identity at the BFF. `Analisis` is quick automatic analysis (market + timeframe; system-owned AUTO/default style); `Signal AI` remains advanced configurable decision support. Both use the server-owned capability catalog and the same signed Signal History artifact. `XAGUSD`, `NDX`, and `DAX40` remain visible but fail closed with no analysis. No provider probe, historical evaluation, performance claim, A10 change, ETF/future substitution, or paid dependency was added. **A10 remains `ACTIVE / NOT COMPLETE`; historical replay remains `PAUSED / STILL UNLOCKED`.**

**D163D — Silver Zero-Cost Runtime Unlock = `DONE / EXTERNALLY REVIEWED`.** Credential presence was verified through `CrossAssetSettings`, then one and only one live Alpha Vantage request (`XAGUSD`, `GOLD_SILVER_HISTORY`, provider symbol `XAG`, daily) PASSed with **120** finite positive dated reference points, latest **2026-09-23**. The PASS became exact `D163D` evidence via `evidence_from_result`: `XAGUSD / ALPHA_VANTAGE / DAILY_REFERENCE / timeframe=None`. Silver now runs through the existing reference-only analysis, stale-data, explanation, UI and signed-history paths. External review passed on `88d7cf62ef986cd7e8bc6fc2197ed2280242781c` with CI `35952251500` green for engine/web. It does not gain OHLC, M15, ATR, candle/wick or breakout semantics. Runtime-ready categories are Forex/Gold M15 OHLC, Silver/Oil daily reference, and SPX/DJI D1 OHLC; NDX/DAX40 remain unavailable. Spend is `$0`; no other provider request, paid plan, A10/replay change, or historical-performance claim was made.

**D163C.1 — Cross-Asset History Save Lifecycle Hardening = `IMPLEMENTED / REVIEW_PENDING`.** Quick Analisis and Signal AI now bind one idempotency key to each exact signed cross-asset artifact/token, reuse it on a failed-save retry, rotate it for a replacement artifact, and invalidate pending save generations on selection or analysis replacement. An older async completion cannot set success/error on newer state. Manual History save, crypto behavior, backend contracts and D163D Silver semantics remain unchanged.

**D163F — Cross-Asset Multi-Timeframe Capability Expansion = `IMPLEMENTED / REVIEW_PENDING`.** A controlled `$0` Twelve Data run made exactly **30 requests**, with **0 retries**, **0 Alpha Vantage requests** and **0 FMP requests**. Twenty-nine PASS results became exact `D163F` evidence: EURUSD/GBPUSD/USDJPY/AUDUSD now have genuine OHLC at M1/M5/M15/M30/H1/H4/D1, while XAUUSD has M1/M5/M15/M30/H1/H4. XAUUSD D1 was `BLOCKED` by timeout and was neither retried nor promoted. Runtime dispatch, date-keyed D1 handling, freshness gates, Quick automatic style and both selectors are evidence-driven. Silver/Oil remain daily-reference only; SPX/DJI remain D1-only; NDX/DAX40 remain unavailable. D163F and D163E remain review-pending, and the overall multi-timeframe product target is **not complete**; remaining cells are deferred to D163F.1. No proxy, synthetic candle, paid plan, crypto/NEWS/risk/History change, or A10/replay work was introduced.

**D163F.1 — Cross-Asset Provider Gap Expansion = `IMPLEMENTED / REVIEW_PENDING`.** An official-provider audit found one credible remaining `$0` canonical OHLC path: Massive spot metals (`C:XAUUSD`, `C:XAGUSD`) and its free NDX cash-index ticker (`I:NDX`). One controlled run made exactly **15 Massive requests**, sequentially with **0 retries** and zero Twelve Data/Alpha Vantage/FMP/Tiingo calls. All 15 PASSed with 120 genuine provider OHLC observations: XAUUSD D1, plus all seven canonical timeframes for XAGUSD and NDX. Exact `D163F.1` evidence now drives runtime dispatch and selectors; D1 remains date-keyed and Silver's Alpha `DAILY_REFERENCE` evidence remains intact. WTIUSD/BRENTUSD have no truthful zero-cost canonical OHLC candidate, SPX/DJI remain D1-only because free intraday entitlement is unavailable, and DAX40 remains unavailable (including its prior FMP D1 entitlement denial). D163F.1 and D163E remain review-pending pending external review and final Figma integration/UAT. Spend was `$0`; no proxy, future, CFD, aggregation or synthetic candle was used, and no crypto/NEWS/risk/History/A10/replay contract changed.

**Live Market Data Recovery (XAGUSD + NDX) = `IMPLEMENTED / REVIEW_PENDING`.** Production Analysis failed closed with `CROSS_ASSET_STALE_DATA` on Silver and Nasdaq 100 intraday. The fail-closed behaviour was correct; the defect was that D163F.1 had recorded *provider* capability as *live* capability. A read-only audit (one request per cell, no retry loops, **Massive 16 / Twelve Data 2 / FMP 1 / Alpha Vantage 0** requests, `$0` spend) evaluated all 14 Massive cells against the **unchanged** freshness rule: every cell returned 120 valid bars and **none returned a bar from the current UTC day** — the same pattern D163F.1's own run shows, so the feed publishes a UTC day only once that day is complete. XAGUSD/NDX M1/M5/M15/M30 were `STALE`; H1/H4 passed only as a function of the 06:2x UTC probe hour and are not live evidence; D1 passed genuinely at one day old. Recovery routes were probed once each and closed honestly: Twelve Data `XAG/USD` returned HTTP 404 (a same-minute `XAU/USD` control PASSed at 11 minutes old, proving the credential and transport healthy), and FMP `^NDX` remains `ENTITLEMENT_UNAVAILABLE`. The twelve Massive intraday cells were therefore **removed** from `VERIFIED_CAPABILITIES`; XAGUSD and NDX are now **D1-only** (Silver's Alpha `DAILY_REFERENCE` preserved). Analysis, Signal AI, Scanner and Chart Review all narrowed from that one boundary with no per-surface edit, and an unresolvable cell now spends **zero** provider requests instead of one. **This is partial, not full, recovery:** XAGUSD/NDX intraday has no genuinely fresh zero-cost provider under current entitlements. No freshness threshold was relaxed (now pinned by `test_freshness_budgets_are_frozen`), no proxy/ETF/future was substituted, no candle or volume was synthesized, no aggregation was added, and no historical dataset, manifest, hash, replay eligibility, H4 historical exclusion, crypto, NEWS, risk or History contract changed. **A10 remains `ACTIVE / NOT COMPLETE`.** See `docs/CROSS_ASSET_ZERO_COST_DATA.md` §16.

**cTrader Live Recovery (XAGUSD + US100) = `IMPLEMENTED / REVIEW_PENDING`.** FP Markets' cTrader **demo** account supplies the fresh intraday feed the zero-cost providers could not. Exactly one authorized account was found (1 demo, 0 live); the adapter admits an account only when `isLive` is explicitly false, refuses ambiguity rather than guessing, is pinned to the demo host by a one-value `Literal`, and sends only five read-only payload types -- no order, position or amend type exists in the module. All **14 cells PASSed** against the **unchanged** freshness rule (XAGUSD and US100 at M1/M5/M15/M30/H1/H4/D1; newest closed M1 bar **22 seconds** old), each probed individually with no inference between cells. Broker symbols resolved exactly: `XAGUSD` id 42 "Silver vs US Dollar", `US100` id 213 "US Tech 100 Index Cash". **Explicit NDX → US100 product identity migration:** US100 is a new canonical instrument on cTrader, NDX keeps its identity with **no live evidence and no provider mapping**, and nothing resolves NDX to US100's feed -- they track the same basket but the broker CFD has its own price, spread and session calendar, so it is not an alias. NDX's retired Massive D1 evidence was genuine, not false; it was retired because a D1-only official index beside a fully fresh broker product is a confusing half-capability. Trendbar prices are reconstructed from low-plus-deltas; daily bars are keyed by **session** (the broker opens at 21:00 UTC, so that bar is the *next* day's session) rather than by open date; tick volume is dropped, never relabelled as exchange volume. Migration `0005` only **adds** US100 to the History symbol constraint, keeping NDX because History is append-only. Twelve Data load is unchanged and Massive now serves one cell (XAUUSD D1). **Remaining operational limit: access-token lifetime** -- `CTRADER_REFRESH_TOKEN` is configured but no refresh exchange is implemented, so an expired token fails closed until replaced. Credentials are `SecretStr`, server-side only, never `NEXT_PUBLIC_*`. No freshness threshold was relaxed, no proxy/ETF/future substituted, no candle or volume synthesized, and no historical dataset, manifest, hash (`ff6c2b59…`, `c08bee77…`), replay eligibility or H4 historical exclusion changed -- US100 is declared historically **unsupported**. **A10 remains `ACTIVE / NOT COMPLETE`.** See `docs/CROSS_ASSET_ZERO_COST_DATA.md` §17.

**D163G.2 — Capability-Aware Cross-Asset Scanner Parity = `IMPLEMENTED / REVIEW_PENDING`.** Scanner v0.2 keeps one manually selected timeframe per request and exposes M1/M5/M15/M30/H1/H4/D1. Its server-owned universe is derived from accepted exact-timeframe OHLC evidence: crypto plus verified cross-assets only. DAILY_REFERENCE-only WTIUSD/BRENTUSD, unavailable DAX40, unsupported cells and proxy instruments are excluded. Per-instrument acquisition failures remain explicit `UNAVAILABLE` items while successful results survive; no failure is converted to `NO_TRADE`. The Scanner UI uses the D163G presentation system and separates technical direction from final decision. No provider request, secret, History, Analysis, Signal AI, Gemini, risk, A10 or replay semantic changed.

**A10B3A — Multi-Market Universe + Session Contract = `DONE / MERGED`.** A pure offline historical-evaluation boundary freezes the current universe as crypto `ELIGIBLE`, runtime-verified Forex/Metals/Indices `PARTIAL`, and WTIUSD/BRENTUSD/DAX40 `UNSUPPORTED`. Session classification distinguishes continuous crypto, OTC weekday, and cash-index exchange families; unknown rollover, holiday, early-close, or intraday exchange-calendar semantics fail closed as `UNVERIFIED_SESSION_POLICY`. Accepted `historical-dataset-v0.1`, its hash, `dataset.py`, and `outcomes.py` remain unchanged. See `docs/A10_MULTI_MARKET_REBASELINE.md`.

**A10B3B — Historical Capability Preflight = `IMPLEMENTED / LIVE_PREFLIGHT_COMPLETE / REVIEW_PENDING`.** One sequential, no-retry old-window pass made 37 requests: Twelve Data 34, Massive 1, and FMP 2. All 34 Twelve Data Forex/XAU cells and FMP SPX/DJI D1 returned validated early-2022 OHLC. Massive refused XAUUSD D1 at the current-plan entitlement boundary, so the required provider stop left the remaining 14 Massive XAGUSD/NDX cells untested. These are sample-access findings only: no cross-asset is replay-eligible, session/calendar requirements remain unresolved, no dataset was materialized, no replay or metric was run, and `historical-dataset-v0.2` remains proposed. **A10 remains `ACTIVE / NOT COMPLETE`.** See `docs/A10B3B_HISTORICAL_PREFLIGHT.md`.

**A10B3C — Accessible Cross-Asset Acquisition + Dataset v0.2 Seal = `IMPLEMENTED / DATASET SEALED / REVIEW PENDING`.** All 31 historical-only cells passed provider-free verification with 7,233,852 genuine cross-asset candles. The verifier now preserves Twelve Data Forex D1 exchange-local date labels on a calendar-day grid; missing dates are gaps, while intraday OTC and NYSE index semantics remain unchanged. Forex/XAUUSD H4 stays excluded as `H4_PROVIDER_GRID_UNVERIFIED`; live H4 is unchanged. The accepted crypto v0.1 hash remains `ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`; both independent composite verification passes returned `c08bee77d211b750f915cfe833af66f97cf641f0ac7ebc6012f04f2c9817562c`. Exactly 31 cross-asset cells are replay-eligible from the sealed manifest, but replay and performance metric counts remain zero. Raw data remains external to Git; **A10 remains `ACTIVE / NOT COMPLETE`**. See `docs/A10B3C_CROSS_ASSET_DATASET.md`.

**A10B4 — Multi-Market Replay Core = `DONE / ACCEPTED`.** Merged as `b2d555df2e60b47a236e4b8988882541913ecbe8` (PR #13). Offline, provider-free, deterministic replay over the sealed v0.2 series: a causal Stage-A/Stage-B split, `NEXT_BAR_OPEN` from the next genuine observed bar's real open, bounded 60-bar streaming, unforgeable sealed dataset identity, explicit `ReplaySelection`, and atomic year-shard checkpoints with exact resume. Decisions only — it computed no performance figure and none existed.

**A10B4 corrective contract = `a10b4-multi-market-replay-core-v0.2`.** A10B4 remains `DONE / ACCEPTED`; PR #14 (`b3378a7d66e5eeb8bb7c159af147cbd0dfa0b40d`) aligned B4 with the accepted A10A protocol: a missing `NEXT_BAR_OPEN` is `REFERENCE_ENTRY_UNAVAILABLE` and no longer aborts the shard, no later open substitutes for it, Stage B is not run without a reference, the Stage-A/AUTO result is preserved, the terminal full-window candidate is retained, and an expected gap resets the feature-history segment while valid closures do not. Old v0.1 checkpoints cannot resume.

**A10B4 = corrective v0.3 IMPLEMENTATION COMPLETE / REVIEW PENDING** (`a10b4-multi-market-replay-core-v0.3`, superseding accepted v0.2), and **A10B5 — Full Replay + Aggregation = `COMPLETE / ACCEPTED`** (the closure record is at the end of this paragraph; what follows first is the history of how it got there). The authorized production replay ran 1,087 of 2,886 units (all 870 cross-asset, 217 crypto) and then stopped on `InsufficientFeatureHistoryError ... at 2023-03-24T11:29:00+00:00` in unit #1088 `CRYPTO/BNBUSDT/M1/2023/DAY_TRADE/AUTO`. Measured on the sealed data the window is **1,441 contiguous M1 bars** with the next on-grid candle present — **no gap at 11:29** — and the single absent readiness field is **`volume_change_1`**, because Binance genuinely returned **72 consecutive zero-volume (no-trade) candles from 2023-03-24T11:28:00Z** on BTC/ETH/BNB (267 on SOL) and `volume_change_series` is documented to return `None` when the previous volume is 0. This is distinct from the documented ~12:40-14:00 absent-candle gap of the same day. The accepted disposition is **`ANALYSIS_UNAVAILABLE`** — an existing state, already carried by `total_candidate_opportunities = analysis_unavailable + analysis_available` — not a warm-up exclusion (A10's warm-up rule passed) and not an integrity error (the data is valid and `None` is the formula's intended answer). `crypto_stage_ab` now catches only that error and records the candidate with no selected family, no direction, no risk and no target, using `NO_STRATEGY_SELECTED` (not a `StrategyFamily` member) so nothing pretends AUTO routed. **Manual historical NEWS keeps precedence inside that disposition** — its accepted answer does not depend on features, so a requested `NEWS` family still reports `selected_strategy = NEWS` / `HISTORICAL_NEWS_UNSUPPORTED` rather than a generic unready row, while AUTO and manual technical families keep the generic `HISTORICAL_FEATURE_ROW_NOT_READY` disposition; AUTO is never routed and no technical strategy is evaluated on this path. No feature formula, warm-up constant, dataset byte, cross-asset B4 semantic or validation changed. **`MULTI_MARKET_EVALUATION_VERSION` moved to `historical-evaluation-v0.4`**, which **invalidates all 1,087 sealed units** — correctness over reuse, since a production report must be sealed under one evaluation contract; nothing was deleted. Plan identity, declared-units digest and the lower-evidence availability digest are all unchanged. At that point B5 was **not** self-accepted and **not** complete. The authorized production replay stopped on its first unit (`AUDUSD/D1: no replayable decision in 2022`) after a fully successful 47-minute two-root verification. The cause was a **replay-contract defect, not B3C dataset corruption**: `_entry_reference()` and `is_segment_boundary()` decided closure-vs-gap with `cross_asset_dataset.is_expected_session_key()`, the *dataset completeness* predicate, which for Twelve Data FX D1 is deliberately calendar-day conservative because genuine Saturday-labelled D1 bars occur. Used as a *replay continuity* predicate it made every absent FX D1 weekend a gap, resetting the 60-bar window every 5-6 bars, so all four FX D1 cells had a longest segment of 5-6 bars and could never warm up. v0.3 separates the two questions: the new `replay.is_replay_expected_key` answers continuity from the accepted generic OTC D1 session authority for non-index D1 and defers to the dataset predicate everywhere else, governing `_entry_reference()` and `is_segment_boundary()` together; an **observed** weekend-labelled bar is real evidence and is still used as `NEXT_BAR_OPEN`, while an absent weekday remains a genuine gap that is never bridged. The sealed dataset bytes, manifests, hashes, `a10-cross-asset-session-policy-v0.2` and `historical-outcome-policy-v0.2` are all unchanged; only the replay contract version moved, which invalidates old B4/B5 checkpoints mechanically (no production unit had completed, so nothing migrates). A new cheap structural **replayability gate** (`cross_asset_replay_capability`, no Stage A) now measures per declared cell-year whether a decision is possible at all and blocks production otherwise, so a launch can never again reach unit 1 before discovering an impossibility. On the real sealed root all four FX D1 cells now warm up (1-2 segments, longest 782-803 bars, 0 replay gaps, 201-283 possible decisions per year) and the 21 genuine observed Saturday bars in AUDUSD/D1 and USDJPY/D1 are retained. **The gate then surfaced a second, distinct structural blocker: XAUUSD/H1 (longest segment 23) and XAUUSD/M30 (longest 46), all three years — 6 cell-years, 60 units.** XAUUSD's daily settlement break (last bar 21:00/21:30 UTC, next 23:00 UTC, 597 occurrences) reads as missing evidence because the accepted OTC intraday policy asserts only Saturday as a closure and refuses to guess weekday provider closures; that chops XAUUSD into one-trading-day segments shorter than the 60-bar window at those two timeframes. Fixing it requires asserting the XAUUSD 22:00-23:00 UTC daily closure, a session-policy decision rather than a replay-layer one, so it is reported and not worked around. External review then **declined to assert that absence as a scheduled closure** — Twelve Data's published Commodity Aggregate contract describes XAU/USD as 24/7, and regularity alone does not override the accepted conservative session policy — so XAUUSD M30/H1 were **rebaselined out of the production causal replay universe** while remaining valid sealed evidence, in the same spirit as the earlier H4 downgrade. Sealed **evidence** and replay **eligibility** are now separate authorities: `SEALED_CROSS_ASSET_CELLS` / `CROSS_ASSET_SERIES_KEYS` stay **31 cells** for storage and verification, and `REPLAY_ELIGIBLE_CROSS_ASSET_CELLS` / `CROSS_ASSET_REPLAY_KEYS` are the **29-cell** production replay base universe, derived from the sealed registry minus explicit downgrades so the two cannot drift; planning and preflight consume the latter and B5 never slices the sealed tuple by hand. XAUUSD M30/H1 are recorded as `SEALED / REPLAY_INELIGIBLE / REPLAY_SESSION_CONTINUITY_UNVERIFIED`: the bytes remain sealed, readable, hashable and verifiable (M30 35,253 candles, H1 17,644, with their real series hashes), live capability is untouched, no settlement break is claimed, the data is not called corrupt or invalid, and XAUUSD stays historically eligible on M1/M5/M15. Lower evidence is deliberately wider than the base universe — `FamilySource` separates base `cells` from sealed `sources`, so production audits the 29 bases over all 31 sealed sources and a non-base series is not struck off the evidence pool. **Rebaselined universe, verified on the real roots: cross 29 cells / 290 selections / 870 units, crypto 28 / 672 / 2,016, total 57 / 962 / 2,886**, with **87 of 87 declared cross-asset cell-years replayable**, `not_replayable=[]`, no blockers, `production_run_ready=true`. New `plan_identity = 4778230ca14c24f080d1dc5f0b1873e63814b4997397e905eda417dfdf20a88d`, `declared_units_digest = 688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013`, lower-evidence availability digest `46fa6ad886827f92919ef7f0d2e9108033f0147989b1dda7ad59076db12d0e09` (57 base rows). The pre-rebaseline locks `79638473...e08087e` and `c89be0b1...109b53d0` are **superseded**, and a report quoting the old digest is refused, so nothing can resume as the new 2,886-unit run; the previous attempt completed zero units so nothing migrates. Projected Stage-A work is **272,025,614** decisions (cross 71,809,550 + crypto 200,216,064). Both dataset hashes, `historical-dataset-v0.2`, `historical-cross-asset-component-v0.1`, `a10-cross-asset-session-policy-v0.2` and `historical-outcome-policy-v0.2` are all unchanged. Multi-market evaluation identity `historical-evaluation-v0.3` (the accepted crypto-only `historical-evaluation-v0.2` in `domain.py` is untouched); aggregation contract `a10b5-full-replay-aggregation-v0.1`; observation shards `a10b5-observation-shard-v0.1`; `historical-outcome-policy-v0.2` unchanged — no resolver semantics moved. This pass added: the accepted full SHA-256 opportunity identity (`historical-opportunity-v0.1`, which binds only which candle of which series under which *requested* selection, so a changed selected family, version or result never mints a new opportunity); a genuinely multi-target `HistoricalObservation` carrying `level -> TargetState` for its own policy, so one crypto candidate can hold TP1/TP2/TP3 while still counting as exactly one candidate opportunity, and no cross-asset PRIMARY is fabricated into TP2/TP3 nor aliased from crypto; a separate target-counter tier where each population reconciles to **its own** policy's `outcome_eligible`, with TP-vs-SL reported only per population so crypto TP levels and cross-asset PRIMARY can never share a rate (Signal Coverage stays candidate-based); accepted canonical observation **ordering** by analysis candle via a bounded head-flush FIFO, so Stage C's out-of-order resolution never leaks into the stream; and `COMPLETE` now means complete — a bounded run seals as `REHEARSAL`, a complete run requires an observation root, and the verifier checks completed==declared, a duplicate-free source unit set, an observation digest and count per unit, and (with the operational roots) re-verifies the referenced observation shard, aggregate-unit and B4 checkpoint digests. The operator CLI fails closed: `preflight` verifies the supplied crypto root with the accepted verifier and errors on a hash mismatch rather than carrying on, and the full-replay command refuses to run without both dataset roots, a checkpoint root, an observation root and a report path. 96 focused B5 tests, 66 B4, 1,034 across historical-evaluation and cross-asset, 536 across trading-modes/multi-strategy/market-data. The **crypto replay seam** now exists (`crypto_replay.py`): it composes the accepted `build_analysis_snapshot_v3` with no Stage-A extraction, because `reference_quote` reaches only `_resolve_risk` — one call gives Stage A over the prefix and Stage B from `NEXT_BAR_OPEN`, so the expensive half runs once and no A9 formula is duplicated. It uses the accepted dynamic warm-up (`required_closed_history_bars`: 1441 at M1, 289 at M5, 140 elsewhere), builds the trusted historical `ReferenceQuote` only in Stage B under the `HISTORICAL_NEXT_BAR_OPEN` source, resolves TP1/TP2/TP3 independently into one observation, keeps manual `NEWS` as an unsupported candidate and routes `AUTO` through the accepted router with the deterministic NEWS-unavailable context (selected family always concrete, `auto-router-v0.1` recorded), preserves the exact `risk_reasons`, and treats a genuine gap as a segment boundary with `warmup_excluded_gap` and truncated Stage-C evidence. Target populations are now sliceable by asset class, instrument, timeframe, style, requested and selected strategy, direction and year, each reconciling to its own group's eligible count — so crypto TP levels and cross-asset `PRIMARY` stay separate and no global TP-vs-SL exists. The full universe is **59 cells / 982 cell-selection combinations / 2,946 execution units** (crypto 28 / 672 / 2,016; cross-asset 31 / 310 / 930), planned by `preflight_full_universe`, which verifies both accepted roots with their own verifiers and refuses a full plan if either fails. Both families now execute through **one run path**: `PlannedUnit` is the family-neutral canonical identity, `SourceUnit` the family-neutral completed unit with family-specific provenance nested, and the verifier dispatches on asset family so a crypto unit never reaches the cross-asset locator. Full-universe validation is structural — the declared sets are compared cell by cell and selection by selection against the accepted ones, and counts are derived from the declared list rather than quoted from constants. Crypto resumes through its own aggregate-unit seal (no A10B4 checkpoint is invented for it) bound to its sealed observation shard. Run identity carries a family's versions **only when that family actually executed**, the report names each family's target policy instead of a singular one and both selection universes, and `COMPLETE` now requires the exact declared unit-ID set per family, the full universe, the production window and production readiness. Selection storage namespaces use the full SHA-256. **Final two-root production preflight on this HEAD (both real sealed roots re-verified):** crypto `ff6c2b59…706df7` (8,342,336 candles, 48 segments), cross-asset `c08bee77…9817562c` under session policy `a10-cross-asset-session-policy-v0.2`, **59 cells / 982 combinations / 2,946 units** over 2022–2024, plan identity `79638473fc88f8f3eb3a8add47cb4968d102cfa786b9f0b761ffffc28e08087e` (the earlier `bf94a06e…` is stale — the canonical plan identity changed in `103c5823`), lower-evidence availability digest `d369009a…c607ac5a` with `unopenable=[]`, projected Stage-A work **272,554,584** decisions (cross 72,338,520 + crypto 200,216,064), output bytes `UNKNOWN`, **`production_run_ready = true` with no blockers**. The **production lower-timeframe evidence cursor** now exists (`lower_evidence.py`, `a10b5-lower-evidence-cursor-v0.1`). It supplies genuine sealed lower candles for one decision's `[entry_time, expires_at]` window and decides nothing: finest-first, exact reconstruction, exact coverage, fallback, `AMBIGUOUS` and `INSUFFICIENT_DATA` all stay with `historical-outcome-policy-v0.2`, which is unchanged and not bumped, and `LOWER_TIMEFRAME_PREFERENCE` is not duplicated. Nothing is filled, interpolated or trimmed, so a real gap stays a gap. One `SeriesOpener` interface serves both families — the accepted `outcome_bar` converter over `iter_cross_asset_series`, and `iter_persisted_series` whose `Candle` already is the resolver's input protocol. Memory is bounded by the request window, never the series: one monotonic scan per lower series per execution unit, candles before the current entry evicted, reading stopped at the first candle past the horizon, proved with an instrumented iterator on both readers. Lower evidence is read by **Stage C only**, and a mis-wired cursor raises rather than quietly feeding another cell's candles. Availability is audited and recorded, separating *no lower timeframe by policy* from *policy accepts finer evidence but that series is not sealed* — cross-asset 24 of 31 cells have sealed finer evidence (5 M1 bases have none by policy; SPX/D1, DJI/D1 and the four FX D1 cells' H4 are accepted but unsealed), crypto 24 of 28 (4 M1 bases). Neither case is a blocker and no unsupported instrument or timeframe was promoted. The cursor version, preference-policy version and accepted/supplied lower sets are bound into the sealed observation-shard identity **and** the aggregate-unit source for both families, so a unit sealed before the cursor existed cannot resume as equivalent, the exact version plus exact source resumes with no Stage A, and a changed version or supplied set replays; lower candle bytes need no separate cache identity because the two accepted dataset hashes already cover them. `production_run_ready` is now mechanically derived rather than constant, and the full production plan with no `unit_limit` that could not be sealed as a production result raises **before** the execution loop, so an accidental 272-million-decision rehearsal is impossible. A final operational-binding pass then closed five gaps without touching cursor semantics, the resolver, datasets, session policy, feature/strategy/risk, opportunity identity, the unit universe or plan ordering: the lower-evidence provider handed to a run must carry the *same audit* the plan became ready from (same cursor version, same per-cell availability, audit passing, matching digest), checked before the execution loop, with the run identity and report recording the digest of the audit actually used; crypto gained A10B4's `verified_root` discipline as `verified_crypto_root` — set only by the real two-root preflight, required for readiness, excluded from `plan_identity`, run identity, report and source identities, and checked against the root a run is handed, so another root with identical-looking metadata fails before Stage A, and the lower-evidence reader roots are checked the same way; the operator `verify` command now requires `--report`, `--observations` and `--checkpoints` so production verification can never degrade to a self-hash check; the permanent report contract no longer asserts the pre-run status ("the replay has not been run" would be false inside the report proving it did) and instead states timelessly that a REHEARSAL is never production evidence; and the operator `run` command no longer re-verifies the 8.3M-candle crypto dataset before `preflight_full_universe` verifies it again. No crypto per-series hash was invented and no hash check was weakened. Plan identity and the lower-evidence availability digest are now regression locks, recomputed offline and unchanged, so the 40-minute two-root preflight was not repeated. A final production-integrity correction then **sealed both provenances**, because a public dataclass field is a comment rather than a mechanism: `VerifiedCryptoDataset` binds the verified crypto hash, the verified per-series summaries and the resolved operational root and is constructible only by `verified_crypto_dataset()`, which actually runs the accepted verification pass — a direct construction raises, and readiness additionally requires that the sealed evidence *covers* what the plan declares, so `dataclasses.replace()` cannot point a verified plan at another hash or summary set; and `LowerEvidenceProvider` gained a private production origin minted only by `production_lower_evidence()`, so a caller-built provider that copies a real audit next to readers of something else can never contribute to `COMPLETE`. A missing expected root is now a failure rather than a skipped check. Canonical identities are unchanged. An **operational capacity rehearsal** (measurement only, no performance result, no repo change) then drove four real units — cross-asset EURUSD H1 and M15, crypto BTCUSDT H1 and M15 with TP1/TP2/TP3 — through the real verified roots, the real production cursor, the real observation writer and the real aggregation fold: 692.75–711.99 bytes per observation row, peak RSS 99 MB throughout, 3.57–5.04 ms per candidate. Against the 272,554,584 upper bound that is 194.1 GB of NDJSON, or **≈252 GB (235 GiB) with a conservative x1.3 factor**, against **751.1 GB free** — roughly 499 GB of headroom, so the storage gate passes with the observation format unchanged. Estimated wall clock is **approximately 271–381 hours (11–16 days) single-process**, interruptible because resume is per execution unit; that is an operational planning figure, not a measured total. **At that point the 2,946-unit production replay was deliberately NOT started: it awaited one final external review of cursor correctness, plan identity, workload, readiness and resume invalidation, and no historical performance result, Signal Coverage or TP-vs-SL figure existed yet.** Zero provider requests; sealed bytes, manifests, session policy and eligibility unchanged. **A10B5 — Full Replay + Aggregation = `COMPLETE / ACCEPTED`.** The authorized production replay completed **2,886 of 2,886** declared execution units (CROSS_ASSET 870, CRYPTO 2,016) over 2022-2024 and sealed a `COMPLETE` report: `run_identity = 39241ffb95606686e0c6207f1f4a49806913ba549bde2d5abc45f0c03dd65eaf`, `report_hash = bcb7d477dd09154f94e097efc4c7cdbd0039560771fd01cec5722504a0ea8973`, 263,533,606 sealed observation rows, reconciliation **PASS** (412 of 412 equations), and `verify_full_replay_report` **PASS** re-verifying the observation shards, A10B4 checkpoints and aggregate-unit seals on disk (`OBSERVATIONS+CHECKPOINTS+UNIT_SEALS`). Finalization was a **resume, not a replay**: **2,886 reused / 0 replayed / 0 blocked / 0 tracebacks**, so every unit sealed during the multi-day run was preserved. One real defect was found and corrected at the very last gate: `_require_complete` hashed the completed unit IDs with `sorted(identifiers)` and compared that to `declared_units_digest`, which hashes the plan in `PlannedUnit.sort_key()` order -- selection before year. Because `canonical_id` carries the year as a path segment and the selection only as a trailing SHA-256, a lexicographic sort of the ID string orders year before selection, so the same 2,886 identities produced two different digests and a genuinely complete run was refused as "the completed execution units are not the declared ones". Proven forensically before any edit: the canonically ordered digest equalled the accepted `688bd11b129f80e35b41e4ed3b038f9b15f8300b4d2b4f14d3212fb02e043013` while the lexicographic one gave `c8ba854de82d7c628394b06734f06452aaa8679ed8e92f6866d1d701b1bb7d2c`, with the completed and declared **sets identical** and 0 missing seals. The accepted correction orders completed units by the same key the plan declared and hashes the identifiers exactly as the report lists them, which binds the declared set **and** that order -- strictly stronger than before, with the count, duplicate, family-count, observation-shard and reconciliation checks unchanged. `declared_units_digest` and `plan_identity` were deliberately **not** redefined, since redefining them would mutate the accepted identity of a completed multi-day run; no unit, observation, selection, dataset or source identity and no evaluation/replay/outcome version changed. Finalization SHA `832dacc530ac67a9189b1709ce804102dbb08b1f`, CI run `39355802507` **SUCCESS** on `engine` and `web`. Historical TP-vs-SL, Resolution, Expired, Ambiguous, Insufficient-Data and Signal Coverage figures now exist and are recorded in `docs/A10B5_PRODUCTION_RESULTS.md`, **reported strictly per target policy** -- crypto `risk-v0.3` TP1/TP2/TP3 and cross-asset `CROSS_ASSET_PRIMARY_TARGET` PRIMARY are never merged into one rate. **No PnL, Sharpe, expectancy, profit factor, win rate or global "VSignal accuracy" number exists or is derivable from this evidence.** **A10B6 — External Review + Acceptance = `COMPLETE / ACCEPTED`**, and with it **A10 (Historical Signal Evaluation v2) = `COMPLETE / ACCEPTED`**. The external A10B6 review accepted the sealed evidence on a read-only audit: reconciliation PASS (2,886 declared / 2,886 completed / 2,886 unique, family counts recounted from `source_units`, declared and completed digests equal and reproduced by hashing the IDs in listed order, every unit carrying a sealed observation shard, 412 of 412 equations holding, and **541 published metrics recomputed from their own counts with zero discrepancies**), reproducibility PASS, metric recomputation PASS and claim-boundary architecture PASS, with no production rerun and no evidence, runtime or version change required. The verdict was `PASS WITH DOCUMENTATION FIX`; the fixes were documentation-only and are applied — the `direction` dimension is now documented as populated over `strategy_directional` (so `candidates = 0` is structurally correct and Signal Coverage is undefined there), the packet's "degrades monotonically" claim is corrected because cross-asset PRIMARY is non-monotonic (77.34% at M15 rising to 92.39% at M30) while only crypto TP1 is monotonic, and `docs/PRODUCT_DECISION_SUPPORT_SPEC.md` §13.1 now freezes the A10B5 historical-simulated display boundary. Four open questions were decided: multiple producing SHAs are acceptable for this run with lineage recorded going forward; the transitive provider import is a non-blocking P2 not fixed here; the under-10,000 resolved-outcome threshold stays a display warning and explicitly **not** a significance claim; and XAUUSD M30/H1 remain `SEALED / REPLAY_INELIGIBLE / REPLAY_SESSION_CONTINUITY_UNVERIFIED`. **This accepts historical-simulated evidence quality and claim discipline only — not profitability, not live or forward-observed performance, and not any global "VSignal accuracy" claim, none of which exists or is derivable.** R2C and Phase 12B stay LOCKED, 2025 model performance unconsumed and the 2026 external holdout untouched. See `docs/A10B6_EXTERNAL_REVIEW_PACKET.md`, `docs/A10B5_PRODUCTION_RESULTS.md` and `docs/A10B3C_CROSS_ASSET_DATASET.md`.


**Product UI — `DONE / ACCEPTED` (D144).** The full-product UI clarity and consistency pass (**D141**), nested-navigation hardening (**D142**) and legacy-analysis presentation hardening (**D143**) were accepted as one reviewed lineage — final review PASS, **P0=0/P1=0/P2=0**, on D143 CI `35727342430` green for the exact accepted SHA `dbc7aef9e8443fbec66108222a468e306d63faf6`. Presentation only: no engine, strategy, AUTO, risk, NEWS, scanner, history, chart-review, API, BFF, historical-evaluation or research semantics changed. Both Signal AI and the legacy Analisis risk surfaces now lead with authoritative Entry, Stop Loss (SL) and one Take Profit (TP) from the existing `level === 1` target when the setup is actionable; TP2 and TP3 remain in their accepted contracts but are not displayed. See `docs/D141_PRODUCT_UI_REFINEMENT.md` and `reviews/D141_PRODUCT_UI_REVIEW_CHECKLIST.md`. The UI-refinement lineage is closed.
**The production historical dataset exists (D151): 28/28 canonical series,
8,342,336 candles, 3.1 GiB on disk, production hash
`ff6c2b59af56f795953eeaf245a0f93dcdf8a6734e8fc9354163a2cb11706df7`,
reproduced by a second provider-free verification. What does not exist yet
is any historical replay output — no `HistoricalDecisionSnapshot` replay,
no Stage A/B/C evaluation, no TP-vs-SL result, no win rate, no Signal
Coverage, no profitability and no historical performance result.
`HISTORICAL_SIMULATED` remains distinct from `FORWARD_OBSERVED`, no global
"VSignal accuracy" number exists, and A10 overall is `ACTIVE / NOT
COMPLETE`.**
Documentation only, zero runtime/dataset/provider change.
Unlocking A10 does not authorize opening any protected research
artifact. See `docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md` and
`reviews/OPTION_A_A10A_DESIGN_REVIEW_CHECKLIST.md`. **A11–A14 remain LOCKED /
FUTURE.** **D128 (operational/deployment, not a phase)** added the
supervisor Signal AI demo surface `/signal-ai` over the accepted v3
boundary, its same-origin BFF, and the Vercel deployment configuration
for `vsignal-engine`/`vsignal-web` — zero engine runtime change, zero
new version identity, A9 accepted semantics unchanged, and **A10 not
started**. It is **deployed**: the supervisor demo is live at
`https://vsignal-web.vercel.app/signal-ai` over the deployed engine
`https://vsignal-engine.vercel.app`, with `/health` and the single
non-NEWS `TREND_FOLLOWING` production smoke both passing.
`ALPHA_VANTAGE_API_KEY` is now configured and one controlled manual
`NEWS` production verification confirmed the provider is live
(`strategy_analysis.status = AVAILABLE`, `NO_FRESH_RELEVANT_NEWS`, NEWS
correctly scoreless, `AUTO` not used). See
`docs/SUPERVISOR_SIGNAL_AI_DEMO_DEPLOYMENT.md`. See
D106/D107/D108/D109/D110/D111/D112/D113/D114/D115/D116/D117/D118/D119/D120/D121/D122/D123/D124/D125/D126/D127,
`docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md`,
`docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`,
`docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`,
`docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md`,
`docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`,
`docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`, and
`docs/A9C_NEWS_RISK_ANALYSIS_V3.md`.

All predictive research remains as previously accepted: Phase 12A, Phase
12R, R2A, and R2B are all externally reviewed and **accepted**. **Phase 12B
is LOCKED / DO NOT RUN. R2C is LOCKED / DO NOT RUN** — because the
preregistered R2B gate failed, R2C is not next; any future predictive
redesign requires a separate research decision and a new externally
reviewed protocol. **2025 MODEL PERFORMANCE = UNCONSUMED. 2026 EXTERNAL
HOLDOUT = UNTOUCHED.**

Primary prompts:

- `prompts/PHASE_8_CLAUDE_PROMPT.md`
- `prompts/PHASE_8_PROTOCOL_V0_2_UNBLOCK.md`
- `prompts/R1_BASELINE_DIAGNOSIS_PROMPT.md`
- `prompts/PHASE_11_CLAUDE_PROMPT.md`
- `prompts/PHASE_11_ACCEPTANCE_CLEANUP.md`
- `prompts/PHASE_12A_CLAUDE_PROMPT.md`
- `prompts/PHASE_12R_CLAUDE_PROMPT.md`
- `prompts/PHASE_12R_ACCEPTANCE_CLEANUP.md`
- `prompts/R2A_CANDIDATE_UNIVERSE_REDESIGN_PROMPT.md`
- `prompts/R2A_BOUNDARY_HARDENING_PROMPT.md`
- `prompts/R2A_ACCEPTANCE_CLEANUP_PROMPT.md`
- `prompts/R2B_PREDICTIVE_MODEL_DEVELOPMENT_PROMPT.md`
- `prompts/R2B_CONCENTRATION_HARDENING_ACCEPTANCE_PROMPT.md`
- `prompts/RESEARCH_DECISION_CHECKPOINT_PROMPT.md`
- `prompts/CHECKPOINT_2025_WORDING_CLEANUP_PROMPT.md`
- `prompts/OPTION_A_PRODUCT_PIVOT_A0_PROMPT.md`
- `prompts/OPTION_A_A0_CONTRACT_HARDENING_PROMPT.md`
- `prompts/OPTION_A_A1A_STRUCTURED_EXPLANATION_CORE_PROMPT.md`
- `prompts/OPTION_A_A1A_EXTERNAL_REVIEW_HARDENING_PROMPT.md`
- `prompts/HISTORICAL_GUARD_SCOPE_ADAPTATION_PROMPT.md`
- `prompts/OPTION_A_A1B_GEMINI_PROVIDER_PROMPT.md`
- `prompts/OPTION_A_A1B_EXTERNAL_REVIEW_HARDENING_PROMPT.md`
- `prompts/OPTION_A_A2A_CHART_REVIEW_CORE_PROMPT.md`
- `prompts/OPTION_A_A2B_GEMINI_VISION_PROVIDER_PROMPT.md`
- `prompts/OPTION_A_A3A_DECISION_SUPPORT_ORCHESTRATION_PROMPT.md`
- `prompts/OPTION_A_A3B1_ANALYSIS_HTTP_BOUNDARY_PROMPT.md`
- `prompts/OPTION_A_A3B2_REFERENCE_QUOTE_PROMPT.md`
- `prompts/OPTION_A_A3B3_AI_HTTP_ORCHESTRATION_PROMPT.md`
- `prompts/OPTION_A_A4_PRODUCT_FRONTEND_PROMPT.md`

Product-track protocol / evidence: `docs/PRODUCT_DECISION_SUPPORT_SPEC.md`,
`docs/PRODUCT_ARCHITECTURE.md`, `docs/AI_EXPLANATION_CONTRACT.md`,
`docs/PRODUCT_UX_CONTENT_GUIDE.md` (A0, `DONE / ACCEPTED`);
`docs/A1_STRUCTURED_AI_EXPLANATION.md` +
`services/engine/app/explanations/` core (A1A, `DONE / ACCEPTED`);
`docs/A1B_GEMINI_PROVIDER.md` +
`services/engine/app/explanations/gemini*.py` (A1B, `DONE / ACCEPTED`);
`docs/A2_CHART_REVIEW.md` +
`services/engine/app/chart_review/` (A2A, `DONE / ACCEPTED`);
`docs/A2B_GEMINI_VISION_PROVIDER.md` +
`services/engine/app/chart_review/gemini*.py` (A2B, `DONE / ACCEPTED`);
`docs/A3_DECISION_SUPPORT_API.md` +
`services/engine/app/analysis/` (A3A, `DONE / ACCEPTED`) +
`services/engine/app/api/analysis*.py` (A3B1, `DONE / ACCEPTED`);
`docs/A3B2_REFERENCE_QUOTE.md` +
`services/engine/app/reference_quotes/` (A3B2, `DONE / ACCEPTED`,
D91); `docs/A3B3_AI_HTTP_ORCHESTRATION.md` +
`services/engine/app/api/ai_models.py`/`ai_dependencies.py`/
`ai_service.py`/`chart_upload.py`/`errors.py`/`explanations.py`/
`chart_review.py` (A3B3, `DONE / ACCEPTED`, D93); decision basis:
`docs/RESEARCH_DECISION_CHECKPOINT.md`.

Protocol / evidence: `services/engine/research/ml_model/` +
`docs/ML_MODEL_DEVELOPMENT_RESULTS.md` (Phase 12A, accepted);
`services/engine/research/ml_economic_target/` + `docs/ML_ECONOMIC_TARGET_RESEARCH.md`
(Phase 12R, accepted); `services/engine/research/r2_dataset/` +
`docs/R2_CANDIDATE_UNIVERSE_SPEC.md` (R2A, accepted); the newer
`services/engine/research/r2_model/` + `docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md`
(R2B).

## Status

- Phase 0–8 — **DONE** (accepted). `baseline-eval-v0.2` externally reviewed
  and accepted as a valid **`NOT_SUPPORTED`** result.
- Research Interlude R1 — **DONE** (accepted). External review decision:
  **`ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`**.
- Phase 9 (LLM Explanation) — **DEFERRED**, not implemented.
- Phase 10 (Chart Vision) — **DEFERRED**, not implemented.
- Phase 11 — **DONE / ACCEPTED** — externally reviewed, incl. the
  acceptance-cleanup pass (test-count documentation, explicit model-input
  contract, an explicit loader helper), with no dataset rebuild and no
  evidence change.
- Phase 12A — **DONE / ACCEPTED** — externally reviewed and accepted as a
  valid negative result: **`NOT_SUPPORTED_FOR_INTERNAL_TEST`**.
- Phase 12R — **DONE / ACCEPTED** — externally reviewed and accepted as a
  valid negative result: **`NOT_SUPPORTED_FOR_INTERNAL_TEST`**. A
  separately-versioned target/objective redesign (train directly on
  realized TP1 BASE net R instead of the binary TP1-success label), not an
  independent validation of Phase 12A.
- Phase 12B — **LOCKED / DO NOT RUN** — the one-shot 2025 `INTERNAL_TEST`
  has **not** been read.
- R2A — Independent Full-Market Direction Dataset — **DONE / ACCEPTED**.
  An independent candidate universe (every closed, feature-ready candle in
  2022–2024 is a prediction opportunity; `trend-baseline-v0.1`/`risk-v0.1`
  never gate inclusion) and a new first-touch ±1.0 ATR direction label
  (`BUY`/`SELL`/`NO_TRADE`/`UNAVAILABLE`). Real build completed and
  hardened (2025-boundary-integrity fix); externally reviewed and accepted.
  **No model trained.** Frozen, accepted dataset:
  `vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`.
- R2B — Full-Market Predictive Model Development — **DONE / ACCEPTED**.
  Multinomial Logistic Regression + XGBoost multiclass trained over the
  accepted R2A WF1/WF2 development folds; frozen directional-margin
  abstention policies (`TOP_05`/`TOP_10`/`TOP_20`/`TOP_30`). Preferred:
  `XGBOOST_MULTICLASS`/`R2_XGB_D3_LR005`/`TOP_10`. Predicted-side
  concentration diagnostic (`by_predicted_side`, `>70%` warning threshold)
  is complete: WF1 BUY≈37.73%/SELL≈62.27%, WF2 BUY≈37.26%/SELL≈62.74%,
  no warning triggered in either fold. Real development disposition:
  **`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`** (gate A✓ B✓ C✗ D✓ E✓ F✓; WF1's
  Wilson 95% lower bound remains below 50%). NO_TRADE recall = 0 for the
  preferred model. No profitability claim; no economic strategy optimized;
  no model trained on 2025.
- R2C — **LOCKED / DO NOT RUN**. Per the frozen stop rule: do not open 2025;
  do not start R2C; do not add another model family; do not retune the
  label/features/policies on the same development history merely to search
  for a passing result.
- Research Decision Checkpoint — **externally accepted**
  (`docs/RESEARCH_DECISION_CHECKPOINT.md`). Recommended: Primary Option A
  (product pivot toward AI-assisted decision support), Secondary Option C
  (pause predictive research); Option B only under a genuinely new,
  preregistered, externally reviewed hypothesis.
- **A0 — Decision-Support Product Specification** (`decision-support-v0.1`)
  — **DONE / ACCEPTED**. Repositions VSignal as an AI-assisted trading
  decision-support product rather than a validated autonomous predictor.
  Documentation only: no frontend, no LLM provider integration, no DB
  migration. Hardened and accepted per external review: client-supplied
  JSON can never become authoritative (A1 Explanation consumes a
  server-owned `AnalysisContext`, no public `/explanations` endpoint in
  A1); the system Risk Scenario requires an explicit authoritative
  reference entry passed to `risk-v0.1` — never a silent
  candle-close/next-bar-open/AI/client-price substitution — and is
  optional/statused (`UNAVAILABLE_NO_REFERENCE_ENTRY`) without blocking
  Technical Analysis; A1's strict numeric grounding is kept separate from
  A2 Chart Review's labeled, non-authoritative, reconciled image numbers;
  the UX "jaminan/pasti" rule bars only affirmative/promotional use, not
  the mandatory negative disclosures; `quality_reasons` is "Quality Notes,"
  distinct from actual risk-scenario "Invalidation Conditions." See
  `docs/PRODUCT_DECISION_SUPPORT_SPEC.md`, `docs/PRODUCT_ARCHITECTURE.md`,
  `docs/AI_EXPLANATION_CONTRACT.md`, `docs/PRODUCT_UX_CONTENT_GUIDE.md`.
- **A1 — Structured AI Explanation (was Phase 9) — DONE / ACCEPTED.**
  - **A1A — Structured AI Explanation Core — DONE / ACCEPTED.** Provider-neutral
    explanation domain/service: `services/engine/app/explanations/` builds a
    server-owned `AnalysisContext` (never client-authored), an explicit
    deterministic fact catalog, a deterministic `ExplanationProviderRequest`,
    a strict `extra=forbid` raw output schema, fact-reference + numeric
    grounding checks (identifier false-positives like `EMA20`/`M15`/
    `risk-v0.1` excluded; unsupported percent conversion rejected), a
    deterministic unsupported-claim policy, and a bounded timeout/retry
    (`MAX_ATTEMPTS=2`, `TIMEOUT_SECONDS=15.0`) service producing
    `AVAILABLE`/`UNAVAILABLE`/`TIMEOUT`/`INVALID_RESPONSE`/
    `GROUNDING_FAILURE`/`PROVIDER_ERROR`. No public endpoint; no research
    import (guarded by a structural test); no DB migration; no frontend.
    See `docs/A1_STRUCTURED_AI_EXPLANATION.md`. **Timeout-policy hardening
    (D74):** `TIMEOUT_SECONDS` was raised from `10.0` to `15.0` (`MAX_
    ATTEMPTS` unchanged at `2`) after a controlled A1B live-latency
    diagnostic — real `GeminiExplanationProvider`, one real Gemini request,
    the existing synthetic smoke `AnalysisContext`, no live Binance —
    observed a valid `AVAILABLE` response at `10.947s` elapsed, above the
    old per-attempt budget. **Compatibility fix (D69):**
    six pre-existing Phase 8/R1/11/12A/12R/R2A/R2B "production unchanged
    since my baseline" guards diffed the whole `services/engine/app` tree
    and so incorrectly treated `app/explanations/`'s mere existence as a
    leakage-critical violation; narrowed to an explicit frozen legacy-path
    allowlist (verified byte-identical across all six historical
    baselines), protecting the actual frozen engines while no longer
    blocking new, separately reviewed product-track packages. No baseline
    SHA moved; no research evidence touched. **External review hardening
    (D70):** exact UTC enforcement (`utcoffset() == timedelta(0)`, not
    merely timezone-aware) on every context/provenance timestamp; risk
    alignment now also validates `candidate_direction`/`risk_version` even
    when `entry is None`; every evidence statement requires >=1 fact
    reference and `contradicting_evidence` requires >=1 item;
    `ExplanationProvenance` preserves the authoritative
    `market_data_provider`; an unexpected ordinary provider exception
    safely becomes `PROVIDER_ERROR`; retry configuration is fail-fast
    validated (`timeout_seconds > 0`, `max_attempts >= 1`); numeric
    grounding now covers scientific notation; the unsupported-claim checker
    is negation-aware. 96 core tests, fully offline. **Externally accepted.**
  - **A1B — Gemini Explanation Provider Adapter — DONE / ACCEPTED.** Concrete
    `ExplanationProvider` for Google Gemini
    (`gemini-3.8-flash`/`google-genai==2.23.0`/Interactions API,
    `client.aio.interactions.create`) behind the unchanged A1A core:
    `services/engine/app/explanations/gemini.py`/`gemini_config.py`/
    `gemini_prompt.py`. Every call stateless (`store=false`), no
    tools/grounding, native structured JSON output via
    `ProviderExplanationOutput.model_json_schema()`, sanitized status-mapped
    error handling against the REAL translated `google.genai._gaos.lib.
    compat_errors` exception surface (408/429/5xx/`APITimeoutError`/
    `APIConnectionError` retryable; 400/401/403/404/409/422 non-retryable),
    `GEMINI_API_KEY` via `SecretStr` (never logged/exposed). **External
    review hardening:** the adapter previously caught the wrong exception
    types (a raw `GenAiError`/`httpx` error the real SDK never actually lets
    reach it) and `HttpRetryOptions(attempts=1)` did not truly disable SDK
    retries for the Interactions bridge (a verified `google-genai==2.23.0`
    defect coerces `attempts=0` -> `1` at client construction); both fixed —
    a post-construction correction now makes the Interactions bridge's
    resolved `max_retries == 0`, verified against the real pinned SDK via
    `httpx.MockTransport`, so A1A remains the sole retry owner. A real live
    smoke afterward reached Gemini but failed with `GROUNDING_FAILURE` /
    "unsupported numeric claim"; a local (no-live-call) diagnostic plus one
    externally-run confirmatory call determined the cause was Gemini's own
    prose rescaling a supplied number (e.g. into a percentage), not a
    `grounding.py`/`facts.py` defect — the fact catalog's zero
    `unit="percent"` facts is intentional, accepted A1A contract state
    (`test_unsupported_percent_conversion_rejected`), left untouched.
    `GEMINI_SYSTEM_INSTRUCTION` now mechanically forbids numeric-
    representation transformation (no rescale/round/convert/normalize/
    unit-change/fraction-to-percent; no `%` suffix without a matching
    `unit="percent"` fact; `EMA20`/`RSI14`/`M15`/`H1`/`H4` kept as
    identifiers; `signal_strength` declared a non-percent score; omit a
    number rather than transform it). 69 A1B tests (165 total in the
    package), fully offline via fake-client doubles, a real
    `genai.Client`/`AsyncClient` against a mock transport, and static
    instruction-content assertions — no key, no network call in CI.
    **Timeout-policy hardening (D74):** `TIMEOUT_SECONDS` raised from
    `10.0` to `15.0` (`MAX_ATTEMPTS` unchanged at `2`) after a controlled
    live-latency diagnostic observed a valid `AVAILABLE` response at
    `10.947s` elapsed.
    **Accepted (D75)** on the following real-provider evidence: a
    controlled real Gemini request reached `provider=GEMINI`,
    `model=gemini-3.8-flash`, `FINAL_STATUS=AVAILABLE`, `10947.2ms`
    elapsed, `token_usage=2434`, completing A1A's full schema/grounding/
    claims validation end-to-end; separately, production/default smoke has
    also observed `TIMEOUT`, a Gemini high-demand HTTP `500` was observed,
    and a controlled single-request diagnostic observed
    `FINAL_STATUS=PROVIDER_ERROR` /
    `SANITIZED_PROVIDER_ERROR="gemini transient server error (500)"` — in
    every failure case the adapter surfaced the failure safely (sanitized,
    no raw Gemini payload/API key exposed) without breaking deterministic
    analysis. **This acceptance is of A1B's integration correctness and
    graceful-failure behavior — not a claim of 100% Gemini availability; a
    Gemini-side availability SLA is explicitly not required for, and is not
    established by, this acceptance** (see D75). `scripts/
    smoke_gemini_explanation.py` (sanitized — never prints raw
    `failure_detail`) remains the gated manual live-smoke procedure. No
    public endpoint; no frontend; no DB migration; no auth. See
    `docs/A1B_GEMINI_PROVIDER.md`.
- **A2 — AI Chart Review / Vision (was Phase 10) — DONE / ACCEPTED (D82).**
  Reopens the old deferred Chart Vision phase under the accepted "AI Chart
  Review" positioning (never "AI Prediction"/"AI Confidence"/"Guaranteed
  Signal"). Split into two reviewed slices, both now accepted: **A2A**
  (provider-neutral Chart Review domain + deterministic reconciliation
  core, `DONE / ACCEPTED`, D79) and **A2B** (concrete Gemini multimodal
  adapter + real vision smoke, `DONE / ACCEPTED`, D82 — accepted on
  successful real-image Gemini Vision evidence obtained after the D80
  implementation and D81 external-review hardening pass).
  - **A2A — Provider-Neutral Chart Review Core — DONE / ACCEPTED (D79).**
    `services/engine/app/chart_review/`: server-owned `ChartReviewContext`
    (never client-authored) built only from trusted `app.market_data`/
    `app.features`/`app.signals` objects, with exact symbol/timeframe/
    analysis-open-time/feature-version alignment and UTC-only timestamp
    validation. Every image-derived value is wrapped in a generic
    `ImageObservation[T]` whose `source="IMAGE_EXTRACTION"`/
    `authoritative=False` are fixed `Literal`s — pydantic mechanically
    rejects any attempt to set `authoritative=True`. The strict
    `extra=forbid` `ChartReading` provider-output schema never decides
    final reconciliation status and has no field for confidence/
    probability/win-rate/predicted-price. Deterministic,
    precedence-ordered reconciliation (`UNREADABLE_CHART` >
    `MISSING_CONTEXT` > `SYMBOL_MISMATCH` > `TIMEFRAME_MISMATCH` >
    `STALE_CHART` > `DATA_CONFLICT` > `MATCH`) with frozen v0.1 rules —
    `STALE_AFTER_BARS=2` (strict `<`, exact boundary not stale) and
    `CURRENT_PRICE_CONFLICT_ATR_MULTIPLIER=1.0` (strict `>`, exactly 1.0
    ATR not a conflict, comparison unavailable rather than guessed when no
    exact-timestamp authoritative candle or ATR exists). `ChartReviewResult`
    keeps `authoritative_market_snapshot` (populated on every result,
    including failures) and `ai_chart_reading` (populated only on
    `AVAILABLE`) structurally separate — never flattened. Frozen image
    validation (`image/png`/`image/jpeg`/`image/webp`,
    `MAX_CHART_IMAGE_BYTES=8 MiB`, SHA-256 digest, no raw bytes ever in
    repr/error/provenance) and a narrow prohibited-claims check (self-
    contained, not imported from A1). Frozen offline-core policy
    `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0` (A2B revises only on real
    vision-latency evidence). No Gemini SDK, no live vision call, no
    public upload endpoint, no research import. **External-review
    hardening:** the provider request originally carried only image
    metadata, leaving a future A2B adapter with no actual image to send —
    fixed by introducing an ephemeral `ChartImagePayload` (bytes hidden
    from `repr()`/`str()` via a dataclass `field(repr=False)`, passed to
    `provider.generate(request, payload)` as a second argument, never
    merged into the byte-free pydantic request); `visible_timestamp` now
    rejects a naive/non-UTC datetime at schema-validation time and an
    absent timestamp is `MISSING_CONTEXT` (was incorrectly `MATCH`);
    `failure_detail` is now a fixed sanitized `Literal` set — never
    `str(exc)`/raw validation input/raw claims text; `feature_version`/
    `strategy_version` must equal the canonical `app.features`/
    `app.signals` production constants, not merely agree with each other;
    literal screenshot `annotations`/`visible_indicators` are no longer
    scanned for prohibited phrases (they are image/user content, not a
    VSignal claim), while provider-authored `trend_structure` still is;
    `ImageObservation` now forbids extra fields and `ChartReviewResult`
    mechanically enforces its `AVAILABLE`/non-`AVAILABLE` status
    invariants. **Second external-review hardening pass:** direct
    `ChartImagePayload(mime_type=..., data=...)` construction could
    previously bypass validation by supplying a mismatched `envelope` —
    fixed by making `envelope` a derived, non-constructor field
    (`field(init=False)`, always computed from the payload's own actual
    bytes in `__post_init__`), so a metadata/data mismatch is now
    impossible by construction; `build_chart_review_context()` now
    requires the selected symbol/timeframe to be exactly the canonical
    product universe (`app.market_data.symbols.SUPPORTED_SYMBOLS`/
    `TIMEFRAME_SECONDS`), never silently normalized, closing a path where
    an unsupported timeframe could otherwise reach `reconcile()`'s
    `TIMEFRAME_SECONDS[...]` lookup and `KeyError`; the current-price
    comparison now surfaces a dedicated `CHART_PRICE_COMPARISON_
    UNAVAILABLE` warning (no new classification) whenever it cannot be
    safely executed (no exact reference candle, no valid ATR), rather than
    silently returning `MATCH` with no warning at all — a `MATCH` carrying
    this warning means no conflict was *detected*, not that current price
    was *verified*. 149 tests, fully offline (was 96, +31 round 1, +22
    round 2). **Accepted (D79)** after two external-review hardening
    rounds, on the strength of the guarantees above — the provider-neutral
    domain, the privacy boundary, non-authoritative image semantics,
    deterministic reconciliation, and safe failure behavior. **This
    acceptance does not prove Gemini Vision correctness, real screenshot
    extraction accuracy, real-provider latency/reliability, public upload
    security, or multi-user isolation** — those remain A2B/A3/A7
    responsibilities. See `docs/A2_CHART_REVIEW.md`.
  - **A2B — Gemini Chart Vision Provider Adapter — DONE / ACCEPTED
    (D82).**
    `services/engine/app/chart_review/gemini.py`/`gemini_config.py`/
    `gemini_prompt.py`: concrete `ChartVisionProvider` for Google Gemini
    (`gemini-3.8-flash`/`google-genai==2.23.0`'s Interactions API,
    `client.aio.interactions.create`) behind the unchanged A2A core — no
    accepted A2A file was modified to build it. Every call is stateless
    (`store=false`), no tools/grounding, no `previous_interaction_id`; the
    image travels **inline as base64** (no Files API, no GCS, no URL) in a
    frozen text-then-image content list, with `resolution="high"`; native
    structured JSON output via `ChartReading.model_json_schema()` directly
    (no translation layer needed), still fully validated/reconciled by
    `ChartReviewService` afterward — the adapter never reconciles, never
    sets `authoritative=true`; SDK-level retries independently disabled
    and verified `max_retries==0` against the real pinned SDK (same
    verified `attempts=0->1` coercion defect as A1B's D72, re-applied
    independently, not shared code) so `ChartReviewService` remains the
    sole retry owner; sanitized status-mapped error handling against the
    real translated `compat_errors` exception surface (408/429/5xx/
    `APITimeoutError`/`APIConnectionError` retryable; 400/401/403/404/
    409/422 non-retryable); `GEMINI_API_KEY` (same env-var name as A1B,
    independent settings class, no shared code) via `SecretStr`, never
    logged/exposed. A2A's frozen `MAX_ATTEMPTS=1`/`TIMEOUT_SECONDS=20.0`
    deliberately **not** revised — real A2B latency evidence must come
    first. **Hardened after external review (D81):** structured output now
    uses `build_gemini_chart_response_schema()` — a sanitized derivative of
    `ChartReading.model_json_schema()` with provider-unsupported keywords
    (`const`/`default`/`pattern`) recursively stripped, never the raw
    schema, and never a modified `ChartReading`; the base64 image string is
    wrapped in `_SensitiveBase64` so `repr()` never exposes it while the
    real transmitted bytes are unchanged (proven against a real
    `genai.Client` + `httpx.MockTransport` request body, not just fakes).
    262 tests in the package (was 239 pre-hardening), fully offline via
    both fake-client doubles and a real `genai.Client`/`AsyncClient`
    against a mock transport — no key, no network call in CI. A gated
    `scripts/smoke_gemini_chart_review.py` (prepared only — sanitized,
    never prints API key/raw image/base64/raw SDK exception/full
    response) was not executed during D80/D81. It wraps the real provider
    in a diagnostic-only `_TokenUsageCapturingProvider` (script-local, no
    A2A change) so the smoke can print the real `TOKEN_USAGE` instead of a
    placeholder, and its synthetic candle duration follows the selected
    M15/H1/H4 timeframe instead of always assuming H1. No public endpoint;
    no frontend; no DB migration; no auth.
    **Accepted (D82) on real-image Gemini Vision evidence:** after the
    D80 implementation and D81 hardening pass, external review accepted
    A2B following one successful real-image run through the actual
    Interactions API — a runtime-only `timeout_seconds=60.0`/
    `max_attempts=1`/SDK-retries=0 diagnostic (no production constant
    changed) against a real BTC chart screenshot returned `STATUS:
    AVAILABLE`/`LIVE_SMOKE = PASS`/`PROVIDER: GEMINI`/`MODEL:
    gemini-3.8-flash`/`TOKEN_USAGE: 1774` at `15513.2ms` — below the
    frozen 20-second production `TIMEOUT_SECONDS`, which was **not**
    changed on the strength of this one sample.
    `CLASSIFICATION: MISSING_CONTEXT` is expected, not a failure, since
    the smoke's authoritative backend context is synthetic. Two earlier
    real-image probes (against `timeout_seconds=20.0` and `30.0`) had
    returned `STATUS: TIMEOUT`, but a subsequent text-only control
    returned a `RateLimitError` and Google AI Studio independently showed
    the project's Free Tier quota (`RPM 5`/`RPD 20`) was exceeded — those
    two timeouts are recorded as quota exhaustion during repeated
    development probing, **not** as vision-adapter defects or as grounds
    to raise the production timeout; **production launch must not rely on
    this Free Tier quota.** The successful run's extraction returned
    `READABLE: True` and a correct `visible_timeframe`, with
    `visible_symbol`/`visible_timestamp`/`visible_current_price` all
    absent — each consistent with the frozen non-guessing contract (no
    clear authoritative symbol label, no safely-UTC timestamp visible) or
    recorded as an A2B extraction-quality backlog item (a visible
    current-price marker was not extracted) rather than an adapter defect
    — not tuned from this single sample; multi-screenshot
    extraction-quality evaluation is deferred to UAT. See D82 and
    `docs/A2B_GEMINI_VISION_PROVIDER.md`.
- **A3 (Decision-Support API Orchestration) — ACTIVE.** Per D75, A3 must:
  expose deterministic analysis independently of AI availability;
  gracefully represent AI explanation as temporarily unavailable rather
  than blocking on it; never expose raw internal `failure_detail`/
  `ProviderError` text to public clients. Unlocked by A2's full acceptance
  (D82). Split into two reviewed slices:
  - **A3A — Decision-Support Analysis Orchestration Core — DONE /
    ACCEPTED (D85).** `services/engine/app/analysis/`: `build_analysis_snapshot()`
    composes the unmodified `app.features.calculate_features()` ->
    `app.signals.evaluate_signal()` -> optional `app.risk.evaluate_risk()`
    pipeline into one deterministic `DecisionSupportAnalysis`
    (`decision-support-analysis-v0.1`) — `market_overview` +
    `technical_analysis` + an optional/statused `risk_scenario` +
    explicit `versions`, matching the `GET /api/v1/analysis/{symbol}`
    shape `docs/PRODUCT_ARCHITECTURE.md` §7 already proposed. No HTTP
    parser, no Pydantic request DTO, no network access, no AI provider
    call anywhere in the package — `symbol`/`timeframe`/the latest closed
    candle/`market_data_as_of` are all derived from the trusted candle
    sequence itself, never separately supplied. A small frozen
    `ReferenceQuote` (`symbol`/`price`/`source`/`as_of`, validated finite/
    positive/canonical-symbol/exact-UTC) is the only optional trusted
    input beyond the candles; when absent, `risk_scenario.status =
    UNAVAILABLE_NO_REFERENCE_ENTRY` and `candle.close`/a next-bar open/an
    image-extracted or user-entered price is never silently substituted
    as the reference entry. `AnalysisBuildResult` retains the exact
    candle/features/signal/risk-decision A3A used and exposes
    `build_analysis_context()`/`build_chart_review_context()`, which call
    A1's/A2's own accepted canonical builders — never a hand-constructed
    lookalike dictionary. `TechnicalAnalysis.technical_bias`/
    `quality_notes` rename (never recompute)
    `SignalDecision.direction`/`quality_reasons`; `signal_strength` is
    never labeled confidence/win_probability/profit_probability, and
    `SignalDecision.confidence` (always `None`) is never surfaced. Five
    stable sanitized error codes
    (`EMPTY_MARKET_DATA`/`INVALID_MARKET_DATA`/
    `INSUFFICIENT_FEATURE_HISTORY`/`MISALIGNED_ANALYSIS_INPUT`/
    `INVALID_REFERENCE_QUOTE`), no HTTP status assigned (deferred to
    A3B). No public endpoint; `app/main.py` unchanged; no accepted A1/A2
    file modified. **Hardened after external review (D84):** every
    candle's `open_time`/`close_time`/`fetched_at` is now mechanically
    required to be exact, timezone-aware UTC before a snapshot builds
    (`INVALID_MARKET_DATA` otherwise), guaranteeing A1's/A2's own context
    builders cannot later fail on timezone validity;
    `build_chart_review_context()` no longer accepts a caller-supplied
    `recent_candles` override at all (only a size-limiting
    `max_recent_bars`); a new stable
    `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` error (raised only
    by `build_analysis_context()`, never affecting the deterministic
    snapshot) guards against A1 v0.1 misreporting
    `UNAVAILABLE_NO_REFERENCE_ENTRY` for a directional, quote-evaluated
    risk state — defense-in-depth, since this combination is not
    reachable through the current `risk-v0.1` implementation, and
    `app/explanations/` was not modified; and the persistence structural
    guard now checks full module paths instead of a collapsed root that
    could never have caught a real `app.persistence` import. 65 offline
    tests (45 pre-hardening, +20), exercising the real
    `calculate_features`/`evaluate_signal`/`evaluate_risk` engines
    end-to-end over synthetic candle sequences — no live Binance/Gemini
    request, no `GEMINI_API_KEY` dependency, no FastAPI/`google-genai`/
    `app.persistence` import anywhere in the package (structurally
    guarded). **Accepted (D85)** after the D83 implementation and D84
    hardening — proves one deterministic decision-support analysis
    composition reusing (never duplicating) the accepted feature/signal/
    risk engines, a Technical Bias that stays deterministic rather than a
    predictive confidence, a risk scenario that never silently invents a
    reference entry, server-owned A1/A2 contexts buildable from trusted
    analysis state, exact-UTC enforcement before snapshot creation, zero
    Gemini dependency, no client-authored authoritative fact, and no
    public route or persistence dependency in this slice. **This
    acceptance does not prove public HTTP security, public upload
    security, auth/session behavior, rate limiting, live quote freshness
    policy, HTTP error mapping, Gemini graceful-degradation behavior at
    the public API boundary, production deployment, HTTPS, multi-user
    isolation, or concurrency/load readiness** — those remain A3B/A4-A7
    responsibilities. See D83/D84/D85 and `docs/A3_DECISION_SUPPORT_API.md`.
  - **A3B — Public FastAPI Boundary + AI/Chart-Review HTTP Orchestration
    — DONE / ACCEPTED (D93).** Unlocked by A3A's full acceptance (D85).
    Split into three slices for implementation discipline, all now
    accepted:
    - **A3B1 — Deterministic Analysis HTTP Boundary — DONE / ACCEPTED
      (D88).** `GET /api/v1/analysis/{symbol}?timeframe=...`
      (`services/engine/app/api/analysis.py`/`analysis_service.py`,
      registered in `app/main.py`). Only `symbol`/`timeframe` are
      accepted from the client — no candle/price/indicator/technical
      score/signal strength/Technical Bias/risk entry/version can be
      submitted and trusted. `AnalysisHttpService` fetches server-owned,
      authoritative candles via the existing, reused
      `app.market_data.service.MarketDataService`/
      `app.api.market_data.get_service` dependency (no second
      `BinanceSpotProvider`/`httpx.Client`), using one injectable clock
      dependency (production default `datetime.now(tz=UTC)`) to compute
      a `[reference_time - (ANALYSIS_HISTORY_BARS=140 + margin)*interval,
      reference_time)` acquisition window from
      `app.market_data.symbols.TIMEFRAME_SECONDS` — then passes whatever
      closed candles come back straight into the unmodified
      `app.analysis.build_analysis_snapshot(candles,
      reference_quote=None)`. No concrete `ReferenceQuote` source exists
      yet, so every response's `risk_scenario.status` is
      `UNAVAILABLE_NO_REFERENCE_ENTRY`, with `candle.close` never
      promoted into `reference_entry`. The response model is the actual
      `DecisionSupportAnalysis`, never a lookalike dict; `signal_strength`
      is never renamed to confidence/probability/win_rate. A3A's stable
      error codes map to sanitized HTTP statuses
      (`EMPTY_MARKET_DATA`/`INSUFFICIENT_FEATURE_HISTORY` -> 503,
      `INVALID_MARKET_DATA` -> 502, `MISALIGNED_ANALYSIS_INPUT` -> 500;
      `INVALID_REFERENCE_QUOTE`/
      `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` mapped safely
      though not reachable in this slice), and any unexpected exception
      returns a generic sanitized `500` — never `repr()`/a traceback/a
      secret. 36 offline tests
      (`services/engine/tests/api/test_analysis.py`), every one
      overriding the market-data and clock dependencies — no live
      Binance/Gemini request, no AI provider referenced, no persistence
      write, no auth. No accepted A1/A2/A3A/frozen-engine file modified.
      **Historical-guard side effect resolved (D87):** the required
      `app/main.py`/`app/api` change originally tripped six pre-existing
      historical "production code unchanged since my baseline" guards
      (11 test functions across
      `baseline_diagnosis`/`ml_dataset`/`ml_economic_target`/`ml_model`/
      `r2_dataset`/`r2_model`), since those guards listed the *whole*
      `app/api` directory and `app/main.py` as frozen legacy production
      paths against a pre-Option-A baseline SHA. D87 mechanically
      verified, across all six baselines, that only
      `app/api/__init__.py`/`app/api/market_data.py` ever existed under
      that directory, narrowed the frozen allowlist to exactly those two
      files, and removed `app/main.py` entirely (router
      composition, not a research-relevant engine) — without moving any
      baseline SHA, touching any accepted research evidence, or changing
      any leakage-gate logic/item/criticality. Full suite is green.
      **Accepted (D88)** after the D86 implementation and D87
      compatibility fix — proves a working, trust-boundary-correct,
      deterministic public HTTP endpoint with zero AI/persistence/auth
      dependency, coexisting with historical research integrity guards.
      **This acceptance does not prove a live/current authoritative
      `ReferenceQuote`, reference-quote freshness, a live Risk Scenario
      entry, AI Explanation HTTP orchestration, chart-upload HTTP
      security, auth/session, multi-user isolation, persistence/history,
      rate limiting, production HTTPS/deployment, or load/concurrency
      readiness** — those remain A3B2/A3B3/A4-A7 responsibilities. See
      D86/D87/D88 and `docs/A3_DECISION_SUPPORT_API.md`.
    - **A3B2 — Concrete Authoritative `ReferenceQuote` Integration —
      DONE / ACCEPTED (D91).** Unlocked by A3B1's full acceptance
      (D88). New sibling package
      `services/engine/app/reference_quotes/` (`app/market_data/`,
      including `app/api/market_data.py`, untouched) fetches Binance
      Spot's public `GET /api/v3/trades?symbol=<canonical>&limit=1` (no
      API key, reusing `settings.binance_base_url`) and strictly parses
      the latest executed trade into a `QuoteObservation`.
      `ReferenceQuoteService.fetch_reference_quote()` never raises: it
      checks freshness (`REFERENCE_QUOTE_MAX_AGE_SECONDS = 30`,
      `REFERENCE_QUOTE_MAX_FUTURE_SKEW_SECONDS = 5`, both boundaries
      inclusive, using the same injectable clock A3B1 already uses) and
      builds the accepted A3A `ReferenceQuote` via
      `build_reference_quote()` on success, or degrades to `None` on
      any provider/freshness failure — reproducing A3B1's existing
      `UNAVAILABLE_NO_REFERENCE_ENTRY` behavior exactly, never
      substituting `candle.close`. A valid, fresh quote instead yields
      `risk_scenario.status = AVAILABLE` with `reference_entry` the
      real last-trade price and `entry_source =
      BINANCE_SPOT_LAST_TRADE`, kept structurally and semantically
      separate from `analysis_price` (the closed-candle close).
      `AnalysisHttpService.build_analysis()` validates the canonical
      symbol before any quote network request, so an invalid symbol
      never causes Binance quote traffic. A new `get_quote_service`
      FastAPI dependency in `app/api/analysis.py` mirrors the existing
      market-data dependency's construct/yield/close lifecycle; the
      frozen legacy `app/api/market_data.py` is not modified. 59 new
      offline tests in `tests/reference_quotes/` plus 12 new tests in
      `tests/api/test_analysis.py` (48 total, 36 pre-existing A3B1
      tests unchanged) — every `TestClient` test overrides
      `get_quote_service` by default
      (`StubQuoteService(result=None)`), with a dedicated structural
      test proving the focused suite cannot reach the real Binance base
      URL; concrete provider tests use `httpx.MockTransport`
      exclusively. No live Binance/Gemini request during
      implementation or testing. See D89 and
      `docs/A3B2_REFERENCE_QUOTE.md`. **External-review hardening
      (D90):** external review found the provider-neutral
      `observation.symbol` was trusted without being mechanically
      checked against the requested canonical symbol — a
      provider-neutral quote source that (accidentally or maliciously)
      returned an observation for a different, individually supported
      symbol would previously reach A3A and trip its own
      `MISALIGNED_ANALYSIS_INPUT` guard, turning a quote-provider fault
      into a full HTTP `500` rather than degrading only Risk Scenario.
      Fixed: `ReferenceQuoteService.fetch_reference_quote()` now
      canonicalizes the requested symbol via the reused
      `validate_symbol()` *before* calling the provider (so an
      unsupported symbol causes zero provider calls) and requires
      `observation.symbol` to exactly equal that canonical symbol,
      degrading a mismatch to `None` exactly like any other provider
      fault — never reaching A3A. Also fixed: two provider-layer error
      messages (`_parse_price`/`_parse_trade_time` in
      `app/reference_quotes/binance.py`) previously echoed the raw
      malformed field value; both are now fixed, sanitized diagnostic
      strings. 68 offline `tests/reference_quotes/` tests (was 59, +9)
      and 49 `tests/api/test_analysis.py` tests (was 48, +1, including
      an HTTP-level invariant proving a wrong-symbol quote still yields
      HTTP `200` with `risk_scenario.status =
      UNAVAILABLE_NO_REFERENCE_ENTRY`, never `MISALIGNED_ANALYSIS_INPUT`
      or `500`). No executable change to `app/api/analysis.py`/
      `analysis_service.py` was needed. **Accepted (D91)** after the D89
      implementation and D90 external-review hardening, plus one
      controlled live-provider smoke run at the unchanged final HEAD
      (`252b80779f0fc6ba1fcd7f1be45cd7a45e829e41`): a single real
      `GET /api/v3/trades?symbol=BTCUSDT&limit=1` request through the
      actual `BinanceReferenceQuoteProvider`/`settings.binance_base_url`
      returned `LIVE_QUOTE_SMOKE = PASS` — a real executed-trade
      observation (`OBSERVATION_SYMBOL = BTCUSDT`, `SOURCE =
      BINANCE_SPOT_LAST_TRADE`, a finite positive `PRICE`, an exact-UTC
      `AS_OF`, `AGE_SECONDS ≈ 0.86`) that the unmodified
      `ReferenceQuoteService` (fed the already-fetched observation
      through a local in-memory stub, causing no second request) built
      into a valid `ReferenceQuote`, confirming the concrete adapter and
      service contract hold against a genuine Binance Spot response,
      not only mocked ones. No retry, no Binance klines/Gemini request,
      no repository modification occurred during that smoke; it was not
      repeated for this closeout. See D91.
    - **A3B3 — AI Explanation + Chart Review HTTP Orchestration —
      DONE / ACCEPTED (D93).** Unlocked by
      A3B2's full acceptance (D91). Two new public routes:
      `POST /api/v1/explanations/{symbol}?timeframe=...` and
      `POST /api/v1/chart-review/{symbol}?timeframe=...`
      (`services/engine/app/api/ai_models.py`/`ai_dependencies.py`/
      `ai_service.py`/`chart_upload.py`/`errors.py`/`explanations.py`/
      `chart_review.py`; `app/api/__init__.py`/`app/api/market_data.py`
      untouched). Both routes recompute the deterministic A3A analysis
      server-side on every request via the reused `AnalysisHttpService`,
      call A1's/A2's own accepted `build_analysis_context()`/
      `build_chart_review_context()` on that *exact* result, and only
      construct a Gemini provider — via a deferred factory, never an
      already-built provider — after that context succeeded; an invalid
      symbol/timeframe, a market-data failure, or A3A's own
      `EXPLANATION_CONTEXT_UNREPRESENTABLE_RISK_STATE` guard all cause
      zero provider constructions. Every A1/A2 AI outcome (including the
      new guard's `CONTEXT_UNAVAILABLE` reason) is a feature status,
      never an HTTP failure, whenever deterministic analysis itself
      succeeded — the response always carries the full deterministic
      `DecisionSupportAnalysis`. A new `PublicExplanationResult` model
      has no `failure_detail` field at all (built via an explicit
      allowlist mapper, never a denylist projection of A1's internal
      `ExplanationResult`); the accepted `ChartReviewResult` is reused
      directly as the chart-review response. Chart Review's
      `AnalysisHttpService` is always constructed with
      `quote_service=None`, so `get_quote_service` is never even part of
      that route's dependency graph — zero reference-quote provider
      calls, proven directly. The chart-image request body is raw bytes
      (no `multipart/form-data`); `app/api/chart_upload.py` bounds the
      stream to `MAX_CHART_IMAGE_BYTES` *before* full materialization
      (never `await request.body()` first), defends against a
      missing/lying/negative `Content-Length`, normalizes the MIME
      token, and checks a PNG/JPEG/WEBP magic-byte signature against the
      declared MIME — all before the accepted A2
      `build_chart_image_payload()` validator (still called, never
      bypassed) and before any market-data or provider work. Every
      constructed provider is closed in a `finally` block for every
      outcome, including a cleanup exception itself, which never
      replaces an already-valid response; a provider-factory exception
      degrades to "provider unavailable" rather than failing the
      request; `BaseException` is never caught. The synchronous
      `AnalysisHttpService.build_analysis()` is offloaded to Starlette's
      worker thread pool via `run_in_threadpool` so it never blocks the
      asyncio event loop. 106 offline `tests/api/` tests (was 49, +57:
      14 for explanations, 15 for chart review, 23 for the bounded
      upload helper, 6 structural/network-safety boundaries) — every
      test overrides both new AI provider-factory dependencies in
      addition to the existing market-data/quote-service overrides;
      `GET /api/v1/analysis/{symbol}` is proven unaffected even when
      both factories are wired to explode if called. No live Binance/
      Gemini request anywhere in this task. See D92 and
      `docs/A3B3_AI_HTTP_ORCHESTRATION.md`. **Accepted (D93)** on the
      D92 implementation evidence — no additional live provider smoke
      was necessary, since A1B/A2B/A3B2's concrete providers were
      already separately accepted on controlled real-provider evidence
      and A3B3 validates HTTP orchestration fully offline. **Accepting
      A3B3 completes A3B (all three slices now `DONE / ACCEPTED`), and
      since A3A was already accepted, A3 as a whole is now `DONE /
      ACCEPTED`.**
- **A4 — Full Product Frontend (was Phase 15) — DONE / ACCEPTED**
  (D95 implementation, D96 and D97 external-review hardening, accepted
  D98 on that evidence — see D98 for the acceptance basis). Unlocked by
  A3's full acceptance (D93). Builds the real decision-support frontend
  over
  `apps/web/` (Next.js 16/React 19/App Router; the old Phase-1
  placeholder is fully replaced): a same-origin BFF
  (`app/api/analysis/[symbol]`/`explanations/[symbol]`/
  `chart-review/[symbol]`) is the only network path from the browser —
  `VSIGNAL_ENGINE_BASE_URL` is server-only, resolved at request time,
  and never reaches the client bundle (verified directly against
  `.next/static/`); every upstream response is validated with Zod
  schemas under `lib/contracts/` mirroring the accepted backend models
  field-for-field, with every Decimal-valued field kept as a string
  (pydantic v2's own JSON serialization, verified empirically) and
  never parsed to a JS float as the canonical value. `/` is the
  Analysis workbench (Market Overview -> Technical Analysis -> System
  Risk Scenario -> AI Explanation, AI always visually secondary and
  manually triggered — never called automatically); `/chart-review` is
  a dedicated raw-image-upload flow bounded server-side
  (`lib/server/boundedBody.ts`, mirroring the accepted engine's own
  8 MiB/MIME/signature hardening, never materializing an unbounded body
  before enforcing the limit) with authoritative-snapshot-first
  rendering. The Explanation endpoint's own returned
  `DecisionSupportAnalysis` always replaces the previously displayed
  snapshot (with a visible note when it actually changed), since the
  endpoint recomputes server-side and may observe a different fresh
  `ReferenceQuote`. Every async workflow uses monotonic request IDs +
  `AbortController` so a stale in-flight response from a superseded
  symbol/timeframe selection can never overwrite the current view.
  Mandatory Indonesian safety disclosures (Technical Analysis/AI
  Explanation/Risk Scenario/Chart Review) render unconditionally in
  every relevant view; `signal_strength` is never relabeled
  Confidence/Win Probability, enforced by a repository-wide copy-
  regression test. No auth/A5 History/A6 Scanner/user-defined risk
  calculator functionality — shown only as disabled "Segera hadir" nav
  items. No Tailwind or new state/chart/UI library added (only `zod`
  plus the explicitly allowed test tooling). 88 Vitest tests (contracts,
  formatting, copy regression, source boundaries, 3 BFF route suites,
  2 full-page component suites) + 8 Playwright E2E scenarios, all
  network offline/mocked — no live Binance/Gemini request anywhere in
  this task; the app builds and starts with no `GEMINI_API_KEY`
  configured. See D95 and `docs/A4_PRODUCT_FRONTEND.md`.
  **D96 external-review hardening (on top of D95):** the BFF's single
  shared 20s timeout was replaced
  with three frozen, route-specific safety ceilings
  (`ANALYSIS_BFF_TIMEOUT_MS=30_000`/`EXPLANATION_BFF_TIMEOUT_MS=60_000`/
  `CHART_REVIEW_BFF_TIMEOUT_MS=45_000`) so the BFF can never preempt
  A1/A2's own accepted graceful-degradation window; the Chart Review UI
  now renders every accepted `ChartReading` extraction field
  (`visible_price_levels`/`support_candidates`/`resistance_candidates`/
  `visible_indicators`/`annotations`) instead of a subset;
  `resolveEngineBaseUrl()` now fails closed with zero upstream fetch
  calls when `NODE_ENV==="production"` and `VSIGNAL_ENGINE_BASE_URL` is
  missing/blank; and `playwright.config.ts` now sets
  `reuseExistingServer: false` plus a new server-identity E2E spec,
  directly motivated by a real Browser-pane preview contamination
  incident in this session. 101 Vitest tests (11 files) + 10 Playwright
  scenarios, still fully offline. See D96 and
  `docs/A4_PRODUCT_FRONTEND.md`. **D97 end-to-end BFF transport deadline
  hardening (on top of D96):** closed a remaining gap where the safety-
  ceiling timer was cleared as soon as `fetch()` resolved, before
  `response.text()` consumed the body — a server that returned headers
  promptly and then stalled the body could hang past the route's
  ceiling. `callEngine()` now keeps the timer active through both
  `fetch()` and body consumption, clearing it only once both have
  settled, so a stalled body is aborted and mapped to a sanitized
  `ENGINE_UPSTREAM_TIMEOUT`/504 exactly like a stalled connection. 105
  Vitest tests (11 files) + 10 Playwright scenarios, still fully
  offline. See D97 and `docs/A4_PRODUCT_FRONTEND.md`. **External review
  accepted A4 on the D95+D96+D97 evidence — see D98 for the full
  acceptance basis, exact final CI run, and A5 unlock.**
- **A5 — Analysis History / Journal — DONE / ACCEPTED (D102).** A new
  sibling engine package (`services/engine/app/history/`) and migration
  (`0003_a5_history_journal`) — never reusing or extending the frozen
  Phase 6 `signals`/`signal_events`/`generation_runs` schema, which
  cannot represent NO_TRADE, risk-unavailable snapshots, AI Explanation,
  AI Chart Review, or an owner key. Saves the *exact* accepted public
  artifact (`DecisionSupportAnalysis`/`ExplanationHttpResponse`/
  `ChartReviewResult`) via an engine-signed History Capture Token
  (HMAC-SHA256 over the canonical artifact, stdlib crypto only) emitted
  as an optional response header on the three existing A3 routes with
  no body/status change — never a save-time recomputation, which would
  break historical fidelity and the Explanation endpoint's own exact-
  snapshot-pairing invariant. Anonymous browser-scoped isolation via an
  HttpOnly `vsignal_history_session` cookie the BFF owns end to end; the
  engine derives and stores only a one-way `owner_key`, never the raw
  session — **explicitly not real account authentication, tenant
  identity, cross-device sync, or session revocation** (A7 scope).
  `history_entries`/`history_note_revisions` are append-only at the
  database level (triggers rejecting `UPDATE`/`DELETE`, proven directly)
  with idempotent save (`Idempotency-Key`) and optimistic-concurrency
  journal notes (`expected_revision`, row-locked). The six historical
  research guards were refined identically (frozen `alembic` path
  narrowed from the whole directory to its four legacy files) so the
  new migration doesn't trip them, with all six baseline SHAs unchanged.
  `/history` (list, filters, keyset pagination) and `/history/[id]`
  (detail) render only the persisted artifact, proven to make zero
  calls to live Analysis/Explanation/Chart Review endpoints. See D99 and
  `docs/A5_HISTORY_JOURNAL.md` for the full implementation.
  **D100 external-review hardening:** distinguished server
  signing-configuration unavailability (`503 HISTORY_UNAVAILABLE`) from
  client capture-token errors (`400 INVALID_HISTORY_CAPTURE`); fixed
  idempotency-key churn on note-save retry; fixed stale filter-state
  leakage in the History list; hardened the capture-token/cursor
  base64url decoders to strict canonical form; added BFF-side
  `Idempotency-Key` UUID syntax validation; made the anonymous session
  cookie self-heal (rotate, never repair) on a malformed value.
  **D101 external-review hardening:** offloaded the async History
  save/note routes' synchronous PostgreSQL transactions through
  `starlette.concurrency.run_in_threadpool` so a slow save can never
  block the FastAPI event loop; added same-origin BFF validation of the
  History path `id` as a canonical UUID before any upstream engine
  fetch. **Accepted (D102)** on the D99+D100+D101 evidence: 1983 engine
  pytest passed (was 1864 pre-A5), 184 web Vitest tests (was 105
  pre-A5), 15 Playwright scenarios (was 10 pre-A5), all offline — no
  live Binance/Gemini request in any A5 task. **This acceptance proves**
  exact historical artifact capture, engine-produced-artifact trust via
  HMAC capture token, browser-scoped anonymous isolation, append-only
  history/notes, idempotent save/retry, optimistic note concurrency,
  cursor pagination, no historical market/AI recomputation, no raw
  screenshot storage, bounded History requests, a same-origin History
  BFF, synchronous DB work that no longer blocks the event loop, and
  protected historical research baselines. **This acceptance does not
  prove** real login/register, user accounts, authenticated identity,
  tenant authorization, cross-device sync, anonymous-to-account
  migration, session revocation, retention/legal deletion policy,
  production rate limiting, production deployment/HTTPS, or production
  load/concurrency capacity — those remain A7 or later
  production-hardening scope. See D99/D100/D101/D102 and
  `docs/A5_HISTORY_JOURNAL.md`.
- **A6 (Daily Market Scanner / Watchlist, was Phase 14) — DONE /
  ACCEPTED (D105).** Unlocked by A5's
  full acceptance (D102). A deterministic **on-demand** scanner —
  deliberately not the historical Phase 14 scheduled candle-close
  concept: no cron/APScheduler/Celery/Redis/Kafka/background daemon/
  scanner-publication table in v0.1; `DailyScannerService` is designed
  so a future A7 scheduler can call it directly. Scans exactly the
  fixed canonical universe (`BTCUSDT`/`ETHUSDT`/`BNBUSDT`/`SOLUSDT`, one
  explicit tuple order) at one client-selected timeframe per request
  (never all three at once). New sibling engine package
  (`services/engine/app/scanner/`, no migration, no PostgreSQL/
  `DATABASE_URL` dependency) reuses the accepted `AnalysisHttpService`
  per symbol — never reimplementing candle acquisition/features/
  Technical Bias/Signal Strength — always with `quote_service=None`
  (zero `ReferenceQuote`/Binance-last-trade calls) and one fixed
  `scan_reference_time` shared by all four symbols. Exactly four frozen
  v0.1 conditions (`TECHNICAL_BIAS_BUY`/`TECHNICAL_BIAS_SELL`/
  `BREAKOUT_HIGH20`/`BREAKDOWN_LOW20`), derived only from already-
  emitted A3A facts — no new ADX/volatility threshold invented, no AI,
  no research import. All four canonical markets are always returned
  (never only qualifying ones); one market's failure degrades only that
  item to `UNAVAILABLE` with a sanitized reason, never destroying the
  whole scan; an all-four-unavailable result is still a valid `200`.
  `GET /api/v1/scanner` offloads the whole synchronous scan through
  `run_in_threadpool` so it never blocks the FastAPI event loop
  (verified with a deterministic blocked-scan concurrency test). A
  same-origin BFF (`GET /api/scanner`, `SCANNER_BFF_TIMEOUT_MS =
  60_000` on the accepted D97 `callEngine()` lifecycle) forwards only
  `timeframe`; `/scanner` activates the `Scanner` nav item, has no scan
  on mount, no auto-polling, race-safe manual rescan (monotonic request
  ID + `AbortController`, mirroring `useAnalysisWorkflow`), canonical
  (never ranked) card order, and the mandatory scanner disclosure. Does
  not modify A5's `HistoryArtifactType`/tables/capture format/session
  cookie, and offers no "Simpan ke Riwayat" for scanner results.
  **D104 external-review hardening:** `app/scanner/models.py`'s
  `ScannerItem`/`DailyScannerResult` now mechanically enforce their full
  semantic contract via Pydantic `@model_validator`s (exact symbol/
  timeframe enums, AVAILABLE/UNAVAILABLE field-presence invariants,
  condition/qualification consistency, exact universe/item order, exact
  count consistency) rather than merely plausible primitive types;
  `apps/web/lib/contracts/scanner.ts` mirrors every invariant via Zod
  `.superRefine()`, so a semantically malformed upstream response is
  rejected as a sanitized `502`, never forwarded. `ScannerMarketCard`
  now also renders explicit "Breakout 20-bar"/"Breakdown 20-bar" facts
  (`Terdeteksi`/`Tidak terdeteksi`) so a `false` state is visible rather
  than silently absent. **2059 engine pytest passed** (was 1983
  pre-A6, +41 D103, +35 D104), **264 web Vitest tests passed** (19
  files, was 184 pre-A6, +46 D103, +34 D104), **21 Playwright
  scenarios** (was 15 pre-A6, +6 D103), all offline — no live
  Binance/Gemini request anywhere in either task. **Accepted (D105)**
  on the D103+D104 evidence — CI green on both `engine`/`web` jobs, run
  `35533901803`, head `dd9f00bf381466bb40ea6381aeaf001a732db219`. The
  accepted v0.1 capability remains exactly what is documented above: an
  on-demand, deterministic, four-market scanner — not a scheduled
  background scanner, not a personalized/persisted watchlist, and not a
  predictive/recommendation system. The D104 Pydantic/Zod condition
  mirrors validate internal artifact consistency only — the one
  accepted scanner calculation remains `app.scanner.engine`/
  `app.api.scanner_service`. A5 remains unchanged and accepted. See
  D103/D104/D105 and `docs/A6_DAILY_SCANNER.md`.
- **D106 rebaseline (2026-09-21):** a new supervisor requirement
  (signal accuracy/win-rate statistics, TP/SL outcome statistics, a
  wider `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1` timeframe universe, a wider
  Scalping/Day Trading/Swing/Position trading-style universe, multiple
  strategy families, and an in-app Performance surface) arrived only
  *after* A6 was accepted (D105). **A0–A6 remain untouched and
  accepted** — nothing about their acceptance is reopened. The
  previously planned, never-implemented "A7 — Production Hardening" is
  resequenced **intact** to **A13**; none of its scope is deleted. See
  `docs/DECISIONS.md` D106 for the full record — historical text
  elsewhere (including immediately above and in `docs/ROADMAP.md`'s own
  D96–D105 entries) that accurately said "A7 — Production Hardening"
  *before* this rebaseline remains valid historical evidence and is not
  rewritten.
- **A7 (Product Contract Rebaseline: Accuracy, Trading Modes & Evidence
  Semantics) — DONE / ACCEPTED (D108).** Documentation/specification
  only — zero executable/test/migration/research change. Defines the
  future `M1`/`M5`/`M15`/`M30`/`H1`/`H4`/`D1` timeframe universe;
  `TradingStyle` (`SCALPING`/`DAY_TRADE`/`SWING`/`POSITION`) as **fully
  independent** from timeframe (no compatibility matrix — all 4×7=28
  combinations valid product inputs, never rejected/normalized, never
  mechanically derived from timeframe); `StrategyFamily` (`AUTO`/
  `TREND_FOLLOWING`/`MEAN_REVERSION`/`BREAKOUT`/`NEWS`/
  `SYSTEMATIC_QUANT`) with explicit semantic boundaries (`NEWS` requires
  an authoritative event/news provider and must degrade explicitly
  rather than let an LLM invent an event; `SYSTEMATIC_QUANT` is
  deterministic/rules-based only, never a validated-ML/edge claim;
  `AUTO` is a deterministic server-owned router, never LLM-authoritative);
  the non-interchangeable `HISTORICAL_SIMULATED`/`FORWARD_OBSERVED`
  evidence classes; future immutable forward-signal identity (semantic
  only, no schema/migration); target-level (`TP1`/`TP2`/`TP3`) outcome
  states (`OPEN`/`TP_HIT`/`SL_HIT`/`EXPIRED`/`AMBIGUOUS`/
  `INSUFFICIENT_DATA`); the explicitly-named `TP-vs-SL` metric
  family, every rate paired with a mandatory sample size and never
  dividing by zero; the confidence-terminology boundary; research
  isolation (R2C/Phase 12B/2025/2026 all untouched); the versioning rule
  (no in-place mutation of `risk-v0.1`/`backtest-v0.1`, no reinterpreting
  the existing `backtest-v0.1.win_rate`); and complete non-overlap with
  A5 (`HistoryArtifactType` untouched) and A6 (not reopened, does not
  yet support the wider universe). See D106 (rebaseline), D107
  (external-review hardening: population/coverage, forward-observation
  dedup/idempotency, the `FORWARD_OBSERVED`-is-signal-outcome
  clarification, and the A8 "Expanded-Timeframe" naming correction), D108
  (final acceptance), and
  `docs/A7_SUPERVISOR_ACCURACY_EXPANSION_SPEC.md`. **Accepted (D108)** on
  external review PASS with no remaining P0/P1/P2 blocker, CI run
  `35560096380` green on both `engine` and `web` for the accepted head
  `6a5fc03a5fd2639a706119b33c5fd94ddee89387`.
- **A8 (Expanded-Timeframe + Trading-Style Engine v2) — DONE / ACCEPTED
  (A8A/A8B/A8C: D111/D113/D116).** Unlocked by A7's full acceptance
  (D108). Owns the full seven-timeframe runtime,
  `TradingStyle` as an independent first-class input supporting every
  style × every timeframe, removal of the v0.1 timeframe→style
  derivation, and versioned horizon/risk adaptation. Does not own
  strategy-family implementations, `AUTO` routing, analytics, forward
  tracking, or production hardening. **A8A (D109)** froze the technical
  design needed to implement A8 safely, documentation/architecture only
  (zero executable/test/migration/research change): a new sibling
  package `services/engine/app/trading_modes/` kept entirely outside
  the historical research guard's frozen legacy production paths; the
  v2 timeframe→Binance-interval→seconds mapping for all seven
  timeframes; the dynamic `required_closed_history_bars(timeframe) =
  max(140, bars_per_24h(timeframe) + 1)` warm-up rule; the
  `features-v0.2`/`trend-baseline-v0.2`/`risk-v0.2`/
  `decision-support-analysis-v0.2` version identities with required
  v0.1 parity tests; the style-independent-from-timeframe `risk-v0.2`
  holding-horizon policy (`SCALPING=3h`/`DAY_TRADE=12h`/`SWING=5d`/
  `POSITION=30d`); and the new `GET /api/v2/analysis/{symbol}` boundary
  alongside the untouched v1 route — split into non-overlapping **A8B
  (Expanded-Timeframe Foundation)** and **A8C (Trading-Style Risk +
  Analysis v2)** slices, both required for A8 to be `DONE`. **D110**
  hardened six external-review findings on that design: A8B's ownership
  of registering `app.trading_modes` in the existing setuptools
  `packages` list (`pyproject.toml` itself unchanged in D110); A8C's
  reuse of the accepted `ReferenceQuoteService` as the sole
  authoritative `risk-v0.2` reference-entry source; the
  `strategy_version` provenance field name (never a new
  `baseline_strategy_version`); mechanical `risk-v0.2` parity tests for
  the three canonical pairs; the `trading_style`/
  `holding_horizon_seconds`/`expires_at` fields frozen now; and the v2
  route frozen as a new sibling module registered via `app/main.py`,
  never touching the frozen `app/api/` files. **Accepted (D111)** on
  the D109+D110 evidence — external review PASS, no remaining
  P0/P1/P2 blocker, CI run `35562890238` green on both `engine` and
  `web` for the accepted head
  `e61aa38bbcab23bcf8eaf3727ed16a80789b6001`. **A8B (Expanded-Timeframe
  Foundation) was then implemented (D112):** the new
  `app/trading_modes/` package (`domain.py`/`acquisition.py`/
  `features.py`) — the v2 seven-timeframe/`TradingStyle` domain;
  `TradingModeMarketDataService` reusing `BinanceSpotProvider`/parsing/
  validation unmodified, never using or mutating the frozen
  `MarketDataService`; `features-v0.2` as the single calculation path
  for all seven v2 timeframes, reusing `FeatureRow`/`READINESS_FIELDS`/
  every indicator primitive unmodified, with exact v0.1 parity proven on
  `M15`/`H1`/`H4`; and one narrow `pyproject.toml` package-list addition
  (`app.trading_modes`) with an offline import regression. Zero diff
  under every frozen legacy production path. **Accepted (D113)** on the
  D112 evidence — external review PASS, no remaining P0/P1/P2 blocker,
  CI run `35566777206` green on both `engine` and `web` for the
  accepted head `f991fdf4a28ef7109f326063e35f35f4dfd515fa`. Multi-page
  review note: A8B's M1 acquisition test proves only that the requested
  window exceeds `BinanceSpotProvider.MAX_PAGE_SIZE` and delegates
  pagination to the accepted provider, sufficient because the
  provider's own regression suite already proves multi-page pagination/
  ordering/dedup/cursor progress/range completion/page limits — no
  additional A8B pagination work required. **A8C (Trading-Style Risk +
  Analysis v2) was then implemented (D114):** the `trend-baseline-v0.2`
  compatibility evaluator (exact scoring parity with v0.1 on M15/H1/H4,
  no `TradingStyle` input in technical scoring); `risk-v0.2`, reusing the
  accepted `RISK_V0_1` geometry unretuned, with a new immutable
  `RiskDecisionV2` model (`trading_style`/`holding_horizon_seconds`/
  `expires_at` replacing legacy `style`/`horizon_bars`) and frozen style
  horizons (SCALPING=10800s/DAY_TRADE=43200s/SWING=432000s/
  POSITION=2592000s, never derived from timeframe), with exact mechanical
  parity against `risk-v0.1` proven for the three canonical pairs
  (BUY/SELL, exact `expires_at`) and all 28 Style×Timeframe combinations
  proven valid; `decision-support-analysis-v0.2`, reusing the accepted
  `ReferenceQuote`/`RiskScenarioStatus`/`MarketOverview`/
  `TechnicalAnalysis`/`AnalysisVersions` unmodified with top-level
  `trading_style` always present; the accepted `ReferenceQuoteService`/
  `BinanceReferenceQuoteProvider` reused unmodified; and the new `GET
  /api/v2/analysis/{symbol}` route registered only via `app/main.py`
  (never touching the accepted v1 files or the historical-guard-frozen
  `app/api/` files), with no History capture and no AI/Gemini
  integration. The accepted v1 regression set (signals, risk, analysis,
  `/api/v1/analysis`, Scanner, History capture) ran unmodified and
  green. **D115** hardened one external-review finding (P1):
  `STYLE_HORIZON_SECONDS` was a plain mutable `dict`, now a read-only
  `MappingProxyType`-backed `Mapping` with no reachable mutable backing
  dictionary (mirroring the accepted `risk-v0.1`
  `TIMEFRAME_STYLE`/`TIMEFRAME_HORIZON_BARS` precedent), with a
  mutation-proof regression proving item assignment raises `TypeError`
  and the four unchanged values still evaluate correctly; no semantic
  change beyond enforcing the already-accepted frozen contract.
  **Accepted (D116)** on the D114+D115 evidence — final external review
  PASS, P0=0/P1=0/P2=0, no remaining A8C implementation blocker, CI run
  `35572221413` green on both `engine` and `web` for the accepted head
  `93eee7f1f3c8baad3d7f5e1c8b0b33e8d7478022`. **Because A8A/A8B/A8C are
  all `DONE / ACCEPTED`, A8 is complete as a whole and `DONE /
  ACCEPTED`.** A8 delivered seven canonical primary timeframes,
  independent `TradingStyle`, all 28 Style×Timeframe configurations, v2
  history acquisition, `features-v0.2`, the `trend-baseline-v0.2`
  compatibility evaluator, `risk-v0.2`, style-driven absolute holding
  horizons, `decision-support-analysis-v0.2`, `GET
  /api/v2/analysis/{symbol}`, v0.1 compatibility/parity evidence, and
  preserved legacy/research boundaries — it did **not** deliver multiple
  `StrategyFamily` implementations, `AUTO`, historical accuracy/win-rate
  evaluation v2, forward outcome tracking, Performance UI, or production
  hardening (future phases). **A9 (Multi-Strategy Engine + Deterministic
  Auto Router) is now `UNLOCKED / NEXT`** — not yet implemented. See
  `docs/DECISIONS.md` D109/D110/D111/D112/D113/D114/D115/D116,
  `docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md`,
  `docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md`, and
  `docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md`.
- **A9 (Multi-Strategy Engine + Deterministic Auto Router) — DONE /
  ACCEPTED (A9A = DONE / ACCEPTED, D119; A9B = DONE / ACCEPTED, D122;
  A9C = DONE / ACCEPTED, D127).** Unlocked by A8's
  full acceptance (D116). Owns future implementation of `TREND_FOLLOWING`/`MEAN_REVERSION`/
  `BREAKOUT`/`NEWS`/`SYSTEMATIC_QUANT`/`AUTO`. **A9A (D117)** froze the
  technical design needed to implement A9 safely, documentation/
  architecture only (zero executable/test/migration/research change): a
  new sibling package `services/engine/app/multi_strategy/`, kept
  entirely outside A8's own frozen v2 contract; the `StrategyFamily`
  enum kept strictly separate from `TradingStyle`/`Timeframe` (no
  compatibility matrix); `requested_strategy_family`/
  `selected_strategy_family` identity (`selected` never `AUTO`); the
  `trend-following-v0.1`/`mean-reversion-v0.1`/`breakout-v0.1`/
  `news-event-response-v0.1`/`systematic-quant-rules-v0.1`/
  `auto-router-v0.1`/`risk-v0.3`/`decision-support-analysis-v0.3`
  version identities (`feature_version` stays `features-v0.2`); the
  frozen deterministic `MEAN_REVERSION`/`BREAKOUT`/`SYSTEMATIC_QUANT`
  scoring policies and the `TREND_FOLLOWING` wrapper around the accepted
  `trend-baseline-v0.2`; the Alpha Vantage `NEWS_SENTIMENT` provider
  boundary with its 6-hour freshness window and market-reaction
  direction policy; the deterministic `AUTO` router priority (NEWS →
  BREAKOUT → TREND_FOLLOWING → MEAN_REVERSION → SYSTEMATIC_QUANT);
  `risk-v0.3` reusing the accepted risk geometry/style-horizon mapping
  unretuned; and the new `GET /api/v3/analysis/{symbol}` boundary
  alongside the untouched v2 route — split into non-overlapping **A9B
  (Multi-Strategy Core + AUTO Router)** and **A9C (NEWS + Risk/Analysis
  v3 Integration)** slices, both required for A9 to be `DONE`. **D118**
  hardened six external-review findings (P1×4/P2×2): symmetric BREAKOUT
  confirmation scoring; exact `strategy_score`/`max_abs_strategy_score`/
  `signal_strength` semantics per family (NEWS scoreless); NEWS
  direction now computed from a server-owned post-publication
  `news_reaction_return` anchored to a closed candle at/before
  `published_at`, never raw `return_1`; AUTO frozen to select-once/
  evaluate-once with no fallback on a selected `NO_TRADE`; deterministic
  SHA-256 `event_id`/candidate-selection rules; and mechanical policy
  immutability. **Accepted (D119)** on the D117+D118 evidence — final
  external review PASS, P0=0/P1=0/P2=0, no remaining A9A design
  blocker, CI run `35579943712` green on both `engine` and `web` for the
  accepted head `1209040138471a167827059402bf871a7ef98628`. **A9B
  (Multi-Strategy Core + AUTO Router) implemented (D120)**: the new
  sibling package `app/multi_strategy/`, `StrategyFamily`, the
  immutable `STRATEGY_VERSIONS`/`MAX_ABS_STRATEGY_SCORE` registries,
  `StrategyDecision`, common feature-input discipline, the
  `TREND_FOLLOWING` wrapper (exact parity with the accepted
  `evaluate_signal_v2` proven), `MEAN_REVERSION`/`BREAKOUT`
  (symmetric)/`SYSTEMATIC_QUANT` v0.1 (bull/bear `+5`/`-5`, `+6`/`-6`,
  `+6`/`-6` respectively), the provider-neutral `NewsRoutingContext`,
  the deterministic `AUTO` router with select-once/no-fallback
  mechanically proven, and mechanical policy immutability — 154 new
  tests, all passing; the accepted A8/strategy regression (355 tests)
  unaffected. **D121 hardened** one external-review finding (P2:
  stale `README.md` current-state text, zero runtime/test change).
  **Accepted (D122)** on the D120+D121 evidence — final external
  review PASS, P0=0/P1=0/P2=0, CI run `35585064533` (D120) and CI run
  `35586234913` (D121) both green on `engine`/`web` for their
  respective heads. **A9C (NEWS + Risk/Analysis v3 Integration)
  implemented (D123)**: the provider-neutral NEWS domain
  (`app/multi_strategy/news.py`/`news_provider.py`/`settings.py` —
  frozen `NEWS_LOOKBACK_SECONDS=21_600`, frozen `NEWS_SYMBOL_MAP`,
  deterministic SHA-256 `event_id`, deterministic fresh-event selection
  independent of provider array order, stable provider-degradation
  codes), the pure post-publication `news_reaction_return` evaluator
  (`NEWS` always scoreless), the `AUTO` reuse discipline (`evaluate_news`
  at most once, `route_auto` exactly once, no post-selection fallback),
  `risk-v0.3` (`app/multi_strategy/risk.py`, `RiskDecisionV3` preserving
  the full `RiskDecisionV2` contract plus concrete strategy identity,
  TREND_FOLLOWING parity against `risk-v0.2` mechanically proven for
  BUY/SELL and all three rejection reasons), `decision-support-
  analysis-v0.3` (`app/multi_strategy/analysis.py`, no
  `technical_analysis` field — `strategy_analysis` is the v3 surface —
  every top-level identity invariant mechanically enforced), and the new
  `GET /api/v3/analysis/{symbol}` boundary (`app/api/analysis_v3.py`/
  `analysis_v3_service.py`) — 157 new tests passing (124 package + 33
  API), the accepted A9B (154 tests) and A8/v2 (187 tests) regressions
  unaffected, full engine suite 2406 passed/151 skipped, zero diff under
  every frozen legacy path and the accepted A9B core. **D124 hardened**
  one external-review finding (P1: `AlphaVantageNewsProvider` used an
  independent wall-clock call for `NewsEvent.fetched_at` instead of the
  injected `reference_time`, violating single-request-clock discipline
  — fixed with zero strategy/event-identity semantic change). **D125
  performed the required controlled live Alpha Vantage `NEWS_SENTIMENT`
  smoke — exactly one real request for `BTCUSDT` against the official
  endpoint, `status = AVAILABLE`, 12 normalized events, every event's
  `fetched_at` equal to the single injected `reference_time` (a live
  validation of the D124 fix) — and it PASSED**
  (`LIVE_ALPHA_VANTAGE_SMOKE = PASSED`; evidence/docs only, zero
  executable/test/config diff). **D126** closed the post-smoke
  documentation-consistency findings and **D127 accepted A9C**, which
  completes **A9 as a whole — `DONE / ACCEPTED`** (final external review
  PASS, P0=0/P1=0/P2=0). See `docs/DECISIONS.md`
  D117/D118/D119/D120/D121/D122/D123/D124/D125/D126/D127,
  `docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md`,
  `docs/A9B_MULTI_STRATEGY_CORE_AUTO_ROUTER.md`, and
  `docs/A9C_NEWS_RISK_ANALYSIS_V3.md`.
- **A10 (Historical Signal Evaluation v2) — ACTIVE.** Owns a
  separately-versioned historical TP/SL evaluation protocol for
  `HISTORICAL_SIMULATED` only, without touching the protected
  R2C/Phase 12B/2025/2026 research boundaries. **A10A (design/protocol
  freeze) = `DONE / ACCEPTED`** (D129 design, D130/D131 external-review
  hardening, accepted D132). **A10B = `ACTIVE / IMPLEMENTATION`**:
  **A10B1 (historical outcome core) = `DONE / ACCEPTED`** (D133
  implementation, D134 external-review hardening, accepted D135) — the
  `app/historical_evaluation/` package with the frozen identities and the
  seven-timeframe `historical-outcome-policy-v0.2` resolver, under a
  mechanical Phase 7 parity contract. **A10B2 = `ACTIVE /
  IMPLEMENTATION`**: **A10B2A (D137)** added the pure, offline dataset
  core and, after **D138** external-review hardening (manifest integrity
  + pass-2 stream validation, P0=0/P1=2/P2=0, both closed), and **D139** final hardening (production manifest trust boundary +
  exact metadata topology, P0=0/P1=2/P2=0, both closed), is
  **accepted (D140) — `DONE / ACCEPTED`** (final external review PASS, P0=0/P1=0/P2=0); **A10B2B = `ACTIVE / IMPLEMENTATION`**: **A10B2B1 (D145)** added the offline acquisition/persistence foundation and, after **D146** external-review hardening (completion trust boundary + pre-commit candle validation; P0=0/P1=2/P2=0, both closed), was **Accepted (D147)** — final external review PASS, **P0=0/P1=0/P2=0**, with D146 CI `35734836978` green on `engine`/`web` for the exact accepted SHA `36189f5192d1af755dad19173774e71910c9d433` as the acceptance gate. **A10B2B1 = `DONE / ACCEPTED`** — an acceptance of the acquisition/persistence infrastructure only (no dataset existed at that point). **A10B2B2 = `DONE / ACCEPTED`**: A10B2B2A accepted D150, and **A10B2B2B (D151) materialized the real dataset and was accepted in D155 — `DONE / ACCEPTED`**, completing **A10B2**.
  **No replay has run and no historical performance result exists; A10 overall
  is not complete.**
- **A11 (Forward Signal Lifecycle & Outcome Tracking) — ACTIVE / NOT
  COMPLETE.** Owns immutable forward-signal identity and target-level
  outcome tracking. **A11A = `COMPLETE / ACCEPTED`** (D168, design and
  contract only); **A11B = `COMPLETE / ACCEPTED`** (D169 implementation,
  D170 hardening P1-13..P1-19, D171 final hardening P1-20..P1-24, D172
  external acceptance) — the identity and persistence core:
  `app/forward_tracking/`, migration `0006_a11b_forward_tracking` and the
  three source-of-truth stores. **A11C = `COMPLETE / ACCEPTED`** (D179;
  implemented in D173, hardened through D174/D175/D176/D177/D178) — the pure
  resolver, the frozen lifecycle graph and `forward-session-policy-v0.1`,
  needing no migration. **A11D = `COMPLETE / ACCEPTED`** (D187 final
  external acceptance; D181 implementation, hardened in D182, D183 and
  D184, with the D185 acceptance corrected by D186) — the runtime capture
  adapters, provider-backed acquisition and callable ingestion in
  `app/forward_tracking/runtime/`, still needing no migration; the
  acceptance covers the machinery, not forward performance, and asserts
  nothing about whether production forward tracking is enabled.
  **A11E = `COMPLETE / ACCEPTED`** (D197 owner acceptance; D188, hardened in
  D189-D193; Run #2 in D194) — the bounded controlled-forward-smoke
  operator and two authorized live runs. Run #2 ingested **11 genuine
  Twelve Data `EURUSD M5` closed bars**, evaluated them in market-time
  order and reached **`RESOLVED` / `PRIMARY: SL_HIT`**, replayed
  reproducibly and, after D195, independently verifiable from a committed event-stream export; crypto v3 remains unobservable (provider unreachable, no
  endpoint substituted) and live coverage, certified gaps, evidence
  conflicts and mixed provenance remain untested. **No performance figure
  is published.** Still absent for A11: any scheduler, worker or polling
  loop, API, UI, metric or analytics.
- **A12 (Performance Analytics + Product UI) — DESIGN / UNLOCKED.** Unlocked
  for **design only** by D197; `docs/A12_PERFORMANCE_ANALYTICS_DESIGN.md` is
  the A12A deliverable; its first draft (D197) returned CHANGES REQUIRED and
  **D198 applied all five P1 findings, the P2 and the eight decided
  questions**, so it is now `DESIGN / FINAL REVIEW PENDING` after **D199** added the
  exposure boundary: the aggregate API may be **implemented** in A12B but
  **public exposure is not authorized** — forward and historical analytics
  stay default-off and fail closed in any publicly reachable deployment,
  enforced by route mounting rather than UI hiding, with a disclosure floor
  so small slices cannot become a per-signal channel. A13 owns the
  authentication and publication policy. No backend, API, UI,
  migration or metric publication is authorized yet. Owns
  the `TP-vs-SL` analytics API and the in-app Performance page.
- **A13 (Production Hardening & Operational Runtime, carries the
  complete original pre-D106 "A7 — Production Hardening" scope intact,
  was Phase 17) — LOCKED / FUTURE**, pending A7–A12. Per D75, must:
  define provider availability/latency SLOs; add monitoring/metrics;
  evaluate circuit-breaker behavior; evaluate provider/model fallback;
  evaluate stable Gemini fallback candidates separately; perform
  concurrency/load/quota tests before public launch; and (per A6/D106)
  design real authentication/session identity, tenant isolation,
  personalized watchlists, background scheduled scanning, notification
  delivery, scanner/outcome operational persistence, production
  caching/rate limiting, and deployment configuration. Not implemented.
- **A14 (Supervisor UAT / Final Product Acceptance) — LOCKED /
  FUTURE.** End-to-end supervisor acceptance and release-readiness
  decision only — must not become another feature-development bucket.
- Phase 13 (Probability Calibration) — **LOCKED / FUTURE** — no accepted
  predictive probability model exists to calibrate.
- `2025 MODEL PERFORMANCE` = **UNCONSUMED**. No 2025 target statistics,
  model predictions, regression/classification metrics, economic metrics,
  threshold/filter-policy selection, or model selection have been computed
  or used anywhere in the project. The frozen Phase 11 dataset file (reused
  by Phase 12A/12R) may be parsed only for integrity / fold filtering; for
  R2A specifically, no 2025 candle value enters any accepted development
  feature/label/audit row.
- `2026 EXTERNAL HOLDOUT` = **UNTOUCHED**.

The roadmap order was deliberately changed: the deterministic baseline did
not justify building explanation/vision layers before a quantitative
predictive model exists, so quantitative ML work (Phase 11→12→13) is
prioritized first.

## Phase 8 — `baseline-eval-v0.1` BLOCKED (preserved)

Binance never backfilled the 15-minute klines around the 2023-03-24 exchange-wide
Spot trading interruption, so the M15 series has 5 absent kline opens
(`12:45..13:45Z`) for every official symbol and the exact-count contract
(`736344`) cannot be met. Phase 8 forbids filling / interpolating / substituting.
Preserved verbatim: `services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`.

## Phase 8 — `baseline-eval-v0.2` result: NOT_SUPPORTED (accepted)

`186158` accepted signals; BASE-cost net expectancy TP1 ≈ −0.278 R, TP2 ≈
−0.275 R, TP3 ≈ −0.274 R, negative for every symbol/timeframe/side/calendar
year. Overall disposition **`NOT_SUPPORTED`**. The deterministic baseline is
**not deleted** — it is the frozen benchmark predictive ML must beat. Full
evidence: `research/phase8/results/baseline-eval-v0.2/`.

**Post-acceptance correction (D54):** `leakage.py`'s frozen-code audit had a
repo-root path bug that made it report `PASS` unconditionally; fixed
(`c1684de`). Committed evidence/disposition unchanged. See `docs/DECISIONS.md`
D54.

## Research Interlude R1 — Baseline Diagnosis: accepted

`86/86` reconciliation checks OK. Cost drag large relative to R, concentrated
in the smallest risk-distance bins; M15 ≈76% of signals at the smallest
median R and largest cost drag; score monotonicity **MIXED**. Three rule
-redesign candidates each improved discovery net expectancy across all 4
symbols but stayed net-negative, improving 0/4 calendar years — all
`SECONDARY`. External review chose
**`ABANDON_RULE_BASELINE_REDESIGN_AND_PROCEED_TO_ML_RESEARCH`**: quantitative
ML research is prioritized over further rule-threshold tuning. Full evidence:
`research/baseline_diagnosis/results/`.

## Phase 11 — ML Dataset Pipeline (`ml-dataset-v0.1`) — DONE / ACCEPTED

A leakage-resistant meta-labeling dataset: given an accepted
`trend-baseline-v0.1` candidate + `risk-v0.1` plan at closed candle `t`,
predict whether TP1 is reached before SL within the frozen horizon. Reuses
the accepted Phase 3→4→5→7 pipeline and Phase 8's segmented snapshots;
every TP1/TP2/TP3 outcome is taken verbatim from the accepted `BacktestTrade`
— no second barrier resolver. `identity`/`features`/`label`/`audit` kept
explicitly separate. Chronological, purged walk-forward splits
(`ml-chronological-split-v0.1`); no preprocessing/scaler/encoder/rebalancing
in Phase 11. Frozen future holdout (`2026-01-01T00:00:00Z ..
2026-09-01T00:00:00Z`) reserved, never accessed. Changes no production
contract, no Phase 8/R1 evidence.

**Frozen Phase 12 model-input contract** (clarified during acceptance
cleanup, D57): the model input is **both**
- **A.** the 26 numeric/boolean causal columns in `row.features`
  (`MODEL_FEATURE_COLUMNS_V0_1`, no absolute price level), and
- **B.** the 3 categorical context fields in `row.identity` — `symbol`,
  `timeframe`, `side` — known at decision time and a valid model input even
  though they live outside `features`.

No future/audit/label field may enter either component. Categorical
encoding is a Phase 12 concern, fit on **TRAIN data only**; Phase 11 performs
no encoding. `load_labeled_model_rows(...)` (alongside the original
`load_labeled_feature_rows`) returns `(numeric_features, categorical_context,
label, row)` explicitly, so Phase 12 cannot accidentally drop the
categorical fields.

See `docs/ML_DATASET_SPEC.md`, `docs/ML_MODEL_DEVELOPMENT_PROTOCOL.md` (Phase
12 pre-registration, nothing executed), and
`services/engine/research/ml_dataset/results/` for the full methodology and
real-build evidence.

**Real build (42/42 reconciliation checks OK, leakage audit 17/17 PASS,
2026 holdout accessed: NO), unchanged by the acceptance cleanup:** `186158`
candidate rows; `186075` labeled (`83` unavailable — exact match to Phase 8);
positive (TP1 WIN) `22165` / negative `163910` (positive rate ≈ `0.119`, a
meaningfully imbalanced target — not model accuracy). WF1 train/validation
`49652`/`47318` (purged `75`/`38`); WF2 `97045`/`45566` (purged `38`/`58`);
internal refit/test `142649`/`43343` (purged `58`/`25`) — purged rows stay in
the master dataset. Dataset (unchanged):
`vsignal-ml-dataset-v1:2a0225b068e5d5da1e33ecbfe5dea749a409e21bbe026980cd7a7ff7bdfd5d78`.

## Phase 12A — Predictive Model Development (`ml-model-development-v0.1`) — DONE / ACCEPTED

Walk-forward (WF1/WF2) selection over the frozen 26 `MODEL_FEATURE_COLUMNS_V0_1`
+ 3 categorical context fields, reusing `load_labeled_model_rows(...)`
unchanged. Frozen LR grid (3 configs) and XGBoost grid (4 configs); fresh
preprocessing fit per fold (one-hot on frozen canonical categories,
`StandardScaler` TRAIN-only for LR, raw values for XGBoost); frozen
probability-threshold grid (8 values, `MIN_SELECTED_PER_VALIDATION_FOLD =
1000`); economics reuse the accepted Phase 7 `execute()` directly (BASE /
STRESS_MEDIUM, identical to Phase 8). An explicit runtime guard rejects any
row ≥ `2025-01-01T00:00:00Z`, in addition to Phase 11's own 2026 guard.

**Real result:** `BEST_LR_CONFIG = LR_C_10` (mean PR AUC ≈ 0.173);
`BEST_XGB_CONFIG = XGB_D3_LR005` (mean PR AUC ≈ 0.176); both winners' best
threshold = `0.20` (selecting 2149 / 1533 rows in WF1 / WF2 validation — all
thresholds ≥ `0.25` are `THRESHOLD_INELIGIBLE_LOW_SAMPLE`). Preferred:
**`LOGISTIC_REGRESSION` / `LR_C_10` / `0.20`**. The filter improves net
expectancy over the full unfiltered baseline in both folds (WF1 −0.241 vs
baseline −0.362; WF2 −0.131 vs baseline −0.253) but stays net-negative.
Development gate: A✓ E✓ F✓, **B✗ C✗ D✗** →
**`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a valid negative research outcome.
Leakage audit 23/23 PASS; a real second end-to-end run reproduced identical
selected configs/threshold/row-ids (`all_ok=True`). 2025 model performance
UNCONSUMED (no 2025 target/prediction/metric/economic/selection computed or
used; the frozen dataset file may be parsed only for integrity / fold
filtering); 2026 external holdout UNTOUCHED.

Per the Phase 11 preregistration, Phase 12A stops here — the 2025
`INTERNAL_TEST` is not read "to see what happens". Full evidence:
`research/ml_model/results/`, `docs/ML_MODEL_DEVELOPMENT_RESULTS.md`.

**Externally reviewed and accepted** as a valid negative classifier study.

## Phase 12R — Cost-Aware Economic Target (`ml-economic-target-v0.1`) — DONE / ACCEPTED

A separately-versioned target/objective redesign, not an independent
validation: reuses the same accepted `ml-dataset-v0.1` 2022–2024 development
history and the same frozen 26+3 model input as Phase 12A. New primary
target: realized TP1 **BASE net R** taken verbatim from
`row.audit["tp1_net_r_base"]` (`ECONOMIC_TARGET_VERSION =
"tp1-base-net-r-v0.1"`) — never recomputed, never a second cost formula.
Two preregistered regression families — Ridge (3 configs) and XGBoost
Regression (4 configs, same depth/learning-rate grid as Phase 12A's
classifier) — and four preregistered retention (filter) policies (`TOP_05`
/ `TOP_10` / `TOP_20` / `TOP_30`), with cutoffs fit from TRAIN predictions
only (`numpy.quantile(train_pred, 1-fraction, method="higher")`,
`MIN_SELECTED_PER_VALIDATION_FOLD = 1000`). Exact dependency versions
pinned and verified before the real run (`numpy==2.5.3`,
`scikit-learn==1.9.1`, `xgboost==3.4.1`).

**Real result:** `BEST_RIDGE_CONFIG = RIDGE_A_0_1` (mean MAE ≈ 0.829, mean
Spearman ≈ 0.166); `BEST_XGBR_CONFIG = XGBR_D3_LR005` (mean MAE ≈ 0.812,
mean Spearman ≈ 0.209). Both winners' best eligible retention policy is
`TOP_20` (`TOP_05`/`TOP_10` ineligible: < 1000 selected). Preferred:
**`RIDGE_REGRESSION` / `RIDGE_A_0_1` / `TOP_20`** (Ridge tied/edged XGBR on
the frozen ranking). BASE net expectancy stayed negative in both folds
(WF1 ≈ −0.134 R, WF2 ≈ −0.134 R) despite training directly on the after-cost target — net
profit factor < 1 in both folds. Development gate: A✓ E✓ F✓, **B✗ C✗ D✗** →
**`NOT_SUPPORTED_FOR_INTERNAL_TEST`** — a valid negative research outcome,
matching Phase 12A's conclusion under a different objective (the model has
real, positive rank correlation with realized net R — Spearman ≈ 0.19/0.15
in WF1/WF2 — but that ranking signal is not strong enough to produce a
profitable retained subset after costs). Leakage audit: 28 PASS, 1
`NOT_APPLICABLE` (probability calibration does not apply to regression), 0
FAIL, 0 critical FAIL; a real second end-to-end run reproduced identical
frozen selections (`all_ok=True`). 2025 model performance UNCONSUMED (no
2025 target statistics, model predictions, regression/classification
metrics, economic metrics, threshold/filter-policy selection, or model
selection were computed or used; the frozen Phase 11 dataset file may be
parsed only for integrity / fold filtering); 2026 external holdout
UNTOUCHED.

Per §24 of the Phase 12R prompt, a `NOT_SUPPORTED_FOR_INTERNAL_TEST`
disposition is a stop rule: the 2025 `INTERNAL_TEST` is not inspected, and
no further target/model/grid is added "to see what happens". Full
evidence: `research/ml_economic_target/results/`,
`docs/ML_ECONOMIC_TARGET_RESEARCH.md`.

**Externally reviewed and accepted** as a valid negative result, matching
Phase 12A's conclusion under a different objective.

## R2A — Independent Full-Market Direction Dataset (`r2-full-market-dataset-v0.1`) — DONE / ACCEPTED

R2 hypothesis: the ML studies (Phase 12A, Phase 12R) may be constrained
because they only rank/filter candidates already selected by
`trend-baseline-v0.1`, whose candidate universe itself is economically
unsupported (`baseline-eval-v0.2`, `NOT_SUPPORTED`). R2A builds and freezes
an **independent** candidate universe: every closed, feature-ready candle in
the approved 2022–2024 development window is a prediction opportunity —
`trend-baseline-v0.1`/`risk-v0.1` never gate row inclusion, and
`research/r2_dataset/collector.py` never imports or calls
`evaluate_signal()`/`evaluate_risk()` (verified structurally and by a real
test that breaks both and shows identical candidate rows). New independent
model input: 23 causal market-state features
(`R2_FEATURE_COLUMNS_V0_1`) + symbol/timeframe — `side`/`raw_score`/
`technical_score`/`signal_strength` explicitly excluded. New first-touch
direction label: next-bar-open reference, symmetric ±1.0 `ATR14(t)` barriers
(`BUY`=upper first, `SELL`=lower first, `NO_TRADE`=neither within the
complete horizon), reusing the accepted temporal-style horizon
(`M15`/`H1`→12 bars, `H4`→30 bars). Unresolved same-bar ambiguity uses the
accepted lower-timeframe hierarchy (`H4`→`M15`,`H1`; `H1`→`M15`) with the
identical OHLC-consistency contract as Phase 7's own resolver, but —
deliberately diverging from Phase 7's SL-first fallback, which would bias a
symmetric label — an unresolved candle becomes `UNAVAILABLE_AMBIGUOUS`,
**never a guessed direction**. Reuses only the accepted Phase 8 v0.2
segmented snapshots (source identity re-derived from local files and
verified against the frozen id before any row is built) with the 2023
incident segmentation preserved exactly. Builds only 2022–2024; a row whose
deterministic `label_expires_at` would reach 2025-01-01 is marked
`UNAVAILABLE_BOUNDARY` **before `series[index + 1]`, `reference_entry`, the
entry-derived barrier computation, or any future horizon scan is ever
touched** — the boundary guard is a pure function of the analysis candle's
own close time and the frozen horizon, checked first, so no 2025 price is
ever read for such a row and its audit stores no future-derived value
(`reference_entry`/`upper_barrier`/`lower_barrier`/`barrier_distance`/
`occurred_at` all `null`; `atr14` is retained only because it is already
causally available from the analysis `FeatureRow` itself). 2026 untouched.

**Superseded / not accepted:** an earlier build of this dataset
(`vsignal-r2-dataset-v1:38cd94a2ad85c26dd103b487dafcce2499b2f4f21d9c4237f20887781dfeecac`)
read the next-bar entry candle *before* the 2025 boundary check, so a
late-2024 `UNAVAILABLE_BOUNDARY` row's audit could contain values derived
from a 2025 candle — external review caught this before acceptance and
that hash was **never accepted**. Fixed (see D62) and the real dataset
regenerated; the hardened dataset below is the one externally accepted.

**Real result (regenerated, hardened):** `549840` candidate opportunities
(== feature-ready count in every symbol/timeframe/segment cell); `545937`
label-available (`99.29%`), `3903` unavailable (`3611` ambiguous, `216`
boundary, `64` truncated, `12` missing-entry, `0` invalid-barrier).
`BUY=259532` / `SELL=267327` / `NO_TRADE=19078` (directional share ≈
`95.8%`, roughly balanced BUY/SELL — expected from a symmetric barrier;
these counts are unchanged by the boundary fix, which only affects
boundary-row audit contents). WF1 train/validation `181128`/`180933`; WF2
train/validation `362277`/`183444`. Dataset:
`vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c`
(changed from the pre-fix hash above, as expected, because the removed
audit fields are part of the canonical row bytes). Leakage audit 30/30
PASS — item 23 now empirically verifies every `UNAVAILABLE_BOUNDARY` row's
audit contains no non-null future-derived field, not just trusted control
flow. A real second end-to-end build — with source-symbol processing order
reversed — reproduced an identical dataset hash, row IDs, row order, class
distribution, and split manifest. 2025 model performance UNCONSUMED,
including audit metadata for boundary-unavailable rows; 2026 external
holdout UNTOUCHED.

**R2A does not train a predictive model.** Per the prompt, R2A stops at a
reviewed, frozen dataset. **Externally reviewed and accepted** — the
hardened dataset (hash above) is frozen accepted evidence; the pre-fix hash
is explicitly superseded and not accepted. Full evidence:
`research/r2_dataset/results/`, `docs/R2_CANDIDATE_UNIVERSE_SPEC.md`.

## R2B — Full-Market Predictive Model Development (`r2-multiclass-model-v0.1`) — DONE / ACCEPTED

Predictive-model development over the accepted, frozen R2A dataset — no
model/feature/label change, no economic optimization, no calibration.
Multinomial Logistic Regression (`R2_LR_C_0_1`/`R2_LR_C_1`/`R2_LR_C_10`) and
XGBoost multiclass (`R2_XGB_D3_LR005`/`R2_XGB_D3_LR010`/`R2_XGB_D5_LR005`/
`R2_XGB_D5_LR010`) trained on the accepted WF1/WF2 folds only
(`181128`/`180933`/`362277`/`183444`), over the identical accepted 23
causal features + symbol/timeframe input, `class_weight=None`, no
resampling. A frozen, abstaining directional-margin retention policy
(`TOP_05`/`TOP_10`/`TOP_20`/`TOP_30`; TRAIN-only quantile cutoffs) — never
trading P&L.

**Real result:** `BEST_R2_LR_CONFIG = R2_LR_C_10` (mean log loss ≈ 0.8192);
`BEST_R2_XGB_CONFIG = R2_XGB_D3_LR005` (mean log loss ≈ 0.8181). Both clear
the TRAIN-prevalence naive comparator's log loss narrowly in both folds;
**`NO_TRADE` recall is 0 in every configuration** (reported honestly, not
hidden — `NO_TRADE` prevalence is only ≈3-4%). Preferred:
**`XGBOOST_MULTICLASS` / `R2_XGB_D3_LR005` / `TOP_10`** — WF1: `18388`
selected, directional hit rate `50.51%`, Wilson 95% LB `49.78%`; WF2:
`14956` selected, hit rate `51.38%`, Wilson LB `50.58%`. Development gate:
A✓ B✓ **C✗** D✓ E✓ F✓ →
**`NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH`** — the point-estimate hit rate
clears 50% in both folds, but WF1's Wilson lower bound does not, so the
apparent edge is not statistically distinguishable from chance at the
frozen confidence level. Leakage audit 35/35 PASS; a real second
end-to-end development run reproduced identical frozen
selections/cutoffs/row-ids (`all_ok=True`). 2025 model performance
UNCONSUMED; 2026 external holdout UNTOUCHED.

**Predicted-side concentration diagnostic (acceptance-cleanup fix):**
external review found the concentration report computed `by_symbol`/
`by_timeframe` but never `by_predicted_side`, even though the frozen
`CONCENTRATION_WARN_SIDE = 0.70` threshold was already defined. Fixed by
reusing the already-computed preferred fold-policy
`predicted_BUY_count`/`predicted_SELL_count`/`selected_count` — no new
research choice introduced, no change to selection or gate logic. For the
preferred selected subsets: WF1 predicted BUY=6938/SELL=11450 of 18388
selected (≈37.73%/62.27%); WF2 predicted BUY=5573/SELL=9383 of 14956
selected (≈37.26%/62.74%). Neither fold exceeds the `>70%` warning
threshold — no side-concentration warning fires. This omission did not
change the negative disposition; it is a protocol-compliance fix completed
before final acceptance.

**No profitability claim is made.** No stop-loss/take-profit/position-
sizing/fee-threshold/risk-reward/portfolio-allocation/drawdown-gate/profit-
factor/economic-expectancy was defined or optimized. No probability
calibration; no field named "confidence" anywhere in this package. Per the
prompt's stop rule, a `NOT_SUPPORTED_FOR_ECONOMIC_RESEARCH` disposition
means R2B halts here: the 2025 internal test is not opened, and **R2C is
LOCKED / DO NOT RUN** — not next. Do not open 2025; do not start R2C; do
not add another model family; do not retune the label/features/policies on
the same development history merely to search for a passing result. Any
future predictive redesign requires a separate research decision and a new
externally reviewed protocol. Full evidence: `research/r2_model/results/`,
`docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md`.

## Frozen contracts

`git diff 98da38317bac1147b4c8da206c2a024b9001b52f -- services/engine/app
services/engine/alembic services/engine/research/phase8/results
services/engine/research/baseline_diagnosis/results
services/engine/research/ml_dataset/results
services/engine/research/ml_model/results
services/engine/research/ml_economic_target/results
services/engine/research/r2_dataset/results` is **empty** (verified as part
of R2B's leakage audit items 3/4/5, against the R2B starting SHA
`0226a2225bfb4e2a313ba83881ecb78b27029d10`). No new migration, no new HTTP
endpoint, no production inference code. New dependency: none (R2B uses only
existing project dependencies). `services/engine/research/r2_dataset/results/`
and `services/engine/research/r2_model/results/` are now both frozen
evidence — no further regeneration without a new externally reviewed R2
prompt.
