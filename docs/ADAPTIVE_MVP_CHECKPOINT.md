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

## Next exact action
Run `python -m research.adaptive_mvp.experiment` (2022-2025 only), then freeze the selection,
then `python -m research.adaptive_mvp.holdout` exactly once.
