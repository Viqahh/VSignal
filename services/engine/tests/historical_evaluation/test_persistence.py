"""D145 §32 -- persistence round-trip, checkpoint and crash recovery.
All offline: temporary directories and synthetic candles only."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from app.historical_evaluation.acquisition import _acquire_series
from app.historical_evaluation.dataset import DatasetSeriesKey
from app.historical_evaluation.errors import PersistedDatasetError
from app.historical_evaluation.persistence import (
    COMPLETE,
    IN_PROGRESS,
    SeriesState,
    append_page,
    complete_series,
    decode_candle,
    encode_candle,
    init_snapshot,
    iter_persisted_series,
    prepare_resume,
    read_series_state,
    read_snapshot,
    series_paths,
    write_series_state,
)

from .acquisition_helpers import (
    FakeProvider,
    RecordingSleeper,
    fixed_clock,
    to_ms,
)
from .dataset_helpers import candle

KEY = DatasetSeriesKey("BTCUSDT", "H1")
START = datetime(2022, 1, 1, tzinfo=UTC)


def a_candle(**overrides):
    return candle(**overrides)


# --------------------------------------------------------------------------- #
# 15-17: exact round-trip
# --------------------------------------------------------------------------- #


def test_15_every_candle_field_survives_the_round_trip():
    original = a_candle()
    restored = decode_candle(encode_candle(original), symbol="BTCUSDT", timeframe="H1")
    assert restored == original
    # Field by field, so a silently-dropped field cannot hide behind ==.
    for field in type(original).model_fields:
        assert getattr(restored, field) == getattr(original, field), field


def test_16_decimal_precision_and_exponent_survive_exactly():
    original = a_candle(volume="1.00000000", close="105.12345678")
    restored = decode_candle(encode_candle(original), symbol="BTCUSDT", timeframe="H1")
    # Not just numeric equality: the stored exponent survives too.
    assert str(restored.volume) == "1.00000000"
    assert str(restored.close) == "105.12345678"
    assert restored.volume.as_tuple() == Decimal("1.00000000").as_tuple()


def test_17_canonical_utc_timestamps_survive_exactly():
    original = a_candle()
    line = encode_candle(original)
    assert '"open_time":"2022-01-01T00:00:00.000000Z"' in line
    restored = decode_candle(line, symbol="BTCUSDT", timeframe="H1")
    for field in ("open_time", "close_time", "fetched_at"):
        value = getattr(restored, field)
        assert value == getattr(original, field)
        assert value.tzinfo is not None
        assert value.utcoffset() == timedelta(0)


# --------------------------------------------------------------------------- #
# 18, 24: rejected records
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    "line,match",
    [
        ("{not json", "not valid JSON"),
        ('{"provider":"BINANCE"}', "shape is wrong"),
        ("[]", "not an object"),
    ],
)
def test_18_malformed_records_are_rejected(line, match):
    with pytest.raises(PersistedDatasetError, match=match):
        decode_candle(line, symbol="BTCUSDT", timeframe="H1")


def test_18b_truncated_line_is_rejected():
    line = encode_candle(a_candle()).strip()
    with pytest.raises(PersistedDatasetError, match="not valid JSON"):
        decode_candle(line[: len(line) // 2], symbol="BTCUSDT", timeframe="H1")


def _mutated(field: str, value) -> str:
    import json

    record = json.loads(encode_candle(a_candle()))
    if value is None:
        record.pop(field)
    else:
        record[field] = value
    return json.dumps(record)


@pytest.mark.parametrize(
    "field,value,match",
    [
        ("open_time", "2022-01-01T00:00:00Z", "canonical"),
        ("open_time", "2022-01-01 00:00:00.000000Z", "canonical"),
        ("fetched_at", "not-a-time", "canonical"),
        ("open", 100, "decimal string"),
        ("open", "not-a-decimal", "not a valid decimal"),
        ("volume", "NaN", "not finite"),
        ("trade_count", True, "not an integer"),
        ("trade_count", "7", "not an integer"),
        ("is_closed", 1, "not a boolean"),
        ("provider", "KRAKEN", "provider/market"),
        ("market", "EQUITY", "provider/market"),
        ("open_time", None, "shape is wrong"),
    ],
)
def test_18c_unsafe_record_contents_are_rejected(field, value, match):
    with pytest.raises(PersistedDatasetError, match=match):
        decode_candle(_mutated(field, value), symbol="BTCUSDT", timeframe="H1")


def test_24_wrong_symbol_or_timeframe_in_a_record_is_rejected():
    line = encode_candle(a_candle())
    with pytest.raises(PersistedDatasetError, match="was read from"):
        decode_candle(line, symbol="ETHUSDT", timeframe="H1")
    with pytest.raises(PersistedDatasetError, match="was read from"):
        decode_candle(line, symbol="BTCUSDT", timeframe="M5")


# --------------------------------------------------------------------------- #
# 19-21: checkpoint reconciliation
# --------------------------------------------------------------------------- #


def _started(tmp_path: Path) -> tuple:
    paths = series_paths(tmp_path, KEY)
    state = SeriesState(
        symbol="BTCUSDT",
        timeframe="H1",
        status=IN_PROGRESS,
        next_request_start_ms=to_ms(START),
        committed_byte_offset=0,
        committed_candle_count=0,
        last_open_time=None,
    )
    write_series_state(paths, state)
    state = append_page(
        paths, [a_candle(index=0)], state, next_request_start_ms=to_ms(START) + 3_600_000
    )
    return paths, state


def test_19_a_file_shorter_than_the_committed_offset_is_corruption(tmp_path):
    paths, state = _started(tmp_path)
    with paths.partial.open("r+b") as handle:
        handle.truncate(state.committed_byte_offset - 10)
    with pytest.raises(PersistedDatasetError, match="data was lost"):
        prepare_resume(paths, state)


def test_20_an_uncommitted_tail_is_truncated_away(tmp_path):
    paths, state = _started(tmp_path)
    with paths.partial.open("a", encoding="utf-8") as handle:
        handle.write(encode_candle(a_candle(index=1)))
    assert paths.partial.stat().st_size > state.committed_byte_offset

    prepare_resume(paths, state)
    assert paths.partial.stat().st_size == state.committed_byte_offset
    # Exactly the committed prefix survives -- the crash tail is gone.
    assert len(paths.partial.read_text().splitlines()) == 1


def test_21_resume_continues_from_the_checkpoint_cursor(tmp_path):
    opens = [to_ms(START + timedelta(hours=h)) for h in range(4)]

    # Interrupt after the first page by failing the second range.
    class OnePageThenStop(FakeProvider):
        def fetch_klines(self, **kwargs):
            if self.call_count >= 1:
                raise KeyboardInterrupt("simulated interruption")
            return super().fetch_klines(**kwargs)

    provider = OnePageThenStop(opens[:1])
    with pytest.raises(KeyboardInterrupt):
        _acquire_series(
            provider,
            tmp_path,
            KEY,
            window_start=START,
            window_end=START + timedelta(hours=4),
            clock=fixed_clock(),
            sleeper=RecordingSleeper(),
        )
    # The first page committed before the interruption, so the checkpoint
    # points past it and the durable prefix survives.
    state = read_series_state(series_paths(tmp_path, KEY), KEY)
    assert state is not None
    assert state.committed_candle_count == 1
    assert state.next_request_start_ms == to_ms(START + timedelta(hours=1))

    # Resuming with a working provider completes the series once.
    _acquire_series(
        FakeProvider(opens),
        tmp_path,
        KEY,
        window_start=START,
        window_end=START + timedelta(hours=4),
        clock=fixed_clock(),
        sleeper=RecordingSleeper(),
    )
    assert len(list(iter_persisted_series(tmp_path, KEY))) == 4


def test_21b_resume_after_a_committed_page_refetches_only_the_remainder(tmp_path):
    opens = [to_ms(START + timedelta(hours=h)) for h in range(4)]
    paths = series_paths(tmp_path, KEY)

    # Commit the first two candles by hand, then resume.
    state = SeriesState(
        symbol="BTCUSDT",
        timeframe="H1",
        status=IN_PROGRESS,
        next_request_start_ms=to_ms(START),
        committed_byte_offset=0,
        committed_candle_count=0,
        last_open_time=None,
    )
    write_series_state(paths, state)
    append_page(
        paths,
        [a_candle(index=0), a_candle(index=1)],
        state,
        next_request_start_ms=opens[2],
    )

    provider = FakeProvider(opens)
    _acquire_series(
        provider,
        tmp_path,
        KEY,
        window_start=START,
        window_end=START + timedelta(hours=4),
        clock=fixed_clock(),
        sleeper=RecordingSleeper(),
    )
    # Resumed from the checkpoint, so the first request starts at hour 2.
    assert provider.requests[0][0] == opens[2]
    candles = list(iter_persisted_series(tmp_path, KEY))
    assert [c.open_time for c in candles] == [
        START + timedelta(hours=h) for h in range(4)
    ]


# --------------------------------------------------------------------------- #
# 22: completion crash recovery
# --------------------------------------------------------------------------- #


def test_22_crash_between_rename_and_complete_state_is_recovered(tmp_path):
    opens = [to_ms(START)]
    _acquire_series(
        FakeProvider(opens),
        tmp_path,
        KEY,
        window_start=START,
        window_end=START + timedelta(hours=2),
        clock=fixed_clock(),
        sleeper=RecordingSleeper(),
    )
    paths = series_paths(tmp_path, KEY)
    done = read_series_state(paths, KEY)
    assert done is not None and done.status == COMPLETE

    # Rewind the checkpoint to IN_PROGRESS, as a crash after the rename
    # but before the COMPLETE write would leave it.
    write_series_state(
        paths,
        SeriesState(
            symbol=done.symbol,
            timeframe=done.timeframe,
            status=IN_PROGRESS,
            next_request_start_ms=done.next_request_start_ms,
            committed_byte_offset=done.committed_byte_offset,
            committed_candle_count=done.committed_candle_count,
            last_open_time=done.last_open_time,
        ),
    )
    assert paths.final.exists() and not paths.partial.exists()

    provider = FakeProvider(opens)
    _acquire_series(
        provider,
        tmp_path,
        KEY,
        window_start=START,
        window_end=START + timedelta(hours=2),
        clock=fixed_clock(),
        sleeper=RecordingSleeper(),
    )
    # Recovered without touching the provider.
    assert provider.call_count == 0
    recovered = read_series_state(paths, KEY)
    assert recovered is not None and recovered.status == COMPLETE


def test_22b_completion_recovery_is_refused_when_sizes_disagree(tmp_path):
    from app.historical_evaluation.persistence import resolve_completion_crash

    paths = series_paths(tmp_path, KEY)
    paths.directory.mkdir(parents=True)
    paths.final.write_text(encode_candle(a_candle()))
    state = SeriesState(
        symbol="BTCUSDT",
        timeframe="H1",
        status=IN_PROGRESS,
        next_request_start_ms=to_ms(START + timedelta(hours=2)),
        committed_byte_offset=999_999,
        committed_candle_count=1,
        last_open_time=None,
    )
    assert resolve_completion_crash(
        paths, state, window_end=START + timedelta(hours=2)
    ) is None


# --------------------------------------------------------------------------- #
# 23: snapshot compatibility
# --------------------------------------------------------------------------- #


def test_23_snapshot_round_trips_and_is_idempotent(tmp_path):
    init_snapshot(tmp_path)
    first = read_snapshot(tmp_path)
    init_snapshot(tmp_path)
    assert read_snapshot(tmp_path) == first


@pytest.mark.parametrize(
    "field,value",
    [
        ("storage_format_version", 2),
        ("dataset_version", "historical-dataset-v9.9"),
        ("provider_identity", "SOMEWHERE_ELSE"),
        ("window_start", "2023-01-01T00:00:00.000000Z"),
        ("window_end", "2026-01-01T00:00:00.000000Z"),
        ("series", [["BTCUSDT", "H1"]]),
    ],
)
def test_23b_incompatible_snapshot_metadata_is_rejected(tmp_path, field, value):
    import json

    init_snapshot(tmp_path)
    path = tmp_path / "snapshot.json"
    payload = json.loads(path.read_text())
    payload[field] = value
    path.write_text(json.dumps(payload))

    with pytest.raises(PersistedDatasetError, match="incompatible"):
        read_snapshot(tmp_path)
    with pytest.raises(PersistedDatasetError, match="incompatible"):
        init_snapshot(tmp_path)


def test_23c_a_missing_snapshot_is_rejected(tmp_path):
    with pytest.raises(PersistedDatasetError, match="missing"):
        read_snapshot(tmp_path)


def test_23d_a_checkpoint_for_another_series_is_rejected(tmp_path):
    paths = series_paths(tmp_path, KEY)
    write_series_state(
        paths,
        SeriesState(
            symbol="ETHUSDT",
            timeframe="H1",
            status=IN_PROGRESS,
            next_request_start_ms=0,
            committed_byte_offset=0,
            committed_candle_count=0,
            last_open_time=None,
        ),
    )
    with pytest.raises(PersistedDatasetError, match="describes"):
        read_series_state(paths, KEY)


def test_23e_streaming_an_incomplete_series_is_rejected(tmp_path):
    with pytest.raises(PersistedDatasetError, match="no completed candle file"):
        list(iter_persisted_series(tmp_path, KEY))


def test_complete_series_is_reusable_across_runs(tmp_path):
    paths, state = _started(tmp_path)
    complete_series(paths, state)
    assert paths.final.exists() and not paths.partial.exists()
    reread = read_series_state(paths, KEY)
    assert reread is not None and reread.status == COMPLETE
