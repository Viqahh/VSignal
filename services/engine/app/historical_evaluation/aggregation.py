"""A10B5 Stage-C resolution, streaming aggregation and the report core.

Stage C is the **only** phase allowed to read bars after the entry
reference. Stage A and Stage B are consumed from the accepted A10B4 seams
unchanged; nothing here recomputes a feature, a direction, a strategy
selection or a risk level.

Three properties are load-bearing.

**Future-only outcomes.** ``stage_c`` receives a finished
``ReplayDecision`` plus bars from the entry reference onward and delegates
to the accepted ``resolve_target_historical``. TP/SL ordering, gap
semantics, expiry and ambiguity are not reimplemented.

**Bounded aggregation.** Observations are classified and folded into
integer counters as they stream. No decision or observation list is
retained, so memory is independent of series length. The counters are
plain name-keyed integers: addition is commutative, so merging shards in
any order gives the same aggregate.

**Exact reconciliation.** Every population is a mutually exclusive
partition and the frozen A10 equations (design §10.5) are asserted, not
inspected. An aggregate that cannot reconcile raises.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, fields
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum
from types import MappingProxyType

from app.backtest.canonical import canonical_decimal
from app.multi_strategy.risk import RISK_VERSION_V3
from app.signals.models import Direction

from .cross_asset_dataset import CrossAssetDatasetBar, CrossAssetSeriesKey
from .domain import EvidenceClass, HistoricalTargetOutcome, TargetState
from .errors import HistoricalEvaluationError
from .outcomes import OutcomeCandle, resolve_target_historical
from .replay import ReplayDecision, replay_decision_instant

__all__ = [
    "AGGREGATION_CONTRACT_VERSION",
    "BREAKDOWN_DIMENSIONS",
    "CROSS_ASSET_TARGET_POLICY",
    "DECISION_FIELDS",
    "DIRECTIONAL_BREAKDOWN_DIMENSIONS",
    "PRIMARY_TARGET_LEVEL",
    "SLOT_FIELDS",
    "AggregationError",
    "Counts",
    "DecisionClass",
    "Observation",
    "Rate",
    "ShardAggregate",
    "add_counts",
    "CRYPTO_TARGET_LEVELS",
    "CRYPTO_TARGET_POLICY",
    "MULTI_MARKET_EVALUATION_VERSION",
    "OPPORTUNITY_IDENTITY_VERSION",
    "TARGET_BREAKDOWN_DIMENSIONS",
    "TARGET_FIELDS",
    "TARGET_LEVELS_BY_POLICY",
    "breakdown_payload",
    "classify",
    "counts_from_payload",
    "fold",
    "is_outcome_eligible",
    "metrics_for",
    "new_counts",
    "opportunity_id",
    "outcome_bar",
    "reconcile",
    "report_metrics_payload",
    "require_reconciled",
    "stage_c",
    "target_key",
    "target_breakdown_payload",
    "target_metrics_for",
    "target_payload",
]

AGGREGATION_CONTRACT_VERSION = "a10b5-full-replay-aggregation-v0.1"

#: The multi-market evaluation identity the accepted rebaseline requires.
#: ``historical-evaluation-v0.2`` in ``domain.py`` is crypto-only in its
#: universe, session, risk provenance and target shape, and is **not**
#: renamed or overwritten -- it stays the legacy identity for the accepted
#: crypto-only artifacts. Everything A10B5 seals carries v0.4.
MULTI_MARKET_EVALUATION_VERSION = "historical-evaluation-v0.4"

#: The accepted opportunity-identity payload version. The identity names a
#: *logical opportunity*: which candle, of which series, under which
#: requested selection. Nothing about what the evaluation produced may enter
#: it -- not the selected family, not a version, not a result -- or the same
#: opportunity would mint a new identity whenever anything downstream moved.
OPPORTUNITY_IDENTITY_VERSION = "historical-opportunity-v0.1"


def opportunity_id(
    *,
    dataset_hash: str,
    symbol: str,
    timeframe: str,
    trading_style: str,
    requested_strategy_family: str,
    analysis_candle_open_time: datetime,
) -> str:
    """The accepted full SHA-256 opportunity identity.

    Canonical newline-separated payload, in the accepted field order, never
    truncated. ``timespec="seconds"`` is part of the contract.
    """
    payload = "\n".join(
        (
            OPPORTUNITY_IDENTITY_VERSION,
            dataset_hash,
            symbol,
            timeframe,
            trading_style,
            requested_strategy_family,
            analysis_candle_open_time.isoformat(timespec="seconds"),
        )
    )
    return hashlib.sha256(payload.encode()).hexdigest()

#: Cross-asset risk defines one genuine target, so there is one target level
#: and no TP2/TP3 exists to report. Accepted crypto `risk-v0.3` keeps its own
#: three levels; the two populations are never merged (rebaseline §7, §9).
CROSS_ASSET_TARGET_POLICY = "CROSS_ASSET_PRIMARY_TARGET"
PRIMARY_TARGET_LEVEL = "PRIMARY"

#: The accepted crypto target policy is `risk-v0.3` itself, which defines
#: three genuine levels. Named from the accepted constant rather than a new
#: string, so the report cannot drift from the policy it measures.
CRYPTO_TARGET_POLICY = RISK_VERSION_V3
CRYPTO_TARGET_LEVELS: tuple[str, ...] = ("TP1", "TP2", "TP3")

TARGET_LEVELS_BY_POLICY: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        CROSS_ASSET_TARGET_POLICY: (PRIMARY_TARGET_LEVEL,),
        CRYPTO_TARGET_POLICY: CRYPTO_TARGET_LEVELS,
    }
)

#: One target population's own counters. Separate from the decision tier
#: because a crypto candidate carries three target outcomes and must still
#: count as exactly **one** candidate opportunity.
TARGET_FIELDS: tuple[str, ...] = (
    "tp_hit",
    "sl_hit",
    "expired",
    "ambiguous",
    "insufficient_data",
    # Expected 0 in a closed historical window, reported rather than assumed.
    "open",
)

#: Rate precision. Decimal division depends on the active context, so every
#: rate is quantized before serialization -- otherwise two runs could differ
#: in the last digit and the report hash would not be reproducible.
_RATE_EXPONENT = Decimal("1E-12")

#: A name-keyed integer counter. Deliberately not a dataclass: the aggregate
#: is written, read back, merged and compared as canonical JSON, and a dict
#: does all four without reflection over field objects.
Counts = dict[str, int]

#: The pre-opportunity tier (design §10.4, equation 1). Diagnostic: warm-up
#: exclusions stay auditable but are not decision opportunities and never
#: enter a Signal Coverage or TP-vs-SL denominator.
SLOT_FIELDS: tuple[str, ...] = (
    "total_evaluation_slots",
    "warmup_excluded",
    # A genuine expected gap ends the contiguous segment and the history
    # re-warms, so this is a real count: every opportunity whose window
    # would have spanned the gap lands here. A session closure is not a gap
    # and never breaks the segment.
    "warmup_excluded_gap",
    "total_candidate_opportunities",
)

#: The decision tier and its terminal outcome classes (design §10.4).
DECISION_FIELDS: tuple[str, ...] = (
    "total_candidate_opportunities",
    "analysis_unavailable",
    "historical_news_unsupported",
    "analysis_available",
    "strategy_no_trade",
    "strategy_directional",
    "buy",
    "sell",
    "reference_entry_unavailable",
    "risk_rejected",
    "outcome_eligible",
)


class AggregationError(HistoricalEvaluationError):
    """An aggregate refused to be produced rather than reconcile loosely."""

    code = "HISTORICAL_AGGREGATION_ERROR"


class DecisionClass(StrEnum):
    """The mutually exclusive Stage-B classification (design §10.3.1).

    ``OUTCOME_ELIGIBLE`` is the only class that carries a target state; the
    other four are the accepted ``outcome_ineligible_reason`` codes.
    """

    ANALYSIS_UNAVAILABLE = "ANALYSIS_UNAVAILABLE"
    HISTORICAL_NEWS_UNSUPPORTED = "HISTORICAL_NEWS_UNSUPPORTED"
    STRATEGY_NO_TRADE = "STRATEGY_NO_TRADE"
    REFERENCE_ENTRY_UNAVAILABLE = "REFERENCE_ENTRY_UNAVAILABLE"
    RISK_REJECTED = "RISK_REJECTED"
    OUTCOME_ELIGIBLE = "OUTCOME_ELIGIBLE"


#: Dimensions defined for **every** candidate opportunity, so each one's
#: groups must sum back to the global decision tier.
BREAKDOWN_DIMENSIONS: tuple[str, ...] = (
    "asset_class",
    "instrument",
    "timeframe",
    "trading_style",
    "requested_strategy",
    "selected_strategy",
    "target_policy",
    "year",
)

#: The dimensions a *target* population may be sliced by. Direction is
#: included because an eligible observation is always directional, so it
#: partitions the target tier cleanly; the pre-opportunity dimensions are
#: not, because a target only exists for an eligible candidate.
TARGET_BREAKDOWN_DIMENSIONS: tuple[str, ...] = (
    "asset_class",
    "instrument",
    "timeframe",
    "trading_style",
    "requested_strategy",
    "selected_strategy",
    "direction",
    "year",
)

#: Dimensions defined only for a directional Stage-A decision. Their groups
#: sum to ``strategy_directional``, never to the candidate total -- a
#: BUY/SELL table claiming the whole population would be wrong.
DIRECTIONAL_BREAKDOWN_DIMENSIONS: tuple[str, ...] = ("direction",)

#: The directional sub-population carries no `analysis_unavailable` or
#: `strategy_no_trade`, so it reconciles on the fields it does partition.
_DIRECTIONAL_RECONCILED_FIELDS: tuple[str, ...] = (
    "strategy_directional",
    "buy",
    "sell",
    "reference_entry_unavailable",
    "risk_rejected",
    "outcome_eligible",
)

_TARGET_STATE_FIELD = {
    TargetState.TP_HIT.value: "tp_hit",
    TargetState.SL_HIT.value: "sl_hit",
    TargetState.EXPIRED.value: "expired",
    TargetState.AMBIGUOUS.value: "ambiguous",
    TargetState.INSUFFICIENT_DATA.value: "insufficient_data",
    TargetState.OPEN.value: "open",
}

_CLASS_FIELD = {
    DecisionClass.ANALYSIS_UNAVAILABLE: "analysis_unavailable",
    DecisionClass.HISTORICAL_NEWS_UNSUPPORTED: "historical_news_unsupported",
    DecisionClass.STRATEGY_NO_TRADE: "strategy_no_trade",
    DecisionClass.REFERENCE_ENTRY_UNAVAILABLE: "reference_entry_unavailable",
    DecisionClass.RISK_REJECTED: "risk_rejected",
    DecisionClass.OUTCOME_ELIGIBLE: "outcome_eligible",
}


def new_counts(names: Sequence[str] = DECISION_FIELDS) -> Counts:
    return dict.fromkeys(names, 0)


def target_key(policy: str, level: str) -> str:
    """``"policy/level"`` -- the only place that spelling is decided."""
    return f"{policy}/{level}"


def add_counts(into: Counts, other: Counts) -> None:
    """Field-wise addition, which is what makes shard merges order-free."""
    if set(into) != set(other):
        raise AggregationError("cannot add counters with different field sets")
    for name, value in other.items():
        into[name] += value


def counts_from_payload(names: Sequence[str], payload: object) -> Counts:
    """Reject an unknown or missing field rather than defaulting it to zero."""
    if not isinstance(payload, Mapping):
        raise AggregationError("counter payload is not an object")
    if set(payload) != set(names):
        raise AggregationError("counter payload field set does not match")
    out: Counts = {}
    for name in names:
        value = payload[name]
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise AggregationError(f"counter {name} must be a non-negative integer")
        out[name] = value
    return out


# --------------------------------------------------------------------------- #
# Stage C -- future-only outcome resolution
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class _OutcomeBar:
    """A sealed cross-asset bar as the accepted resolver's input.

    Satisfies ``OutcomeCandle`` structurally. Volume is genuinely absent
    from the cross-asset dataset and barrier resolution never reads it, so
    none is invented.
    """

    symbol: str
    timeframe: str
    open_time: datetime
    close_time: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


def outcome_bar(key: CrossAssetSeriesKey, bar: CrossAssetDatasetBar) -> OutcomeCandle:
    """Sealed bar -> resolver input, on A10B4's own bar clock.

    ``replay_decision_instant`` is the close instant Stage A already decides
    at, so Stage C cannot disagree with Stage A about when a bar ended.
    """
    close_time = replay_decision_instant(key, bar.key)
    return _OutcomeBar(
        symbol=key.instrument,
        timeframe=key.timeframe,
        open_time=close_time - key.interval,
        close_time=close_time,
        open=bar.open,
        high=bar.high,
        low=bar.low,
        close=bar.close,
    )


def stage_c(
    key: CrossAssetSeriesKey,
    decision: ReplayDecision,
    *,
    series: Sequence[OutcomeCandle],
    expires_at: datetime,
    lower_series: Mapping[str, Sequence[OutcomeCandle]] | None = None,
) -> HistoricalTargetOutcome:
    """Resolve one outcome-eligible decision against future bars only.

    ``series[0]`` **is** the ``NEXT_BAR_OPEN`` entry reference, so the
    accepted resolver's ``entry_index`` is 0 and the entry boundary can
    never disagree with the geometry Stage B built. ``lower_series`` is the
    accepted finer-timeframe evidence channel, passed straight through; the
    resolver decides whether a candidate fully covers the ambiguous candle.
    """
    if decision.stop_loss is None or decision.take_profit is None:
        raise AggregationError(
            "stage_c requires a decision with complete Stage-B geometry"
        )
    return resolve_target_historical(
        side=decision.resolved_direction,
        stop=Decimal(decision.stop_loss),
        target=Decimal(decision.take_profit),
        series=series,
        entry_index=0,
        expires_at=expires_at,
        base_timeframe=key.timeframe,
        lower_series=lower_series,
    )


# --------------------------------------------------------------------------- #
# Classification and folding
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Observation:
    """One ``HistoricalObservation`` (design §14.1): the source record.

    Aggregates are derived **from** these, never the other way round. The
    stream is written to a sealed shard as it is produced and folded into
    counters in the same pass, so the deterministic per-observation evidence
    survives the run and an arbitrary UTC sub-window can be re-aggregated
    later by filtering it -- without re-running any signal logic.

    Versions, dataset provenance and session/target policy are **not**
    repeated per row: they are identical for every observation of a shard
    and are bound once in that shard's sealed header, which is also what
    the content hash covers.
    """

    #: Deterministic opportunity identity: the shard's execution unit plus
    #: this candle. Never a counter, never a clock.
    observation_id: str
    asset_class: str
    instrument: str
    timeframe: str
    trading_style: str
    requested_strategy: str
    #: The concrete family Stage A executed. Never ``AUTO``, and
    #: ``NO_STRATEGY_SELECTED`` when Stage A could not run at all -- which
    #: is not a family and is absent from ``STRATEGY_VERSIONS``.
    selected_strategy: str
    year: int
    #: ``T_k`` -- the analysis candle's own key.
    analysis_candle_key: str
    #: ``C_k`` -- the instant it closed, which is when the decision is taken.
    analysis_reference_time: str
    decision_class: DecisionClass
    #: Stage-A direction. ``NO_TRADE`` for a non-directional decision.
    direction: str
    #: Stage B's ``NEXT_BAR_OPEN`` reference, absent when there was none.
    entry_time: str | None = None
    expires_at: str | None = None
    #: The accepted Stage-A status. A10B4's cross-asset path raises rather
    #: than emitting a record when analysis fails, so its rows are always
    #: ``AVAILABLE``; the crypto path records ``UNAVAILABLE`` for a genuine
    #: candidate whose analysis could not be computed. Recorded, not assumed.
    analysis_status: str = "AVAILABLE"
    #: The exact accepted ineligibility code, or ``None`` when eligible.
    outcome_ineligible_reason: str | None = None
    #: The accepted risk reason, when the underlying policy provides one.
    #: ``cross_asset_risk_levels`` returns no reason code, so this stays
    #: ``None`` for cross-assets rather than inventing one.
    risk_reason_code: str | None = None
    #: ``level -> TargetState`` for **this** observation's target policy.
    #: Exactly ``{"PRIMARY": ...}`` for a cross-asset opportunity and
    #: ``{"TP1": ..., "TP2": ..., "TP3": ...}`` for a crypto one. Empty for
    #: an outcome-ineligible observation, which contributes no target state
    #: at all (§10.3.2). One observation is still one candidate opportunity:
    #: three target outcomes never become three candidates.
    target_states: Mapping[str, str] = field(default_factory=dict)
    target_policy: str = CROSS_ASSET_TARGET_POLICY
    evidence_class: str = EvidenceClass.HISTORICAL_SIMULATED.value

    def __post_init__(self) -> None:
        eligible = self.decision_class is DecisionClass.OUTCOME_ELIGIBLE
        expected = TARGET_LEVELS_BY_POLICY.get(self.target_policy)
        if expected is None:
            raise AggregationError(f"unknown target policy {self.target_policy!r}")
        if eligible:
            # Exactly the policy's levels: no fabricated TP2/TP3 for a
            # cross-asset opportunity, and no PRIMARY alias for a crypto one.
            if set(self.target_states) != set(expected):
                raise AggregationError(
                    f"{self.target_policy} requires exactly {expected}"
                )
            for level, state in self.target_states.items():
                if state not in {item.value for item in TargetState}:
                    raise AggregationError(f"{level} carries an unknown target state")
        elif self.target_states:
            raise AggregationError(
                "an outcome-ineligible observation must contribute no target state"
            )
        object.__setattr__(self, "target_states", MappingProxyType(dict(self.target_states)))
        if eligible != (self.outcome_ineligible_reason is None):
            raise AggregationError(
                "exactly an ineligible observation carries an ineligibility reason"
            )
        if self.evidence_class != EvidenceClass.HISTORICAL_SIMULATED.value:
            raise AggregationError("A10 produces HISTORICAL_SIMULATED evidence only")

    @property
    def outcome_eligible(self) -> bool:
        return self.decision_class is DecisionClass.OUTCOME_ELIGIBLE

    def group(self, dimension: str) -> str:
        return str(self.year) if dimension == "year" else str(getattr(self, dimension))

    def payload(self) -> dict[str, object]:
        """Canonical row. Enum values become their accepted strings."""
        return {
            name: (
                value.value
                if isinstance(value, StrEnum)
                else (dict(sorted(value.items())) if isinstance(value, Mapping) else value)
            )
            for name, value in (
                (item.name, getattr(self, item.name)) for item in fields(self)
            )
        }

    @classmethod
    def from_payload(cls, payload: Mapping[str, object]) -> Observation:
        names = {field.name for field in fields(cls)}
        if set(payload) != names:
            raise AggregationError("observation row field set does not match")
        values = dict(payload)
        values["decision_class"] = DecisionClass(values["decision_class"])
        states = values["target_states"]
        if not isinstance(states, Mapping):
            raise AggregationError("target_states row field is malformed")
        values["target_states"] = {str(k): str(v) for k, v in states.items()}
        return cls(**values)  # type: ignore[arg-type]


def is_outcome_eligible(decision: ReplayDecision) -> bool:
    """Whether Stage B left a complete, actionable geometry.

    The single place this question is answered, so the shard loop and
    ``classify`` cannot disagree about which decisions Stage C resolves.

    An available reference is required first. A10B4 states that explicitly,
    so eligibility is never inferred from null geometry: no reference means
    Stage B never ran, which is ``REFERENCE_ENTRY_UNAVAILABLE`` and not a
    risk evaluation that declined.
    """
    return (
        decision.has_reference
        and decision.direction != Direction.NO_TRADE.value
        and decision.resolved_direction != Direction.NO_TRADE.value
        and None not in (decision.entry, decision.stop_loss, decision.take_profit)
    )


def classify(decision: ReplayDecision) -> DecisionClass:
    """Place one emitted A10B4 decision in exactly one accepted bucket.

    The accepted order (design §10.3.1), applied exactly:

    1. Stage-A ``NO_TRADE`` is ``STRATEGY_NO_TRADE``. Checked first, and
       never folded into a later bucket.
    2. A directional decision whose ``NEXT_BAR_OPEN`` does not exist is
       ``REFERENCE_ENTRY_UNAVAILABLE`` -- read from A10B4's explicit
       ``reference_status``, never inferred from a null geometry.
    3. A directional decision with a reference and complete geometry is
       ``OUTCOME_ELIGIBLE``.
    4. Otherwise risk was evaluated successfully and declined:
       ``RISK_REJECTED``. The accepted contract is explicit that this must
       not be called "risk unavailable" (§10.3.1 correction 2).

    A10B4 raises rather than emitting a record when validation, features or
    strategy fail, so an emitted decision is always analysis-available.
    """
    if decision.direction == Direction.NO_TRADE.value:
        return DecisionClass.STRATEGY_NO_TRADE
    if not decision.has_reference:
        return DecisionClass.REFERENCE_ENTRY_UNAVAILABLE
    if is_outcome_eligible(decision):
        return DecisionClass.OUTCOME_ELIGIBLE
    return DecisionClass.RISK_REJECTED


def _bump(counts: Counts, observation: Observation) -> None:
    """Walk the frozen §10.4 tree, incrementing every tier on the path.

    ``historical_news_unsupported`` is nested *inside*
    ``analysis_unavailable`` so it increments both; otherwise equation (2)
    would not close.
    """
    kind = observation.decision_class
    counts[_CLASS_FIELD[kind]] += 1
    if kind is DecisionClass.HISTORICAL_NEWS_UNSUPPORTED:
        counts["analysis_unavailable"] += 1
        return
    if kind is DecisionClass.ANALYSIS_UNAVAILABLE:
        return
    counts["analysis_available"] += 1
    if kind is DecisionClass.STRATEGY_NO_TRADE:
        return
    counts["strategy_directional"] += 1
    if observation.direction == Direction.BUY.value:
        counts["buy"] += 1
    elif observation.direction == Direction.SELL.value:
        counts["sell"] += 1
    else:
        raise AggregationError(
            "a directional classification requires a BUY or SELL Stage-A direction"
        )



@dataclass
class ShardAggregate:
    """One shard's aggregate. Merged by addition, so execution-order free."""

    slots: Counts = field(default_factory=lambda: new_counts(SLOT_FIELDS))
    totals: Counts = field(default_factory=new_counts)
    breakdowns: dict[str, dict[str, Counts]] = field(default_factory=dict)
    #: ``"policy/level" -> target counters``. A separate tier, so a crypto
    #: candidate's three target outcomes cannot inflate the candidate count.
    targets: dict[str, Counts] = field(default_factory=dict)
    #: ``policy -> outcome_eligible``. Each target population reconciles to
    #: *its own* policy's eligible count, never to the global one.
    eligible_by_policy: Counts = field(default_factory=dict)
    #: ``dimension -> group -> "policy/level" -> target counters``. The same
    #: target tier, sliced by the accepted report dimensions, so a consumer
    #: can read "crypto / BTCUSDT / H1 / SWING / AUTO / BUY / TP1" without
    #: the candidate count being duplicated anywhere.
    target_breakdowns: dict[str, dict[str, dict[str, Counts]]] = field(
        default_factory=dict
    )
    #: ``dimension -> group -> policy -> outcome_eligible``, which is what
    #: each target subgroup reconciles against.
    eligible_breakdowns: dict[str, dict[str, Counts]] = field(default_factory=dict)

    def add(self, observation: Observation) -> None:
        self.totals["total_candidate_opportunities"] += 1
        _bump(self.totals, observation)
        for dimension in BREAKDOWN_DIMENSIONS:
            group = self._group(dimension, observation.group(dimension))
            group["total_candidate_opportunities"] += 1
            _bump(group, observation)
        if observation.direction in (Direction.BUY.value, Direction.SELL.value):
            for dimension in DIRECTIONAL_BREAKDOWN_DIMENSIONS:
                _bump(self._group(dimension, observation.group(dimension)), observation)
        if observation.outcome_eligible:
            policy = observation.target_policy
            self.eligible_by_policy[policy] = self.eligible_by_policy.get(policy, 0) + 1
            for level, state in observation.target_states.items():
                counters = self.targets.setdefault(
                    target_key(policy, level), new_counts(TARGET_FIELDS)
                )
                counters[_TARGET_STATE_FIELD[state]] += 1
            for dimension in TARGET_BREAKDOWN_DIMENSIONS:
                group = observation.group(dimension)
                eligible = self.eligible_breakdowns.setdefault(
                    dimension, {}
                ).setdefault(group, {})
                eligible[policy] = eligible.get(policy, 0) + 1
                slice_ = self.target_breakdowns.setdefault(dimension, {}).setdefault(
                    group, {}
                )
                for level, state in observation.target_states.items():
                    counters = slice_.setdefault(
                        target_key(policy, level), new_counts(TARGET_FIELDS)
                    )
                    counters[_TARGET_STATE_FIELD[state]] += 1

    def _group(self, dimension: str, name: str) -> Counts:
        return self.breakdowns.setdefault(dimension, {}).setdefault(name, new_counts())

    def merge(self, other: ShardAggregate) -> None:
        add_counts(self.slots, other.slots)
        add_counts(self.totals, other.totals)
        for dimension, groups in other.breakdowns.items():
            for name, counts in groups.items():
                add_counts(self._group(dimension, name), counts)
        for name, counts in other.targets.items():
            add_counts(
                self.targets.setdefault(name, new_counts(TARGET_FIELDS)), counts
            )
        for policy, value in other.eligible_by_policy.items():
            self.eligible_by_policy[policy] = (
                self.eligible_by_policy.get(policy, 0) + value
            )
        for dimension, groups in other.target_breakdowns.items():
            for group, slice_ in groups.items():
                mine = self.target_breakdowns.setdefault(dimension, {}).setdefault(
                    group, {}
                )
                for name, counts in slice_.items():
                    add_counts(
                        mine.setdefault(name, new_counts(TARGET_FIELDS)), counts
                    )
        for dimension, groups in other.eligible_breakdowns.items():
            for group, policies in groups.items():
                mine_eligible = self.eligible_breakdowns.setdefault(
                    dimension, {}
                ).setdefault(group, {})
                for policy, value in policies.items():
                    mine_eligible[policy] = mine_eligible.get(policy, 0) + value

    def payload(self) -> dict[str, object]:
        return {
            "slots": dict(self.slots),
            "totals": dict(self.totals),
            "targets": {
                name: dict(counts) for name, counts in sorted(self.targets.items())
            },
            "eligible_by_policy": dict(sorted(self.eligible_by_policy.items())),
            "target_breakdowns": {
                dimension: {
                    group: {
                        name: dict(counts) for name, counts in sorted(slice_.items())
                    }
                    for group, slice_ in sorted(groups.items())
                }
                for dimension, groups in sorted(self.target_breakdowns.items())
            },
            "eligible_breakdowns": {
                dimension: {
                    group: dict(sorted(policies.items()))
                    for group, policies in sorted(groups.items())
                }
                for dimension, groups in sorted(self.eligible_breakdowns.items())
            },
            "breakdowns": {
                dimension: {
                    name: dict(counts) for name, counts in sorted(groups.items())
                }
                for dimension, groups in sorted(self.breakdowns.items())
            },
        }

    @classmethod
    def from_payload(cls, payload: Mapping[str, object]) -> ShardAggregate:
        if set(payload) != {
            "slots",
            "totals",
            "targets",
            "eligible_by_policy",
            "target_breakdowns",
            "eligible_breakdowns",
            "breakdowns",
        }:
            raise AggregationError("aggregate payload field set does not match")
        raw = payload["breakdowns"]
        if not isinstance(raw, Mapping):
            raise AggregationError("aggregate breakdowns payload is malformed")
        breakdowns: dict[str, dict[str, Counts]] = {}
        for dimension, groups in raw.items():
            if not isinstance(groups, Mapping):
                raise AggregationError("aggregate breakdowns payload is malformed")
            breakdowns[str(dimension)] = {
                str(name): counts_from_payload(DECISION_FIELDS, counts)
                for name, counts in sorted(groups.items())
            }
        raw_targets = payload["targets"]
        raw_eligible = payload["eligible_by_policy"]
        if not isinstance(raw_targets, Mapping) or not isinstance(raw_eligible, Mapping):
            raise AggregationError("aggregate target payload is malformed")
        return cls(
            slots=counts_from_payload(SLOT_FIELDS, payload["slots"]),
            totals=counts_from_payload(DECISION_FIELDS, payload["totals"]),
            breakdowns=breakdowns,
            targets={
                str(name): counts_from_payload(TARGET_FIELDS, counts)
                for name, counts in sorted(raw_targets.items())
            },
            eligible_by_policy={
                str(policy): int(value)
                for policy, value in sorted(raw_eligible.items())
            },
            target_breakdowns=_target_breakdowns_from(payload["target_breakdowns"]),
            eligible_breakdowns=_eligible_breakdowns_from(
                payload["eligible_breakdowns"]
            ),
        )


