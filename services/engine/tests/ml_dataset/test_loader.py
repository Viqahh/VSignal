"""§36 local loader: schema/label version validation, frozen-feature-only
selection, finite-value validation, chronological order, holdout rejection."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_dataset.loader import LoaderError, load_labeled_feature_rows, load_ml_rows
from research.ml_dataset.protocol import MODEL_FEATURE_COLUMNS_V0_1, HoldoutAccessError
from research.ml_dataset.serialize import write_rows


def test_load_ml_rows_chronological_and_intact(ml_rows_btc, tmp_path):
    rows, *_ = ml_rows_btc
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)

    loaded = list(load_ml_rows(path))
    assert len(loaded) == len(rows)
    times = [r.analysis_open_time for r in loaded]
    assert times == sorted(times)
    # full row preserved, not flattened
    for r in loaded:
        assert set(r.features) == set(MODEL_FEATURE_COLUMNS_V0_1)
        assert isinstance(r.audit, dict)


def test_load_ml_rows_validates_schema_manifest(ml_rows_btc, tmp_path):
    rows, *_ = ml_rows_btc
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)
    bad_manifest = {"feature_schema_version": "ml-features-v9.9", "label_version": "x"}
    with pytest.raises(LoaderError):
        list(load_ml_rows(path, schema_manifest=bad_manifest))


def test_load_labeled_feature_rows_only_returns_frozen_features(ml_rows_btc, tmp_path):
    rows, *_ = ml_rows_btc
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)

    pairs = list(load_labeled_feature_rows(path, "WF1_TRAIN"))
    for features, label, row in pairs:
        assert set(features) == set(MODEL_FEATURE_COLUMNS_V0_1)
        assert label in (0, 1)
        assert row.label_available


def test_load_labeled_feature_rows_unknown_fold_raises(ml_rows_btc, tmp_path):
    rows, *_ = ml_rows_btc
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)
    with pytest.raises(LoaderError):
        list(load_labeled_feature_rows(path, "NOT_A_REAL_FOLD"))


def test_load_labeled_feature_rows_accepts_explicit_window(ml_rows_btc, tmp_path):
    rows, *_ = ml_rows_btc
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)
    window = (datetime(2022, 1, 1, tzinfo=UTC), datetime(2023, 1, 1, tzinfo=UTC))
    pairs = list(load_labeled_feature_rows(path, window))
    assert isinstance(pairs, list)


def test_loader_rejects_a_holdout_row(ml_rows_btc, tmp_path, monkeypatch):
    import research.ml_dataset.loader as loader_mod

    rows, *_ = ml_rows_btc
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)

    from research.ml_dataset import serialize as serialize_mod

    real_read_rows = serialize_mod.read_rows

    def _inject_holdout_row(p):
        out = list(real_read_rows(p))
        bad = out[0].__class__(
            **{**_kwargs(out[0]), "analysis_open_time": datetime(2026, 2, 1, tzinfo=UTC)}
        )
        out[0] = bad
        return out

    monkeypatch.setattr(loader_mod, "read_rows", _inject_holdout_row)
    with pytest.raises(HoldoutAccessError):
        list(load_ml_rows(path))


def _kwargs(row) -> dict:
    return {
        "row_id": row.row_id, "analysis_open_time": row.analysis_open_time,
        "analysis_close_time": row.analysis_close_time, "symbol": row.symbol,
        "timeframe": row.timeframe, "side": row.side, "segment": row.segment,
        "features": dict(row.features), "label_available": row.label_available,
        "label_tp1_success": row.label_tp1_success, "tp1_outcome": row.tp1_outcome,
        "audit": dict(row.audit),
    }
