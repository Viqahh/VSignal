# VSignal Testing Strategy

Full testing requirements are in
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md) §28. This file states
what is tested now and what is planned.

## Principles

- Tests check **behaviour and invariants**, not a mirror of the implementation.
- No test depends on a live external API; providers are exercised through
  recorded fixtures (from Phase 2).
- Numerical code is compared against independently verified reference values.
- Time-series evaluation never randomly shuffles observations.

## Current — Phase 1

| Area | Test | Location |
|---|---|---|
| Engine — health endpoint | `GET /health` returns `200` and the exact payload `{"status":"ok","service":"vsignal-engine"}`; response is identical across calls | `services/engine/tests/test_health.py` |
| Engine — configuration | `DATABASE_URL` defaults to `None`; `require_database_url()` raises `RuntimeError` when unset and returns the value from the environment when set | `services/engine/tests/test_config.py` |
| Engine — app import | `import app.main` succeeds | run in CI / dev (`python -c "import app.main"`) |
| Web — lint | `pnpm lint` (eslint-config-next) passes | CI + local |
| Web — typecheck | `pnpm typecheck` (`tsc --noEmit`) passes | CI + local |
| Web — build | `pnpm build` (`next build`) succeeds | CI + local |

Runner: `pytest` for the engine (config in `services/engine/pyproject.toml`).
There is no web test runner yet — the web app is a placeholder page, so lint,
typecheck, and build are the meaningful checks.

## Planned (later phases)

Marked planned — not implemented.

- **Unit tests** — candle validation; each feature/indicator; score rules; SL/TP
  calculations; RR validation; expiration; outcome classification;
  ambiguous-bar policy. (Phases 2–5)
- **Provider fixture tests** — parse recorded Binance responses; reject malformed
  candles; closed-candle filtering. (Phase 2)
- **Indicator reference tests** — EMA/RSI/ATR/ADX outputs vs independently
  verified cases; warm-up rows excluded. (Phase 3)
- **Signal tests** — deterministic fixtures; symmetric BUY/SELL; no forced trade;
  data-quality failure yields no signal. (Phase 4)
- **Risk calculation tests** — every numeric invariant
  (`SL < entry < TP1 < TP2 < TP3` for BUY, symmetric for SELL; max-stop rule).
  (Phase 5)
- **Persistence / integration tests** — FastAPI routes, PostgreSQL signal
  persistence, lifecycle, duplicate-event safety. (Phase 6)
- **Backtest regression tests** — a small frozen dataset: same strategy version +
  same dataset + same config produces identical results. (Phase 7)
- **ML leakage tests** — train/test time boundaries; no null/inf feature
  leakage; deterministic seed; saved-model load/inference; feature-order
  consistency; probability bounds; calibration. (Phases 11–13)
- **LLM schema tests** — for the Gemini API explanation layer: schema validity;
  prohibited numeric mutation; symbol/timeframe consistency; response length;
  graceful failure/fallback. Ordinary CI does not call the live API or depend on
  exact natural-language wording. A zero-shot LLM prediction benchmark, if run,
  is research-only and is not a CI gate. (Phase 9)
