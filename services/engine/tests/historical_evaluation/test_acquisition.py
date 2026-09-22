"""D145 §31 -- acquisition orchestration. Every test is offline: the
provider is a deterministic fake and the clock and sleeper are injected.
Binance = 0."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.historical_evaluation.acquisition import (
    MAX_ATTEMPTS,
    PAGE_CANDLES,
    RETRY_DELAYS,
    _acquire_series,
    acquire_production_dataset,
)
from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    DATASET_SYMBOLS,
    DATASET_TIMEFRAMES,
    FROZEN_WINDOW_END,
    FROZEN_WINDOW_START,
    DatasetSeriesKey,
)
from app.historical_evaluation.errors import (
    HistoricalAcquisitionError,
    PersistedDatasetError,
)
from app.historical_evaluation.persistence import (
    COMPLETE,
    read_series_state,
    series_paths,
)
from app.market_data.errors import MarketDataInvalid
from app.trading_modes.domain import TIMEFRAME_TO_BINANCE_V2, interval_ms_v2

from .acquisition_helpers import (
    FakeProvider,
    RecordingSleeper,
    UnorderedProvider,
    fixed_clock,
    rate_limited,
    to_ms,
    unavailable,
)

KEY = DatasetSeriesKey("BTCUSDT", "H1")
H1_MS = interval_ms_v2("H1")
START = datetime(2022, 1, 1, tzinfo=UTC)


def run_series(tmp_path: Path, provider, *, key=KEY, hours_span=4, sleeper=None):
    """Drive one series over a short injected range."""
    _acquire_series(
        provider,
        tmp_path,
        key,
        window_start=START,
        window_end=START + timedelta(hours=hours_span),
        clock=fixed_clock(),
        sleeper=sleeper or RecordingSleeper(),
    )


def persisted_lines(tmp_path: Path, key=KEY) -> list[str]:
    paths = series_paths(tmp_path, key)
    target = paths.final if paths.final.exists() else paths.partial
    return [line for line in target.read_text().splitlines() if line]


# --------------------------------------------------------------------------- #
# 1-3: frozen universe, interval mapping, bounded half-open windows
# --------------------------------------------------------------------------- #


def test_01_production_universe_is_exactly_the_frozen_28_series():
    assert len(CANONICAL_SERIES_KEYS) == 28
    assert {key.symbol for key in CANONICAL_SERIES_KEYS} == set(DATASET_SYMBOLS)
    assert {key.timeframe for key in CANONICAL_SERIES_KEYS} == set(DATASET_TIMEFRAMES)


def test_01b_production_entry_point_exposes_no_universe_or_window_parameter():
    import inspect

    params = set(inspect.signature(acquire_production_dataset).parameters)
    assert params == {"provider", "root", "clock", "sleeper"}
    for forbidden in ("window_start", "window_end", "symbols", "timeframes", "provider_identity"):
        assert forbidden not in params


@pytest.mark.parametrize("timeframe", DATASET_TIMEFRAMES)
def test_02_every_timeframe_uses_the_accepted_v2_binance_interval(tmp_path, timeframe):
    key = DatasetSeriesKey("BTCUSDT", timeframe)
    seen: list[str] = []

    class IntervalSpy(FakeProvider):
        def fetch_klines(self, **kwargs):
            seen.append(kwargs["interval"])
            return super().fetch_klines(**kwargs)

    provider = IntervalSpy([], timeframe=timeframe)
    _acquire_series(
        provider,
        tmp_path,
        key,
        window_start=START,
        window_end=START + timedelta(seconds=interval_ms_v2(timeframe) // 1000),
        clock=fixed_clock(),
        sleeper=RecordingSleeper(),
    )
    assert seen == [TIMEFRAME_TO_BINANCE_V2[timeframe]]


def test_03_request_windows_are_half_open_and_bounded_to_one_page(tmp_path):
    # A span far wider than one page: every request must stay bounded.
    span_hours = PAGE_CANDLES + 50
    provider = FakeProvider([])
    run_series(tmp_path, provider, hours_span=span_hours)

    assert provider.requests, "expected bounded requests"
    for start_ms, end_ms in provider.requests:
        assert end_ms > start_ms
        assert (end_ms - start_ms) <= PAGE_CANDLES * H1_MS
    # Half-open and contiguous: each request begins where the last ended.
    for (_, previous_end), (next_start, _) in zip(
        provider.requests, provider.requests[1:], strict=False
    ):
        assert next_start == previous_end
    assert provider.requests[0][0] == to_ms(START)
    assert provider.requests[-1][1] == to_ms(START + timedelta(hours=span_hours))


# --------------------------------------------------------------------------- #
# 4-7: cursor rule, ordering, window/closed filter
# --------------------------------------------------------------------------- #


def test_04_a_non_empty_page_advances_from_last_open_time_plus_interval(tmp_path):
    # Two candles inside a 4-hour span; the page ends before the window end.
    opens = [to_ms(START), to_ms(START + timedelta(hours=1))]
    provider = FakeProvider(opens)
    run_series(tmp_path, provider, hours_span=4)

    # The second request starts exactly one interval past the last candle.
    assert provider.requests[1][0] == opens[-1] + H1_MS


def test_05_an_empty_page_advances_to_request_end_and_keeps_going(tmp_path):
    # A late candle after a long empty stretch: acquisition must cross the
    # gap rather than stop at the first empty range.
    span_hours = PAGE_CANDLES + 10
    late = to_ms(START + timedelta(hours=PAGE_CANDLES + 5))
    provider = FakeProvider([late])
    run_series(tmp_path, provider, hours_span=span_hours)

    assert len(persisted_lines(tmp_path)) == 1
    # The first (empty) page jumped a whole page-width, not one bar.
    assert provider.requests[0][1] == to_ms(START) + PAGE_CANDLES * H1_MS


def test_06_duplicate_or_backwards_open_times_are_rejected():
    """A duplicate or backwards open time that survives the provider layer
    is an error, never something to quietly repair."""
    from app.historical_evaluation.acquisition import _page_candles

    from .acquisition_helpers import kline_row

    first = to_ms(START)
    second = to_ms(START + timedelta(hours=1))

    def page(rows, previous=None):
        return _page_candles(
            rows,
            key=KEY,
            fetched_at=datetime(2026, 1, 1, tzinfo=UTC),
            window_start=START,
            window_end=START + timedelta(hours=4),
            previous_open_time=previous,
        )

    # Same open time twice inside one page.
    with pytest.raises(HistoricalAcquisitionError, match="non-advancing open time"):
        page([kline_row(first, H1_MS), kline_row(first, H1_MS)])

    # A page that steps back behind what a previous page already committed.
    with pytest.raises(HistoricalAcquisitionError, match="non-advancing open time"):
        page([kline_row(first, H1_MS)], previous=START + timedelta(hours=1))

    # The well-formed ascending case still passes.
    assert len(page([kline_row(first, H1_MS), kline_row(second, H1_MS)])) == 2


def test_06b_provider_response_order_is_not_dataset_authority(tmp_path):
    opens = [to_ms(START), to_ms(START + timedelta(hours=1))]
    provider = UnorderedProvider(opens)
    run_series(tmp_path, provider, hours_span=2)

    lines = persisted_lines(tmp_path)
    assert len(lines) == 2
    # Persisted ascending regardless of the order the provider replied in.
    assert '"open_time":"2022-01-01T00:00:00.000000Z"' in lines[0]
    assert '"open_time":"2022-01-01T01:00:00.000000Z"' in lines[1]


def test_07_out_of_window_candles_are_not_persisted(tmp_path):
    inside = to_ms(START)
    before = to_ms(START - timedelta(hours=1))
    after = to_ms(START + timedelta(hours=2))

    class LeakyProvider(FakeProvider):
        def fetch_klines(self, **kwargs):
            from .acquisition_helpers import kline_row

            self.requests.append((kwargs["start_ms"], kwargs["end_ms"]))
            # A boundary row outside the requested range must never leak.
            return [kline_row(ms, H1_MS) for ms in (before, inside, after)]

    provider = LeakyProvider([])
    run_series(tmp_path, provider, hours_span=2)

    lines = persisted_lines(tmp_path)
    assert len(lines) == 1
    assert '"open_time":"2022-01-01T00:00:00.000000Z"' in lines[0]


def test_07b_unclosed_candles_are_not_persisted(tmp_path):
    # fetched_at before the candle's close => is_closed False.
    opens = [to_ms(START)]
    provider = FakeProvider(opens)
    _acquire_series(
        provider,
        tmp_path,
        KEY,
        window_start=START,
        window_end=START + timedelta(hours=2),
        clock=lambda: START,  # before the first candle closes
        sleeper=RecordingSleeper(),
    )
    assert persisted_lines(tmp_path) == []


# --------------------------------------------------------------------------- #
# 8-14: commits, retries, idempotence
# --------------------------------------------------------------------------- #


def test_08_a_successful_page_writes_one_durable_committed_prefix(tmp_path):
    provider = FakeProvider([to_ms(START)])
    run_series(tmp_path, provider, hours_span=2)

    paths = series_paths(tmp_path, KEY)
    state = read_series_state(paths, KEY)
    assert state is not None
    assert state.committed_candle_count == 1
    assert state.committed_byte_offset == paths.final.stat().st_size


@pytest.mark.parametrize("failures", [rate_limited(1), unavailable(1), rate_limited(3)])
def test_09_10_transient_provider_failures_are_retried(tmp_path, failures):
    sleeper = RecordingSleeper()
    provider = FakeProvider([to_ms(START)], failures=list(failures))
    run_series(tmp_path, provider, hours_span=2, sleeper=sleeper)

    assert len(persisted_lines(tmp_path)) == 1
    assert sleeper.delays == list(RETRY_DELAYS[: len(failures)])


def test_11_market_data_invalid_is_not_retried(tmp_path):
    sleeper = RecordingSleeper()
    provider = FakeProvider([to_ms(START)], failures=[MarketDataInvalid("bad row")])
    with pytest.raises(MarketDataInvalid):
        run_series(tmp_path, provider, hours_span=2, sleeper=sleeper)
    assert sleeper.delays == []
    assert provider.call_count == 1


def test_12_retry_exhaustion_fails_without_moving_the_checkpoint(tmp_path):
    sleeper = RecordingSleeper()
    provider = FakeProvider([to_ms(START)], failures=rate_limited(MAX_ATTEMPTS))
    with pytest.raises(HistoricalAcquisitionError) as exc:
        run_series(tmp_path, provider, hours_span=2, sleeper=sleeper)
    assert isinstance(exc.value.__cause__, Exception)
    assert len(sleeper.delays) == MAX_ATTEMPTS - 1
    assert provider.call_count == MAX_ATTEMPTS

    state = read_series_state(series_paths(tmp_path, KEY), KEY)
    assert state is not None
    assert state.committed_byte_offset == 0
    assert state.committed_candle_count == 0
    assert state.next_request_start_ms == to_ms(START)


def test_13_repeating_after_a_committed_page_creates_no_duplicate(tmp_path):
    opens = [to_ms(START), to_ms(START + timedelta(hours=1))]
    run_series(tmp_path, FakeProvider(opens), hours_span=2)
    first = persisted_lines(tmp_path)

    # Running the same range again must reuse the COMPLETE series.
    second_provider = FakeProvider(opens)
    run_series(tmp_path, second_provider, hours_span=2)
    assert persisted_lines(tmp_path) == first
    assert second_provider.call_count == 0


def test_14_a_completed_series_is_not_fetched_again(tmp_path):
    run_series(tmp_path, FakeProvider([to_ms(START)]), hours_span=2)
    state = read_series_state(series_paths(tmp_path, KEY), KEY)
    assert state is not None and state.status == COMPLETE

    provider = FakeProvider([to_ms(START)])
    run_series(tmp_path, provider, hours_span=2)
    assert provider.call_count == 0


def test_14b_production_traversal_covers_the_canonical_order(tmp_path, monkeypatch):
    """The public entry point walks all 28 keys in canonical order."""
    visited: list[DatasetSeriesKey] = []

    def fake_acquire(provider, root, key, **kwargs):
        visited.append(key)
        assert kwargs["window_start"] == FROZEN_WINDOW_START
        assert kwargs["window_end"] == FROZEN_WINDOW_END

    monkeypatch.setattr(
        "app.historical_evaluation.acquisition._acquire_series", fake_acquire
    )
    acquire_production_dataset(FakeProvider([]), tmp_path, clock=fixed_clock())
    assert visited == list(CANONICAL_SERIES_KEYS)


# --------------------------------------------------------------------------- #
# D146 §13 -- a COMPLETE checkpoint must prove completion
# --------------------------------------------------------------------------- #


def complete_state(tmp_path: Path, **overrides):
    """Drive a short series to COMPLETE, then return its paths and state."""
    run_series(tmp_path, FakeProvider([to_ms(START)]), hours_span=2)
    paths = series_paths(tmp_path, KEY)
    state = read_series_state(paths, KEY)
    assert state is not None and state.status == COMPLETE
    if overrides:
        from dataclasses import replace

        state = replace(state, **overrides)
        from app.historical_evaluation.persistence import write_series_state

        write_series_state(paths, state)
    return paths, state


def rerun(tmp_path: Path, provider=None):
    provider = provider or FakeProvider([to_ms(START)])
    run_series(tmp_path, provider, hours_span=2)
    return provider


def test_d146_01_a_valid_complete_series_is_reused_with_zero_provider_calls(tmp_path):
    complete_state(tmp_path)
    provider = rerun(tmp_path)
    assert provider.call_count == 0


def test_d146_02_a_cursor_before_the_window_end_is_rejected(tmp_path):
    # The classic premature completion: traversal stopped early, which
    # would otherwise look exactly like a trailing market gap.
    complete_state(tmp_path, next_request_start_ms=to_ms(START))
    with pytest.raises(PersistedDatasetError, match="did not traverse the whole window"):
        rerun(tmp_path)


def test_d146_03_a_cursor_after_the_window_end_is_rejected(tmp_path):
    complete_state(tmp_path, next_request_start_ms=to_ms(START + timedelta(hours=99)))
    with pytest.raises(PersistedDatasetError, match="did not traverse the whole window"):
        rerun(tmp_path)


def test_d146_04_a_missing_final_file_is_rejected(tmp_path):
    paths, _ = complete_state(tmp_path)
    paths.final.unlink()
    with pytest.raises(PersistedDatasetError, match="candle file is missing"):
        rerun(tmp_path)


def test_d146_05_a_leftover_partial_file_is_rejected(tmp_path):
    paths, _ = complete_state(tmp_path)
    paths.partial.write_text("leftover\n", encoding="utf-8")
    with pytest.raises(PersistedDatasetError, match="partial candle file is still present"):
        rerun(tmp_path)


def test_d146_06_a_final_file_shorter_than_the_committed_offset_is_rejected(tmp_path):
    paths, state = complete_state(tmp_path)
    with paths.final.open("r+b") as handle:
        handle.truncate(state.committed_byte_offset - 5)
    with pytest.raises(PersistedDatasetError, match="but the checkpoint committed"):
        rerun(tmp_path)


def test_d146_07_a_final_file_longer_than_the_committed_offset_is_rejected(tmp_path):
    paths, _ = complete_state(tmp_path)
    with paths.final.open("a", encoding="utf-8") as handle:
        handle.write("extra\n")
    with pytest.raises(PersistedDatasetError, match="but the checkpoint committed"):
        rerun(tmp_path)


def test_d146_07b_a_broken_complete_series_is_not_silently_refetched(tmp_path):
    paths, _ = complete_state(tmp_path)
    paths.final.unlink()
    provider = FakeProvider([to_ms(START)])
    with pytest.raises(PersistedDatasetError):
        run_series(tmp_path, provider, hours_span=2)
    # It failed loudly rather than quietly re-downloading the series.
    assert provider.call_count == 0


def test_d146_07c_completion_crash_recovery_requires_the_exact_end_cursor(tmp_path):
    """The narrow IN_PROGRESS recovery accepts only an exact end cursor.

    A cursor short of the end means the rest of the window was never
    requested; a cursor past it means the checkpoint describes a window
    this dataset does not have. Neither is a completion to finish.
    """
    from dataclasses import replace

    from app.historical_evaluation.persistence import (
        IN_PROGRESS,
        resolve_completion_crash,
    )

    paths, state = complete_state(tmp_path)
    window_end = START + timedelta(hours=2)
    crashed = replace(state, status=IN_PROGRESS)
    assert paths.final.exists() and not paths.partial.exists()

    # Exactly at the end: recovered without touching the provider.
    assert resolve_completion_crash(paths, crashed, window_end=window_end) is not None

    for cursor in (to_ms(START), to_ms(START + timedelta(hours=99))):
        assert (
            resolve_completion_crash(
                paths, replace(crashed, next_request_start_ms=cursor), window_end=window_end
            )
            is None
        )


# --------------------------------------------------------------------------- #
# D146 §14 -- the accepted validator runs before a durable commit
# --------------------------------------------------------------------------- #


class InvalidCandleProvider(FakeProvider):
    """Returns a row that parses cleanly but is not a valid candle."""

    def __init__(self, row_mutator, **kwargs):
        super().__init__([to_ms(START)], **kwargs)
        self._mutate = row_mutator

    def fetch_klines(self, **kwargs):
        rows = super().fetch_klines(**kwargs)
        return [self._mutate(list(row)) for row in rows]


def _high_below_open(row):
    row[2] = "1.00000000"  # high far below open/close
    return row


def _negative_volume(row):
    row[5] = "-1.00000000"
    return row


@pytest.mark.parametrize(
    "mutator,match",
    [
        (_high_below_open, "high .* below"),
        (_negative_volume, "negative volume"),
    ],
)
def test_d146_13_14_an_invalid_candle_is_rejected_before_commit(tmp_path, mutator, match):
    provider = InvalidCandleProvider(mutator)
    with pytest.raises(MarketDataInvalid, match=match):
        run_series(tmp_path, provider, hours_span=2)

    # Nothing invalid reached disk, and the checkpoint never moved.
    paths = series_paths(tmp_path, KEY)
    state = read_series_state(paths, KEY)
    assert state is not None
    assert state.committed_byte_offset == 0
    assert state.committed_candle_count == 0
    assert state.next_request_start_ms == to_ms(START)
    assert not paths.final.exists()
    assert not paths.partial.exists() or paths.partial.stat().st_size == 0


def test_d146_15_16_a_validation_failure_is_not_retried(tmp_path):
    sleeper = RecordingSleeper()
    provider = InvalidCandleProvider(_high_below_open)
    with pytest.raises(MarketDataInvalid):
        run_series(tmp_path, provider, hours_span=2, sleeper=sleeper)
    assert sleeper.delays == []
    assert provider.call_count == 1


def test_d146_17_valid_pages_remain_committable(tmp_path):
    run_series(tmp_path, FakeProvider([to_ms(START)]), hours_span=2)
    assert len(persisted_lines(tmp_path)) == 1


def test_d146_18_a_discontinuous_series_is_still_accepted_as_gaps(tmp_path):
    """Missing intervals are evidence, not a validation failure: the
    per-candle validator must not reject a legitimately gapped series."""
    opens = [to_ms(START), to_ms(START + timedelta(hours=3))]
    run_series(tmp_path, FakeProvider(opens), hours_span=4)
    assert len(persisted_lines(tmp_path)) == 2
