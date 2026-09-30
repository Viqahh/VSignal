"""A10B4 replay core: eligibility, Stage-A parity, NEXT_BAR_OPEN, determinism.

Every test runs against a tiny sealed fixture written to ``tmp_path``. No
provider, network or LLM call is made, and no performance figure is
computed anywhere -- A10B5 has not started.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.cross_asset.capability import EvidenceScope
from app.cross_asset.runtime import MINIMUM_OBSERVATIONS
from app.historical_evaluation.cross_asset_dataset import (
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    CrossAssetSeriesState,
    append_cross_asset_page,
    complete_cross_asset_series,
    is_expected_session_key,
    series_paths,
    write_cross_asset_state,
)
from app.historical_evaluation.replay import (
    REPLAY_CONTRACT_VERSION,
    ReplayError,
    replay_series,
    stage_a_at,
)

_EURUSD_D1 = CrossAssetSeriesKey("EURUSD", "D1")
_SPX_D1 = CrossAssetSeriesKey("SPX", "D1")
_EURUSD_H1 = CrossAssetSeriesKey("EURUSD", "H1")

#: Enough history for one Stage-A decision plus an entry-reference bar.
_TINY_COUNT = MINIMUM_OBSERVATIONS + 5


def _bar(
    key: CrossAssetSeriesKey,
    observation: date | datetime,
    *,
    close: str = "101",
) -> CrossAssetDatasetBar:
    """One coherent bar built around ``close``, so a drifting level stays valid."""
    level = Decimal(close)
    return CrossAssetDatasetBar(
        provider=key.provider,
        instrument=key.instrument,
        asset_class=key.asset_class,
        timeframe=key.timeframe,
        key=observation,
        open=level - Decimal("1"),
        high=level + Decimal("1"),
        low=level - Decimal("2"),
        close=level,
        volume=None,
    )


def _persist(root: Path, key: CrossAssetSeriesKey, bars: list[CrossAssetDatasetBar]) -> None:
    paths = series_paths(root, key)
    state = CrossAssetSeriesState(
        key.instrument, key.timeframe, "IN_PROGRESS", "COMPLETE", 0, 0, 0, None
    )
    write_cross_asset_state(paths, state)
    state = append_cross_asset_page(paths, bars, state, next_window_start="COMPLETE")
    complete_cross_asset_series(paths, state)


def _fx_daily_series(count: int = _TINY_COUNT) -> list[CrossAssetDatasetBar]:
    """Consecutive calendar dates: FX D1 expects every date in the window."""
    start = date(2022, 1, 3)
    return [
        # A drifting close so Stage A has real structure rather than a flat line.
        _bar(_EURUSD_D1, start + timedelta(days=index), close=str(100 + index))
        for index in range(count)
    ]


def _fx_hourly_series(count: int = _TINY_COUNT) -> list[CrossAssetDatasetBar]:
    """Consecutive H1 keys from a Monday, so no Saturday closure intervenes."""
    start = datetime(2022, 1, 3, tzinfo=UTC)
    return [
        _bar(_EURUSD_H1, start + timedelta(hours=index), close=str(100 + index))
        for index in range(count)
    ]


# -- eligibility -----------------------------------------------------------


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
    """Live runtime capability is not historical replay eligibility.

    US100 and XAGUSD have fresh live OHLC at every timeframe and no sealed
    historical series, so they fail here. The excluded H4 cells and XAUUSD
    D1 fail for the same reason. Rejection happens at key construction, so
    an ineligible cell never reaches a reader.
    """
    with pytest.raises(ValueError, match="outside the sealed A10B3C subset"):
        CrossAssetSeriesKey(instrument, timeframe)


def test_eligible_subset_is_read_from_the_sealed_registry() -> None:
    """The replay core declares no eligibility of its own."""
    from app.historical_evaluation.cross_asset_dataset import CROSS_ASSET_SERIES_KEYS

    cells = {(key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS}
    assert len(cells) == 31
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"):
        assert {tf for name, tf in cells if name == instrument} == {
            "M1", "M5", "M15", "M30", "H1", "D1"
        }
    assert {tf for name, tf in cells if name == "XAUUSD"} == {
        "M1", "M5", "M15", "M30", "H1"
    }
    assert {tf for name, tf in cells if name == "SPX"} == {"D1"}
    assert {tf for name, tf in cells if name == "DJI"} == {"D1"}


# -- offline replay + Stage A ---------------------------------------------


def test_eligible_cross_asset_replay_works_offline(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily_series())
    result = replay_series(tmp_path, _EURUSD_D1)

    assert result.decisions
    assert result.checkpoint.instrument == "EURUSD"
    assert result.checkpoint.timeframe == "D1"
    assert result.checkpoint.entry_policy == "NEXT_BAR_OPEN"
    assert result.checkpoint.replay_contract_version == REPLAY_CONTRACT_VERSION
    # Every decision carries a direction and an entry reference, and no
    # aggregate figure of any kind is produced.
    for decision in result.decisions:
        assert decision.direction in ("BUY", "SELL", "NO_TRADE")
        assert decision.entry_reference_key > decision.decision_key
    assert not hasattr(result, "win_rate")


def test_stage_a_parity_with_the_accepted_analyzer(tmp_path: Path) -> None:
    """Replay reports exactly what the accepted analyzer decided.

    Stage A is not reimplemented: the replayed decision must equal a direct
    call to the analyzer over the same prefix.
    """
    _persist(tmp_path, _EURUSD_D1, _fx_daily_series())
    result = replay_series(tmp_path, _EURUSD_D1)

    for offset, decision in enumerate(result.decisions):
        index = MINIMUM_OBSERVATIONS - 1 + offset
        direct = stage_a_at(tmp_path, _EURUSD_D1, decision_index=index)
        assert decision.direction == direct.direction.value
        assert decision.signal_strength == direct.signal_strength
        assert decision.strategy_used == direct.strategy_used.value


def test_stage_a_is_prefix_invariant(tmp_path: Path) -> None:
    """A decision at C_k is identical with or without later bars present.

    Written as two sealed datasets differing only in what comes *after*
    C_k. If a future bar leaked into Stage A, the truncated dataset would
    disagree.
    """
    long_root = tmp_path / "long"
    short_root = tmp_path / "short"
    full = _fx_daily_series(_TINY_COUNT + 20)
    index = MINIMUM_OBSERVATIONS - 1
    _persist(long_root, _EURUSD_D1, full)
    _persist(short_root, _EURUSD_D1, full[: index + 1])

    with_future = stage_a_at(long_root, _EURUSD_D1, decision_index=index)
    without_future = stage_a_at(short_root, _EURUSD_D1, decision_index=index)

    assert with_future.model_dump() == without_future.model_dump()


# -- Stage B: NEXT_BAR_OPEN ------------------------------------------------


def test_entry_reference_is_the_next_observed_bar_open(tmp_path: Path) -> None:
    """Never C_k.close, always the next genuine observed bar's real open."""
    bars = _fx_daily_series()
    # Make the reference open unmistakably distinct from every close.
    bars[MINIMUM_OBSERVATIONS] = CrossAssetDatasetBar(
        provider=_EURUSD_D1.provider,
        instrument="EURUSD",
        asset_class=_EURUSD_D1.asset_class,
        timeframe="D1",
        key=bars[MINIMUM_OBSERVATIONS].key,
        open=Decimal("777.5"),
        high=Decimal("800"),
        low=Decimal("700"),
        close=Decimal("780"),
        volume=None,
    )
    _persist(tmp_path, _EURUSD_D1, bars)
    result = replay_series(tmp_path, _EURUSD_D1, max_decisions=1)

    first = result.decisions[0]
    decision_bar = bars[MINIMUM_OBSERVATIONS - 1]
    reference_bar = bars[MINIMUM_OBSERVATIONS]
    assert first.decision_key == decision_bar.key.isoformat()
    assert first.entry_reference_key == reference_bar.key.isoformat()
    assert first.entry_reference_open == "777.5"
    assert first.entry_reference_open != str(decision_bar.close)
    assert first.sessions_skipped == 0


