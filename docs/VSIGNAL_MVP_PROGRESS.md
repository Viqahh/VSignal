# VSignal MVP — progress and handoff

Companion to `docs/VSIGNAL_MVP_CONTRACT.md`. Updated as work proceeds. If a
session runs out of context, this file plus the contract is enough to resume
without redesign.

## Current position

| Field | Value |
|---|---|
| Branch | `claude/heuristic-jemison-918949` |
| Started from | `5c37ed5` (G8B final local HEAD) merged with `4235ec6` (`origin/main`) |
| HEAD | the release candidate; see `VSIGNAL_MVP_RELEASE_CANDIDATE.md` |
| Milestones | M1–M5 complete on a synthetic deployment |
| State | Synthetic MVP implemented, browser-tested and reviewed locally; one local release candidate prepared. Not pushed, not deployed, not validated against a real broker. |

## What already existed and is verified by its own tests

Inventoried before any change was made, so nothing below is reimplemented.

| Capability | Where | State |
|---|---|---|
| Canonical decision authority | `app/api/cross_asset_analysis_service.py` | accepted, untouched |
| Broker evidence contract, comparison, freshness, quote eligibility | `app/local_gold.py` | accepted |
| Monitoring journal: evidence, views, cycles, watermark, alert ledger | `app/local_gold.py` (`Journal`) | accepted |
| One cycle per completed candle, fail-closed verdicts | `app/local_gold_cycle.py` | accepted |
| Challenge-bound capture, bridge, runner | `app/api/local_gold.py`, `mt5/local_gold_bridge.py`, `mt5/local_gold_runner.py` | accepted; real transport **disabled** |
| Execution settings, risk gates, sizing, order lifecycle, reconciliation, kill switch | `app/local_gold_exec.py` | accepted |
| Simulated broker and read-only MT5 adapter | `app/local_gold_broker.py`, `app/local_gold_mt5_exec.py` | accepted; MT5 send refuses |
| Automatic simulated execution pass | `app/local_gold_auto.py` (`auto_tick`) | accepted; not driven by any loop |
| Operational scheduler: durable claims, single instance, crash-loop bound, clock anomalies, sleep/wake, graceful stop, launchd | `mt5/local_gold_scheduler.py` | accepted (G8A/G8B) |
| Scheduler health reporting | `app/local_gold_scheduler_status.py` | accepted |
| Five-tab owner Gold UI | `apps/web/app/gold/**` | accepted |
| Performance analytics | `app/performance/**`, `apps/web/app/performance/**` | accepted (A12) |

## The real gaps this workstream closes

All six are closed on a synthetic deployment; the work log below says where.

1. **No automatic evidence.** The scheduler drives `/cycle` only. Capture and
   evidence submission happen by hand, and the real transport is disabled.
2. **No automatic decision.** `run_cycle` reads the view a *manual* Check Now
   stored. Without a browser there is no decision for the completed bar.
3. **Auto-execution is not driven.** `auto_tick` exists and is reached only by
   a browser POST to `/exec/auto`.
4. **Single owner.** Everything resolves from process environment variables:
   one journal, one policy, one ledger, one token.
5. **No agent authorization.** The only credential is a static owner token on
   loopback. No device binding, heartbeat or revocation.
6. **Alerts cover signals only.** No monitoring, execution, position or risk
   alerts; no outbox, no opt-in, no delivery-failure path.

## Work log

### 2026-11-11 — baseline consolidation
- Confirmed `5c37ed5` contains G8A/G8B1/G8B2A/G8B2B and the final correction.
- Confirmed `5c37ed5` is not an ancestor of `origin/main` `4235ec6`; they
  diverge at `004fe41`.
- Branched from `5c37ed5` and merged `4235ec6` (clean, `ort`). PR #82's remote
  branch and the local G8B branch are untouched.
- Wrote `docs/VSIGNAL_MVP_CONTRACT.md`.

### 2026-11-11 — M1 automatic evidence monitoring (`b106987`, `1c2c33f`)
- Extracted the evidence ingest contract to `app/local_gold_evidence.py` so the
  owner route and the platform pipeline share one copy of the security-critical
  validation. Behaviour-preserving; proved by the existing local_gold tests.
- `app/api/local_gold.py::check` takes keyword-only injection points
  (`policy_source`, `gateway`); the test that proves no clock can reach the
  comparison was updated to name them and to assert they are keyword-only.
- Added the platform layer: `config` (disabled by default), `identity`
  (scrypt passwords, digest-stored secrets, device-bound agent tokens,
  single-use expiring enrollment, revocation, per-account quota), `workspace`
  (one directory per account, 0o700, journals/policies/ledger resolved from the
  principal), `alerts` (ten kinds, opt-in, dedupe, record-only channel),
  `synthetic` (labelled series, `SYNTHETIC-ONLY` approval, host-witnessed
  capture).
- `app/platform/pipeline.py` joins capture → evidence → decision → cycle →
  automatic entry, with explicit states (`MONITORING_OFF`, `NOT_APPROVED`,
  `EVIDENCE_REFUSED`, `EVIDENCE_NOT_FRESH`, `BUDGET_EXHAUSTED`,
  `BOUNDARY_MOVED`, `OBSERVED`) and the data provenance on every decision.
