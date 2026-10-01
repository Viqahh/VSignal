"""A10B4 replay core: causal split, sealed identity, bounded memory, shards.

Every test runs against a tiny fixture in ``tmp_path`` under a fixture
dataset identity. No provider, network or LLM call is made, and no
performance figure is computed -- A10B5 has not started.
"""

from __future__ import annotations

import hashlib
import json
from collections import deque
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.backtest.canonical import canonical_decimal
from app.cross_asset.runtime import MINIMUM_OBSERVATIONS, analyze_cross_asset
from app.historical_evaluation.cross_asset_dataset import (
    CROSS_ASSET_SERIES_KEYS,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    CrossAssetSeriesState,
    append_cross_asset_page,
    complete_cross_asset_series,
    is_expected_session_key,
    series_paths,
    write_cross_asset_state,
)
from app.historical_evaluation.errors import PersistedDatasetError
from app.historical_evaluation.replay import (
    _SEALED_ORIGIN,
    ENTRY_POLICY,
    REFERENCE_AVAILABLE,
    REFERENCE_ENTRY_UNAVAILABLE,
    REPLAY_CONTRACT_VERSION,
    ReplayDatasetIdentity,
    ReplayDecision,
    ReplayError,
    ReplaySelection,
    ReplayShard,
    _capability,
    _decision_instant,
    _observation,
    completed_shard_digest,
    default_selection,
    fixture_dataset_identity,
    iter_shard_decisions,
    replay_year_shard,
    sealed_dataset_identity,
    shard_checkpoint_path,
    stage_a,
    stage_b,
)
from app.multi_strategy.domain import StrategyFamily
from app.trading_modes.domain import TradingStyle

_EURUSD_D1 = CrossAssetSeriesKey("EURUSD", "D1")
_SPX_D1 = CrossAssetSeriesKey("SPX", "D1")
_EURUSD_H1 = CrossAssetSeriesKey("EURUSD", "H1")

_IDENTITY = fixture_dataset_identity("a10b4-core")
_SELECTION = default_selection(_EURUSD_D1)
_H1_SELECTION = default_selection(_EURUSD_H1)
_SPX_SELECTION = default_selection(_SPX_D1)
#: One decision needs 60 bars of history and one bar ahead of it.
_TINY_COUNT = MINIMUM_OBSERVATIONS + 5
_YEAR = 2022


def _bar(
    key: CrossAssetSeriesKey,
    observation: date | datetime,
    *,
    close: str = "101",
    open_: str | None = None,
) -> CrossAssetDatasetBar:
    """One coherent bar around ``close``, so a drifting level stays valid."""
    level = Decimal(close)
    opening = Decimal(open_) if open_ is not None else level - Decimal("1")
    return CrossAssetDatasetBar(
        provider=key.provider,
        instrument=key.instrument,
        asset_class=key.asset_class,
        timeframe=key.timeframe,
        key=observation,
        open=opening,
        high=max(opening, level) + Decimal("1"),
        low=min(opening, level) - Decimal("1"),
        close=level,
        volume=None,
    )


def _persist(
    root: Path, key: CrossAssetSeriesKey, bars: list[CrossAssetDatasetBar]
) -> None:
    paths = series_paths(root, key)
    state = CrossAssetSeriesState(
        key.instrument, key.timeframe, "IN_PROGRESS", "COMPLETE", 0, 0, 0, None
    )
    write_cross_asset_state(paths, state)
    state = append_cross_asset_page(paths, bars, state, next_window_start="COMPLETE")
    complete_cross_asset_series(paths, state)


def _fx_daily(count: int = _TINY_COUNT) -> list[CrossAssetDatasetBar]:
    """Consecutive calendar dates: FX D1 expects every date in the window."""
    start = date(2022, 1, 3)
    return [
        _bar(_EURUSD_D1, start + timedelta(days=index), close=str(100 + index))
        for index in range(count)
    ]


def _fx_hourly(count: int = _TINY_COUNT) -> list[CrossAssetDatasetBar]:
    start = datetime(2022, 1, 3, tzinfo=UTC)
    return [
        _bar(_EURUSD_H1, start + timedelta(hours=index), close=str(100 + index))
        for index in range(count)
    ]


def _index_daily(count: int = _TINY_COUNT) -> list[CrossAssetDatasetBar]:
    """Sessions from the dataset's own frozen calendar, not a second list."""
    current = date(2022, 1, 3)
    bars: list[CrossAssetDatasetBar] = []
    while len(bars) < count:
        if is_expected_session_key(_SPX_D1, current):
            bars.append(_bar(_SPX_D1, current, close=str(4000 + len(bars))))
        current += timedelta(days=1)
    return bars


def _rolling_window(
    bars: list[CrossAssetDatasetBar], key: CrossAssetSeriesKey, index: int
) -> tuple:
    """The exact rolling window the streaming replay holds at ``index``."""
    held: deque = deque(maxlen=MINIMUM_OBSERVATIONS)
    for bar in bars[: index + 1]:
        held.append(_observation(key, bar))
    return tuple(held)


def _selection_for(key: CrossAssetSeriesKey) -> ReplaySelection:
    return default_selection(key)


def _decisions(
    root: Path, key: CrossAssetSeriesKey, year: int = _YEAR
) -> list:
    """Materialize the stream. Test-only: the shard path never does this."""
    from app.historical_evaluation.cross_asset_dataset import iter_cross_asset_series

    return list(
        iter_shard_decisions(
            key,
            iter_cross_asset_series(root, key),
            selection=_selection_for(key),
            year=year,
        )
    )


def _first(root: Path, key: CrossAssetSeriesKey, year: int = _YEAR):
    return _decisions(root, key, year)[0]


# -- Stage-A / Stage-B causal split ---------------------------------------


def test_live_analyzer_behaviour_is_unchanged() -> None:
    """The extraction is a refactor: the live composition still agrees.

    Stage A plus the live risk half must reproduce `analyze_cross_asset`
    field for field, which is what makes the split safe to ship.
    """
    bars = _fx_daily()
    index = MINIMUM_OBSERVATIONS - 1
    observations = [_observation(_EURUSD_D1, bar) for bar in bars[: index + 1]]
    decision_at = _decision_instant(_EURUSD_D1, bars[index].key)

    live = analyze_cross_asset(
        instrument="EURUSD",
        capability=_capability(_EURUSD_D1),
        style="SWING",
        requested_strategy="AUTO",
        observations=observations,
        generated_at=decision_at,
    )
    decided = stage_a(_EURUSD_D1, _SELECTION, observations, decision_at)

    assert decided.strategy_used == live.strategy_used
    assert decided.strategy_requested == live.strategy_requested
    assert decided.style == live.style
    assert decided.market_state == live.market_state
    assert decided.indicators == live.indicators
    assert decided.latest_observation == live.latest_observation
    assert decided.data_semantics == live.data_semantics
    # The live path resolves direction *after* risk geometry, so the two
    # agree once the same geometry check is applied to the same entry.
    resolved, strength, levels = stage_b(
        _EURUSD_D1, decided, observations[-1].close
    )
    assert resolved == live.direction
    assert strength == live.signal_strength
    assert levels[0] == live.entry
    assert levels[1] == live.stop_loss
    assert levels[2] == live.take_profit


