"""A10B4 offline deterministic replay core for sealed cross-asset series.

Decisions only. Nothing here scores, aggregates or judges: no win rate,
expectancy, Sharpe or PnL figure is computed anywhere in this module, and
none exists. A10B5 has not started.

Four properties are load-bearing.

**Stage A and Stage B are causally separate.** Risk levels are derived
from an entry price, and under ``NEXT_BAR_OPEN`` that price is unknown
until the next bar opens. Stage A therefore stops at direction and
strength (``cross_asset_signal_decision``, the accepted pre-risk half),
and Stage B applies the accepted ``cross_asset_risk_levels`` to the
reference bar's open. Neither half is reimplemented here.

**No lookahead.** Stage A sees a rolling window ending at ``C_k``. Stage B
sees exactly one bar ahead, and only its open.

**Bounded memory.** The series is streamed: only ``_ROLLING_HISTORY`` bars
are retained, with one bar of lookahead. No whole-series materialization
and no growing prefix copies.

**Identity is sealed evidence, not a label.** A production replay binds
the verified v0.2 composite manifest hash; a fixture declares itself a
fixture and cannot claim the production dataset version.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import deque
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.backtest.canonical import canonical_decimal
from app.cross_asset.capability import CapabilityEvidence, DataKind
from app.cross_asset.domain import CANONICAL_INSTRUMENTS
from app.cross_asset.providers import CrossAssetCandle
from app.cross_asset.quotes import DailyOhlcBar
from app.cross_asset.runtime import (
    ANALYSIS_VERSION,
    FEATURE_VERSION,
    MINIMUM_OBSERVATIONS,
    RISK_VERSION,
    CrossAssetSignalDecision,
    DataShape,
    RuntimeCapability,
    cross_asset_risk_levels,
    cross_asset_signal_decision,
)
from app.multi_strategy.domain import StrategyFamily
from app.signals.models import Direction
from app.trading_modes.domain import TradingStyle

from .cross_asset_dataset import (
    CROSS_ASSET_COMPONENT_VERSION,
    SESSION_POLICY_VERSION,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    is_expected_session_key,
    iter_cross_asset_series,
    verify_composite_manifest,
    verify_cross_asset_series,
)
from .errors import HistoricalEvaluationError
from .multimarket import (
    ACCEPTED_CRYPTO_DATASET_HASH,
    PROPOSED_MULTI_MARKET_DATASET_VERSION,
)

__all__ = [
    "ENTRY_POLICY",
    "REPLAY_CONTRACT_VERSION",
    "ReplayDatasetIdentity",
    "ReplayDecision",
    "ReplayError",
    "ReplayShard",
    "ReplayShardResult",
    "fixture_dataset_identity",
    "replay_year_shard",
    "sealed_dataset_identity",
    "stage_a",
    "stage_b",
]

REPLAY_CONTRACT_VERSION = "a10b4-multi-market-replay-core-v0.1"

#: The accepted entry policy, restated rather than imported. Phase 7 names
#: the same policy in its own config, but A10 must not depend on Phase 7
#: internals -- a boundary ``test_a10_never_depends_on_phase7_internals``
#: enforces -- so the name is owned here and the semantics live in
#: ``_entry_reference``.
ENTRY_POLICY = "NEXT_BAR_OPEN"

#: Bars retained while streaming. The analysis policy requires at least
#: ``MINIMUM_OBSERVATIONS`` and its deepest lookback is ``ma50``, so this
#: window yields features identical to the full prefix while staying O(1)
#: in series length. ``test_bounded_window_matches_the_full_prefix`` proves
#: that equality rather than assuming it.
_ROLLING_HISTORY = MINIMUM_OBSERVATIONS

_STYLE_BY_TIMEFRAME = {
    "M1": TradingStyle.SCALPING,
    "M5": TradingStyle.SCALPING,
    "M15": TradingStyle.DAY_TRADE,
    "M30": TradingStyle.DAY_TRADE,
    "H1": TradingStyle.DAY_TRADE,
    "D1": TradingStyle.SWING,
}

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_FIXTURE_VERSION_PREFIX = "historical-replay-fixture/"


class ReplayError(HistoricalEvaluationError):
    """A replay refused to continue rather than guess."""

    code = "HISTORICAL_REPLAY_ERROR"


@dataclass(frozen=True)
class ReplayDatasetIdentity:
    """Which sealed bytes a replay is entitled to claim.

    The production version is reachable only with a real 64-hex composite
    hash, which only manifest verification produces. Anything else must
    declare itself a fixture, so arbitrary COMPLETE bytes cannot be
    labelled ``historical-dataset-v0.2``.
    """

    dataset_version: str
    composite_hash: str
    session_policy_version: str

    def __post_init__(self) -> None:
        production = self.dataset_version == PROPOSED_MULTI_MARKET_DATASET_VERSION
        if production and not _SHA256.match(self.composite_hash):
            raise ReplayError(
                "the production dataset version requires a verified composite hash"
            )
        if not production and not self.dataset_version.startswith(
            _FIXTURE_VERSION_PREFIX
        ):
            raise ReplayError(
                "a non-production replay identity must declare itself a fixture"
            )
        if self.session_policy_version != SESSION_POLICY_VERSION:
            raise ReplayError("session policy version does not match the dataset")


def sealed_dataset_identity(root: Path) -> ReplayDatasetIdentity:
    """Verify the v0.2 composite manifest and bind its hash. Provider-free."""
    manifest = verify_composite_manifest(
        root, crypto_dataset_hash=ACCEPTED_CRYPTO_DATASET_HASH
    )
    composite_hash = manifest.get("composite_hash")
    if not isinstance(composite_hash, str):
        raise ReplayError("verified manifest carries no composite hash")
    return ReplayDatasetIdentity(
        dataset_version=PROPOSED_MULTI_MARKET_DATASET_VERSION,
        composite_hash=composite_hash,
        session_policy_version=SESSION_POLICY_VERSION,
    )


def fixture_dataset_identity(label: str) -> ReplayDatasetIdentity:
    """A deliberately non-production identity for tiny fixtures."""
    if not label.strip():
        raise ReplayError("a fixture identity needs a label")
    return ReplayDatasetIdentity(
        dataset_version=f"{_FIXTURE_VERSION_PREFIX}{label.strip()}",
        composite_hash=f"fixture:{label.strip()}",
        session_policy_version=SESSION_POLICY_VERSION,
    )


@dataclass(frozen=True)
class ReplayShard:
    """The frozen B4 shard identity: one cell, one UTC calendar year."""

    composite_hash: str
    instrument: str
    timeframe: str
    year: int

    def canonical_id(self) -> str:
        return f"{self.composite_hash}/{self.instrument}/{self.timeframe}/{self.year}"


@dataclass(frozen=True)
class ReplayDecision:
    """One Stage-A decision and the Stage-B levels built on its reference."""

    decision_key: str
    #: The moment ``C_k`` closed. Never inside the bar.
    decision_at: str
    #: Stage A, before any risk geometry exists.
    direction: str
    signal_strength: int
    strategy_used: str
    market_state: str
    #: Stage B: the next genuine observed bar and its real open.
    entry_reference_key: str
    entry_reference_open: str
    sessions_skipped: int
    #: Risk geometry from the reference open, never from ``C_k.close``.
    entry: str | None
    stop_loss: str | None
    take_profit: str | None
    #: Stage A's direction after Stage B's geometry check, which may demote
    #: a directional signal exactly as the live analyzer does.
    resolved_direction: str
    resolved_signal_strength: int


@dataclass(frozen=True)
class ReplayShardResult:
    shard: ReplayShard
    identity: ReplayDatasetIdentity
    series_hash: str
    decisions: tuple[ReplayDecision, ...]

    def content_identity(self) -> dict[str, object]:
        """Everything needed to reproduce this shard, and nothing else."""
        return {
            "shard_id": self.shard.canonical_id(),
            "dataset_version": self.identity.dataset_version,
            "composite_hash": self.identity.composite_hash,
            "series_hash": self.series_hash,
            "session_policy_version": self.identity.session_policy_version,
            "replay_contract_version": REPLAY_CONTRACT_VERSION,
            "entry_policy": ENTRY_POLICY,
            "analysis_version": ANALYSIS_VERSION,
            "feature_version": FEATURE_VERSION,
            "risk_version": RISK_VERSION,
            "dataset_component_version": CROSS_ASSET_COMPONENT_VERSION,
            "decision_count": len(self.decisions),
            "first_decision_key": self.decisions[0].decision_key,
            "last_decision_key": self.decisions[-1].decision_key,
        }

    def checkpoint_digest(self) -> str:
        return _sha256_json(self.content_identity())

    def canonical_payload(self) -> dict[str, object]:
        return {
            "checkpoint": self.content_identity(),
            "checkpoint_digest": self.checkpoint_digest(),
            "decisions": [decision.__dict__ for decision in self.decisions],
        }

    def result_hash(self) -> str:
        return _sha256_json(self.canonical_payload())


def _sha256_json(payload: dict[str, object]) -> str:
    canonical = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _canonical_key(value: date | datetime) -> str:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    return value.isoformat()


def _capability(key: CrossAssetSeriesKey) -> RuntimeCapability:
    """Describes the sealed series, not a live capability.

    It exists only to satisfy the analyzer's own identity validation.
    ``CrossAssetSignalDecision`` has no ``capability_provenance`` field, so
    this object never reaches a replay output or a serialized API response
    -- which is why replay needs no new ``EvidenceScope`` member. Dataset
    provenance is carried by ``ReplayShardResult.content_identity``
    instead.
    """
    return RuntimeCapability(
        data_shape=DataShape.OHLC,
        timeframe=key.timeframe,
        provider=key.provider.value,
        evidence=CapabilityEvidence(
            provider=key.provider.value,
            instrument=key.instrument,
            data_kind=(
                DataKind.D1_CANDLES
                if key.timeframe == "D1"
                else DataKind.INTRADAY_CANDLES
            ),
            timeframe=key.timeframe,
            verified_in="A10B3C",
        ),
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
    the decision boundary -- a replay clock only; no invented instant is
    ever written back into a bar.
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
    next_bar: CrossAssetDatasetBar,
) -> int:
    """Validate ``NEXT_BAR_OPEN`` and count the closures skipped to reach it.

    Walks the canonical grid forward from ``C_k``. An absent key is skipped
    only where the frozen session policy asserts a closure -- the same
    predicate the dataset used to record its gaps. An absent key the policy
    *expected* is missing data and fails closed rather than being skipped
    or synthesized.
    """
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
                f"reference after {_canonical_key(decision_key)} cannot be resolved"
            )
        skipped += 1
        candidate = _next_expected_key(key, candidate)
    return skipped


def stage_a(
    key: CrossAssetSeriesKey,
    window: Sequence[CrossAssetCandle | DailyOhlcBar],
    decision_at: datetime,
) -> CrossAssetSignalDecision:
    """The accepted pre-risk half, unchanged, at the historical instant.

    ``generated_at`` is ``C_k``'s close, so the sealed bar is current as of
    the decision and the accepted freshness rule passes on its own terms --
    no threshold is relaxed for replay. No risk geometry is produced.
    """
    return cross_asset_signal_decision(
        instrument=key.instrument,
        capability=_capability(key),
        style=_STYLE_BY_TIMEFRAME[key.timeframe],
        requested_strategy=StrategyFamily.AUTO,
        observations=window,
        generated_at=decision_at,
    )


def stage_b(
    key: CrossAssetSeriesKey,
    decision: CrossAssetSignalDecision,
    reference_open: Decimal,
) -> tuple[Direction, int, tuple[Decimal | None, Decimal | None, Decimal | None]]:
    """The accepted risk policy applied to the ``NEXT_BAR_OPEN`` entry.

    ``cross_asset_risk_levels`` is the live formula, called with the
    reference bar's open in place of the latest close. The demotion rule is
    the live one: unusable geometry means ``NO_TRADE``.
    """
    levels = cross_asset_risk_levels(
        direction=decision.direction,
        entry=reference_open,
        features=decision.features,
        asset_class=CANONICAL_INSTRUMENTS[key.instrument].asset_class,
        data_shape=DataShape.OHLC,
    )
    resolved = decision.direction
    strength = decision.signal_strength
    if resolved is not Direction.NO_TRADE and levels[0] is None:
        resolved = Direction.NO_TRADE
        strength = 0
    return resolved, strength, levels


def _replay_decisions(
    key: CrossAssetSeriesKey, bars: Iterable[CrossAssetDatasetBar], *, year: int
) -> Iterator[ReplayDecision]:
    """Stream the series, emitting one decision per in-year closed bar.

    Exactly ``_ROLLING_HISTORY`` observations are retained and one bar of
    lookahead is held, so memory is independent of series length.
    """
    window: deque[CrossAssetCandle | DailyOhlcBar] = deque(maxlen=_ROLLING_HISTORY)
    pending: CrossAssetDatasetBar | None = None

    for bar in bars:
        if pending is not None:
            # Append C_k *before* deciding: Stage A's window must end at the
            # decision bar, and `bar` is lookahead that never enters it.
            window.append(_observation(key, pending))
            if len(window) == _ROLLING_HISTORY and pending.key.year == year:
                decision_at = _decision_instant(key, pending.key)
                decided = stage_a(key, tuple(window), decision_at)
                skipped = _entry_reference(key, pending.key, bar)
                resolved, strength, levels = stage_b(key, decided, bar.open)
                yield ReplayDecision(
                    decision_key=_canonical_key(pending.key),
                    decision_at=decision_at.strftime("%Y-%m-%dT%H:%M:%S.%fZ"),
                    direction=decided.direction.value,
                    signal_strength=decided.signal_strength,
                    strategy_used=decided.strategy_used.value,
                    market_state=decided.market_state.value,
                    entry_reference_key=_canonical_key(bar.key),
                    entry_reference_open=canonical_decimal(bar.open),
                    sessions_skipped=skipped,
                    entry=_optional_decimal(levels[0]),
                    stop_loss=_optional_decimal(levels[1]),
                    take_profit=_optional_decimal(levels[2]),
                    resolved_direction=resolved.value,
                    resolved_signal_strength=strength,
                )
        pending = bar


def _optional_decimal(value: Decimal | None) -> str | None:
    return None if value is None else canonical_decimal(value)


def replay_year_shard(
    root: Path,
    key: CrossAssetSeriesKey,
    *,
    identity: ReplayDatasetIdentity,
    year: int,
) -> ReplayShardResult:
    """Replay one sealed cell for one UTC calendar year, offline.

    ``key`` construction already rejects every cell outside the sealed
    A10B3C subset, so ineligible instruments and the excluded H4 cells
    cannot reach this function. A production ``identity`` can only come
    from ``sealed_dataset_identity``.
    """
    summary = verify_cross_asset_series(root, key)
    decisions = tuple(
        _replay_decisions(key, iter_cross_asset_series(root, key), year=year)
    )
    if not decisions:
        raise ReplayError(
            f"{key.instrument}/{key.timeframe}: no replayable decision in {year}"
        )
    return ReplayShardResult(
        shard=ReplayShard(
            composite_hash=identity.composite_hash,
            instrument=key.instrument,
            timeframe=key.timeframe,
            year=year,
        ),
        identity=identity,
        series_hash=summary.series_hash,
        decisions=decisions,
    )
