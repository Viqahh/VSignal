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

from pydantic import BaseModel, model_validator

from .domain import CANONICAL_INSTRUMENTS, CROSS_ASSET_TIMEFRAMES

__all__ = [
    "DataKind",
    "CapabilityStatus",
    "CandidateProbe",
    "CapabilityResult",
    "TWELVE_DATA_CANDIDATES",
    "ALPHA_VANTAGE_CANDIDATES",
    "FMP_INDEX_CANDIDATES",
    "MASSIVE_CANDIDATES",
    "CTRADER_CANDIDATES",
    "D163F1_PROBE_PLAN",
    "PROBE_PLAN",
    "VERIFIED_CAPABILITIES",
    "verified_capabilities_for",
    "CapabilityEvidence",
    "EvidenceScope",
    "evidence_from_result",
    "INTRADAY_TIMEFRAMES",
    "KNOWN_PROVIDER_IDS",
    "NEVER_IMPLICIT_PROVIDERS",
]


#: Canonical intraday timeframes -- the seven-timeframe product universe
#: minus ``D1``, which has its own data kind.
INTRADAY_TIMEFRAMES: tuple[str, ...] = tuple(
    timeframe for timeframe in CROSS_ASSET_TIMEFRAMES if timeframe != "D1"
)

#: Providers this boundary knows. Evidence naming anything else is a bug,
#: not a new provider.
KNOWN_PROVIDER_IDS: frozenset[str] = frozenset(
    # MT5_BROKER is the monitored terminal itself -- MT5, not any one broker.
    # It is a source of candles like any other here; being the broker is what
    # makes it primary for GOLD, not what makes it special to this boundary.
    {"TWELVE_DATA", "ALPHA_VANTAGE", "FMP", "MASSIVE", "CTRADER", "MT5_BROKER", "MT5_REFERENCE"}
)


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
    #: The exact canonical timeframe probed, as **structured data**. A
    #: timeframe recorded only in ``note`` cannot be validated or copied
    #: into evidence without someone re-typing it.
    timeframe: str | None = None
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

#: Alpha Vantage probe candidates, as the endpoint-relevant symbol only.
#: Metals use the dedicated ``GOLD_SILVER_SPOT``/``GOLD_SILVER_HISTORY``
#: commodity endpoints -- never the FX surface, since a metal is not a
#: currency pair -- and oil its own benchmark endpoints. All of them
#: return a single value per date or moment, never OHLC.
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

#: Massive's documented canonical spot-metal pairs and free-tier NDX cash
#: index. SPX/DJI are deliberately absent because Massive documents them as
#: paid-tier only; oil futures and any DAX lookalike are forbidden substitutes.
MASSIVE_CANDIDATES: Mapping[str, str] = MappingProxyType(
    {
        "XAUUSD": "C:XAUUSD",
        "XAGUSD": "C:XAGUSD",
        "NDX": "I:NDX",
    }
)

