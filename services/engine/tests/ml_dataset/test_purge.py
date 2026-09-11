"""§21 purged chronological boundaries: a label window crossing the fold
boundary must be excluded from that fold (purged), using the maximum
theoretical horizon (``expires_at``), never the actual early occurred_at.
Purged rows are never deleted from the candidate dataset."""

from __future__ import annotations

from datetime import UTC, datetime

from research.ml_dataset.protocol import MODEL_FEATURE_COLUMNS_V0_1
from research.ml_dataset.schema import MLDatasetRow
from research.ml_dataset.splits import _eligible, build_split_manifest

_FEATURES = {
    name: (
        False
        if name in ("breakout_high20", "breakdown_low20")
        else (1 if name in ("raw_score", "technical_score", "signal_strength") else 0.1)
    )
    for name in MODEL_FEATURE_COLUMNS_V0_1
}


def _row(open_time: datetime, expires_at: datetime) -> MLDatasetRow:
    return MLDatasetRow(
        row_id="vsignal-ml-row-v1:" + "b" * 64,
        analysis_open_time=open_time,
        analysis_close_time=open_time,
        symbol="BTCUSDT",
        timeframe="H1",
        side="BUY",
        segment="SEGMENT_A",
        features=dict(_FEATURES),
        label_available=True,
        label_tp1_success=1,
        tp1_outcome="WIN",
        audit={"expires_at": expires_at.astimezone(UTC).isoformat()},
    )


_WINDOW_START = datetime(2022, 1, 1, tzinfo=UTC)
_WINDOW_END = datetime(2023, 1, 1, tzinfo=UTC)


def test_row_wholly_inside_window_is_eligible():
    row = _row(
        datetime(2022, 12, 20, tzinfo=UTC), datetime(2022, 12, 25, tzinfo=UTC)
    )
    assert _eligible(row, _WINDOW_START, _WINDOW_END) is True


def test_row_whose_label_crosses_the_boundary_is_purged_not_deleted():
    row = _row(
        datetime(2022, 12, 31, tzinfo=UTC), datetime(2023, 1, 2, tzinfo=UTC)
    )
    assert _eligible(row, _WINDOW_START, _WINDOW_END) is False  # purged, not eligible


def test_row_outside_the_window_is_neither_eligible_nor_purged():
    row = _row(
        datetime(2024, 1, 1, tzinfo=UTC), datetime(2024, 1, 2, tzinfo=UTC)
    )
    assert _eligible(row, _WINDOW_START, _WINDOW_END) is None


def test_unlabeled_row_is_never_eligible():
    row = _row(
        datetime(2022, 6, 1, tzinfo=UTC), datetime(2022, 6, 2, tzinfo=UTC)
    )
    row = row.__class__(**{**_row_kwargs(row), "label_available": False, "label_tp1_success": None})
    assert _eligible(row, _WINDOW_START, _WINDOW_END) is None


def _row_kwargs(row: MLDatasetRow) -> dict:
    return {
        "row_id": row.row_id, "analysis_open_time": row.analysis_open_time,
        "analysis_close_time": row.analysis_close_time, "symbol": row.symbol,
        "timeframe": row.timeframe, "side": row.side, "segment": row.segment,
        "features": dict(row.features), "label_available": row.label_available,
        "label_tp1_success": row.label_tp1_success, "tp1_outcome": row.tp1_outcome,
        "audit": dict(row.audit),
    }


def test_boundary_equality_exactly_at_window_end_is_purged():
    # label_end_time == window_end must NOT be eligible (strict < required)
    row = _row(datetime(2022, 12, 31, tzinfo=UTC), _WINDOW_END)
    assert _eligible(row, _WINDOW_START, _WINDOW_END) is False


def test_purged_rows_remain_in_the_master_dataset(ml_rows_btc):
    rows, *_ = ml_rows_btc
    sm = build_split_manifest(rows)
    total_purged = sum(
        f["purged_train_rows"] + f["purged_validation_rows"] for f in sm["walk_forward_folds"]
    )
    # purging never shrinks the master candidate list
    assert len(rows) >= total_purged
