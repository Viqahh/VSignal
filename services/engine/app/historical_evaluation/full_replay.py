"""A10B5 full-replay orchestration: preflight, shard units, run report.

Composes the accepted seams rather than owning any of their semantics:
A10B4 for Stage A/B and shard identity, ``aggregation`` for Stage C and the
counters, ``cross_asset_dataset`` for sealed bytes and atomic writes,
``multimarket`` for eligibility. There is one replay engine, one outcome
resolver and one session policy in the repository, and none of them is here.

Three properties are load-bearing.

**One streaming pass.** A shard's bars are pulled once. The same stream
feeds A10B4's decision loop, A10B4's digest fold and Stage C, through a
bounded trail of recent bars -- so the expensive Stage-A work is never done
twice and no series is materialized.

**Resume is at the aggregate unit.** A unit is reused only when it is bound
to the exact sealed A10B4 shard it was built from *and* to every current
reproducibility input. A reused unit runs no Stage A at all.

**A report exists only when it is complete.** Units and the report are
sealed atomically, each over its own content hash, so an interruption
leaves no valid-looking aggregate.
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.cross_asset.runtime import (
    ANALYSIS_VERSION,
    FEATURE_VERSION,
    RISK_VERSION,
    IncompatibleAnalysisInput,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle
from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from .aggregation import (
    AGGREGATION_CONTRACT_VERSION,
    CROSS_ASSET_TARGET_POLICY,
    MULTI_MARKET_EVALUATION_VERSION,
    OPPORTUNITY_IDENTITY_VERSION,
    PRIMARY_TARGET_LEVEL,
    AggregationError,
    DecisionClass,
    Observation,
    ShardAggregate,
    breakdown_payload,
    classify,
    is_outcome_eligible,
    opportunity_id,
    outcome_bar,
    report_metrics_payload,
    require_reconciled,
    stage_c,
    target_breakdown_payload,
    target_payload,
)
from .cross_asset_dataset import (
    CROSS_ASSET_COMPONENT_VERSION,
    CROSS_ASSET_SERIES_KEYS,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    iter_cross_asset_series,
    write_json_atomic,
)
from .crypto_replay import (
    CRYPTO_CELLS,
    CRYPTO_SELECTIONS,
    CryptoExecutionUnit,
    crypto_selections,
)
from .dataset import DatasetSeriesKey, DatasetSeriesSummary
from .domain import (
    HISTORICAL_DATASET_VERSION,
    HISTORICAL_OUTCOME_POLICY_VERSION,
    EvidenceClass,
)
from .multimarket import (
    ACCEPTED_CRYPTO_DATASET_HASH,
    HistoricalEligibility,
    historical_contract_for,
)
from .observations import (
    ObservationShardWriter,
    SealedObservationShard,
    read_sealed_shard,
)
from .outcomes import OutcomeCandle
from .persistence import verify_persisted_dataset
from .replay import (
    ENTRY_POLICY,
    REPLAY_CONTRACT_VERSION,
    REPLAY_WINDOW_BARS,
    STREAMED_SHARD_FIELDS,
    ReplayDatasetIdentity,
    ReplayDecision,
    ReplayError,
    ReplaySelection,
    ReplayShard,
    ReplayShardResult,
    bind_series,
    completed_shard_digest,
    fold_shard_result,
    is_segment_boundary,
    iter_shard_decisions,
    replay_decision_instant,
    reproducibility_inputs,
    sealed_dataset_identity,
    shard_checkpoint_path,
)

__all__ = [
    "COMPLETE_STATUS",
    "REHEARSAL_STATUS",
    "REPLAY_YEARS",
    "FullReplayPreflight",
    "FullReplayRun",
    "ShardUnit",
    "aggregate_unit_path",
    "selection_namespace",
    "selection_root",
    "accepted_selections",
    "preflight_full_replay",
    "preflight_full_universe",
    "unresolvable_entry_references",
    "observation_shard_directory",
    "observation_identity",
    "replay_shard_unit",
    "run_full_replay",
    "verify_full_replay_report",
]

#: The UTC calendar years inside the frozen evaluation window. The window
#: end is exclusive at midnight on 1 January, so the last year is excluded.
REPLAY_YEARS: tuple[int, ...] = tuple(
    range(FROZEN_WINDOW_START.year, FROZEN_WINDOW_END.year)
)

#: Extra bars kept beyond the horizon so a decision's coverage can be proven
#: (one bar past ``expires_at`` shows the horizon was fully observed).
_TRAIL_MARGIN = 4

#: A report is one of exactly these. A rehearsal is sealed honestly rather
#: than withheld, and the verifier refuses it as a production result.
COMPLETE_STATUS = "COMPLETE"
REHEARSAL_STATUS = "REHEARSAL"

_LIMITATIONS: tuple[str, ...] = (
    "Scope is the sealed cross-asset historical-dataset-v0.2 subset. The "
    "accepted crypto v0.1 dataset has no replay seam yet, so it is not "
    "replayed here; the artifact and aggregate already carry per-policy "
    "target populations, so the two are never merged when it lands.",
    "Cross-asset risk defines one genuine target. There is no TP2/TP3 and "
    "none is fabricated; results are not comparable with crypto TP1/TP2/TP3.",
    "NEWS is structurally excluded from accepted cross-asset OHLC "
    "strategies, so HISTORICAL_NEWS_UNSUPPORTED cannot arise and no "
    "historical news reconstruction exists.",
    "Stage C resolves against the base series. Finer-timeframe evidence is "
    "the accepted resolver's own channel and is exercised by tests, but this "
    "run supplies none, so an irreducibly ambiguous base candle is reported "
    "AMBIGUOUS rather than resolved. AMBIGUOUS enters neither side of "
    "TP-vs-SL, so this reduces resolution, never direction.",
    "The deterministic per-observation stream is sealed per execution unit "
    "and is the source of truth; this report is derived from it, and any UTC "
    "sub-window can be re-aggregated by filtering it without re-running any "
    "signal logic. The report itself carries no per-decision record.",
    "The crypto replay seam is not implemented, so a COMPLETE report over "
    "the whole accepted universe is not yet possible. A bounded run is "
    "sealed as REHEARSAL and the verifier refuses it as a production "
    "result.",
    "This run measures the frozen feature/strategy/risk policy. No "
    "parameter was tuned, and no win rate, PnL, Sharpe, expectancy or "
    "global VSignal accuracy figure is produced.",
)

_NEWS_DISPOSITION = (
    "HISTORICAL_NEWS_UNSUPPORTED -- NEWS is not an accepted cross-asset OHLC "
    "strategy family, so no cross-asset candidate can request or select it."
)


class FullReplayError(ReplayError):
    """A full replay refused to produce a number rather than guess one."""

    code = "HISTORICAL_FULL_REPLAY_ERROR"


def _sha256_json(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


# --------------------------------------------------------------------------- #
# Preflight
# --------------------------------------------------------------------------- #


def accepted_selections(key: CrossAssetSeriesKey) -> tuple[ReplaySelection, ...]:
    """Every selection the accepted cross-asset contract allows for ``key``.

    Enumerated by *asking* ``validate_compatibility`` rather than by
    carrying a second compatibility table: an incompatible style or family
    simply raises and is skipped, so runtime capability is never widened and
    the two can never drift apart. Sorted by value, so the order does not
    depend on enum declaration order or on any set iteration.
    """
    accepted: list[ReplaySelection] = []
    for style in sorted(TradingStyle, key=lambda item: item.value):
        for strategy in sorted(StrategyFamily, key=lambda item: item.value):
            candidate = ReplaySelection(style=style, requested_strategy=strategy)
            try:
                candidate.validate_for(key)
            except IncompatibleAnalysisInput:
                continue
            accepted.append(candidate)
    if not accepted:
        raise FullReplayError(f"{key.instrument}/{key.timeframe} accepts no selection")
    return tuple(accepted)


@dataclass(frozen=True)
class FullReplayPreflight:
    """The verified dataset identity and the exact eligible execution plan.

    One *execution unit* is ``(cell, selection, UTC year)``. The frozen
    A10B4 shard key carries no selection, so many units share one shard key
    -- which is why storage is namespaced by selection identity.
    """

    identity: ReplayDatasetIdentity
    executions: tuple[tuple[CrossAssetSeriesKey, ReplaySelection, int], ...]
    years: tuple[int, ...]
    gap_diagnostics: Mapping[str, Mapping[int, int]] = field(default_factory=dict)
    #: The verified crypto v0.1 identity, when a full-universe plan was
    #: built. The two populations live in separate physical roots and are
    #: deliberately not pretended to share one.
    crypto_dataset_hash: str | None = None
    crypto_executions: tuple[tuple[DatasetSeriesKey, ReplaySelection, int], ...] = ()
    crypto_summaries: Mapping[str, DatasetSeriesSummary] = field(default_factory=dict)

    def cells(self) -> tuple[CrossAssetSeriesKey, ...]:
        return tuple(dict.fromkeys(key for key, _, _ in self.executions))

    def selections(self) -> Mapping[str, tuple[ReplaySelection, ...]]:
        """The declared selection universe, in canonical order.

        Sorted rather than left in execution order, so planning the same
        units in a different sequence records the same universe -- and
        therefore the same run identity and report hash.
        """
        out: dict[str, set[ReplaySelection]] = {}
        for key, selection, _ in self.executions:
            out.setdefault(f"{key.instrument}/{key.timeframe}", set()).add(selection)
        return {
            cell: tuple(
                sorted(
                    values,
                    key=lambda item: (
                        item.style.value,
                        item.requested_strategy.value,
                    ),
                )
            )
            for cell, values in out.items()
        }

    @property
    def is_full_universe(self) -> bool:
        return self.crypto_dataset_hash is not None

    @property
    def production_run_ready(self) -> bool:
        """False until the production lower-evidence cursor exists.

        A plan can be complete and still not be runnable: Stage C's
        finer-timeframe evidence is an accepted part of
        ``historical-outcome-policy-v0.2`` and the production path does not
        supply it yet, so a run would systematically under-resolve ambiguity.
        """
        return False

    def blockers(self) -> tuple[str, ...]:
        out: list[str] = ["PRODUCTION_LOWER_EVIDENCE_CURSOR_NOT_IMPLEMENTED"]
        if not self.is_full_universe:
            out.append("CRYPTO_DATASET_NOT_VERIFIED")
        return tuple(out)

    def summary(self) -> dict[str, object]:
        cross_selections = sum(len(values) for values in self.selections().values())
        crypto_cells = len({key for key, _, _ in self.crypto_executions})
        crypto_selections_total = crypto_cells * len(CRYPTO_SELECTIONS)
        return {
            "dataset_version": self.identity.dataset_version,
            "composite_hash": self.identity.composite_hash,
            "session_policy_version": self.identity.session_policy_version,
            "crypto_dataset_version": (
                None if self.crypto_dataset_hash is None else HISTORICAL_DATASET_VERSION
            ),
            "crypto_dataset_hash": self.crypto_dataset_hash,
            "cross_asset_cells": len(self.cells()),
            "crypto_cells": crypto_cells,
            "total_cells": len(self.cells()) + crypto_cells,
            "cross_asset_selections": cross_selections,
            "crypto_selections": crypto_selections_total,
            "total_selections": cross_selections + crypto_selections_total,
            "cross_asset_units": len(self.executions),
            "crypto_units": len(self.crypto_executions),
            "total_units": len(self.executions) + len(self.crypto_executions),
            "years": list(self.years),
            "cells_with_recorded_gaps": len(self.gap_diagnostics),
            "recorded_gap_candidates": sum(
                sum(years.values()) for years in self.gap_diagnostics.values()
            ),
            "crypto_recorded_segments": sum(
                summary.segment_count for summary in self.crypto_summaries.values()
            ),
            "crypto_candles": sum(
                summary.candle_count for summary in self.crypto_summaries.values()
            ),
            "production_run_ready": self.production_run_ready,
            "blockers": list(self.blockers()),
        }

    def plan_identity(self) -> str:
        """A canonical digest of the declared plan, order-independent.

        Enumerating the sources in a different sequence must give the same
        plan, so the units are sorted by their canonical ids rather than
        left in discovery order.
        """
        return _sha256_json(
            {
                "years": list(self.years),
                "composite_hash": self.identity.composite_hash,
                "crypto_dataset_hash": self.crypto_dataset_hash,
                "cross_asset_units": sorted(
                    f"{key.instrument}/{key.timeframe}/{year}"
                    f"#{selection_namespace(selection)}"
                    for key, selection, year in self.executions
                ),
                "crypto_units": sorted(
                    CryptoExecutionUnit(
                        dataset_hash=self.crypto_dataset_hash or "",
                        symbol=key.symbol,
                        timeframe=key.timeframe,
                        year=year,
                        selection=selection,
                    ).canonical_id()
                    for key, selection, year in self.crypto_executions
                ),
            }
        )


def preflight_full_replay(
    root: Path,
    *,
    years: Sequence[int] = REPLAY_YEARS,
    selections_for: Callable[
        [CrossAssetSeriesKey], tuple[ReplaySelection, ...]
    ] = accepted_selections,
    gap_diagnostics: bool = True,
) -> FullReplayPreflight:
    """Verify the sealed dataset and the eligible universe, or fail closed.

    Provider-free. ``sealed_dataset_identity`` verifies the whole composite
    manifest for this root -- including the accepted crypto v0.1 hash
    reference -- and carries its per-series hashes; those must cover exactly
    the sealed subset, and the frozen universe must independently agree that
    each cell is ELIGIBLE under this composite hash. Three sources have to
    say the same thing before a single candle is replayed.

    The manifest is verified **once**: re-deriving the cell set through a
    second verification would rehash every sealed series again for an answer
    this identity already carries.

    Recorded gaps are **reported, never a blocker**. They have three
    separate accepted consequences -- segment reset, an unavailable Stage-B
    reference, and truncated Stage-C evidence -- each handled in the replay.
    Blocking on them would be A10B5 narrowing the universe.
    """
    identity = sealed_dataset_identity(root)
    expected = {f"{key.instrument}/{key.timeframe}" for key in CROSS_ASSET_SERIES_KEYS}
    if set(identity.series_hashes) != expected:
        raise FullReplayError("verified manifest cells are not the sealed subset")

    for key in CROSS_ASSET_SERIES_KEYS:
        contract = historical_contract_for(key.instrument)
        if contract.eligibility is not HistoricalEligibility.ELIGIBLE:
            raise FullReplayError(f"{key.instrument} is not historically eligible")
        if key.timeframe not in contract.eligible_timeframes:
            raise FullReplayError(
                f"{key.instrument}/{key.timeframe} is not an eligible timeframe"
            )
        if contract.historical_dataset_hash != identity.composite_hash:
            raise FullReplayError(
                f"{key.instrument} eligibility is bound to a different dataset hash"
            )

    ordered_years = tuple(sorted(set(years)))
    if not ordered_years or not set(ordered_years) <= set(REPLAY_YEARS):
        raise FullReplayError("years must be a non-empty subset of the frozen window")

    # Deterministic order: instrument, timeframe, trading style, requested
    # strategy, year. CROSS_ASSET_SERIES_KEYS is already sorted by the first
    # two, and `accepted_selections` by the next two.
    executions = tuple(
        (key, selection, year)
        for key in CROSS_ASSET_SERIES_KEYS
        for selection in selections_for(key)
        for year in ordered_years
    )
    return FullReplayPreflight(
        identity=identity,
        executions=executions,
        years=ordered_years,
        gap_diagnostics=(
            unresolvable_entry_references(root, years=ordered_years)
            if gap_diagnostics
            else {}
        ),
    )


def preflight_full_universe(
    cross_asset_root: Path,
    crypto_root: Path,
    *,
    years: Sequence[int] = REPLAY_YEARS,
    gap_diagnostics: bool = True,
) -> FullReplayPreflight:
    """Verify **both** accepted roots, then build the full-universe plan.

    The two populations live in separate physical roots and are verified by
    their own accepted verifiers -- the composite manifest for cross-assets,
    ``verify_persisted_dataset`` for crypto. A hash that does not match the
    accepted evidence is an error, never a flag to carry on with, and a full
    plan is impossible if either side fails. Provider-free.
    """
    plan = preflight_full_replay(
        cross_asset_root, years=years, gap_diagnostics=gap_diagnostics
    )
    manifest = verify_persisted_dataset(crypto_root)
    if manifest.dataset_hash != ACCEPTED_CRYPTO_DATASET_HASH:
        raise FullReplayError(
            "the supplied crypto root does not verify to the accepted "
            "historical-dataset-v0.1 hash"
        )
    summaries = {
        f"{summary.symbol}/{summary.timeframe}": summary
        for summary in manifest.series_summaries
    }
    expected = {f"{key.symbol}/{key.timeframe}" for key in CRYPTO_CELLS}
    if set(summaries) != expected:
        raise FullReplayError(
            "the verified crypto manifest does not cover the accepted 28 cells"
        )
    # Deterministic order: family, symbol, timeframe, style, requested
    # strategy, year. CRYPTO_CELLS and CRYPTO_SELECTIONS are already sorted.
    crypto_executions = tuple(
        (key, selection, year)
        for key in CRYPTO_CELLS
        for selection in crypto_selections(key)
        for year in plan.years
    )
    return replace(
        plan,
        crypto_dataset_hash=manifest.dataset_hash,
        crypto_executions=crypto_executions,
        crypto_summaries=summaries,
    )


def unresolvable_entry_references(
    root: Path,
    *,
    years: Sequence[int] = REPLAY_YEARS,
    cells: Sequence[CrossAssetSeriesKey] = CROSS_ASSET_SERIES_KEYS,
) -> dict[str, dict[int, int]]:
    """Recorded-gap diagnostics: candidates with no ``NEXT_BAR_OPEN``, per year.

    A genuine recorded gap is **not** a blocker. It has three separate
    accepted consequences, each handled in the replay: the feature history
    resets (``warmup_excluded_gap``), the Stage-B reference is
    ``REFERENCE_ENTRY_UNAVAILABLE``, and Stage-C evidence truncates so an
    unresolved horizon becomes ``INSUFFICIENT_DATA``. This exists only so a
    preflight can *report* their shape before a long run, which is why it is
    measured at decode speed with no Stage A.

    The question "is this a gap?" is answered by A10B4's own
    ``is_segment_boundary`` -- the same predicate the replay uses -- so a
    diagnostic can never disagree with the run it describes.

    Returns ``{"INSTRUMENT/TIMEFRAME": {year: candidates_without_reference}}``.
    Provider-free.
    """
    wanted = set(years)
    blocked: dict[str, dict[int, int]] = {}
    for key in cells:
        previous: date | datetime | None = None
        affected: dict[int, int] = {}
        for bar in iter_cross_asset_series(root, key):
            if (
                previous is not None
                and previous.year in wanted
                and is_segment_boundary(key, previous, bar)
            ):
                affected[previous.year] = affected.get(previous.year, 0) + 1
            previous = bar.key
        if affected:
            blocked[f"{key.instrument}/{key.timeframe}"] = affected
    return blocked


# --------------------------------------------------------------------------- #
# One shard: stream once, decide, resolve, aggregate
# --------------------------------------------------------------------------- #


@contextmanager
def _observation_writer(
    observation_root: Path | None,
    selection: ReplaySelection,
    key: CrossAssetSeriesKey,
    year: int,
    unit: Mapping[str, object],
) -> Iterator[ObservationShardWriter | None]:
    """The shard's writer, or ``None`` when no observation root was given.

    One ``with`` either way, so the streaming pass has a single shape and
    cannot forget to seal on one branch.
    """
    if observation_root is None:
        yield None
        return
    with ObservationShardWriter(
        observation_shard_directory(observation_root, selection, key),
        year,
        identity=unit,
    ) as writer:
        yield writer


def observation_shard_directory(
    observation_root: Path, selection: ReplaySelection, key: CrossAssetSeriesKey
) -> Path:
    """Namespaced by selection, for the same reason checkpoints are."""
    return (
        observation_root
        / "selection"
        / selection_namespace(selection)
        / key.instrument
        / key.timeframe
    )


def observation_identity(
    identity: ReplayDatasetIdentity,
    shard: ReplayShard,
    selection: ReplaySelection,
    series_hash: str,
) -> dict[str, object]:
    """What a sealed observation shard binds. No absolute path, by design.

    Everything here is identical for every row of the shard, which is why it
    lives in the header once rather than on each observation.
    """
    return {
        "shard_id": shard.canonical_id(),
        "selection": selection.identity(),
        "selection_namespace": selection_namespace(selection),
        "dataset_version": identity.dataset_version,
        "composite_hash": identity.composite_hash,
        "series_hash": series_hash,
        "session_policy_version": identity.session_policy_version,
        "dataset_component_version": CROSS_ASSET_COMPONENT_VERSION,
        "replay_contract_version": REPLAY_CONTRACT_VERSION,
        "entry_policy": ENTRY_POLICY,
        "analysis_version": ANALYSIS_VERSION,
        "feature_version": FEATURE_VERSION,
        "risk_version": RISK_VERSION,
        "outcome_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
        # The multi-market identity, not the crypto-only legacy constant.
        "multi_market_evaluation_version": MULTI_MARKET_EVALUATION_VERSION,
        "opportunity_identity_version": OPPORTUNITY_IDENTITY_VERSION,
        "target_policy": CROSS_ASSET_TARGET_POLICY,
        "evidence_class": EvidenceClass.HISTORICAL_SIMULATED.value,
    }


def _observe(
    key: CrossAssetSeriesKey,
    decision: ReplayDecision,
    *,
    selection: ReplaySelection,
    year: int,
    unit: Mapping[str, object],
    horizon: timedelta,
    target_states: Mapping[str, str],
) -> Observation:
    """Build the full `HistoricalObservation` for one A10B4 decision.

    `classify` owns the accepted bucket order and nothing else; this is the
    only place a `HistoricalObservation` is built. It adds the temporal and
    provenance fields the artifact contract requires, and nothing it cannot
    source honestly -- `cross_asset_risk_levels` publishes no reason code,
    so `risk_reason_code` stays absent rather than invented.
    """
    decision_class = classify(decision)
    reference_time = datetime.strptime(
        decision.decision_at, "%Y-%m-%dT%H:%M:%S.%fZ"
    ).replace(tzinfo=UTC)
    # The analysis candle's own open instant: C_k closed one interval after
    # it opened, which is the accepted identity's temporal field.
    open_time = reference_time - key.interval
    eligible = decision_class is DecisionClass.OUTCOME_ELIGIBLE
    return Observation(
        observation_id=opportunity_id(
            dataset_hash=str(unit["composite_hash"]),
            symbol=key.instrument,
            timeframe=key.timeframe,
            trading_style=selection.style.value,
            requested_strategy_family=selection.requested_strategy.value,
            analysis_candle_open_time=open_time,
        ),
        asset_class=key.asset_class.value,
        instrument=key.instrument,
        timeframe=key.timeframe,
        trading_style=selection.style.value,
        requested_strategy=selection.requested_strategy.value,
        selected_strategy=decision.strategy_used,
        year=year,
        analysis_candle_key=decision.decision_key,
        analysis_reference_time=decision.decision_at,
        decision_class=decision_class,
        direction=decision.direction,
        entry_time=decision.entry_reference_key,
        expires_at=(
            None
            if not decision.has_reference
            else (reference_time + horizon).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        ),
        outcome_ineligible_reason=None if eligible else decision_class.value,
        risk_reason_code=None,
        target_states=dict(target_states),
        target_policy=CROSS_ASSET_TARGET_POLICY,
    )


@dataclass
class _Queued:
    """One decision awaiting serialization, in decision order.

    Stage C resolves eligible items as evidence arrives, which is not
    decision order -- a long-horizon candidate resolves after later, shorter
    ones. The accepted canonical evaluation order is by analysis candle, so
    items are flushed only from the **head** once the head is resolved.
    Memory stays bounded: an item is resolvable within its horizon, so the
    queue never holds more than one horizon's worth.
    """

    decision: ReplayDecision
    entry_index: int
    expires_at: datetime | None
    resolved: bool
    target_states: dict[str, str] = field(default_factory=dict)


LowerSeriesFor = Callable[
    [CrossAssetSeriesKey, ReplayDecision],
    Mapping[str, Sequence[OutcomeCandle]] | None,
]


def replay_shard_unit(
    root: Path,
    key: CrossAssetSeriesKey,
    *,
    identity: ReplayDatasetIdentity,
    selection: ReplaySelection,
    year: int,
    series_hash: str | None = None,
    lower_series_for: LowerSeriesFor | None = None,
    observation_root: Path | None = None,
) -> tuple[ReplayShardResult, ShardAggregate, SealedObservationShard | None]:
    """Replay one sealed cell-year and aggregate it in one streaming pass.

    Stage A and Stage B come from ``iter_shard_decisions`` untouched; the
    sealed shard digest comes from ``fold_shard_result`` untouched. The only
    thing added is Stage C, which reads a bounded trail of bars **after** the
    entry reference and nothing else.

    With ``observation_root`` the observation stream is written to a sealed
    shard as it is produced, and the aggregate is folded from the very same
    `Observation` objects -- one canonical fold, so re-aggregating the sealed
    rows later reproduces these counters exactly.
    """
    selection.validate_for(key)
    resolved_hash = series_hash or bind_series(root, key, identity)
    shard = ReplayShard(
        composite_hash=identity.composite_hash,
        instrument=key.instrument,
        timeframe=key.timeframe,
        year=year,
    )
    horizon = timedelta(seconds=STYLE_HORIZON_SECONDS[selection.style])
    # Each bar advances the clock by at least one interval, so this is an
    # upper bound on the bars a horizon can span -- session closures only
    # ever make it fewer.
    horizon_bars = -(-int(horizon.total_seconds()) // int(key.interval.total_seconds()))
    capacity = max(horizon_bars + _TRAIL_MARGIN, REPLAY_WINDOW_BARS)

    unit = observation_identity(identity, shard, selection, resolved_hash)
    aggregate = ShardAggregate()
    trail: list[CrossAssetDatasetBar] = []
    queue: deque[_Queued] = deque()
    state = {"streamed": 0, "trail_start": 0, "decisions": 0}

    def emit(item: _Queued) -> None:
        """The single fold: one observation, written and counted once.

        Called only from the queue head, so rows reach the sealed shard in
        analysis-decision order. Re-aggregating the sealed rows reproduces
        these counters exactly, and any UTC sub-window can be recovered by
        filtering `analysis_reference_time`.
        """
        observation = _observe(
            key,
            item.decision,
            selection=selection,
            year=year,
            unit=unit,
            horizon=horizon,
            target_states=item.target_states,
        )
        if writer is not None:
            writer.write(observation)
        aggregate.add(observation)

    def flush() -> None:
        while queue and queue[0].resolved:
            emit(queue.popleft())

    def tap() -> Iterator[CrossAssetDatasetBar]:
        """Stream the series once, counting the pre-opportunity tier.

        Warm-up is **per contiguous segment**, not per series (A10A §6.3).
        The boundary comes from A10B4's own ``is_segment_boundary``, so this
        cannot disagree with the replay about what a gap is -- and a session
        closure is not one, so it never starts a segment.
        """
        previous: CrossAssetDatasetBar | None = None
        segment = 0
        observed_in_segment = 0
        for bar in iter_cross_asset_series(root, key):
            if previous is not None and is_segment_boundary(key, previous.key, bar):
                segment += 1
                observed_in_segment = 0
            observed_in_segment += 1
            previous = bar
            trail.append(bar)
            state["streamed"] += 1
            if len(trail) > 2 * capacity:
                del trail[: len(trail) - capacity]
                state["trail_start"] = state["streamed"] - len(trail)
            if bar.key.year == year:
                aggregate.slots["total_evaluation_slots"] += 1
                # A candle earlier than the Nth of its segment can never be
                # a decision bar -- A10B4's own window rule, not a second
                # copy of its loop. Which warm-up bucket it falls in depends
                # only on whether a gap preceded the segment.
                if observed_in_segment < REPLAY_WINDOW_BARS:
                    aggregate.slots[
                        "warmup_excluded" if segment == 0 else "warmup_excluded_gap"
                    ] += 1
            yield bar
            # Draining here rather than in the decision loop is load-bearing.
            # A10B4 streams the whole series but yields decisions only for the
            # shard's year, so past the year end there are no yields left to
            # hang work on -- and a queued entry reference would scroll out of
            # the bounded trail before its horizon was covered.
            drain(final=False)
            if bar.key.year > year and not queue:
                # Nothing after this can produce a decision (the year is past)
                # or an outcome (the queue is empty), so the remaining years of
                # the series are not read at all.
                return

    def resolve(item: _Queued) -> None:
        offset = item.entry_index - state["trail_start"]
        if offset < 0:
            raise FullReplayError(
                f"{key.instrument}/{key.timeframe}: the entry reference left the "
                "bounded trail before its horizon could be resolved"
            )
        # Stage C's evidence stops at the first genuine gap. A missing
        # interval is not "no barrier touch", not a closure unless the
        # session policy says so, and never permission to jump to the later
        # bar -- so the truncated horizon is simply not fully observed, and
        # the accepted resolver reports INSUFFICIENT_DATA on its own terms.
        # A barrier authoritatively resolved before the gap still resolves,
        # because the accepted scan returns at the first touch.
        end = offset
        while end < len(trail):
            bar = trail[end]
            end += 1
            if replay_decision_instant(key, bar.key) > item.expires_at:
                break
            if end < len(trail) and is_segment_boundary(key, bar.key, trail[end]):
                break
        series = [outcome_bar(key, trail[index]) for index in range(offset, end)]
        outcome = stage_c(
            key,
            item.decision,
            series=series,
            expires_at=item.expires_at,
            lower_series=(
                None if lower_series_for is None else lower_series_for(key, item.decision)
            ),
        )
        item.target_states = {PRIMARY_TARGET_LEVEL: outcome.state.value}
        item.resolved = True

    def drain(*, final: bool) -> None:
        """Resolve whatever now has evidence, then flush in decision order."""
        for item in queue:
            if item.resolved:
                continue
            if not final and replay_decision_instant(key, trail[-1].key) <= (
                item.expires_at or trail[-1].key
            ):
                break
            resolve(item)
        flush()

    def classified() -> Iterator[ReplayDecision]:
        for decision in iter_shard_decisions(
            key, tap(), selection=selection, year=year
        ):
            state["decisions"] += 1
            if is_outcome_eligible(decision):
                # An eligible decision has a reference, so the generator has
                # just produced the lookahead bar: it is the newest bar and
                # C_k is the one before it. A record *without* a reference --
                # a gap, or the series' final candle -- has no lookahead bar
                # at all, which is why this arithmetic sits on this branch.
                queue.append(
                    _Queued(
                        decision,
                        state["streamed"] - 1,
                        replay_decision_instant(key, trail[-2].key) + horizon,
                        resolved=False,
                    )
                )
            else:
                # Ineligible: resolved on arrival, with no target state. It
                # still queues, so it cannot overtake an earlier candidate
                # whose horizon is still open.
                queue.append(_Queued(decision, -1, None, resolved=True))
            yield decision
        drain(final=True)

    sealed: SealedObservationShard | None = None
    with _observation_writer(observation_root, selection, key, year, unit) as writer:
        result = fold_shard_result(
            shard,
            identity,
            selection,
            resolved_hash,
            classified(),
            label=f"{key.instrument}/{key.timeframe}",
        )
        if writer is not None:
            sealed = writer.seal()
    # Equation (1). A10B4 emits exactly one record per candidate -- including
    # the terminal one and every unavailable reference -- so the candidate
    # total is the record count, and the identity is a genuine check rather
    # than a definition.
    aggregate.slots["total_candidate_opportunities"] = state["decisions"]
    require_reconciled(aggregate)
    return result, aggregate, sealed


# --------------------------------------------------------------------------- #
# Aggregate units: atomic seal and exact resume
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ShardUnit:
    """A sealed per-shard aggregate, bound to the A10B4 shard it came from."""

    shard: ReplayShard
    selection: ReplaySelection
    source: Mapping[str, object]
    source_checkpoint_digest: str
    aggregate: ShardAggregate
    #: The sealed observation shard this aggregate was folded from, when the
    #: run persisted one. Bound here so resume cannot reuse an aggregate
    #: whose authoritative rows are missing or no longer match.
    observation_digest: str | None = None
    observation_count: int | None = None

    @property
    def unit_id(self) -> str:
        """Shard key plus selection -- the actual execution unit."""
        return f"{self.shard.canonical_id()}#{selection_namespace(self.selection)}"

    def payload(self) -> dict[str, object]:
        content = self.content()
        return {
            "status": "COMPLETE",
            "content": content,
            "unit_digest": _sha256_json(content),
        }

    def content(self) -> dict[str, object]:
        return {
            "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
            "unit_id": self.unit_id,
            "selection": self.selection.identity(),
            "source": dict(self.source),
            "source_checkpoint_digest": self.source_checkpoint_digest,
            "observation_digest": self.observation_digest,
            "observation_count": self.observation_count,
            "aggregate": self.aggregate.payload(),
        }

    def digest(self) -> str:
        return _sha256_json(self.content())


def selection_namespace(selection: ReplaySelection) -> str:
    """A deterministic directory name for one selection.

    The frozen A10B4 shard key is ``(dataset_hash, instrument, timeframe,
    year)`` and deliberately carries no selection, but A10B5 evaluates many
    selections over one shard. Storage is therefore namespaced by a digest
    of the selection identity, so one selection can never overwrite
    another's checkpoint -- and the frozen shard key is not widened to
    solve a storage-layout problem. Hashed rather than concatenated so the
    path stays bounded whatever a future selection carries.
    """
    return _sha256_json(selection.identity())[:16]


def selection_root(checkpoint_root: Path, selection: ReplaySelection) -> Path:
    return checkpoint_root / "selection" / selection_namespace(selection)


def aggregate_unit_path(
    checkpoint_root: Path, shard: ReplayShard, selection: ReplaySelection
) -> Path:
    """One file per (shard, selection), beside that selection's A10B4 seal."""
    return (
        selection_root(checkpoint_root, selection)
        / shard.instrument
        / shard.timeframe
        / f"{shard.year}.aggregate.json"
    )


