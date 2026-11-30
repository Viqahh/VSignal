"""Daily Market Scanner / Watchlist — capability-driven v0.2 contract.

Every field here is derived only from an already-produced, trusted crypto
or cross-asset analysis (see `app.scanner.engine`) — this module never
computes a candle, indicator, Technical Bias, or risk value itself, and
never accepts one from a client. There is no `ReferenceQuote`/
`reference_entry`/stop/target field anywhere in this contract: the
scanner answers market-condition questions, not trade-plan questions
(that remains `GET /api/v1/analysis/{symbol}` scope).

`SCANNER_VERSION` describes the scanner's condition mapping,
capability-derived universe, and response contract — it is independent of, and never a
substitute for, `feature_version`/`strategy_version`/`risk_version` or
any predictive-model/probability version.

D104: beyond plausible primitive types, both `ScannerItem` and
`DailyScannerResult` mechanically enforce their full semantic contract
(canonical symbols/timeframes, AVAILABLE/UNAVAILABLE field-presence
invariants, condition/qualification consistency, exact derived universe/order,
and count consistency) via Pydantic v2 `@model_validator`s — an object
that violates any of these invariants fails to construct at all, rather
than being silently accepted with a merely-plausible shape. This is
scanner-owned hardening only: the scanner builder in
`app.scanner.engine`/`app.api.scanner_service` already produces valid
objects; no scanner calculation was duplicated or altered to make these
validators pass.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, model_validator

from app.cross_asset.capability import DataKind, verified_capabilities_for
from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.cross_asset.mt5_reference import selected_cross_asset_source
from app.market_data.models import DecimalStr
from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.signals.models import Direction
from app.trading_modes.domain import TIMEFRAME_TO_BINANCE_V2

#: A6's own contract version. Never a predictive-model or probability
#: version -- it only describes the scanner's condition enum,
#: capability-derived universe, and response shape.
SCANNER_VERSION = "daily-scanner-v0.2"

#: The exact, ordered crypto base universe. Every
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

ScannerSymbol = str

#: Accepted scanner timeframes shared by the capability-driven universe.
ScannerTimeframe = Literal["M1", "M5", "M15", "M30", "H1", "H4", "D1"]


class ScannerAssetClass(StrEnum):
    CRYPTO = "CRYPTO"
    FOREX = "FOREX"
    METAL = "METAL"
    ENERGY = "ENERGY"
    INDEX = "INDEX"


def eligible_scanner_universe(timeframe: str) -> tuple[str, ...]:
    """Canonical markets with a real accepted OHLC path at ``timeframe``."""
    if timeframe not in TIMEFRAME_TO_BINANCE_V2:
        return ()
    if selected_cross_asset_source() == "MT5_REFERENCE":
        # Each live fetch decides whether this configured source can serve the
        # cell. Unmapped instruments appear explicitly as UNAVAILABLE.
        return (
            *CANONICAL_SCANNER_UNIVERSE,
            *(CANONICAL_INSTRUMENTS if timeframe != "D1" else ()),
        )
    cross_assets = tuple(
        instrument
        for instrument in CANONICAL_INSTRUMENTS
        if any(
            evidence.timeframe == timeframe
            and evidence.data_kind in (DataKind.INTRADAY_CANDLES, DataKind.D1_CANDLES)
            for evidence in verified_capabilities_for(instrument)
        )
    )
    return (*CANONICAL_SCANNER_UNIVERSE, *cross_assets)


def scanner_asset_class(symbol: str) -> ScannerAssetClass:
    if symbol in SUPPORTED_SYMBOLS:
        return ScannerAssetClass.CRYPTO
    return ScannerAssetClass(CANONICAL_INSTRUMENTS[symbol].asset_class.value)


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


#: Fields that must be present (non-`None`) on an `AVAILABLE` item and
#: absent (`None`) on an `UNAVAILABLE` one -- the authoritative
#: market/technical facts an `UNAVAILABLE` item must never carry stale
#: values for.
_ANALYSIS_DERIVED_FIELDS: tuple[str, ...] = (
    "market_data_as_of",
    "market_data_provider",
    "latest_observation",
    "latest_closed_candle_open_time",
    "latest_closed_candle_close_time",
    "latest_closed_candle_close",
    "technical_bias",
    "final_decision",
    "technical_score",
    "signal_strength",
    "rsi14",
    "adx14",
    "breakout_high20",
    "breakdown_low20",
    "feature_version",
    "strategy_version",
)

_AVAILABLE_REQUIRED_FIELDS: tuple[str, ...] = (
    "market_data_as_of",
    "market_data_provider",
    "latest_observation",
    "technical_bias",
    "signal_strength",
    "feature_version",
    "strategy_version",
)


def _expected_conditions(
    *, technical_bias: Direction | None, breakout_high20: bool | None, breakdown_low20: bool | None
) -> tuple[ScannerCondition, ...]:
    """The exact frozen v0.1 condition mapping, in deterministic order --
    the single source of truth for both `ScannerItem`'s own validator and
    `app.scanner.engine.evaluate_conditions()`. Duplicated here narrowly
    (not imported) to keep this module free of a dependency on
    `app.scanner.engine`; both must independently agree, which the
    engine-level tests in `tests/scanner/test_engine.py` already prove
    for real analysis objects."""
    conditions: list[ScannerCondition] = []
    if technical_bias == Direction.BUY:
        conditions.append(ScannerCondition.TECHNICAL_BIAS_BUY)
    elif technical_bias == Direction.SELL:
        conditions.append(ScannerCondition.TECHNICAL_BIAS_SELL)
    if breakout_high20 is True:
        conditions.append(ScannerCondition.BREAKOUT_HIGH20)
    if breakdown_low20 is True:
        conditions.append(ScannerCondition.BREAKDOWN_LOW20)
    return tuple(conditions)


class ScannerItem(BaseModel):
    """One canonical market's scanner result. `matched_conditions`/
    `qualifies` carry no ranking/weighting/direction inference beyond the
    frozen v0.1 condition definitions; `qualifies` means only "at least
    one v0.1 condition matched," never "good trade" or "recommended."
    Deliberately has no `confidence`/`probability`/`reference_entry`/
    `stop`/`target`/AI field.

    D104: mechanically enforces that an `AVAILABLE` item carries every
    analysis-derived fact and no `unavailable_reason`, that an
    `UNAVAILABLE` item carries `unavailable_reason` and nothing else
    (no stale analysis value, no matched condition, `qualifies=False`,
    empty `quality_notes`), and that `matched_conditions`/`qualifies`
    are exactly consistent with the frozen condition mapping. A
    constructed object that violates any of these invariants raises
    `pydantic.ValidationError` -- it can never merely have
    plausible-looking fields."""

    model_config = {"frozen": True, "extra": "forbid"}

    symbol: ScannerSymbol
    asset_class: ScannerAssetClass
    timeframe: ScannerTimeframe
    status: ScannerItemStatus

    market_data_as_of: datetime | None = None
    market_data_provider: str | None = None
    latest_observation: str | None = None

    latest_closed_candle_open_time: datetime | None = None
    latest_closed_candle_close_time: datetime | None = None
    latest_closed_candle_close: DecimalStr | None = None

    technical_bias: Direction | None = None
    final_decision: Direction | None = None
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

    @model_validator(mode="after")
    def _validate_invariants(self) -> ScannerItem:
        if self.symbol not in eligible_scanner_universe(self.timeframe):
            raise ValueError("symbol has no verified OHLC capability at this timeframe")
        if self.asset_class is not scanner_asset_class(self.symbol):
            raise ValueError("asset_class does not match canonical symbol identity")
        if self.status == ScannerItemStatus.AVAILABLE:
            if self.unavailable_reason is not None:
                raise ValueError("an AVAILABLE scanner item must not carry unavailable_reason")
            missing = [
                field for field in _AVAILABLE_REQUIRED_FIELDS if getattr(self, field) is None
            ]
            if missing:
                raise ValueError(
                    f"an AVAILABLE scanner item is missing required field(s): {missing}"
                )
        else:  # UNAVAILABLE
            if self.unavailable_reason is None:
                raise ValueError("an UNAVAILABLE scanner item must carry unavailable_reason")
            present = [f for f in _ANALYSIS_DERIVED_FIELDS if getattr(self, f) is not None]
            if present:
                raise ValueError(
                    f"an UNAVAILABLE scanner item must not carry stale field(s): {present}"
                )
            if self.matched_conditions:
                raise ValueError("an UNAVAILABLE scanner item must have empty matched_conditions")
            if self.qualifies:
                raise ValueError("an UNAVAILABLE scanner item must have qualifies=False")
            if self.quality_notes:
                raise ValueError("an UNAVAILABLE scanner item must have empty quality_notes")

        expected = _expected_conditions(
            technical_bias=self.technical_bias,
            breakout_high20=self.breakout_high20,
            breakdown_low20=self.breakdown_low20,
        )
        if self.matched_conditions != expected:
            raise ValueError(
                "matched_conditions is inconsistent with the frozen v0.1 condition mapping: "
                f"expected {expected!r}, got {self.matched_conditions!r}"
            )
        if self.qualifies != (len(self.matched_conditions) > 0):
            raise ValueError("qualifies is inconsistent with matched_conditions")
        return self


class DailyScannerResult(BaseModel):
    """One coherent scanner snapshot: every item was evaluated against
    the exact same `scan_reference_time`, and all summary counts are
    derived from this same `items` tuple -- never combined across two
    separate scan generations.

    D104: mechanically enforces the exact evidence-backed universe/order,
    exactly one item per eligible canonical symbol, every item's
    `timeframe` matching the result's own `timeframe`, and every summary
    count (`total_markets`/`available_markets`/`unavailable_markets`/
    `qualifying_markets`) being exactly consistent with `items` -- no bad
    count is ever silently corrected; the object simply fails to
    construct."""

    model_config = {"frozen": True, "extra": "forbid"}

    contract_version: Literal["daily-scanner-v0.2"] = SCANNER_VERSION
    scanner_version: Literal["daily-scanner-v0.2"] = SCANNER_VERSION

    timeframe: ScannerTimeframe
    scan_reference_time: datetime

    universe: tuple[str, ...]

    total_markets: int
    available_markets: int
    unavailable_markets: int
    qualifying_markets: int

    items: tuple[ScannerItem, ...]

    @model_validator(mode="after")
    def _validate_invariants(self) -> DailyScannerResult:
        expected_universe = eligible_scanner_universe(self.timeframe)
        if self.universe != expected_universe:
            raise ValueError(
                "universe must equal the exact evidence-backed scanner universe "
                f"in order: expected {expected_universe!r}, got {self.universe!r}"
            )
        if len(self.items) != len(expected_universe):
            raise ValueError(
                f"items must contain exactly {len(expected_universe)} entries, "
                f"got {len(self.items)}"
            )
        item_symbols = tuple(item.symbol for item in self.items)
        if item_symbols != expected_universe:
            raise ValueError(
                "items must be exactly the evidence-backed universe, in canonical order: "
                f"expected {expected_universe!r}, got {item_symbols!r}"
            )
        mismatched_timeframe = [
            item.symbol for item in self.items if item.timeframe != self.timeframe
        ]
        if mismatched_timeframe:
            raise ValueError(
                f"every item.timeframe must equal the result timeframe {self.timeframe!r}; "
                f"mismatched: {mismatched_timeframe}"
            )
        if self.total_markets != len(expected_universe):
            raise ValueError(
                f"total_markets must equal {len(expected_universe)}, got {self.total_markets}"
            )

        available = sum(1 for item in self.items if item.status == ScannerItemStatus.AVAILABLE)
        unavailable = len(self.items) - available
        if self.available_markets != available:
            raise ValueError(
                f"available_markets ({self.available_markets}) is inconsistent with items "
                f"(expected {available})"
            )
        if self.unavailable_markets != unavailable:
            raise ValueError(
                f"unavailable_markets ({self.unavailable_markets}) is inconsistent with items "
                f"(expected {unavailable})"
            )
        if self.available_markets + self.unavailable_markets != len(expected_universe):
            raise ValueError("available_markets + unavailable_markets must equal total_markets")

        qualifying = sum(
            1
            for item in self.items
            if item.status == ScannerItemStatus.AVAILABLE and item.qualifies
        )
        if self.qualifying_markets != qualifying:
            raise ValueError(
                f"qualifying_markets ({self.qualifying_markets}) is inconsistent with items "
                f"(expected {qualifying})"
            )
        return self