def test_a_missing_expected_reference_bar_fails_closed(tmp_path: Path) -> None:
    """A required absent bar is never skipped and never synthesized.

    FX D1 expects every calendar date, so a hole immediately after C_k is
    missing data rather than a closure.
    """
    bars = _fx_daily_series()
    del bars[MINIMUM_OBSERVATIONS]
    _persist(tmp_path, _EURUSD_D1, bars)

    with pytest.raises(ReplayError, match="is missing"):
        replay_series(tmp_path, _EURUSD_D1, max_decisions=1)


def test_asserted_session_closures_are_skipped_not_treated_as_gaps(
    tmp_path: Path,
) -> None:
    """The index calendar's weekends and holidays are genuine closures.

    SPX D1 has no Saturday or Sunday session, so the reference bar after a
    Friday is the following Monday and the skipped weekend is recorded
    rather than failing the decision.
    """
    # Sessions come from the dataset's own frozen calendar rather than a
    # second hand-written holiday list.
    current = date(2022, 1, 3)
    bars: list[CrossAssetDatasetBar] = []
    while len(bars) < _TINY_COUNT:
        if is_expected_session_key(_SPX_D1, current):
            bars.append(_bar(_SPX_D1, current, close=str(4000 + len(bars))))
        current += timedelta(days=1)
    _persist(tmp_path, _SPX_D1, bars)

    result = replay_series(tmp_path, _SPX_D1)
    over_weekend = [
        decision for decision in result.decisions if decision.sessions_skipped > 0
    ]
    assert over_weekend, "expected at least one weekend-spanning decision"
    for decision in over_weekend:
        # Friday -> Monday skips exactly Saturday and Sunday.
        assert decision.sessions_skipped == 0 or decision.sessions_skipped >= 2
        assert date.fromisoformat(decision.decision_key).weekday() == 4
        assert date.fromisoformat(decision.entry_reference_key).weekday() == 0