def _load_unit(
    checkpoint_root: Path,
    shard: ReplayShard,
    identity: ReplayDatasetIdentity,
    selection: ReplaySelection,
    series_hash: str,
    *,
    observation_root: Path | None = None,
) -> ShardUnit | None:
    """Reuse a unit only when it is provably this shard's, else ``None``.

    Three gates, each biting on something different: the unit's own digest
    (a truncated or edited unit), the sealed A10B4 checkpoint digest (a unit
    built from different decisions, or a tampered source shard), and every
    current reproducibility input (a different selection or dataset reusing
    the same shard key).
    """
    path = aggregate_unit_path(checkpoint_root, shard, selection)
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(stored, dict) or stored.get("status") != "COMPLETE":
        return None
    if set(stored) != {"status", "content", "unit_digest"}:
        return None
    content = stored.get("content")
    if not isinstance(content, dict) or set(content) != {
        "aggregation_contract_version",
        "unit_id",
        "selection",
        "source",
        "source_checkpoint_digest",
        "observation_digest",
        "observation_count",
        "aggregate",
    }:
        return None
    if _sha256_json(content) != stored.get("unit_digest"):
        return None
    if content["aggregation_contract_version"] != AGGREGATION_CONTRACT_VERSION:
        return None

    sealed = completed_shard_digest(selection_root(checkpoint_root, selection), shard)
    if sealed is None or sealed != content["source_checkpoint_digest"]:
        return None

    source = content["source"]
    expected = reproducibility_inputs(shard, identity, selection, series_hash)
    if not isinstance(source, Mapping):
        return None
    if set(source) != set(expected) | STREAMED_SHARD_FIELDS:
        return None
    if {name: source[name] for name in expected} != expected:
        return None
    if content["unit_id"] != f"{shard.canonical_id()}#{selection_namespace(selection)}":
        return None
    if content["selection"] != selection.identity():
        return None
    try:
        aggregate = ShardAggregate.from_payload(content["aggregate"])
    except (AggregationError, KeyError, TypeError):
        return None

    # The authoritative rows must still be there and still verify. An
    # aggregate whose observation shard is missing, truncated or edited is
    # not evidence of anything, so it is replayed.
    if observation_root is not None:
        sealed = read_sealed_shard(
            observation_shard_directory(observation_root, selection, _cell_of(shard)),
            shard.year,
            expected_identity=reproducibility_observation_unit(
                identity, shard, selection, series_hash
            ),
        )
        if sealed is None:
            return None
        if sealed.digest() != content["observation_digest"]:
            return None
        if sealed.observation_count != content["observation_count"]:
            return None
    elif content["observation_digest"] is not None:
        return None

    return ShardUnit(
        shard=shard,
        selection=selection,
        source=dict(source),
        source_checkpoint_digest=str(content["source_checkpoint_digest"]),
        aggregate=aggregate,
        observation_digest=(
            None
            if content["observation_digest"] is None
            else str(content["observation_digest"])
        ),
        observation_count=(
            None
            if content["observation_count"] is None
            else int(content["observation_count"])
        ),
    )


