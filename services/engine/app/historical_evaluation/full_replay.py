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
import multiprocessing
from collections import deque
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import MappingProxyType

from app.cross_asset.runtime import (
    ANALYSIS_VERSION,
    FEATURE_VERSION,
    RISK_VERSION,
    IncompatibleAnalysisInput,
)
from app.multi_strategy.domain import AUTO_ROUTER_VERSION, STRATEGY_VERSIONS, StrategyFamily
from app.multi_strategy.risk import RISK_VERSION_V3
from app.trading_modes.domain import TradingStyle
from app.trading_modes.features import FEATURE_VERSION_V2
from app.trading_modes.risk import STYLE_HORIZON_SECONDS

from .aggregation import (
    AGGREGATION_CONTRACT_VERSION,
    CROSS_ASSET_TARGET_POLICY,
    CRYPTO_TARGET_LEVELS,
    CRYPTO_TARGET_POLICY,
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
    CROSS_ASSET_REPLAY_KEYS,
    CROSS_ASSET_SERIES_KEYS,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    iter_cross_asset_series,
    write_json_atomic,
)
from .crypto_replay import (
    CRYPTO_ASSET_FAMILY,
    CRYPTO_CELLS,
    CRYPTO_SELECTIONS,
    CryptoExecutionUnit,
    crypto_observation_directory,
    crypto_observation_identity,
    crypto_selections,
    crypto_window_bars,
    replay_crypto_unit,
)
from .dataset import DatasetSeriesKey, DatasetSeriesSummary
from .domain import (
    HISTORICAL_DATASET_VERSION,
    HISTORICAL_OUTCOME_POLICY_VERSION,
    EvidenceClass,
)
from .lower_evidence import (
    LOWER_EVIDENCE_CURSOR_VERSION,
    LowerEvidenceAudit,
    LowerEvidenceCursor,
    LowerEvidenceProvider,
    production_lower_evidence,
    unit_lower_evidence,
)
from .multimarket import (
    ACCEPTED_CRYPTO_DATASET_HASH,
    REPLAY_INELIGIBLE_CROSS_ASSET_CELLS,
    HistoricalEligibility,
    historical_contract_for,
    historical_replay_disposition,
)
from .observations import (
    ObservationShardWriter,
    SealedObservationShard,
    observation_data_path,
    observation_header_path,
    read_sealed_shard,
)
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
    replay_continuity,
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
    "SourceUnit",
    "aggregate_unit_path",
    "selection_namespace",
    "selection_root",
    "CROSS_ASSET_FAMILY",
    "MAX_WORKERS",
    "CRYPTO_ROOT_BLOCKER",
    "NOT_REPLAYABLE_BLOCKER",
    "REPLAYABILITY_BLOCKER",
    "CellReplayability",
    "cross_asset_replay_capability",
    "CRYPTO_VERIFICATION_BLOCKER",
    "LOWER_EVIDENCE_ORIGIN_BLOCKER",
    "VerifiedCryptoDataset",
    "verified_crypto_dataset",
    "LOWER_EVIDENCE_AUDIT_BLOCKER",
    "LOWER_EVIDENCE_BLOCKER",
    "PlannedUnit",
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

#: The most worker processes ``run_full_replay`` will accept. Execution
#: acceleration is bounded on purpose: each worker streams its own series and
#: writes its own shards, so beyond a handful the run becomes disk-bound and
#: the memory footprint multiplies for nothing. Never ``os.cpu_count()`` --
#: an unattended multi-day job must not size itself to the machine.
MAX_WORKERS = 8

#: Extra bars kept beyond the horizon so a decision's coverage can be proven
#: (one bar past ``expires_at`` shows the horizon was fully observed).
_TRAIL_MARGIN = 4

#: A report is one of exactly these. A rehearsal is sealed honestly rather
#: than withheld, and the verifier refuses it as a production result.
COMPLETE_STATUS = "COMPLETE"
REHEARSAL_STATUS = "REHEARSAL"

#: Stage C's finer-timeframe evidence is part of the accepted outcome
#: policy, so a plan that has not been audited for it cannot be sealed as a
#: production result. The production cursor exists; this says only that
#: *this* plan was built without running the availability audit (a
#: cross-asset-only preflight, or a hand-constructed plan).
LOWER_EVIDENCE_BLOCKER = "PRODUCTION_LOWER_EVIDENCE_NOT_AUDITED"

#: The audit ran and found a lower series that the sealed universe claims to
#: provide but the cursor could not open. A cell with no finer data at all
#: is *not* this -- that is recorded availability, not a blocker.
LOWER_EVIDENCE_AUDIT_BLOCKER = "PRODUCTION_LOWER_EVIDENCE_SERIES_UNOPENABLE"

#: The crypto dataset was verified, but not against a recorded operational
#: root -- so a run could be pointed at a different root carrying the same
#: metadata. Mirrors A10B4's ``verified_root`` discipline for cross-assets.
CRYPTO_ROOT_BLOCKER = "PRODUCTION_CRYPTO_ROOT_NOT_VERIFIED"

#: Crypto verification exists, but for a different dataset than this plan
#: declares -- a hash, a summary set or a root that the verification does
#: not actually cover.
CRYPTO_VERIFICATION_BLOCKER = "PRODUCTION_CRYPTO_VERIFICATION_DOES_NOT_COVER_PLAN"

#: The lower-evidence provider was not minted by ``production_lower_evidence``,
#: so its readers, roots and audit are caller claims rather than evidence.
LOWER_EVIDENCE_ORIGIN_BLOCKER = "PRODUCTION_LOWER_EVIDENCE_PROVIDER_NOT_PRODUCTION"

#: A declared cross-asset cell-year whose replay-contiguous segments are all
#: shorter than the accepted warm-up window, so it can never produce a single
#: candidate. A structural impossibility, not a performance observation.
NOT_REPLAYABLE_BLOCKER = "DECLARED_CELL_YEAR_HAS_NO_POSSIBLE_REPLAY_DECISION"

#: Replayability was never measured for this plan, so it cannot be asserted.
REPLAYABILITY_BLOCKER = "PRODUCTION_REPLAYABILITY_NOT_MEASURED"

_LIMITATIONS: tuple[str, ...] = (
    "Both replay seams exist: the accepted A10B4 cross-asset seam over "
    "historical-dataset-v0.2, and the A10B5 crypto seam over the accepted "
    "historical-dataset-v0.1. Their target populations are kept separate and "
    "are never merged into one rate.",
    "Cross-asset risk defines one genuine target (PRIMARY) and crypto "
    "risk-v0.3 defines TP1/TP2/TP3. No TP2/TP3 is fabricated for a "
    "cross-asset opportunity and no PRIMARY is aliased for a crypto one.",
    "NEWS is structurally excluded from accepted cross-asset OHLC "
    "strategies. For crypto, manual NEWS is a candidate opportunity marked "
    "HISTORICAL_NEWS_UNSUPPORTED and AUTO degrades through the accepted "
    "router; no historical news is fetched or reconstructed.",
    "Stage C's finer-timeframe evidence comes from the production "
    f"{LOWER_EVIDENCE_CURSOR_VERSION} cursor, which supplies genuine sealed "
    "lower candles only. Every semantic judgement -- finest-first, exact "
    "reconstruction, exact coverage, fallback, AMBIGUOUS, INSUFFICIENT_DATA "
    "-- stays with historical-outcome-policy-v0.2, which is unchanged. A "
    "real gap stays a gap: nothing is filled or interpolated.",
    "Finer evidence does not exist everywhere. Base M1 has no lower "
    "timeframe by policy, and SPX/D1, DJI/D1 and the deliberately excluded "
    "forex/XAU H4 have none sealed. Those cells resolve on base evidence "
    "alone, so an irreducibly ambiguous candle there is reported AMBIGUOUS "
    "-- which enters neither side of TP-vs-SL, reducing resolution, never "
    "direction.",
    # Deliberately timeless: a status assertion about whether the run has "
    # happened yet would be false inside the very report that proves it did.
    "A REHEARSAL report is never production evidence, and the verifier "
    "refuses one. Production evidence is a COMPLETE report over the full "
    "verified universe and the production evaluation window, with the "
    "production lower-evidence cursor and a sealed observation shard behind "
    "every one of its execution units.",
    "The deterministic per-observation stream is sealed per execution unit "
    "and is the source of truth; this report is derived from it, and any UTC "
    "sub-window can be re-aggregated by filtering it without re-running any "
    "signal logic. The report itself carries no per-decision record.",
    "This measures the frozen feature/strategy/risk policy. No parameter was "
    "tuned, and no win rate, PnL, Sharpe, expectancy or global VSignal "
    "accuracy figure is produced.",
)

