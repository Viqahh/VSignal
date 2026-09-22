"""D145 §33 -- two-pass verification of a persisted dataset.

Builds a tiny but structurally valid dataset covering all 28 canonical
series over the real frozen window (one candle each, with the rest of the
window recorded as a genuine gap), then drives it through the accepted
A10B2A pass-1 scanner and pass-2 sealed hasher. Offline throughout.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    FROZEN_WINDOW_END,
    HistoricalDatasetManifest,
    canonical_timestamp,
)
from app.historical_evaluation.errors import (
    DatasetHashStreamError,
    PersistedDatasetError,
)
from app.historical_evaluation.persistence import (
    COMPLETE,
    SeriesState,
    encode_candle,
    init_snapshot,
    iter_persisted_series,
    series_paths,
    verify_persisted_dataset,
    write_series_state,
)

from .acquisition_helpers import to_ms
from .dataset_helpers import candle


def write_series(root: Path, key, candles, **state_overrides) -> None:
    """Persist one COMPLETE series directly, without a provider.

    D146: the checkpoint has to be a *plausible* completion — the cursor
    sits exactly at the frozen window end, because acquisition genuinely
    traversed the whole window, and the counts and last open time match
    the bytes written. Only one candle was observed in that window, which
    is a legitimate market gap, not an unfinished traversal.
    """
    paths = series_paths(root, key)
    paths.directory.mkdir(parents=True, exist_ok=True)
    text = "".join(encode_candle(item) for item in candles)
    paths.final.write_text(text, encoding="utf-8")
    state = SeriesState(
        symbol=key.symbol,
        timeframe=key.timeframe,
        status=COMPLETE,
        next_request_start_ms=to_ms(FROZEN_WINDOW_END),
        committed_byte_offset=len(text.encode("utf-8")),
        committed_candle_count=len(candles),
        last_open_time=(
            canonical_timestamp(candles[-1].open_time) if candles else None
        ),
    )
    if state_overrides:
        state = replace(state, **state_overrides)
    write_series_state(paths, state)


def build_dataset(root: Path) -> None:
    """A minimal valid dataset: one candle per series at the window start.

    Sparse on purpose -- every remaining bar of the frozen window is
    accounted for as a recorded trailing gap, which is exactly what the
    accepted manifest requires. Production invariants are not weakened to
    make the fixture convenient.
    """
    init_snapshot(root)
    for key in CANONICAL_SERIES_KEYS:
        write_series(
            root,
            key,
            [candle(timeframe=key.timeframe, index=0, symbol=key.symbol)],
        )


# --------------------------------------------------------------------------- #
# 25-28: the happy path produces a genuine sealed manifest
# --------------------------------------------------------------------------- #


def test_25_26_27_verification_produces_a_sealed_manifest(tmp_path):
    build_dataset(tmp_path)
    manifest = verify_persisted_dataset(tmp_path)

    assert isinstance(manifest, HistoricalDatasetManifest)
    # All 28 series, in canonical order, each non-empty.
    assert [(s.symbol, s.timeframe) for s in manifest.series_summaries] == [
        (k.symbol, k.timeframe) for k in CANONICAL_SERIES_KEYS
    ]
    assert all(s.candle_count == 1 for s in manifest.series_summaries)
    # The digest came from a real pass-2 run: the manifest carries the seal.
    assert manifest.dataset_hash == manifest.seal.digest
    assert len(manifest.dataset_hash) == 64


def test_28_repeated_verification_produces_the_same_hash(tmp_path):
    build_dataset(tmp_path)
    first = verify_persisted_dataset(tmp_path).dataset_hash
    second = verify_persisted_dataset(tmp_path).dataset_hash
    assert first == second


def test_29_encoding_differences_cannot_change_the_dataset_hash(tmp_path):
    """A hash-neutral field differing on disk must not move the digest."""
    build_dataset(tmp_path)
    baseline = verify_persisted_dataset(tmp_path).dataset_hash

    other = tmp_path / "other"
    init_snapshot(other)
    for key in CANONICAL_SERIES_KEYS:
        # quote_volume and trade_count are validated but excluded from the
        # accepted hash formula.
        write_series(
            other,
            key,
            [
                candle(
                    timeframe=key.timeframe,
                    index=0,
                    symbol=key.symbol,
                    quote_volume="987654",
                    trade_count=4242,
                )
            ],
        )
    assert verify_persisted_dataset(other).dataset_hash == baseline


# --------------------------------------------------------------------------- #
# 30-31: tampering is caught
# --------------------------------------------------------------------------- #


def test_30_tampering_with_candle_content_is_rejected(tmp_path):
    build_dataset(tmp_path)
    verify_persisted_dataset(tmp_path)

    # Change a hashed price on disk. Pass 1 now describes different data
    # than pass 2 will hash, and the sidecar no longer matches either.
    key = CANONICAL_SERIES_KEYS[0]
    paths = series_paths(tmp_path, key)
    paths.final.write_text(
        paths.final.read_text().replace('"close":"105"', '"close":"106"'),
        encoding="utf-8",
    )
    with pytest.raises(PersistedDatasetError, match="disagrees"):
        verify_persisted_dataset(tmp_path)


def test_30b_tampering_between_pass_1_and_pass_2_is_rejected(tmp_path, monkeypatch):
    """The two passes read the file twice; a change in between is caught by
    the accepted pass-2 topology comparison."""
    build_dataset(tmp_path)
    key = CANONICAL_SERIES_KEYS[0]
    paths = series_paths(tmp_path, key)

    original = iter_persisted_series
    calls = {"n": 0}

    def tampering_iter(root, series_key):
        calls["n"] += 1
        # After pass 1 has read this series, remove a candle from it.
        if series_key == key and calls["n"] > len(CANONICAL_SERIES_KEYS):
            paths.final.write_text("", encoding="utf-8")
        return original(root, series_key)

    monkeypatch.setattr(
        "app.historical_evaluation.persistence.iter_persisted_series", tampering_iter
    )
    with pytest.raises(DatasetHashStreamError):
        verify_persisted_dataset(tmp_path)


def test_31_a_tampered_manifest_sidecar_is_detected(tmp_path):
    build_dataset(tmp_path)
    manifest = verify_persisted_dataset(tmp_path)

    sidecar = tmp_path / "manifest.json"
    payload = json.loads(sidecar.read_text())
    assert payload["dataset_hash"] == manifest.dataset_hash
    payload["dataset_hash"] = "0" * 64
    sidecar.write_text(json.dumps(payload))

    with pytest.raises(PersistedDatasetError, match="disagrees"):
        verify_persisted_dataset(tmp_path)


def test_31b_the_sidecar_carries_no_seal_and_grants_no_trust(tmp_path):
    build_dataset(tmp_path)
    verify_persisted_dataset(tmp_path)

    payload = json.loads((tmp_path / "manifest.json").read_text())
    # The seal is evidence of a real pass-2 run; a file can never be that.
    assert "seal" not in payload
    assert not any("seal" in key for key in payload)

    # And with the candles gone, no manifest can be produced from the
    # sidecar alone.
    for key in CANONICAL_SERIES_KEYS:
        series_paths(tmp_path, key).final.unlink()
    with pytest.raises(PersistedDatasetError):
        verify_persisted_dataset(tmp_path)


# --------------------------------------------------------------------------- #
# 32: bounded memory
# --------------------------------------------------------------------------- #


def test_32_streaming_a_series_retains_no_candle_collection(tmp_path):
    build_dataset(tmp_path)
    key = CANONICAL_SERIES_KEYS[0]

    stream = iter_persisted_series(tmp_path, key)
    consumed = list(stream)
    assert len(consumed) == 1

    # The generator is exhausted and holds nothing: a second pass over the
    # same object yields nothing, and its frame is gone.
    assert list(stream) == []
    assert stream.gi_frame is None


def test_32b_verification_holds_only_metadata_between_passes(tmp_path):
    """Pass 1 retains scans, never candles."""
    import gc

    from app.market_data.models import Candle

    build_dataset(tmp_path)
    manifest = verify_persisted_dataset(tmp_path)

    # Nothing the manifest references is a Candle, or holds one.
    referents = gc.get_referents(manifest)
    assert not any(isinstance(item, Candle) for item in referents)
    for summary in manifest.series_summaries:
        assert not any(isinstance(v, Candle) for v in vars(summary).values())


def test_verification_requires_every_series_to_be_complete(tmp_path):
    build_dataset(tmp_path)
    key = CANONICAL_SERIES_KEYS[0]
    paths = series_paths(tmp_path, key)
    state_payload = json.loads(paths.state.read_text())
    state_payload["status"] = "IN_PROGRESS"
    paths.state.write_text(json.dumps(state_payload))

    with pytest.raises(PersistedDatasetError, match="expected a COMPLETE checkpoint"):
        verify_persisted_dataset(tmp_path)


# --------------------------------------------------------------------------- #
# D146 §13 (8-12) -- the verifier binds the checkpoint to the stream
# --------------------------------------------------------------------------- #


def corrupt_first_series_state(root: Path, **overrides) -> None:
    """Rewrite the first canonical series' checkpoint, leaving its candle
    file untouched."""
    key = CANONICAL_SERIES_KEYS[0]
    paths = series_paths(root, key)
    payload = json.loads(paths.state.read_text())
    payload.update(overrides)
    paths.state.write_text(json.dumps(payload))


def test_d146_08_a_checkpoint_count_that_disagrees_with_the_stream_is_rejected(tmp_path):
    build_dataset(tmp_path)
    corrupt_first_series_state(tmp_path, committed_candle_count=99)

    with pytest.raises(PersistedDatasetError, match="but the checkpoint committed"):
        verify_persisted_dataset(tmp_path)


def test_d146_09_a_checkpoint_last_open_that_disagrees_is_rejected(tmp_path):
    build_dataset(tmp_path)
    corrupt_first_series_state(
        tmp_path, last_open_time="2024-06-01T00:00:00.000000Z"
    )

    with pytest.raises(PersistedDatasetError, match="does not match"):
        verify_persisted_dataset(tmp_path)


@pytest.mark.parametrize(
    "value", ["2022-01-01T00:00:00Z", "not-a-timestamp", "2022-01-01 00:00:00.000000Z"]
)
def test_d146_10_a_malformed_last_open_time_is_rejected(tmp_path, value):
    build_dataset(tmp_path)
    corrupt_first_series_state(tmp_path, last_open_time=value)

    with pytest.raises(PersistedDatasetError, match="canonical"):
        verify_persisted_dataset(tmp_path)


def test_d146_10b_a_premature_completion_cursor_is_rejected(tmp_path):
    """The load-bearing case: a checkpoint that stopped early must not be
    reinterpreted as a legitimate trailing market gap."""
    build_dataset(tmp_path)
    corrupt_first_series_state(
        tmp_path, next_request_start_ms=to_ms(FROZEN_WINDOW_END) - 3_600_000
    )

    with pytest.raises(PersistedDatasetError, match="did not traverse the whole window"):
        verify_persisted_dataset(tmp_path)


def test_d146_11_the_28_series_fixture_uses_exact_frozen_end_cursors(tmp_path):
    build_dataset(tmp_path)
    for key in CANONICAL_SERIES_KEYS:
        payload = json.loads(series_paths(tmp_path, key).state.read_text())
        assert payload["next_request_start_ms"] == to_ms(FROZEN_WINDOW_END)
        assert payload["committed_candle_count"] == 1
        assert payload["last_open_time"] is not None


def test_d146_12_one_candle_plus_a_full_traversal_is_a_legitimate_gap(tmp_path):
    """A series whose traversal reached the window end but observed one
    candle is valid, and its remainder is recorded as a real gap. This is
    exactly what a premature completion must not be able to imitate."""
    build_dataset(tmp_path)
    manifest = verify_persisted_dataset(tmp_path)

    key = CANONICAL_SERIES_KEYS[0]
    summary = next(
        s
        for s in manifest.series_summaries
        if (s.symbol, s.timeframe) == (key.symbol, key.timeframe)
    )
    assert summary.candle_count == 1
    gaps = [
        gap
        for gap in manifest.gaps
        if (gap.symbol, gap.timeframe) == (key.symbol, key.timeframe)
    ]
    # One huge trailing gap covering the rest of the frozen window.
    assert len(gaps) == 1
    assert gaps[0].missing_bar_count > 1_000_000
