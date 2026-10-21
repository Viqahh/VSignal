"""A11B forward-tracking domain vocabulary (frozen by A11A, D168).

A11 owns `FORWARD_OBSERVED`. `historical_evaluation.EvidenceClass`
deliberately keeps `HISTORICAL_SIMULATED` as its only member, so the
historical package can never emit a forward evidence class; this module is
the only place the forward one exists.

Vocabulary only. A11B defines and persists these names; the resolver
semantics behind them belong to A11C.
"""

from __future__ import annotations

from enum import StrEnum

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


class ForwardTrackingError(Exception):
    """A11B contract violation."""
