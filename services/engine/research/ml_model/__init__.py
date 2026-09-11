"""VSignal Phase 12A — Predictive Model Development (``ml-model-development-v0.1``).

Walk-forward (WF1/WF2) model selection and freeze over the accepted Phase 11
``ml-dataset-v0.1`` candidate universe. Research only — no production
inference code, no 2025 ``INTERNAL_TEST`` access, no 2026 external-holdout
access, no probability calibration. Phase 12B performs the one-shot 2025
internal test later, after external review of this module's frozen output.
"""

from .protocol import ML_MODEL_PROTOCOL_VERSION

__all__ = ["ML_MODEL_PROTOCOL_VERSION"]
