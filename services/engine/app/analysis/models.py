"""Frozen A3A product-domain models: the trusted `ReferenceQuote` input and
the `DecisionSupportAnalysis` snapshot A3A produces.

None of these models are HTTP request DTOs. There is no field here a
client can populate and have trusted as fact merely because its shape
matches — `ReferenceQuote` is constructed only from already-trusted
server-side values (see `errors.InvalidReferenceQuoteError` for its
validity contract), and `DecisionSupportAnalysis` is only ever produced by
`service.build_analysis_snapshot()`, never deserialized from client input.

This snapshot is deterministic technical analysis, not a predictive model,
not a confidence/probability result, and not personalized investment
advice. `TechnicalAnalysis.signal_strength` is the frozen Phase 4
`trend-baseline-v0.1` scoring magnitude (0-100) — it is never a win-rate,
profit-probability, or calibrated confidence value, and `SignalDecision.
confidence` (always `None`) is never exposed as a user-facing confidence
score anywhere in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel

from app.features import FEATURE_VERSION
from app.features.models import FeatureRow
from app.market_data.models import Candle
from app.market_data.symbols import SUPPORTED_SYMBOLS
from app.risk import RISK_VERSION
from app.risk.models import RiskDecision
from app.signals import STRATEGY_VERSION
from app.signals.models import Contribution, Direction

from .errors import InvalidReferenceQuoteError

#: A3A's own analysis-contract version. Independent of, and never a
#: substitute for, `FEATURE_VERSION`/`STRATEGY_VERSION`/`RISK_VERSION` or
#: any A1/A2 contract version — all of those remain the canonical,
#: unmodified constants imported from their own packages.
DECISION_SUPPORT_ANALYSIS_VERSION = "decision-support-analysis-v0.1"


@dataclass(frozen=True)
class ReferenceQuote:
    """A trusted, server-owned reference price quote.

    Never constructed from raw client/HTTP input inside this package —
    there is no HTTP parser here. A future A3B data-source adapter is
    responsible for producing one of these from an authoritative feed
    (e.g. a live Binance quote); no AI-derived value (a Gemini chart
    extraction, an explanation) can construct or masquerade as one, since
    nothing in `app.chart_review`/`app.explanations` is ever consulted
    here. Carries no "authoritative" flag: trustworthiness comes entirely
    from *who is permitted to construct this object* (a trusted internal
    caller), never from a field a caller could set."""

    symbol: str
    price: Decimal
    source: str
    as_of: datetime

    def __post_init__(self) -> None:
        _validate_reference_quote(self)


def _validate_reference_quote(quote: ReferenceQuote) -> None:
    if quote.symbol not in SUPPORTED_SYMBOLS:
        raise InvalidReferenceQuoteError(
            f"unsupported reference quote symbol: {quote.symbol!r}; "
            f"allowed: {', '.join(sorted(SUPPORTED_SYMBOLS))}"
        )
    if not isinstance(quote.price, Decimal) or not quote.price.is_finite():
        raise InvalidReferenceQuoteError(
            f"reference quote price must be a finite Decimal, got {quote.price!r}"
        )
    if quote.price <= 0:
        raise InvalidReferenceQuoteError(
            f"reference quote price must be strictly > 0, got {quote.price}"
        )
    if quote.as_of.utcoffset() != timedelta(0):
        raise InvalidReferenceQuoteError(
            f"reference quote as_of must be a timezone-aware UTC (+00:00) "
            f"datetime, got {quote.as_of!r}"
        )


def build_reference_quote(
    symbol: str, price: Decimal, *, source: str, as_of: datetime
) -> ReferenceQuote:
    """Equivalent to `ReferenceQuote(symbol=symbol, price=price,
    source=source, as_of=as_of)`; provided for call-site readability,
    matching this repository's `build_x(...)` convention for other trusted
    domain inputs."""
    return ReferenceQuote(symbol=symbol, price=price, source=source, as_of=as_of)


class RiskScenarioStatus(StrEnum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE_NO_REFERENCE_ENTRY = "UNAVAILABLE_NO_REFERENCE_ENTRY"


class RiskScenario(BaseModel):
    """A3A's own product-level risk status — deliberately coarser than
    `risk.RiskDecision.direction`. `status` is `AVAILABLE` whenever a
    trusted `ReferenceQuote` existed and `evaluate_risk()` actually ran,
    even if risk-v0.1's own filters (ATR too small, stop too wide, or a
    non-directional Technical Bias) reduced the final `decision.direction`
    to `NO_TRADE` — that is still a completed risk evaluation, carrying
    its own `risk_reasons`, not a missing one. `status` is only
    `UNAVAILABLE_NO_REFERENCE_ENTRY` when no `ReferenceQuote` was supplied
    at all; `candle.close`/a next-bar open/an image-extracted/user-entered
    price is never silently substituted to avoid that status."""

    model_config = {"frozen": True}

    status: RiskScenarioStatus
    analysis_price: Decimal
    reference_entry: Decimal | None = None
    entry_source: str | None = None
    entry_as_of: datetime | None = None
    decision: RiskDecision | None = None


class MarketOverview(BaseModel):
    model_config = {"frozen": True}

    symbol: str
    timeframe: str
    latest_closed_candle: Candle
    features: FeatureRow
    market_data_as_of: datetime
    market_data_provider: str


class TechnicalAnalysis(BaseModel):
    """`technical_bias` is `SignalDecision.direction` renamed for product
    surfacing; `quality_notes` is `SignalDecision.quality_reasons` renamed.
    `signal_strength` (0-100, frozen Phase 4 scoring magnitude) is never
    labeled confidence/win_probability/profit_probability anywhere in this
    model or its field name, and `SignalDecision.confidence` (always
    `None`) is never surfaced here at all."""

    model_config = {"frozen": True}

    technical_bias: Direction
    technical_score: int | None
    signal_strength: int | None
    contributions: tuple[Contribution, ...]
    quality_notes: tuple[str, ...]


class AnalysisVersions(BaseModel):
    """Explicit version provenance for every engine A3A composed. Every
    field here is the canonical, unmodified constant imported from its own
    owning package — never a duplicated literal."""

    model_config = {"frozen": True}

    contract_version: str
    feature_version: str
    strategy_version: str
    risk_version: str


class DecisionSupportAnalysis(BaseModel):
    """The deterministic Decision-Support Analysis Snapshot A3A produces.

    Not a predictive model, not a confidence/probability result, not
    personalized investment advice, and not a client-authored authoritative
    payload — this object is only ever built by
    `service.build_analysis_snapshot()` from trusted server-side inputs."""

    model_config = {"frozen": True}

    contract_version: str
    market_overview: MarketOverview
    technical_analysis: TechnicalAnalysis
    risk_scenario: RiskScenario
    versions: AnalysisVersions


def _canonical_versions() -> AnalysisVersions:
    """Internal helper so `service.py` never hand-types the four version
    literals at the call site — always sourced from the imports above."""
    return AnalysisVersions(
        contract_version=DECISION_SUPPORT_ANALYSIS_VERSION,
        feature_version=FEATURE_VERSION,
        strategy_version=STRATEGY_VERSION,
        risk_version=RISK_VERSION,
    )
