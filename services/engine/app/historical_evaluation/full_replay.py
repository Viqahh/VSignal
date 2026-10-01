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
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from .aggregation import (
    AGGREGATION_CONTRACT_VERSION,
    CROSS_ASSET_TARGET_POLICY,
    PRIMARY_TARGET_LEVEL,
    AggregationError,
    DecisionClass,
    Observation,
    ShardAggregate,
    breakdown_payload,
    classify,
    is_outcome_eligible,
    outcome_bar,
    report_metrics_payload,
    require_reconciled,
    stage_c,
)
from .cross_asset_dataset import (
    CROSS_ASSET_COMPONENT_VERSION,
    CROSS_ASSET_SERIES_KEYS,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    is_expected_session_key,
    iter_cross_asset_series,
    write_json_atomic,
)
from .domain import (
    HISTORICAL_EVALUATION_VERSION,
    HISTORICAL_OUTCOME_POLICY_VERSION,
    EvidenceClass,
)
from .multimarket import HistoricalEligibility, historical_contract_for
from .outcomes import OutcomeCandle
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
    default_selection,
    fold_shard_result,
    iter_shard_decisions,
    replay_decision_instant,
    replay_observation,
    reproducibility_inputs,
    sealed_dataset_identity,
    shard_checkpoint_path,
    stage_a,
)

