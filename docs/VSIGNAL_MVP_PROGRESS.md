# VSignal MVP — progress and handoff

Companion to `docs/VSIGNAL_MVP_CONTRACT.md`. Updated as work proceeds. If a
session runs out of context, this file plus the contract is enough to resume
without redesign.

## Current position

| Field | Value |
|---|---|
| Branch | `claude/heuristic-jemison-918949` |
| Started from | `5c37ed5` (G8B final local HEAD) merged with `4235ec6` (`origin/main`) |
| Milestone | M1 — automatic evidence monitoring |
| State | IN PROGRESS |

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

## Known blockers

External gates are listed in the contract, §6. None of them blocks synthetic
implementation or synthetic acceptance.

## Required human approvals

Nothing in this workstream has been pushed, deployed or run against a paid
provider or a real broker. The approvals the owner still owes are the
contract's §6 list.
