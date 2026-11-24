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

## Next exact action
Owner PR review. Head commit: see the PR. Do not re-open the 2026 holdout for tuning; new candidates
need forward/shadow data.
