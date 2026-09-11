"""VSignal Phase 11 — ML Dataset Pipeline (``ml-dataset-v0.1``).

A leakage-resistant meta-labeling dataset over the already-accepted
``trend-baseline-v0.1`` / ``risk-v0.1`` candidate universe (the accepted
Phase 8 v0.2 segmented snapshots and ``186158`` accepted trades). Produces a
versioned research artifact only — no model is trained here, no new
production contract is introduced, and the frozen 2026 holdout is never
accessed.
"""

from .protocol import DATASET_PROTOCOL_VERSION

__all__ = ["DATASET_PROTOCOL_VERSION"]
