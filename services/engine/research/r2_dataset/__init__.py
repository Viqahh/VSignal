"""R2A — Independent Full-Market Direction Dataset (``r2-full-market-dataset-v0.1``).

Builds a new, independent candidate universe: every closed, feature-ready
candle in the accepted 2022-2024 development window is a prediction
opportunity — ``trend-baseline-v0.1`` and ``risk-v0.1`` never gate row
inclusion. Does not train a model. See ``docs/R2_CANDIDATE_UNIVERSE_SPEC.md``.
"""

from __future__ import annotations

from .protocol import R2_DATASET_PROTOCOL_VERSION

__all__ = ["R2_DATASET_PROTOCOL_VERSION"]