def _cell_of(shard: ReplayShard) -> CrossAssetSeriesKey:
    return CrossAssetSeriesKey(shard.instrument, shard.timeframe)


def reproducibility_observation_unit(
    identity: ReplayDatasetIdentity,
    shard: ReplayShard,
    selection: ReplaySelection,
    series_hash: str,
) -> dict[str, object]:
    """The observation-shard identity, rebuilt without running anything."""
    return observation_identity(identity, shard, selection, series_hash)


# --------------------------------------------------------------------------- #
# The run
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class FullReplayRun:
    status: str
    run_identity: str
    report_hash: str
    report_path: Path
    units: tuple[ShardUnit, ...]
    aggregate: ShardAggregate
    reconciliation: Mapping[str, bool]
    resumed_shards: int
    core: Mapping[str, object]


def _run_identity(
    plan: FullReplayPreflight, units: Sequence[ShardUnit]
) -> dict[str, object]:
    """Everything a rerun would have to match, and no absolute path.

    Each unit contributes its A10B4 content identity, its selection, the
    digest over the whole aggregate unit and the digest of the sealed
    observation shard it was folded from -- so a changed source series,
    selection, policy version or observation shard all produce a different
    run identity without this function having to know which input moved.
    The declared selection universe is bound too, so narrowing the fan-out
    is visible in the identity rather than silent.
    """
    identity = plan.identity
    return {
        "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
        "replay_contract_version": REPLAY_CONTRACT_VERSION,
        "multi_market_evaluation_version": MULTI_MARKET_EVALUATION_VERSION,
        "opportunity_identity_version": OPPORTUNITY_IDENTITY_VERSION,
        "outcome_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
        "dataset_component_version": CROSS_ASSET_COMPONENT_VERSION,
        "analysis_version": ANALYSIS_VERSION,
        "feature_version": FEATURE_VERSION,
        "risk_version": RISK_VERSION,
        "dataset_version": identity.dataset_version,
        "composite_hash": identity.composite_hash,
        "crypto_dataset_hash": ACCEPTED_CRYPTO_DATASET_HASH,
        "session_policy_version": identity.session_policy_version,
        "entry_policy": ENTRY_POLICY,
        "target_policy": CROSS_ASSET_TARGET_POLICY,
        "evaluation_window_start": FROZEN_WINDOW_START.isoformat(),
        "evaluation_window_end": FROZEN_WINDOW_END.isoformat(),
        "years": list(plan.years),
        "declared_execution_units": len(plan.executions),
        "selection_universe": {
            cell: [item.identity() for item in values]
            for cell, values in sorted(plan.selections().items())
        },
        "units": [
            {
                "unit_id": unit.unit_id,
                "selection": unit.selection.identity(),
                "source": dict(unit.source),
                "unit_digest": unit.digest(),
                "observation_digest": unit.observation_digest,
            }
            for unit in sorted(units, key=lambda item: item.unit_id)
        ],
    }


