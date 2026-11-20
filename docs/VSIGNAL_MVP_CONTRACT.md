# VSignal MVP — frozen product contract

Owner-authorized scope freeze for the "complete usable MVP" workstream. This
document is the handoff source of truth for scope and acceptance. Progress,
HEAD and remaining tasks live in `docs/VSIGNAL_MVP_PROGRESS.md`.

Nothing here overrides `docs/RESEARCH_AND_SYSTEM_SPEC.md`. Where the two
disagree, the specification wins and the conflict is reported.

## 1. Baseline

| Fact | Value |
|---|---|
| G8B final local HEAD | `5c37ed5` (`fix(gold): name a policy failure by its type, never by its message`) |
| Verified to contain | G8A (`7c39479` lineage), G8B1 `ecf5a04`, G8B2A `90855ad`, G8B2B `a994078`, final correction `5c37ed5` |
| `origin/main` at start | `4235ec6` (merge of PR #80, `ai_claim_denials` refactor) |
| PR #82 branch | `claude/g8a-monitoring-scheduler-3d1b63` @ `7c394799002f96238fe905ad5cf6e2163f97752d` — **untouched**, GitHub Actions blocked |
| Local G8B branch | `claude/scheduler-crash-loop-protection-4d073b` @ `5c37ed5` — **untouched** |
| This workstream's branch | `claude/heuristic-jemison-918949`, started at `5c37ed5` and merged with `4235ec6` |

`5c37ed5` is **not** an ancestor of `4235ec6`: they diverge at `004fe41`.
The merge commit on this branch is the consolidation point, so neither side's
work is discarded and neither original branch is rewritten.

## 2. Product contract (frozen — do not renegotiate)

1. AI trading signals with technical explanations.
2. Automatic market monitoring for approved instruments/timeframes, initially
   `XAUUSD.m` M15/H1.
3. Automatic MT5 **Demo** BUY/SELL execution when a valid signal and every
   risk gate permit — broker-native authorized execution only.
4. Configurable automatic re-entry, cooldown, SL/TP and money management.
5. Smart alerts for signals, positions, executions, risk and monitoring
   failures.
6. Performance dashboard with results and per-timeframe breakdowns.
7. Website control of monitoring, auto-entry, settings and account status.
8. Individual user accounts, broker connections, settings, journals and
   execution permissions.

Not a signal viewer. Not a prototype. No screen-coordinate clicking. No
fabricated execution. Every pre-existing AI Signal, Chart Review, AI
Explanation, Performance and Gold Monitor feature is preserved.

## 3. Authority invariants (inherited, non-negotiable)

- `CrossAssetAnalysisService` is the **sole** BUY/SELL/NO_TRADE authority.
  Broker evidence may corroborate or block a decision; it never creates,
  flips or re-derives one.
- A `VERIFIED` verdict is never fabricated. Verification requires a
  comparison this engine actually passed, for that candle, under a current
  approval, on fresh evidence.
- Completed candles only. No straddling bar, no slicing, no back-fill of a
  missed candle.
- One attempt per `(timeframe, completed bar)`, claimed durably **before**
  the attempt. A missed cycle is safe; a doubled one is not.
- An unknown execution outcome blocks further sending for that intent.
- No automatic trading on stale evidence, a lost broker connection or an
  uncertain position state.
- Historical backtest results are never mixed with forward/demo outcomes.
- `StarEA` is out of scope and is not modified.
- Live-money execution stays disabled. Real MT5 Demo order sending stays
  disabled until the owner separately approves a bounded Demo UAT.

## 4. Architecture decisions

### D-MVP-1 — multi-user by workspace, not by migration
A multi-tenant Postgres schema would touch frozen contracts and require
migrations. Instead: one platform SQLite database (users, sessions, agents,
alert outbox) plus **one workspace directory per user** holding that user's
own `M15.db` / `H1.db` monitoring journals, approval policies and scheduler
state. `Journal`, `ExecStore`, `run_cycle`, `check` and `auto_tick` already
take paths or connection factories, so they are reused unchanged.

### D-MVP-2 — isolation is derived, never requested
Every workspace path is derived from the **authenticated principal's** user
id. No route accepts a user identifier, in a body, query or header. A
request cannot name another user's workspace because there is no parameter
in which to name one.

### D-MVP-3 — the agent pushes, the backend decides
Vercel cannot reach a user's terminal. The agent runs on the user's own
host, holds a device-bound revocable agent token, and makes **outbound**
calls only. It submits challenge-bound evidence; the backend then runs
analyze → cycle → auto-execution inside that same request, so the decision
and its gates are server-side and the agent never carries a verdict.

### D-MVP-4 — the scheduler is reused, not replaced
G8A/G8B's lifecycle (durable claims, single instance, crash-loop bound,
clock anomaly refusal, sleep/wake recovery, graceful stop, launchd plist) is
the only loop. The agent is a new *step function* injected into that loop,
not a second scheduler.

