"""A8B — Expanded-Timeframe Foundation.

A new, additive product-track sibling package accepted by A8A
(``docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md``). It lives entirely
outside the historical research guard's frozen legacy production paths
(``app.market_data`` / ``app.features`` / ``app.signals`` / ``app.risk`` /
``app.backtest``) and never mutates them.

This package implements only A8B: the expanded seven-timeframe /
``TradingStyle`` domain (``domain.py``), v2 market-data acquisition
(``acquisition.py``), and ``features-v0.2`` (``features.py``). A8C
(``risk-v0.2``, ``decision-support-analysis-v0.2``, the
``GET /api/v2/analysis/{symbol}`` HTTP boundary) is not implemented here.
"""

from __future__ import annotations