def run_full_replay(
    root: Path,
    *,
    checkpoint_root: Path,
    report_path: Path,
    observation_root: Path | None = None,
    preflight: FullReplayPreflight | None = None,
    unit_limit: int | None = None,
    lower_series_for: LowerSeriesFor | None = None,
    progress: Callable[[ReplayShard, ReplaySelection, bool], None] | None = None,
) -> FullReplayRun:
    """Replay and aggregate the eligible universe, then seal one report.

    ``unit_limit`` bounds a **rehearsal** to the first N execution units of
    the deterministic plan. A rehearsal is sealed with status ``REHEARSAL``,
    which ``verify_full_replay_report`` refuses as a complete report -- a
    partial run can never be mistaken for the full universe, whatever its
    numbers look like.

    A ``COMPLETE`` report additionally requires an observation root: the
    deterministic observation stream is the accepted source of truth, so an
    aggregate with no authoritative rows behind it is not a production
    result.
    """
    plan = preflight or preflight_full_replay(root)
    rehearsal = unit_limit is not None and unit_limit < len(plan.executions)
    executions = plan.executions if unit_limit is None else plan.executions[:unit_limit]
    if not executions:
        raise FullReplayError("the replay plan is empty")
    if not rehearsal and observation_root is None:
        raise FullReplayError(
            "a complete run must persist its observation stream; pass "
            "observation_root, or bound the run with unit_limit to seal a "
            "rehearsal instead"
        )

    units: list[ShardUnit] = []
    total = ShardAggregate()
    resumed = 0
    series_hashes: dict[CrossAssetSeriesKey, str] = {}

    for key, selection, year in executions:
        if key not in series_hashes:
            series_hashes[key] = bind_series(root, key, plan.identity)
        series_hash = series_hashes[key]
        shard = ReplayShard(
            composite_hash=plan.identity.composite_hash,
            instrument=key.instrument,
            timeframe=key.timeframe,
            year=year,
        )
        unit = _load_unit(
            checkpoint_root,
            shard,
            plan.identity,
            selection,
            series_hash,
            observation_root=observation_root,
        )
        reused = unit is not None
        if reused:
            resumed += 1
        else:
            result, aggregate, sealed = replay_shard_unit(
                root,
                key,
                identity=plan.identity,
                selection=selection,
                year=year,
                series_hash=series_hash,
                lower_series_for=lower_series_for,
                observation_root=observation_root,
            )
            write_json_atomic(
                shard_checkpoint_path(
                    selection_root(checkpoint_root, selection), shard
                ),
                result.as_checkpoint(),
            )
            unit = ShardUnit(
                shard=shard,
                selection=selection,
                source=result.content_identity(),
                source_checkpoint_digest=result.checkpoint_digest(),
                aggregate=aggregate,
                observation_digest=None if sealed is None else sealed.digest(),
                observation_count=None if sealed is None else sealed.observation_count,
            )
            write_json_atomic(
                aggregate_unit_path(checkpoint_root, shard, selection), unit.payload()
            )
        units.append(unit)
        total.merge(unit.aggregate)
        if progress is not None:
            progress(shard, selection, reused)

    reconciliation = require_reconciled(total)
    identity_payload = _run_identity(plan, units)
    run_identity = _sha256_json(identity_payload)
    core = _report_core(plan, units, total, reconciliation, identity_payload, run_identity)
    status = REHEARSAL_STATUS if rehearsal else COMPLETE_STATUS
    if status == COMPLETE_STATUS:
        # Assert the invariant rather than trusting the loop above.
        _require_complete(core)
    report_hash = _sha256_json(core)
    write_json_atomic(
        report_path,
        {"status": status, "core": core, "report_hash": report_hash},
    )
    return FullReplayRun(
        status=status,
        run_identity=run_identity,
        report_hash=report_hash,
        report_path=report_path,
        units=tuple(units),
        aggregate=total,
        reconciliation=reconciliation,
        resumed_shards=resumed,
        core=core,
    )


