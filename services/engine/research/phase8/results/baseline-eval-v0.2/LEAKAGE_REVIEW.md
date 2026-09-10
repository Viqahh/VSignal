# VSignal Phase 8 — Leakage Review

`baseline-eval-v0.2` — dataset `phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec`

Overall: **NO LEAKAGE-CRITICAL FAILURE**

A leakage-critical FAIL makes `SUPPORTED` and an overall positive disposition impossible. The gate and this review consume the *same* leakage-evidence object.

Critical items: [1, 2, 3, 4, 9, 10, 13, 14]

## 1. Features use data only through closed candle t (critical)

- **PASS**
- Evidence: `features-v0.1` frozen; causal contract in `docs/FEATURE_SPEC.md`; `tests/features/test_causality.py` prefix invariance.

## 2. Historical entry is next candle open (critical)

- **PASS**
- Evidence: `app/backtest/engine.py` `series[i+1]`; `docs/BACKTEST_METHOD.md` §Signal timing; `tests/backtest/test_engine.py`.

## 3. Future mutation cannot change historical FeatureRow/SignalDecision/RiskDecision (critical)

- **PASS**
- Evidence: `tests/backtest/test_no_lookahead.py` (mutate strictly after decision+entry; decision byte-for-byte identical).

## 4. Lower-timeframe auxiliary data affects outcome ambiguity only (critical)

- **PASS**
- Evidence: `app/backtest/barriers.py` `_covering_slice` / `_resolve_ambiguous`; `tests/backtest/test_barriers.py`, `test_base_series.py`.

## 5. Official window frozen before results

- **PASS**
- Evidence: `research/phase8/protocol_v0_2.py` outer window `OFFICIAL_START/OFFICIAL_END` (2022-01-01 .. 2026-01-01), inherited unchanged from v0.1.

## 6. Calendar buckets frozen before results

- **PASS**
- Evidence: `YEAR_BUCKETS` (2022/2023/2024/2025), inherited unchanged.

## 7. Cost scenarios frozen before results

- **PASS**
- Evidence: `COST_SCENARIOS` ZERO/BASE/STRESS_MEDIUM/STRESS_HIGH, inherited unchanged; `BASE == BACKTEST_V0_1`.

## 8. Benchmark frozen before results

- **PASS**
- Evidence: `mirror-direction-v0.1` mirror geometry, no RNG; `tests/phase8/test_benchmark.py`.

## 9. Strategy/risk/backtest code not changed to improve metrics (critical)

- **PASS**
- Evidence: `git diff faf2569c76ed -- services/engine/app/features/ services/engine/app/signals/ services/engine/app/risk/ services/engine/app/backtest/ 0001_phase6_initial.py 0002_phase7_backtest_runs.py` is empty

## 10. No parameter search / grid search (critical)

- **PASS**
- Evidence: Phase 8 runs the single frozen `trend-baseline-v0.1` / `risk-v0.1` / `backtest-v0.1`; no threshold / RSI / ADX / EMA / ATR / TP / horizon tuning.

## 11. Losses / expired outcomes retained

- **PASS**
- Evidence: `app/backtest/metrics.py` counts WIN/LOSS/EXPIRED; outlier code removes only the highest *positive* observations (`analysis._trimmed_positive_expectancy`), never a loss.

## 12. INSUFFICIENT_DATA handled exactly by Phase 7

- **PASS**
- Evidence: `app/backtest/barriers.py` truncated horizon -> INSUFFICIENT_DATA; excluded from evaluated denominators by `group_metrics`; segment-boundary INSUFFICIENT_DATA reported.

## 13. Acquisition uses authoritative Phase 2 Binance normalization; no forbidden source (critical)

- **PASS**
- Evidence: `research/phase8/acquire.py` uses `MarketDataService` / `BinanceSpotProvider` only (no ccxt / yfinance / scraping / API key / second exchange). Missing candles are **never** filled, interpolated, or synthesized; the incident interval is a protocol exclusion, and no candle inside it is supplied to Phase 7.

