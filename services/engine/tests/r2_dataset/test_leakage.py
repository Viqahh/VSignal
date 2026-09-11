"""§42 leakage audit construction and the frozen production/evidence diff."""

from __future__ import annotations

from datetime import UTC, datetime

from research.r2_dataset.leakage import CRITICAL_ITEMS, build_leakage_evidence
from research.r2_dataset.protocol import SOURCE_PHASE8_DATASET_ID
from research.r2_dataset.splits import build_split_manifest

from .test_splits import _row


def _rows():
    return [
        _row(
            open_time=datetime(2022, 6, 1, tzinfo=UTC),
            expires_at=datetime(2022, 6, 2, tzinfo=UTC),
        ),
    ]


def _evidence(**overrides):
    rows = overrides.pop("rows", _rows())
    kwargs = dict(
        rows=rows,
        split_manifest=build_split_manifest(rows),
        source_dataset_id_actual=SOURCE_PHASE8_DATASET_ID,
    )
    kwargs.update(overrides)
    return build_leakage_evidence(**kwargs)


def test_all_pass_when_everything_matches():
    ev = _evidence()
    assert len(ev.items) == 30
    assert ev.critical_fail is False


def test_source_identity_mismatch_fails_item_1():
    ev = _evidence(source_dataset_id_actual="phase8-dataset-v2:WRONG")
    item1 = next(i for i in ev.items if i.index == 1)
    assert item1.status == "FAIL"
    assert item1.critical
    assert ev.critical_fail is True


def test_every_item_is_critical():
    ev = _evidence()
    assert {i.index for i in ev.items} == CRITICAL_ITEMS


def test_determinism_item_not_applicable_without_second_build():
    ev = _evidence()
    item25 = next(i for i in ev.items if i.index == 25)
    assert item25.status == "NOT_APPLICABLE"


def test_determinism_item_pass_when_second_build_matches():
    ev = _evidence(second_build_matches=True)
    item25 = next(i for i in ev.items if i.index == 25)
    assert item25.status == "PASS"


def test_determinism_item_fail_when_second_build_diverges():
    ev = _evidence(second_build_matches=False)
    item25 = next(i for i in ev.items if i.index == 25)
    assert item25.status == "FAIL"
    assert ev.critical_fail is True


def test_as_dict_shape():
    ev = _evidence()
    d = ev.as_dict()
    assert set(d) == {"has_fail", "critical_fail", "critical_item_indices", "items"}
    assert len(d["items"]) == 30