def _report_core(
    plan: FullReplayPreflight,
    units: Sequence[ShardUnit],
    total: ShardAggregate,
    reconciliation: Mapping[str, bool],
    identity_payload: Mapping[str, object],
    run_identity: str,
) -> dict[str, object]:
    """Compact and deterministic: identities, counts, metrics, breakdowns.

    Per-decision records are deliberately absent from the *report*: the
    authoritative observation stream lives in its own sealed shards, and
    each execution unit is referenced here by identity and hash. The
    aggregate was folded from those same rows, so re-aggregating them
    reproduces these totals exactly.
    """
    return {
        "evidence_class": EvidenceClass.HISTORICAL_SIMULATED.value,
        "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
        "replay_contract_version": REPLAY_CONTRACT_VERSION,
        "multi_market_evaluation_version": MULTI_MARKET_EVALUATION_VERSION,
        "opportunity_identity_version": OPPORTUNITY_IDENTITY_VERSION,
        "outcome_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
        "dataset_component_version": CROSS_ASSET_COMPONENT_VERSION,
        "dataset_version": plan.identity.dataset_version,
        "composite_hash": plan.identity.composite_hash,
        "session_policy_version": plan.identity.session_policy_version,
        "entry_policy": ENTRY_POLICY,
        "target_policy": CROSS_ASSET_TARGET_POLICY,
        "target_levels": [PRIMARY_TARGET_LEVEL],
        "evaluation_window_start": FROZEN_WINDOW_START.isoformat(),
        "evaluation_window_end": FROZEN_WINDOW_END.isoformat(),
        "run_identity": run_identity,
        "run_identity_inputs": dict(identity_payload),
        "years": list(plan.years),
        "selection_universe": {
            cell: [item.identity() for item in values]
            for cell, values in sorted(plan.selections().items())
        },
        "execution_units_declared": len(plan.executions),
        "execution_units_completed": len(units),
        "recorded_gap_diagnostics": {
            cell: dict(sorted(years.items()))
            for cell, years in sorted(plan.gap_diagnostics.items())
        },
        "source_units": [
            {
                "unit_id": unit.unit_id,
                "selection": unit.selection.identity(),
                "series_hash": unit.source["series_hash"],
                "decision_count": unit.source["decision_count"],
                "decisions_hash": unit.source["decisions_hash"],
                "checkpoint_digest": unit.source_checkpoint_digest,
                "unit_digest": unit.digest(),
                "observation_digest": unit.observation_digest,
                "observation_count": unit.observation_count,
            }
            for unit in sorted(units, key=lambda item: item.unit_id)
        ],
        "observation_count": sum(
            unit.observation_count or 0 for unit in units
        ),
        "slot_counts": dict(total.slots),
        "counts": dict(total.totals),
        "metrics": report_metrics_payload(total.totals),
        "outcome_eligible_by_target_policy": dict(
            sorted(total.eligible_by_policy.items())
        ),
        "targets": target_payload(total),
        "target_breakdowns": target_breakdown_payload(total),
        "breakdowns": breakdown_payload(total),
        "reconciliation": {
            "equations": dict(sorted(reconciliation.items())),
            "all_hold": all(reconciliation.values()),
        },
        "news_historical_support_disposition": _NEWS_DISPOSITION,
        "limitations": list(_LIMITATIONS),
    }


