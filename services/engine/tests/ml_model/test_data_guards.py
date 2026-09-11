"""§6 guards: no INTERNAL_REFIT/INTERNAL_TEST loader call, no 2025+ row
accepted, and Phase 11's own 2026 holdout guard is still enforced — using a
real (small, synthetic) Phase 11 dataset file, not hand-built rows."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_dataset.collector import collect
from research.ml_dataset.protocol import HoldoutAccessError
from research.ml_dataset.serialize import write_rows
from research.ml_model.data import load_development_rows
from research.ml_model.protocol import DevAccessError
from research.phase8 import protocol_v0_2 as V2
from tests.baseline_diagnosis.conftest import write_v0_2_dataset


@pytest.fixture
def small_ml_rows_path(tmp_path, monkeypatch):
    data_dir, _manifest = write_v0_2_dataset(tmp_path, symbols=("BTCUSDT",))
    monkeypatch.setattr(V2, "SYMBOLS", ("BTCUSDT",))
    rows, _runs = collect(data_dir=data_dir)
    path = tmp_path / "rows.jsonl.gz"
    write_rows(path, rows)
    return path


def test_load_development_rows_rejects_internal_fold_specs(small_ml_rows_path):
    with pytest.raises(DevAccessError):
        load_development_rows(small_ml_rows_path, "INTERNAL_TEST", strict=False)
    with pytest.raises(DevAccessError):
        load_development_rows(small_ml_rows_path, "INTERNAL_REFIT", strict=False)


def test_load_development_rows_accepts_wf_fold_specs(small_ml_rows_path):
    rows = load_development_rows(small_ml_rows_path, "WF1_TRAIN", strict=False)
    assert isinstance(rows, list)
    for r in rows:
        assert r.row.analysis_open_time < datetime(2025, 1, 1, tzinfo=UTC)


def test_load_development_rows_wires_the_2025_guard_into_every_row(small_ml_rows_path, monkeypatch):
    # Every WF1/WF2 fold window is already fully inside [2022, 2025) by Phase
    # 11's own construction, so a row >= 2025 can never actually reach this
    # guard through a real fold membership — verify the guard is genuinely
    # wired into the per-row loop (defense in depth) by forcing it to fire.
    import research.ml_model.data as data_mod

    def _always_reject(dt):
        raise DevAccessError(f"forced rejection at {dt.isoformat()}")

    monkeypatch.setattr(data_mod, "reject_non_development_timestamp", _always_reject)
    with pytest.raises(DevAccessError):
        load_development_rows(small_ml_rows_path, "WF1_TRAIN", strict=False)


def test_phase11_2026_guard_still_enforced_via_loader(small_ml_rows_path, monkeypatch):
    import research.ml_dataset.loader as ml_loader_mod

    real_read_rows = ml_loader_mod.read_rows

    def _inject_2026_row(p):
        out = list(real_read_rows(p))
        bad = out[0].__class__(
            **{**_kwargs(out[0]), "analysis_open_time": datetime(2026, 2, 1, tzinfo=UTC)}
        )
        out[0] = bad
        return out

    monkeypatch.setattr(ml_loader_mod, "read_rows", _inject_2026_row)
    with pytest.raises(HoldoutAccessError):
        load_development_rows(small_ml_rows_path, "WF1_TRAIN", strict=False)


def _kwargs(row) -> dict:
    return {
        "row_id": row.row_id, "analysis_open_time": row.analysis_open_time,
        "analysis_close_time": row.analysis_close_time, "symbol": row.symbol,
        "timeframe": row.timeframe, "side": row.side, "segment": row.segment,
        "features": dict(row.features), "label_available": row.label_available,
        "label_tp1_success": row.label_tp1_success, "tp1_outcome": row.tp1_outcome,
        "audit": dict(row.audit),
    }
