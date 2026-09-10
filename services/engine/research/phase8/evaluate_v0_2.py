"""CLI: ``python -m research.phase8.evaluate_v0_2``.

Runs the accepted Phase 7 backtester per symbol per segment, aggregates, and
writes the ``baseline-eval-v0.2`` evidence under
``research/phase8/results/baseline-eval-v0.2/``. Refuses an incomplete/invalid
manifest. No live Binance (reads local snapshots written by ``acquire_v0_2``).
"""

from __future__ import annotations

import json
import sys

from .acquire import DATA_DIR, RESULTS_DIR
from .evaluate import EvaluationError, _print_console_summary, run_evaluation_v0_2
from .report import write_reports

_OUT_DIR = RESULTS_DIR / "baseline-eval-v0.2"


def main() -> int:
    manifest_path = _OUT_DIR / "DATASET_MANIFEST.json"
    try:
        if not manifest_path.exists():
            raise EvaluationError(
                f"missing {manifest_path}; run `python -m research.phase8.acquire_v0_2` first"
            )
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        result = run_evaluation_v0_2(data_dir=DATA_DIR, manifest=manifest)
        written = write_reports(result, manifest=manifest, results_dir=_OUT_DIR)
    except EvaluationError as exc:
        print(f"V0.2 EVALUATION BLOCKED: {exc}", file=sys.stderr)
        return 2

    _print_console_summary(result)
    print("Reports written:")
    for p in written:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