### D-MVP-5 — alerts are recorded, never silently sent
Push delivery stays disabled. Alerts land in a per-user outbox with explicit
per-channel opt-in, deduplication, and a recorded delivery-failure path.
Enabling a real channel is a separate owner decision.

### D-MVP-6 — the platform surface is disabled by default
`VSIGNAL_PLATFORM_ENABLED=true` is required or every platform route answers
404, matching the existing owner-local Gold boundary.

## 5. Acceptance criteria (synthetic)

| # | Criterion | How it is proved |
|---|---|---|
| 1 | Automatic monitoring works end to end on a synthetic environment | synthetic E2E test: evidence → verification → decision → cycle → journal |
| 2 | Canonical decisions are generated without manual Check Now | the same test, with no `/check` call from a browser |
| 3 | Approved simulated auto-entry works without manual order clicking | E2E asserts a `FILLED` intent with `origin=AUTO` |
| 4 | Risk controls, SL/TP, cooldown, re-entry, kill switch enforced | focused gate tests, each asserting the refusal |
| 5 | The website can control and observe the whole synthetic workflow | web tests against the platform routes |
| 6 | Two independent synthetic users operate with no leakage | isolation test: distinct journals, orders, settings, alerts; cross-token access refused |
| 7 | Alerts and performance reflect recorded events only | outbox and performance derived from stored rows, asserted |
| 8 | Restart and outage tests preserve safety and do not duplicate orders | restart/crash tests asserting one intent per bar |
| 9 | Relevant local tests, build and security checks pass | recorded in the progress file with commands |
| 10 | Remaining external approvals are listed explicitly | §6 below |

Criteria 1-3 and 5-7 are walked in one pass by
`services/engine/tests/platform/test_mvp_acceptance.py`; 4 and 8 by the focused
gate, restart and crash tests beside it; 9 is recorded in the progress file;
10 is §6 below.

Synthetic acceptance does **not** imply real Demo or public-release approval.

## 6. External gates that remain outstanding

These are owner/third-party decisions. Each keeps its specific operation
disabled rather than being worked around.

1. **Monex source-data rights — UNVERIFIED.** Diagnostic access does not
   authorize commercial redistribution or multi-user market-data delivery.
2. Broker UTC/DST proof (G3) and host-clock proof for the account in use.
3. An approved session calendar (D4), monitoring bounds (D5), comparison
   bounds (D3).
4. A non-expired, scoped owner approval naming the authorized monitoring
   window. The G2 diagnostic policy is expired and must not be reused.
5. W2 acceptance of the evidence contract.
6. Re-enabling the real evidence transport (`local_gold_runner.Backend`)
   under its own review, with a real challenge-bound capture path.
7. D6, so a stopped-for-cause monitor can reach the owner at all.
8. A bounded real MT5 **Demo** UAT authorization before any order is sent.
9. Live-money execution authorization — explicitly not sought.
10. Release actions: GitHub push, PR, Actions, Vercel deployment, paid
    provider requests, production database changes.

## 7. Cost and release policy

LOCAL-FIRST is mandatory. Until the owner explicitly approves release
actions there is no push, no PR, no Actions run, no deployment, no paid
provider request, no real broker trading and no production database change.
Work is committed locally with clean boundaries.
