"""§31 leakage audit construction and the frozen production/evidence diff."""

from __future__ import annotations

from research.ml_model.verify import CRITICAL_ITEMS, build_leakage_evidence


def _evidence(**overrides):
    kwargs = dict(
        dataset_version_actual="vsignal-ml-dataset-v1:abc",
        dataset_version_expected="vsignal-ml-dataset-v1:abc",
        schema_ok=True, model_input_fields_ok=True, no_audit_field_in_x=True,
        scaler_fit_train_only=True, encoder_fit_train_only=True,
        validation_untouched_before_fit=True, only_wf_folds_used=True,
        no_internal_loader_call=True, no_2025_row_accepted=True, no_2026_row_accepted=True,
        lr_grid_ok=True, xgb_grid_ok=True, threshold_grid_ok=True,
        hyperparams_selected_before_threshold=True, threshold_selected_before_family_freeze=True,
        no_relabeling=True, row_count=186158,
    )
    kwargs.update(overrides)
    return build_leakage_evidence(**kwargs)


def test_all_pass_when_everything_true():
    ev = _evidence()
    assert len(ev.items) == 23
    assert ev.has_fail is False
    assert ev.critical_fail is False


def test_dataset_hash_mismatch_fails_item_1_and_is_critical():
    ev = _evidence(dataset_version_actual="vsignal-ml-dataset-v1:WRONG")
    item1 = next(i for i in ev.items if i.index == 1)
    assert item1.status == "FAIL"
    assert item1.critical
    assert ev.critical_fail is True


def test_row_count_mismatch_fails_universe_item():
    ev = _evidence(row_count=1)
    item = next(i for i in ev.items if i.title.startswith("Candidate universe"))
    assert item.status == "FAIL"


def test_every_item_is_critical():
    ev = _evidence()
    assert {i.index for i in ev.items} == CRITICAL_ITEMS
    assert all(i.critical for i in ev.items)


def test_as_dict_shape():
    ev = _evidence()
    d = ev.as_dict()
    assert set(d) == {"has_fail", "critical_fail", "critical_item_indices", "items"}
    assert len(d["items"]) == 23
