"""A10B5 crypto replay seam over the accepted ``historical-dataset-v0.1``.

Composition only. Every formula is the accepted one: features, strategy,
the `AUTO` router and `risk-v0.3` all come from
``build_analysis_snapshot_v3``, and outcomes from
``historical-outcome-policy-v0.2``. Nothing here recalculates any of them.

Four properties are load-bearing.

**Stage A is computed once, and never sees the future.** The accepted
composition reads ``reference_quote`` in ``_resolve_risk`` alone -- features,
strategy selection and `AUTO` routing never receive it. One call with the
next bar's open therefore yields Stage A over the prefix ending at ``C_k``
*and* Stage B from ``NEXT_BAR_OPEN``, with no extraction from A9 and no
second expensive pass. ``test_crypto_stage_a_ignores_the_reference_quote``
proves the independence rather than assuming it.

**Dynamic warm-up.** The history window is the accepted
``required_closed_history_bars(timeframe)`` -- 1441 at M1, 289 at M5, 140
elsewhere -- not the cross-asset 60.

**A gap is a genuine discontinuity.** Crypto trades continuously, so an
absent on-grid candle is missing data. The candidate before it has no
``NEXT_BAR_OPEN``, the segment ends, and the next candidate exists only
after a fresh contiguous window. Nothing is filled, interpolated or
bridged.

**Three genuine targets, one candidate.** `risk-v0.3` defines TP1/TP2/TP3
against one stop and one expiry. All three are resolved independently and
carried by a single observation, which counts once.
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.analysis.errors import InsufficientFeatureHistoryError
from app.analysis.models import ReferenceQuote
from app.market_data.models import Candle
from app.multi_strategy.analysis import (
    RiskScenarioStatusV3,
    StrategyAnalysisStatus,
    build_analysis_snapshot_v3,
)
from app.multi_strategy.domain import AUTO_ROUTER_VERSION, StrategyFamily
from app.multi_strategy.models import NewsRoutingStatus
from app.multi_strategy.news import NewsFetchResult
from app.multi_strategy.risk import RISK_VERSION_V3
from app.signals.models import Direction
from app.trading_modes.acquisition import required_closed_history_bars
from app.trading_modes.domain import TIMEFRAME_SECONDS_V2, TradingStyle
from app.trading_modes.features import FEATURE_VERSION_V2
from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from .aggregation import (
    CRYPTO_TARGET_LEVELS,
    CRYPTO_TARGET_POLICY,
    MULTI_MARKET_EVALUATION_VERSION,
    OPPORTUNITY_IDENTITY_VERSION,
    DecisionClass,
    Observation,
    ShardAggregate,
    opportunity_id,
)
from .dataset import (
    DATASET_SYMBOLS,
    DATASET_TIMEFRAMES,
    DatasetSeriesKey,
    DatasetSeriesSummary,
)
from .domain import (
    HISTORICAL_DATASET_VERSION,
    HISTORICAL_OUTCOME_POLICY_VERSION,
    EvidenceClass,
)
from .errors import HistoricalEvaluationError
from .lower_evidence import (
    LowerEvidenceCursor,
    unit_lower_evidence,
)
from .observations import ObservationShardWriter, SealedObservationShard
from .outcomes import OutcomeCandle, resolve_target_historical
from .persistence import iter_persisted_series
from .replay import ReplaySelection

__all__ = [
    "CRYPTO_ASSET_FAMILY",
    "CRYPTO_CELLS",
    "CRYPTO_SELECTIONS",
    "HISTORICAL_NEWS_UNAVAILABLE",
    "HISTORICAL_FEATURE_ROW_NOT_READY",
    "HISTORICAL_NEWS_UNSUPPORTED",
    "HISTORICAL_NEXT_BAR_OPEN",
    "NO_STRATEGY_SELECTED",
    "CryptoExecutionUnit",
    "CryptoReplayError",
    "crypto_observation_identity",
    "crypto_selections",
    "crypto_window_bars",
    "replay_crypto_unit",
]

CRYPTO_ASSET_FAMILY = "CRYPTO"

#: The source label on the internal historical reference quote. It is a
#: *replay* construction from a sealed candle's open, and must never be
#: mistaken for a live last-trade quote, a current quote, or anything a
#: provider returned -- no provider is involved anywhere in this module.
HISTORICAL_NEXT_BAR_OPEN = "HISTORICAL_NEXT_BAR_OPEN"

#: The accepted A10 §17 disposition: historical news is unsupported, and no
#: news is reconstructed or fetched.
HISTORICAL_NEWS_UNSUPPORTED = "HISTORICAL_NEWS_UNSUPPORTED"

#: Stage A could not produce a deterministic analysis from genuine sealed
#: inputs. The accepted feature engine reports the latest ``FeatureRow``
#: unready even though the full contiguous history window was supplied,
#: because one of its readiness fields is genuinely undefined for the
#: observed values -- not because evidence is missing.
#:
#: The production case: Binance really did return zero-volume (no-trade)
#: M1 candles from 2023-03-24T11:28:00Z -- 72 consecutive on BTCUSDT,
#: ETHUSDT and BNBUSDT, and 267 on SOLUSDT.
#: ``volume_change_series`` is ``volume_t / volume_(t-1) - 1`` and
#: documents ``None`` when the previous volume is 0, so every decision row
#: inside such a run has no ``volume_change_1``. That is the accepted
#: formula answering honestly, so the candidate is ANALYSIS_UNAVAILABLE --
#: it is a real candidate whose analysis could not be computed, which is
#: exactly what that bucket is for. The candle is not a gap, nothing is
#: filled, and no formula is changed to manufacture a value.
HISTORICAL_FEATURE_ROW_NOT_READY = "HISTORICAL_FEATURE_ROW_NOT_READY"

#: Recorded in an observation's ``selected_strategy`` when Stage A never
#: ran, so no concrete family was ever selected. Deliberately **not** a
#: ``StrategyFamily`` member and absent from ``STRATEGY_VERSIONS``, so it
#: can never be mistaken for a family that evaluated something -- and far
#: better than claiming AUTO "selected" anything.
NO_STRATEGY_SELECTED = "NONE_SELECTED"

#: The one deterministic news context a historical replay may use. It is an
#: *availability* result, not a decision, and it is built here rather than
#: fetched: ``evaluate_news`` and ``route_auto`` then apply the accepted
#: degradation unchanged, so `AUTO` is never silently treated as though
#: NEWS did not exist.
HISTORICAL_NEWS_UNAVAILABLE = NewsFetchResult(
    status=NewsRoutingStatus.UNAVAILABLE,
    events=(),
    degradation_reason=HISTORICAL_NEWS_UNSUPPORTED,
)

#: The accepted crypto universe: 4 symbols x 7 timeframes.
CRYPTO_CELLS: tuple[DatasetSeriesKey, ...] = tuple(
    DatasetSeriesKey(symbol, timeframe)
    for symbol in DATASET_SYMBOLS
    for timeframe in DATASET_TIMEFRAMES
)

#: A8 keeps `TradingStyle` and `Timeframe` independent and A9 keeps
#: `StrategyFamily` independent of both, so every cell takes every
#: combination: 4 styles x 6 requested families. There is deliberately **no**
#: compatibility matrix here -- adding one would contradict A8.
CRYPTO_SELECTIONS: tuple[ReplaySelection, ...] = tuple(
    ReplaySelection(style=style, requested_strategy=strategy)
    for style in sorted(TradingStyle, key=lambda item: item.value)
    for strategy in sorted(StrategyFamily, key=lambda item: item.value)
)


class CryptoReplayError(HistoricalEvaluationError):
    """A crypto replay refused to continue rather than guess."""

    code = "HISTORICAL_CRYPTO_REPLAY_ERROR"


def crypto_selections(key: DatasetSeriesKey) -> tuple[ReplaySelection, ...]:
    """The accepted selections for a crypto cell: all of them, for every cell."""
    del key  # independent of symbol and timeframe, by accepted design
    return CRYPTO_SELECTIONS


def crypto_window_bars(timeframe: str) -> int:
    """The accepted dynamic history window, never the cross-asset constant."""
    return required_closed_history_bars(timeframe)


@dataclass(frozen=True)
class CryptoExecutionUnit:
    """One crypto cell-year under one selection.

    Family-neutral and deliberately **not** the cross-asset ``ReplayShard``:
    that key carries the v0.2 composite hash, which a crypto unit must not
    assert. The selection is part of the identity here, so two selections
    over one cell-year can never collide in storage or in resume.
    """

    dataset_hash: str
    symbol: str
    timeframe: str
    year: int
    selection: ReplaySelection

    def canonical_id(self) -> str:
        return (
            f"{CRYPTO_ASSET_FAMILY}/{self.dataset_hash}/{self.symbol}"
            f"/{self.timeframe}/{self.year}#{self.selection_namespace()}"
        )

    def selection_namespace(self) -> str:
        """Full digest, never truncated: a collision would overwrite another
        selection's seal, and no accepted contract requires a short form."""
        return _sha256_json(self.selection.identity())

    def series_key(self) -> DatasetSeriesKey:
        return DatasetSeriesKey(self.symbol, self.timeframe)