def _require_complete(core: Mapping[str, object]) -> None:
    """Every structural condition a ``COMPLETE`` report must satisfy.

    Checked when sealing *and* when verifying, from the report's own
    content, so the two can never disagree about what complete means.
    """
    declared = core.get("execution_units_declared")
    completed = core.get("execution_units_completed")
    if declared != completed:
        raise FullReplayError(
            f"a complete report requires every declared execution unit: "
            f"{completed} of {declared}"
        )
    units = core.get("source_units")
    if not isinstance(units, list) or len(units) != declared:
        raise FullReplayError("source unit list does not match the declared count")
    identifiers = [unit.get("unit_id") for unit in units if isinstance(unit, dict)]
    if len(identifiers) != len(units):
        raise FullReplayError("a source unit entry is malformed")
    if len(set(identifiers)) != len(identifiers):
        raise FullReplayError("a source execution unit appears more than once")
    for unit in units:
        assert isinstance(unit, dict)
        if unit.get("observation_digest") is None or unit.get("observation_count") is None:
            raise FullReplayError(
                f"{unit.get('unit_id')} has no sealed observation shard, so the "
                "report has no authoritative source rows"
            )
    if not core.get("reconciliation", {}).get("all_hold"):  # type: ignore[union-attr]
        raise FullReplayError("a complete report must reconcile")