def test_stage_a_carries_no_risk_geometry() -> None:
    """Stage A cannot hold levels, so it cannot have used C_k.close."""
    bars = _fx_daily()
    decided = stage_a(
        _EURUSD_D1,
        _SELECTION,
        [_observation(_EURUSD_D1, bar) for bar in bars[:MINIMUM_OBSERVATIONS]],
        _decision_instant(_EURUSD_D1, bars[MINIMUM_OBSERVATIONS - 1].key),
    )
    for field in ("entry", "stop_loss", "take_profit"):
        assert not hasattr(decided, field)


def test_only_the_reference_open_moves_stage_b(tmp_path: Path) -> None:
    """Changing k+1.open changes Stage-B geometry and never Stage A."""
    index = MINIMUM_OBSERVATIONS - 1
    base = _fx_daily()
    shifted = list(base)
    shifted[index + 1] = _bar(
        _EURUSD_D1, base[index + 1].key, close="160", open_="150"
    )
    _persist(tmp_path / "a", _EURUSD_D1, base)
    _persist(tmp_path / "b", _EURUSD_D1, shifted)

    left = _first(tmp_path / "a", _EURUSD_D1)
    right = _first(tmp_path / "b", _EURUSD_D1)

    assert left.direction == right.direction
    assert left.signal_strength == right.signal_strength
    assert left.strategy_used == right.strategy_used
    assert left.market_state == right.market_state
    assert left.entry_reference_open != right.entry_reference_open
    assert left.entry != right.entry


def test_reference_high_low_close_and_later_bars_influence_nothing(
    tmp_path: Path,
) -> None:
    """Only k+1's open is in scope; its other fields and later bars are not."""
    index = MINIMUM_OBSERVATIONS - 1
    base = _fx_daily()
    reference = base[index + 1]
    altered = list(base)
    altered[index + 1] = CrossAssetDatasetBar(
        provider=_EURUSD_D1.provider,
        instrument="EURUSD",
        asset_class=_EURUSD_D1.asset_class,
        timeframe="D1",
        key=reference.key,
        open=reference.open,
        high=reference.open + Decimal("50"),
        low=reference.open - Decimal("40"),
        close=reference.open + Decimal("37"),
        volume=None,
    )
    for later in range(index + 2, len(altered)):
        altered[later] = _bar(_EURUSD_D1, base[later].key, close="900")

    _persist(tmp_path / "a", _EURUSD_D1, base)
    _persist(tmp_path / "b", _EURUSD_D1, altered)
    assert _first(tmp_path / "a", _EURUSD_D1) == _first(tmp_path / "b", _EURUSD_D1)


def test_stage_b_entry_is_the_reference_open_not_c_k_close(tmp_path: Path) -> None:
    index = MINIMUM_OBSERVATIONS - 1
    bars = _fx_daily()
    bars[index + 1] = _bar(_EURUSD_D1, bars[index + 1].key, close="790", open_="777.5")
    _persist(tmp_path, _EURUSD_D1, bars)

    first = _first(tmp_path, _EURUSD_D1)
    assert first.entry_reference_open == "777.5"
    assert first.entry_reference_key == bars[index + 1].key.isoformat()
    assert first.sessions_skipped == 0
    if first.entry is not None:
        assert first.entry == "777.5"
        assert first.entry != canonical_decimal(bars[index].close)


# -- sealed dataset identity ----------------------------------------------


def test_a_production_identity_cannot_be_forged() -> None:
    """A 64-hex string is not evidence; anyone can type one."""
    with pytest.raises(ReplayError, match="can only come from"):
        ReplayDatasetIdentity(
            dataset_version="historical-dataset-v0.2",
            composite_hash="a" * 64,
            session_policy_version=_IDENTITY.session_policy_version,
        )
    # Nor is a non-hash string, and nor can a fixture borrow sealed origin.
    with pytest.raises(ReplayError):
        ReplayDatasetIdentity(
            dataset_version="historical-dataset-v0.2",
            composite_hash="fixture:not-a-hash",
            session_policy_version=_IDENTITY.session_policy_version,
        )
    with pytest.raises(ReplayError, match="cannot claim sealed origin"):
        ReplayDatasetIdentity(
            dataset_version="historical-replay-fixture/x",
            composite_hash="fixture:x",
            session_policy_version=_IDENTITY.session_policy_version,
            origin=_SEALED_ORIGIN,
        )


def test_a_non_production_identity_must_declare_itself_a_fixture() -> None:
    with pytest.raises(ReplayError, match="declare itself a fixture"):
        ReplayDatasetIdentity(
            dataset_version="something-else",
            composite_hash="a" * 64,
            session_policy_version=_IDENTITY.session_policy_version,
        )


def test_identity_binds_the_session_policy_version() -> None:
    with pytest.raises(ReplayError, match="session policy"):
        ReplayDatasetIdentity(
            dataset_version="historical-replay-fixture/x",
            composite_hash="fixture:x",
            session_policy_version="a10-cross-asset-session-policy-v0.1",
        )


def _production_identity(monkeypatch, root: Path, series: list[dict]):
    """A genuine production identity, with the manifest verifier stubbed.

    The existing composite verification is already covered by the dataset
    suite and walks all 31 series, so stubbing it keeps these tests about
    the *binding* -- which is the new code -- rather than re-testing the
    verifier.
    """
    from app.historical_evaluation import replay as module

    monkeypatch.setattr(
        module,
        "verify_composite_manifest",
        lambda root, *, crypto_dataset_hash: {
            "composite_hash": "b" * 64,
            "series": series,
        },
    )
    return sealed_dataset_identity(root)


def _series_entry(root: Path, key: CrossAssetSeriesKey) -> dict:
    from app.historical_evaluation.cross_asset_dataset import verify_cross_asset_series

    summary = verify_cross_asset_series(root, key)
    return {
        "instrument": key.instrument,
        "timeframe": key.timeframe,
        "series_hash": summary.series_hash,
    }


