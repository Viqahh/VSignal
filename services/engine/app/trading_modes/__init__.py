"""A8 — Expanded-Timeframe + Trading-Style Engine v2 (A8B + A8C).

A new, additive product-track sibling package accepted by A8A
(``docs/A8_EXPANDED_TIMEFRAME_TRADING_STYLE_DESIGN.md``). It lives entirely
outside the historical research guard's frozen legacy production paths
(``app.market_data`` / ``app.features`` / ``app.signals`` / ``app.risk`` /
``app.backtest``) and never mutates them.

A8B (``docs/A8B_EXPANDED_TIMEFRAME_FOUNDATION.md``) implemented the
expanded seven-timeframe / ``TradingStyle`` domain (``domain.py``), v2
market-data acquisition (``acquisition.py``), and ``features-v0.2``
(``features.py``). A8C (``docs/A8C_TRADING_STYLE_RISK_ANALYSIS_V2.md``)
adds the ``trend-baseline-v0.2`` compatibility evaluator (``signal.py``),
``risk-v0.2`` (``risk.py``), and ``decision-support-analysis-v0.2``
(``analysis.py``). Neither slice implements `StrategyFamily`/`AUTO`
(A9), forward outcome tracking, or Performance UI.
"""

from __future__ import annotations