#: cTrader candidate spellings on the authorized FP Markets demo account.
#:
#: These happen to look like VSignal identities, which is exactly why the
#: mapping is written out rather than assumed: ``XAGUSD`` is the broker's
#: own spelling that coincides with ours, and ``US100`` is the broker's
#: spelling of its own Nasdaq-100 CFD -- it is **not** a spelling of
#: ``NDX``. Nothing here resolves a canonical instrument to a provider
#: symbol for a *different* instrument.
CTRADER_CANDIDATES: Mapping[str, str] = MappingProxyType(
    {
        "XAGUSD": "XAGUSD",
        "US100": "US100",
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
    MASSIVE_CANDIDATES,
    CTRADER_CANDIDATES,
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
    # GOLD_SILVER_HISTORY is a daily close/reference series, not a
    # verified OHLC feed, so the probe asks for exactly that and no candle
    # capability is ever claimed from it.
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="XAUUSD",
        data_kind=DataKind.DAILY_REFERENCE, candidate_ticker="XAU",
    ),
    CandidateProbe(
        provider="ALPHA_VANTAGE", instrument="XAGUSD",
        data_kind=DataKind.DAILY_REFERENCE, candidate_ticker="XAG",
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

#: D163F.1 probes only remaining cells with an official zero-cost candidate.
#: Accepted D163F cells are absent by construction, as is the previously
#: blocked Twelve Data XAUUSD/D1 request.
D163F1_PROBE_PLAN: tuple[CandidateProbe, ...] = tuple(
    CandidateProbe(
        provider="MASSIVE",
        instrument=instrument,
        data_kind=(
            DataKind.D1_CANDLES
            if timeframe == "D1"
            else DataKind.INTRADAY_CANDLES
        ),
        candidate_ticker=MASSIVE_CANDIDATES[instrument],
        timeframe=timeframe,
    )
    for instrument, timeframes in {
        "XAUUSD": ("D1",),
        "XAGUSD": CROSS_ASSET_TIMEFRAMES,
        "NDX": CROSS_ASSET_TIMEFRAMES,
    }.items()
    for timeframe in timeframes
)


#: Capabilities **verified by a controlled live probe** and accepted as
#: evidence. Empty entries are the honest default: an instrument gains a
#: capability here only after a real provider request returned real data
#: for it, never from configuration, documentation or a candidate
#: registry. The catalog reads this; it never performs a request itself.
#:
class EvidenceScope(StrEnum):
    """How a capability came to be believed."""

    #: Observed in a controlled zero-cost operator preflight run.
    CONTROLLED_PREFLIGHT = "CONTROLLED_PREFLIGHT"
    #: Observed in an owner-authorized read-only capture from the owner's own
    #: broker terminal. Same standard -- real data really returned -- but it
    #: is not a vendor preflight and is not described as one.
    AUTHORIZED_BROKER_CAPTURE = "AUTHORIZED_BROKER_CAPTURE"
    #: A request succeeded against the configured dedicated reference terminal.
    RUNTIME_OBSERVATION = "RUNTIME_OBSERVATION"


class CapabilityEvidence(BaseModel):
    """One verified capability, with the facts that make it meaningful.

    A bare ``DataKind`` is lossy in two ways that matter. It drops **which
    provider** served the data -- so an Alpha Vantage reference series and
    a Twelve Data candle feed become indistinguishable -- and it drops
    **which timeframe** was actually probed, which invites reading one
    ``M15`` response as "intraday works". Both are kept here, and
    ``timeframe`` is ``None`` only where the data kind genuinely has no
    timeframe (a spot quote, a daily reference series).
    """

    model_config = {"frozen": True}

    provider: str
    instrument: str
    data_kind: DataKind
    #: The exact canonical timeframe verified, or ``None`` when the data
    #: kind has none. **A value here means that timeframe only.**
    timeframe: str | None = None
    scope: EvidenceScope = EvidenceScope.CONTROLLED_PREFLIGHT
    #: The task that observed it, so evidence stays auditable.
    verified_in: str

    @model_validator(mode="after")
    def _check(self) -> CapabilityEvidence:
        """Relational rules, so a malformed record cannot exist.

        The timeframe/data-kind pairing is the point: a `SPOT_QUOTE` with
        a timeframe, or an `INTRADAY_CANDLES` without one, would each
        overstate what was observed.
        """
        if self.instrument not in CANONICAL_INSTRUMENTS:
            raise ValueError(f"instrument '{self.instrument}' is not canonical")
        if self.provider not in KNOWN_PROVIDER_IDS:
            raise ValueError(f"provider '{self.provider}' is not a known provider")
        if not self.verified_in.strip():
            raise ValueError("verified_in must be non-blank")
        if not isinstance(self.scope, EvidenceScope):
            raise ValueError("scope must be an EvidenceScope")

        if self.data_kind is DataKind.UNAVAILABLE:
            raise ValueError("UNAVAILABLE is never verified evidence")
        if self.data_kind is DataKind.INTRADAY_CANDLES:
            if self.timeframe not in INTRADAY_TIMEFRAMES:
                raise ValueError(
                    "INTRADAY_CANDLES requires one canonical intraday timeframe "
                    f"({', '.join(INTRADAY_TIMEFRAMES)})"
                )
        elif self.data_kind is DataKind.D1_CANDLES:
            if self.timeframe != "D1":
                raise ValueError("D1_CANDLES requires timeframe 'D1'")
        elif self.timeframe is not None:
            raise ValueError(
                f"{self.data_kind.value} has no timeframe; it must be None"
            )
        return self


def evidence_from_result(
    result: CapabilityResult, *, verified_in: str
) -> CapabilityEvidence:
    """Convert a **PASS** probe result into evidence, field by field.

    Pure, and deliberately the only supported path: hand-transcribing a
    result into evidence is where a provider or timeframe silently drifts
    from what was actually observed.

    Anything other than ``PASS`` is refused. A blocked, rate-limited,
    unentitled or unconfigured probe observed nothing, so it cannot become
    evidence of anything.
    """
    if result.status is not CapabilityStatus.PASS:
        raise ValueError(
            f"only a PASS result is evidence; got {result.status.value}"
        )
    return CapabilityEvidence(
        provider=result.provider,
        instrument=result.instrument,
        data_kind=result.data_kind,
        timeframe=result.timeframe,
        scope=EvidenceScope.CONTROLLED_PREFLIGHT,
        verified_in=verified_in,
    )


def _accepted_evidence(
    *,
    provider: str,
    instrument: str,
    data_kind: DataKind,
    timeframe: str | None,
    verified_in: str,
) -> CapabilityEvidence:
    """Record one accepted PASS through the same result conversion path."""
    return evidence_from_result(
        CapabilityResult(
            provider=provider,
            instrument=instrument,
            data_kind=data_kind,
            timeframe=timeframe,
            status=CapabilityStatus.PASS,
        ),
        verified_in=verified_in,
    )


def _broker_capture_evidence(
    *, instrument: str, timeframe: str, verified_in: str
) -> CapabilityEvidence:
    """One capability observed by capturing the owner's own MT5 terminal.

    The standard is the registry's own: real data really returned. AM1E
    captured one completed M15 candle and one completed H1 candle of real
    XAUUSD.m data from the isolated terminal, so the terminal is a verified
    intraday candle source for Gold -- which is what broker-first monitoring
    runs on.
    """
    return CapabilityEvidence(
        provider="MT5_BROKER",
        instrument=instrument,
        data_kind=DataKind.INTRADAY_CANDLES,
        timeframe=timeframe,
        scope=EvidenceScope.AUTHORIZED_BROKER_CAPTURE,
        verified_in=verified_in,
    )


def _d163f_twelve_evidence(
    instrument: str, *, include_d1: bool
) -> tuple[CapabilityEvidence, ...]:
    timeframes = (
        "M1",
        "M5",
        "M30",
        "H1",
        "H4",
        *(("D1",) if include_d1 else ()),
    )
    return tuple(
        _accepted_evidence(
            provider="TWELVE_DATA",
            instrument=instrument,
            data_kind=(
                DataKind.D1_CANDLES
                if timeframe == "D1"
                else DataKind.INTRADAY_CANDLES
            ),
            timeframe=timeframe,
            verified_in="D163F",
        )
        for timeframe in timeframes
    )


def _massive_ohlc_evidence(
    instrument: str, timeframes: tuple[str, ...]
) -> tuple[CapabilityEvidence, ...]:
    """Massive OHLC cells that are live-usable, not merely served.

    D163F.1 probed all seven canonical timeframes for ``XAGUSD`` and
    ``NDX`` and recorded a PASS for each, because each returned 120
    genuine OHLC bars. That established *provider capability* and was
    then read as runtime capability, which it is not: the live recovery
    audit found that a Massive aggregate response contains **no bar from
    the current UTC day at all**. On 2026-09-24 the newest ``XAGUSD``
    M1 bar was ``2026-09-23T23:59:00Z``; on 2026-09-30 it was
    ``2026-09-29T23:59:00Z``. The feed publishes a UTC day only once that
    day is complete.

    Intraday analysis on such a feed is therefore never operating on the
    current session, and its age grows from zero to twenty-four hours
    across each UTC day -- so an intraday cell passes
    ``runtime._validate_freshness`` or fails it purely as a function of
    the hour the request happens to arrive. That is what production hit:
    ``XAGUSD`` and ``NDX`` intraday Analysis failed closed with
    ``CROSS_ASSET_STALE_DATA``. Those cells are not evidence of live
    capability and are not recorded here.

    ``D1`` is kept because a completed previous-session daily bar is what
    a daily bar *is*: it was live-audited at one day old, well inside the
    unchanged ``D1_MAX_SESSION_AGE_DAYS`` budget, and it is the same
    Massive daily route ``XAUUSD`` already runs on.
    """
    return tuple(
        _accepted_evidence(
            provider="MASSIVE",
            instrument=instrument,
            data_kind=(
                DataKind.D1_CANDLES
                if timeframe == "D1"
                else DataKind.INTRADAY_CANDLES
            ),
            timeframe=timeframe,
            verified_in="D163F.1",
        )
        for timeframe in timeframes
    )


def _ctrader_ohlc_evidence(instrument: str) -> tuple[CapabilityEvidence, ...]:
    """All seven canonical timeframes, each individually live-verified.

    This is the only registry entry in the package that covers the full
    canonical timeframe set, so it is worth saying why it is not the same
    mistake D163F.1 made with Massive. The cTrader probe measured
    *freshness*, not merely that bars came back: the newest closed M1 bar
    was 22 seconds old and the newest closed M5/M15/M30/H1 bar 3 minutes
    old, on a feed that carries the current session. Every cell was
    checked against the unchanged ``runtime._validate_freshness``
    individually -- no cell was inferred from another.
    """
    return tuple(
        _accepted_evidence(
            provider="CTRADER",
            instrument=instrument,
            data_kind=(
                DataKind.D1_CANDLES
                if timeframe == "D1"
                else DataKind.INTRADAY_CANDLES
            ),
            timeframe=timeframe,
            verified_in="CTRADER_LIVE_RECOVERY",
        )
        for timeframe in CROSS_ASSET_TIMEFRAMES
    )


#: Capabilities **verified by a controlled live probe** and accepted as
#: evidence. An instrument gains an entry only after a real provider
#: request returned real data for it -- never from configuration,
#: documentation or a candidate registry.
#:
#: D159 live evidence, from one controlled free-tier pass:
#:
#: * ``WTIUSD`` / ``BRENTUSD`` -- Alpha Vantage served the published daily
#:   benchmark. ``DAILY_REFERENCE`` only: one value per date, so no candle
#:   and no intraday capability is implied.
#: * ``XAUUSD`` / ``XAGUSD`` -- **inconclusive, not denied.** The free-tier
#:   daily request budget was exhausted mid-run (the key is shared with the
#:   accepted A9 NEWS provider), so these probes were blocked before any
#:   verdict. Nothing is recorded for them.
#: * Twelve Data and FMP -- **no credential configured**, so they were never
#:   contacted and have nothing verified.
#:
#: D160 re-recorded this same D159 observation as evidence records; it made
#: no new provider request. D162 preserved those records and added only the
#: three PASS observations from its single controlled run. D163A preserved
#: all earlier evidence and added its five PASS observations. D163D added the
#: XAGUSD daily reference PASS only. See
#: docs/CROSS_ASSET_ZERO_COST_DATA.md.
#:
#: The cTrader live recovery then moved XAGUSD to a genuinely real-time
#: broker feed across all seven cells, introduced US100 as its own identity,
#: and retired NDX's live claim. See ``_ctrader_ohlc_evidence``.
#:
#: The live market-data recovery audit had previously **removed** the D163F.1
#: Massive intraday cells for XAGUSD and NDX. Nothing was re-probed away on a whim:
#: those cells were live-re-audited, found to carry no current-UTC-day bar,
#: and were the direct cause of production Analysis failing closed with
#: ``CROSS_ASSET_STALE_DATA``. See ``_massive_ohlc_evidence``. No freshness
#: threshold was changed to accommodate them.
VERIFIED_CAPABILITIES: Mapping[str, tuple[CapabilityEvidence, ...]] = MappingProxyType(
    {
        **{instrument: () for instrument in CANONICAL_INSTRUMENTS},
        "EURUSD": (
            _accepted_evidence(
                provider="TWELVE_DATA",
                instrument="EURUSD",
                data_kind=DataKind.INTRADAY_CANDLES,
                timeframe="M15",
                verified_in="D163A1",
            ),
            *_d163f_twelve_evidence("EURUSD", include_d1=True),
        ),
        "GBPUSD": (
            _accepted_evidence(
                provider="TWELVE_DATA",
                instrument="GBPUSD",
                data_kind=DataKind.INTRADAY_CANDLES,
                timeframe="M15",
                verified_in="D163A1",
            ),
            *_d163f_twelve_evidence("GBPUSD", include_d1=True),
        ),
        "USDJPY": (
            _accepted_evidence(
                provider="TWELVE_DATA",
                instrument="USDJPY",
                data_kind=DataKind.INTRADAY_CANDLES,
                timeframe="M15",
                verified_in="D163A1",
            ),
            *_d163f_twelve_evidence("USDJPY", include_d1=True),
        ),
        "AUDUSD": (
            _accepted_evidence(
                provider="TWELVE_DATA",
                instrument="AUDUSD",
                data_kind=DataKind.INTRADAY_CANDLES,
                timeframe="M15",
                verified_in="D163A1",
            ),
            *_d163f_twelve_evidence("AUDUSD", include_d1=True),
        ),
        "XAUUSD": (
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="XAUUSD",
                data_kind=DataKind.SPOT_QUOTE,
                timeframe=None,
                verified_in="D162",
            ),
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="XAUUSD",
                data_kind=DataKind.SPOT_QUOTE,
                timeframe=None,
                verified_in="D163A",
            ),
            _accepted_evidence(
                provider="TWELVE_DATA",
                instrument="XAUUSD",
                data_kind=DataKind.INTRADAY_CANDLES,
                timeframe="M15",
                verified_in="D163A1",
            ),
            *_d163f_twelve_evidence("XAUUSD", include_d1=False),
            *_massive_ohlc_evidence("XAUUSD", ("D1",)),
            # Last, and never resolved implicitly: broker-first monitoring
            # names this source, nothing lands on it by accident.
            _broker_capture_evidence(
                instrument="XAUUSD", timeframe="M15", verified_in="AM1E"
            ),
            _broker_capture_evidence(
                instrument="XAUUSD", timeframe="H1", verified_in="AM1E"
            ),
        ),
        "XAGUSD": (
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="XAGUSD",
                data_kind=DataKind.DAILY_REFERENCE,
                timeframe=None,
                verified_in="D163D",
            ),
            *_ctrader_ohlc_evidence("XAGUSD"),
        ),
        "WTIUSD": (
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="WTIUSD",
                data_kind=DataKind.DAILY_REFERENCE,
                timeframe=None,
                verified_in="D159",
            ),
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="WTIUSD",
                data_kind=DataKind.DAILY_REFERENCE,
                timeframe=None,
                verified_in="D162",
            ),
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="WTIUSD",
                data_kind=DataKind.DAILY_REFERENCE,
                timeframe=None,
                verified_in="D163A",
            ),
        ),
        "BRENTUSD": (
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="BRENTUSD",
                data_kind=DataKind.DAILY_REFERENCE,
                timeframe=None,
                verified_in="D159",
            ),
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="BRENTUSD",
                data_kind=DataKind.DAILY_REFERENCE,
                timeframe=None,
                verified_in="D162",
            ),
            _accepted_evidence(
                provider="ALPHA_VANTAGE",
                instrument="BRENTUSD",
                data_kind=DataKind.DAILY_REFERENCE,
                timeframe=None,
                verified_in="D163A",
            ),
        ),
        "SPX": (
            _accepted_evidence(
                provider="FMP",
                instrument="SPX",
                data_kind=DataKind.D1_CANDLES,
                timeframe="D1",
                verified_in="D163A",
            ),
        ),
        "DJI": (
            _accepted_evidence(
                provider="FMP",
                instrument="DJI",
                data_kind=DataKind.D1_CANDLES,
                timeframe="D1",
                verified_in="D163A",
            ),
        ),
        # NDX keeps its canonical identity and has **no** live evidence: the
        # live Nasdaq-100 product is US100, and NDX is deliberately not an
        # alias for it. Its Massive D1 bars were genuine, but a D1-only
        # official index alongside a fully fresh broker product is a
        # confusing half-capability, so the live claim is retired rather
        # than left to compete with US100. Reinstating it means re-recording
        # Massive D1 evidence here, explicitly.
        "NDX": (),
        "US100": _ctrader_ohlc_evidence("US100"),
    }
)


