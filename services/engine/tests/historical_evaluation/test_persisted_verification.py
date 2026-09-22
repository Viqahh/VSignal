"""D145 §33 -- two-pass verification of a persisted dataset.

Builds a tiny but structurally valid dataset covering all 28 canonical
series over the real frozen window (one candle each, with the rest of the
window recorded as a genuine gap), then drives it through the accepted
A10B2A pass-1 scanner and pass-2 sealed hasher. Offline throughout.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.historical_evaluation.dataset import (
    CANONICAL_SERIES_KEYS,
    FROZEN_WINDOW_START,
    HistoricalDatasetManifest,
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


def write_series(root: Path, key, candles) -> None:
    """Persist one COMPLETE series directly, without a provider."""
    paths = series_paths(root, key)
    paths.directory.mkdir(parents=True, exist_ok=True)
    text = "".join(encode_candle(item) for item in candles)
    paths.final.write_text(text, encoding="utf-8")
    write_series_state(
        paths,
        SeriesState(
            symbol=key.symbol,
            timeframe=key.timeframe,
            status=COMPLETE,
            next_request_start_ms=to_ms(FROZEN_WINDOW_START),
            committed_byte_offset=len(text.encode("utf-8")),
            committed_candle_count=len(candles),
            last_open_time=None,
        ),
    )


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

    with pytest.raises(PersistedDatasetError, match="not COMPLETE"):
        verify_persisted_dataset(tmp_path)
