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
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType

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
    validate_compatibility,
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
    write_json_atomic,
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
    "ReplaySelection",
    "ReplayShard",
    "ReplayShardResult",
    "completed_shard_digest",
    "default_selection",
    "fixture_dataset_identity",
    "iter_shard_decisions",
    "replay_year_shard",
    "sealed_dataset_identity",
    "shard_checkpoint_path",
    "stage_a",
    "stage_b",
]

REPLAY_CONTRACT_VERSION = "a10b4-multi-market-replay-core-v0.1"

#: What a shard's content identity carries beyond its reproducibility
#: inputs: the results of actually streaming it.
_STREAMED_FIELDS = frozenset(
    {"decision_count", "first_decision_key", "last_decision_key", "decisions_hash"}
)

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

_DEFAULT_STYLE_BY_TIMEFRAME = {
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


#: Only ``sealed_dataset_identity`` holds this, so a production identity
#: cannot be built from caller-supplied strings.
_SEALED_ORIGIN = object()


@dataclass(frozen=True)
class ReplayDatasetIdentity:
    """Which sealed bytes a replay is entitled to claim.

    A 64-hex string is not evidence -- anyone can type one. A production
    identity is therefore constructible only by ``sealed_dataset_identity``,
    which verifies the composite manifest for a specific root, and it
    carries that manifest's per-series hashes. ``replay_year_shard`` then
    checks the series it actually read against the recorded entry, so an
    identity verified against one root cannot be reused against another.
    """

    dataset_version: str
    composite_hash: str
    session_policy_version: str
    #: ``"INSTRUMENT/TIMEFRAME" -> series_hash`` from the verified manifest.
    #: Empty for a fixture, which makes no production claim.
    series_hashes: Mapping[str, str] = field(default_factory=dict)
    #: The root this identity was verified against. **Operational context,
    #: never dataset identity** -- it is excluded from every canonical hash
    #: so no absolute path can leak into a checkpoint digest. It exists so
    #: a once-per-run verification covers every shard of that run without
    #: re-verifying all 31 series per shard.
    verified_root: Path | None = None
    origin: object = None

    def __post_init__(self) -> None:
        production = self.dataset_version == PROPOSED_MULTI_MARKET_DATASET_VERSION
        if production and self.origin is not _SEALED_ORIGIN:
            raise ReplayError(
                "a production replay identity can only come from "
                "sealed_dataset_identity(); a composite hash is not evidence "
                "on its own"
            )
        if production and self.verified_root is None:
            raise ReplayError("a production identity must record its verified root")
        if production and not _SHA256.match(self.composite_hash):
            raise ReplayError(
                "the production dataset version requires a verified composite hash"
            )
        if not production:
            if self.origin is _SEALED_ORIGIN:
                raise ReplayError("a fixture identity cannot claim sealed origin")
            if self.verified_root is not None:
                raise ReplayError("a fixture identity has no verified root")
            if not self.dataset_version.startswith(_FIXTURE_VERSION_PREFIX):
                raise ReplayError(
                    "a non-production replay identity must declare itself a fixture"
                )
        if self.session_policy_version != SESSION_POLICY_VERSION:
            raise ReplayError("session policy version does not match the dataset")
        object.__setattr__(
            self, "series_hashes", MappingProxyType(dict(self.series_hashes))
        )

    @property
    def is_production(self) -> bool:
        return self.dataset_version == PROPOSED_MULTI_MARKET_DATASET_VERSION

    def series_hash_for(self, key: CrossAssetSeriesKey) -> str | None:
        return self.series_hashes.get(f"{key.instrument}/{key.timeframe}")


def sealed_dataset_identity(root: Path) -> ReplayDatasetIdentity:
    """Verify the v0.2 composite manifest for ``root`` and bind it.

    Provider-free, and the only route to a production identity. The
    manifest's own per-series hashes are carried so a later replay can
    prove it read the same bytes this verification covered.
    """
    manifest = verify_composite_manifest(
        root, crypto_dataset_hash=ACCEPTED_CRYPTO_DATASET_HASH
    )
    composite_hash = manifest.get("composite_hash")
    if not isinstance(composite_hash, str):
        raise ReplayError("verified manifest carries no composite hash")
    series = manifest.get("series")
    if not isinstance(series, list):
        raise ReplayError("verified manifest carries no series list")
    hashes = {
        f"{entry['instrument']}/{entry['timeframe']}": entry["series_hash"]
        for entry in series
        if isinstance(entry, dict)
    }
    return ReplayDatasetIdentity(
        dataset_version=PROPOSED_MULTI_MARKET_DATASET_VERSION,
        composite_hash=composite_hash,
        session_policy_version=SESSION_POLICY_VERSION,
        series_hashes=hashes,
        verified_root=root.resolve(),
        origin=_SEALED_ORIGIN,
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
class ReplaySelection:
    """The Stage-A selection inputs, recorded rather than assumed.

    Freezing a timeframe-to-style mapping inside the replay core would
    make results irreproducible from their own identity: two shards with
    the same key could have been produced under different styles. The
    selection is therefore explicit, validated through the accepted
    cross-asset compatibility rules, and bound into the content identity.
    """

    style: TradingStyle
    requested_strategy: StrategyFamily

    def validate_for(self, key: CrossAssetSeriesKey) -> None:
        validate_compatibility(
            capability=_capability(key),
            style=self.style,
            strategy=self.requested_strategy,
        )

    def identity(self) -> dict[str, str]:
        return {
            "style": self.style.value,
            "requested_strategy": self.requested_strategy.value,
        }


def default_selection(key: CrossAssetSeriesKey) -> ReplaySelection:
    """A compatible default for ``key``, chosen by the accepted rules.

    A convenience, not a hidden policy: whatever it returns is recorded in
    the shard identity like any other selection.
    """
    selection = ReplaySelection(
        style=_DEFAULT_STYLE_BY_TIMEFRAME[key.timeframe],
        requested_strategy=StrategyFamily.AUTO,
    )
    selection.validate_for(key)
    return selection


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
    """A sealed shard's identity and digests. **Holds no decisions.**

    Retaining a production year's decisions is the thing this exists to
    avoid, so the stream is folded into a running digest and a count. The
    decisions themselves are available from ``iter_shard_decisions`` to a
    caller that wants them, which in B4 is only a test.
    """

    shard: ReplayShard
    identity: ReplayDatasetIdentity
    selection: ReplaySelection
    series_hash: str
    decision_count: int
    first_decision_key: str
    last_decision_key: str
    #: Running sha256 over the canonical decision stream, in order.
    decisions_hash: str

    def reproducibility_inputs(self) -> dict[str, object]:
        """What a rerun would have to match to produce the same decisions.

        Everything the replay *consumed*, and none of what it produced --
        which is exactly the comparison resume needs, because the outputs
        are unknown until the stream has run. The verified root is
        deliberately absent: it is operational context, not dataset
        identity, so no absolute path ever enters a canonical hash.
        """
        return _reproducibility_inputs(
            self.shard, self.identity, self.selection, self.series_hash
        )

    def content_identity(self) -> dict[str, object]:
        """Everything needed to reproduce this shard, and nothing else."""
        return {
            **self.reproducibility_inputs(),
            "decision_count": self.decision_count,
            "first_decision_key": self.first_decision_key,
            "last_decision_key": self.last_decision_key,
            "decisions_hash": self.decisions_hash,
        }

    def checkpoint_digest(self) -> str:
        return _sha256_json(self.content_identity())

    def as_checkpoint(self) -> dict[str, object]:
        return {
            "status": "COMPLETE",
            "content_identity": self.content_identity(),
            "checkpoint_digest": self.checkpoint_digest(),
        }


def _reproducibility_inputs(
    shard: ReplayShard,
    identity: ReplayDatasetIdentity,
    selection: ReplaySelection,
    series_hash: str,
) -> dict[str, object]:
    """Built without a result, so resume can compare before streaming."""
    return {
        "shard_id": shard.canonical_id(),
        "dataset_version": identity.dataset_version,
        "composite_hash": identity.composite_hash,
        "series_hash": series_hash,
        "session_policy_version": identity.session_policy_version,
        "replay_contract_version": REPLAY_CONTRACT_VERSION,
        "entry_policy": ENTRY_POLICY,
        "analysis_version": ANALYSIS_VERSION,
        "feature_version": FEATURE_VERSION,
        "risk_version": RISK_VERSION,
        "dataset_component_version": CROSS_ASSET_COMPONENT_VERSION,
        "selection": selection.identity(),
    }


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
    provenance is carried by ``ReplayShardResult.content_identity``.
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
    selection: ReplaySelection,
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
        style=selection.style,
        requested_strategy=selection.requested_strategy,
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


def _optional_decimal(value: Decimal | None) -> str | None:
    return None if value is None else canonical_decimal(value)


def iter_shard_decisions(
    key: CrossAssetSeriesKey,
    bars: Iterable[CrossAssetDatasetBar],
    *,
    selection: ReplaySelection,
    year: int,
) -> Iterator[ReplayDecision]:
    """Stream one decision per in-year closed bar.

    Exactly ``_ROLLING_HISTORY`` observations are retained and one bar of
    lookahead is held, so memory is independent of series length. The
    caller decides whether to keep any decision; ``replay_year_shard``
    does not.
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
                decided = stage_a(key, selection, tuple(window), decision_at)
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


def shard_checkpoint_path(checkpoint_root: Path, shard: ReplayShard) -> Path:
    """One file per shard, named by the frozen shard key."""
    return (
        checkpoint_root
        / shard.instrument
        / shard.timeframe
        / f"{shard.year}.checkpoint.json"
    )


def _bind_series(
    root: Path, key: CrossAssetSeriesKey, identity: ReplayDatasetIdentity
) -> str:
    """Verify the series and prove it is the one the identity covers.

    This is what stops an identity verified against one root from being
    replayed against another: the series hash read here must equal the
    manifest entry recorded when the identity was created.
    """
    if identity.is_production and root.resolve() != identity.verified_root:
        # Two datasets can share one series byte for byte while their other
        # series, and so their composite identity, differ. A matching series
        # hash is therefore not enough: the identity is only valid for the
        # root whose manifest was verified when it was created.
        raise ReplayError(
            "this production identity was verified against a different dataset "
            "root; re-verify with sealed_dataset_identity() for this root"
        )
    summary = verify_cross_asset_series(root, key)
    expected = identity.series_hash_for(key)
    if identity.is_production:
        if expected is None:
            raise ReplayError(
                f"{key.instrument}/{key.timeframe} is not covered by the "
                "verified manifest this identity came from"
            )
        if expected != summary.series_hash:
            raise ReplayError(
                f"{key.instrument}/{key.timeframe}: series hash does not match "
                "the verified manifest; this identity belongs to a different dataset"
            )
    return summary.series_hash


def replay_year_shard(
    root: Path,
    key: CrossAssetSeriesKey,
    *,
    identity: ReplayDatasetIdentity,
    selection: ReplaySelection,
    year: int,
    checkpoint_root: Path | None = None,
) -> ReplayShardResult:
    """Replay one sealed cell for one UTC calendar year, offline.

    Streams the decisions and folds them into a running digest, so a
    production year is never materialized. ``key`` construction already
    rejects every cell outside the sealed A10B3C subset.

    With ``checkpoint_root`` the completed shard is sealed atomically, and
    an existing exact checkpoint is verified and reused instead of
    recomputed. An interruption leaves no checkpoint, so partial work can
    never read as complete.
    """
    selection.validate_for(key)
    series_hash = _bind_series(root, key, identity)
    shard = ReplayShard(
        composite_hash=identity.composite_hash,
        instrument=key.instrument,
        timeframe=key.timeframe,
        year=year,
    )

    if checkpoint_root is not None:
        resumed = _resume(
            checkpoint_root, shard, identity, selection, series_hash
        )
        if resumed is not None:
            return resumed

    digest = hashlib.sha256(f"{REPLAY_CONTRACT_VERSION}\n".encode())
    count = 0
    first_key: str | None = None
    last_key: str | None = None
    for decision in iter_shard_decisions(
        key,
        iter_cross_asset_series(root, key),
        selection=selection,
        year=year,
    ):
        digest.update(
            json.dumps(
                decision.__dict__, separators=(",", ":"), sort_keys=True
            ).encode()
        )
        digest.update(b"\n")
        count += 1
        first_key = first_key or decision.decision_key
        last_key = decision.decision_key

    if count == 0 or first_key is None or last_key is None:
        raise ReplayError(
            f"{key.instrument}/{key.timeframe}: no replayable decision in {year}"
        )

    result = ReplayShardResult(
        shard=shard,
        identity=identity,
        selection=selection,
        series_hash=series_hash,
        decision_count=count,
        first_decision_key=first_key,
        last_decision_key=last_key,
        decisions_hash=digest.hexdigest(),
    )
    if checkpoint_root is not None:
        write_json_atomic(
            shard_checkpoint_path(checkpoint_root, shard), result.as_checkpoint()
        )
    return result


def _load_completed_content(
    checkpoint_root: Path, shard: ReplayShard
) -> dict[str, object] | None:
    """The stored content identity of an exactly-matching completed shard.

    Anything absent, unparseable, not ``COMPLETE``, filed under another
    shard id, or whose recorded digest disagrees with its own content is
    treated as absent -- so an interrupted or edited checkpoint can never
    read as complete.
    """
    path = shard_checkpoint_path(checkpoint_root, shard)
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(stored, dict) or stored.get("status") != "COMPLETE":
        return None
    content = stored.get("content_identity")
    digest = stored.get("checkpoint_digest")
    if not isinstance(content, dict) or not isinstance(digest, str):
        return None
    if content.get("shard_id") != shard.canonical_id():
        return None
    if _sha256_json(content) != digest:
        return None
    return content


def _resume(
    checkpoint_root: Path,
    shard: ReplayShard,
    identity: ReplayDatasetIdentity,
    selection: ReplaySelection,
    series_hash: str,
) -> ReplayShardResult | None:
    """Reuse a completed shard, or ``None`` to replay it.

    The shard key alone is not enough: two selections share one key, so
    every reproducibility input must match before the stored decisions can
    be trusted. On a match the result is reconstructed from the checkpoint
    and **Stage A is never called**.
    """
    content = _load_completed_content(checkpoint_root, shard)
    if content is None:
        return None
    expected = _reproducibility_inputs(shard, identity, selection, series_hash)
    # Exactly the inputs plus the streamed outputs -- an unexpected or
    # absent field means this checkpoint was not written by this contract.
    if set(content) != set(expected) | _STREAMED_FIELDS:
        return None
    # Every reproducibility input must match. The shard key alone cannot
    # gate this: two selections share one key.
    if {key: content[key] for key in expected} != expected:
        return None
    try:
        return ReplayShardResult(
            shard=shard,
            identity=identity,
            selection=selection,
            series_hash=series_hash,
            decision_count=int(content["decision_count"]),
            first_decision_key=str(content["first_decision_key"]),
            last_decision_key=str(content["last_decision_key"]),
            decisions_hash=str(content["decisions_hash"]),
        )
    except (TypeError, ValueError):
        return None


def completed_shard_digest(
    checkpoint_root: Path, shard: ReplayShard
) -> str | None:
    """The sealed digest for an exactly-matching completed shard, else None."""
    content = _load_completed_content(checkpoint_root, shard)
    return None if content is None else _sha256_json(content)
