"""A11B forward-tracking domain vocabulary (frozen by A11A, D168).

A11 owns `FORWARD_OBSERVED`. `historical_evaluation.EvidenceClass`
deliberately keeps `HISTORICAL_SIMULATED` as its only member, so the
historical package can never emit a forward evidence class; this module is
the only place the forward one exists.

Vocabulary only. A11B defines and persists these names; the resolver
semantics behind them belong to A11C.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from types import MappingProxyType
from typing import NamedTuple

#: Frozen A11A identities.
FORWARD_SIGNAL_IDENTITY_VERSION = "forward-signal-v0.1"
FORWARD_OPPORTUNITY_IDENTITY_VERSION = "forward-opportunity-v0.1"
FORWARD_OUTCOME_POLICY_VERSION = "forward-outcome-policy-v0.1"
FORWARD_SESSION_POLICY_VERSION = "forward-session-policy-v0.1"

#: Literal used wherever a surface genuinely does not expose a version
#: field. Never a guessed or invented value.
ABSENT_VERSION = "NONE"

#: The two observed surfaces' analysis contract versions.
#:
#: Declared here rather than imported from the runtime **on purpose**.
#: `app.cross_asset.runtime` transitively imports the provider adapters and
#: therefore `httpx`, so importing it for a string constant would make this
#: identity/persistence core reach a live HTTP client -- the exact defect
#: A10B6 recorded as Caveat R2, reintroduced in new code. Drift is prevented
#: instead by a test that asserts these equal the runtime values, so the two
#: cannot diverge silently while production code stays provider-free.
CRYPTO_V3_ANALYSIS_CONTRACT_VERSION = "decision-support-analysis-v0.3"
CROSS_ASSET_ANALYSIS_CONTRACT_VERSION = "cross-asset-analysis-v0.1"


class ForwardEvidenceClass(StrEnum):
    """A11 produces `FORWARD_OBSERVED` evidence and nothing else.

    `HISTORICAL_SIMULATED` is deliberately **not** a member: no forward
    record may ever carry it, and no historical record may ever be
    relabeled into this class. There is no conversion path either way.
    """

    FORWARD_OBSERVED = "FORWARD_OBSERVED"


class ForwardSurface(StrEnum):
    """The runtime surfaces A11 v0.1 observes.

    Legacy v1/v2 analysis is outside A11 v0.1 entirely, so it has no member
    here -- a surface the slice never observes must not be nameable.
    """

    CRYPTO_V3 = "CRYPTO_V3"
    CROSS_ASSET = "CROSS_ASSET"


class AnchorKind(StrEnum):
    """Source-native decision anchors for opportunity identity.

    A date-keyed surface keeps its date. Converting one to midnight UTC
    would invent an observation instant the runtime never published.
    """

    BAR_OPEN_UTC = "BAR_OPEN_UTC"
    SESSION_DATE = "SESSION_DATE"
    OBSERVED_DATE = "OBSERVED_DATE"


class OpportunityDisposition(StrEnum):
    """What happened to one observed decision slot.

    `SURFACE_NOT_TRACKABLE` covers only **observed** current cross-asset
    surfaces excluded from tracking -- date-keyed `D1` and
    `DAILY_REFERENCE`. Legacy v1/v2 is not here because A11 v0.1 never
    observes it, and a disposition the runtime cannot emit has no place in
    a frozen vocabulary.
    """

    TRACKED_SIGNAL = "TRACKED_SIGNAL"
    NO_TRADE = "NO_TRADE"
    ANALYSIS_UNAVAILABLE = "ANALYSIS_UNAVAILABLE"
    SURFACE_NOT_TRACKABLE = "SURFACE_NOT_TRACKABLE"
    PLAN_ALREADY_EXPIRED = "PLAN_ALREADY_EXPIRED"


class ForwardLifecycleState(StrEnum):
    """The six accepted lifecycle states.

    `CANCELLED`/`INVALID` are deliberately absent: no runtime case exists,
    and an unreachable state is a place for inconvenient outcomes to hide.
    A11B persists these; A11C owns the transitions.
    """

    SEALED = "SEALED"
    ACTIVE = "ACTIVE"
    PARTIALLY_RESOLVED = "PARTIALLY_RESOLVED"
    RESOLVED = "RESOLVED"
    EXPIRED = "EXPIRED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class ForwardTargetState(StrEnum):
    """The six accepted per-target outcome states.

    Declared locally with exactly the accepted values rather than imported,
    because production forward-tracking code must not import
    `historical_evaluation`. A test-only parity assertion pins these to
    `historical_evaluation.domain.TargetState`, so the two vocabularies
    cannot drift while the package stays free of that dependency.

    `OPEN` is reachable here: A10 evaluated a closed window and never
    produced it, but a forward signal is genuinely open until resolved.
    """

    OPEN = "OPEN"
    TP_HIT = "TP_HIT"
    SL_HIT = "SL_HIT"
    EXPIRED = "EXPIRED"
    AMBIGUOUS = "AMBIGUOUS"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class ForwardEventType(StrEnum):
    """The frozen A11A event vocabulary.

    `EVIDENCE_INGESTED` and `EVIDENCE_EVALUATED` are distinct on purpose: a
    bar that arrives while an earlier gap blocks progression is ingested,
    never evaluated. A11B stores these; A11C emits them.
    """

    EVIDENCE_INGESTED = "EVIDENCE_INGESTED"
    EVIDENCE_EVALUATED = "EVIDENCE_EVALUATED"
    EVIDENCE_CONFLICT = "EVIDENCE_CONFLICT"
    TARGET_RESOLVED = "TARGET_RESOLVED"
    STOP_HIT = "STOP_HIT"
    GAP_RECORDED = "GAP_RECORDED"
    EVIDENCE_UNAVAILABLE = "EVIDENCE_UNAVAILABLE"
    SESSION_UNVERIFIED = "SESSION_UNVERIFIED"
    ACQUISITION_COVERAGE = "ACQUISITION_COVERAGE"
    LATE_EVIDENCE_IGNORED = "LATE_EVIDENCE_IGNORED"
    EXPIRED = "EXPIRED"
    STATE_CHANGED = "STATE_CHANGED"


#: The single cross-asset target level, reusing the accepted A10 label.
#: Never aliased to `TP1`, and no TP2/TP3 is fabricated for it.
CROSS_ASSET_TARGET_LEVEL = "PRIMARY"

#: Crypto `risk-v0.3` target levels, in stable order.
CRYPTO_TARGET_LEVELS = ("1", "2", "3")


class ForwardTrackingError(ValueError):
    """A11B contract violation.

    A `ValueError` on purpose. The identity helpers are also the trust
    boundary the models validate through, so when one of them refuses a row
    pydantic must be able to collect it as a validation error rather than
    letting it escape the model constructor as an unrelated exception type.
    """


#: The frozen A11A §1.4 trackable-surface matrix, enforced as a trust
#: boundary rather than left to the caller (P1-21).
#:
#: Without this a `CROSS_ASSET` signal on date-keyed `D1`, a cross-asset plan
#: carrying crypto's TP1/TP2/TP3, or a crypto plan carrying the cross-asset
#: `PRIMARY` level were all constructible -- each forbidden by the accepted
#: contract, and each would make a resolver invent a verdict the surface
#: cannot support. This is not a new compatibility matrix: it is §1.4
#: transcribed.
CRYPTO_ASSET_FAMILY = "CRYPTO"

#: Crypto v3 accepts all seven canonical timeframes; cross-asset tracking is
#: exactly `CROSS_ASSET_TIMEFRAMES` minus `D1`, which the runtime keys by
#: **date** and which §1.4 therefore excludes from tracking entirely.
CRYPTO_V3_TRACKED_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
CROSS_ASSET_TRACKED_TIMEFRAMES = ("M1", "M5", "M15", "M30", "H1", "H4")

#: `AssetClass` without `CRYPTO`, which remains the accepted
#: `app.market_data.symbols` universe and is not re-modelled cross-asset.
CROSS_ASSET_ASSET_FAMILIES = ("FOREX", "METAL", "ENERGY", "INDEX")

#: The canonical cross-asset instrument -> asset class relation (P1-38).
#:
#: Checking only that `asset_family` was *one of* the four left the
#: relationship unproven, so `instrument="SPX"` with
#: `asset_family="FOREX"` was a constructible sealed plan -- and it would
#: derive `OTC_WEEKDAY` instead of `CASH_INDEX_EXCHANGE`, putting session
#: semantics back under caller control through an invalid seal.
#:
#: Declared here rather than imported for the same reason as the analysis
#: contract versions above: `app.cross_asset.domain` cannot be imported
#: without executing `app/cross_asset/__init__.py`, which pulls in
#: `app.cross_asset.providers`. That module is the provider-neutral
#: *protocol* and reaches no HTTP client today, but it is one import
#: statement from the adapters that do -- exactly the fragility A10B6
#: recorded as Caveat R2. A test-only parity assertion pins this mapping to
#: `CANONICAL_INSTRUMENTS`, so the two cannot drift while production
#: forward code stays provider-free by structure.
CROSS_ASSET_INSTRUMENT_FAMILIES: Mapping[str, str] = MappingProxyType(
    {
        "EURUSD": "FOREX",
        "GBPUSD": "FOREX",
        "USDJPY": "FOREX",
        "AUDUSD": "FOREX",
        "XAUUSD": "METAL",
        "XAGUSD": "METAL",
        "WTIUSD": "ENERGY",
        "BRENTUSD": "ENERGY",
        "SPX": "INDEX",
        "NDX": "INDEX",
        "US100": "INDEX",
        "DJI": "INDEX",
        "DAX40": "INDEX",
    }
)


class TrackedSurfaceRules(NamedTuple):
    """What one tracked surface is permitted to be."""

    analysis_contract_version: str
    asset_families: tuple[str, ...]
    timeframes: tuple[str, ...]
    target_levels: tuple[str, ...]


TRACKED_SURFACE_MATRIX: Mapping[ForwardSurface, TrackedSurfaceRules] = (
    MappingProxyType(
        {
            ForwardSurface.CRYPTO_V3: TrackedSurfaceRules(
                CRYPTO_V3_ANALYSIS_CONTRACT_VERSION,
                (CRYPTO_ASSET_FAMILY,),
                CRYPTO_V3_TRACKED_TIMEFRAMES,
                CRYPTO_TARGET_LEVELS,
            ),
            ForwardSurface.CROSS_ASSET: TrackedSurfaceRules(
                CROSS_ASSET_ANALYSIS_CONTRACT_VERSION,
                CROSS_ASSET_ASSET_FAMILIES,
                CROSS_ASSET_TRACKED_TIMEFRAMES,
                (CROSS_ASSET_TARGET_LEVEL,),
            ),
        }
    )
)

#: The per-target states that genuinely end a target's life. `OPEN` is a
#: live state, so a `TARGET_RESOLVED` event carrying it would claim a
#: resolution that did not happen (P1-23).
TERMINAL_TARGET_STATES = (
    ForwardTargetState.TP_HIT,
    ForwardTargetState.SL_HIT,
    ForwardTargetState.EXPIRED,
    ForwardTargetState.AMBIGUOUS,
    ForwardTargetState.INSUFFICIENT_DATA,
)