def fold(observations: Iterable[Observation]) -> ShardAggregate:
    """Fold observations with no streaming context -- tests and fixtures.

    The production shard path folds inline while streaming; this exists so a
    fixture can state a population directly.
    """
    aggregate = ShardAggregate()
    for observation in observations:
        aggregate.add(observation)
    candidates = aggregate.totals["total_candidate_opportunities"]
    aggregate.slots["total_evaluation_slots"] = candidates
    aggregate.slots["total_candidate_opportunities"] = candidates
    return aggregate


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Rate:
    """A rate that cannot be transported without its sample size.

    A zero denominator is ``None`` -- never ``0``, never ``100%``, never
    ``NaN`` (design §10.1).
    """

    value: Decimal | None
    numerator: int
    denominator: int

    @property
    def sample_size(self) -> int:
        return self.denominator

    def payload(self) -> dict[str, object]:
        return {
            "value": None if self.value is None else canonical_decimal(self.value),
            "numerator": self.numerator,
            "denominator": self.denominator,
            # The frozen report shape names `sample_size` explicitly. It *is*
            # the denominator, so it is derived here rather than tracked
            # separately -- two fields could drift apart, one cannot.
            "sample_size": self.sample_size,
        }


def _rate(numerator: int, denominator: int) -> Rate:
    if denominator <= 0:
        return Rate(None, numerator, denominator)
    value = (Decimal(numerator) / Decimal(denominator)).quantize(
        _RATE_EXPONENT, rounding=ROUND_HALF_EVEN
    )
    return Rate(value, numerator, denominator)


