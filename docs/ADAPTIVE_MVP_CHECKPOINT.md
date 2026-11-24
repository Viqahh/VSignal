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

## Next exact action
Owner reviews the collector PR, then follows the owner steps in that document.

## Later
- PR 95 merged as `9867841`. Gold Monitor UI/UX: `GOLD_MONITOR_UI_UX_CHECKPOINT.md`.
