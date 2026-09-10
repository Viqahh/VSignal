"""baseline-eval-v0.2 — segmented exchange-halt exclusion (§23).

v0.1 stays BLOCKED and identifiable. No live Binance.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.market_data.service import MarketDataService
from research.phase8 import acquire as acq
from research.phase8 import dataset_io as dio
from research.phase8 import protocol as V1
from research.phase8 import protocol_v0_2 as V2
from research.phase8.analysis import _O, _T, outlier_row
from research.phase8.evaluate import run_evaluation_v0_2
from research.phase8.leakage import build_leakage_evidence
from research.phase8.report import _is_pos, build_leakage_review

from .conftest import FakeProvider, make_candles, synth_kline_rows

D = Decimal


# --------------------------------------------------------------------------- #
# Protocol
# --------------------------------------------------------------------------- #

def test_v0_1_is_still_identifiable_as_blocked():
    assert V1.BASELINE_EVALUATION_VERSION == "baseline-eval-v0.1"
    assert "BLOCKED" in V1.__doc__


def test_v0_2_frozen_identity():
    assert V2.BASELINE_EVALUATION_VERSION == "baseline-eval-v0.2"
    assert V2.PHASE8_DATASET_PREFIX == "phase8-dataset-v2"
    assert V2.BENCHMARK_VERSION == "mirror-direction-v0.1"  # unchanged
    assert V2.INCIDENT_ID == "BINANCE_SPOT_2023_03_24"
    assert V2.INCIDENT_START == datetime(2023, 3, 24, 8, tzinfo=UTC)
    assert V2.INCIDENT_END == datetime(2023, 3, 24, 16, tzinfo=UTC)
    # outer window and shared knobs inherited unchanged
    assert V2.OFFICIAL_START == V1.OFFICIAL_START
    assert V2.OFFICIAL_END == V1.OFFICIAL_END
    assert V2.COST_SCENARIOS is V1.COST_SCENARIOS
    assert V2.YEAR_BUCKETS is V1.YEAR_BUCKETS


def test_v0_2_segments_are_h4_aligned_and_bound_the_incident():
    (a_name, a0, a1), (b_name, b0, b1) = V2.SEGMENTS
    assert (a_name, b_name) == ("SEGMENT_A", "SEGMENT_B")
    assert a0 == V2.OFFICIAL_START and a1 == V2.INCIDENT_START
    assert b0 == V2.INCIDENT_END and b1 == V2.OFFICIAL_END
    for t in (a0, a1, b0, b1):
        assert t.hour % 4 == 0 and t.minute == 0 and t.second == 0


def test_v0_2_expected_counts_reconcile():
    for tf, secs in (("M15", 900), ("H1", 3600), ("H4", 14400)):
        a = V2.EXPECTED_SEGMENT_COUNTS[("SEGMENT_A", tf)]
        b = V2.EXPECTED_SEGMENT_COUNTS[("SEGMENT_B", tf)]
        assert a == int((V2.INCIDENT_START - V2.OFFICIAL_START).total_seconds()) // secs
        assert b == int((V2.OFFICIAL_END - V2.INCIDENT_END).total_seconds()) // secs
        assert V2.EXPECTED_INCLUDED_PER_SYMBOL[tf] == a + b
    assert V2.EXPECTED_INCLUDED_PER_SYMBOL == {"M15": 140224, "H1": 35056, "H4": 8764}
    assert V2.EXPECTED_INCLUDED_TOTAL == 736176


def test_segment_of():
    assert V2.segment_of(datetime(2022, 6, 1, tzinfo=UTC)) == "SEGMENT_A"
    assert V2.segment_of(datetime(2023, 3, 24, 12, tzinfo=UTC)) is None  # inside incident
    assert V2.segment_of(datetime(2024, 1, 1, tzinfo=UTC)) == "SEGMENT_B"


# --------------------------------------------------------------------------- #
# Acquisition
# --------------------------------------------------------------------------- #

_A_START = datetime(2023, 3, 22, 0, tzinfo=UTC)      # small SEGMENT_A-side window
_A_END = V2.INCIDENT_START
_B_START = V2.INCIDENT_END
_B_END = datetime(2023, 3, 26, 0, tzinfo=UTC)


def _fake_service(rows_by_key):
    return MarketDataService(FakeProvider(rows_by_key))


def test_acquire_segment_rejects_a_range_touching_the_incident():
    svc = _fake_service({})
    with pytest.raises(acq.AcquisitionError, match="overlaps the excluded"):
        acq.acquire_segment_series(
            svc, symbol="BTCUSDT", timeframe="H1", segment="SEGMENT_A",
            seg_start=_A_START, seg_end=datetime(2023, 3, 24, 12, tzinfo=UTC),  # crosses 08:00Z
            incident_start=V2.INCIDENT_START, incident_end=V2.INCIDENT_END, expected_count=1,
        )


def test_acquire_segment_exact_count_and_no_cross_incident_candle():
    rows = {
        ("BTCUSDT", "H1"): synth_kline_rows(
            symbol="BTCUSDT", timeframe="H1", start=_A_START, end=_A_END
        )
    }
    n = int((_A_END - _A_START).total_seconds()) // 3600
    candles = acq.acquire_segment_series(
        _fake_service(rows), symbol="BTCUSDT", timeframe="H1", segment="SEGMENT_A",
        seg_start=_A_START, seg_end=_A_END,
        incident_start=V2.INCIDENT_START, incident_end=V2.INCIDENT_END, expected_count=n,
    )
    assert len(candles) == n
    assert candles[-1].open_time < V2.INCIDENT_START
    assert all(c.open_time < V2.INCIDENT_START or c.open_time >= V2.INCIDENT_END for c in candles)


def test_acquire_segment_still_blocks_on_an_unexpected_in_segment_gap():
    rows = {
        ("BTCUSDT", "H1"): synth_kline_rows(
            symbol="BTCUSDT", timeframe="H1", start=_B_START, end=_B_END
        )
    }
    rows[("BTCUSDT", "H1")].pop(10)  # a genuine new gap inside SEGMENT_B
    n = int((_B_END - _B_START).total_seconds()) // 3600
    with pytest.raises(acq.AcquisitionError):
        acq.acquire_segment_series(
            _fake_service(rows), symbol="BTCUSDT", timeframe="H1", segment="SEGMENT_B",
            seg_start=_B_START, seg_end=_B_END,
            incident_start=V2.INCIDENT_START, incident_end=V2.INCIDENT_END, expected_count=n,
        )


def test_v0_2_dataset_id_is_order_independent_and_prefixed():
    def ident(sym, tf, seg):
        return dio.segment_series_identity(
            sym, tf, seg, _A_START, _A_END,
            make_candles(10, symbol=sym, timeframe=tf, start=_A_START),
        )

    ids = [ident("BTCUSDT", "H1", "SEGMENT_A"), ident("ETHUSDT", "H4", "SEGMENT_B")]
    a = dio.phase8_dataset_id_v2(
        ids, prefix="phase8-dataset-v2", incident_id=V2.INCIDENT_ID, segments=V2.SEGMENTS
    )
    b = dio.phase8_dataset_id_v2(
        list(reversed(ids)), prefix="phase8-dataset-v2", incident_id=V2.INCIDENT_ID,
        segments=V2.SEGMENTS,
    )
    assert a == b and a.startswith("phase8-dataset-v2:") and len(a.split(":")[1]) == 64


# --------------------------------------------------------------------------- #
# Evaluation (synthetic segmented dataset)
# --------------------------------------------------------------------------- #

_EV_A = datetime(2022, 6, 1, tzinfo=UTC)
_EV_B = datetime(2024, 1, 1, tzinfo=UTC)


def _write_v0_2(tmp_path, symbols=("BTCUSDT",)):
    idents = []
    for symbol in symbols:
        for tf, n_a, n_b in (("M15", 1400, 1400), ("H1", 1400, 1400), ("H4", 700, 700)):
            for seg, start, n in (("SEGMENT_A", _EV_A, n_a), ("SEGMENT_B", _EV_B, n_b)):
                candles = make_candles(n, symbol=symbol, timeframe=tf, start=start)
                dio.write_snapshot(
                    tmp_path / f"{symbol}_{tf}_{seg}.jsonl.gz", candles
                )
                lo, hi = (V2.SEGMENTS[0][1], V2.SEGMENTS[0][2]) if seg == "SEGMENT_A" else (
                    V2.SEGMENTS[1][1], V2.SEGMENTS[1][2]
                )
                idents.append(dio.segment_series_identity(symbol, tf, seg, lo, hi, candles))
    manifest = dio.build_manifest_v2(
        idents,
        prefix=V2.PHASE8_DATASET_PREFIX,
        incident_id=V2.INCIDENT_ID,
        incident_start=V2.INCIDENT_START,
        incident_end=V2.INCIDENT_END,
        segments=V2.SEGMENTS,
        expected_included_total=V2.EXPECTED_INCLUDED_TOTAL,
    )
    return tmp_path, manifest


@pytest.fixture
def v0_2_dataset(tmp_path):
    return _write_v0_2(tmp_path)


def test_v0_2_evaluation_deterministic_and_segmented(v0_2_dataset):
    data_dir, manifest = v0_2_dataset
    a = run_evaluation_v0_2(data_dir=data_dir, manifest=manifest, strict=False)
    b = run_evaluation_v0_2(data_dir=data_dir, manifest=manifest, strict=False)
    assert a == b

    assert a["baseline_evaluation_version"] == "baseline-eval-v0.2"
    assert a["phase8_dataset_id"].startswith("phase8-dataset-v2:")
    assert [p["target_level"] for p in a["policies"]] == [1, 2, 3]
    assert a["reconciliation"]["all_ok"] is True

    seg = a["segments"]
    assert seg["incident_id"] == "BINANCE_SPOT_2023_03_24"
    assert [s["name"] for s in seg["segments"]] == ["SEGMENT_A", "SEGMENT_B"]
    assert "post_incident_warmup_excluded_rows_total" in seg

    # eight Phase 7 dataset versions total (per symbol x 2 segments) — here 1 x 2
    ps = a["per_symbol"][0]
    assert set(ps["phase7_dataset_versions"]) == {"SEGMENT_A", "SEGMENT_B"}
    assert set(ps["segment_counters"]) == {"SEGMENT_A", "SEGMENT_B"}


def test_v0_2_symbol_order_does_not_matter(tmp_path):
    d1, m1 = _write_v0_2(tmp_path, symbols=("BTCUSDT", "ETHUSDT"))
    r1 = run_evaluation_v0_2(data_dir=d1, manifest=m1, strict=False)
    # rebuild the manifest with series in reversed order -> same result
    m2 = dict(m1)
    m2 = {**m1, "series": list(reversed(m1["series"]))}
    r2 = run_evaluation_v0_2(data_dir=d1, manifest=m2, strict=False)
    assert r1["policies"] == r2["policies"]
    assert r1["research_disposition"] == r2["research_disposition"]


def test_v0_2_warmup_not_carried_across_the_incident(v0_2_dataset):
    data_dir, manifest = v0_2_dataset
    result = run_evaluation_v0_2(data_dir=data_dir, manifest=manifest, strict=False)
    # SEGMENT_B restarts Phase 3 warm-up: a strictly positive number of rows is
    # excluded by that restart across the three timeframes.
    assert result["segments"]["post_incident_warmup_excluded_rows_total"] > 0


def test_v0_2_boundary_insufficient_data_is_visible(v0_2_dataset):
    data_dir, manifest = v0_2_dataset
    result = run_evaluation_v0_2(data_dir=data_dir, manifest=manifest, strict=False)
    for p in result["policies"]:
        assert p["segment_boundary_insufficient_data"] is not None
        assert p["segment_boundary_insufficient_data"] >= 0


def test_v0_2_year_2023_aggregation_includes_both_valid_portions():
    # a SEGMENT_A tail in Jan-Mar 2023 and a SEGMENT_B head in Apr-Dec 2023
    # (2023-03-24T16:00Z onward) both land in the 2023 bucket.
    from research.phase8.evaluate import assign_year_buckets
    labels = [b[0] for b in assign_year_buckets()]
    assert labels == ["2022", "2023", "2024", "2025"]
    from research.phase8.analysis import assign_year
    assert assign_year(datetime(2023, 3, 24, 7, tzinfo=UTC)) == "2023"
    assert assign_year(datetime(2023, 3, 24, 16, tzinfo=UTC)) == "2023"


# --------------------------------------------------------------------------- #
# Outliers (§13) — never removes a non-positive observation
# --------------------------------------------------------------------------- #

def _pairs(values):
    from app.backtest import Outcome

    out = []
    for v in values:
        dv = D(v)
        oc = Outcome.WIN if dv > 0 else Outcome.LOSS
        out.append((_T("BTCUSDT", "H1", "BUY", datetime(2022, 6, 1, tzinfo=UTC)), _O(oc, dv, dv)))
    return out


@pytest.mark.parametrize(
    "values",
    [
        ["-1", "-2", "-3", "-4"],                 # no positives
        ["5", "-1", "-1", "-1", "-1", "-1"],      # 1 positive
        ["4", "3", "-1", "-1"],                   # more positives than k1
        ["7", "7", "7", "-1", "-2"],              # duplicates among top positives
    ],
    ids=["none", "few", "more", "dups"],
)
def test_top_1pct_positive_removal_never_touches_a_loss(values):
    row = outlier_row(_pairs(values))
    decs = [D(v) for v in values]
    total = sum(decs)
    n = len(decs)
    n_pos = sum(1 for v in decs if v > 0)
    base_exp = total / D(n)

    if n_pos == 0:
        assert row["expectancy_without_top_1pct_positive_trades"] == str(base_exp)
        assert row["expectancy_without_best_trade"] == str(base_exp)
    else:
        # removing the single highest positive can only lower (or keep) the mean
        assert D(row["expectancy_without_best_trade"]) <= base_exp
    assert row["positive_trade_count"] == n_pos


def test_outlier_no_positive_trades_returns_base_expectancy():
    row = outlier_row(_pairs(["-2", "-1", "-3"]))
    a = row["expectancy_without_best_trade"]
    b = row["expectancy_without_top_1pct_positive_trades"]
    assert a == b
    assert D(row["expectancy_without_best_trade"]) == D("-2")  # (-6)/3


# --------------------------------------------------------------------------- #
# Decimal interpretation (§14) — no float sign decisions
# --------------------------------------------------------------------------- #

def test_is_pos_is_decimal_exact_at_the_boundary():
    assert _is_pos("0.0000000000000000000000000001") is True
    assert _is_pos("-0.0000000000000000000000000001") is False
    assert _is_pos("0") is False
    assert _is_pos(None) is False
    # a value that float() underflows to 0.0 but Decimal keeps strictly positive
    tiny = "1E-400"
    assert float(tiny) == 0.0
    assert _is_pos(tiny) is True


def test_report_and_evaluate_do_not_use_float_for_sign_decisions():
    import inspect

    from research.phase8 import analysis, evaluate, report
    for mod in (report, evaluate, analysis):
        src = inspect.getsource(mod)
        assert "float(" not in src, mod.__name__


# --------------------------------------------------------------------------- #
# Leakage (§15) — one object, consumed by both gate and report
# --------------------------------------------------------------------------- #

def _leak(*, counts_validated: bool, actual_total: int):
    manifest = {
        "phase8_dataset_id": "phase8-dataset-v2:" + "0" * 64,
        "series": [
            {"symbol": "BTCUSDT", "timeframe": "H1", "segment": "SEGMENT_A",
             "canonical_content_sha256": "a" * 64},
        ],
    }
    return build_leakage_evidence(
        manifest=manifest,
        per_symbol_phase7_versions={"BTCUSDT/SEGMENT_A": "vsignal-dataset-v1:" + "b" * 64},
        counts_validated=counts_validated,
        expected_total=736176,
        actual_total=actual_total,
    )


def test_failing_leakage_check_prevents_supported(v0_2_dataset, monkeypatch):
    monkeypatch.setattr(
        "research.phase8.leakage._frozen_code_audit",
        lambda: ("FAIL", "synthetic: pretend app/backtest changed"),
    )
    data_dir, manifest = v0_2_dataset
    result = run_evaluation_v0_2(data_dir=data_dir, manifest=manifest, strict=False)
    assert result["leakage"]["has_fail"] is True
    assert result["leakage"]["critical_fail"] is True
    assert all(p["gate"]["classification"] != "SUPPORTED" for p in result["policies"])
    assert result["research_disposition"]["overall"] == "NOT_SUPPORTED"
    # the review renders from the same object
    md = build_leakage_review(result, manifest)
    assert "FAIL — leakage-critical" in md


def test_passing_leakage_evidence_reaches_the_gate(v0_2_dataset):
    data_dir, manifest = v0_2_dataset
    result = run_evaluation_v0_2(data_dir=data_dir, manifest=manifest, strict=False)
    # in this repo the frozen-code audit passes -> no FAIL, gate criterion 7 True
    assert result["leakage"]["has_fail"] is False
    for p in result["policies"]:
        assert p["gate"]["criteria"]["leakage_review_no_fail"] is True
    assert build_leakage_review(result, manifest) == build_leakage_review(result, manifest)


def test_leakage_count_mismatch_under_strict_is_a_critical_fail():
    ev = _leak(counts_validated=True, actual_total=736000)  # strict run, totals disagree
    assert ev.critical_fail is True
    item14 = next(i for i in ev.items if i.index == 14)
    assert item14.status == "FAIL" and item14.critical


def test_leakage_official_counts_pass():
    ev = _leak(counts_validated=True, actual_total=736176)
    assert ev.has_fail is False
    assert next(i for i in ev.items if i.index == 14).status == "PASS"
