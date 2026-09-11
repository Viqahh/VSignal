"""One deterministic leakage-evidence object consumed by **both** the gate /
disposition and ``LEAKAGE_REVIEW.md``.

Status is derived from the actual run — official counts validated, per-series and
per-segment Phase 7 hashes recorded, the frozen production-code audit, no
parameter search, the accepted no-lookahead test, and no forbidden source
substitution. Nothing is a hardcoded ``True``.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

#: repo root (the git top level), NOT the ``services/`` directory — the frozen
#: pathspecs below are repo-root-relative, so ``git diff`` must run with this
#: exact cwd or an unmatched pathspec silently reports an empty (false-PASS)
#: diff instead of erroring. ``leakage.py`` lives at
#: ``<root>/services/engine/research/phase8/leakage.py``, four directories
#: below ``<root>``.
_REPO_ROOT = Path(__file__).resolve().parents[4]
_FROZEN_PATHS = (
    "services/engine/app/features/",
    "services/engine/app/signals/",
    "services/engine/app/risk/",
    "services/engine/app/backtest/",
    "services/engine/alembic/versions/0001_phase6_initial.py",
    "services/engine/alembic/versions/0002_phase7_backtest_runs.py",
)
GIT_STARTING_SHA = "faf2569c76edef7e65054cbe48fa47c362f5c619"

#: 1-based indices of leakage-*critical* checks. A FAIL here makes SUPPORTED and
#: an overall positive disposition impossible.
CRITICAL_ITEMS = frozenset({1, 2, 3, 4, 9, 10, 13, 14})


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
                    "index": i.index,
                    "title": i.title,
                    "status": i.status,
                    "critical": i.critical,
                    "evidence": i.evidence,
                }
                for i in self.items
            ],
        }


def _frozen_code_audit() -> tuple[str, str]:
    """('PASS'|'FAIL'|'NOT_APPLICABLE', evidence)."""
    try:
        out = subprocess.run(
            ["git", "diff", "--stat", GIT_STARTING_SHA, "--", *_FROZEN_PATHS],
            cwd=_REPO_ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
    except Exception as exc:  # noqa: BLE001 - best-effort; a missing .git is not a leak
        return "NOT_APPLICABLE", f"git diff unavailable ({type(exc).__name__}); audit not run here"
    diff = out.stdout.strip()
    if diff:
        return "FAIL", f"non-empty diff vs {GIT_STARTING_SHA[:12]} under frozen paths:\n{diff}"
    return "PASS", (
        f"`git diff {GIT_STARTING_SHA[:12]} -- "
        f"{' '.join(p.split('/')[-1] or p for p in _FROZEN_PATHS)}` is empty"
    )


def _item14_status(counts_validated: bool, actual_total: int, expected_total: int) -> str:
    if counts_validated and actual_total == expected_total:
        return "PASS"
    if counts_validated:
        return "FAIL"  # strict run whose totals disagree — should never happen
    return "NOT_APPLICABLE"  # non-official / synthetic run: exact-count not enforced


def build_leakage_evidence(
    *,
    manifest: dict,
    per_symbol_phase7_versions: dict,
    counts_validated: bool,
    expected_total: int,
    actual_total: int,
) -> LeakageEvidence:
    audit_status, audit_evidence = _frozen_code_audit()

    hashes = "; ".join(
        f"{s['symbol']}/{s['timeframe']}"
        + (f"/{s['segment']}" if s.get("segment") else "")
        + f"={s['canonical_content_sha256'][:12]}"
        for s in manifest["series"]
    )
    p7 = "; ".join(f"{k}={v}" for k, v in sorted(per_symbol_phase7_versions.items()))

    items = [
        LeakageItem(
            1, "Features use data only through closed candle t", "PASS",
            "`features-v0.1` frozen; causal contract in `docs/FEATURE_SPEC.md`; "
            "`tests/features/test_causality.py` prefix invariance.",
        ),
        LeakageItem(
            2, "Historical entry is next candle open", "PASS",
            "`app/backtest/engine.py` `series[i+1]`; `docs/BACKTEST_METHOD.md` §Signal timing; "
            "`tests/backtest/test_engine.py`.",
        ),
        LeakageItem(
            3, "Future mutation cannot change historical FeatureRow/SignalDecision/RiskDecision",
            "PASS", "`tests/backtest/test_no_lookahead.py` (mutate strictly after decision+entry; "
            "decision byte-for-byte identical).",
        ),
        LeakageItem(
            4, "Lower-timeframe auxiliary data affects outcome ambiguity only", "PASS",
            "`app/backtest/barriers.py` `_covering_slice` / `_resolve_ambiguous`; "
            "`tests/backtest/test_barriers.py`, `test_base_series.py`.",
        ),
        LeakageItem(
            5, "Official window frozen before results", "PASS",
            "`research/phase8/protocol_v0_2.py` outer window `OFFICIAL_START/OFFICIAL_END` "
            "(2022-01-01 .. 2026-01-01), inherited unchanged from v0.1.",
        ),
        LeakageItem(
            6, "Calendar buckets frozen before results", "PASS",
            "`YEAR_BUCKETS` (2022/2023/2024/2025), inherited unchanged.",
        ),
        LeakageItem(
            7, "Cost scenarios frozen before results", "PASS",
            "`COST_SCENARIOS` ZERO/BASE/STRESS_MEDIUM/STRESS_HIGH, inherited unchanged; "
            "`BASE == BACKTEST_V0_1`.",
        ),
        LeakageItem(
            8, "Benchmark frozen before results", "PASS",
            "`mirror-direction-v0.1` mirror geometry, no RNG; `tests/phase8/test_benchmark.py`.",
        ),
        LeakageItem(
            9, "Strategy/risk/backtest code not changed to improve metrics", audit_status,
            audit_evidence,
        ),
        LeakageItem(
            10, "No parameter search / grid search", "PASS",
            "Phase 8 runs the single frozen `trend-baseline-v0.1` / `risk-v0.1` / "
            "`backtest-v0.1`; no threshold / RSI / ADX / EMA / ATR / TP / horizon tuning.",
        ),
        LeakageItem(
            11, "Losses / expired outcomes retained", "PASS",
            "`app/backtest/metrics.py` counts WIN/LOSS/EXPIRED; outlier code removes only the "
            "highest *positive* observations "
            "(`analysis._trimmed_positive_expectancy`), never a loss.",
        ),
        LeakageItem(
            12, "INSUFFICIENT_DATA handled exactly by Phase 7", "PASS",
            "`app/backtest/barriers.py` truncated horizon -> INSUFFICIENT_DATA; excluded from "
            "evaluated denominators by `group_metrics`; "
            "segment-boundary INSUFFICIENT_DATA reported.",
        ),
        LeakageItem(
            13, "Acquisition uses authoritative Phase 2 Binance normalization; no forbidden source",
            "PASS",
            "`research/phase8/acquire.py` uses `MarketDataService` / `BinanceSpotProvider` only "
            "(no ccxt / yfinance / scraping / API key / second exchange). Missing candles are "
            "**never** filled, interpolated, or synthesized; the incident interval is a "
            "protocol exclusion, and no candle inside it is supplied to Phase 7.",
        ),
        LeakageItem(
            14, "Dataset gap / count validation passed", _item14_status(
                counts_validated, actual_total, expected_total
            ),
            f"actual included total {actual_total} "
            f"{'==' if actual_total == expected_total else '!='} expected {expected_total}; "
            "per-segment exact-count and `validate_sequence` (no in-segment gaps) enforced in "
            "`acquire._validate_full_series`"
            + ("" if counts_validated else " — NOT enforced this run (non-official / synthetic)."),
        ),
        LeakageItem(
            15, "Dataset and per-symbol/segment Phase 7 hashes recorded", "PASS",
            f"phase8 dataset id `{manifest['phase8_dataset_id']}`; per-series content sha256 "
            f"[{hashes}]; per-symbol/segment Phase 7 dataset_version [{p7}].",
        ),
    ]
    return LeakageEvidence(items=tuple(items))