def metrics_for(counts: Counts) -> dict[str, Rate]:
    """Candidate-level metrics. Signal Coverage is candidate-based, always.

    No target rate lives here: a crypto candidate carries three target
    outcomes, so a win rate on the candidate tier would have no single
    meaning. Target rates are per target population.
    """
    return {
        "signal_coverage": _rate(
            counts["outcome_eligible"], counts["total_candidate_opportunities"]
        )
    }


def target_metrics_for(counts: Counts) -> dict[str, Rate]:
    """One target population's frozen rates.

    ``tp_vs_sl`` is reported here and **only** here, so cross-asset
    ``PRIMARY`` and crypto ``TP1``/``TP2``/``TP3`` can never be averaged
    into a single number. No Sharpe, PnL, expectancy, profit factor or
    annualized return is computed anywhere, and no global "VSignal accuracy"
    number exists.
    """
    resolved = counts["tp_hit"] + counts["sl_hit"]
    settled = resolved + counts["expired"] + counts["ambiguous"]
    return {
        "tp_vs_sl": _rate(counts["tp_hit"], resolved),
        "resolution_rate": _rate(resolved, settled),
        "expired_rate": _rate(counts["expired"], settled),
        "ambiguous_rate": _rate(counts["ambiguous"], settled),
    }