def test_a_verified_identity_replays_its_own_root(monkeypatch, tmp_path: Path) -> None:
    """Genuine verified manifest plus matching series succeeds."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    identity = _production_identity(
        monkeypatch, tmp_path, [_series_entry(tmp_path, _EURUSD_D1)]
    )
    assert identity.is_production

    result = replay_year_shard(
        tmp_path, _EURUSD_D1, identity=identity, selection=_SELECTION, year=_YEAR
    )
    assert result.identity.dataset_version == "historical-dataset-v0.2"
    assert result.series_hash == identity.series_hash_for(_EURUSD_D1)


def test_a_verified_identity_cannot_replay_a_different_root(
    monkeypatch, tmp_path: Path
) -> None:
    """An identity verified against dataset A is useless against dataset B."""
    first, second = tmp_path / "a", tmp_path / "b"
    bars = _fx_daily()
    _persist(first, _EURUSD_D1, bars)
    altered = list(bars)
    altered[0] = _bar(_EURUSD_D1, bars[0].key, close="100.5")
    _persist(second, _EURUSD_D1, altered)

    identity = _production_identity(
        monkeypatch, first, [_series_entry(first, _EURUSD_D1)]
    )
    with pytest.raises(ReplayError, match="different dataset root"):
        replay_year_shard(
            second, _EURUSD_D1, identity=identity, selection=_SELECTION, year=_YEAR
        )


def test_a_production_identity_rejects_a_cell_it_does_not_cover(
    monkeypatch, tmp_path: Path
) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    identity = _production_identity(
        monkeypatch,
        tmp_path,
        [{"instrument": "GBPUSD", "timeframe": "D1", "series_hash": "c" * 64}],
    )
    with pytest.raises(ReplayError, match="not covered by the verified manifest"):
        replay_year_shard(
            tmp_path, _EURUSD_D1, identity=identity, selection=_SELECTION, year=_YEAR
        )


def test_production_identity_requires_a_verified_manifest(tmp_path: Path) -> None:
    """COMPLETE fixture bytes with no verified manifest cannot become v0.2."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    with pytest.raises(PersistedDatasetError):
        sealed_dataset_identity(tmp_path)


# -- bounded memory -------------------------------------------------------


def test_bounded_window_matches_the_full_prefix() -> None:
    """The rolling window is an optimization, not a different answer.

    Features look back at most 50 closes, so a 60-bar window is identical
    to the whole prefix. Proven rather than assumed: were it false, the
    streaming replay would silently diverge from Stage-A parity.
    """
    bars = _fx_daily(_TINY_COUNT + 40)
    index = len(bars) - 2
    decision_at = _decision_instant(_EURUSD_D1, bars[index].key)
    full = [_observation(_EURUSD_D1, bar) for bar in bars[: index + 1]]
    bounded = _rolling_window(bars, _EURUSD_D1, index)

    assert len(bounded) == MINIMUM_OBSERVATIONS < len(full)
    assert stage_a(_EURUSD_D1, _SELECTION, full, decision_at) == stage_a(
        _EURUSD_D1, _SELECTION, bounded, decision_at
    )


def test_replay_holds_a_bounded_window_whatever_the_length(tmp_path: Path) -> None:
    from app.historical_evaluation import replay as module

    _persist(tmp_path, _EURUSD_D1, _fx_daily(_TINY_COUNT + 60))
    seen: list[int] = []
    original = module.stage_a

    def spy(key, selection, window, decision_at):  # noqa: ANN001, ANN202
        seen.append(len(window))
        return original(key, selection, window, decision_at)

    module.stage_a = spy
    try:
        replay_year_shard(
            tmp_path,
            _EURUSD_D1,
            identity=_IDENTITY,
            selection=_SELECTION,
            year=_YEAR,
        )
    finally:
        module.stage_a = original

    assert seen
    assert set(seen) == {MINIMUM_OBSERVATIONS}


# -- shard identity and resume --------------------------------------------


def test_shard_identity_is_dataset_cell_and_year(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    result = replay_year_shard(
        tmp_path, _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )

    assert result.shard.canonical_id() == (
        f"{_IDENTITY.composite_hash}/EURUSD/D1/{_YEAR}"
    )
    identity = result.content_identity()
    assert identity["entry_policy"] == ENTRY_POLICY
    assert identity["replay_contract_version"] == REPLAY_CONTRACT_VERSION
    assert identity["session_policy_version"] == _IDENTITY.session_policy_version
    for field in ("analysis_version", "feature_version", "risk_version"):
        assert isinstance(identity[field], str) and identity[field]
    assert len(str(identity["series_hash"])) == 64


def test_completed_shard_is_sealed_and_resume_verifiable(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    first = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )
    second = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )

    assert first.checkpoint_digest() == second.checkpoint_digest()
    assert first.content_identity() == second.content_identity()
    assert first.decisions_hash == second.decisions_hash
    # The sealed checkpoint on disk is the one resume reads.
    assert completed_shard_digest(checkpoints, first.shard) == first.checkpoint_digest()


def _count_stage_a(monkeypatch) -> list[int]:
    """Count Stage-A calls, so 'resumed' means 'did not recompute'."""
    from app.historical_evaluation import replay as module

    calls: list[int] = []
    original = module.stage_a

    def spy(key, selection, window, decision_at):  # noqa: ANN001, ANN202
        calls.append(1)
        return original(key, selection, window, decision_at)

    monkeypatch.setattr(module, "stage_a", spy)
    return calls


def test_an_exact_completed_shard_resumes_without_replaying(
    monkeypatch, tmp_path: Path
) -> None:
    """Second identical call runs zero Stage-A decisions."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    kwargs = {
        "identity": _IDENTITY,
        "selection": _SELECTION,
        "year": _YEAR,
        "checkpoint_root": checkpoints,
    }

    calls = _count_stage_a(monkeypatch)
    first = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    executed = len(calls)
    assert executed > 0

    calls.clear()
    second = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    assert calls == []
    assert second.checkpoint_digest() == first.checkpoint_digest()
    assert second.content_identity() == first.content_identity()
    assert second.decisions_hash == first.decisions_hash
    assert second.decision_count == first.decision_count


def test_a_changed_selection_does_not_resume(monkeypatch, tmp_path: Path) -> None:
    """Two selections share the frozen shard key, so the key alone cannot gate."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    first = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )

    other = ReplaySelection(
        style=_SELECTION.style, requested_strategy=StrategyFamily.TREND_FOLLOWING
    )
    calls = _count_stage_a(monkeypatch)
    second = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=other,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )
    assert calls, "a different selection must be replayed, not resumed"
    assert second.shard.canonical_id() == first.shard.canonical_id()
    assert second.checkpoint_digest() != first.checkpoint_digest()
    # The checkpoint was atomically replaced by the one just computed.
    assert completed_shard_digest(checkpoints, second.shard) == (
        second.checkpoint_digest()
    )