#: The monitored MT5 terminal never takes part in implicit resolution. It is
#: the owner's own broker, chosen deliberately for broker-first monitoring,
#: never a fallback something else can land on by accident.
NEVER_IMPLICIT_PROVIDERS: frozenset[str] = frozenset({"MT5_BROKER", "MT5_REFERENCE"})

# Exactly one provider may back each (instrument, OHLC data kind, timeframe)
# cell. Runtime dispatch resolves a cell by scanning evidence and taking the
# match, so two providers for one cell would make the served feed depend on
# evidence ordering rather than on a decision -- and XAUUSD is already a
# genuinely mixed-provider instrument (Twelve Data intraday, Massive D1), so
# this is not hypothetical. Asserted at import, like the candidate registries
# above, so a future promotion cannot introduce ambiguity silently.
#
# `NEVER_IMPLICIT_PROVIDERS` are excluded because they are unreachable without
# a caller naming them, so they cannot make an implicit resolution ambiguous.
_OHLC_KINDS = (DataKind.INTRADAY_CANDLES, DataKind.D1_CANDLES)
for _instrument, _records in VERIFIED_CAPABILITIES.items():
    _cells = [
        (record.data_kind, record.timeframe)
        for record in _records
        if record.data_kind in _OHLC_KINDS
        and record.provider not in NEVER_IMPLICIT_PROVIDERS
    ]
    assert len(_cells) == len(set(_cells)), (
        f"{_instrument} has more than one provider for the same OHLC cell"
    )


def verified_capabilities_for(instrument: str) -> tuple[CapabilityEvidence, ...]:
    return VERIFIED_CAPABILITIES.get(instrument, ())
