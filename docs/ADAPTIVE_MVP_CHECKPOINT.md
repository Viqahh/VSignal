# Adaptive Trading MVP — checkpoint

Owner-authorized integrated MVP (24 Nov 2026). Branch `claude/adaptive-trading-mvp`, worktree
`~/VSignal-worktrees/adaptive-trading-mvp`, base `f9812b4`. Offline only: no merge, deployment,
live order, UAT/runtime, credential or owner-policy change.

## Done / accepted evidence
- Data: Monex-Demo XAUUSD.m M1 bid + spread, 2022-05..2026-11, decoded read-only from the local
  terminal (`research/adaptive_mvp/data.py`). Server clock = New York + 7 h, verified against the
  sealed UTC H1 reference for all 32 months of 2022-2024 (median |diff| 0.09-0.16 USD).
- Pre-registration frozen: `services/engine/research/adaptive_mvp/preregistration.json`.
- Simulator + canonical-parity / no-lookahead / conservative-fill tests (7 pass).

- Matrix (240 configurations, 2022-25), frozen selection, holdout 2026 scored once: **both timeframes
  REJECTED**. Report: `ADAPTIVE_MVP_RESEARCH_REPORT.md`; raw: `research/adaptive_mvp/results/`.
- Rejected candidates: M15 `MTF+BREAKOUT / ATR3_2R`; H1 `MTF+BREAKOUT / FIX_TF` (closest). Filters,
  break-even, trailing, time exits: not promoted.
- Settings, limits view, UI, tests: `ADAPTIVE_MVP_ACCEPTANCE.md`. Guide and Perba 12 gap written.

## Frozen criteria
`preregistration.json` (`acceptance`), digest pinned in `results/frozen_selection.json`.

## Completion run (after review of `32cd6ce`)
- Lock-level re-entry, owner-policy limits, publication entry-count fix, walk-forward audit, Demo-like
  costs, shadow framework with frozen H1 candidate + control, UI labels, docs.
- Extra rejected/diagnostic: walk-forward FULL_ELIGIBILITY reading (post-hoc, H1 only) is a lead, not a pass.
- Plan: `ADAPTIVE_SHADOW_AND_RESEARCH_PLAN.md`.

## Final targeted corrections (after `0cb3482`)
- Owner limit in the locked re-entry ceiling; enforced shadow stopping rule and immutable verdict.
  Frozen candidates, engine digest, pre-registration and holdout unchanged.

## Runtime integration and shadow setup (24 Nov 2026)
- PR 94 merged as `f8a75d0`; local runtime refreshed to it, backup and migration verified, execution
  DISABLED, kill ON, send constants off. Evidence: `ADAPTIVE_MVP_RUNTIME_AND_SHADOW.md`.
- Shadow collector built and rehearsed, not installed. Performance figures split by evidence class.

## Collector activation (24 Nov 2026)
- PR 95 merged as `9867841`; runtime refreshed to it, state verified against backup, execution DISABLED,
  kill ON, auto entry off, send constants off. Performance separation verified in the installed release.
- Collector installed by the owner and verified: `SHADOW_COLLECTOR_OPERATIONS.md`. State `NOT_OPEN`.

## Gold Monitor UI/UX (24 Nov 2026)
- PR 97 merged as `7d50ed0` and installed; PR 96 closed as superseded, its documentation is included. Runtime evidence:
  `GOLD_MONITOR_UI_UX_CHECKPOINT.md`.

## Strategy Intelligence MVP (25 Nov 2026)
- 108 pre-registered configurations in five families; `NO_CANDIDATE_PASSED`. Events blocked by data. No shadow candidate,
  product, policy or runtime change. Report: `STRATEGY_INTELLIGENCE_REPORT.md`.
- Broker ticks decoded read-only; spread by hour measured. Swap still unknown.
- Data defect: M1 history of 2 Oct 2023 - 26 Jan 2024 is hourly. Accepted 2022-25 figures carry this caveat; not re-run.

## Master roadmap — everything still open
| # | Item | State | Needs |
|---|---|---|---|
| 1 | H1 shadow candidate to its frozen gates (100 trades and 180 days, or 25 May 2028) | collecting from 25 Nov | default MetaTrader connected |
| 2 | Confirm first scheduled run, wake/login run and first forward append | pending | time |
| 3 | Offsite copy of the shadow ledger | open | owner |
| 4 | Send-capable EA on the isolated terminal; owner policy valid to 2 Dec 2026, 23:59 WIB (verified read-only in the installed policy; PR 96's 1 Dec was before the renewal) | open | owner decision |
| 5 | Signed-in check of the installed Gold Monitor page | done 24 Nov 2026 on `7d50ed0` (owner signed in; view only) | - |
| 6 | Monex Pasal 9 disclosure; regulator and amendments; 5-year ledger retention | open | owner, counsel |
| 7 | Broker swap evidence; spread and slippage by time of day from ticks | partly done: spread and quote movement measured on 900,151 ticks; swap and slippage open | owner reads swap specification; more ticks; Demo fills |
| 8 | Session-structure signals; D1-W1 trend/carry | tested and rejected (24 + 12 configurations); carry not testable | futures curve or swap; longer history |
| 9 | Cross-market drivers; dated event archive | USD proxy tested and rejected (24); DXY, real yields and events blocked by data | download approval (FRED/ALFRED, free) or paid source |
| 10 | EA stop modification (break-even, trailing) | blocked | a candidate passing shadow first |
| 11 | Phase 4B-2 controlled Demo Auto Trading beyond the 24 Nov session | not authorized | owner; no validated strategy |
| 12 | 24-hour / 24-7 read-only monitoring | not authorized | owner |
| 13 | Phase 4C VPS / online | not authorized | owner |
| 14 | Gold Monitor UI/UX MVP | done: merged and installed as `7d50ed0` | - |
| 15 | Three older engine tests with outdated expectations; two mt5 tests that depend on run order | known | small cleanup |
| 16 | A2C, A12 closeout, A13 release lineage | unchanged | see `CURRENT_PHASE.md` |
| 17 | Strategy Intelligence MVP: next roadmap phase after 14 | PR review: `NO_CANDIDATE_PASSED` | owner review |
| 18 | Smart Alerts, including MT5 Mobile sending | not started; alerts stay record-only | owner |
| 19 | Self-service operation, then 24/7 monitoring (12) and VPS (13) | not started | owner |
| 20 | Shadow results in Kinerja: needs an authorized API | not started | owner |

## Next exact action
Owner: review the Strategy Intelligence PR; decide whether the 2022-25 figures shown in Kinerja get a data caveat.
Separately: read `shadow_collector.py status` after 26 Nov 12:30 WIB.