def _sha256_json(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def crypto_observation_identity(
    unit: CryptoExecutionUnit,
    summary: DatasetSeriesSummary,
    lower_evidence: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """What a sealed crypto observation shard binds.

    The accepted crypto persistence contract publishes a **dataset** hash and
    a per-series summary; it exposes no per-series hash, so none is invented.
    The authoritative series identity is that summary. No filesystem path
    enters this.
    """
    return {
        "asset_family": CRYPTO_ASSET_FAMILY,
        "unit_id": unit.canonical_id(),
        "selection": unit.selection.identity(),
        "selection_namespace": unit.selection_namespace(),
        "dataset_version": HISTORICAL_DATASET_VERSION,
        "dataset_hash": unit.dataset_hash,
        "series_identity": {
            "symbol": summary.symbol,
            "timeframe": summary.timeframe,
            "candle_count": summary.candle_count,
            "first_open_time": (
                None
                if summary.first_open_time is None
                else summary.first_open_time.isoformat()
            ),
            "last_open_time": (
                None
                if summary.last_open_time is None
                else summary.last_open_time.isoformat()
            ),
            "segment_count": summary.segment_count,
        },
        "history_window_bars": crypto_window_bars(unit.timeframe),
        # Lower evidence can change a Stage-C outcome, so it is part of the
        # shard's identity: a shard sealed with no production cursor can
        # never be mistaken for one sealed with it.
        "lower_evidence": dict(
            unit_lower_evidence(unit.timeframe, None)
            if lower_evidence is None
            else lower_evidence
        ),
        "multi_market_evaluation_version": MULTI_MARKET_EVALUATION_VERSION,
        "opportunity_identity_version": OPPORTUNITY_IDENTITY_VERSION,
        "feature_version": FEATURE_VERSION_V2,
        "risk_version": RISK_VERSION_V3,
        "router_version": (
            AUTO_ROUTER_VERSION
            if unit.selection.requested_strategy is StrategyFamily.AUTO
            else None
        ),
        "outcome_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
        "target_policy": CRYPTO_TARGET_POLICY,
        "entry_reference_source": HISTORICAL_NEXT_BAR_OPEN,
        "news_disposition": HISTORICAL_NEWS_UNSUPPORTED,
        "evidence_class": EvidenceClass.HISTORICAL_SIMULATED.value,
    }


# --------------------------------------------------------------------------- #
# Stage A / Stage B
# --------------------------------------------------------------------------- #


def historical_reference_quote(next_candle: Candle) -> ReferenceQuote:
    """The ``NEXT_BAR_OPEN`` entry reference, as a trusted internal quote.

    Constructed **only** here, and only from a sealed candle's real open, so
    nothing upstream of Stage B can see an entry price. ``as_of`` is that
    candle's own open instant -- the moment the price was observed.
    """
    return ReferenceQuote(
        symbol=next_candle.symbol,
        price=next_candle.open,
        source=HISTORICAL_NEXT_BAR_OPEN,
        as_of=next_candle.open_time,
    )


@dataclass(frozen=True)
class CryptoDecision:
    """One crypto candidate's accepted analysis, Stage A and Stage B together.

    Produced by a single ``build_analysis_snapshot_v3`` call: Stage A cannot
    see ``reference_quote``, so one pass is causally identical to two and
    computes the expensive half once.
    """

    analysis_candle: Candle
    requested_strategy: StrategyFamily
    #: ``None`` when Stage A never ran, so nothing was selected.
    selected_strategy: StrategyFamily | None
    analysis_status: str
    unavailable_reason: str | None
    direction: Direction | None
    signal_strength: int | None
    router_version: str | None
    has_reference: bool
    entry_time: datetime | None
    entry: Decimal | None
    stop: Decimal | None
    targets: tuple[tuple[str, Decimal], ...]
    expires_at: datetime | None
    risk_reasons: tuple[str, ...]

    @property
    def decision_class(self) -> DecisionClass:
        """The accepted bucket, read from explicit statuses -- never from nulls.

        Order is the accepted one (design §10.3.1), with manual historical
        NEWS nested under analysis-unavailable.
        """
        if self.analysis_status != StrategyAnalysisStatus.AVAILABLE.value:
            if self.unavailable_reason == HISTORICAL_NEWS_UNSUPPORTED or (
                self.selected_strategy is StrategyFamily.NEWS
            ):
                return DecisionClass.HISTORICAL_NEWS_UNSUPPORTED
            return DecisionClass.ANALYSIS_UNAVAILABLE
        if self.direction is Direction.NO_TRADE:
            return DecisionClass.STRATEGY_NO_TRADE
        if not self.has_reference:
            return DecisionClass.REFERENCE_ENTRY_UNAVAILABLE
        if self.is_actionable:
            return DecisionClass.OUTCOME_ELIGIBLE
        return DecisionClass.RISK_REJECTED

    @property
    def is_actionable(self) -> bool:
        return (
            self.has_reference
            and self.direction in (Direction.BUY, Direction.SELL)
            and self.entry is not None
            and self.stop is not None
            and self.expires_at is not None
            and len(self.targets) == len(CRYPTO_TARGET_LEVELS)
        )


def crypto_stage_ab(
    window: Sequence[Candle],
    *,
    selection: ReplaySelection,
    next_candle: Candle | None,
) -> CryptoDecision:
    """The accepted analysis for one candidate, Stage A then Stage B.

    ``next_candle`` is ``None`` when the required next on-grid candle does
    not exist -- a gap, or the end of the series. The accepted composition is
    then called with no reference quote, which returns
    ``UNAVAILABLE_NO_REFERENCE_ENTRY`` and no risk decision: Stage A is
    preserved exactly and actionable risk never runs. A later candle is
    never substituted.
    """
    analysis_candle = window[-1]
    quote = None if next_candle is None else historical_reference_quote(next_candle)
    try:
        result = build_analysis_snapshot_v3(
            window,
            trading_style=selection.style,
            requested_strategy_family=selection.requested_strategy,
            reference_time=analysis_candle.close_time,
            reference_quote=quote,
            news_fetch_result=HISTORICAL_NEWS_UNAVAILABLE,
        )
    except InsufficientFeatureHistoryError:
        # The window was full and contiguous -- A10's own warm-up rule
        # already passed -- but a readiness field is genuinely undefined for
        # the observed values. That is a candidate whose analysis could not
        # be computed, not missing evidence and not a warm-up exclusion, so
        # it is recorded as ANALYSIS_UNAVAILABLE and the replay continues.
        # Nothing downstream of Stage A ran, so nothing downstream is
        # claimed: no selected family, no direction, no risk, no target.
        #
        # Manual historical NEWS keeps **precedence**. Its accepted
        # disposition does not depend on features at all: the request is
        # unsupported historically whatever the feature engine would have
        # said, and that answer was already accepted before this error was
        # ever caught here. Reporting it as a generic unready row would
        # regress it, and would also lose the one honest fact about it --
        # that NEWS was the family under evaluation.
        news = selection.requested_strategy is StrategyFamily.NEWS
        return CryptoDecision(
            analysis_candle=analysis_candle,
            requested_strategy=selection.requested_strategy,
            selected_strategy=StrategyFamily.NEWS if news else None,
            analysis_status=StrategyAnalysisStatus.UNAVAILABLE.value,
            unavailable_reason=(
                HISTORICAL_NEWS_UNSUPPORTED
                if news
                else HISTORICAL_FEATURE_ROW_NOT_READY
            ),
            direction=None,
            signal_strength=None,
            # AUTO is never routed here and no technical family is
            # evaluated, so there is no router version to record either way.
            router_version=None,
            # Whether the next on-grid candle existed is a separate
            # question from whether Stage A ran, and is recorded honestly.
            has_reference=next_candle is not None,
            entry_time=None if next_candle is None else next_candle.open_time,
            entry=None,
            stop=None,
            targets=(),
            expires_at=None,
            risk_reasons=(),
        )
    analysis = result.analysis
    strategy = analysis.strategy_analysis
    risk = result.risk_decision
    scenario = analysis.risk_scenario

    # The reference exists exactly when the required next candle did. The
    # accepted scenario status must agree: with no quote it can only be
    # UNAVAILABLE_NO_REFERENCE_ENTRY, or UNAVAILABLE_STRATEGY when the
    # strategy had nothing to price in the first place.
    has_reference = quote is not None
    if not has_reference and scenario.status is RiskScenarioStatusV3.AVAILABLE:
        raise CryptoReplayError(
            "risk became available without an entry reference, which the "
            "accepted composition must never do"
        )

    return CryptoDecision(
        analysis_candle=analysis_candle,
        requested_strategy=selection.requested_strategy,
        selected_strategy=analysis.selected_strategy_family,
        analysis_status=strategy.status.value,
        unavailable_reason=strategy.unavailable_reason,
        direction=None if result.strategy_decision is None else result.strategy_decision.direction,
        signal_strength=(
            None if result.strategy_decision is None else result.strategy_decision.signal_strength
        ),
        router_version=analysis.versions.router_version,
        has_reference=has_reference,
        entry_time=None if next_candle is None else next_candle.open_time,
        entry=None if risk is None else risk.entry,
        stop=None if risk is None else risk.stop,
        targets=(
            ()
            if risk is None
            else tuple(
                (f"TP{target.level}", target.price)
                for target in risk.targets
                if f"TP{target.level}" in CRYPTO_TARGET_LEVELS
            )
        ),
        expires_at=None if risk is None else risk.expires_at,
        risk_reasons=() if risk is None else tuple(risk.risk_reasons),
    )


# --------------------------------------------------------------------------- #
# Stage C -- all three genuine targets, independently
# --------------------------------------------------------------------------- #


def crypto_stage_c(
    decision: CryptoDecision,
    *,
    series: Sequence[OutcomeCandle],
    lower_series: Mapping[str, Sequence[OutcomeCandle]] | None = None,
) -> dict[str, str]:
    """Resolve TP1, TP2 and TP3 against the same stop, entry and expiry.

    Each level is a separate barrier question with its own answer, so each
    gets its own accepted resolution. They share one observation: three
    outcomes are not three candidates.
    """
    if decision.stop is None or decision.expires_at is None or decision.direction is None:
        raise CryptoReplayError("stage C requires complete Stage-B geometry")
    states: dict[str, str] = {}
    for level, price in decision.targets:
        outcome = resolve_target_historical(
            side=decision.direction.value,
            stop=decision.stop,
            target=price,
            series=series,
            entry_index=0,
            expires_at=decision.expires_at,
            base_timeframe=decision.analysis_candle.timeframe,
            lower_series=lower_series,
        )
        states[level] = outcome.state.value
    if set(states) != set(CRYPTO_TARGET_LEVELS):
        raise CryptoReplayError(
            f"{CRYPTO_TARGET_POLICY} requires exactly {CRYPTO_TARGET_LEVELS}"
        )
    return states


# --------------------------------------------------------------------------- #
# One streaming execution unit
# --------------------------------------------------------------------------- #


@dataclass
class _Queued:
    """One decision awaiting serialization, in decision order."""

    decision: CryptoDecision
    entry_index: int
    resolved: bool
    target_states: dict[str, str] = field(default_factory=dict)


def _observe(
    unit: CryptoExecutionUnit,
    decision: CryptoDecision,
    *,
    target_states: Mapping[str, str],
) -> Observation:
    """Build the `HistoricalObservation` for one crypto candidate.

    ``risk_reasons`` is preserved exactly as `risk-v0.3` reported it -- the
    accepted contract requires the reason, not a re-derived label.
    """
    decision_class = decision.decision_class
    eligible = decision_class is DecisionClass.OUTCOME_ELIGIBLE
    candle = decision.analysis_candle
    return Observation(
        observation_id=opportunity_id(
            dataset_hash=unit.dataset_hash,
            symbol=unit.symbol,
            timeframe=unit.timeframe,
            trading_style=unit.selection.style.value,
            requested_strategy_family=unit.selection.requested_strategy.value,
            analysis_candle_open_time=candle.open_time,
        ),
        asset_class=CRYPTO_ASSET_FAMILY,
        instrument=unit.symbol,
        timeframe=unit.timeframe,
        trading_style=unit.selection.style.value,
        requested_strategy=unit.selection.requested_strategy.value,
        selected_strategy=(
            NO_STRATEGY_SELECTED
            if decision.selected_strategy is None
            else decision.selected_strategy.value
        ),
        year=unit.year,
        analysis_candle_key=candle.open_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        analysis_reference_time=candle.close_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
        decision_class=decision_class,
        direction=(Direction.NO_TRADE if decision.direction is None else decision.direction).value,
        entry_time=(
            None
            if decision.entry_time is None
            else decision.entry_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        ),
        expires_at=(
            None
            if decision.expires_at is None
            else decision.expires_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        ),
        analysis_status=decision.analysis_status,
        outcome_ineligible_reason=None if eligible else decision_class.value,
        risk_reason_code=(
            None if not decision.risk_reasons else ",".join(decision.risk_reasons)
        ),
        target_states=dict(target_states),
        target_policy=CRYPTO_TARGET_POLICY,
    )


def _outcome_slice(
    candles: Sequence[Candle], start: int, expires_at: datetime, interval: timedelta
) -> list[Candle]:
    """Future evidence from the entry candle, truncated at a genuine gap.

    A missing interval is not "no barrier touch", not a closure, and never
    permission to use a later candle: the horizon is simply not fully
    observed, and the accepted resolver reports ``INSUFFICIENT_DATA`` on its
    own terms. A barrier resolved before the gap still resolves, because the
    accepted scan returns at the first touch.
    """
    out: list[Candle] = []
    for index in range(start, len(candles)):
        candle = candles[index]
        if index > start and candle.open_time != candles[index - 1].open_time + interval:
            break
        out.append(candle)
        if candle.close_time > expires_at:
            break
    return out


def replay_crypto_unit(
    root: Path,
    unit: CryptoExecutionUnit,
    *,
    summary: DatasetSeriesSummary,
    observation_root: Path | None = None,
    lower_evidence: LowerEvidenceCursor | None = None,
) -> tuple[ShardAggregate, SealedObservationShard | None]:
    """Replay one crypto cell-year under one selection, in one streaming pass.

    Bounded: a dynamic history window, one candle of lookahead, and a
    decision-order queue no longer than one holding horizon. Rows reach the
    sealed shard in analysis-decision order, and the aggregate is folded from
    the very same observations.
    """
    key = unit.series_key()
    if lower_evidence is not None:
        lower_evidence.require_for(unit.symbol, unit.timeframe)
    window_bars = crypto_window_bars(unit.timeframe)
    interval = timedelta(seconds=TIMEFRAME_SECONDS_V2[unit.timeframe])
    identity = crypto_observation_identity(
        unit, summary, unit_lower_evidence(unit.timeframe, lower_evidence)
    )

    aggregate = ShardAggregate()
    window: deque[Candle] = deque(maxlen=window_bars)
    queue: deque[_Queued] = deque()
    trail: list[Candle] = []
    trail_start = 0
    streamed = 0
    decisions = 0
    segment = 0
    observed_in_segment = 0
    previous: Candle | None = None
    pending_candle: Candle | None = None

    horizon_bars = _horizon_bars(unit, interval)
    capacity = max(horizon_bars + 4, window_bars)

    with _writer(observation_root, unit, identity) as writer:

        def emit(item: _Queued) -> None:
            observation = _observe(
                unit, item.decision, target_states=item.target_states
            )
            if writer is not None:
                writer.write(observation)
            aggregate.add(observation)

        def flush() -> None:
            while queue and queue[0].resolved:
                emit(queue.popleft())

        def resolve(item: _Queued) -> None:
            offset = item.entry_index - trail_start
            if offset < 0:
                raise CryptoReplayError(
                    f"{unit.symbol}/{unit.timeframe}: the entry reference left the "
                    "bounded trail before its horizon could be resolved"
                )
            assert item.decision.expires_at is not None
            evidence = _outcome_slice(
                trail, offset, item.decision.expires_at, interval
            )
            # Stage C, and only Stage C, reads finer evidence. Every field
            # of `item.decision` was fixed before this line.
            assert item.decision.entry_time is not None
            item.target_states = crypto_stage_c(
                item.decision,
                series=evidence,
                lower_series=(
                    None
                    if lower_evidence is None
                    else lower_evidence(
                        item.decision.entry_time, item.decision.expires_at
                    )
                ),
            )
            item.resolved = True

        def drain(*, final: bool) -> None:
            for item in queue:
                if item.resolved:
                    continue
                if not final and trail and trail[-1].close_time <= (
                    item.decision.expires_at or trail[-1].close_time
                ):
                    break
                resolve(item)
            flush()

        def decide(candle: Candle, next_candle: Candle | None) -> None:
            nonlocal decisions
            decisions += 1
            decision = crypto_stage_ab(
                tuple(window), selection=unit.selection, next_candle=next_candle
            )
            if decision.is_actionable:
                queue.append(_Queued(decision, streamed - 1, resolved=False))
            else:
                queue.append(_Queued(decision, -1, resolved=True))

        for candle in iter_persisted_series(root, key):
            gap = (
                previous is not None
                and candle.open_time != previous.open_time + interval
            )
            trail.append(candle)
            streamed += 1
            if len(trail) > 2 * capacity:
                del trail[: len(trail) - capacity]
                trail_start = streamed - len(trail)

            if pending_candle is not None:
                # Finish the previous candidate while its window is still
                # intact: it belongs to the segment that is about to end.
                window.append(pending_candle)
                observed_in_segment += 1
                if pending_candle.open_time.year == unit.year:
                    _count_slot(
                        aggregate, observed_in_segment - 1, window_bars, segment
                    )
                if _decidable(window, window_bars, pending_candle, unit.year):
                    # On a gap the required next candle does not exist, so no
                    # reference is offered and no later candle is substituted.
                    decide(pending_candle, None if gap else candle)

            if gap:
                # A genuine discontinuity ends the segment (A10A §6.3). The
                # history is cleared *after* the pre-gap candidate was
                # decided, so that candidate is never silently dropped.
                window.clear()
                segment += 1
                observed_in_segment = 0

            drain(final=False)
            previous = candle
            pending_candle = candle
            if candle.open_time.year > unit.year and not queue:
                # Nothing later can produce a candidate (the year is past) or
                # an outcome (the queue is empty).
                break

        if pending_candle is not None:
            # The series' final candle: Stage A can run, but no candle
            # follows, so there is no NEXT_BAR_OPEN.
            window.append(pending_candle)
            observed_in_segment += 1
            if pending_candle.open_time.year == unit.year:
                _count_slot(aggregate, observed_in_segment - 1, window_bars, segment)
            if _decidable(window, window_bars, pending_candle, unit.year):
                decide(pending_candle, None)
        drain(final=True)

        sealed = writer.seal() if writer is not None else None

    aggregate.slots["total_candidate_opportunities"] = decisions
    if decisions == 0:
        raise CryptoReplayError(
            f"{unit.symbol}/{unit.timeframe}: no replayable candidate in {unit.year}"
        )
    return aggregate, sealed


def _decidable(
    window: deque[Candle], window_bars: int, candle: Candle, year: int
) -> bool:
    return len(window) == window_bars and candle.open_time.year == year


def _count_slot(
    aggregate: ShardAggregate, position: int, window_bars: int, segment: int
) -> None:
    """The pre-opportunity tier, per contiguous segment.

    ``position`` is this candle's zero-based index within its segment: a
    candle earlier than the Nth can never be a decision candle, and which
    warm-up bucket it falls in depends only on whether a gap preceded the
    segment.
    """
    aggregate.slots["total_evaluation_slots"] += 1
    if position + 1 < window_bars:
        aggregate.slots[
            "warmup_excluded" if segment == 0 else "warmup_excluded_gap"
        ] += 1


def _horizon_bars(unit: CryptoExecutionUnit, interval: timedelta) -> int:
    """An upper bound on the candles one holding horizon can span."""
    horizon = STYLE_HORIZON_SECONDS[unit.selection.style]
    return -(-horizon // int(interval.total_seconds()))


@contextmanager
def _writer(
    observation_root: Path | None,
    unit: CryptoExecutionUnit,
    identity: Mapping[str, object],
) -> Iterator[ObservationShardWriter | None]:
    """One ``with`` either way, so the pass cannot forget to seal a branch."""
    if observation_root is None:
        yield None
        return
    with ObservationShardWriter(
        crypto_observation_directory(observation_root, unit),
        unit.year,
        identity=identity,
    ) as writer:
        yield writer


def crypto_observation_directory(
    observation_root: Path, unit: CryptoExecutionUnit
) -> Path:
    """Namespaced by asset family and selection, so nothing can collide."""
    return (
        observation_root
        / CRYPTO_ASSET_FAMILY.lower()
        / "selection"
        / unit.selection_namespace()
        / unit.symbol
        / unit.timeframe
    )
