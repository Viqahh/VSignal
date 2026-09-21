"""A9B — Multi-Strategy Core + Deterministic AUTO Router.

A new, additive product-track sibling package accepted by A9A
(``docs/A9_MULTI_STRATEGY_AUTO_ROUTER_DESIGN.md``). It lives entirely
outside the historical research guard's frozen legacy production paths
(``app.market_data`` / ``app.features`` / ``app.signals`` / ``app.risk`` /
``app.backtest``) and outside A8's own ``app.trading_modes`` package, and
never mutates either.

A9B (this package) implements the ``StrategyFamily`` domain
(``domain.py``), the immutable strategy-version registry, ``StrategyDecision``
(``models.py``), the four concrete technical evaluators plus the
provider-neutral ``NewsRoutingContext`` (``strategies.py``), and the
deterministic ``AUTO`` family router (``router.py``). It does not implement
Alpha Vantage, NEWS evaluation, risk-v0.3, or API v3 — those remain A9C
scope.
"""

from __future__ import annotations