__all__ = [
    "REPLAY_YEARS",
    "FullReplayPreflight",
    "FullReplayRun",
    "ShardUnit",
    "aggregate_unit_path",
    "preflight_full_replay",
    "unresolvable_entry_references",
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

_LIMITATIONS: tuple[str, ...] = (
    "Scope is the sealed cross-asset historical-dataset-v0.2 subset. The "
    "accepted crypto v0.1 dataset has no accepted A10B4 replay seam, so it "
    "is not replayed here and the two populations are never merged.",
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
    "No per-observation stream is emitted. The finest retained aggregation "
    "window is the UTC calendar year of a sealed shard.",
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


@dataclass(frozen=True)
class FullReplayPreflight:
    """The verified dataset identity and the exact eligible shard set."""

    identity: ReplayDatasetIdentity
    shards: tuple[tuple[CrossAssetSeriesKey, int], ...]
    selections: Mapping[CrossAssetSeriesKey, ReplaySelection]

    def cells(self) -> tuple[CrossAssetSeriesKey, ...]:
        return tuple(dict.fromkeys(key for key, _ in self.shards))

    def summary(self) -> dict[str, object]:
        return {
            "dataset_version": self.identity.dataset_version,
            "composite_hash": self.identity.composite_hash,
            "session_policy_version": self.identity.session_policy_version,
            "cells": len(self.cells()),
            "years": list(REPLAY_YEARS),
            "shards": len(self.shards),
        }


def preflight_full_replay(
    root: Path,
    *,
    years: Sequence[int] = REPLAY_YEARS,
    selection_for: Callable[[CrossAssetSeriesKey], ReplaySelection] = default_selection,
) -> FullReplayPreflight:
    """Verify the sealed dataset and the eligible universe, or fail closed.

    Provider-free. ``sealed_dataset_identity`` verifies the whole composite
    manifest for this root -- including the accepted crypto v0.1 hash
    reference -- and carries its per-series hashes; those must cover exactly
    the sealed subset, and the frozen universe must independently agree that
    each cell is ELIGIBLE under this composite hash. Three sources have to
    say the same thing before a single candle is replayed.

    The manifest is verified **once**: re-deriving the cell set through a
    second verification would rehash every one of the sealed series again
    for an answer this identity already carries.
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

    unresolvable = unresolvable_entry_references(root, years=years)
    if unresolvable:
        listed = ", ".join(
            f"{cell}:{sorted(affected)}" for cell, affected in sorted(unresolvable.items())
        )
        # The identity gate has already passed at this point, so it is named
        # here: a reviewer reading only this message must be able to tell
        # that the dataset verified and the *replay* gate is what refused.
        raise FullReplayError(
            f"identity verified ({identity.dataset_version} "
            f"{identity.composite_hash}, {len(identity.series_hashes)} cells), "
            "but the sealed series contain bars the frozen session policy "
            "expects and does not hold, so the accepted A10B4 NEXT_BAR_OPEN "
            "rule cannot resolve every entry reference and the production "
            f"replay must not start: {listed}"
        )

    ordered_years = tuple(sorted(set(years)))
    if not ordered_years or not set(ordered_years) <= set(REPLAY_YEARS):
        raise FullReplayError("years must be a non-empty subset of the frozen window")

    selections = {key: selection_for(key) for key in CROSS_ASSET_SERIES_KEYS}
    for key, selection in selections.items():
        selection.validate_for(key)
    shards = tuple(
        (key, year) for key in CROSS_ASSET_SERIES_KEYS for year in ordered_years
    )
    return FullReplayPreflight(
        identity=identity, shards=shards, selections=selections
    )


def unresolvable_entry_references(
    root: Path,
    *,
    years: Sequence[int] = REPLAY_YEARS,
    cells: Sequence[CrossAssetSeriesKey] = CROSS_ASSET_SERIES_KEYS,
) -> dict[str, dict[int, int]]:
    """Cells whose entry references A10B4 cannot resolve, per year.

    A10B4 walks the canonical grid forward from ``C_k`` and fails closed on a
    key the frozen session policy *expects* but the sealed series does not
    hold -- it is missing data, never a closure, and nothing is synthesized.
    That makes it a pre-run property of the bytes, so it is measured here at
    decode speed rather than discovered hours into a replay. The predicate is
    ``is_expected_session_key``: the same one the dataset used to record its
    gaps and A10B4 uses to skip closures, so the three cannot disagree.

    Returns ``{"INSTRUMENT/TIMEFRAME": {year: unresolvable_decisions}}`` --
    empty when every planned shard is replayable. Provider-free.
    """
    wanted = set(years)
    blocked: dict[str, dict[int, int]] = {}
    for key in cells:
        previous: date | datetime | None = None
        affected: dict[int, int] = {}
        for bar in iter_cross_asset_series(root, key):
            if previous is not None and previous.year in wanted:
                candidate = _next_grid_key(key, previous)
                while candidate < bar.key:
                    if is_expected_session_key(key, candidate):
                        affected[previous.year] = affected.get(previous.year, 0) + 1
                        break
                    candidate = _next_grid_key(key, candidate)
            previous = bar.key
        if affected:
            blocked[f"{key.instrument}/{key.timeframe}"] = affected
    return blocked


def _next_grid_key(
    key: CrossAssetSeriesKey, current: date | datetime
) -> date | datetime:
    """The next canonical key, on the same grid A10B4 walks."""
    return current + (timedelta(days=1) if key.timeframe == "D1" else key.interval)


# --------------------------------------------------------------------------- #
# One shard: stream once, decide, resolve, aggregate
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _Pending:
    """One outcome-eligible decision awaiting enough future bars."""

    decision: ReplayDecision
    entry_index: int
    expires_at: datetime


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
) -> tuple[ReplayShardResult, ShardAggregate]:
    """Replay one sealed cell-year and aggregate it in one streaming pass.

    Stage A and Stage B come from ``iter_shard_decisions`` untouched; the
    sealed shard digest comes from ``fold_shard_result`` untouched. The only
    thing added is Stage C, which reads a bounded trail of bars **after** the
    entry reference and nothing else.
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

    aggregate = ShardAggregate()
    trail: list[CrossAssetDatasetBar] = []
    pending: deque[_Pending] = deque()
    state = {"streamed": 0, "trail_start": 0, "decisions": 0}

    def tap() -> Iterator[CrossAssetDatasetBar]:
        for bar in iter_cross_asset_series(root, key):
            trail.append(bar)
            state["streamed"] += 1
            if len(trail) > 2 * capacity:
                del trail[: len(trail) - capacity]
                state["trail_start"] = state["streamed"] - len(trail)
            if bar.key.year == year:
                aggregate.slots["total_evaluation_slots"] += 1
                # A bar earlier than the Nth in its series can never be a
                # decision bar, which is A10B4's own window rule rather than
                # a second copy of its loop.
                if state["streamed"] < REPLAY_WINDOW_BARS:
                    aggregate.slots["warmup_excluded"] += 1
            yield bar
            # Draining here rather than in the decision loop is load-bearing.
            # A10B4 streams the whole series but yields decisions only for the
            # shard's year, so past the year end there are no yields left to
            # hang work on -- and a pending entry reference would scroll out of
            # the bounded trail before its horizon was covered.
            drain(final=False)
            if bar.key.year > year and not pending:
                # Nothing after this can produce a decision (the year is past)
                # or an outcome (nothing is pending), so the remaining years of
                # the series are not read at all.
                return

    def resolve(item: _Pending) -> None:
        offset = item.entry_index - state["trail_start"]
        if offset < 0:
            raise FullReplayError(
                f"{key.instrument}/{key.timeframe}: the entry reference left the "
                "bounded trail before its horizon could be resolved"
            )
        end = offset
        while end < len(trail):
            bar = trail[end]
            end += 1
            if replay_decision_instant(key, bar.key) > item.expires_at:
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
        aggregate.add(
            classify(
                key,
                item.decision,
                selection=selection,
                year=year,
                target_state=outcome.state,
            )
        )

    def drain(*, final: bool) -> None:
        while pending:
            if not final and replay_decision_instant(key, trail[-1].key) <= pending[0].expires_at:
                return
            resolve(pending.popleft())

    def classified() -> Iterator[ReplayDecision]:
        for decision in iter_shard_decisions(
            key, tap(), selection=selection, year=year
        ):
            state["decisions"] += 1
            # The generator has just produced the lookahead bar, so the
            # entry reference is the newest bar and C_k the one before it.
            entry_index = state["streamed"] - 1
            decision_bar = trail[entry_index - 1 - state["trail_start"]]
            expires_at = replay_decision_instant(key, decision_bar.key) + horizon
            if is_outcome_eligible(decision):
                pending.append(_Pending(decision, entry_index, expires_at))
            else:
                # Ineligible: classified now and never given a target state.
                aggregate.add(
                    classify(
                        key,
                        decision,
                        selection=selection,
                        year=year,
                        target_state=None,
                    )
                )
            yield decision
        drain(final=True)
        _classify_unreferenced_candidate(
            key, selection, year, trail, aggregate, state
        )

    result = fold_shard_result(
        shard,
        identity,
        selection,
        resolved_hash,
        classified(),
        label=f"{key.instrument}/{key.timeframe}",
    )
    aggregate.slots["total_candidate_opportunities"] = _candidate_count(aggregate)
    require_reconciled(aggregate)
    return result, aggregate


def _candidate_count(aggregate: ShardAggregate) -> int:
    """Equation (1) rearranged: slots minus the pre-opportunity tier."""
    return (
        aggregate.slots["total_evaluation_slots"]
        - aggregate.slots["warmup_excluded"]
        - aggregate.slots["warmup_excluded_gap"]
    )


def _classify_unreferenced_candidate(
    key: CrossAssetSeriesKey,
    selection: ReplaySelection,
    year: int,
    trail: list[CrossAssetDatasetBar],
    aggregate: ShardAggregate,
    state: Mapping[str, int],
) -> None:
    """Classify the one candidate A10B4 cannot decide: the series' last bar.

    A10B4 skips a full-window in-year bar only when no bar follows it, which
    happens exactly once and only in the shard holding the end of the
    series. Stage A *can* run there -- the window is complete -- but Stage B
    has no ``NEXT_BAR_OPEN``, which is the accepted
    ``REFERENCE_ENTRY_UNAVAILABLE`` bucket (§10.3.1 step 1). Dropping it
    would understate the Signal Coverage denominator, so it is decided
    through A10B4's own public Stage-A seam rather than guessed.
    """
    unreferenced = _candidate_count(aggregate) - state["decisions"]
    if unreferenced == 0:
        return
    if unreferenced != 1 or not trail or trail[-1].key.year != year:
        raise FullReplayError(
            f"{key.instrument}/{key.timeframe} {year}: {unreferenced} candidate "
            "opportunities are unaccounted for; the decision tier would not reconcile"
        )
    window = tuple(
        replay_observation(key, bar) for bar in trail[-REPLAY_WINDOW_BARS:]
    )
    if len(window) != REPLAY_WINDOW_BARS:
        raise FullReplayError("the terminal candidate has no complete Stage-A window")
    decided = stage_a(
        key, selection, window, replay_decision_instant(key, trail[-1].key)
    )
    aggregate.add(
        _terminal_observation(key, selection, year, decided.direction.value)
    )


def _terminal_observation(
    key: CrossAssetSeriesKey, selection: ReplaySelection, year: int, direction: str
) -> Observation:
    no_trade = direction == "NO_TRADE"
    return Observation(
        asset_class=key.asset_class.value,
        instrument=key.instrument,
        timeframe=key.timeframe,
        trading_style=selection.style.value,
        requested_strategy=selection.requested_strategy.value,
        # Stage A ran and selected a family; only the Stage-B reference is
        # missing, so the selection is reported rather than blanked.
        selected_strategy=selection.requested_strategy.value,
        year=year,
        decision_class=(
            DecisionClass.STRATEGY_NO_TRADE
            if no_trade
            else DecisionClass.REFERENCE_ENTRY_UNAVAILABLE
        ),
        direction=direction,
        target_state=None,
    )


# --------------------------------------------------------------------------- #
# Aggregate units: atomic seal and exact resume
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class ShardUnit:
    """A sealed per-shard aggregate, bound to the A10B4 shard it came from."""

    shard: ReplayShard
    source: Mapping[str, object]
    source_checkpoint_digest: str
    aggregate: ShardAggregate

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
            "source": dict(self.source),
            "source_checkpoint_digest": self.source_checkpoint_digest,
            "aggregate": self.aggregate.payload(),
        }

    def digest(self) -> str:
        return _sha256_json(self.content())


def aggregate_unit_path(checkpoint_root: Path, shard: ReplayShard) -> Path:
    """One file per shard, beside A10B4's own checkpoint for that shard."""
    return (
        checkpoint_root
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
) -> ShardUnit | None:
    """Reuse a unit only when it is provably this shard's, else ``None``.

    Three gates, each biting on something different: the unit's own digest
    (a truncated or edited unit), the sealed A10B4 checkpoint digest (a unit
    built from different decisions, or a tampered source shard), and every
    current reproducibility input (a different selection or dataset reusing
    the same shard key).
    """
    path = aggregate_unit_path(checkpoint_root, shard)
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
        "source",
        "source_checkpoint_digest",
        "aggregate",
    }:
        return None
    if _sha256_json(content) != stored.get("unit_digest"):
        return None
    if content["aggregation_contract_version"] != AGGREGATION_CONTRACT_VERSION:
        return None

    sealed = completed_shard_digest(checkpoint_root, shard)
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
    try:
        aggregate = ShardAggregate.from_payload(content["aggregate"])
    except (AggregationError, KeyError, TypeError):
        return None
    return ShardUnit(
        shard=shard,
        source=dict(source),
        source_checkpoint_digest=str(content["source_checkpoint_digest"]),
        aggregate=aggregate,
    )


