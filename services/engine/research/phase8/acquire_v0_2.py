"""CLI: ``python -m research.phase8.acquire_v0_2``.

Segmented acquisition of the official ``baseline-eval-v0.2`` dataset (24 series =
4 symbols x 3 timeframes x 2 segments) around the frozen 2023-03-24 Binance Spot
exchange-halt exclusion. Same accepted Phase 2 provider, same deterministic
chunk cap and fixed reference time, no fill / interpolation / substitution.
"""

from .acquire import main_v0_2

if __name__ == "__main__":
    raise SystemExit(main_v0_2())