## 14. Dataset gap / count validation passed (critical)

- **PASS**
- Evidence: actual included total 736176 == expected 736176; per-segment exact-count and `validate_sequence` (no in-segment gaps) enforced in `acquire._validate_full_series`

## 15. Dataset and per-symbol/segment Phase 7 hashes recorded

- **PASS**
- Evidence: phase8 dataset id `phase8-dataset-v2:d219eefa267591d4fb1734fae364147c40c6e97122c07cfcb405cb47c17a73ec`; per-series content sha256 [BNBUSDT/H1/SEGMENT_A=ebece980365c; BNBUSDT/H1/SEGMENT_B=6511fa5bc832; BNBUSDT/H4/SEGMENT_A=c49c1a3f9f9f; BNBUSDT/H4/SEGMENT_B=df1455a2b957; BNBUSDT/M15/SEGMENT_A=a07cc0887cd4; BNBUSDT/M15/SEGMENT_B=cc64e053872b; BTCUSDT/H1/SEGMENT_A=eb2233b85491; BTCUSDT/H1/SEGMENT_B=ade134185fe9; BTCUSDT/H4/SEGMENT_A=7b64aca0f3d5; BTCUSDT/H4/SEGMENT_B=4913048abfa9; BTCUSDT/M15/SEGMENT_A=3f5364892c11; BTCUSDT/M15/SEGMENT_B=52218187236d; ETHUSDT/H1/SEGMENT_A=c23f5ec69af6; ETHUSDT/H1/SEGMENT_B=05f49f9eb469; ETHUSDT/H4/SEGMENT_A=ad9e95ca2070; ETHUSDT/H4/SEGMENT_B=35c888c25282; ETHUSDT/M15/SEGMENT_A=b2e0c091d1e5; ETHUSDT/M15/SEGMENT_B=ddeadad579f1; SOLUSDT/H1/SEGMENT_A=cf98c5fcb135; SOLUSDT/H1/SEGMENT_B=21683c7703fc; SOLUSDT/H4/SEGMENT_A=8f35095b13bc; SOLUSDT/H4/SEGMENT_B=6bd5f72b877d; SOLUSDT/M15/SEGMENT_A=5e40198acd13; SOLUSDT/M15/SEGMENT_B=109adda05c05]; per-symbol/segment Phase 7 dataset_version [BNBUSDT/SEGMENT_A=vsignal-dataset-v1:e1e17547eee530626992471a16be13cccf2684b97b4ef48233a365438f3f3714; BNBUSDT/SEGMENT_B=vsignal-dataset-v1:bc8f500062bc6ae9761acc15a46f1f0d0f8accf1ebca662e86c6ec463b7eadde; BTCUSDT/SEGMENT_A=vsignal-dataset-v1:1a162ba220d18dc7a6c2ecc45e3476e24eb619b1a120b4707976df5940c51ef7; BTCUSDT/SEGMENT_B=vsignal-dataset-v1:048a5c48b07f457599ed2483bc39dccfe20a714e949e38cb8af72a694a8d91ad; ETHUSDT/SEGMENT_A=vsignal-dataset-v1:b996653088d838315638f0997f3033a9c34a017e7a8f5871fbab7597c8933223; ETHUSDT/SEGMENT_B=vsignal-dataset-v1:2f55c0d2cc29e049b9a626aafaaba971cac1cc36fa1db0943604746b93564eab; SOLUSDT/SEGMENT_A=vsignal-dataset-v1:81821fd8d7a2854524c45ddb7dc08e8c29d09691f606f920c36c457ff10a27be; SOLUSDT/SEGMENT_B=vsignal-dataset-v1:e639612364877576a0287a992e1b15bb32ee8bd71c5c5c40ce8723f0b1bc4667].

