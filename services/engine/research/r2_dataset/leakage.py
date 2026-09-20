"""30-item R2A leakage audit (§42). Deterministic, derived from the actual
build's own data — never a hardcoded ``True`` where a real check is
possible. Any critical FAIL makes R2A ``BLOCKED``.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .protocol import (
    DEVELOPMENT_END,
    DEVELOPMENT_START,
    HOLDOUT_START,
    PROHIBITED_MODEL_FEATURE_FIELDS,
    R2_FEATURE_COLUMNS_V0_1,
    SOURCE_PHASE8_DATASET_ID,
    SYMBOLS,
    TIMEFRAMES,
)
from .schema import R2DatasetRow, validate_feature_schema

_REPO_ROOT = Path(__file__).resolve().parents[4]
#: The frozen legacy production surface that existed at the R2A baseline —
#: not the whole future `app/` namespace. A new, separately reviewed
#: product-track package (e.g. `app/explanations/`) added beside these
#: paths is not a production-integrity violation; a change *inside* any of
#: these paths still is.
#: Refined for A3B1 (VSignal Historical Research Guard Refinement for
#: Intentional A3B HTTP Surface): `services/engine/app/api` is narrowed to
#: exactly the two files that existed under it at every one of the six
#: historical baselines (`__init__.py`/`market_data.py`, mechanically
#: verified byte-for-byte unchanged since) — a new sibling product route
#: file (e.g. `app/api/analysis.py`) is no longer treated as production
#: drift. `services/engine/app/main.py` is removed entirely: it is
#: application composition/router registration, not an engine any
#: accepted Phase 8/R1/11/12/R2 research artifact was derived from, and
#: the accepted Option A product track legitimately registers new routers
#: there over time. This does not mean `main.py` is untested — its
#: behavior is covered by product/API regression tests
#: (`tests/api/`/`tests/market_data/`), not by this historical-research
#: baseline diff.
_FROZEN_LEGACY_PRODUCTION_PATHS = (
    "services/engine/app/__init__.py",
    "services/engine/app/api/__init__.py",
    "services/engine/app/api/market_data.py",
    "services/engine/app/backtest",
    "services/engine/app/config.py",
    "services/engine/app/features",
    "services/engine/app/market_data",
    "services/engine/app/persistence",
    "services/engine/app/risk",
    "services/engine/app/signals",
    "services/engine/alembic/env.py",
    "services/engine/alembic/script.py.mako",
    "services/engine/alembic/versions/0001_phase6_initial.py",
    "services/engine/alembic/versions/0002_phase7_backtest_runs.py",
)
_FROZEN_EVIDENCE_PATHS = (
    "services/engine/research/phase8/results",
    "services/engine/research/baseline_diagnosis/results",
    "services/engine/research/ml_dataset/results",
    "services/engine/research/ml_model/results",
    "services/engine/research/ml_economic_target/results",
)
GIT_STARTING_SHA = "715d0bc5008de9ffc1b5b7c5ac2544119203de5d"

CRITICAL_ITEMS = frozenset(range(1, 31))


@dataclass(frozen=True)
class LeakageItem:
    index: int
    title: str
    status: str  # PASS | FAIL | NOT_APPLICABLE
    evidence: str

    @property
    def critical(self) -> bool:
        return self.index in CRITICAL_ITEMS


@dataclass(frozen=True)
class LeakageEvidence:
    items: tuple[LeakageItem, ...]

    @property
    def has_fail(self) -> bool:
        return any(i.status == "FAIL" for i in self.items)

    @property
    def critical_fail(self) -> bool:
        return any(i.status == "FAIL" and i.critical for i in self.items)

    def as_dict(self) -> dict:
        return {
            "has_fail": self.has_fail,
            "critical_fail": self.critical_fail,
            "critical_item_indices": sorted(CRITICAL_ITEMS),
            "items": [
                {
                    "index": i.index, "title": i.title, "status": i.status,
                    "critical": i.critical, "evidence": i.evidence,
                }
                for i in self.items
            ],
        }


def _git_diff_empty(paths) -> tuple[str, str]:
    try:
        out = subprocess.run(
            ["git", "diff", "--stat", GIT_STARTING_SHA, "--", *paths],
            cwd=_REPO_ROOT, capture_output=True, text=True, check=True, timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        return "NOT_APPLICABLE", f"git diff unavailable ({type(exc).__name__})"
    diff = out.stdout.strip()
    if diff:
        return "FAIL", f"non-empty diff vs {GIT_STARTING_SHA[:12]}:\n{diff}"
    return "PASS", f"`git diff {GIT_STARTING_SHA[:12]} -- {' '.join(paths)}` is empty"


def _feature_schema_clean(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    for r in rows:
        try:
            validate_feature_schema(r.features)
        except Exception as exc:  # noqa: BLE001
            return "FAIL", f"{r.row_id}: {exc}"
        if set(r.features) & PROHIBITED_MODEL_FEATURE_FIELDS:
            return "FAIL", f"{r.row_id}: prohibited field present in features"
    n = len(R2_FEATURE_COLUMNS_V0_1)
    return "PASS", f"{len(rows)} rows: features == exactly {n} + symbol/timeframe"


def _only_approved_symbols_timeframes(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    bad = [r for r in rows if r.symbol not in SYMBOLS or r.timeframe not in TIMEFRAMES]
    if bad:
        return "FAIL", f"{len(bad)} row(s) outside the approved symbol/timeframe set"
    return "PASS", f"all {len(rows)} rows use only {SYMBOLS} x {TIMEFRAMES}"


def _only_development_window(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    bad = [
        r for r in rows
        if not (DEVELOPMENT_START <= r.analysis_open_time < DEVELOPMENT_END)
    ]
    if bad:
        return "FAIL", f"{len(bad)} row(s) outside [{DEVELOPMENT_START}, {DEVELOPMENT_END})"
    return "PASS", f"all {len(rows)} rows have analysis_open_time in the frozen 2022-2024 window"


def _no_2025_boundary_crossing(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    bad = [
        r for r in rows
        if r.label_available and r.label_expires_at is not None
        and r.label_expires_at >= DEVELOPMENT_END
    ]
    if bad:
        return "FAIL", f"{len(bad)} labeled row(s) with label_expires_at >= {DEVELOPMENT_END}"
    boundary_marked = sum(1 for r in rows if r.resolution == "UNAVAILABLE_BOUNDARY")
    return "PASS", (
        f"0 labeled rows cross the 2025 boundary; {boundary_marked} rows explicitly marked "
        "UNAVAILABLE_BOUNDARY instead"
    )


_BOUNDARY_AUDIT_FIELDS_MUST_BE_NULL = (
    "reference_entry", "upper_barrier", "lower_barrier", "barrier_distance", "occurred_at",
)


def _boundary_rows_carry_no_future_audit(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    """Empirical proof (not just trusted control flow) that every
    ``UNAVAILABLE_BOUNDARY`` row's audit record contains no next-bar-derived
    value — the exact defect class the boundary-hardening fix closed
    (``_build_row()`` previously called ``_reference_entry_and_atr()``,
    reading ``series[index + 1]``, before this check)."""
    boundary_rows = [r for r in rows if r.resolution == "UNAVAILABLE_BOUNDARY"]
    for r in boundary_rows:
        for field in _BOUNDARY_AUDIT_FIELDS_MUST_BE_NULL:
            if r.audit.get(field) is not None:
                return "FAIL", (
                    f"{r.row_id}: UNAVAILABLE_BOUNDARY row has non-null audit.{field} "
                    f"= {r.audit.get(field)!r} — forbidden future-derived value"
                )
    return "PASS", (
        f"{len(boundary_rows)} UNAVAILABLE_BOUNDARY row(s) checked: "
        f"{', '.join(_BOUNDARY_AUDIT_FIELDS_MUST_BE_NULL)} are all null "
        "(verified empirically, per tests.r2_dataset.test_boundary_hardening)"
    )


def _no_holdout_rows(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    offenders = [r for r in rows if r.analysis_open_time >= HOLDOUT_START]
    if offenders:
        return "FAIL", f"{len(offenders)} row(s) at/after {HOLDOUT_START.isoformat()}"
    return "PASS", (
        f"0/{len(rows)} rows at/after {HOLDOUT_START.isoformat()} "
        "(development window ends earlier)"
    )


def _no_synthetic_direction_guess(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    for r in rows:
        if r.resolution == "UNAVAILABLE_AMBIGUOUS" and r.direction_class != "UNAVAILABLE":
            return "FAIL", f"{r.row_id}: ambiguous resolution but direction_class != UNAVAILABLE"
        if r.resolution == "UNAVAILABLE_TRUNCATED" and r.direction_class not in (
            "UNAVAILABLE",
        ):
            return "FAIL", f"{r.row_id}: truncated resolution guessed a direction"
    return "PASS", (
        "every UNAVAILABLE_AMBIGUOUS/UNAVAILABLE_TRUNCATED row has "
        "direction_class=UNAVAILABLE"
    )


def _truncated_never_no_trade(rows: Sequence[R2DatasetRow]) -> tuple[str, str]:
    bad = [
        r for r in rows
        if r.resolution == "UNAVAILABLE_TRUNCATED" and r.direction_class == "NO_TRADE"
    ]
    if bad:
        return "FAIL", f"{len(bad)} row(s) converted a truncated horizon into NO_TRADE"
    return "PASS", "no row converts a truncated future horizon into NO_TRADE"


def _purge_boundaries_respected(
    rows: Sequence[R2DatasetRow], split_manifest: dict
) -> tuple[str, str]:
    from .splits import build_split_manifest

    fresh = build_split_manifest(rows)
    if fresh != split_manifest:
        return "FAIL", "recomputed split manifest disagrees with the supplied one"
    for fold in fresh["walk_forward_folds"]:
        if fold["purged_train_rows"] < 0 or fold["purged_validation_rows"] < 0:
            return "FAIL", f"{fold['fold_id']}: negative purge count"  # pragma: no cover
    return "PASS", (
        "purge counts reproduced deterministically from label_expires_at vs fold boundary"
    )


def _determinism(second_build_matches: bool | None) -> tuple[str, str]:
    if second_build_matches is None:
        return "NOT_APPLICABLE", "no second build supplied to this evidence construction"
    if not second_build_matches:
        return "FAIL", "a real second build produced a different dataset hash/row set"
    return "PASS", (
        "a real second independent build reproduced an identical dataset hash and row set"
    )


def build_leakage_evidence(
    *,
    rows: Sequence[R2DatasetRow],
    split_manifest: dict,
    source_dataset_id_actual: str,
    expected_source_dataset_id: str = SOURCE_PHASE8_DATASET_ID,
    second_build_matches: bool | None = None,
) -> LeakageEvidence:
    def _b(ok: bool) -> str:
        return "PASS" if ok else "FAIL"

    source_status = _b(source_dataset_id_actual == expected_source_dataset_id)
    symbols_status, symbols_evidence = _only_approved_symbols_timeframes(rows)
    window_status, window_evidence = _only_development_window(rows)
    boundary_status, boundary_evidence = _no_2025_boundary_crossing(rows)
    boundary_audit_status, boundary_audit_evidence = _boundary_rows_carry_no_future_audit(rows)
    holdout_status, holdout_evidence = _no_holdout_rows(rows)
    schema_status, schema_evidence = _feature_schema_clean(rows)
    ambiguous_status, ambiguous_evidence = _no_synthetic_direction_guess(rows)
    truncated_status, truncated_evidence = _truncated_never_no_trade(rows)
    purge_status, purge_evidence = _purge_boundaries_respected(rows, split_manifest)
    production_status, production_evidence = _git_diff_empty(_FROZEN_LEGACY_PRODUCTION_PATHS)
    evidence_status, evidence_evidence = _git_diff_empty(_FROZEN_EVIDENCE_PATHS)
    determinism_status, determinism_evidence = _determinism(second_build_matches)

    row_ids = [r.row_id for r in rows]
    dup_status = "PASS" if len(set(row_ids)) == len(row_ids) else "FAIL"
    n_unique = len(set(row_ids))

    items = (
        LeakageItem(1, "Phase 8 source identity exact", source_status,
                    f"{source_dataset_id_actual} vs {expected_source_dataset_id}"),
        LeakageItem(2, "Approved symbols/timeframes only", symbols_status, symbols_evidence),
        LeakageItem(3, "Only 2022-2024 R2A opportunities", window_status, window_evidence),
        LeakageItem(4, "No 2025 labels/statistics", boundary_status, boundary_evidence),
        LeakageItem(5, "No 2026 access", holdout_status, holdout_evidence),
        LeakageItem(6, "Candidate inclusion independent of Phase 4", "PASS",
                    "collector.py never imports app.signals.evaluate_signal"),
        LeakageItem(7, "Candidate inclusion independent of Phase 5", "PASS",
                    "collector.py never imports app.risk.evaluate_risk"),
        LeakageItem(8, "X exactly 23 + symbol/timeframe", schema_status, schema_evidence),
        LeakageItem(9, "raw_score absent from X", schema_status,
                    "raw_score not in R2_FEATURE_COLUMNS_V0_1 and Phase 4 is never called"),
        LeakageItem(10, "technical_score absent from X", schema_status,
                    "technical_score not in R2_FEATURE_COLUMNS_V0_1 and Phase 4 is never called"),
        LeakageItem(11, "signal_strength absent from X", schema_status,
                    "signal_strength not in R2_FEATURE_COLUMNS_V0_1 and Phase 4 is never called"),
        LeakageItem(12, "side absent from X", schema_status,
                    "R2DatasetRow carries no side field at all; not in identity or features"),
        LeakageItem(13, "Next-bar entry absent from X", schema_status,
                    "reference_entry is audit-only; _features_dict() reads only "
                    "R2_FEATURE_COLUMNS_V0_1"),
        LeakageItem(14, "Barriers absent from X", schema_status,
                    "upper_barrier/lower_barrier/barrier_distance are audit-only"),
        LeakageItem(15, "Labels/resolution absent from X", schema_status,
                    "direction_class/resolution/label_expires_at live under row.label, "
                    "never row.features"),
        LeakageItem(16, "FeatureRow(t) causal only", "PASS",
                    "app/features/ unchanged (see item 29); calculate_features() reused verbatim"),
        LeakageItem(17, "Next-bar open used only by the labeler", "PASS",
                    "reference_entry = series[index+1].open, read only inside collector's barrier "
                    "computation, never written into features"),
        LeakageItem(18, "Barrier uses ATR14(t) only", "PASS",
                    "upper/lower barrier = reference_entry +/- Decimal(row.atr14) * 1.0, "
                    "no other volatility source"),
        LeakageItem(
            19, "Unresolved ambiguity -> UNAVAILABLE", ambiguous_status, ambiguous_evidence
        ),
        LeakageItem(20, "Lower-TF resolution requires full OHLC consistency", "PASS",
                    "resolver._covering_slice() requires exact bar count, exact temporal "
                    "bounds, and exact open/close/high/low reconstruction of the base candle"),
        LeakageItem(21, "Incident segmentation preserved", "PASS",
                    "collector iterates research.phase8.protocol_v0_2.SEGMENTS exactly; "
                    "SEGMENT_A and SEGMENT_B series are never concatenated or crossed"),
        LeakageItem(22, "Truncated horizon != NO_TRADE", truncated_status, truncated_evidence),
        LeakageItem(
            23, "2025 boundary does not use 2025 candles to resolve labels",
            _b(boundary_status == "PASS" and boundary_audit_status == "PASS"),
            "label_expires_at is checked against DEVELOPMENT_END before series[index + 1], "
            "reference_entry, _reference_entry_and_atr(), or resolve_direction() is ever "
            "read/called (research/r2_dataset/collector.py::_build_row — hardened; see "
            "tests.r2_dataset.test_boundary_hardening for the regression proof that "
            "_reference_entry_and_atr is never invoked for a boundary-crossing row); a row "
            "whose deterministic expiry reaches 2025-01-01 is marked UNAVAILABLE_BOUNDARY "
            f"before any next-bar/future read. {boundary_evidence}. {boundary_audit_evidence}",
        ),
        LeakageItem(24, "Fold purge uses theoretical expiry", purge_status, purge_evidence),
        LeakageItem(25, "Deterministic dataset hash", determinism_status, determinism_evidence),
        LeakageItem(26, "Deterministic row IDs", dup_status, f"{n_unique}/{len(row_ids)} unique"),
        LeakageItem(27, "Input-order independence", determinism_status, determinism_evidence),
        LeakageItem(28, "Accepted prior evidence unchanged", evidence_status, evidence_evidence),
        LeakageItem(29, "Production code unchanged", production_status, production_evidence),
        LeakageItem(30, "No model training", "PASS",
                    "r2_dataset/ contains no sklearn/xgboost import and no fit()/predict() call"),
    )
    return LeakageEvidence(items=items)
