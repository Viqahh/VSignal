"""§32 leakage audit construction and the frozen production/evidence diff."""

from __future__ import annotations

from datetime import UTC, datetime

from research.r2_model.verify import CRITICAL_ITEMS, build_leakage_evidence

from .conftest import make_fold_rows

_ACCEPTED = "vsignal-r2-dataset-v1:4916fa68a3d1249b29ab9f5838c83b8e4969837950a6503c618b4d74f8d75c3c"


def _rows():
    return make_fold_rows(20, start=datetime(2022, 6, 1, tzinfo=UTC), seed=1)


def _evidence(**overrides):
    kwargs = dict(dataset_version_actual=_ACCEPTED, all_fold_rows=_rows())
    kwargs.update(overrides)
    return build_leakage_evidence(**kwargs)


def test_all_pass_when_dataset_matches():
    ev = _evidence()
    assert len(ev.items) == 35
    assert ev.critical_fail is False


def test_dataset_hash_mismatch_fails_item_1_and_is_critical():
    ev = _evidence(dataset_version_actual="vsignal-r2-dataset-v1:WRONG")
    item1 = next(i for i in ev.items if i.index == 1)
    assert item1.status == "FAIL"
    assert item1.critical
    assert ev.critical_fail is True


def test_unavailable_row_in_model_data_fails_items_7_15_35():
    from dataclasses import replace

    rows = _rows()
    bad = replace(rows[0], label_available=False, direction_class="UNAVAILABLE")
    ev = _evidence(all_fold_rows=[bad, *rows[1:]])
    for idx in (7, 15, 35):
        item = next(i for i in ev.items if i.index == idx)
        assert item.status == "FAIL", f"item {idx}"
    assert ev.critical_fail is True


def test_every_item_is_critical():
    ev = _evidence()
    assert {i.index for i in ev.items} == CRITICAL_ITEMS


def test_determinism_item_34_not_applicable_without_second_run():
    ev = _evidence()
    item34 = next(i for i in ev.items if i.index == 34)
    assert item34.status == "NOT_APPLICABLE"


def test_determinism_item_34_pass_when_second_run_matches():
    ev = _evidence(second_run_matches=True)
    item34 = next(i for i in ev.items if i.index == 34)
    assert item34.status == "PASS"


def test_determinism_item_34_fail_when_second_run_diverges():
    ev = _evidence(second_run_matches=False)
    item34 = next(i for i in ev.items if i.index == 34)
    assert item34.status == "FAIL"
    assert ev.critical_fail is True


def test_as_dict_shape():
    ev = _evidence()
    d = ev.as_dict()
    assert set(d) == {"has_fail", "critical_fail", "critical_item_indices", "items"}
    assert len(d["items"]) == 35
