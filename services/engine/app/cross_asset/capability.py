"""Provider capability model and the closed candidate registry (D159).

Two things this module exists to keep apart:

**Canonical product support** -- an instrument is in the accepted
12-instrument universe and VSignal's seven canonical timeframes apply to
it as a *product* concept.

**Provider data capability** -- what a specific free provider can
actually serve for that instrument, per data kind. This is always a
subset, is established only by a controlled live probe, and is never
inferred from the instrument merely existing.

The candidate tickers here are **probe candidates, not accepted
mappings**. They are a closed registry owned by the operator capability
layer: nothing promotes them into ``providers.PROVIDER_MAPPINGS``
automatically, and no caller can supply a ticker of its own.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType

from pydantic import BaseModel

from .domain import CANONICAL_INSTRUMENTS

__all__ = [
    "DataKind",
    "CapabilityStatus",
    "CandidateProbe",
    "CapabilityResult",
    "TWELVE_DATA_CANDIDATES",
    "ALPHA_VANTAGE_CANDIDATES",
    "FMP_INDEX_CANDIDATES",
    "PROBE_PLAN",
    "VERIFIED_CAPABILITIES",
    "verified_capabilities_for",
]


class DataKind(StrEnum):
    """What a provider can serve, not what the product defines."""

    #: Real OHLC bars at one of the intraday canonical timeframes.
    INTRADAY_CANDLES = "INTRADAY_CANDLES"
    #: Real OHLC bars at D1 -- all four price fields genuinely supplied.
    D1_CANDLES = "D1_CANDLES"
    #: One current/reference price. Not a bar.
    SPOT_QUOTE = "SPOT_QUOTE"
    #: A published daily series of single values. Not OHLC.
    DAILY_REFERENCE = "DAILY_REFERENCE"
    #: Nothing this provider can serve for this instrument.
    UNAVAILABLE = "UNAVAILABLE"


class CapabilityStatus(StrEnum):
    """The outcome of one controlled capability probe."""

    #: The provider served the data kind under its free tier.
    PASS = "PASS"
    #: The provider answered, but refused this instrument or data kind --
    #: typically a plan/entitlement boundary. **Never a reason to upgrade.**
    ENTITLEMENT_UNAVAILABLE = "ENTITLEMENT_UNAVAILABLE"
    #: The provider blocked the request (rate limit, auth rejection, or a
    #: transport/format failure). Distinct from a clean entitlement no.
    BLOCKED = "BLOCKED"
    #: No credential configured, so **no request was made at all**.
    CREDENTIAL_MISSING = "CREDENTIAL_MISSING"
    #: Not probed in this run.
    NOT_PROBED = "NOT_PROBED"


class CandidateProbe(BaseModel):
    """One planned probe: provider + instrument + data kind + candidate.

    ``candidate_ticker`` is the provider's spelling under test. It is
    never VSignal's identity and never becomes one without a separate,
    explicit acceptance.
    """

    model_config = {"frozen": True}

    provider: str
    instrument: str
    data_kind: DataKind
    candidate_ticker: str
    #: Canonical timeframe, for candle probes only.
    timeframe: str | None = None


class CapabilityResult(BaseModel):
    """A probe outcome, carrying only operator-safe fields.

    No price, no raw payload, no URL, no header and no credential -- the
    point of a capability probe is *whether* data can be served, not the
    data itself.
    """

    model_config = {"frozen": True}

    provider: str
    instrument: str
    data_kind: DataKind
    status: CapabilityStatus
    #: Number of rows/points the provider returned, when it returned any.
    sample_count: int = 0
    #: Safe latest timestamp or date, ISO-8601, when applicable.
    latest_observation: str | None = None
    #: One short, sanitized sentence. Never provider text verbatim.
    note: str | None = None


# --- closed candidate registries ------------------------------------------

#: Twelve Data probe candidates. The four FX majors are the documented
#: free-tier case; XAU/XAG/WTI/XBR appear in the vendor's wider universe
#: but their free entitlement differs, so they are probed, never assumed.
TWELVE_DATA_CANDIDATES: Mapping[str, str] = MappingProxyType(
    {
        "EURUSD": "EUR/USD",
        "GBPUSD": "GBP/USD",
        "USDJPY": "USD/JPY",
        "AUDUSD": "AUD/USD",
        "XAUUSD": "XAU/USD",
        "XAGUSD": "XAG/USD",
        "WTIUSD": "WTI/USD",
        "BRENTUSD": "XBR/USD",
    }
)

#: Alpha Vantage probe candidates, as (endpoint-relevant symbol) only.
#: Metals go through the FX surface; oil through its own benchmark
#: endpoints, which return a single value per date -- never OHLC.
ALPHA_VANTAGE_CANDIDATES: Mapping[str, str] = MappingProxyType(
    {
        "XAUUSD": "XAU",
        "XAGUSD": "XAG",
        "WTIUSD": "WTI",
        "BRENTUSD": "BRENT",
    }
)

#: Financial Modeling Prep cash-index probe candidates.
#:
#: These are index symbols, **never** their tracking ETFs. `SPY` for
#: `SPX`, `QQQ` for `NDX` and `DIA` for `DJI` are different instruments
#: with different prices, and substituting one would be fabricated data.
FMP_INDEX_CANDIDATES: Mapping[str, str] = MappingProxyType(
    {
        "SPX": "^GSPC",
        "NDX": "^NDX",
        "DJI": "^DJI",
        "DAX40": "^GDAXI",
    }
)

#: Forbidden substitutes, asserted in tests so a future edit cannot
#: quietly introduce one.
FORBIDDEN_INDEX_SUBSTITUTES: frozenset[str] = frozenset(
    {"SPY", "QQQ", "DIA", "IVV", "VOO", "EXS1", "ES", "NQ", "YM", "FDAX"}
)

# Every candidate names a canonical instrument; no registry invents one.
for _registry in (
    TWELVE_DATA_CANDIDATES,
    ALPHA_VANTAGE_CANDIDATES,
    FMP_INDEX_CANDIDATES,
):
    assert set(_registry).issubset(set(CANONICAL_INSTRUMENTS))

#: The fixed probe plan for one zero-cost acceptance run. Ordered, closed
#: and budget-bounded: exactly one request per entry, no retries.
PROBE_PLAN: tuple[CandidateProbe, ...] = (
    # Twelve Data: one intraday probe per candidate instrument.
    *(
        CandidateProbe(
            provider="TWELVE_DATA",
            instrument=instrument,
            data_kind=DataKind.INTRADAY_CANDLES,
            candidate_ticker=ticker,
            timeframe="M15",
        )
        for instrument, ticker in TWELVE_DATA_CANDIDATES.items()
    ),
    # Alpha Vantage: metals spot, metals daily, oil daily benchmarks.
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="XAUUSD",
        data_kind=DataKind.SPOT_QUOTE, candidate_ticker="XAU",
    ),
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="XAGUSD",
        data_kind=DataKind.SPOT_QUOTE, candidate_ticker="XAG",
    ),
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="XAUUSD",
        data_kind=DataKind.D1_CANDLES, candidate_ticker="XAU", timeframe="D1",
    ),
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="XAGUSD",
        data_kind=DataKind.D1_CANDLES, candidate_ticker="XAG", timeframe="D1",
    ),
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="WTIUSD",
        data_kind=DataKind.DAILY_REFERENCE, candidate_ticker="WTI",
    ),
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="BRENTUSD",
        data_kind=DataKind.DAILY_REFERENCE, candidate_ticker="BRENT",
    ),
    # FMP: one EOD probe per cash index. D1 only -- no intraday claim.
    *(
        CandidateProbe(
            provider="FMP",
            instrument=instrument,
            data_kind=DataKind.D1_CANDLES,
            candidate_ticker=ticker,
            timeframe="D1",
        )
        for instrument, ticker in FMP_INDEX_CANDIDATES.items()
    ),
)


#: Capabilities **verified by a controlled live probe** and accepted as
#: evidence. Empty entries are the honest default: an instrument gains a
#: capability here only after a real provider request returned real data
#: for it, never from configuration, documentation or a candidate
#: registry. The catalog reads this; it never performs a request itself.
#:
#: D159 live evidence, from one controlled free-tier pass:
#:
#: * ``WTIUSD`` / ``BRENTUSD`` -- Alpha Vantage served the published daily
#:   benchmark. ``DAILY_REFERENCE`` only: one value per date, so no candle
#:   and no intraday capability is implied.
#: * ``XAUUSD`` / ``XAGUSD`` -- **inconclusive**, not denied. The free-tier
#:   daily request budget was exhausted mid-run (the key is shared with the
#:   accepted A9 NEWS provider), so these probes were blocked before any
#:   verdict. Nothing is recorded for them.
#: * Twelve Data and FMP -- **no credential configured**, so they were never
#:   contacted and have nothing verified.
#:
#: See docs/CROSS_ASSET_ZERO_COST_DATA.md.
VERIFIED_CAPABILITIES: Mapping[str, tuple[DataKind, ...]] = MappingProxyType(
    {
        **{instrument: () for instrument in CANONICAL_INSTRUMENTS},
        "WTIUSD": (DataKind.DAILY_REFERENCE,),
        "BRENTUSD": (DataKind.DAILY_REFERENCE,),
    }
)


def verified_capabilities_for(instrument: str) -> tuple[DataKind, ...]:
    return VERIFIED_CAPABILITIES.get(instrument, ())