def verify_full_replay_report(
    path: Path,
    *,
    observation_root: Path | None = None,
    checkpoint_root: Path | None = None,
) -> Mapping[str, object]:
    """Return the core of a complete, self-consistent report, or fail closed.

    The self-hash alone is not enough: a report that hashes correctly can
    still describe a partial run, double-count a unit, or point at
    observation rows that no longer exist. Structural completeness is
    therefore checked from the content, and with the operational roots the
    referenced evidence is re-verified too -- observation shard hash and
    count, aggregate-unit digest and A10B4 checkpoint digest, each against
    the identity the report recorded. Paths stay operational and never enter
    canonical identity.
    """
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise FullReplayError("full replay report is missing or unreadable") from exc
    if not isinstance(stored, dict) or set(stored) != {
        "status",
        "core",
        "report_hash",
    }:
        raise FullReplayError("full replay report has an unexpected shape")
    if stored["status"] != COMPLETE_STATUS:
        raise FullReplayError(
            f"full replay report is {stored['status']}, not {COMPLETE_STATUS}"
        )
    core = stored["core"]
    if not isinstance(core, dict) or _sha256_json(core) != stored["report_hash"]:
        raise FullReplayError("full replay report hash does not match its content")
    _require_complete(core)
    if observation_root is not None or checkpoint_root is not None:
        _verify_recorded_evidence(core, observation_root, checkpoint_root)
    return core