def report_metrics_payload(counts: Counts) -> dict[str, object]:
    return {name: rate.payload() for name, rate in sorted(metrics_for(counts).items())}


def target_breakdown_payload(
    aggregate: ShardAggregate,
) -> dict[str, dict[str, dict[str, object]]]:
    """Observed target subgroups only -- no empty Cartesian product."""
    return {
        dimension: {
            group: {
                name: {
                    "target_policy": name.split("/", 1)[0],
                    "target_level": name.split("/", 1)[1],
                    "counts": dict(counts),
                    "metrics": {
                        metric: rate.payload()
                        for metric, rate in sorted(
                            target_metrics_for(counts).items()
                        )
                    },
                    "outcome_eligible": aggregate.eligible_breakdowns.get(
                        dimension, {}
                    )
                    .get(group, {})
                    .get(name.split("/", 1)[0], 0),
                }
                for name, counts in sorted(slice_.items())
            }
            for group, slice_ in sorted(groups.items())
        }
        for dimension, groups in sorted(aggregate.target_breakdowns.items())
    }


def target_payload(aggregate: ShardAggregate) -> dict[str, object]:
    """Every observed target population, with its own counts and rates."""
    return {
        name: {
            "target_policy": name.split("/", 1)[0],
            "target_level": name.split("/", 1)[1],
            "counts": dict(counts),
            "metrics": {
                metric: rate.payload()
                for metric, rate in sorted(target_metrics_for(counts).items())
            },
            "reconciles_to": (
                f"outcome_eligible[{name.split('/', 1)[0]}]"
            ),
        }
        for name, counts in sorted(aggregate.targets.items())
    }


