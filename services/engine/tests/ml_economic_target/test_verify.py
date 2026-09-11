"""§31 leakage audit construction, the frozen production/evidence diff, and
the deferred reproducibility item."""

from __future__ import annotations

from research.ml_economic_target.verify import CRITICAL_ITEMS, build_leakage_evidence


def _evidence(**overrides):
    kwargs = dict(
        dataset_version_actual="vsignal-ml-dataset-v1:abc",
        dataset_version_expected="vsignal-ml-dataset-v1:abc",
        row_count=186158,
    )
    kwargs.update(overrides)
    return build_leakage_evidence(**kwargs)


def test_all_pass_when_dataset_matches():
    ev = _evidence()
    assert len(ev.items) == 29
    assert ev.critical_fail is False


def test_dataset_hash_mismatch_fails_item_1_and_is_critical():
    ev = _evidence(dataset_version_actual="vsignal-ml-dataset-v1:WRONG")
    item1 = next(i for i in ev.items if i.index == 1)
    assert item1.status == "FAIL"
    assert item1.critical
    assert ev.critical_fail is True


def test_row_count_mismatch_fails_item_1():
    ev = _evidence(row_count=1)
    item1 = next(i for i in ev.items if i.index == 1)
    assert item1.status == "FAIL"


def test_dependency_version_mismatch_fails_item_28():
    ev = _evidence(dependency_versions_ok=False)
    item28 = next(i for i in ev.items if i.index == 28)
    assert item28.status == "FAIL"
    assert ev.critical_fail is True


def test_every_item_is_critical():
    ev = _evidence()
    assert {i.index for i in ev.items} == CRITICAL_ITEMS


def test_reproducibility_item_starts_not_applicable_then_updates():
    ev = _evidence()
    item29 = next(i for i in ev.items if i.index == 29)
    assert item29.status == "NOT_APPLICABLE"

    passed = ev.with_reproducibility(True)
    assert next(i for i in passed.items if i.index == 29).status == "PASS"

    failed = ev.with_reproducibility(False)
    assert next(i for i in failed.items if i.index == 29).status == "FAIL"
    assert failed.critical_fail is True


def test_as_dict_shape():
    ev = _evidence()
    d = ev.as_dict()
    assert set(d) == {"has_fail", "critical_fail", "critical_item_indices", "items"}
    assert len(d["items"]) == 29