_NEWS_DISPOSITION = (
    "HISTORICAL_NEWS_UNSUPPORTED -- no historical news is fetched or "
    "reconstructed. NEWS is not an accepted cross-asset OHLC strategy family, "
    "so no cross-asset candidate can request or select it; a crypto manual "
    "NEWS request is a candidate opportunity with analysis unavailable, and "
    "AUTO degrades through the accepted router to a concrete family."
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


CROSS_ASSET_FAMILY = "CROSS_ASSET"

#: Module-private, exactly like A10B4's sealed-origin sentinel. A caller
#: outside this module cannot name it, so it cannot forge the claim below.
_CRYPTO_VERIFIED = object()


@dataclass(frozen=True)
class VerifiedCryptoDataset:
    """Evidence that a crypto root was really verified, not a claim that it was.

    The same discipline as ``ReplayDatasetIdentity``: an accepted 64-hex
    string, a plausible summary set and a path are things anyone can type, so
    they are not evidence. This object exists only if
    ``verified_crypto_dataset()`` actually ran the accepted
    ``verify_persisted_dataset`` pass over real bytes, and it carries what
    that pass established.

    ``verified_root`` is **operational context, never dataset identity** -- it
    is excluded from every canonical hash, exactly like A10B4's
    ``verified_root``, and exists so one verification covers every crypto unit
    of a run instead of being repeated 2,016 times. No per-series crypto hash
    is invented: the accepted persistence contract publishes none, so the
    per-series summary is the authoritative series identity.
    """

    dataset_hash: str
    series_summaries: Mapping[str, DatasetSeriesSummary]
    verified_root: Path
    origin: object = None

    def __post_init__(self) -> None:
        if self.origin is not _CRYPTO_VERIFIED:
            raise FullReplayError(
                "a verified crypto dataset can only come from "
                "verified_crypto_dataset(); a hash, a summary set and a path "
                "are not evidence that anything was verified"
            )
        object.__setattr__(
            self, "series_summaries", MappingProxyType(dict(self.series_summaries))
        )

    def covers(
        self, dataset_hash: str | None, summaries: Mapping[str, DatasetSeriesSummary]
    ) -> bool:
        """Whether this verification is of exactly what a plan declares."""
        return self.dataset_hash == dataset_hash and dict(
            self.series_summaries
        ) == dict(summaries)


def verified_crypto_dataset(root: Path) -> VerifiedCryptoDataset:
    """Run the accepted crypto verification for ``root`` and bind the result.

    Provider-free, and the only route to a ``VerifiedCryptoDataset``. The
    accepted-hash and 28-cell assertions stay in ``preflight_full_universe``,
    which is the gate for the *production* universe; this is the gate for
    "these bytes were genuinely hashed".
    """
    manifest = verify_persisted_dataset(root)
    return VerifiedCryptoDataset(
        dataset_hash=manifest.dataset_hash,
        series_summaries={
            f"{summary.symbol}/{summary.timeframe}": summary
            for summary in manifest.series_summaries
        },
        verified_root=root.resolve(),
        origin=_CRYPTO_VERIFIED,
    )


@dataclass(frozen=True)
class PlannedUnit:
    """One canonical execution unit, in either family.

    The family-neutral identity the runner, the report and the verifier all
    speak. It carries the dataset identity of *its own* family, so a crypto
    unit never asserts the cross-asset composite hash and vice versa.
    """

    asset_family: str
    dataset_identity: str
    instrument: str
    timeframe: str
    year: int
    selection: ReplaySelection

    def canonical_id(self) -> str:
        return (
            f"{self.asset_family}/{self.dataset_identity}/{self.instrument}"
            f"/{self.timeframe}/{self.year}#{selection_namespace(self.selection)}"
        )

    def sort_key(self) -> tuple[str, str, str, str, str, int]:
        """The accepted canonical order, never tuple insertion order."""
        return (
            self.asset_family,
            self.instrument,
            self.timeframe,
            self.selection.style.value,
            self.selection.requested_strategy.value,
            self.year,
        )

    @property
    def is_crypto(self) -> bool:
        return self.asset_family == CRYPTO_ASSET_FAMILY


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
    #: The deterministic lower-evidence availability audit, when one was
    #: run. ``None`` means this plan was never audited, which is itself a
    #: blocker -- never a silent "no finer evidence needed".
    lower_evidence: LowerEvidenceAudit | None = None
    #: Per declared cross-asset cell-year, whether a replay decision is
    #: structurally possible at all. ``None`` means it was never measured,
    #: which is itself a blocker -- never a silent "assume it is fine".
    replayability: Mapping[str, Mapping[int, CellReplayability]] | None = None
    #: The sealed evidence that this plan's crypto dataset was really
    #: verified, including the operational root it was verified against.
    #: Mintable only by ``verified_crypto_dataset()``, so neither a direct
    #: construction nor a ``dataclasses.replace()`` can fabricate it.
    verified_crypto: VerifiedCryptoDataset | None = None

    @property
    def verified_crypto_root(self) -> Path | None:
        """Operational context only. Never serialized into any identity."""
        return None if self.verified_crypto is None else self.verified_crypto.verified_root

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

    def canonical_units(self) -> tuple[PlannedUnit, ...]:
        """Both families as one canonically ordered plan.

        Derived from the declared execution lists, so the counts a report
        quotes can never come from a constant while the list is short.
        """
        units = [
            PlannedUnit(
                asset_family=CROSS_ASSET_FAMILY,
                dataset_identity=self.identity.composite_hash,
                instrument=key.instrument,
                timeframe=key.timeframe,
                year=year,
                selection=selection,
            )
            for key, selection, year in self.executions
        ]
        units.extend(
            PlannedUnit(
                asset_family=CRYPTO_ASSET_FAMILY,
                dataset_identity=self.crypto_dataset_hash or "",
                instrument=key.symbol,
                timeframe=key.timeframe,
                year=year,
                selection=selection,
            )
            for key, selection, year in self.crypto_executions
        )
        return tuple(sorted(units, key=PlannedUnit.sort_key))

    def crypto_selections_by_cell(self) -> Mapping[str, tuple[ReplaySelection, ...]]:
        out: dict[str, set[ReplaySelection]] = {}
        for key, selection, _ in self.crypto_executions:
            out.setdefault(f"{key.symbol}/{key.timeframe}", set()).add(selection)
        return {
            cell: tuple(
                sorted(
                    values,
                    key=lambda item: (item.style.value, item.requested_strategy.value),
                )
            )
            for cell, values in out.items()
        }

    def structural_shortfalls(self) -> tuple[str, ...]:
        """Why this plan is not the accepted full universe, if it is not.

        Mechanical: the *declared* sets are compared against the accepted
        ones, cell by cell and selection by selection. A missing or
        duplicated unit is a shortfall, not a rounding difference.
        """
        problems: list[str] = []
        units = self.canonical_units()
        identifiers = [unit.canonical_id() for unit in units]
        if len(set(identifiers)) != len(identifiers):
            problems.append("DUPLICATE_EXECUTION_UNIT")

        cross = self.selections()
        expected_cross = {
            f"{key.instrument}/{key.timeframe}": accepted_selections(key)
            for key in CROSS_ASSET_REPLAY_KEYS
        }
        if set(cross) != set(expected_cross):
            problems.append("CROSS_ASSET_CELLS_INCOMPLETE")
        elif any(set(cross[cell]) != set(values) for cell, values in expected_cross.items()):
            problems.append("CROSS_ASSET_SELECTIONS_INCOMPLETE")

        if self.crypto_dataset_hash is None:
            problems.append("CRYPTO_DATASET_NOT_VERIFIED")
        else:
            crypto = self.crypto_selections_by_cell()
            expected_crypto = {
                f"{key.symbol}/{key.timeframe}" for key in CRYPTO_CELLS
            }
            if set(crypto) != expected_crypto:
                problems.append("CRYPTO_CELLS_INCOMPLETE")
            elif any(
                set(values) != set(CRYPTO_SELECTIONS) for values in crypto.values()
            ):
                problems.append("CRYPTO_SELECTIONS_INCOMPLETE")

        expected_units = (
            sum(len(accepted_selections(key)) for key in CROSS_ASSET_REPLAY_KEYS)
            + len(CRYPTO_CELLS) * len(CRYPTO_SELECTIONS)
        ) * len(self.years)
        if not problems and len(units) != expected_units:
            problems.append("EXECUTION_UNIT_COUNT_MISMATCH")
        return tuple(problems)

    @property
    def is_structurally_full(self) -> bool:
        """Every accepted cell and selection is declared, for these years."""
        return not self.structural_shortfalls()

    @property
    def is_production_window(self) -> bool:
        return tuple(self.years) == REPLAY_YEARS

    @property
    def is_full_universe(self) -> bool:
        return self.is_structurally_full and self.is_production_window

    @property
    def production_run_ready(self) -> bool:
        """Mechanically derived -- never a constant, in either direction.

        Every condition is something this plan actually established: the
        whole accepted universe, the production window, both dataset
        identities verified, and a lower-evidence audit that genuinely
        opened every sealed finer series. It does **not** require every
        base cell to have finer data; most legitimately do not.
        """
        return not self.blockers()

    def blockers(self) -> tuple[str, ...]:
        """Exactly what stops this plan being sealed as a production result."""
        out = list(self.structural_shortfalls())
        if not self.is_production_window:
            out.append("NOT_THE_PRODUCTION_EVALUATION_WINDOW")
        if self.lower_evidence is None:
            out.append(LOWER_EVIDENCE_BLOCKER)
        elif not self.lower_evidence.passes:
            out.append(LOWER_EVIDENCE_AUDIT_BLOCKER)
        if self.executions:
            if self.replayability is None:
                out.append(REPLAYABILITY_BLOCKER)
            elif self.not_replayable():
                out.append(NOT_REPLAYABLE_BLOCKER)
        if self.crypto_executions:
            verified = self.verified_crypto
            if verified is None:
                out.append(CRYPTO_ROOT_BLOCKER)
            elif not verified.covers(self.crypto_dataset_hash, self.crypto_summaries):
                # A real verification of a *different* dataset is not this
                # plan's evidence -- which is what stops `replace()` pointing
                # a verified plan at another hash or summary set.
                out.append(CRYPTO_VERIFICATION_BLOCKER)
        return tuple(out)

    def not_replayable(self) -> tuple[str, ...]:
        """Declared cross-asset cell-years that can never produce a decision.

        Only *declared* units are judged: a cell-year nobody asked for is
        not a blocker, and a measurement for a year outside the plan is not
        evidence about this plan.
        """
        measured = self.replayability or {}
        out: list[str] = []
        for key, _, year in self.executions:
            cell = f"{key.instrument}/{key.timeframe}"
            capability = measured.get(cell, {}).get(year)
            label = f"{cell}/{year}"
            if (capability is None or not capability.candidate_capable) and (
                label not in out
            ):
                out.append(label)
        return tuple(out)

    def replayability_payload(self) -> dict[str, object]:
        measured = self.replayability or {}
        return {
            cell: {str(year): value.payload() for year, value in sorted(years.items())}
            for cell, years in sorted(measured.items())
        }

    def summary(self) -> dict[str, object]:
        cross_selections = sum(len(values) for values in self.selections().values())
        crypto_by_cell = self.crypto_selections_by_cell()
        crypto_cells = len(crypto_by_cell)
        # Derived from the declared selection sets, never cells x constant:
        # a short plan must report the short number.
        crypto_selections_total = sum(
            len(values) for values in crypto_by_cell.values()
        )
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
            # Derived from the declared execution lists, never from the
            # accepted constants, so a short plan cannot quote a full count.
            "cross_asset_units": len(self.executions),
            "crypto_units": len(self.crypto_executions),
            "total_units": len(self.canonical_units()),
            "years": list(self.years),
            "cells_with_recorded_gaps": len(self.gap_diagnostics),
            "sealed_cross_asset_cells": len(CROSS_ASSET_SERIES_KEYS),
            "replay_eligible_cross_asset_cells": len(CROSS_ASSET_REPLAY_KEYS),
            # Named, not silently absent: a reviewer must be able to see why
            # 29 cells are planned over 31 sealed series.
            "sealed_but_replay_ineligible": {
                f"{instrument}/{timeframe}": reason
                for instrument, downgrades in sorted(
                    REPLAY_INELIGIBLE_CROSS_ASSET_CELLS.items()
                )
                for timeframe, reason in sorted(downgrades.items())
            },
            "cross_asset_cell_years_not_replayable": list(self.not_replayable()),
            "replayability_measured": self.replayability is not None,
            "recorded_gap_candidates": sum(
                sum(years.values()) for years in self.gap_diagnostics.values()
            ),
            "crypto_recorded_segments": sum(
                summary.segment_count for summary in self.crypto_summaries.values()
            ),
            "crypto_candles": sum(
                summary.candle_count for summary in self.crypto_summaries.values()
            ),
            "structurally_full_universe": self.is_structurally_full,
            "production_evaluation_window": self.is_production_window,
            "production_run_ready": self.production_run_ready,
            "blockers": list(self.blockers()),
            **(
                {"lower_evidence_audited": False}
                if self.lower_evidence is None
                else self.lower_evidence.summary()
            ),
        }

    def declared_units_digest(self) -> str:
        """A digest over the exact declared unit-ID set, canonically ordered.

        Binding the set rather than listing it: 2,886 identities would add
        hundreds of kilobytes to every report, and a digest over the sorted
        set compares just as exactly. A missing, extra or substituted unit
        changes it.
        """
        return _sha256_json(
            [unit.canonical_id() for unit in self.canonical_units()]
        )

    def plan_identity(self) -> str:
        """A canonical digest of the declared plan, order-independent.

        Enumerating the sources in a different sequence must give the same
        plan, so units are canonically sorted rather than left in discovery
        order.
        """
        return _sha256_json(
            {
                "years": list(self.years),
                "composite_hash": self.identity.composite_hash,
                "crypto_dataset_hash": self.crypto_dataset_hash,
                "declared_units_digest": self.declared_units_digest(),
                "declared_unit_count": len(self.canonical_units()),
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

    # Sealed evidence: every one of the 31 cells is judged on its **own**
    # contract. The dataset-hash binding belongs here, with the other two
    # sealed-evidence assertions, and is asserted per instrument -- a single
    # instrument whose contract drifted to another dataset must be caught
    # even though the other thirty agree.
    for key in CROSS_ASSET_SERIES_KEYS:
        sealed = historical_contract_for(key.instrument)
        if sealed.eligibility is not HistoricalEligibility.ELIGIBLE:
            raise FullReplayError(f"{key.instrument} is not historically eligible")
        if key.timeframe not in sealed.eligible_timeframes:
            raise FullReplayError(
                f"{key.instrument}/{key.timeframe} is not sealed evidence"
            )
        if sealed.historical_dataset_hash != identity.composite_hash:
            raise FullReplayError(
                f"{key.instrument} eligibility is bound to a different dataset hash"
            )

    # Replay eligibility: the declared base universe must be exactly the
    # eligibility registry's answer -- never an ad-hoc slice taken somewhere
    # in B5. Each key asks its own contract, for the same reason.
    for key in CROSS_ASSET_REPLAY_KEYS:
        eligible = historical_contract_for(key.instrument)
        if key.timeframe not in eligible.replay_timeframes:
            raise FullReplayError(
                f"{key.instrument}/{key.timeframe} is not a replay base cell"
            )
        if historical_replay_disposition(key.instrument, key.timeframe) is not None:
            raise FullReplayError(
                f"{key.instrument}/{key.timeframe} is sealed but not replay-eligible"
            )

    ordered_years = tuple(sorted(set(years)))
    if not ordered_years or not set(ordered_years) <= set(REPLAY_YEARS):
        raise FullReplayError("years must be a non-empty subset of the frozen window")

    # Deterministic order: instrument, timeframe, trading style, requested
    # strategy, year. CROSS_ASSET_SERIES_KEYS is already sorted by the first
    # two, and `accepted_selections` by the next two.
    # Planning enumerates the **replay-eligible** cells. Verification above
    # covered all 31 sealed series; a sealed series the causal replay
    # contract cannot warm up is still evidence, just not a base cell.
    executions = tuple(
        (key, selection, year)
        for key in CROSS_ASSET_REPLAY_KEYS
        for selection in selections_for(key)
        for year in ordered_years
    )
    # One streaming pass answers both diagnostic questions, so the recorded
    # replay-gap shape and the structural replayability verdict can never
    # describe different traversals.
    capability = (
        cross_asset_replay_capability(root, years=ordered_years)
        if gap_diagnostics
        else None
    )
    return FullReplayPreflight(
        identity=identity,
        executions=executions,
        years=ordered_years,
        gap_diagnostics=(
            {}
            if capability is None
            else {
                cell: {
                    year: value.replay_gaps
                    for year, value in sorted(years.items())
                    if value.replay_gaps
                }
                for cell, years in sorted(capability.items())
                if any(value.replay_gaps for value in years.values())
            }
        ),
        replayability=capability,
    )


def preflight_full_universe(
    cross_asset_root: Path,
    crypto_root: Path,
    *,
    years: Sequence[int] = REPLAY_YEARS,
    gap_diagnostics: bool = True,
    lower_evidence: bool = True,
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
    verified = verified_crypto_dataset(crypto_root)
    if verified.dataset_hash != ACCEPTED_CRYPTO_DATASET_HASH:
        raise FullReplayError(
            "the supplied crypto root does not verify to the accepted "
            "historical-dataset-v0.1 hash"
        )
    summaries = dict(verified.series_summaries)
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
    audit = (
        production_lower_evidence(
            cross_asset_root,
            crypto_root,
            cross_asset_family=CROSS_ASSET_FAMILY,
            crypto_family=CRYPTO_ASSET_FAMILY,
            # Base cells are the replay universe; the sealed *sources* stay
            # the full storage universe, so a cell that cannot be a replay
            # base is not thereby struck off as lower evidence.
            cross_asset_cells=[
                (key.instrument, key.timeframe) for key in CROSS_ASSET_REPLAY_KEYS
            ],
            cross_asset_sources=[
                (key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS
            ],
            crypto_cells=[(key.symbol, key.timeframe) for key in CRYPTO_CELLS],
        ).audit
        if lower_evidence
        else None
    )
    return replace(
        plan,
        crypto_dataset_hash=verified.dataset_hash,
        crypto_executions=crypto_executions,
        crypto_summaries=summaries,
        lower_evidence=audit,
        verified_crypto=verified,
    )


@dataclass(frozen=True)
class CellReplayability:
    """Can one declared cell-year produce a decision at all? Structural only.

    Measured with A10B4's **own** continuity authority and its own window
    rule, at decode speed, with no Stage A -- so it can never disagree with
    the run it describes, and a 47-minute production launch can never again
    reach unit 1 before discovering that a declared cell-year is impossible.
    """

    observed_bars: int
    segments: int
    longest_segment: int
    #: Absent keys replay continuity says were genuine missing evidence.
    replay_gaps: int
    #: Absent keys replay continuity says were market closures.
    skipped_closures: int
    #: Bars that are the Nth or later observation of their contiguous
    #: segment, i.e. bars A10B4 would actually decide on.
    possible_decisions: int

    @property
    def candidate_capable(self) -> bool:
        return self.possible_decisions > 0

    def payload(self) -> dict[str, object]:
        return {
            "observed_bars": self.observed_bars,
            "replay_segments": self.segments,
            "longest_replay_segment": self.longest_segment,
            "replay_gaps": self.replay_gaps,
            "skipped_closures": self.skipped_closures,
            "possible_decisions": self.possible_decisions,
            "candidate_capable": self.candidate_capable,
        }


def cross_asset_replay_capability(
    root: Path,
    *,
    years: Sequence[int] = REPLAY_YEARS,
    cells: Sequence[CrossAssetSeriesKey] = CROSS_ASSET_REPLAY_KEYS,
) -> dict[str, dict[int, CellReplayability]]:
    """Per declared cell-year: is a replay decision structurally possible?

    One streaming pass per cell, bar counts only. Warm-up is per contiguous
    replay segment (A10A §6.3), so a bar can be decided on only once its
    segment has accumulated ``REPLAY_WINDOW_BARS`` observations -- the same
    arithmetic the replay and A10B5's slot accounting use.

    Provider-free. Returns ``{"INSTRUMENT/TIMEFRAME": {year: ...}}``.
    """
    wanted = set(years)
    out: dict[str, dict[int, CellReplayability]] = {}
    for key in cells:
        previous: CrossAssetDatasetBar | None = None
        observed_in_segment = 0
        longest = 0
        segments = 1
        per_year: dict[int, dict[str, int]] = {
            year: {
                "observed_bars": 0,
                "replay_gaps": 0,
                "skipped_closures": 0,
                "possible_decisions": 0,
            }
            for year in sorted(wanted)
        }
        for bar in iter_cross_asset_series(root, key):
            if previous is not None:
                closures = replay_continuity(key, previous.key, bar)
                bucket = per_year.get(previous.key.year)
                if closures is None:
                    longest = max(longest, observed_in_segment)
                    observed_in_segment = 0
                    segments += 1
                    if bucket is not None:
                        bucket["replay_gaps"] += 1
                elif bucket is not None:
                    bucket["skipped_closures"] += closures
            observed_in_segment += 1
            previous = bar
            bucket = per_year.get(bar.key.year)
            if bucket is not None:
                bucket["observed_bars"] += 1
                if observed_in_segment >= REPLAY_WINDOW_BARS:
                    bucket["possible_decisions"] += 1
        longest = max(longest, observed_in_segment)
        out[f"{key.instrument}/{key.timeframe}"] = {
            year: CellReplayability(
                observed_bars=values["observed_bars"],
                segments=segments,
                longest_segment=longest,
                replay_gaps=values["replay_gaps"],
                skipped_closures=values["skipped_closures"],
                possible_decisions=values["possible_decisions"],
            )
            for year, values in per_year.items()
        }
    return out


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
    lower_evidence: Mapping[str, object] | None = None,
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
        # Lower evidence can change a Stage-C outcome, so it is part of the
        # shard's identity: a shard sealed with no production cursor can
        # never be mistaken for one sealed with it.
        "lower_evidence": dict(
            unit_lower_evidence(shard.timeframe, None)
            if lower_evidence is None
            else lower_evidence
        ),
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


def replay_shard_unit(
    root: Path,
    key: CrossAssetSeriesKey,
    *,
    identity: ReplayDatasetIdentity,
    selection: ReplaySelection,
    year: int,
    series_hash: str | None = None,
    lower_evidence: LowerEvidenceCursor | None = None,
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
    if lower_evidence is not None:
        lower_evidence.require_for(key.instrument, key.timeframe)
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

    unit = observation_identity(
        identity,
        shard,
        selection,
        resolved_hash,
        unit_lower_evidence(key.timeframe, lower_evidence),
    )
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
        # Stage C, and only Stage C, reads finer evidence. The whole of
        # `item.decision` -- features, strategy, direction, strength, entry,
        # stop and targets -- was fixed long before this line.
        outcome = stage_c(
            key,
            item.decision,
            series=series,
            expires_at=item.expires_at,
            lower_series=(
                None
                if lower_evidence is None or not series
                else lower_evidence(series[0].open_time, item.expires_at)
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
class SourceUnit:
    """One completed execution unit, in either family.

    The common fields are the ones the report, the run identity and the
    verifier all need; everything family-specific lives nested under
    ``source``, so a crypto unit never carries a faked cross-asset field
    (there is no crypto series hash to invent) and a cross-asset unit never
    carries a faked crypto one.
    """

    unit: PlannedUnit
    aggregate: ShardAggregate
    #: Family-specific provenance. Cross-asset: the A10B4 content identity
    #: plus its checkpoint digest. Crypto: the verified dataset hash, the
    #: authoritative series summary, and the crypto unit seal.
    source: Mapping[str, object]
    observation_digest: str | None = None
    observation_count: int | None = None

    @property
    def unit_id(self) -> str:
        return self.unit.canonical_id()

    @property
    def asset_family(self) -> str:
        return self.unit.asset_family

    def payload(self) -> dict[str, object]:
        content = self.content()
        return {
            "status": COMPLETE_STATUS,
            "content": content,
            "unit_digest": _sha256_json(content),
        }

    def content(self) -> dict[str, object]:
        return {
            "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
            "asset_family": self.asset_family,
            "unit_id": self.unit_id,
            "selection": self.unit.selection.identity(),
            "source": dict(self.source),
            "observation_digest": self.observation_digest,
            "observation_count": self.observation_count,
            "aggregate": self.aggregate.payload(),
        }

    def digest(self) -> str:
        return _sha256_json(self.content())

    def report_entry(self) -> dict[str, object]:
        return {
            "asset_family": self.asset_family,
            "unit_id": self.unit_id,
            "selection": self.unit.selection.identity(),
            "observation_digest": self.observation_digest,
            "observation_count": self.observation_count,
            "unit_digest": self.digest(),
            "source": dict(self.source),
        }


def selection_namespace(selection: ReplaySelection) -> str:
    """A deterministic directory name for one selection.

    The frozen A10B4 shard key is ``(dataset_hash, instrument, timeframe,
    year)`` and deliberately carries no selection, but A10B5 evaluates many
    selections over one shard. Storage is therefore namespaced by a digest
    of the selection identity, so one selection can never overwrite
    another's checkpoint -- and the frozen shard key is not widened to
    solve a storage-layout problem. Hashed rather than concatenated so the
    path stays bounded whatever a future selection carries, and **not
    truncated**: a storage collision would silently overwrite another
    selection's seal, and no accepted contract requires a short form here.
    """
    return _sha256_json(selection.identity())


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


def crypto_unit_path(checkpoint_root: Path, unit: CryptoExecutionUnit) -> Path:
    """The crypto unit seal. Deliberately *not* a B4 checkpoint.

    Crypto has no A10B4 lineage, so none is invented: its own sealed
    observation shard plus this aggregate-unit seal are the whole evidence
    chain.
    """
    return (
        checkpoint_root
        / CRYPTO_ASSET_FAMILY.lower()
        / "selection"
        / unit.selection_namespace()
        / unit.symbol
        / unit.timeframe
        / f"{unit.year}.aggregate.json"
    )


def _load_unit(
    checkpoint_root: Path,
    shard: ReplayShard,
    identity: ReplayDatasetIdentity,
    selection: ReplaySelection,
    series_hash: str,
    lower_evidence: Mapping[str, object],
    *,
    observation_root: Path | None = None,
) -> SourceUnit | None:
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
        "asset_family",
        "unit_id",
        "selection",
        "source",
        "observation_digest",
        "observation_count",
        "aggregate",
    }:
        return None
    if _sha256_json(content) != stored.get("unit_digest"):
        return None
    if content["aggregation_contract_version"] != AGGREGATION_CONTRACT_VERSION:
        return None

    source = content["source"]
    expected = reproducibility_inputs(shard, identity, selection, series_hash)
    if not isinstance(source, Mapping):
        return None
    if set(source) != set(expected) | STREAMED_SHARD_FIELDS | {
        "checkpoint_digest",
        "lower_evidence",
    }:
        return None
    if {name: source[name] for name in expected} != expected:
        return None
    # A unit sealed with different lower evidence -- a different cursor
    # version, or none at all -- is not this unit's result.
    if source["lower_evidence"] != dict(lower_evidence):
        return None
    if source["checkpoint_digest"] != completed_shard_digest(
        selection_root(checkpoint_root, selection), shard
    ):
        return None
    if content["unit_id"] != _cross_planned_unit(
        identity, shard, selection
    ).canonical_id():
        return None
    if content.get("asset_family") != CROSS_ASSET_FAMILY:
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
                identity, shard, selection, series_hash, lower_evidence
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

    return SourceUnit(
        unit=_cross_planned_unit(identity, shard, selection),
        aggregate=aggregate,
        source=dict(source),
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


def _cross_planned_unit(
    identity: ReplayDatasetIdentity, shard: ReplayShard, selection: ReplaySelection
) -> PlannedUnit:
    return PlannedUnit(
        asset_family=CROSS_ASSET_FAMILY,
        dataset_identity=identity.composite_hash,
        instrument=shard.instrument,
        timeframe=shard.timeframe,
        year=shard.year,
        selection=selection,
    )


def _cell_of(shard: ReplayShard) -> CrossAssetSeriesKey:
    return CrossAssetSeriesKey(shard.instrument, shard.timeframe)


def reproducibility_observation_unit(
    identity: ReplayDatasetIdentity,
    shard: ReplayShard,
    selection: ReplaySelection,
    series_hash: str,
    lower_evidence: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """The observation-shard identity, rebuilt without running anything."""
    return observation_identity(
        identity, shard, selection, series_hash, lower_evidence
    )


# --------------------------------------------------------------------------- #
# The run
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class FullReplayRun:
    status: str
    run_identity: str
    report_hash: str
    report_path: Path
    units: tuple[SourceUnit, ...]
    aggregate: ShardAggregate
    reconciliation: Mapping[str, bool]
    resumed_shards: int
    core: Mapping[str, object]


def _run_identity(
    plan: FullReplayPreflight,
    units: Sequence[SourceUnit],
    provider: LowerEvidenceProvider | None = None,
    audit: LowerEvidenceAudit | None = None,
) -> dict[str, object]:
    """Everything a rerun would have to match, and no absolute path.

    Per-family version blocks appear **only when that family actually
    executed**: the accepted crypto hash and `risk-v0.3` can no longer
    show up in the identity of a run that replayed no crypto unit. Each
    completed unit contributes its canonical identity, its unit digest,
    its observation-shard digest and its family-specific source identity,
    so a changed source row, selection, policy version or observation shard
    all produce a different run identity.
    """
    identity = plan.identity
    families = {unit.asset_family for unit in units}
    payload: dict[str, object] = {
        "aggregation_contract_version": AGGREGATION_CONTRACT_VERSION,
        "multi_market_evaluation_version": MULTI_MARKET_EVALUATION_VERSION,
        "opportunity_identity_version": OPPORTUNITY_IDENTITY_VERSION,
        "outcome_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
        # Lower-evidence provenance: the cursor version actually configured,
        # the policy that owns the preference map (never a second copy of
        # it), and the availability digest of the audit the run actually
        # used -- which `_bind_operational_sources` has already proven equal
        # to the plan's, so this describes the provider, not a claim.
        "lower_evidence": {
            "lower_evidence_cursor_version": (
                None if provider is None else LOWER_EVIDENCE_CURSOR_VERSION
            ),
            "preference_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
            "availability_digest": None if audit is None else audit.digest(),
        },
        "evaluation_window_start": FROZEN_WINDOW_START.isoformat(),
        "evaluation_window_end": FROZEN_WINDOW_END.isoformat(),
        "years": list(plan.years),
        "declared_unit_count": len(plan.canonical_units()),
        "declared_units_digest": plan.declared_units_digest(),
        "executed_families": sorted(families),
        "units": [
            {
                "asset_family": unit.asset_family,
                "unit_id": unit.unit_id,
                "selection": unit.unit.selection.identity(),
                "source": dict(unit.source),
                "unit_digest": unit.digest(),
                "observation_digest": unit.observation_digest,
            }
            for unit in sorted(units, key=lambda item: item.unit_id)
        ],
    }
    if CROSS_ASSET_FAMILY in families:
        payload["cross_asset"] = {
            "dataset_version": identity.dataset_version,
            "composite_hash": identity.composite_hash,
            "session_policy_version": identity.session_policy_version,
            "dataset_component_version": CROSS_ASSET_COMPONENT_VERSION,
            "replay_contract_version": REPLAY_CONTRACT_VERSION,
            "entry_policy": ENTRY_POLICY,
            "analysis_version": ANALYSIS_VERSION,
            "feature_version": FEATURE_VERSION,
            "risk_version": RISK_VERSION,
            "target_policy": CROSS_ASSET_TARGET_POLICY,
            "selection_universe": {
                cell: [item.identity() for item in values]
                for cell, values in sorted(plan.selections().items())
            },
        }
    if CRYPTO_ASSET_FAMILY in families:
        payload["crypto"] = {
            "dataset_version": HISTORICAL_DATASET_VERSION,
            # The *verified* hash from this run's root, not the accepted
            # constant quoted as metadata.
            "dataset_hash": plan.crypto_dataset_hash,
            "feature_version": FEATURE_VERSION_V2,
            "strategy_versions": {
                family.value: version
                for family, version in sorted(
                    STRATEGY_VERSIONS.items(), key=lambda item: item[0].value
                )
            },
            "router_version": AUTO_ROUTER_VERSION,
            "risk_version": RISK_VERSION_V3,
            "target_policy": CRYPTO_TARGET_POLICY,
            "selection_universe": {
                cell: [item.identity() for item in values]
                for cell, values in sorted(plan.crypto_selections_by_cell().items())
            },
        }
    return payload


def _bind_operational_sources(
    plan: FullReplayPreflight,
    *,
    crypto_root: Path | None,
    provider: LowerEvidenceProvider | None,
) -> LowerEvidenceAudit | None:
    """Prove the run's evidence comes from what the preflight verified.

    Three bindings, all checked *before* the execution loop so a mis-pointed
    run costs nothing:

    * the crypto root -- the authoritative 8.3M-candle verification happened
      once in preflight and is *sealed* evidence, so the run must be handed
      the root it covered. Two datasets can carry identical-looking
      metadata, which is exactly why a matching hash is not enough;
    * the supplied lower-evidence audit -- the plan became production-ready
      from *its* audit, so the provider handed to the run has to be that
      same audit;
    * the provider's own source roots -- the readers must be reading the
      verified roots, not two others that merely audit the same.

    Returns the audit the run actually used, which is now provably the
    plan's. Roots are compared operationally and never enter any identity.
    """
    if plan.verified_crypto_root is not None and crypto_root is not None:
        if crypto_root.resolve() != plan.verified_crypto_root:
            raise FullReplayError(
                "the supplied crypto root is not the one this plan was "
                "verified against; re-run preflight_full_universe() for it"
            )
    if provider is None:
        return plan.lower_evidence
    if plan.lower_evidence is not None:
        plan.lower_evidence.require_matches(provider.audit)
    if provider.is_production:
        # A production provider carries both readers by construction; if one
        # is absent it is not the provider it claims to be.
        missing = sorted(
            {CROSS_ASSET_FAMILY, CRYPTO_ASSET_FAMILY} - set(provider.roots)
        )
        if missing:
            raise FullReplayError(
                f"the production lower-evidence provider has no root for {missing}"
            )
    for family, expected in (
        (CROSS_ASSET_FAMILY, plan.identity.verified_root),
        (CRYPTO_ASSET_FAMILY, plan.verified_crypto_root),
    ):
        if expected is None:
            continue
        supplied = provider.roots.get(family)
        # An absent root is a failure, not a pass: a reader whose source is
        # unknown cannot be the one the preflight verified.
        if supplied != expected:
            raise FullReplayError(
                f"the {family} lower-evidence reader was built over "
                f"{'no root' if supplied is None else 'a different root'} than "
                "this plan was verified against"
            )
    return provider.audit


def _cursor_for(
    provider: LowerEvidenceProvider | None, planned: PlannedUnit
) -> LowerEvidenceCursor | None:
    """One fresh cursor per execution unit.

    A cursor's monotonic scan is only valid for the chronological requests
    of the unit it was built for, so it is never shared across units.
    """
    if provider is None:
        return None
    return provider.cursor(
        planned.asset_family, planned.instrument, planned.timeframe
    )


@dataclass
class _UnitRunner:
    """Executes one ``PlannedUnit``. **Process-local, never shared.**

    This is the serial loop's body, lifted out verbatim so there is exactly
    one dispatch, one set of seal calls and one identity path whether the
    run uses one process or four. It owns the only mutable state the loop
    had -- the verified series-hash cache -- and it builds every
    lower-evidence cursor itself, so a worker process touches no cursor,
    file handle, feature state or cache belonging to another process. A
    cursor's monotonic scan is created inside the process that consumes it.
    """

    root: Path
    crypto_root: Path | None
    plan: FullReplayPreflight
    checkpoint_root: Path
    observation_root: Path | None
    lower_evidence: LowerEvidenceProvider | None
    series_hashes: dict[CrossAssetSeriesKey, str] = field(default_factory=dict)

    def run(self, planned: PlannedUnit) -> tuple[SourceUnit, bool]:
        if planned.is_crypto:
            assert self.crypto_root is not None
            return _run_crypto_unit(
                self.crypto_root,
                planned,
                plan=self.plan,
                checkpoint_root=self.checkpoint_root,
                observation_root=self.observation_root,
                lower_evidence=_cursor_for(self.lower_evidence, planned),
            )
        key = CrossAssetSeriesKey(planned.instrument, planned.timeframe)
        if key not in self.series_hashes:
            self.series_hashes[key] = bind_series(self.root, key, self.plan.identity)
        return _run_cross_asset_unit(
            self.root,
            planned,
            key=key,
            plan=self.plan,
            series_hash=self.series_hashes[key],
            checkpoint_root=self.checkpoint_root,
            observation_root=self.observation_root,
            lower_evidence=_cursor_for(self.lower_evidence, planned),
        )


#: Set once per worker process by ``_worker_init``. A module global because
#: that is what a pool worker can reach; it is written exactly once, before
#: any task runs, and never mutated afterwards.
_WORKER: _UnitRunner | None = None


def _worker_init(runner: _UnitRunner) -> None:
    global _WORKER
    _WORKER = runner
    # A fresh cache per process: the parent's entries describe verifications
    # this process did not perform.
    _WORKER.series_hashes = {}


def _worker_run(task: tuple[int, PlannedUnit]) -> tuple[int, SourceUnit, bool]:
    index, planned = task
    assert _WORKER is not None, "worker was not initialized"
    unit, reused = _WORKER.run(planned)
    return index, unit, reused


def _unit_temporaries(
    planned: PlannedUnit,
    *,
    checkpoint_root: Path,
    observation_root: Path | None,
) -> list[Path]:
    """Every temporary path the replay itself can create for one unit.

    Derived from the declared unit, never discovered by globbing a tree: the
    cleanup below deletes only paths this function names, so it can never
    reach a file the replay does not own. Each entry is the exact sibling
    the corresponding writer uses -- ``ObservationShardWriter``'s NDJSON
    temporary, and ``write_json_atomic``'s ``<name>.tmp`` for the
    observation header, the A10B4 checkpoint and the aggregate-unit seal.
    """
    paths: list[Path] = []
    if planned.is_crypto:
        unit = _crypto_unit_for(planned)
        paths.append(crypto_unit_path(checkpoint_root, unit))
        if observation_root is not None:
            directory = crypto_observation_directory(observation_root, unit)
            paths.append(observation_header_path(directory, planned.year))
            paths.append(
                observation_data_path(directory, planned.year).with_name(
                    f"{planned.year}.observations.ndjson"
                )
            )
    else:
        key = CrossAssetSeriesKey(planned.instrument, planned.timeframe)
        shard = ReplayShard(
            composite_hash=planned.dataset_identity,
            instrument=planned.instrument,
            timeframe=planned.timeframe,
            year=planned.year,
        )
        selection = planned.selection
        paths.append(aggregate_unit_path(checkpoint_root, shard, selection))
        paths.append(
            shard_checkpoint_path(selection_root(checkpoint_root, selection), shard)
        )
        if observation_root is not None:
            directory = observation_shard_directory(observation_root, selection, key)
            paths.append(observation_header_path(directory, planned.year))
            paths.append(observation_data_path(directory, planned.year))
    return [path.with_name(path.name + ".tmp") for path in paths]


def _remove_abandoned_temporaries(
    executions: Sequence[PlannedUnit],
    *,
    checkpoint_root: Path,
    observation_root: Path | None,
) -> int:
    """Delete the replay's own leftover temporaries. Parent-side, post-join.

    A worker killed by the pool teardown cannot run its own ``__exit__``, so
    its partially written temporary survives. The parent is still alive and
    owns the pool, so the parent is the cleanup authority -- but only once
    every worker is provably gone, or it would be racing a live writer.

    Deletes **only** the exact ``.tmp`` paths ``_unit_temporaries`` derives
    from the declared units. No glob, no directory removal, and never a
    sealed artifact: a final file is a different path and is never named
    here. A temporary whose final sibling already exists is still only a
    stale temporary, so removing it is safe.
    """
    removed = 0
    for planned in executions:
        for path in _unit_temporaries(
            planned,
            checkpoint_root=checkpoint_root,
            observation_root=observation_root,
        ):
            assert path.name.endswith(".tmp"), path
            try:
                path.unlink()
            except FileNotFoundError:
                continue
            except OSError:
                # Report nothing and keep going: a temporary we cannot
                # remove is still unreadable as a unit, and failing here
                # would mask the original error being re-raised.
                continue
            removed += 1
    return removed


def _execute_units(
    runner: _UnitRunner,
    executions: Sequence[PlannedUnit],
    *,
    workers: int,
    progress: Callable[[PlannedUnit, bool], None] | None,
) -> list[tuple[SourceUnit, bool]]:
    """Run every declared unit, serially or across processes.

    **No writer race.** Each unit is one task handed to exactly one worker,
    so exactly one process ever executes or seals a given ``PlannedUnit``.
    Unit paths are namespaced by family, selection digest, instrument,
    timeframe and year, and both seal paths are atomic writes to a
    per-target temporary, so two workers sealing different units in the same
    directory cannot collide either.

    **Scheduling cannot move a result.** Results come back tagged with their
    plan index and are reassembled in canonical plan order, so the parent
    merges and reports in exactly the sequence the serial loop would -- and
    the parent alone writes the report.

    **Fail closed.** A worker exception propagates here, the pool is torn
    down, and the caller never reaches the report. Units already sealed stay
    valid and resumable; nothing partial is readable as COMPLETE, because a
    shard has no header until it is sealed.
    """
    tasks = list(enumerate(executions))
    if workers == 1:
        results: list[tuple[SourceUnit, bool]] = []
        for _, planned in tasks:
            unit, reused = runner.run(planned)
            results.append((unit, reused))
            if progress is not None:
                progress(planned, reused)
        return results

    ordered: list[tuple[SourceUnit, bool] | None] = [None] * len(tasks)
    # ``fork`` so a worker inherits the verified plan and the audited
    # provider as they are. Their construction guards are deliberately
    # unforgeable, which also makes them unpicklable, and re-deriving them
    # per worker would repeat the whole two-root verification. Nothing in
    # the replay path holds a native thread, so inheriting the address space
    # is safe here.
    context = multiprocessing.get_context("fork")
    pool = context.Pool(
        processes=workers, initializer=_worker_init, initargs=(runner,)
    )
    try:
        for index, unit, reused in pool.imap_unordered(
            _worker_run, tasks, chunksize=1
        ):
            ordered[index] = (unit, reused)
            if progress is not None:
                progress(executions[index], reused)
    except BaseException:
        # A managed failure -- a worker exception, or a KeyboardInterrupt in
        # the parent. The parent survives and owns the pool, so it finishes
        # the job the dying workers could not: terminate, **join** so every
        # worker is provably gone, and only then remove the replay's own
        # leftover temporaries. Cleaning before the join would race a live
        # writer. Sealed artifacts are untouched and the original error is
        # re-raised, so the caller never reaches report construction.
        pool.terminate()
        pool.join()
        _remove_abandoned_temporaries(
            executions,
            checkpoint_root=runner.checkpoint_root,
            observation_root=runner.observation_root,
        )
        raise
    pool.close()
    pool.join()
    missing = [index for index, value in enumerate(ordered) if value is None]
    if missing:
        raise FullReplayError(
            f"{len(missing)} execution unit(s) produced no result: "
            f"{[executions[index].canonical_id() for index in missing[:3]]}"
        )
    return [value for value in ordered if value is not None]


def _run_cross_asset_unit(
    root: Path,
    planned: PlannedUnit,
    *,
    key: CrossAssetSeriesKey,
    plan: FullReplayPreflight,
    series_hash: str,
    checkpoint_root: Path,
    observation_root: Path | None,
    lower_evidence: LowerEvidenceCursor | None,
) -> tuple[SourceUnit, bool]:
    """The accepted A10B4 + A10B5 cross-asset path, unchanged."""
    shard = ReplayShard(
        composite_hash=plan.identity.composite_hash,
        instrument=key.instrument,
        timeframe=key.timeframe,
        year=planned.year,
    )
    binding = unit_lower_evidence(key.timeframe, lower_evidence)
    existing = _load_unit(
        checkpoint_root,
        shard,
        plan.identity,
        planned.selection,
        series_hash,
        binding,
        observation_root=observation_root,
    )
    if existing is not None:
        return existing, True

    result, aggregate, sealed = replay_shard_unit(
        root,
        key,
        identity=plan.identity,
        selection=planned.selection,
        year=planned.year,
        series_hash=series_hash,
        lower_evidence=lower_evidence,
        observation_root=observation_root,
    )
    write_json_atomic(
        shard_checkpoint_path(selection_root(checkpoint_root, planned.selection), shard),
        result.as_checkpoint(),
    )
    unit = SourceUnit(
        unit=planned,
        aggregate=aggregate,
        source={
            **result.content_identity(),
            "checkpoint_digest": result.checkpoint_digest(),
            "lower_evidence": binding,
        },
        observation_digest=None if sealed is None else sealed.digest(),
        observation_count=None if sealed is None else sealed.observation_count,
    )
    write_json_atomic(
        aggregate_unit_path(checkpoint_root, shard, planned.selection), unit.payload()
    )
    return unit, False


def _crypto_unit_for(planned: PlannedUnit) -> CryptoExecutionUnit:
    return CryptoExecutionUnit(
        dataset_hash=planned.dataset_identity,
        symbol=planned.instrument,
        timeframe=planned.timeframe,
        year=planned.year,
        selection=planned.selection,
    )


def _crypto_source(
    unit: CryptoExecutionUnit,
    summary: DatasetSeriesSummary,
    lower_evidence: Mapping[str, object],
) -> dict[str, object]:
    """Crypto's own provenance. No faked series hash, no faked B4 fields.

    The accepted crypto persistence contract publishes a dataset hash and a
    per-series summary and no per-series hash, so the summary *is* the
    authoritative series identity.
    """
    return {
        "dataset_version": HISTORICAL_DATASET_VERSION,
        "dataset_hash": unit.dataset_hash,
        "series_identity": crypto_observation_identity(unit, summary)[
            "series_identity"
        ],
        "history_window_bars": crypto_window_bars(unit.timeframe),
        "lower_evidence": dict(lower_evidence),
    }


def _run_crypto_unit(
    crypto_root: Path,
    planned: PlannedUnit,
    *,
    plan: FullReplayPreflight,
    checkpoint_root: Path,
    observation_root: Path | None,
    lower_evidence: LowerEvidenceCursor | None,
) -> tuple[SourceUnit, bool]:
    """Orchestrate the already-implemented crypto seam. Never reinterpret it.

    Crypto has no A10B4 lineage, so no checkpoint is invented for it: its
    sealed observation shard plus this aggregate-unit seal are the whole
    evidence chain, and resume requires both to still verify.
    """
    unit = _crypto_unit_for(planned)
    cell = f"{planned.instrument}/{planned.timeframe}"
    summary = plan.crypto_summaries.get(cell)
    if summary is None:
        raise FullReplayError(f"{cell} has no verified crypto series summary")
    source = _crypto_source(
        unit, summary, unit_lower_evidence(planned.timeframe, lower_evidence)
    )

    existing = _load_crypto_unit(
        checkpoint_root, unit, planned, source, observation_root=observation_root
    )
    if existing is not None:
        return existing, True

    aggregate, sealed = replay_crypto_unit(
        crypto_root,
        unit,
        summary=summary,
        observation_root=observation_root,
        lower_evidence=lower_evidence,
    )
    completed = SourceUnit(
        unit=planned,
        aggregate=aggregate,
        source=source,
        observation_digest=None if sealed is None else sealed.digest(),
        observation_count=None if sealed is None else sealed.observation_count,
    )
    write_json_atomic(crypto_unit_path(checkpoint_root, unit), completed.payload())
    return completed, False


def _load_crypto_unit(
    checkpoint_root: Path,
    unit: CryptoExecutionUnit,
    planned: PlannedUnit,
    source: Mapping[str, object],
    *,
    observation_root: Path | None,
) -> SourceUnit | None:
    """Reuse a crypto unit only when it is provably this one, else ``None``.

    Four gates, each biting on something different: the seal's own digest,
    the exact unit identity, the family-specific source identity (dataset
    hash, series summary, window size), and the sealed observation shard it
    was folded from.
    """
    try:
        stored = json.loads(
            crypto_unit_path(checkpoint_root, unit).read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return None
    if not isinstance(stored, dict) or stored.get("status") != COMPLETE_STATUS:
        return None
    if set(stored) != {"status", "content", "unit_digest"}:
        return None
    content = stored["content"]
    if not isinstance(content, dict) or set(content) != {
        "aggregation_contract_version",
        "asset_family",
        "unit_id",
        "selection",
        "source",
        "observation_digest",
        "observation_count",
        "aggregate",
    }:
        return None
    if _sha256_json(content) != stored.get("unit_digest"):
        return None
    if content["aggregation_contract_version"] != AGGREGATION_CONTRACT_VERSION:
        return None
    if content["asset_family"] != CRYPTO_ASSET_FAMILY:
        return None
    if content["unit_id"] != planned.canonical_id():
        return None
    if content["selection"] != planned.selection.identity():
        return None
    if content["source"] != dict(source):
        return None

    if observation_root is not None:
        sealed = read_sealed_shard(
            crypto_observation_directory(observation_root, unit),
            unit.year,
            expected_identity=crypto_observation_identity(
                unit,
                _summary_from(content["source"]),
                content["source"].get("lower_evidence"),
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

    try:
        aggregate = ShardAggregate.from_payload(content["aggregate"])
    except (AggregationError, KeyError, TypeError):
        return None
    return SourceUnit(
        unit=planned,
        aggregate=aggregate,
        source=dict(content["source"]),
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


def _summary_from(source: Mapping[str, object]) -> DatasetSeriesSummary:
    identity = source["series_identity"]
    assert isinstance(identity, Mapping)
    return DatasetSeriesSummary(
        symbol=str(identity["symbol"]),
        timeframe=str(identity["timeframe"]),
        candle_count=int(identity["candle_count"]),
        first_open_time=(
            None
            if identity["first_open_time"] is None
            else datetime.fromisoformat(str(identity["first_open_time"]))
        ),
        last_open_time=(
            None
            if identity["last_open_time"] is None
            else datetime.fromisoformat(str(identity["last_open_time"]))
        ),
        segment_count=int(identity["segment_count"]),
    )


def run_full_replay(
    root: Path,
    *,
    checkpoint_root: Path,
    report_path: Path,
    observation_root: Path | None = None,
    crypto_root: Path | None = None,
    preflight: FullReplayPreflight | None = None,
    unit_limit: int | None = None,
    lower_evidence: LowerEvidenceProvider | None = None,
    workers: int = 1,
    progress: Callable[[PlannedUnit, bool], None] | None = None,
) -> FullReplayRun:
    """Replay and aggregate the eligible universe, then seal one report.

    ``unit_limit`` bounds a **rehearsal** to the first N execution units of
    the deterministic plan. A rehearsal is sealed with status ``REHEARSAL``,
    which ``verify_full_replay_report`` refuses as a complete report -- a
    partial run can never be mistaken for the full universe, whatever its
    numbers look like.

    A ``COMPLETE`` report additionally requires an observation root and the
    **audited** lower-evidence provider: the deterministic observation stream
    is the accepted source of truth, and Stage C's accepted finer-timeframe
    channel must actually be supplied by the same audit that made this plan
    production-ready. ``crypto_root`` must be the root the preflight
    verified. Both checks happen before the execution loop.

    **Resource safety.** The full production plan is 2,886 units and
    hundreds of millions of Stage-A decisions. Running it unbounded while it
    could not be sealed as a production result would spend hours proving
    nothing, so that combination raises *before* the execution loop. A
    not-yet-ready rehearsal must name an explicit ``unit_limit``.

    ``workers`` runs independent execution units in that many **processes**.
    It is execution acceleration only: the unit set, every evaluation
    contract and every artifact are untouched, and the default of 1 keeps
    the serial path exactly as it was. Scheduling is deliberately outside
    the evaluation identity -- results are reassembled in canonical plan
    order, so the report hash and run identity do not depend on how the work
    was spread.
    """
    if not 1 <= workers <= MAX_WORKERS:
        raise FullReplayError(
            f"workers must be between 1 and {MAX_WORKERS}, got {workers}"
        )
    plan = preflight or preflight_full_replay(root)
    declared = plan.canonical_units()
    executions = declared if unit_limit is None else declared[:unit_limit]
    if not executions:
        raise FullReplayError("the replay plan is empty")

    audit = _bind_operational_sources(
        plan, crypto_root=crypto_root, provider=lower_evidence
    )
    # A production COMPLETE needs every declared unit of both families, the
    # production window, the whole accepted universe, both verified
    # operational roots, the observation stream, and the audited
    # lower-evidence provider this plan became ready from.
    complete_possible = (
        len(executions) == len(declared)
        and plan.is_full_universe
        and plan.production_run_ready
        and observation_root is not None
        # Not merely "a provider was passed", and not merely non-None
        # fields: the plan's crypto verification is sealed evidence, the
        # provider was minted by `production_lower_evidence`, and
        # `_bind_operational_sources` has already proven that provider
        # carries the plan's own audit and reads the verified roots.
        and lower_evidence is not None
        and lower_evidence.is_production
        and plan.lower_evidence is not None
        and audit is not None
        and audit.passes
        and (not plan.crypto_executions or plan.verified_crypto is not None)
    )
    if (
        unit_limit is None
        and plan.is_full_universe
        and len(declared) > 1
        and not complete_possible
    ):
        raise FullReplayError(
            "refusing to run the whole production plan unbounded when it "
            "could not be sealed as a production result; pass an explicit "
            f"unit_limit for a rehearsal. blockers={list(plan.blockers())} "
            f"observations={observation_root is not None} "
            f"lower_evidence={lower_evidence is not None} "
            f"production_provider="
            f"{lower_evidence is not None and lower_evidence.is_production}"
        )
    if any(unit.is_crypto for unit in executions) and crypto_root is None:
        raise FullReplayError(
            "the plan declares crypto execution units; pass crypto_root"
        )

    completed = _execute_units(
        _UnitRunner(
            root=root,
            crypto_root=crypto_root,
            plan=plan,
            checkpoint_root=checkpoint_root,
            observation_root=observation_root,
            lower_evidence=lower_evidence,
        ),
        executions,
        workers=workers,
        progress=progress,
    )

    # Reassembled in canonical plan order, so the merge sequence is the one
    # the serial loop performs whatever order the work finished in.
    units: list[SourceUnit] = []
    total = ShardAggregate()
    resumed = 0
    for unit, reused in completed:
        resumed += int(reused)
        units.append(unit)
        total.merge(unit.aggregate)

    reconciliation = require_reconciled(total)
    identity_payload = _run_identity(plan, units, lower_evidence, audit)
    run_identity = _sha256_json(identity_payload)
    core = _report_core(
        plan, units, total, reconciliation, identity_payload, run_identity, audit
    )
    status = COMPLETE_STATUS if complete_possible else REHEARSAL_STATUS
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
    units: Sequence[SourceUnit],
    total: ShardAggregate,
    reconciliation: Mapping[str, bool],
    identity_payload: Mapping[str, object],
    run_identity: str,
    audit: LowerEvidenceAudit | None = None,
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
        # A multi-market report has no single target policy. Each family's
        # accepted policy is named explicitly; the authoritative results
        # stay in `targets` and `target_breakdowns`, and no global target
        # rate exists anywhere.
        "target_policies": {
            CROSS_ASSET_FAMILY: {
                "target_policy": CROSS_ASSET_TARGET_POLICY,
                "target_levels": [PRIMARY_TARGET_LEVEL],
            },
            CRYPTO_ASSET_FAMILY: {
                "target_policy": CRYPTO_TARGET_POLICY,
                "target_levels": list(CRYPTO_TARGET_LEVELS),
            },
        },
        "evaluation_window_start": FROZEN_WINDOW_START.isoformat(),
        "evaluation_window_end": FROZEN_WINDOW_END.isoformat(),
        "run_identity": run_identity,
        "run_identity_inputs": dict(identity_payload),
        "years": list(plan.years),
        "selection_universe": {
            "cross_asset": {
                cell: [item.identity() for item in values]
                for cell, values in sorted(plan.selections().items())
            },
            "crypto": {
                cell: [item.identity() for item in values]
                for cell, values in sorted(plan.crypto_selections_by_cell().items())
            },
        },
        "structurally_full_universe": plan.is_structurally_full,
        "production_evaluation_window": plan.is_production_window,
        "production_run_ready": plan.production_run_ready,
        "blockers": list(plan.blockers()),
        "lower_evidence": {
            "lower_evidence_cursor_version": LOWER_EVIDENCE_CURSOR_VERSION,
            "preference_policy_version": HISTORICAL_OUTCOME_POLICY_VERSION,
            "audited": plan.lower_evidence is not None,
            # How many completed units were actually *supplied* finer
            # evidence. The version above names the channel this build
            # implements; this says whether it was used.
            "units_with_lower_evidence": sum(
                1
                for unit in units
                if isinstance(unit.source.get("lower_evidence"), Mapping)
                and unit.source["lower_evidence"].get(  # type: ignore[union-attr]
                    "lower_evidence_cursor_version"
                )
                == LOWER_EVIDENCE_CURSOR_VERSION
            ),
            "availability_digest": None if audit is None else audit.digest(),
            "unopenable": [] if audit is None else list(audit.unopenable),
            "by_family": (
                {}
                if audit is None
                else {
                    family: audit.family_payload(family)
                    for family in (CROSS_ASSET_FAMILY, CRYPTO_ASSET_FAMILY)
                }
            ),
        },
        "execution_units_declared": len(plan.canonical_units()),
        "execution_units_declared_by_family": {
            CROSS_ASSET_FAMILY: len(plan.executions),
            CRYPTO_ASSET_FAMILY: len(plan.crypto_executions),
        },
        "declared_units_digest": plan.declared_units_digest(),
        "execution_units_completed": len(units),
        "execution_units_completed_by_family": {
            family: sum(1 for unit in units if unit.asset_family == family)
            for family in (CROSS_ASSET_FAMILY, CRYPTO_ASSET_FAMILY)
        },
        "completed_units_digest": _sha256_json(
            [unit.unit_id for unit in _canonically_ordered(units)]
        ),
        "recorded_gap_diagnostics": {
            cell: dict(sorted(years.items()))
            for cell, years in sorted(plan.gap_diagnostics.items())
        },
        "source_units": [
            unit.report_entry()
            for unit in _canonically_ordered(units)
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


def _canonically_ordered(units: Sequence[SourceUnit]) -> list[SourceUnit]:
    """Completed units in the accepted *declared* order.

    ``declared_units_digest`` hashes the plan in ``PlannedUnit.sort_key()``
    order, which places the selection before the year. A lexicographic sort
    of ``canonical_id`` cannot reproduce it: the ID carries the year as a
    path segment and the selection only as a trailing hash, so sorting the
    string orders year before selection. Both orderings cover the same
    identities and give different digests, which is why completed units are
    ordered by the same key the plan declared -- never by their ID string.
    """
    return sorted(units, key=lambda unit: unit.unit.sort_key())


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
    # Counts matching is not enough: the completed identities must be the
    # declared ones. ``source_units`` is sealed in the declared canonical
    # order, so the identifiers are hashed exactly as listed -- re-sorting
    # them here would compare a lexicographic order against a canonical
    # digest and reject a genuinely complete run. Hashing them in place
    # binds the exact set *and* that order, so a missing, extra,
    # substituted or reordered unit is still caught.
    if _sha256_json(identifiers) != core.get("declared_units_digest"):
        raise FullReplayError(
            "the completed execution units are not the declared ones"
        )
    by_family = core.get("execution_units_declared_by_family")
    done_by_family = core.get("execution_units_completed_by_family")
    if by_family != done_by_family:
        raise FullReplayError(
            f"a complete report requires every family: {done_by_family} of {by_family}"
        )
    if not core.get("structurally_full_universe"):
        raise FullReplayError(
            "a complete report requires the whole accepted universe"
        )
    if not core.get("production_evaluation_window"):
        raise FullReplayError(
            "a complete report requires the production evaluation window"
        )
    if not core.get("production_run_ready"):
        raise FullReplayError(
            f"a complete report requires a production-ready run: "
            f"{core.get('blockers')}"
        )
    # The production lower-evidence channel must have been audited *and*
    # actually configured. A report that under-resolved ambiguity because no
    # finer evidence was supplied is not a production result.
    evidence = core.get("lower_evidence")
    if not isinstance(evidence, dict) or not evidence.get("audited"):
        raise FullReplayError(
            "a complete report requires an audited lower-evidence channel"
        )
    if evidence.get("lower_evidence_cursor_version") != LOWER_EVIDENCE_CURSOR_VERSION:
        raise FullReplayError(
            "a complete report requires the accepted lower-evidence cursor "
            f"{LOWER_EVIDENCE_CURSOR_VERSION}"
        )
    if evidence.get("unopenable"):
        raise FullReplayError(
            f"a sealed lower series could not be opened: {evidence['unopenable']}"
        )
    for unit in units:
        assert isinstance(unit, dict)
        if unit.get("observation_digest") is None or unit.get("observation_count") is None:
            raise FullReplayError(
                f"{unit.get('unit_id')} has no sealed observation shard, so the "
                "report has no authoritative source rows"
            )
        source = unit.get("source")
        bound = source.get("lower_evidence") if isinstance(source, dict) else None
        if not isinstance(bound, dict) or bound.get(
            "lower_evidence_cursor_version"
        ) != LOWER_EVIDENCE_CURSOR_VERSION:
            raise FullReplayError(
                f"{unit.get('unit_id')} was replayed without the production "
                "lower-evidence cursor"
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
    """Re-verify the rows and seals the report points at, on disk.

    Dispatched by ``asset_family``: a crypto unit is never sent through the
    cross-asset locator, which assumes an A10B4 shard key that crypto does
    not have.
    """
    units = core["source_units"]
    assert isinstance(units, list)
    for entry in units:
        if entry.get("asset_family") == CRYPTO_ASSET_FAMILY:
            _verify_crypto_evidence(entry, observation_root, checkpoint_root)
        else:
            _verify_cross_asset_evidence(entry, observation_root, checkpoint_root)


def _verify_cross_asset_evidence(
    entry: Mapping[str, object],
    observation_root: Path | None,
    checkpoint_root: Path | None,
) -> None:
    shard, selection = _unit_locator(entry)
    source = entry["source"]
    assert isinstance(source, Mapping)
    if observation_root is not None:
        sealed = read_sealed_shard(
            observation_shard_directory(observation_root, selection, _cell_of(shard)),
            shard.year,
        )
        _require_observation(entry, sealed)
    if checkpoint_root is not None:
        digest = completed_shard_digest(
            selection_root(checkpoint_root, selection), shard
        )
        if digest != source.get("checkpoint_digest"):
            raise FullReplayError(
                f"{entry['unit_id']}: the A10B4 source checkpoint is missing or "
                "does not match the report"
            )
        if _stored_unit_digest(checkpoint_root, shard, selection) != entry[
            "unit_digest"
        ]:
            raise FullReplayError(
                f"{entry['unit_id']}: the aggregate unit digest does not match "
                "the report"
            )


def _verify_crypto_evidence(
    entry: Mapping[str, object],
    observation_root: Path | None,
    checkpoint_root: Path | None,
) -> None:
    unit = _crypto_locator(entry)
    if observation_root is not None:
        sealed = read_sealed_shard(
            crypto_observation_directory(observation_root, unit), unit.year
        )
        _require_observation(entry, sealed)
    if checkpoint_root is not None:
        try:
            stored = json.loads(
                crypto_unit_path(checkpoint_root, unit).read_text(encoding="utf-8")
            )
        except (OSError, ValueError) as exc:
            raise FullReplayError(
                f"{entry['unit_id']}: its crypto unit seal is missing or unreadable"
            ) from exc
        if not isinstance(stored, dict) or stored.get("status") != COMPLETE_STATUS:
            raise FullReplayError(f"{entry['unit_id']}: its crypto seal is not COMPLETE")
        content = stored.get("content")
        if not isinstance(content, dict) or _sha256_json(content) != stored.get(
            "unit_digest"
        ):
            raise FullReplayError(
                f"{entry['unit_id']}: the crypto unit seal does not match its content"
            )
        if stored["unit_digest"] != entry["unit_digest"]:
            raise FullReplayError(
                f"{entry['unit_id']}: the crypto unit digest does not match the report"
            )
        if content.get("unit_id") != entry["unit_id"]:
            raise FullReplayError(
                f"{entry['unit_id']}: the crypto seal belongs to another unit"
            )


def _require_observation(
    entry: Mapping[str, object], sealed: SealedObservationShard | None
) -> None:
    if sealed is None:
        raise FullReplayError(
            f"{entry['unit_id']}: its sealed observation shard is missing or no "
            "longer verifies"
        )
    if sealed.digest() != entry["observation_digest"]:
        raise FullReplayError(
            f"{entry['unit_id']}: observation shard digest does not match the report"
        )
    if sealed.observation_count != entry["observation_count"]:
        raise FullReplayError(
            f"{entry['unit_id']}: observation count does not match the report"
        )


def _crypto_locator(entry: Mapping[str, object]) -> CryptoExecutionUnit:
    """Rebuild a crypto unit from what the report recorded."""
    family, dataset_hash, symbol, timeframe, year = (
        str(entry["unit_id"]).split("#")[0].split("/")
    )
    assert family == CRYPTO_ASSET_FAMILY
    selection = entry["selection"]
    assert isinstance(selection, Mapping)
    return CryptoExecutionUnit(
        dataset_hash=dataset_hash,
        symbol=symbol,
        timeframe=timeframe,
        year=int(year),
        selection=ReplaySelection(
            style=TradingStyle(selection["style"]),
            requested_strategy=StrategyFamily(selection["requested_strategy"]),
        ),
    )


def _unit_locator(entry: Mapping[str, object]) -> tuple[ReplayShard, ReplaySelection]:
    """Rebuild a cross-asset shard key and selection from the report.

    Cross-asset only: a crypto unit has no A10B4 shard key, so the verifier
    dispatches by family before ever reaching this.
    """
    family, composite, instrument, timeframe, year = (
        str(entry["unit_id"]).split("#")[0].split("/")
    )
    assert family == CROSS_ASSET_FAMILY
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
