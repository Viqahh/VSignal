"""VSignal Phase 12R — Cost-Aware Economic Target Research
(``ml-economic-target-v0.1``).

A separately-versioned target/objective redesign: trains directly on
realized TP1 BASE net R (``row.audit["tp1_net_r_base"]``) instead of the
Phase 12A binary TP1-success label, to test whether the classifier's target
was misaligned with the actual economic objective. WF1/WF2 development folds
only — never the 2025 ``INTERNAL_TEST`` model-performance or the 2026
external holdout. Research only; no production inference; does not overwrite
``research/ml_model/`` (Phase 12A) or any earlier accepted evidence.
"""

from .protocol import ECONOMIC_MODEL_PROTOCOL_VERSION

__all__ = ["ECONOMIC_MODEL_PROTOCOL_VERSION"]