def test_a_changed_series_hash_does_not_resume(monkeypatch, tmp_path: Path) -> None:
    """Same shard key and selection, different sealed bytes."""
    bars = _fx_daily()
    first_root, second_root = tmp_path / "a", tmp_path / "b"
    _persist(first_root, _EURUSD_D1, bars)
    altered = list(bars)
    altered[0] = _bar(_EURUSD_D1, bars[0].key, close="100.5")
    _persist(second_root, _EURUSD_D1, altered)

    # One shared checkpoint store, two different sealed series.
    checkpoints = tmp_path / "checkpoints"
    kwargs = {
        "identity": _IDENTITY,
        "selection": _SELECTION,
        "year": _YEAR,
        "checkpoint_root": checkpoints,
    }
    first = replay_year_shard(first_root, _EURUSD_D1, **kwargs)

    calls = _count_stage_a(monkeypatch)
    second = replay_year_shard(second_root, _EURUSD_D1, **kwargs)
    assert calls, "different sealed bytes must be replayed, not resumed"
    assert second.series_hash != first.series_hash
    assert second.checkpoint_digest() != first.checkpoint_digest()


def test_a_tampered_checkpoint_does_not_resume(monkeypatch, tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    kwargs = {
        "identity": _IDENTITY,
        "selection": _SELECTION,
        "year": _YEAR,
        "checkpoint_root": checkpoints,
    }
    first = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    path = shard_checkpoint_path(checkpoints, first.shard)

    stored = json.loads(path.read_text())
    stored["status"] = "IN_PROGRESS"
    path.write_text(json.dumps(stored))

    calls = _count_stage_a(monkeypatch)
    second = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    assert calls, "an incomplete checkpoint must be replayed, not resumed"
    assert second.checkpoint_digest() == first.checkpoint_digest()


def test_a_forged_decision_count_does_not_resume(
    monkeypatch, tmp_path: Path
) -> None:
    """A self-consistent but wrong checkpoint is still not trusted blindly.

    Editing the count *and* recomputing the digest produces a file that
    passes the digest check, so resume additionally requires the
    reconstruction to reproduce the stored content exactly -- which it
    cannot if the reproducibility inputs no longer agree.
    """
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    kwargs = {
        "identity": _IDENTITY,
        "selection": _SELECTION,
        "year": _YEAR,
        "checkpoint_root": checkpoints,
    }
    first = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    path = shard_checkpoint_path(checkpoints, first.shard)

    stored = json.loads(path.read_text())
    stored["content_identity"]["series_hash"] = "d" * 64
    stored["checkpoint_digest"] = _forged_digest(stored["content_identity"])
    path.write_text(json.dumps(stored))

    calls = _count_stage_a(monkeypatch)
    second = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    assert calls, "mismatched reproducibility inputs must force a replay"
    assert second.checkpoint_digest() == first.checkpoint_digest()


def _forged_digest(content: dict) -> str:
    import hashlib

    return hashlib.sha256(
        json.dumps(content, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def test_a_checkpoint_with_unexpected_fields_does_not_resume(
    monkeypatch, tmp_path: Path
) -> None:
    """A checkpoint not written by this contract is not trusted."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    kwargs = {
        "identity": _IDENTITY,
        "selection": _SELECTION,
        "year": _YEAR,
        "checkpoint_root": checkpoints,
    }
    first = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    path = shard_checkpoint_path(checkpoints, first.shard)

    stored = json.loads(path.read_text())
    stored["content_identity"]["win_rate"] = "0.55"
    stored["checkpoint_digest"] = _forged_digest(stored["content_identity"])
    path.write_text(json.dumps(stored))

    calls = _count_stage_a(monkeypatch)
    second = replay_year_shard(tmp_path, _EURUSD_D1, **kwargs)
    assert calls, "an unrecognized checkpoint field must force a replay"
    assert second.checkpoint_digest() == first.checkpoint_digest()
    assert "win_rate" not in json.dumps(second.content_identity())


def test_an_identity_from_a_root_with_identical_series_is_still_rejected(
    monkeypatch, tmp_path: Path
) -> None:
    """The decisive case: same selected series, different dataset.

    Root A and root B hold byte-identical EURUSD/D1, so the series-hash
    check passes. Their *other* series differ, so their composite identity
    differs -- and an identity verified against A must not be accepted for
    B. Root binding is what catches this; a matching series hash cannot.
    """
    first, second = tmp_path / "a", tmp_path / "b"
    bars = _fx_daily()
    _persist(first, _EURUSD_D1, bars)
    _persist(second, _EURUSD_D1, bars)
    # Same selected series, byte for byte.
    entry = _series_entry(first, _EURUSD_D1)
    assert entry == _series_entry(second, _EURUSD_D1)

    identity = _production_identity(
        monkeypatch,
        first,
        [entry, {"instrument": "GBPUSD", "timeframe": "D1", "series_hash": "e" * 64}],
    )
    # Valid for the root it was verified against.
    replay_year_shard(
        first, _EURUSD_D1, identity=identity, selection=_SELECTION, year=_YEAR
    )
    # Not valid for another, even though the selected series matches.
    with pytest.raises(ReplayError, match="different dataset root"):
        replay_year_shard(
            second, _EURUSD_D1, identity=identity, selection=_SELECTION, year=_YEAR
        )


def test_the_verified_root_never_enters_a_canonical_hash(
    monkeypatch, tmp_path: Path
) -> None:
    """Root binding is operational; dataset identity must stay path-free."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    identity = _production_identity(
        monkeypatch, tmp_path, [_series_entry(tmp_path, _EURUSD_D1)]
    )
    result = replay_year_shard(
        tmp_path, _EURUSD_D1, identity=identity, selection=_SELECTION, year=_YEAR
    )
    serialized = json.dumps(result.content_identity())
    assert str(tmp_path) not in serialized
    assert "verified_root" not in serialized
    assert identity.verified_root == tmp_path.resolve()


def test_an_incomplete_or_tampered_checkpoint_is_not_resumable(
    tmp_path: Path,
) -> None:
    """Interruption must not leave something that reads as complete."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    result = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )
    path = shard_checkpoint_path(checkpoints, result.shard)

    # Absent.
    missing = ReplayShard(_IDENTITY.composite_hash, "EURUSD", "D1", 2023)
    assert completed_shard_digest(checkpoints, missing) is None

    # Present but not COMPLETE -- the shape a partial write would leave.
    stored = json.loads(path.read_text())
    path.write_text(json.dumps({**stored, "status": "IN_PROGRESS"}))
    assert completed_shard_digest(checkpoints, result.shard) is None

    # Content edited without recomputing the digest.
    tampered = json.loads(json.dumps(stored))
    tampered["content_identity"]["decision_count"] += 1
    path.write_text(json.dumps(tampered))
    assert completed_shard_digest(checkpoints, result.shard) is None

    # Truncated / unparseable.
    path.write_text("{not json")
    assert completed_shard_digest(checkpoints, result.shard) is None


def test_no_checkpoint_is_written_when_the_shard_fails(tmp_path: Path) -> None:
    """A dataset gap is no longer a shard failure, so this uses one that is:
    a year the series cannot produce a single decision for."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    with pytest.raises(ReplayError):
        replay_year_shard(
            tmp_path,
            _EURUSD_D1,
            identity=_IDENTITY,
            selection=_SELECTION,
            year=2024,
            checkpoint_root=checkpoints,
        )
    assert not list(checkpoints.rglob("*.json"))


def test_the_shard_result_retains_no_decisions(tmp_path: Path) -> None:
    """A production year must not be held in memory."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    result = replay_year_shard(
        tmp_path, _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    assert not hasattr(result, "decisions")
    assert result.decision_count > 0
    assert len(result.decisions_hash) == 64


def test_selection_is_bound_into_the_content_identity(tmp_path: Path) -> None:
    """Two shards with the same key but different selections differ."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    default = replay_year_shard(
        tmp_path, _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
    )
    explicit = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=ReplaySelection(
            style=_SELECTION.style, requested_strategy=StrategyFamily.TREND_FOLLOWING
        ),
        year=_YEAR,
    )

    assert default.shard.canonical_id() == explicit.shard.canonical_id()
    assert default.content_identity()["selection"] != (
        explicit.content_identity()["selection"]
    )
    assert default.checkpoint_digest() != explicit.checkpoint_digest()


