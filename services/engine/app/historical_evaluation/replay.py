"""A10B4 offline deterministic replay core for sealed cross-asset series.

Reads a sealed local series and replays the **accepted** deterministic
analysis over it. Nothing here scores, aggregates or judges: Stage A asks
the existing analyzer for a decision at each closed bar, Stage B resolves
where that decision's entry reference lies, and both are returned as
evidence. No win rate, expectancy or performance figure is computed
anywhere in this module, and none exists.

Three properties are load-bearing.

**Provider-free.** The only input is a sealed local series read through
``iter_cross_asset_series``. This module imports no adapter, no HTTP
client and no LLM client, so a replay cannot reach a provider even by
mistake.

**No lookahead.** Stage A at ``C_k`` is handed exactly the bars up to and
including ``C_k``, so a later bar cannot reach it. That is what makes
prefix invariance a property of the seam rather than a hope about the
analyzer.

**Eligibility is not re-declared.** ``CrossAssetSeriesKey`` already
refuses anything outside the sealed A10B3C subset, so an ineligible cell
fails at construction. Live runtime capability is a different question
and is deliberately not consulted: XAGUSD, NDX, US100, oil, DAX40 and the
excluded H4 cells have no sealed historical series and therefore cannot
be replayed, whatever their live status.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from app.backtest.canonical import canonical_decimal
from app.cross_asset.capability import CapabilityEvidence, DataKind, EvidenceScope
from app.cross_asset.providers import CrossAssetCandle
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.runtime import (
    MINIMUM_OBSERVATIONS,
    CrossAssetAnalysis,
    DataShape,
    RuntimeCapability,
    analyze_cross_asset,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

from .cross_asset_dataset import (
    CROSS_ASSET_COMPONENT_VERSION,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    is_expected_session_key,
    iter_cross_asset_series,
    verify_cross_asset_series,
)
from .errors import HistoricalEvaluationError
from .multimarket import PROPOSED_MULTI_MARKET_DATASET_VERSION

__all__ = [
    "ENTRY_POLICY",
    "REPLAY_CONTRACT_VERSION",
    "ReplayCheckpoint",
    "ReplayDecision",
    "ReplayResult",
    "replay_series",
    "stage_a_at",
]

REPLAY_CONTRACT_VERSION = "a10b4-multi-market-replay-core-v0.1"

#: The accepted entry policy, restated rather than imported. Phase 7 names
#: the same policy in its own config, but A10 must not depend on Phase 7
#: internals -- an accepted boundary that `test_a10_never_depends_on_phase7
#: _internals` enforces -- so the name is owned here and the semantics are
#: implemented by `_entry_reference` below.
ENTRY_POLICY = "NEXT_BAR_OPEN"

#: Stage A is asked for an automatic decision, exactly as the quick surface
#: does. Style follows the accepted timeframe/style compatibility rules.
_STYLE_BY_TIMEFRAME = {
    "M1": TradingStyle.SCALPING,
    "M5": TradingStyle.SCALPING,
    "M15": TradingStyle.DAY_TRADE,
    "M30": TradingStyle.DAY_TRADE,
    "H1": TradingStyle.DAY_TRADE,
    "D1": TradingStyle.SWING,
}


class ReplayError(HistoricalEvaluationError):
    """A replay refused to continue rather than guess."""

    code = "HISTORICAL_REPLAY_ERROR"


@dataclass(frozen=True)
class ReplayDecision:
    """One Stage-A decision plus its Stage-B entry reference."""

    #: The bar the decision was made on, canonically serialized.
    decision_key: str
    #: Decision instant: the moment ``C_k`` closed. Never inside the bar.
    decision_at: str
    direction: str
    signal_strength: int
    strategy_used: str
    #: ``NEXT_BAR_OPEN``: the key of the next genuine observed bar.
    entry_reference_key: str
    #: That bar's real open. Never ``C_k.close``.
    entry_reference_open: str
    #: Asserted closures skipped to reach it, for auditability.
    sessions_skipped: int


@dataclass(frozen=True)
class ReplayCheckpoint:
    """Deterministic identity for one replayed range.

    The minimum B5 needs to resume without re-deriving anything: what was
    replayed, from which sealed bytes, under which contract. The digest
    binds every field, so a different dataset, contract or range cannot
    collide with this one.
    """

    dataset_version: str
    dataset_component_version: str
    series_hash: str
    replay_contract_version: str
    entry_policy: str
    instrument: str
    timeframe: str
    first_decision_key: str
    last_decision_key: str
    decision_count: int

    def identity(self) -> dict[str, object]:
        return {
            "dataset_version": self.dataset_version,
            "dataset_component_version": self.dataset_component_version,
            "series_hash": self.series_hash,
            "replay_contract_version": self.replay_contract_version,
            "entry_policy": self.entry_policy,
            "instrument": self.instrument,
            "timeframe": self.timeframe,
            "first_decision_key": self.first_decision_key,
            "last_decision_key": self.last_decision_key,
            "decision_count": self.decision_count,
        }

    def digest(self) -> str:
        canonical = json.dumps(
            self.identity(), separators=(",", ":"), sort_keys=True
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True)
class ReplayResult:
    checkpoint: ReplayCheckpoint
    decisions: tuple[ReplayDecision, ...]

    def canonical_payload(self) -> dict[str, object]:
        return {
            "checkpoint": self.checkpoint.identity(),
            "checkpoint_digest": self.checkpoint.digest(),
            "decisions": [decision.__dict__ for decision in self.decisions],
        }

    def result_hash(self) -> str:
        canonical = json.dumps(
            self.canonical_payload(), separators=(",", ":"), sort_keys=True
        )
        return hashlib.sha256(canonical.encode()).hexdigest()


def _canonical_key(value: date | datetime) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return value.isoformat()


def _evidence(key: CrossAssetSeriesKey) -> CapabilityEvidence:
    """Provenance naming the sealed dataset, never a live preflight."""
    return CapabilityEvidence(
        provider=key.provider.value,
        instrument=key.instrument,
        data_kind=(
            DataKind.D1_CANDLES
            if key.timeframe == "D1"
            else DataKind.INTRADAY_CANDLES
        ),
        timeframe=key.timeframe,
        scope=EvidenceScope.SEALED_HISTORICAL_DATASET,
        verified_in="A10B3C",
    )


def _capability(key: CrossAssetSeriesKey) -> RuntimeCapability:
    return RuntimeCapability(
        data_shape=DataShape.OHLC,
        timeframe=key.timeframe,
        provider=key.provider.value,
        evidence=_evidence(key),
    )


def _observation(
    key: CrossAssetSeriesKey, bar: CrossAssetDatasetBar
) -> CrossAssetCandle | DailyOhlcBar:
    """Sealed dataset bar -> the DTO the accepted analyzer already accepts."""
    if key.timeframe == "D1":
        assert isinstance(bar.key, date) and not isinstance(bar.key, datetime)
        return DailyOhlcBar(
            provider=key.provider.value,
            instrument=key.instrument,
            session_date=bar.key,
            open=bar.open,
            high=bar.high,
            low=bar.low,
            close=bar.close,
            volume=None,
        )
    assert isinstance(bar.key, datetime)
    return CrossAssetCandle(
        provider=key.provider,
        instrument=key.instrument,
        asset_class=bar.asset_class.value,
        timeframe=key.timeframe,
        open_time=bar.key,
        open=bar.open,
        high=bar.high,
        low=bar.low,
        close=bar.close,
        volume=None,
        is_closed=True,
    )


def _decision_instant(key: CrossAssetSeriesKey, bar_key: date | datetime) -> datetime:
    """When ``C_k`` closed.

    A decision is taken at a bar's close, never during it. For D1 the
    session date carries no genuine instant, so the end of that UTC date is
    used as the decision boundary -- it is a replay clock, and no invented
    instant is ever written back into a bar.
    """
    if key.timeframe == "D1":
        assert isinstance(bar_key, date)
        return datetime(
            bar_key.year, bar_key.month, bar_key.day, tzinfo=UTC
        ) + timedelta(days=1)
    assert isinstance(bar_key, datetime)
    return bar_key + key.interval


def _next_expected_key(
    key: CrossAssetSeriesKey, current: date | datetime
) -> date | datetime:
    if key.timeframe == "D1":
        assert isinstance(current, date)
        return current + timedelta(days=1)
    assert isinstance(current, datetime)
    return current + key.interval


def _entry_reference(
    key: CrossAssetSeriesKey,
    decision_key: date | datetime,
    next_bar: CrossAssetDatasetBar | None,
) -> tuple[CrossAssetDatasetBar, int]:
    """Accepted ``NEXT_BAR_OPEN``: the next genuine observed bar.

    Walks the canonical grid forward from ``C_k``. An absent key is skipped
    only where the frozen session policy asserts a closure -- the same
    predicate the dataset used to record its gaps. An absent key the policy
    *expected* is a missing required reference bar and fails closed rather
    than being skipped or synthesized.
    """
    if next_bar is None:
        raise ReplayError(
            f"{key.instrument}/{key.timeframe}: no observed bar after "
            f"{_canonical_key(decision_key)}; the entry reference is unavailable"
        )
    skipped = 0
    candidate = _next_expected_key(key, decision_key)
    while candidate != next_bar.key:
        if candidate > next_bar.key:
            raise ReplayError(
                f"{key.instrument}/{key.timeframe}: next observed bar "
                f"{_canonical_key(next_bar.key)} is off the canonical grid"
            )
        if is_expected_session_key(key, candidate):
            raise ReplayError(
                f"{key.instrument}/{key.timeframe}: expected bar "
                f"{_canonical_key(candidate)} is missing, so the entry "
                "reference after "
                f"{_canonical_key(decision_key)} cannot be resolved"
            )
        skipped += 1
        candidate = _next_expected_key(key, candidate)
    return next_bar, skipped


def _stage_a(
    key: CrossAssetSeriesKey,
    capability: RuntimeCapability,
    observations: Sequence[CrossAssetCandle | DailyOhlcBar],
    decision_at: datetime,
) -> CrossAssetAnalysis:
    """The accepted analyzer, unchanged, at the historical decision instant.

    Nothing about indicators, signal scoring, risk levels or thresholds is
    reimplemented here. ``generated_at`` is ``C_k``'s close, so the sealed
    bar is current *as of the decision* and the accepted freshness rule
    passes on its own terms -- no threshold is relaxed for replay.
    """
    return analyze_cross_asset(
        instrument=key.instrument,
        capability=capability,
        style=_STYLE_BY_TIMEFRAME[key.timeframe],
        requested_strategy=StrategyFamily.AUTO,
        observations=observations,
        generated_at=decision_at,
    )


def replay_series(
    root: Path,
    key: CrossAssetSeriesKey,
    *,
    max_decisions: int | None = None,
) -> ReplayResult:
    """Replay one sealed series offline and return its decisions.

    ``key`` construction already rejects any cell outside the sealed
    A10B3C subset, so ineligible instruments and the excluded H4 cells
    cannot reach this function.
    """
    summary = verify_cross_asset_series(root, key)
    capability = _capability(key)
    bars = tuple(iter_cross_asset_series(root, key))
    if len(bars) < MINIMUM_OBSERVATIONS + 1:
        raise ReplayError(
            f"{key.instrument}/{key.timeframe}: replay needs at least "
            f"{MINIMUM_OBSERVATIONS + 1} sealed bars; found {len(bars)}"
        )

    observations = [_observation(key, bar) for bar in bars]
    decisions: list[ReplayDecision] = []
    # A decision needs `MINIMUM_OBSERVATIONS` history behind it and one
    # genuine observed bar ahead of it to carry the entry reference.
    for index in range(MINIMUM_OBSERVATIONS - 1, len(bars) - 1):
        decision_bar = bars[index]
        decision_at = _decision_instant(key, decision_bar.key)
        # Exactly the bars up to C_k. A later bar is not in scope, so it
        # cannot influence the decision.
        analysis = _stage_a(
            key, capability, observations[: index + 1], decision_at
        )
        reference, skipped = _entry_reference(
            key, decision_bar.key, bars[index + 1]
        )
        decisions.append(
            ReplayDecision(
                decision_key=_canonical_key(decision_bar.key),
                decision_at=decision_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                direction=analysis.direction.value,
                signal_strength=analysis.signal_strength,
                strategy_used=analysis.strategy_used.value,
                entry_reference_key=_canonical_key(reference.key),
                entry_reference_open=canonical_decimal(reference.open),
                sessions_skipped=skipped,
            )
        )
        if max_decisions is not None and len(decisions) >= max_decisions:
            break

    if not decisions:
        raise ReplayError(f"{key.instrument}/{key.timeframe}: no replayable decision")
    return ReplayResult(
        checkpoint=ReplayCheckpoint(
            dataset_version=PROPOSED_MULTI_MARKET_DATASET_VERSION,
            dataset_component_version=CROSS_ASSET_COMPONENT_VERSION,
            series_hash=summary.series_hash,
            replay_contract_version=REPLAY_CONTRACT_VERSION,
            entry_policy=ENTRY_POLICY,
            instrument=key.instrument,
            timeframe=key.timeframe,
            first_decision_key=decisions[0].decision_key,
            last_decision_key=decisions[-1].decision_key,
            decision_count=len(decisions),
        ),
        decisions=tuple(decisions),
    )


def stage_a_at(
    root: Path, key: CrossAssetSeriesKey, *, decision_index: int
) -> CrossAssetAnalysis:
    """Stage A for one bar, for parity and prefix-invariance proofs."""
    bars = tuple(iter_cross_asset_series(root, key))
    if not 0 <= decision_index < len(bars):
        raise ReplayError("decision_index is outside the sealed series")
    observations = [_observation(key, bar) for bar in bars[: decision_index + 1]]
    return _stage_a(
        key,
        _capability(key),
        observations,
        _decision_instant(key, bars[decision_index].key),
    )