# --------------------------------------------------------------------------- #
# Reconciliation
# --------------------------------------------------------------------------- #


def _decision_equations(counts: Counts) -> dict[str, bool]:
    ineligible = (
        counts["analysis_unavailable"]
        + counts["strategy_no_trade"]
        + counts["reference_entry_unavailable"]
        + counts["risk_rejected"]
    )
    return {
        "candidate_opportunities": counts["total_candidate_opportunities"]
        == counts["analysis_unavailable"] + counts["analysis_available"],
        "available_analyses": counts["analysis_available"]
        == counts["strategy_no_trade"] + counts["strategy_directional"],
        "directional_decisions": counts["strategy_directional"]
        == counts["reference_entry_unavailable"]
        + counts["risk_rejected"]
        + counts["outcome_eligible"],
        "closing_identity": counts["total_candidate_opportunities"]
        == counts["outcome_eligible"] + ineligible,
        "direction_partition": counts["strategy_directional"]
        == counts["buy"] + counts["sell"],
        "news_subset": counts["historical_news_unsupported"]
        <= counts["analysis_unavailable"],
    }


def _target_breakdowns_from(payload: object) -> dict[str, dict[str, dict[str, Counts]]]:
    if not isinstance(payload, Mapping):
        raise AggregationError("target breakdown payload is malformed")
    out: dict[str, dict[str, dict[str, Counts]]] = {}
    for dimension, groups in payload.items():
        if not isinstance(groups, Mapping):
            raise AggregationError("target breakdown payload is malformed")
        out[str(dimension)] = {}
        for group, slice_ in groups.items():
            if not isinstance(slice_, Mapping):
                raise AggregationError("target breakdown payload is malformed")
            out[str(dimension)][str(group)] = {
                str(name): counts_from_payload(TARGET_FIELDS, counts)
                for name, counts in sorted(slice_.items())
            }
    return out


