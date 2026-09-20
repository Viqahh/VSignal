"""A6 Daily Market Scanner / Watchlist — frozen product contract (v0.1).

Every field here is derived only from an already-produced, trusted A3A
`DecisionSupportAnalysis` (see `app.scanner.engine`) — this module never
computes a candle, indicator, Technical Bias, or risk value itself, and
never accepts one from a client. There is no `ReferenceQuote`/
`reference_entry`/stop/target field anywhere in this contract: the
scanner answers market-condition questions, not trade-plan questions
(that remains `GET /api/v1/analysis/{symbol}` scope).

`SCANNER_VERSION` describes the scanner's condition mapping, fixed market
universe, and response contract — it is independent of, and never a
substitute for, `feature_version`/`strategy_version`/`risk_version` or
any predictive-model/probability version.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel

from app.market_data.models import DecimalStr
from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.signals.models import Direction

#: A6's own contract version. Never a predictive-model or probability
#: version -- it only describes the scanner's condition enum, fixed
#: four-market universe, and response shape.
SCANNER_VERSION = "daily-scanner-v0.1"

#: The exact, ordered, fixed VSignal market universe A6 scans. Every
#: member is asserted (at import time, below) to be a member of the
#: canonical `app.market_data.symbols.SUPPORTED_SYMBOLS` set -- this is
#: deliberately an explicit tuple, never a `frozenset` iteration (whose
#: order is not a stable contract), so response item order is exact and
#: reproducible.
CANONICAL_SCANNER_UNIVERSE: tuple[str, ...] = (
    "BTCUSDT",
    "ETHUSDT",
    "BNBUSDT",
    "SOLUSDT",
)

for _symbol in CANONICAL_SCANNER_UNIVERSE:
    assert _symbol in SUPPORTED_SYMBOLS, (
        f"A6 scanner universe member {_symbol!r} is not in "
        f"app.market_data.symbols.SUPPORTED_SYMBOLS"
    )
del _symbol


class ScannerItemStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"


class ScannerCondition(StrEnum):
    """The complete, frozen v0.1 condition enum. Every condition is
    derived only from facts already emitted by the accepted A3A
    `DecisionSupportAnalysis` -- no new threshold, score, or weighting is
    introduced here. See `app.scanner.engine.evaluate_conditions()`."""

    TECHNICAL_BIAS_BUY = "TECHNICAL_BIAS_BUY"
    TECHNICAL_BIAS_SELL = "TECHNICAL_BIAS_SELL"
    BREAKOUT_HIGH20 = "BREAKOUT_HIGH20"
    BREAKDOWN_LOW20 = "BREAKDOWN_LOW20"


class ScannerUnavailableReason(StrEnum):
    """Fixed, sanitized allowlist of reasons a scanner item may be
    `UNAVAILABLE`. Never a raw exception message, provider body, URL, or
    stack trace."""

    MARKET_DATA_UNAVAILABLE = "MARKET_DATA_UNAVAILABLE"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    INVALID_MARKET_DATA = "INVALID_MARKET_DATA"
    SCANNER_ITEM_ERROR = "SCANNER_ITEM_ERROR"


class ScannerItem(BaseModel):
    """One canonical market's scanner result. `matched_conditions`/
    `qualifies` carry no ranking/weighting/direction inference beyond the
    frozen v0.1 condition definitions; `qualifies` means only "at least
    one v0.1 condition matched," never "good trade" or "recommended."
    Deliberately has no `confidence`/`probability`/`reference_entry`/
    `stop`/`target`/AI field."""

    model_config = {"frozen": True}

    symbol: str
    timeframe: str
    status: ScannerItemStatus

    market_data_as_of: datetime | None = None
    market_data_provider: str | None = None

    latest_closed_candle_open_time: datetime | None = None
    latest_closed_candle_close_time: datetime | None = None
    latest_closed_candle_close: DecimalStr | None = None

    technical_bias: Direction | None = None
    technical_score: int | None = None
    signal_strength: int | None = None

    rsi14: float | None = None
    adx14: float | None = None
    breakout_high20: bool | None = None
    breakdown_low20: bool | None = None

    quality_notes: tuple[str, ...] = ()

    matched_conditions: tuple[ScannerCondition, ...] = ()
    qualifies: bool = False

    feature_version: str | None = None
    strategy_version: str | None = None

    unavailable_reason: ScannerUnavailableReason | None = None


class DailyScannerResult(BaseModel):
    """One coherent scanner snapshot: every item was evaluated against
    the exact same `scan_reference_time`, and all summary counts are
    derived from this same `items` tuple -- never combined across two
    separate scan generations."""

    model_config = {"frozen": True}

    contract_version: str = SCANNER_VERSION
    scanner_version: str = SCANNER_VERSION

    timeframe: str
    scan_reference_time: datetime

    universe: tuple[str, ...]

    total_markets: int
    available_markets: int
    unavailable_markets: int
    qualifying_markets: int

    items: tuple[ScannerItem, ...]