def _verify_recorded_evidence(
    core: Mapping[str, object],
    observation_root: Path | None,
    checkpoint_root: Path | None,
) -> None:
    """Re-verify the rows and seals the report points at, on disk."""
    units = core["source_units"]
    assert isinstance(units, list)
    for entry in units:
        shard, selection = _unit_locator(entry)
        if observation_root is not None:
            sealed = read_sealed_shard(
                observation_shard_directory(observation_root, selection, _cell_of(shard)),
                shard.year,
            )
            if sealed is None:
                raise FullReplayError(
                    f"{entry['unit_id']}: its sealed observation shard is missing "
                    "or no longer verifies"
                )
            if sealed.digest() != entry["observation_digest"]:
                raise FullReplayError(
                    f"{entry['unit_id']}: observation shard digest does not match "
                    "the report"
                )
            if sealed.observation_count != entry["observation_count"]:
                raise FullReplayError(
                    f"{entry['unit_id']}: observation count does not match the report"
                )
        if checkpoint_root is not None:
            digest = completed_shard_digest(
                selection_root(checkpoint_root, selection), shard
            )
            if digest != entry["checkpoint_digest"]:
                raise FullReplayError(
                    f"{entry['unit_id']}: the A10B4 source checkpoint is missing or "
                    "does not match the report"
                )
            unit = _stored_unit_digest(checkpoint_root, shard, selection)
            if unit != entry["unit_digest"]:
                raise FullReplayError(
                    f"{entry['unit_id']}: the aggregate unit digest does not match "
                    "the report"
                )


def _unit_locator(entry: Mapping[str, object]) -> tuple[ReplayShard, ReplaySelection]:
    """Rebuild a shard key and selection from what the report recorded."""
    composite, instrument, timeframe, year = str(entry["unit_id"]).split("#")[0].split("/")
    selection = entry["selection"]
    assert isinstance(selection, Mapping)
    return (
        ReplayShard(
            composite_hash=composite,
            instrument=instrument,
            timeframe=timeframe,
            year=int(year),
        ),
        ReplaySelection(
            style=TradingStyle(selection["style"]),
            requested_strategy=StrategyFamily(selection["requested_strategy"]),
        ),
    )


def _stored_unit_digest(
    checkpoint_root: Path, shard: ReplayShard, selection: ReplaySelection
) -> str | None:
    try:
        stored = json.loads(
            aggregate_unit_path(checkpoint_root, shard, selection).read_text(
                encoding="utf-8"
            )
        )
    except (OSError, ValueError):
        return None
    if not isinstance(stored, dict) or stored.get("status") != COMPLETE_STATUS:
        return None
    digest = stored.get("unit_digest")
    return digest if isinstance(digest, str) else None
