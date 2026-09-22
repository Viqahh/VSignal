"""A10 historical-evaluation domain: frozen identities and result types.

Implements exactly the identities and target-state vocabulary accepted in
A10A (`docs/A10_HISTORICAL_SIGNAL_EVALUATION_V2_DESIGN.md`). No policy
registry is mutable, no price is ever a float, and every timestamp is
timezone-aware UTC.

A10B1 implements the *outcome* layer only. Dataset acquisition,
opportunity generation, replay, aggregation and the report contract are
later A10B slices and are deliberately absent.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from .errors import NonUtcTimestampError

__all__ = [
    "EvidenceClass",
    "HISTORICAL_EVALUATION_VERSION",
    "HISTORICAL_DATASET_VERSION",
    "HISTORICAL_OUTCOME_POLICY_VERSION",
    "TargetState",
    "HistoricalResolution",
    "HistoricalTargetOutcome",
]


class EvidenceClass(StrEnum):
    """A10 produces `HISTORICAL_SIMULATED` evidence and nothing else.

    `FORWARD_OBSERVED` is A11's and is deliberately not a member here, so
    no A10 code path can label its output as forward-observed.
    """

    HISTORICAL_SIMULATED = "HISTORICAL_SIMULATED"


#: Accepted A10A identities. Frozen strings, not configuration.
HISTORICAL_EVALUATION_VERSION = "historical-evaluation-v0.2"
HISTORICAL_DATASET_VERSION = "historical-dataset-v0.1"
HISTORICAL_OUTCOME_POLICY_VERSION = "historical-outcome-policy-v0.2"


class TargetState(StrEnum):
    """Accepted per-target outcome states (A10A §9.1).

    `OPEN` exists for symmetry with the A7/A11 vocabulary; a historical
    evaluation over a closed window does not produce it.
    """

    OPEN = "OPEN"
    TP_HIT = "TP_HIT"
    SL_HIT = "SL_HIT"
    EXPIRED = "EXPIRED"
    AMBIGUOUS = "AMBIGUOUS"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class HistoricalResolution(StrEnum):
    """Stable code describing *how* a target resolved.

    The first six mirror the accepted Phase 7 vocabulary one-for-one so
    parity is directly comparable. `PARTIAL_HORIZON_*` and
    `AMBIGUOUS_UNRESOLVED` are A10-owned and correspond to the accepted
    divergences (partial-horizon observation; first-class `AMBIGUOUS`).
    """

    TARGET_INTRABAR = "TARGET_INTRABAR"
    STOP_INTRABAR = "STOP_INTRABAR"
    TARGET_GAP_CAPPED = "TARGET_GAP_CAPPED"
    STOP_GAP = "STOP_GAP"
    LOWER_TIMEFRAME_TARGET = "LOWER_TIMEFRAME_TARGET"
    LOWER_TIMEFRAME_STOP = "LOWER_TIMEFRAME_STOP"
    TIME_EXPIRED = "TIME_EXPIRED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    # A10-owned (accepted divergences)
    PARTIAL_HORIZON_TARGET = "PARTIAL_HORIZON_TARGET"
    PARTIAL_HORIZON_STOP = "PARTIAL_HORIZON_STOP"
    AMBIGUOUS_UNRESOLVED = "AMBIGUOUS_UNRESOLVED"


@dataclass(frozen=True)
class HistoricalTargetOutcome:
    """One target's historical outcome under
    ``historical-outcome-policy-v0.2``.

    `exit_reference` is a `Decimal` price or `None`; it is a *simulated*
    reference, never an asserted user fill. `evidence_timeframe` records
    which lower timeframe supplied the deciding evidence, or `None` when
    the base series alone decided.
    """

    state: TargetState
    exit_reference: Decimal | None
    occurred_at: datetime | None
    resolution: HistoricalResolution
    evidence_timeframe: str | None = None

    def __post_init__(self) -> None:
        if self.exit_reference is not None and not isinstance(self.exit_reference, Decimal):
            raise TypeError("exit_reference must be a Decimal or None (never a float)")

        # D134 P1-1: `AMBIGUOUS` means authoritative evidence proves both
        # barriers occurred within the evaluated interval but cannot
        # establish their order. No authoritative exit barrier is therefore
        # known, so asserting one (e.g. the stop) would fabricate an
        # execution price. Enforced here so no code path can construct it.
        if self.state is TargetState.AMBIGUOUS and self.exit_reference is not None:
            raise ValueError(
                "AMBIGUOUS must not assert an exit_reference: ordering is unknown, "
                f"got {self.exit_reference!r}"
            )

        # D134 P1-2: domain-level UTC defence-in-depth. The canonical
        # `Candle` model does not mechanically guarantee UTC, and callers
        # may construct this result directly.
        if self.occurred_at is not None and (
            self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() != timedelta(0)
        ):
            raise NonUtcTimestampError(
                "occurred_at must be a timezone-aware UTC (+00:00) datetime, "
                f"got {self.occurred_at!r}"
            )
