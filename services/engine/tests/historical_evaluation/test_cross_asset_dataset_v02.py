from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.api.cross_asset_analysis_service import resolve_runtime_capability
from app.cross_asset.capability import TWELVE_DATA_CANDIDATES, VERIFIED_CAPABILITIES
from app.historical_evaluation import cross_asset_dataset as dataset
from app.historical_evaluation.cross_asset_dataset import (
    CROSS_ASSET_SERIES_KEYS,
    SESSION_POLICY_VERSION,
    CrossAssetDatasetBar,
    CrossAssetSeriesKey,
    CrossAssetSeriesState,
    append_cross_asset_page,
    complete_cross_asset_series,
    historical_replay_cells,
    prepare_cross_asset_resume,
    seal_composite_manifest,
    series_paths,
    twelve_data_exchange_timezone,
    verify_composite_manifest,
    verify_cross_asset_series,
    write_cross_asset_state,
)
from app.historical_evaluation.errors import PersistedDatasetError
from app.historical_evaluation.multimarket import ACCEPTED_CRYPTO_DATASET_HASH


def _bar(
    key: CrossAssetSeriesKey,
    observation: date | datetime,
    *,
    close: str = "101",
) -> CrossAssetDatasetBar:
    return CrossAssetDatasetBar(
        provider=key.provider,
        instrument=key.instrument,
        asset_class=key.asset_class,
        timeframe=key.timeframe,
        key=observation,
        open=Decimal("100"),
        high=Decimal("102"),
        low=Decimal("99"),
        close=Decimal(close),
        volume=None,
    )


def _persist(root: Path, key: CrossAssetSeriesKey, bars: list[CrossAssetDatasetBar]):
    paths = series_paths(root, key)
    state = CrossAssetSeriesState(
        key.instrument, key.timeframe, "IN_PROGRESS", "COMPLETE", 0, 0, 0, None
    )
    write_cross_asset_state(paths, state)
    state = append_cross_asset_page(paths, bars, state, next_window_start="COMPLETE")
    complete_cross_asset_series(paths, state)


