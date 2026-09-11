"""§30 holdout-access guard: any row/input >= 2026-01-01T00:00:00Z must fail
the official build; acquisition ranges touching 2026 must fail too (enforced
structurally — the v0.2 segments never reach 2026, and ``segment_of`` returns
``None`` outside them, which the collector already treats as an error)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from research.ml_dataset.protocol import HOLDOUT_START, HoldoutAccessError, reject_holdout_timestamp


def test_reject_holdout_timestamp_boundary():
    reject_holdout_timestamp(datetime(2025, 12, 31, 23, 59, 59, 999999, tzinfo=UTC))  # ok
    with pytest.raises(HoldoutAccessError):
        reject_holdout_timestamp(HOLDOUT_START)
    with pytest.raises(HoldoutAccessError):
        reject_holdout_timestamp(datetime(2026, 6, 1, tzinfo=UTC))
    with pytest.raises(HoldoutAccessError):
        reject_holdout_timestamp(datetime(2027, 1, 1, tzinfo=UTC))


def test_real_build_never_touches_2026(ml_rows_btc):
    rows, *_ = ml_rows_btc
    assert all(r.analysis_open_time < HOLDOUT_START for r in rows)


def test_official_v0_2_window_ends_before_the_holdout():
    from research.phase8 import protocol_v0_2 as V2

    assert V2.OFFICIAL_END == HOLDOUT_START