def test_intraday_replay_resolves_the_next_hour(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_H1, _fx_hourly_series())
    result = replay_series(tmp_path, _EURUSD_H1, max_decisions=1)

    first = result.decisions[0]
    assert first.sessions_skipped == 0
    decision_at = datetime.strptime(
        first.decision_at, "%Y-%m-%dT%H:%M:%S.%fZ"
    ).replace(tzinfo=UTC)
    reference = datetime.strptime(
        first.entry_reference_key, "%Y-%m-%dT%H:%M:%S.%fZ"
    ).replace(tzinfo=UTC)
    # The decision is taken exactly when C_k closes, which is when the
    # reference bar opens -- so the entry is never inside the decision bar.
    assert decision_at == reference


# -- determinism and checkpoint identity ----------------------------------


def test_rerun_is_byte_identical(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily_series())
    first = replay_series(tmp_path, _EURUSD_D1)
    second = replay_series(tmp_path, _EURUSD_D1)

    assert first.result_hash() == second.result_hash()
    assert first.checkpoint.digest() == second.checkpoint.digest()
    assert first.canonical_payload() == second.canonical_payload()


def test_checkpoint_binds_dataset_contract_and_range(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily_series())
    result = replay_series(tmp_path, _EURUSD_D1)
    identity = result.checkpoint.identity()

    assert identity["dataset_version"] == "historical-dataset-v0.2"
    assert identity["replay_contract_version"] == REPLAY_CONTRACT_VERSION
    assert identity["entry_policy"] == "NEXT_BAR_OPEN"
    assert identity["instrument"] == "EURUSD"
    assert identity["timeframe"] == "D1"
    assert len(str(identity["series_hash"])) == 64
    assert identity["decision_count"] == len(result.decisions)

    # A different range is a different identity, so B5 cannot resume one
    # shard from another's checkpoint.
    shorter = replay_series(tmp_path, _EURUSD_D1, max_decisions=1)
    assert shorter.checkpoint.digest() != result.checkpoint.digest()


def test_different_sealed_bytes_change_the_checkpoint(tmp_path: Path) -> None:
    """The checkpoint binds the sealed series hash, not just its range."""
    first_root = tmp_path / "a"
    second_root = tmp_path / "b"
    bars = _fx_daily_series()
    _persist(first_root, _EURUSD_D1, bars)

    altered = list(bars)
    altered[0] = _bar(_EURUSD_D1, bars[0].key, close="100.5")
    _persist(second_root, _EURUSD_D1, altered)

    baseline = replay_series(first_root, _EURUSD_D1)
    changed = replay_series(second_root, _EURUSD_D1)
    assert baseline.checkpoint.series_hash != changed.checkpoint.series_hash
    assert baseline.checkpoint.digest() != changed.checkpoint.digest()


def test_replay_provenance_names_the_sealed_dataset(tmp_path: Path) -> None:
    """Replay never claims a live controlled preflight as its source."""
    _persist(tmp_path, _EURUSD_D1, _fx_daily_series())
    analysis = stage_a_at(
        tmp_path, _EURUSD_D1, decision_index=MINIMUM_OBSERVATIONS - 1
    )
    assert (
        analysis.capability_provenance.scope
        is EvidenceScope.SEALED_HISTORICAL_DATASET
    )
    assert analysis.capability_provenance.verified_in == "A10B3C"


def test_too_short_a_series_fails_closed(tmp_path: Path) -> None:
    _persist(tmp_path, _EURUSD_D1, _fx_daily_series(MINIMUM_OBSERVATIONS))
    with pytest.raises(ReplayError, match="at least"):
        replay_series(tmp_path, _EURUSD_D1)


def test_replay_module_imports_no_provider() -> None:
    """Provider-free by construction, asserted against the source."""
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
