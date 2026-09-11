"""Economic evaluation — reuses Phase 12A's accepted economics machinery
directly (§19), which itself reuses the accepted Phase 7 ``execute()``.
Never a second cost formula, never a second implementation.
"""

from __future__ import annotations

from research.ml_model.economics import (
    BASE_CONFIG,
    STRESS_MEDIUM_CONFIG,
    _pair,  # noqa: F401 (re-export for tests)
    concentration_for_subset,
    economics_for_subset,
    reprice_row,
    retention_rate,
)

__all__ = [
    "BASE_CONFIG",
    "STRESS_MEDIUM_CONFIG",
    "concentration_for_subset",
    "economics_for_subset",
    "reprice_row",
    "retention_rate",
]