def test_exact_36_cell_subset_and_fail_closed_exclusions() -> None:
    cells = {(key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS}
    assert len(cells) == 36
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD"):
        assert {
            (instrument, value)
            for value in ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
        } <= cells
    assert {("XAUUSD", value) for value in ("M1", "M5", "M15", "M30", "H1", "H4")} <= cells
    assert {("SPX", "D1"), ("DJI", "D1")} <= cells
    assert ("XAUUSD", "D1") not in cells
    excluded = {
        (symbol, timeframe)
        for symbol in ("XAGUSD", "NDX", "WTIUSD", "BRENTUSD", "DAX40")
        for timeframe in ("M1", "M5", "M15", "M30", "H1", "H4", "D1")
    }
    assert not cells & excluded
    assert {key.provider.value for key in CROSS_ASSET_SERIES_KEYS} == {
        "TWELVE_DATA",
        "FMP",
    }
    with pytest.raises(ValueError):
        CrossAssetSeriesKey("XAGUSD", "H1")


def test_historical_exclusion_cannot_mutate_live_runtime_capability() -> None:
    before = VERIFIED_CAPABILITIES
    live_before = {
        cell: resolve_runtime_capability(instrument=cell[0], timeframe=cell[1])
        for cell in (("XAUUSD", "D1"), ("XAGUSD", "H1"), ("NDX", "H1"))
    }
    replay = {(key.instrument, key.timeframe) for key in CROSS_ASSET_SERIES_KEYS}
    assert ("XAUUSD", "D1") not in replay
    assert all((symbol, "H1") not in replay for symbol in ("XAGUSD", "NDX"))
    assert VERIFIED_CAPABILITIES is before
    for cell, capability in live_before.items():
        assert resolve_runtime_capability(instrument=cell[0], timeframe=cell[1]) == capability


def test_genuine_date_keys_null_volume_and_ohlc_are_enforced() -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    assert _bar(key, date(2022, 1, 3)).volume is None
    with pytest.raises(TypeError, match="date keys"):
        _bar(key, datetime(2022, 1, 3, tzinfo=UTC))
    with pytest.raises(ValueError, match="OHLC"):
        CrossAssetDatasetBar(
            provider=key.provider,
            instrument=key.instrument,
            asset_class=key.asset_class,
            timeframe="D1",
            key=date(2022, 1, 3),
            open=Decimal("110"), high=Decimal("105"), low=Decimal("100"),
            close=Decimal("101"), volume=None,
        )


def test_shared_boundary_deduplicates_exactly_and_rejects_conflict(tmp_path: Path) -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    paths = series_paths(tmp_path, key)
    state = CrossAssetSeriesState(key.instrument, key.timeframe, "IN_PROGRESS", "x", 0, 0, 0, None)
    write_cross_asset_state(paths, state)
    first = _bar(key, date(2022, 1, 3))
    state = append_cross_asset_page(paths, [first], state, next_window_start="x")
    state = append_cross_asset_page(
        paths,
        [first, _bar(key, date(2022, 1, 4))],
        state,
        next_window_start="x",
    )
    assert state.committed_candle_count == 2
    with pytest.raises(PersistedDatasetError, match="conflicting OHLC"):
        append_cross_asset_page(
            paths, [_bar(key, date(2022, 1, 4), close="100")], state,
            next_window_start="x",
        )


def test_duplicate_inside_one_provider_page_is_rejected(tmp_path: Path) -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    paths = series_paths(tmp_path, key)
    state = CrossAssetSeriesState(key.instrument, key.timeframe, "IN_PROGRESS", "x", 0, 0, 0, None)
    write_cross_asset_state(paths, state)
    bar = _bar(key, date(2022, 1, 3))
    with pytest.raises(PersistedDatasetError, match="duplicate"):
        append_cross_asset_page(paths, [bar, bar], state, next_window_start="x")


def test_crash_tail_is_truncated_to_checkpoint(tmp_path: Path) -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    paths = series_paths(tmp_path, key)
    state = CrossAssetSeriesState(key.instrument, key.timeframe, "IN_PROGRESS", "x", 0, 0, 0, None)
    write_cross_asset_state(paths, state)
    state = append_cross_asset_page(
        paths, [_bar(key, date(2022, 1, 3))], state, next_window_start="x"
    )
    with paths.partial.open("a", encoding="utf-8") as handle:
        handle.write("uncommitted crash tail")
    prepare_cross_asset_resume(paths, state)
    assert paths.partial.stat().st_size == state.committed_byte_offset


def test_session_aware_verification_records_missing_expected_sessions(tmp_path: Path) -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    _persist(tmp_path, key, [_bar(key, date(2022, 1, 3))])
    summary = verify_cross_asset_series(tmp_path, key)
    assert summary.session_policy == SESSION_POLICY_VERSION
    assert summary.candle_count == 1
    assert summary.expected_session_count > 700
    assert summary.gap_count == summary.expected_session_count - 1
    expected = set(dataset._expected_keys(key))
    assert date(2022, 11, 25) in expected  # early close still has a D1 bar.


def test_uncertain_otc_sunday_is_conservatively_expected_not_silently_closed() -> None:
    key = CrossAssetSeriesKey("EURUSD", "H1")
    expected = dataset._expected_keys(key)
    sunday = datetime(2022, 1, 2, tzinfo=UTC)
    assert sunday in expected


def test_twelve_data_identity_and_exchange_timezone_are_explicit_per_asset() -> None:
    expected_tickers = {
        "EURUSD": "EUR/USD",
        "GBPUSD": "GBP/USD",
        "USDJPY": "USD/JPY",
        "AUDUSD": "AUD/USD",
        "XAUUSD": "XAU/USD",
    }
    assert {
        instrument: TWELVE_DATA_CANDIDATES[instrument]
        for instrument in expected_tickers
    } == expected_tickers
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"):
        assert (
            twelve_data_exchange_timezone(CrossAssetSeriesKey(instrument, "H4"))
            == "Australia/Sydney"
        )
    with pytest.raises(ValueError, match="not provided by Twelve Data"):
        twelve_data_exchange_timezone(CrossAssetSeriesKey("SPX", "D1"))


@pytest.mark.parametrize(
    "year,month",
    [(2022, 1), (2022, 7), (2023, 1), (2023, 7), (2024, 1), (2024, 7)],
)
@pytest.mark.parametrize("timeframe", ["M1", "M5", "M15", "M30", "H1"])
def test_sub_h4_provider_grid_covers_2022_2024_and_matches_expected_keys(
    monkeypatch: pytest.MonkeyPatch, year: int, month: int, timeframe: str
) -> None:
    start = datetime(year, month, 4, 12, tzinfo=UTC)
    end = start + timedelta(hours=2)
    monkeypatch.setattr(dataset, "FROZEN_WINDOW_START", start)
    monkeypatch.setattr(dataset, "FROZEN_WINDOW_END", end)
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"):
        key = CrossAssetSeriesKey(instrument, timeframe)
        assert _bar(key, start).key == start
        with pytest.raises(ValueError, match=f"off the {timeframe} provider grid"):
            _bar(key, start + timedelta(seconds=1))
        expected = tuple(dataset._expected_keys(key))
        assert start in expected
        assert all(dataset._is_intraday_grid_key(key, value) for value in expected)


@pytest.mark.parametrize("year", [2022, 2023, 2024])
@pytest.mark.parametrize("instrument", ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"])
def test_h4_uses_sydney_local_anchor_in_january_and_july(
    instrument: str, year: int
) -> None:
    key = CrossAssetSeriesKey(instrument, "H4")
    for hour in (3, 7, 11, 15, 19, 23):
        january = datetime(year, 1, 4, hour, tzinfo=UTC)
        assert _bar(key, january).key == january
    for hour in (0, 4, 8, 12, 16, 20):
        july = datetime(year, 7, 4, hour, tzinfo=UTC)
        assert _bar(key, july).key == july
    with pytest.raises(ValueError, match="off the H4 provider grid"):
        _bar(key, datetime(year, 7, 4, 11, tzinfo=UTC))


@pytest.mark.parametrize(
    "transition,direction",
    [
        (datetime(2022, 4, 2, 16, tzinfo=UTC), "END"),
        (datetime(2022, 10, 1, 16, tzinfo=UTC), "START"),
        (datetime(2023, 4, 1, 16, tzinfo=UTC), "END"),
        (datetime(2023, 9, 30, 16, tzinfo=UTC), "START"),
        (datetime(2024, 4, 6, 16, tzinfo=UTC), "END"),
        (datetime(2024, 10, 5, 16, tzinfo=UTC), "START"),
    ],
)
def test_h4_grid_tracks_both_sydney_dst_transitions(
    transition: datetime, direction: str
) -> None:
    valid_offsets = (-1, 0, 4) if direction == "END" else (-4, 3)
    invalid_offset = 1 if direction == "END" else 0
    for instrument in ("EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "XAUUSD"):
        key = CrossAssetSeriesKey(instrument, "H4")
        assert all(
            dataset._is_intraday_grid_key(key, transition + timedelta(hours=offset))
            for offset in valid_offsets
        )
        assert not dataset._is_intraday_grid_key(
            key, transition + timedelta(hours=invalid_offset)
        )
        for timeframe in ("M1", "M5", "M15", "M30", "H1"):
            sub_h4 = CrossAssetSeriesKey(instrument, timeframe)
            assert dataset._is_intraday_grid_key(sub_h4, transition)
            assert not dataset._is_intraday_grid_key(
                sub_h4, transition + timedelta(seconds=1)
            )


def test_expected_h4_keys_use_same_contract_across_dst_and_year_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    key = CrossAssetSeriesKey("AUDUSD", "H4")
    for start in (
        datetime(2022, 1, 4, 0, tzinfo=UTC),
        datetime(2022, 7, 4, 0, tzinfo=UTC),
        datetime(2023, 1, 1, 0, tzinfo=UTC),
        datetime(2023, 7, 4, 0, tzinfo=UTC),
        datetime(2024, 1, 1, 0, tzinfo=UTC),
        datetime(2024, 7, 4, 0, tzinfo=UTC),
        datetime(2024, 12, 31, 0, tzinfo=UTC),
    ):
        monkeypatch.setattr(dataset, "FROZEN_WINDOW_START", start)
        monkeypatch.setattr(dataset, "FROZEN_WINDOW_END", start + timedelta(days=1))
        expected = tuple(dataset._expected_keys(key))
        assert expected
        assert all(dataset._is_intraday_grid_key(key, value) for value in expected)
        assert all(value.minute == value.second == value.microsecond == 0 for value in expected)


@pytest.mark.parametrize(
    "year,month",
    [(2022, 1), (2022, 7), (2023, 1), (2023, 7), (2024, 1), (2024, 7)],
)
def test_d1_stays_date_keyed_and_index_calendar_is_unaffected(
    monkeypatch: pytest.MonkeyPatch, year: int, month: int
) -> None:
    start = datetime(year, month, 1, tzinfo=UTC)
    monkeypatch.setattr(dataset, "FROZEN_WINDOW_START", start)
    monkeypatch.setattr(dataset, "FROZEN_WINDOW_END", start + timedelta(days=7))
    forex = CrossAssetSeriesKey("EURUSD", "D1")
    spx = CrossAssetSeriesKey("SPX", "D1")
    representative = date(year, month, 5)
    assert representative in tuple(dataset._expected_keys(forex))
    assert representative in tuple(dataset._expected_keys(spx))
    assert _bar(forex, representative).key == representative
    with pytest.raises(TypeError, match="date keys"):
        _bar(forex, datetime(year, month, 5, tzinfo=UTC))


def test_provider_free_series_hash_is_stable(tmp_path: Path) -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    _persist(tmp_path, key, [_bar(key, date(2022, 1, 3))])
    assert verify_cross_asset_series(tmp_path, key) == verify_cross_asset_series(tmp_path, key)


def test_composite_hash_is_deterministic_and_crypto_reference_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = CrossAssetSeriesKey("SPX", "D1")
    monkeypatch.setattr(dataset, "CROSS_ASSET_SERIES_KEYS", (key,))
    _persist(tmp_path, key, [_bar(key, date(2022, 1, 3))])
    first = seal_composite_manifest(tmp_path, crypto_dataset_hash=ACCEPTED_CRYPTO_DATASET_HASH)
    second = verify_composite_manifest(tmp_path, crypto_dataset_hash=ACCEPTED_CRYPTO_DATASET_HASH)
    assert first == second
    assert historical_replay_cells(
        tmp_path, crypto_dataset_hash=ACCEPTED_CRYPTO_DATASET_HASH
    ) == {("SPX", "D1")}
    assert "/Users/" not in str(first)
    with pytest.raises(PersistedDatasetError, match="hash reference mismatch"):
        seal_composite_manifest(tmp_path, crypto_dataset_hash="0" * 64)


def test_operator_refuses_repository_materialization(tmp_path: Path) -> None:
    script = (
        Path(__file__).resolve().parents[2]
        / "scripts"
        / "materialize_a10_cross_asset_dataset.py"
    )
    spec = importlib.util.spec_from_file_location("a10b3c_operator", script)
    assert spec is not None and spec.loader is not None
    runner = importlib.util.module_from_spec(spec)
    sys.modules["a10b3c_operator"] = runner
    spec.loader.exec_module(runner)
    with pytest.raises(runner.OperatorError, match="inside the repository"):
        runner.resolve_root(str(runner.REPO_ROOT / "data"))
    assert runner.resolve_root(str(tmp_path / "external")) == (tmp_path / "external").resolve()
