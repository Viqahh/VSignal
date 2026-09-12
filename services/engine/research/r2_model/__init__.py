"""R2B — Full-Market Predictive Model Development (``r2-multiclass-model-v0.1``).

Predictive-model development over the accepted, frozen R2A full-market
dataset
(``vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c``).
Trains a multinomial Logistic Regression and an XGBoost multiclass model on
the frozen WF1/WF2 development folds only; evaluates a frozen, abstaining
directional-margin retention policy. No profitability claim, no economic
optimization, no calibration, no 2025/2026 access. See
``docs/R2_PREDICTIVE_MODEL_DEVELOPMENT.md``.
"""

from __future__ import annotations

from .protocol import R2_MODEL_PROTOCOL_VERSION

__all__ = ["R2_MODEL_PROTOCOL_VERSION"]
