"""Freeze a candidate before its forward window opens: `python -m research.shadow.freeze ID`.

A frozen file is never rewritten. A changed rule is a new id with a later `forward_from`.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from research.adaptive_mvp import data, sim
from research.shadow import engine

DIR = Path(__file__).parent / "candidates"
FORWARD_GATES = {
    "note": "Frozen before any forward record exists. All required; judged once, at the first "
            "time both minimums are met, or at 18 months, whichever comes first.",
    "min_trades": 100, "min_days": 180, "expectancy_r": "> 0 and > control",
    "expectancy_ci95_low": "> 0 (weekly block bootstrap)", "win_rate": "> control",
    "profit_factor_min": 1.3, "max_drawdown_r_max": 20, "stress_2x_expectancy_r": "> 0",
    "positive_quarters_min_fraction": 0.6,
}


def digest(*paths) -> str:
    h = hashlib.sha256()
    for p in paths:
        h.update(Path(p).read_bytes())
    return h.hexdigest()


def code_digest() -> str:
    """Everything that can change a shadow trade: bar decoding, rules and the shadow loop."""
    return digest(data.__file__, sim.__file__, engine.__file__)


def freeze(cid: str, spec: dict) -> Path:
    target = DIR / f"{cid}.json"
    if target.exists():
        raise SystemExit(f"{cid} is already frozen; use a new id")
    target.write_text(json.dumps({
        "id": cid, **spec, "gates": FORWARD_GATES, "code_sha256": code_digest()}, indent=1) + "\n")
    return target


def load(cid: str) -> dict:
    raw = (DIR / f"{cid}.json").read_text()
    spec = json.loads(raw)
    if spec["code_sha256"] != code_digest():
        raise SystemExit(f"{cid}: shadow code changed after freezing; refuse to record")
    return {**spec, "candidate_sha256": hashlib.sha256(raw.encode()).hexdigest()}


if __name__ == "__main__":
    print(freeze(sys.argv[1], json.loads(sys.stdin.read())))
