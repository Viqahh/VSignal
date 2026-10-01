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

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal
from enum import StrEnum

from app.backtest.canonical import canonical_decimal
from app.signals.models import Direction

from .cross_asset_dataset import CrossAssetDatasetBar, CrossAssetSeriesKey
from .domain import HistoricalTargetOutcome, TargetState
from .errors import HistoricalEvaluationError
from .outcomes import OutcomeCandle, resolve_target_historical
from .replay import ReplayDecision, ReplaySelection, replay_decision_instant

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
    "breakdown_payload",
    "classify",
    "counts_from_payload",
    "fold",
    "is_outcome_eligible",
    "metrics_for",
    "new_counts",
    "outcome_bar",
    "reconcile",
    "report_metrics_payload",
    "require_reconciled",
    "stage_c",
]

AGGREGATION_CONTRACT_VERSION = "a10b5-full-replay-aggregation-v0.1"

#: Cross-asset risk defines one genuine target, so there is one target level
#: and no TP2/TP3 exists to report. Accepted crypto `risk-v0.3` keeps its own
#: three levels; the two populations are never merged (rebaseline §7, §9).
CROSS_ASSET_TARGET_POLICY = "CROSS_ASSET_PRIMARY_TARGET"
PRIMARY_TARGET_LEVEL = "PRIMARY"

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
    # A10B4's rolling window holds the last N *observed* bars and is never
    # reset by an absence, so no opportunity is excluded for a gap-related
    # warm-up reason. Reported as the frozen equation's own term.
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
    "tp_hit",
    "sl_hit",
    "expired",
    "ambiguous",
    "insufficient_data",
    # Expected 0 in a closed historical window, reported rather than assumed.
    "open",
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
    "tp_hit",
    "sl_hit",
    "expired",
    "ambiguous",
    "insufficient_data",
    "open",
)

