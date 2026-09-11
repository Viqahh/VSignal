"""§35 Phase 4 / Phase 5 independence: R2A candidate inclusion must not
depend on ``evaluate_signal()``/``evaluate_risk()`` in any way."""

from __future__ import annotations

import inspect

import research.r2_dataset.collector as r2_collector
from research.r2_dataset.collector import collect
from tests.baseline_diagnosis.conftest import write_v0_2_dataset

_SMALL = dict(n_m15=200, n_h1=200, n_h4=200)


def test_collector_module_never_references_phase4_or_phase5():
    # exclude the module docstring, which discusses Phase 4/5 by name — check
    # only the executable code that follows it.
    src = inspect.getsource(r2_collector)
    code_only = src.split('"""', 2)[-1]
    for forbidden in ("evaluate_signal", "evaluate_risk", "import app.signals", "import app.risk"):
        assert forbidden not in code_only, f"{forbidden!r} must never appear in collector.py code"


def test_candidate_inclusion_survives_broken_phase4_and_phase5(tmp_path, monkeypatch):
    import app.risk as risk_mod
    import app.signals as signals_mod

    data_dir, _manifest = write_v0_2_dataset(tmp_path, symbols=("BTCUSDT",), **_SMALL)
    baseline_rows, _ = collect(data_dir=data_dir, symbols=("BTCUSDT",))
    assert len(baseline_rows) > 0

    def _boom(*_a, **_kw):
        raise RuntimeError("Phase 4/5 unavailable in this test environment")

    monkeypatch.setattr(signals_mod, "evaluate_signal", _boom)
    monkeypatch.setattr(risk_mod, "evaluate_risk", _boom)

    rows_with_broken_phase45, _ = collect(data_dir=data_dir, symbols=("BTCUSDT",))

    assert len(rows_with_broken_phase45) == len(baseline_rows)
    assert [r.row_id for r in rows_with_broken_phase45] == [r.row_id for r in baseline_rows]