def _eligible_breakdowns_from(payload: object) -> dict[str, dict[str, Counts]]:
    if not isinstance(payload, Mapping):
        raise AggregationError("eligible breakdown payload is malformed")
    out: dict[str, dict[str, Counts]] = {}
    for dimension, groups in payload.items():
        if not isinstance(groups, Mapping):
            raise AggregationError("eligible breakdown payload is malformed")
        out[str(dimension)] = {
            str(group): {str(policy): int(value) for policy, value in sorted(policies.items())}
            for group, policies in sorted(groups.items())
            if isinstance(policies, Mapping)
        }
    return out


def reconcile(aggregate: ShardAggregate) -> dict[str, bool]:
    """Evaluate every frozen A10 equation, globally and per group.

    ``require_reconciled`` turns a failure into an error; nothing in A10B5
    reports numbers that did not pass it.
    """
    slots = aggregate.slots
    totals = aggregate.totals
    results = {
        "pre_opportunity_tier": slots["total_evaluation_slots"]
        == slots["warmup_excluded"]
        + slots["warmup_excluded_gap"]
        + slots["total_candidate_opportunities"],
        "tier_join": slots["total_candidate_opportunities"]
        == totals["total_candidate_opportunities"],
    }
    results.update(
        {f"global.{name}": ok for name, ok in _decision_equations(totals).items()}
    )

    for dimension in BREAKDOWN_DIMENSIONS:
        summed = new_counts()
        for name, counts in aggregate.breakdowns.get(dimension, {}).items():
            for equation, ok in _decision_equations(counts).items():
                results[f"{dimension}[{name}].{equation}"] = ok
            add_counts(summed, counts)
        results[f"{dimension}.sums_to_global"] = summed == totals

    for dimension in DIRECTIONAL_BREAKDOWN_DIMENSIONS:
        summed = new_counts()
        for counts in aggregate.breakdowns.get(dimension, {}).values():
            add_counts(summed, counts)
        results[f"{dimension}.sums_to_directional"] = all(
            summed[name] == totals[name] for name in _DIRECTIONAL_RECONCILED_FIELDS
        )

    # Equation (7), once per target population and against **its own**
    # policy's eligible count. Collapsing policies here is exactly the
    # comparison the accepted contract forbids.
    results["eligible_by_policy_sums_to_global"] = (
        sum(aggregate.eligible_by_policy.values()) == totals["outcome_eligible"]
    )
    for policy, levels in TARGET_LEVELS_BY_POLICY.items():
        eligible = aggregate.eligible_by_policy.get(policy, 0)
        for level in levels:
            counts = aggregate.targets.get(target_key(policy, level))
            if counts is None:
                # Sparse by design: a population with no observations has no
                # group. It must then have no eligible candidates either.
                results[f"target[{target_key(policy, level)}].absent_is_empty"] = (
                    eligible == 0
                )
                continue
            results[f"target[{target_key(policy, level)}].population"] = (
                sum(counts[name] for name in TARGET_FIELDS) == eligible
            )

    # Every target subgroup reconciles to the matching eligible target
    # population -- its own group's count for its own policy, never the
    # global candidate count.
    for dimension, groups in aggregate.target_breakdowns.items():
        for group, slice_ in groups.items():
            eligible_here = aggregate.eligible_breakdowns.get(dimension, {}).get(
                group, {}
            )
            for name, counts in slice_.items():
                policy = name.split("/", 1)[0]
                results[f"{dimension}[{group}].target[{name}]"] = (
                    sum(counts[field] for field in TARGET_FIELDS)
                    == eligible_here.get(policy, 0)
                )
        summed: Counts = {}
        for groups_eligible in aggregate.eligible_breakdowns.get(dimension, {}).values():
            for policy, value in groups_eligible.items():
                summed[policy] = summed.get(policy, 0) + value
        results[f"{dimension}.eligible_sums_to_policy"] = (
            summed == {k: v for k, v in aggregate.eligible_by_policy.items() if v}
        )
    return results


def require_reconciled(aggregate: ShardAggregate) -> dict[str, bool]:
    results = reconcile(aggregate)
    broken = sorted(name for name, ok in results.items() if not ok)
    if broken:
        raise AggregationError(
            f"aggregate does not reconcile: {', '.join(broken[:10])}"
        )
    return results


def breakdown_payload(aggregate: ShardAggregate) -> dict[str, dict[str, object]]:
    """Only observed groups, so no empty Cartesian-product table is built."""
    return {
        dimension: {
            name: {
                "counts": dict(counts),
                "metrics": report_metrics_payload(counts),
                "reconciles_to": (
                    "strategy_directional"
                    if dimension in DIRECTIONAL_BREAKDOWN_DIMENSIONS
                    else "total_candidate_opportunities"
                ),
            }
            for name, counts in sorted(groups.items())
        }
        for dimension, groups in sorted(aggregate.breakdowns.items())
    }
