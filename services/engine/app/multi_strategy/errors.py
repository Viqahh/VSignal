"""A9B error hierarchy. Kept separate from market-data/feature/signal/risk
errors, mirroring the accepted per-phase error-class precedent
(``app.signals.errors``, ``app.risk.errors``).

No HTTP status logic lives here — that mapping belongs to a future A9C
HTTP boundary, exactly like A8's accepted `app.trading_modes` -> `app.api`
split.
"""

from __future__ import annotations


class MultiStrategyError(Exception):
    """Base class. Never raised directly."""


class MultiStrategyInputError(MultiStrategyError):
    """The supplied input violates an A9B evaluator/router contract: wrong
    feature/strategy version, non-canonical symbol/timeframe, a corrupted
    ready `FeatureRow` (missing/non-finite required field), an invalid
    breakout/breakdown flag combination, a non-ready row passed to the
    router, or a request for a family A9B does not evaluate directly
    (`AUTO`/`NEWS`).
    """


class UnsupportedStrategyFamilyError(MultiStrategyInputError):
    """An unsupported/unrecognized `strategy_family` value was supplied."""