# --------------------------------------------------------------------------- #
# The run
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class FullReplayRun:
    run_identity: str
    report_hash: str
    report_path: Path
    units: tuple[ShardUnit, ...]
    aggregate: ShardAggregate
    reconciliation: Mapping[str, bool]
    resumed_shards: int
    core: Mapping[str, object]


def _run_identity(
    identity: ReplayDatasetIdentity, units: Sequence[ShardUnit]
) -> dict[str, object]:
    """Everything a rerun would have to match, and no absolute path.

    The per-shard checkpoint and unit digests are in here, so a changed
    source shard, version, or selection produces a different run identity
    without this function having to know which input moved.
    """
    return {
        "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
        "replay_contract_version": REPLAY_CONTRACT_VERSION,
        "historical_evaluation_version": HISTORICAL_EVALUATION_VERSION,
        "outcome_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
        "dataset_component_version": CROSS_ASSET_COMPONENT_VERSION,
        "dataset_version": identity.dataset_version,
        "composite_hash": identity.composite_hash,
        "session_policy_version": identity.session_policy_version,
        "entry_policy": ENTRY_POLICY,
        "target_policy": CROSS_ASSET_TARGET_POLICY,
        "evaluation_window_start": FROZEN_WINDOW_START.isoformat(),
        "evaluation_window_end": FROZEN_WINDOW_END.isoformat(),
        "shards": [
            {
                "shard_id": unit.shard.canonical_id(),
                # The A10B4 content identity, plus a digest over the unit as a
                # whole -- which covers the aggregate numbers, so a different
                # aggregate over the same source is a different run. The
                # source checkpoint digest is deliberately absent: it is the
                # sha256 of `source`, which is already here.
                "source": dict(unit.source),
                "unit_digest": unit.digest(),
            }
            for unit in sorted(units, key=lambda item: item.shard.canonical_id())
        ],
    }