def test_an_incompatible_selection_fails_closed(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    with pytest.raises(Exception, match="unavailable|incompatible"):
        replay_year_shard(
            tmp_path,
            _EURUSD_D1,
            identity=_IDENTITY,
            selection=ReplaySelection(
                style=TradingStyle.SCALPING, requested_strategy=StrategyFamily.AUTO
            ),
            year=_YEAR,
        )


def test_stage_a_feature_state_is_immutable(tmp_path: Path) -> None:
    """Stage A is a snapshot: mutating it must not reach Stage B.

    `frozen=True` protects the attribute, not the mapping behind it, so the
    features mapping is deliberately a `mappingproxy`.
    """
    bars = _fx_daily()
    index = MINIMUM_OBSERVATIONS - 1
    decided = stage_a(
        _EURUSD_D1,
        _SELECTION,
        [_observation(_EURUSD_D1, bar) for bar in bars[: index + 1]],
        _decision_instant(_EURUSD_D1, bars[index].key),
    )
    before = stage_b(_EURUSD_D1, decided, Decimal("200"))

    with pytest.raises(TypeError):
        decided.features["atr14"] = Decimal("999")  # type: ignore[index]
    with pytest.raises(TypeError):
        del decided.features["price"]  # type: ignore[attr-defined]

    assert stage_b(_EURUSD_D1, decided, Decimal("200")) == before


def test_a_different_year_or_different_bytes_is_a_different_shard(
    tmp_path: Path,
) -> None:
    bars = _fx_daily(400)
    _persist(tmp_path / "base", _EURUSD_D1, bars)
    first = replay_year_shard(
        tmp_path / "base", _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=2022
    )
    second = replay_year_shard(
        tmp_path / "base", _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=2023
    )

    assert {d.decision_key[:4] for d in _decisions(tmp_path / "base", _EURUSD_D1, 2022)} == {"2022"}
    assert {d.decision_key[:4] for d in _decisions(tmp_path / "base", _EURUSD_D1, 2023)} == {"2023"}
    assert first.checkpoint_digest() != second.checkpoint_digest()

    altered = list(bars)
    altered[0] = _bar(_EURUSD_D1, bars[0].key, close="100.5")
    _persist(tmp_path / "altered", _EURUSD_D1, altered)
    changed = replay_year_shard(
        tmp_path / "altered",
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=2022,
    )
    assert changed.series_hash != first.series_hash
    assert changed.checkpoint_digest() != first.checkpoint_digest()


def test_an_empty_year_fails_closed(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    with pytest.raises(ReplayError, match="no replayable decision"):
        replay_year_shard(tmp_path, _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=2024)


# -- eligibility ----------------------------------------------------------


@pytest.mark.parametrize(
    ("instrument", "timeframe"),
    (
        ("XAGUSD", "M15"),
        ("NDX", "D1"),
        ("US100", "M15"),
        ("WTIUSD", "D1"),
        ("BRENTUSD", "D1"),
        ("DAX40", "D1"),
        ("EURUSD", "H4"),
        ("XAUUSD", "H4"),
        ("XAUUSD", "D1"),
    ),
)
def test_ineligible_cells_cannot_be_replayed(instrument: str, timeframe: str) -> None:
    """Live runtime capability is not historical replay eligibility."""
    with pytest.raises(ValueError, match="outside the sealed A10B3C subset"):
        CrossAssetSeriesKey(instrument, timeframe)


def test_replay_declares_no_eligibility_of_its_own() -> None:
    cells = {(key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS}
    assert len(cells) == 31
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"):
        assert {tf for name, tf in cells if name == instrument} == {
            "M1", "M5", "M15", "M30", "H1", "D1"
        }
    assert {tf for name, tf in cells if name == "XAUUSD"} == {
        "M1", "M5", "M15", "M30", "H1"
    }
    assert {tf for name, tf in cells if name in ("SPX", "DJI")} == {"D1"}


# -- Stage B session boundaries -------------------------------------------


def test_asserted_closures_are_skipped_not_treated_as_gaps(tmp_path: Path) -> None:
    """The index calendar's weekends are genuine closures, not missing data."""
    _persist(tmp_path, _SPX_D1, _index_daily())
    spanning = [
        d
        for d in _decisions(tmp_path, _SPX_D1)
        if d.has_reference and d.sessions_skipped > 0
    ]
    assert spanning
    for decision in spanning:
        assert date.fromisoformat(decision.decision_key).weekday() == 4
        assert date.fromisoformat(decision.entry_reference_key).weekday() == 0
        assert decision.sessions_skipped >= 2


# -- accepted REFERENCE_ENTRY_UNAVAILABLE protocol -------------------------
#
# A10A design §10.3.1 step 1, repeated by the multi-market rebaseline §8: a
# missing NEXT_BAR_OPEN makes the candidate REFERENCE_ENTRY_UNAVAILABLE. It
# stays a candidate opportunity, no substitute price is invented, and a later
# observed bar is never promoted into the missing reference's place. The
# earlier implementation aborted the shard instead.


def _gapped_daily() -> tuple[list, date]:
    """FX D1 with one expected calendar date absent, and the C_k it orphans."""
    bars = _fx_daily()
    missing = bars[MINIMUM_OBSERVATIONS].key
    del bars[MINIMUM_OBSERVATIONS]
    assert is_expected_session_key(_EURUSD_D1, missing)
    return bars, missing


def test_a_missing_expected_reference_is_reported_not_aborted(
    tmp_path: Path,
) -> None:
    bars, missing = _gapped_daily()
    _persist(tmp_path, _EURUSD_D1, bars)
    decisions = _decisions(tmp_path, _EURUSD_D1)
    orphaned = missing - timedelta(days=1)

    stranded = [d for d in decisions if d.decision_key == orphaned.isoformat()]
    assert len(stranded) == 1
    assert stranded[0].reference_status == REFERENCE_ENTRY_UNAVAILABLE
    assert not stranded[0].has_reference


def _segmented_daily(*lengths: int) -> tuple[list, list[date]]:
    """Consecutive FX D1 dates, split into contiguous segments.

    One expected calendar date is simply absent between each segment --
    which for these four D1 series is a genuine gap, not a closure. Returns
    the persisted bars and the missing dates.
    """
    bars: list = []
    missing: list[date] = []
    current = date(2022, 1, 3)
    for index, length in enumerate(lengths):
        for _ in range(length):
            bars.append(_bar(_EURUSD_D1, current, close=str(100 + len(bars))))
            current += timedelta(days=1)
        if index + 1 < len(lengths):
            missing.append(current)
            current += timedelta(days=1)
    return bars, missing


def _window_keys(window) -> list:
    return [
        observation.session_date
        if hasattr(observation, "session_date")
        else observation.open_time
        for observation in window
    ]


def _emitted_windows(monkeypatch) -> list[tuple]:
    """Capture every window Stage A is actually handed."""
    import app.historical_evaluation.replay as module

    captured: list[tuple] = []
    original = module.stage_a

    def spy(key, selection, window, decision_at):
        captured.append(tuple(_window_keys(window)))
        return original(key, selection, window, decision_at)

    monkeypatch.setattr(module, "stage_a", spy)
    return captured


def test_a_later_open_is_never_substituted_for_a_missing_reference(
    tmp_path: Path,
) -> None:
    """The bar after the gap is not promoted, and is not a candidate either.

    It is the first observation of a *new* contiguous segment (A10A §6.3),
    so it is warm-up, upstream of candidate creation -- never a record, and
    never `REFERENCE_ENTRY_UNAVAILABLE`, which belongs only to a genuine
    candidate whose Stage-B reference is missing.
    """
    bars, missing = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    _persist(tmp_path, _EURUSD_D1, bars)
    decisions = _decisions(tmp_path, _EURUSD_D1)
    orphaned = (missing[0] - timedelta(days=1)).isoformat()
    after_gap = (missing[0] + timedelta(days=1)).isoformat()

    stranded = next(d for d in decisions if d.decision_key == orphaned)
    assert stranded.reference_status == REFERENCE_ENTRY_UNAVAILABLE
    assert stranded.entry_reference_key is None
    assert stranded.entry_reference_open is None
    assert stranded.sessions_skipped is None
    # Nothing anywhere reaches across the gap for a reference.
    assert all(d.entry_reference_key != after_gap for d in decisions)
    # And the first post-gap candle is not itself a decision.
    assert all(d.decision_key != after_gap for d in decisions)


def test_the_first_post_gap_candle_is_warm_up_not_a_decision(
    tmp_path: Path,
) -> None:
    bars, missing = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    _persist(tmp_path, _EURUSD_D1, bars)
    keys = {d.decision_key for d in _decisions(tmp_path, _EURUSD_D1)}
    rewarming = [
        missing[0] + timedelta(days=offset)
        for offset in range(1, MINIMUM_OBSERVATIONS)
    ]
    assert not keys & {day.isoformat() for day in rewarming}


def test_no_emitted_stage_a_window_spans_a_gap(tmp_path: Path, monkeypatch) -> None:
    bars, missing = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    _persist(tmp_path, _EURUSD_D1, bars)
    windows = _emitted_windows(monkeypatch)
    _decisions(tmp_path, _EURUSD_D1)
    assert windows
    for window in windows:
        assert len(window) == MINIMUM_OBSERVATIONS
        before = [day for day in window if day < missing[0]]
        after = [day for day in window if day > missing[0]]
        assert not (before and after), "a window concatenated across the gap"
        # Each window is itself contiguous within its segment.
        assert window == tuple(
            window[0] + timedelta(days=offset) for offset in range(len(window))
        )


def test_decisions_resume_only_after_a_fresh_contiguous_window(
    tmp_path: Path,
) -> None:
    """Exactly REPLAY_WINDOW_BARS fresh observations, not one fewer."""
    segment = MINIMUM_OBSERVATIONS + 5
    bars, missing = _segmented_daily(MINIMUM_OBSERVATIONS, segment)
    _persist(tmp_path, _EURUSD_D1, bars)
    decisions = _decisions(tmp_path, _EURUSD_D1)

    first_new = missing[0] + timedelta(days=MINIMUM_OBSERVATIONS)
    resumed = [d for d in decisions if d.decision_key > missing[0].isoformat()]
    assert resumed[0].decision_key == first_new.isoformat()
    # A segment of length L yields L - REPLAY_WINDOW_BARS + 1 candidates.
    assert len(resumed) == segment - MINIMUM_OBSERVATIONS + 1
    assert len(decisions) == 1 + len(resumed)


def test_a_gap_during_warm_up_also_resets_the_rolling_history(
    tmp_path: Path, monkeypatch
) -> None:
    """The boundary is a property of the bars, not of the decision.

    Here the first segment never becomes decidable, so no record marks the
    gap. If the reset were driven by the emitted decision instead of by the
    bar pair, the warm-up would concatenate across the discontinuity and the
    first candidate would appear a whole segment early, on a window that
    spans it.
    """
    short = MINIMUM_OBSERVATIONS // 2
    segment = MINIMUM_OBSERVATIONS + 5
    bars, missing = _segmented_daily(short, segment)
    _persist(tmp_path, _EURUSD_D1, bars)
    windows = _emitted_windows(monkeypatch)
    decisions = _decisions(tmp_path, _EURUSD_D1)

    # Nothing from the first segment is a candidate, and nothing marks it.
    assert all(d.decision_key > missing[0].isoformat() for d in decisions)
    assert len(decisions) == segment - MINIMUM_OBSERVATIONS + 1
    assert decisions[0].decision_key == (
        missing[0] + timedelta(days=MINIMUM_OBSERVATIONS)
    ).isoformat()
    for window in windows:
        assert all(day > missing[0] for day in window)


def test_a_legitimate_closure_does_not_reset_the_rolling_history(
    tmp_path: Path, monkeypatch
) -> None:
    """A Friday->Monday weekend is one segment under the bound session policy."""
    bars = _index_daily(MINIMUM_OBSERVATIONS + 10)
    _persist(tmp_path, _SPX_D1, bars)
    windows = _emitted_windows(monkeypatch)
    decisions = _decisions(tmp_path, _SPX_D1)

    # No re-warming happened: every full-window candle is still a candidate.
    assert len(decisions) == len(bars) - MINIMUM_OBSERVATIONS + 1
    # And windows genuinely span weekends rather than stopping at them.
    spanning = [
        window
        for window in windows
        if any(
            (later - earlier).days > 1
            for earlier, later in zip(window, window[1:], strict=False)
        )
    ]
    assert spanning, "the index calendar's closures should sit inside windows"


def test_a_second_gap_resets_the_history_again(tmp_path: Path, monkeypatch) -> None:
    segment = MINIMUM_OBSERVATIONS + 1
    bars, missing = _segmented_daily(MINIMUM_OBSERVATIONS, segment, segment)
    assert len(missing) == 2
    _persist(tmp_path, _EURUSD_D1, bars)
    windows = _emitted_windows(monkeypatch)
    decisions = _decisions(tmp_path, _EURUSD_D1)

    for day in missing:
        for window in windows:
            assert not (
                [item for item in window if item < day]
                and [item for item in window if item > day]
            )
    # One candidate from the first segment, two from each of the others.
    assert len(decisions) == 1 + 2 + 2


def test_the_terminal_candidate_still_works_after_a_rewarmed_segment(
    tmp_path: Path,
) -> None:
    bars, missing = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    _persist(tmp_path, _EURUSD_D1, bars)
    decisions = _decisions(tmp_path, _EURUSD_D1)

    assert decisions[-1].decision_key == bars[-1].key.isoformat()
    assert decisions[-1].reference_status == REFERENCE_ENTRY_UNAVAILABLE
    assert decisions[-1].strategy_used != StrategyFamily.AUTO.value
    # The pre-gap candidate and the terminal one are the only two without a
    # reference, and they reach that state for different genuine reasons.
    assert [d.decision_key for d in decisions if not d.has_reference] == [
        (missing[0] - timedelta(days=1)).isoformat(),
        bars[-1].key.isoformat(),
    ]


def test_a_rewarmed_segment_keeps_a_concrete_auto_result(tmp_path: Path) -> None:
    assert _SELECTION.requested_strategy is StrategyFamily.AUTO
    bars, _ = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    _persist(tmp_path, _EURUSD_D1, bars)
    concrete = {family.value for family in StrategyFamily} - {
        StrategyFamily.AUTO.value
    }
    decisions = _decisions(tmp_path, _EURUSD_D1)
    assert decisions
    for decision in decisions:
        assert decision.strategy_used in concrete


def test_the_segmented_decision_stream_is_deterministic(tmp_path: Path) -> None:
    bars, _ = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    digests = set()
    streams = []
    for label in ("a", "b"):
        root = tmp_path / label
        _persist(root, _EURUSD_D1, bars)
        digests.add(
            replay_year_shard(
                root, _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
            ).decisions_hash
        )
        streams.append([d.decision_key for d in _decisions(root, _EURUSD_D1)])
    assert len(digests) == 1
    assert streams[0] == streams[1]


def test_an_exact_v02_checkpoint_resumes_a_segmented_shard(
    tmp_path: Path, monkeypatch
) -> None:
    bars, _ = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    _persist(tmp_path, _EURUSD_D1, bars)
    checkpoints = tmp_path / "checkpoints"
    first = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )
    assert (
        json.loads(shard_checkpoint_path(checkpoints, first.shard).read_text())[
            "content_identity"
        ]["replay_contract_version"]
        == REPLAY_CONTRACT_VERSION
    )
    windows = _emitted_windows(monkeypatch)
    again = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )
    assert not windows, "an exact checkpoint must resume without running Stage A"
    assert again.checkpoint_digest() == first.checkpoint_digest()


def test_an_unavailable_reference_carries_no_entry_stop_or_target(
    tmp_path: Path,
) -> None:
    bars, _ = _gapped_daily()
    _persist(tmp_path, _EURUSD_D1, bars)
    for decision in _decisions(tmp_path, _EURUSD_D1):
        if decision.has_reference:
            continue
        assert decision.entry is None
        assert decision.stop_loss is None
        assert decision.take_profit is None
        assert decision.resolved_direction is None
        assert decision.resolved_signal_strength is None


def test_an_unavailable_reference_never_calls_stage_b(
    tmp_path: Path, monkeypatch
) -> None:
    """Stage B needs an entry price. With none, it must not be reached."""
    import app.historical_evaluation.replay as module

    seen: list[str] = []
    original = module.stage_b

    def spy(key, decision, reference_open):
        seen.append(canonical_decimal(reference_open))
        return original(key, decision, reference_open)

    monkeypatch.setattr(module, "stage_b", spy)
    # A segmented fixture, so the shard genuinely contains both kinds of
    # record -- otherwise "Stage B was not called" would be trivially true.
    bars, _ = _segmented_daily(MINIMUM_OBSERVATIONS, MINIMUM_OBSERVATIONS + 5)
    _persist(tmp_path, _EURUSD_D1, bars)
    decisions = _decisions(tmp_path, _EURUSD_D1)
    with_reference = [d for d in decisions if d.has_reference]
    without = [d for d in decisions if not d.has_reference]
    assert with_reference and without
    assert len(seen) == len(with_reference)


def test_an_unavailable_reference_preserves_the_stage_a_result(
    tmp_path: Path,
) -> None:
    """The immutable Stage-A snapshot survives a missing Stage-B reference."""
    gapped, missing = _gapped_daily()
    _persist(tmp_path / "gapped", _EURUSD_D1, gapped)
    _persist(tmp_path / "whole", _EURUSD_D1, _fx_daily())
    orphaned = (missing - timedelta(days=1)).isoformat()

    stranded = next(
        d for d in _decisions(tmp_path / "gapped", _EURUSD_D1)
        if d.decision_key == orphaned
    )
    intact = next(
        d for d in _decisions(tmp_path / "whole", _EURUSD_D1)
        if d.decision_key == orphaned
    )
    # Same window, same Stage A -- only Stage B differs.
    assert stranded.direction == intact.direction
    assert stranded.signal_strength == intact.signal_strength
    assert stranded.strategy_used == intact.strategy_used
    assert stranded.market_state == intact.market_state
    assert stranded.decision_at == intact.decision_at
    assert intact.has_reference and not stranded.has_reference


def test_an_unavailable_reference_keeps_a_concrete_auto_result(
    tmp_path: Path,
) -> None:
    """AUTO must never survive into the record as `AUTO`."""
    assert _SELECTION.requested_strategy is StrategyFamily.AUTO
    bars, _ = _gapped_daily()
    _persist(tmp_path, _EURUSD_D1, bars)
    unavailable = [d for d in _decisions(tmp_path, _EURUSD_D1) if not d.has_reference]
    assert unavailable
    concrete = {family.value for family in StrategyFamily} - {
        StrategyFamily.AUTO.value
    }
    for decision in unavailable:
        assert decision.strategy_used in concrete


def test_the_final_full_window_candle_is_reference_entry_unavailable(
    tmp_path: Path,
) -> None:
    """No bar follows it, so it has no NEXT_BAR_OPEN -- and is still counted."""
    bars = _fx_daily()
    _persist(tmp_path, _EURUSD_D1, bars)
    decisions = _decisions(tmp_path, _EURUSD_D1)
    assert decisions[-1].decision_key == bars[-1].key.isoformat()
    assert decisions[-1].reference_status == REFERENCE_ENTRY_UNAVAILABLE
    assert decisions[-1].strategy_used != StrategyFamily.AUTO.value
    # Every full-window in-year candle yields exactly one record.
    assert len(decisions) == len(bars) - MINIMUM_OBSERVATIONS + 1
    assert [d.reference_status for d in decisions[:-1]] == [
        REFERENCE_AVAILABLE
    ] * (len(decisions) - 1)


def test_a_terminal_candidate_outside_the_shard_year_is_not_emitted(
    tmp_path: Path,
) -> None:
    """Only the series' own final candle gets the terminal treatment."""
    bars = _fx_daily(MINIMUM_OBSERVATIONS + 40)
    _persist(tmp_path, _EURUSD_D1, bars)
    in_year = [d for d in _decisions(tmp_path, _EURUSD_D1) if d.decision_key < "2023"]
    assert in_year
    assert all(d.has_reference for d in in_year[:-1])


def test_the_two_reference_states_cannot_be_constructed_inconsistently() -> None:
    """The record shape enforces the distinction, not just the call site.

    Without this the guard is unreachable defence: a future caller could
    hand back an `unavailable` record carrying geometry, which is exactly
    the confusion with `RISK_REJECTED` that the state exists to prevent.
    """
    stage_a_only = {
        "decision_key": "2022-03-03",
        "decision_at": "2022-03-04T00:00:00.000000Z",
        "direction": "BUY",
        "signal_strength": 50,
        "strategy_used": "TREND_FOLLOWING",
        "market_state": "TRENDING",
    }
    unavailable = {
        "entry_reference_key": None,
        "entry_reference_open": None,
        "sessions_skipped": None,
        "entry": None,
        "stop_loss": None,
        "take_profit": None,
        "resolved_direction": None,
        "resolved_signal_strength": None,
    }
    # The honest shapes construct.
    ReplayDecision(
        **stage_a_only,
        reference_status=REFERENCE_ENTRY_UNAVAILABLE,
        **unavailable,
    )

    for field, value in (
        ("entry", "100"),
        ("stop_loss", "95"),
        ("take_profit", "110"),
        ("entry_reference_key", "2022-03-05"),
        ("entry_reference_open", "100"),
        ("sessions_skipped", 0),
        ("resolved_direction", "NO_TRADE"),
        ("resolved_signal_strength", 0),
    ):
        with pytest.raises(ReplayError, match="unavailable entry reference"):
            ReplayDecision(
                **stage_a_only,
                reference_status=REFERENCE_ENTRY_UNAVAILABLE,
                **{**unavailable, field: value},
            )

    with pytest.raises(ReplayError, match="available reference requires"):
        ReplayDecision(
            **stage_a_only, reference_status=REFERENCE_AVAILABLE, **unavailable
        )

    with pytest.raises(ReplayError, match="unknown reference status"):
        ReplayDecision(
            **stage_a_only, reference_status="SOMETHING_ELSE", **unavailable
        )


def test_the_corrected_shard_digest_is_deterministic(tmp_path: Path) -> None:
    bars, _ = _gapped_daily()
    digests = set()
    for label in ("a", "b"):
        root = tmp_path / label
        _persist(root, _EURUSD_D1, bars)
        digests.add(
            replay_year_shard(
                root, _EURUSD_D1, identity=_IDENTITY, selection=_SELECTION, year=_YEAR
            ).decisions_hash
        )
    assert len(digests) == 1


def test_an_old_contract_checkpoint_cannot_resume(tmp_path: Path, monkeypatch) -> None:
    """The corrected output is a new contract, so old seals must not be reused."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily())
    checkpoints = tmp_path / "checkpoints"
    result = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )
    path = shard_checkpoint_path(checkpoints, result.shard)
    stored = json.loads(path.read_text())
    stored["content_identity"]["replay_contract_version"] = (
        "a10b4-multi-market-replay-core-v0.1"
    )
    # Self-consistent, so only the version comparison can reject it.
    stored["checkpoint_digest"] = hashlib.sha256(
        json.dumps(
            stored["content_identity"], separators=(",", ":"), sort_keys=True
        ).encode()
    ).hexdigest()
    path.write_text(json.dumps(stored))

    import app.historical_evaluation.replay as module

    calls: list[int] = []
    original = module.stage_a
    monkeypatch.setattr(
        module,
        "stage_a",
        lambda *args, **kwargs: (calls.append(1), original(*args, **kwargs))[1],
    )
    replayed = replay_year_shard(
        tmp_path,
        _EURUSD_D1,
        identity=_IDENTITY,
        selection=_SELECTION,
        year=_YEAR,
        checkpoint_root=checkpoints,
    )
    assert calls, "an old-contract checkpoint must be replayed, not resumed"
    assert replayed.checkpoint_digest() == result.checkpoint_digest()
    assert (
        json.loads(path.read_text())["content_identity"]["replay_contract_version"]
        == REPLAY_CONTRACT_VERSION
    )


def test_intraday_decision_instant_is_the_reference_open(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_H1, _fx_hourly())
    first = _first(tmp_path, _EURUSD_H1)
    assert first.decision_at == first.entry_reference_key
    assert first.sessions_skipped == 0


# -- provider-free --------------------------------------------------------


def test_replay_module_imports_no_provider() -> None:
    source = Path("app/historical_evaluation/replay.py").read_text()
    for forbidden in (
        "ctrader",
        "twelve_data",
        "massive",
        "fmp",
        "alpha_vantage",
        "binance",
        "httpx",
        "websockets",
        "genai",
        "requests",
    ):
        assert forbidden not in source.lower(), forbidden
