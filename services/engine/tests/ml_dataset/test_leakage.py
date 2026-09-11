"""§24 the 17-item leakage audit. Deterministic, derived from the real build
— never a hardcoded True/False."""

from __future__ import annotations

from research.ml_dataset.leakage import CRITICAL_ITEMS, build_leakage_evidence
from research.ml_dataset.splits import build_split_manifest


def test_real_rows_pass_the_leakage_audit(ml_rows_btc):
    rows, *_ = ml_rows_btc
    sm = build_split_manifest(rows)
    ev = build_leakage_evidence(rows=rows, split_manifest=sm)
    d = ev.as_dict()
    assert len(d["items"]) == 17
    assert d["has_fail"] is False
    assert d["critical_fail"] is False


def test_a_holdout_row_fails_leakage_item_12(ml_rows_btc, monkeypatch):
    from datetime import UTC, datetime

    rows, *_ = ml_rows_btc
    tampered = list(rows)
    bad = tampered[0].__class__(
        **{**_kwargs(tampered[0]), "analysis_open_time": datetime(2026, 3, 1, tzinfo=UTC)}
    )
    tampered[0] = bad
    sm = build_split_manifest(rows)  # build the manifest off the clean rows
    ev = build_leakage_evidence(rows=tampered, split_manifest=sm)
    item12 = next(i for i in ev.items if i.index == 12)
    assert item12.status == "FAIL"
    assert ev.has_fail is True
    assert 12 in CRITICAL_ITEMS


def test_duplicate_row_id_fails_leakage_item_14(ml_rows_btc):
    rows, *_ = ml_rows_btc
    tampered = list(rows)
    tampered[1] = tampered[1].__class__(**{**_kwargs(tampered[1]), "row_id": tampered[0].row_id})
    sm = build_split_manifest(rows)
    ev = build_leakage_evidence(rows=tampered, split_manifest=sm)
    item14 = next(i for i in ev.items if i.index == 14)
    assert item14.status == "FAIL"
    assert 14 in CRITICAL_ITEMS


def test_stale_split_manifest_fails_leakage_item_11(ml_rows_btc):
    rows, *_ = ml_rows_btc
    stale = build_split_manifest(rows[:-1] if len(rows) > 1 else rows)
    real = build_split_manifest(rows)
    if stale == real:  # fixture too small to differ; nothing to assert meaningfully
        return
    ev = build_leakage_evidence(rows=rows, split_manifest=stale)
    item11 = next(i for i in ev.items if i.index == 11)
    assert item11.status == "FAIL"


def _kwargs(row) -> dict:
    return {
        "row_id": row.row_id, "analysis_open_time": row.analysis_open_time,
        "analysis_close_time": row.analysis_close_time, "symbol": row.symbol,
        "timeframe": row.timeframe, "side": row.side, "segment": row.segment,
        "features": dict(row.features), "label_available": row.label_available,
        "label_tp1_success": row.label_tp1_success, "tp1_outcome": row.tp1_outcome,
        "audit": dict(row.audit),
    }