_TARGET_STATE_FIELD = {
    TargetState.TP_HIT: "tp_hit",
    TargetState.SL_HIT: "sl_hit",
    TargetState.EXPIRED: "expired",
    TargetState.AMBIGUOUS: "ambiguous",
    TargetState.INSUFFICIENT_DATA: "insufficient_data",
    TargetState.OPEN: "open",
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
    """One classified candidate opportunity. Deliberately not retained.

    This is the classification of a `HistoricalObservation` (design §14.1),
    folded into counters immediately. A10B5 emits no per-observation stream.
    """

    asset_class: str
    instrument: str
    timeframe: str
    trading_style: str
    requested_strategy: str
    selected_strategy: str
    year: int
    decision_class: DecisionClass
    #: Stage-A direction. ``NO_TRADE`` for a non-directional decision.
    direction: str
    #: Present only for ``OUTCOME_ELIGIBLE`` -- an ineligible observation
    #: contributes no target state at all (§10.3.2).
    target_state: TargetState | None = None
    target_policy: str = CROSS_ASSET_TARGET_POLICY

    def __post_init__(self) -> None:
        eligible = self.decision_class is DecisionClass.OUTCOME_ELIGIBLE
        if eligible and self.target_state is None:
            raise AggregationError(
                "an outcome-eligible observation needs a target state"
            )
        if not eligible and self.target_state is not None:
            raise AggregationError(
                "an outcome-ineligible observation must contribute no target state"
            )

    def group(self, dimension: str) -> str:
        return str(self.year) if dimension == "year" else str(getattr(self, dimension))


def is_outcome_eligible(decision: ReplayDecision) -> bool:
    """Whether Stage B left a complete, actionable geometry.

    The single place this question is answered, so the shard loop and
    ``classify`` cannot disagree about which decisions Stage C must resolve.
    """
    return (
        decision.direction != Direction.NO_TRADE.value
        and decision.resolved_direction != Direction.NO_TRADE.value
        and None not in (decision.entry, decision.stop_loss, decision.take_profit)
    )


def classify(
    key: CrossAssetSeriesKey,
    decision: ReplayDecision,
    *,
    selection: ReplaySelection,
    year: int,
    target_state: TargetState | None,
) -> Observation:
    """Classify one emitted A10B4 decision into exactly one bucket.

    A10B4 produces a decision only when validation, features, strategy and
    the ``NEXT_BAR_OPEN`` reference all succeeded -- it raises otherwise --
    so an emitted decision is always analysis-available with a reference. A
    directional Stage-A decision whose Stage-B geometry is unusable is
    ``RISK_REJECTED``: risk was evaluated successfully and declined, which
    the accepted contract is explicit must not be called "risk unavailable"
    (§10.3.1 correction 2). Stage-A ``NO_TRADE`` stays ``STRATEGY_NO_TRADE``
    and is never folded into ``RISK_REJECTED``.
    """
    if decision.direction == Direction.NO_TRADE.value:
        decision_class = DecisionClass.STRATEGY_NO_TRADE
    elif is_outcome_eligible(decision):
        decision_class = DecisionClass.OUTCOME_ELIGIBLE
    else:
        decision_class = DecisionClass.RISK_REJECTED
    return Observation(
        asset_class=key.asset_class.value,
        instrument=key.instrument,
        timeframe=key.timeframe,
        trading_style=selection.style.value,
        requested_strategy=selection.requested_strategy.value,
        selected_strategy=decision.strategy_used,
        year=year,
        decision_class=decision_class,
        direction=decision.direction,
        target_state=target_state,
    )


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
    if observation.target_state is not None:
        counts[_TARGET_STATE_FIELD[observation.target_state]] += 1


@dataclass
class ShardAggregate:
    """One shard's aggregate. Merged by addition, so execution-order free."""

    slots: Counts = field(default_factory=lambda: new_counts(SLOT_FIELDS))
    totals: Counts = field(default_factory=new_counts)
    breakdowns: dict[str, dict[str, Counts]] = field(default_factory=dict)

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

    def _group(self, dimension: str, name: str) -> Counts:
        return self.breakdowns.setdefault(dimension, {}).setdefault(name, new_counts())

    def merge(self, other: ShardAggregate) -> None:
        add_counts(self.slots, other.slots)
        add_counts(self.totals, other.totals)
        for dimension, groups in other.breakdowns.items():
            for name, counts in groups.items():
                add_counts(self._group(dimension, name), counts)

    def payload(self) -> dict[str, object]:
        return {
            "slots": dict(self.slots),
            "totals": dict(self.totals),
            "breakdowns": {
                dimension: {
                    name: dict(counts) for name, counts in sorted(groups.items())
                }
                for dimension, groups in sorted(self.breakdowns.items())
            },
        }

    @classmethod
    def from_payload(cls, payload: Mapping[str, object]) -> ShardAggregate:
        if set(payload) != {"slots", "totals", "breakdowns"}:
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
        return cls(
            slots=counts_from_payload(SLOT_FIELDS, payload["slots"]),
            totals=counts_from_payload(DECISION_FIELDS, payload["totals"]),
            breakdowns=breakdowns,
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
    """Only the metrics A10 has frozen.

    No Sharpe, PnL, expectancy, profit factor or annualized return is
    computed anywhere, and no global "VSignal accuracy" number exists.
    """
    resolved = counts["tp_hit"] + counts["sl_hit"]
    settled = resolved + counts["expired"] + counts["ambiguous"]
    return {
        "signal_coverage": _rate(
            counts["outcome_eligible"], counts["total_candidate_opportunities"]
        ),
        "primary_vs_sl": _rate(counts["tp_hit"], resolved),
        "resolution_rate": _rate(resolved, settled),
        "expired_rate": _rate(counts["expired"], settled),
        "ambiguous_rate": _rate(counts["ambiguous"], settled),
    }


def report_metrics_payload(counts: Counts) -> dict[str, object]:
    return {name: rate.payload() for name, rate in sorted(metrics_for(counts).items())}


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
        "target_population": counts["tp_hit"]
        + counts["sl_hit"]
        + counts["expired"]
        + counts["ambiguous"]
        + counts["insufficient_data"]
        + counts["open"]
        == counts["outcome_eligible"],
        "direction_partition": counts["strategy_directional"]
        == counts["buy"] + counts["sell"],
        "news_subset": counts["historical_news_unsupported"]
        <= counts["analysis_unavailable"],
    }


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