- `app/api/platform.py` is the whole authenticated surface. No route takes a
  user identifier.

### 2026-11-11 — M2 simulated execution and risk (`1c2c33f`, `31af3f4`)
- The automatic pass runs under the accepted executor: same reservation lock,
  same risk gates, same idempotent intents, same reconciliation. Nothing was
  reimplemented and nothing was relaxed.
- 82 platform tests, including: a direction the account disallowed, no
  connected broker, a disconnect disarming automation, a decision the capture
  does not corroborate, the daily cap, restart after a claim, an interrupted
  attempt never retried, the kill switch.

### 2026-11-11 — M3 the host agent and the website (`4b06eaf`, `8551e9a`)
- `mt5/vsignal_agent.py`: outbound-only, token from the environment only,
  device fingerprint bound at enrollment, deployment confirmation (it refuses a
  deployment whose answer does not match its capture source), approval mirror
  fed from the heartbeat, and the accepted G8A/G8B scheduler as its loop. The
  scheduler gained one optional observer hook that cannot influence scheduling.
- `apps/web/app/api/platform/[...path]/route.ts`: allow-listed server-side
  proxy. The session lives in an httpOnly SameSite=Strict cookie, the page never
  holds a bearer token, POSTs require a same-origin `Origin`, and no agent route
  is reachable from a browser at all.
- `apps/web/app/account/**`: the account console — monitoring per timeframe,
  hosts, execution settings, orders, performance, alerts. It decides nothing.

### 2026-11-11 — M4 isolation and alerts (`31af3f4`, `6a0bcdf`)
- Isolation tests: separate workspaces, journals, ledgers, settings, policies
  and alerts; cross-token and cross-device access refused; revocation
  immediate; enrollment single-use and device-bound.
- Monitoring health: `MONITORING_STOPPED` when a timeframe is switched off, and
  `AGENT_NOT_REPORTING` recorded by the next agent request that ends a silence
  longer than the heartbeat TTL. No backend poller was introduced, so a host
  that is *still* silent shows as `NOT_REPORTING` on the page rather than as an
  alert. Nothing is sent: delivery is record-only and opt-in.

### 2026-11-11 — M5 synthetic acceptance (`d342e35`)
- `services/engine/tests/platform/test_mvp_acceptance.py` walks the product
  contract for two accounts across both timeframes in one pass: observation,
  verification, decision, automatic entry with stop and target, the broker's own
  close settled into the ledger, performance computed from those rows, alerts
  recorded, and neither account reaching the other.
- `apps/web/tests/unit/platformProxy.test.ts` (15) and
  `apps/web/tests/unit/accountConsole.test.tsx` (9).
- `docs/VSIGNAL_MVP_LOCAL_DEMO.md` is the runbook.

## Test evidence

Commands run in this workstream, at `d342e35` (code HEAD; nothing but docs changed after it):

| Command | Result |
|---|---|
| `pytest services/engine/tests/platform services/engine/tests/local_gold tests/mt5 -q` (PYTHONPATH as CI) | 844 passed |
| `ruff check .` in `services/engine` | All checks passed |
| `vitest run` in `apps/web` | 51 files, 793 passed |
| `tsc --noEmit` in `apps/web` | clean |
| `eslint app lib components tests` in `apps/web` | clean |
| `next build --webpack` in `apps/web` | compiled; `/account` and `/api/platform/[...path]` present |

Not run, and why:

- The full engine suite (`services/engine/tests`) was not run end to end in
  this workstream; the suites that this work touches or depends on were. A
  broader regression run belongs at the release-candidate checkpoint.
- `next build` with the default Turbopack bundler fails in this *worktree*
  only: `apps/web/node_modules` is a symlink out of the worktree root and
  Turbopack refuses to follow it. The webpack build is clean. This is an
  environment artifact of the worktree, not a code change.
- Playwright was not run (no browser-driven behaviour was changed).

### 2026-11-12 — local release candidate
- Full engine regression once: 6790 passed, 312 skipped.
- New browser E2E suite (`apps/web/tests/e2e-platform`, its own Playwright
  config) against a real engine, the real proxy and the real agent CLI: 6
  tests, all passing.
- Focused security review; one real weakness fixed (unbounded password
  guessing) and three accepted for a local beta. Three reproducible product
  defects found by the browser run and fixed.
- Screenshots of the running instance in `docs/evidence/`.
- Verdict, evidence and the PR #82 integration plan:
  `docs/VSIGNAL_MVP_RELEASE_CANDIDATE.md`.

## Remaining work after this release candidate

1. A consolidated release candidate incorporating PR #82 and the approved
   `origin/main` changes, prepared without discarding either side. The merge
   that opened this branch is the first half of that; the second half needs the
   owner's decision on how PR #82's remote branch is reconciled.
2. A broad regression run of the full engine suite at that checkpoint.
3. Real-capture transport, real approvals and real Demo sending stay disabled
   until their own gates clear (contract §6).

## Known blockers

External gates are listed in the contract, §6. None of them blocks synthetic
implementation or synthetic acceptance.

## Required human approvals

Nothing in this workstream has been pushed, deployed or run against a paid
provider or a real broker. The approvals the owner still owes are the
contract's §6 list.
