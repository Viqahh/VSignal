"""VSignal Research Interlude R1 — Baseline Diagnosis (``baseline-diagnosis-v0.1``).

Diagnosis / hypothesis-generation only. It reuses the accepted, unchanged
Phase 3 -> 4 -> 5 -> 7 pipeline and the already-accepted Phase 8
``baseline-eval-v0.2`` segmented dataset, enriches each accepted historical
trade with diagnostic fields ``BacktestTrade`` intentionally does not persist,
and answers *why* the frozen ``trend-baseline-v0.1`` baseline's small pre-cost
edge disappears after modeled costs.

It changes no production contract (``features-v0.1`` / ``trend-baseline-v0.1``
/ ``risk-v0.1`` / ``backtest-v0.1`` / ``baseline-eval-v0.2``), never touches the
frozen 2026-01-01..2026-09-01 holdout, and generates at most three candidate
hypotheses for a later, genuinely out-of-sample review. No candidate is
implemented here.
"""

from .protocol import DIAGNOSIS_VERSION

__all__ = ["DIAGNOSIS_VERSION"]
