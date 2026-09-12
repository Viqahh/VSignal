"""§4, §6 accepted-dataset identity verification and the R2B development-time
guard. Uses small synthetic rows written through the real accepted R2A
serializer (never a second serialization format)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.r2_dataset.loader import ALLOWED_FOLD_SPECS
from research.r2_dataset.serialize import dataset_version, write_rows
from research.r2_model.data import (
    DatasetVerificationError,
    load_development_fold,
    verify_accepted_dataset,
)
from research.r2_model.protocol import (
    HOLDOUT_START,
    R2BoundaryError,
    reject_non_development_timestamp,
)

from .conftest import make_fold_rows


@pytest.fixture
def small_r2a_rows_path(tmp_path):
    rows = make_fold_rows(50, start=datetime(2022, 6, 1, tzinfo=UTC), seed=1)
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)
    return path, rows


def test_dataset_hash_mismatch_raises_by_default(small_r2a_rows_path):
    path, _rows = small_r2a_rows_path
    with pytest.raises(DatasetVerificationError):
        verify_accepted_dataset(path)


def test_dataset_hash_accepted_when_matching(small_r2a_rows_path, monkeypatch):
    path, rows = small_r2a_rows_path
    actual = dataset_version(rows)
    import research.r2_model.data as data_mod

    monkeypatch.setattr(data_mod, "ACCEPTED_R2_DATASET_VERSION", actual)
    version, count = verify_accepted_dataset(path)
    assert version == actual
    assert count == len(rows)


def test_load_development_fold_rejects_unknown_fold_spec(small_r2a_rows_path):
    path, _rows = small_r2a_rows_path
    with pytest.raises(DatasetVerificationError):
        load_development_fold(path, "INTERNAL_TEST", strict=False)


def test_load_development_fold_accepts_wf_fold_specs(small_r2a_rows_path):
    path, _rows = small_r2a_rows_path
    rows = load_development_fold(path, "WF1_TRAIN", strict=False)
    assert isinstance(rows, list)
    for r in rows:
        assert r.analysis_open_time < datetime(2025, 1, 1, tzinfo=UTC)


def test_load_development_fold_strict_row_count_mismatch_raises(small_r2a_rows_path):
    path, _rows = small_r2a_rows_path
    with pytest.raises(DatasetVerificationError):
        load_development_fold(path, "WF1_TRAIN", strict=True)


def test_reject_non_development_timestamp_rejects_2025():
    with pytest.raises(R2BoundaryError):
        reject_non_development_timestamp(datetime(2025, 1, 1, tzinfo=UTC))


def test_reject_non_development_timestamp_accepts_development_window():
    reject_non_development_timestamp(datetime(2024, 12, 31, tzinfo=UTC))


def test_no_allowed_fold_spec_window_reaches_2026_holdout():
    from research.r2_dataset.loader import _FOLD_WINDOWS

    for spec in ALLOWED_FOLD_SPECS:
        _start, end = _FOLD_WINDOWS[spec]
        assert end <= HOLDOUT_START
