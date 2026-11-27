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

## Strategy Intelligence V1 and V2 (25 Nov 2026)
- V1: PR 99 closed without merge (`6e2c33f`), 108 configurations, `NO_CANDIDATE_PASSED`; evidence carried unchanged
  (`STRATEGY_INTELLIGENCE_REPORT.md`). Ticks decoded, spread by hour measured.
- V2: `NO_CANDIDATE_PASSED` (32 configurations, real yields and as-released broad dollar). Protocol frozen in `62c5a00`.
  `STRATEGY_INTELLIGENCE_V2_REPORT.md`.
- Data defect (2 Oct 2023 - 26 Jan 2024, hourly rows in M1): quarantined dataset v2, recovery sensitivity, Adaptive
  figures corrected beside the originals, notice in Kinerja. Verdict lineage and frozen shadow candidates unchanged.
- Open: owner actions in the V2 report (broker history and swap, macro permission, paid data).
- External discovery and feasibility gate: `NO_GO`, no experiment run, research closed until new data exists:
  `QUANT_DISCOVERY_REPORT.md`.
- Research next action (owner): merge decision on PR 100. Data actions stay optional.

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
| 8 | Session-structure signals; D1-W1 trend/carry | V1 tested and rejected (24 + 12); carry not testable | longer history, swap, futures curve |
| 9 | Cross-market drivers; dated event archive | USD proxy (V1) and real yields / broad dollar (V2) rejected; events blocked | owner: permission, download or paid source |
| 10 | EA stop modification (break-even, trailing) | blocked | a candidate passing shadow first |
| 11 | Phase 4B-2 controlled Demo Auto Trading beyond the 24 Nov session | not authorized | owner; no validated strategy |
| 12 | 24-hour / 24-7 read-only monitoring | not authorized | owner |
| 13 | Phase 4C VPS / online | not authorized | owner |
| 14 | Gold Monitor UI/UX MVP | done: merged and installed as `7d50ed0` | - |
| 15 | Three older engine tests with outdated expectations; two mt5 tests that depend on run order | known | small cleanup |
| 16 | A2C, A12 closeout, A13 release lineage | unchanged | see `CURRENT_PHASE.md` |
| 17 | Strategy Intelligence MVP: next roadmap phase after 14 | Q1 and Q2 completed (`NO_CANDIDATE_PASSED`), Q3 completed (`NO_GO`), Q4 deferred: see the research track | new evidence or data |
| 18 | Smart Alerts, including MT5 Mobile sending | installed; one handset test live verified; sending off: `SMART_ALERTS_P1.md` | ongoing delivery needs its own authorization |
| 19 | Self-service operation, then 24/7 monitoring (12) and VPS (13) | not started | owner |
| 20 | Shadow results in Kinerja: authorized read-only API and two-section UI | implementation in research/dashboard PR; local account binding required | owner sets binding on collector host after merge |

## Quantitative Research track (25 Nov 2026, independent of Product Development)
| Phase | Scope | State |
|---|---|---|
| Q1 | Strategy Intelligence V1 | COMPLETED: `NO_CANDIDATE_PASSED` |
| Q2 | Strategy Intelligence V2 | COMPLETED: `NO_CANDIDATE_PASSED` |
| Q3 | Consolidated discovery | COMPLETED: `NO_GO` (owner accepted) |
| Q4 | Further discovery or validation | DEFERRED: insufficient qualifying evidence |
| Q5 | Frozen H1 forward shadow (rows 1-2) | RUNNING |
| Q6 | Promotion of a validated candidate | BLOCKED: no validated candidate |

Row 17 and the older "authorize Strategy Intelligence" text below are closed by this table; Q4 reopens only on new evidence or data.

## Product Development track (25 Nov 2026, independent of quantitative research PR 99/100)
| Phase | Scope | State |
|---|---|---|
| P1 | Smart Alerts and MT5 Mobile notifications (row 18) | installed; one handset test live verified (`CONTINUOUS_OPERATION_P4.md`) |
| P2 | Multi-broker MT5 integration | installed, Monex and Markets4you live read-only verified: `MULTI_BROKER_P2.md` |
| P3 | Self-service operation (row 19), plus the P1 notification defects | complete, installed, live verified: `SELF_SERVICE_P3.md` |
| P4 | 24/7 monitoring and recovery (row 12), desktop control panel | installed, short live verification passed; 24 h soak DEFERRED until Windows VPS deployment: `CONTINUOUS_OPERATION_P4.md` |
| P5 | Integrated MVP: MT5 multi-asset market data, Binance integration, centralized API, Windows VPS deployment readiness | LOCKED until P4X owner acceptance and explicit PR #111 merge approval |
| P6 | Production readiness and compliance (row 6); no public historical dashboard development | not started |

Supervisor requirement for P2, recorded during P1 and not implemented there: add Markets4you (E-Global MT5 Demo) beside
Monex, including a USD 1,000 Demo account, and allow future compatible MT5 brokers. Keep Monex working, accounts isolated
and the shadow collector as it is. Add no new Monex-specific hardcoding (P1 added none). The 20 rows above stay.

## Next exact action
Owner: review P2 (`MULTI_BROKER_P2.md`); confirm lawful Markets4you access with counsel. Earlier entry, still valid where open: Owner: authorize Strategy Intelligence MVP (17) or another row. Separately: read `shadow_collector.py status` after 25 Nov 00:30 WIB and after 26 Nov 12:30 WIB.
