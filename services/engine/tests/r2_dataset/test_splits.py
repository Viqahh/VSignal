"""Chronological, purged walk-forward splits — hand-built rows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from research.r2_dataset.schema import R2DatasetRow
from research.r2_dataset.splits import build_split_manifest

from .test_schema import _features


def _row(
    *, open_time, expires_at, direction="BUY", available=True, symbol="BTCUSDT",
    timeframe="H1",
):
    resolution = "UPPER_GAP" if direction == "BUY" else (
        "LOWER_GAP" if direction == "SELL" else (
            "TIME_EXPIRED" if direction == "NO_TRADE" else "UNAVAILABLE_TRUNCATED"
        )
    )
    return R2DatasetRow(
        row_id=f"vsignal-r2-row-v1:{open_time.isoformat()}-{symbol}-{timeframe}",
        analysis_open_time=open_time, analysis_close_time=open_time + timedelta(hours=1),
        symbol=symbol, timeframe=timeframe, segment="SEGMENT_A", features=_features(),
        label_available=available, direction_class=direction if available else "UNAVAILABLE",
        resolution=resolution, label_expires_at=expires_at if available else None,
    )


def test_wf1_train_eligible_row():
    rows = [_row(
        open_time=datetime(2022, 6, 1, tzinfo=UTC),
        expires_at=datetime(2022, 6, 2, tzinfo=UTC),
    )]
    manifest = build_split_manifest(rows)
    wf1 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF1")
    assert wf1["eligible_train_rows"] == 1
    assert wf1["purged_train_rows"] == 0


def test_purged_at_train_boundary_when_expiry_crosses():
    # analysis_open_time inside WF1 train, but label_expires_at reaches into
    # the validation window -> purged, not eligible, not deleted.
    rows = [_row(
        open_time=datetime(2022, 12, 31, 23, tzinfo=UTC),
        expires_at=datetime(2023, 1, 2, tzinfo=UTC),
    )]
    manifest = build_split_manifest(rows)
    wf1 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF1")
    assert wf1["eligible_train_rows"] == 0
    assert wf1["purged_train_rows"] == 1


def test_unavailable_row_never_eligible():
    rows = [_row(
        open_time=datetime(2022, 6, 1, tzinfo=UTC), expires_at=None, available=False,
    )]
    manifest = build_split_manifest(rows)
    wf1 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF1")
    assert wf1["eligible_train_rows"] == 0
    assert wf1["purged_train_rows"] == 0


def test_row_outside_all_windows_not_counted():
    rows = [_row(
        open_time=datetime(2021, 1, 1, tzinfo=UTC),
        expires_at=datetime(2021, 1, 2, tzinfo=UTC),
    )]
    manifest = build_split_manifest(rows)
    for fold in manifest["walk_forward_folds"]:
        assert fold["eligible_train_rows"] == 0
        assert fold["eligible_validation_rows"] == 0


def test_wf2_validation_covers_2024():
    rows = [_row(
        open_time=datetime(2024, 6, 1, tzinfo=UTC),
        expires_at=datetime(2024, 6, 2, tzinfo=UTC),
    )]
    manifest = build_split_manifest(rows)
    wf2 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF2")
    assert wf2["eligible_validation_rows"] == 1


def test_no_2025_fold_exists():
    manifest = build_split_manifest([])
    fold_ids = {f["fold_id"] for f in manifest["walk_forward_folds"]}
    assert fold_ids == {"WF1", "WF2"}
    assert "reserved_2025_internal_test" in manifest
    assert manifest["reserved_2025_internal_test"]["start"] == "2025-01-01T00:00:00+00:00"


def test_class_counts_reported():
    rows = [
        _row(
            open_time=datetime(2022, 6, 1, tzinfo=UTC),
            expires_at=datetime(2022, 6, 2, tzinfo=UTC), direction="BUY",
        ),
        _row(
            open_time=datetime(2022, 6, 2, tzinfo=UTC),
            expires_at=datetime(2022, 6, 3, tzinfo=UTC), direction="SELL",
        ),
        _row(
            open_time=datetime(2022, 6, 3, tzinfo=UTC),
            expires_at=datetime(2022, 6, 4, tzinfo=UTC), direction="NO_TRADE",
        ),
    ]
    manifest = build_split_manifest(rows)
    wf1 = next(f for f in manifest["walk_forward_folds"] if f["fold_id"] == "WF1")
    assert wf1["class_counts_train"] == {"BUY": 1, "SELL": 1, "NO_TRADE": 1, "total": 3}
