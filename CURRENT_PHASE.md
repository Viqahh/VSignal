# Current Phase

**Phase 8 — Baseline Evaluation** (research / evaluation, not feature development)

Primary prompt:

- `prompts/PHASE_8_CLAUDE_PROMPT.md`

Protocol / evidence: `services/engine/research/phase8/` and
`docs/BASELINE_EVALUATION.md`.

## Status

- Phase 0 — DONE
- Phase 1 — DONE (accepted; commit `61d6ac0`)
- Phase 2 — DONE (accepted, incl. hardening `2ff60e6`)
- Phase 3 — DONE (accepted, incl. numerical hardening `3c96179`)
- Phase 4 — DONE (accepted, incl. strategy-version lock `41817f3`)
- Phase 5 — DONE (accepted, incl. expiry patch `4842487` + repro hardening `813165b`)
- Phase 6 — DONE (accepted, incl. persistence-contract hardening `6b8254b`)
- Phase 7 — DONE (accepted, incl. hardening `0c420de` + methodology integrity `faf2569`)
- Phase 8 — **ACTIVE / BLOCKED** — protocol + code + tests complete; the official
  empirical experiment is blocked by a real gap in Binance Spot history
- Phase 9 — LOCKED

## Phase 8 — what is done

- Frozen protocol `baseline-eval-v0.1` (`services/engine/research/phase8/protocol.py`):
  official window `2022-01-01T00:00:00Z .. 2026-01-01T00:00:00Z`, four calendar
  years, BINANCE/CRYPTO, BTCUSDT/ETHUSDT/BNBUSDT/SOLUSDT × M15/H1/H4, four cost
  scenarios (`BASE == BACKTEST_V0_1`), calendar buckets, sample guardrails
  100/30, `mirror-direction-v0.1` benchmark, 15-item leakage review.
- `research/phase8/`: deterministic chunked acquisition (Phase 2 provider only,
  ≤ 45000 candles/call, fixed `reference_time`, exact-count + gap validation,
  canonical gzipped-JSONL snapshots hashed over uncompressed bytes,
  `phase8-dataset-v1` manifest), memory-bounded per-symbol `run_backtest`
  evaluation, cost re-pricing (proven equivalent to a full rerun),
  calendar-year stability, concentration, outlier, benchmark, reconciliation,
  gates (§31/§32), and the JSON/Markdown/RUN_MANIFEST/LEAKAGE_REVIEW generators.
- 42 deterministic Phase 8 tests (`services/engine/tests/phase8/`), no live HTTP.
  Full suite: `803 passed`; `ruff` clean.
- Frozen-code audit vs `faf2569c76edef7e65054cbe48fa47c362f5c619`: **zero diff**
  under `app/features`, `app/signals`, `app/risk`, `app/backtest`, and migrations
  `0001` / `0002`. No new migration, no new dependency, no HTTP endpoint.

## Phase 8 — why it is BLOCKED

Binance Spot suspended all trading for ~90 minutes on **2023-03-24** and never
backfilled the 15-minute klines. The M15 series has a real 5-candle gap
(`12:45..13:45Z`) for **all four official symbols**, so the frozen exact-count
contract (`M15 = 140256` per symbol, `736344` total) cannot be met, and Phase 8's
own rules forbid filling, interpolating, or substituting another source.

```
./.venv/bin/python -m research.phase8.acquire
ACQUISITION BLOCKED: BTCUSDT M15 chunk 2022-01-01T00:00:00+00:00..2023-04-14T18:00:00+00:00
failed: MarketDataInvalid: gap of 5 missing candle(s) between
2023-03-24T12:30:00+00:00 and 2023-03-24T14:00:00+00:00
```

Details and unblock options:
`services/engine/research/phase8/results/DATASET_ACQUISITION_BLOCKED.md`.

No official `BASELINE_EVALUATION.{md,json}` exists and no empirical numbers were
fabricated. Phase 8 stays **ACTIVE**; Phase 9 stays **LOCKED**. Unblocking any of
the options requires an externally-approved protocol change and a new
`baseline_evaluation_version`.