def run_full_replay(
    root: Path,
    *,
    checkpoint_root: Path,
    report_path: Path,
    preflight: FullReplayPreflight | None = None,
    shard_limit: int | None = None,
    lower_series_for: LowerSeriesFor | None = None,
    progress: Callable[[ReplayShard, bool], None] | None = None,
) -> FullReplayRun:
    """Replay and aggregate the eligible universe, then seal one report.

    ``shard_limit`` bounds a rehearsal to the first N shards of the
    deterministic plan; the report records the exact shard set either way,
    so a partial plan can never be mistaken for the full universe.
    """
    plan = preflight or preflight_full_replay(root)
    shards = plan.shards if shard_limit is None else plan.shards[:shard_limit]
    if not shards:
        raise FullReplayError("the replay plan is empty")

    units: list[ShardUnit] = []
    total = ShardAggregate()
    resumed = 0
    series_hashes: dict[CrossAssetSeriesKey, str] = {}

    for key, year in shards:
        selection = plan.selections[key]
        if key not in series_hashes:
            series_hashes[key] = bind_series(root, key, plan.identity)
        series_hash = series_hashes[key]
        shard = ReplayShard(
            composite_hash=plan.identity.composite_hash,
            instrument=key.instrument,
            timeframe=key.timeframe,
            year=year,
        )
        unit = _load_unit(checkpoint_root, shard, plan.identity, selection, series_hash)
        reused = unit is not None
        if reused:
            resumed += 1
        else:
            result, aggregate = replay_shard_unit(
                root,
                key,
                identity=plan.identity,
                selection=selection,
                year=year,
                series_hash=series_hash,
                lower_series_for=lower_series_for,
            )
            write_json_atomic(
                shard_checkpoint_path(checkpoint_root, shard), result.as_checkpoint()
            )
            unit = ShardUnit(
                shard=shard,
                source=result.content_identity(),
                source_checkpoint_digest=result.checkpoint_digest(),
                aggregate=aggregate,
            )
            write_json_atomic(aggregate_unit_path(checkpoint_root, shard), unit.payload())
        units.append(unit)
        total.merge(unit.aggregate)
        if progress is not None:
            progress(shard, reused)

    reconciliation = require_reconciled(total)
    identity_payload = _run_identity(plan.identity, units)
    run_identity = _sha256_json(identity_payload)
    core = _report_core(plan, units, total, reconciliation, identity_payload, run_identity)
    report_hash = _sha256_json(core)
    write_json_atomic(
        report_path,
        {"status": "COMPLETE", "core": core, "report_hash": report_hash},
    )
    return FullReplayRun(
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

    Per-decision records are deliberately absent. Each source shard is
    referenced by identity and hash, and its evidence stays in its own
    sealed unit beside the A10B4 checkpoint.
    """
    return {
        "evidence_class": EvidenceClass.HISTORICAL_SIMULATED.value,
        "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
        "replay_contract_version": REPLAY_CONTRACT_VERSION,
        "historical_evaluation_version": HISTORICAL_EVALUATION_VERSION,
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
        "selection": {
            f"{key.instrument}/{key.timeframe}": selection.identity()
            for key, selection in sorted(
                plan.selections.items(), key=lambda item: str(item[0])
            )
        },
        "source_shards": [
            {
                "shard_id": unit.shard.canonical_id(),
                "series_hash": unit.source["series_hash"],
                "decision_count": unit.source["decision_count"],
                "decisions_hash": unit.source["decisions_hash"],
                "checkpoint_digest": unit.source_checkpoint_digest,
                "unit_digest": unit.digest(),
            }
            for unit in sorted(units, key=lambda item: item.shard.canonical_id())
        ],
        "slot_counts": dict(total.slots),
        "counts": dict(total.totals),
        "metrics": report_metrics_payload(total.totals),
        "breakdowns": breakdown_payload(total),
        "reconciliation": {
            "equations": dict(sorted(reconciliation.items())),
            "all_hold": all(reconciliation.values()),
        },
        "news_historical_support_disposition": _NEWS_DISPOSITION,
        "limitations": list(_LIMITATIONS),
    }


def verify_full_replay_report(path: Path) -> Mapping[str, object]:
    """Return the core of a complete, self-consistent report, or fail closed.

    An absent, truncated, non-``COMPLETE`` or edited report is refused -- an
    interrupted run must never read as a finished one.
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
    if stored["status"] != "COMPLETE":
        raise FullReplayError("full replay report is not COMPLETE")
    core = stored["core"]
    if not isinstance(core, dict) or _sha256_json(core) != stored["report_hash"]:
        raise FullReplayError("full replay report hash does not match its content")
    if not core.get("reconciliation", {}).get("all_hold"):
        raise FullReplayError("full replay report did not reconcile")
    return core
