"""§7, §9, §26 target extraction, the Decimal->float64 boundary, target
unavailability, and the 2025 development-boundary guard wired into the
target layer."""

from __future__ import annotations

import random
from datetime import UTC, datetime
from decimal import Decimal

import numpy as np
import pytest

from research.ml_economic_target.data import (
    TargetUnavailableError,
    extract_target,
    old_label_array,
    targets_decimal,
    targets_float64,
)
from research.ml_model.protocol import DevAccessError

from .conftest import make_fold_rows, make_model_row


def test_extract_target_reads_audit_verbatim():
    rng = random.Random(1)
    row = make_model_row(open_time=datetime(2023, 1, 1, tzinfo=UTC), label=1, rng=rng)
    expected = Decimal(row.row.audit["tp1_net_r_base"])
    assert extract_target(row) == expected


def test_extract_target_rejects_2025_row():
    rng = random.Random(1)
    row = make_model_row(open_time=datetime(2025, 3, 1, tzinfo=UTC), label=1, rng=rng)
    with pytest.raises(DevAccessError):
        extract_target(row)


def test_extract_target_raises_when_label_unavailable():
    import dataclasses

    rng = random.Random(1)
    row = make_model_row(open_time=datetime(2023, 1, 1, tzinfo=UTC), label=1, rng=rng)
    unavailable_inner = dataclasses.replace(
        row.row, label_available=False, label_tp1_success=None
    )
    row = row._replace(row=unavailable_inner)
    with pytest.raises(TargetUnavailableError):
        extract_target(row)


def test_extract_target_raises_when_audit_missing_field():
    import dataclasses

    rng = random.Random(1)
    row = make_model_row(open_time=datetime(2023, 1, 1, tzinfo=UTC), label=1, rng=rng)
    audit = {k: v for k, v in row.row.audit.items() if k != "tp1_net_r_base"}
    row = row._replace(row=dataclasses.replace(row.row, audit=audit))
    with pytest.raises(TargetUnavailableError):
        extract_target(row)


def test_targets_decimal_and_float64_boundary_agree():
    rows = make_fold_rows(50, start=datetime(2023, 1, 1, tzinfo=UTC), seed=2)
    decimals = targets_decimal(rows)
    floats = targets_float64(rows)
    assert len(decimals) == len(floats) == 50
    for d, f in zip(decimals, floats, strict=True):
        assert abs(float(d) - f) < 1e-9
    assert np.all(np.isfinite(floats))


def test_old_label_array_rejects_2025_row():
    rng = random.Random(1)
    rows = [make_model_row(open_time=datetime(2025, 2, 1, tzinfo=UTC), label=0, rng=rng)]
    with pytest.raises(DevAccessError):
        old_label_array(rows)


def test_old_label_array_matches_phase12a_label():
    rows = make_fold_rows(20, start=datetime(2023, 1, 1, tzinfo=UTC), seed=3)
    labels = old_label_array(rows)
    assert list(labels) == [r.label for r in rows]
