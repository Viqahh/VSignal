# VSignal Product Requirements Document

Status: draft for the research phase. Source of truth for technical detail is
[`RESEARCH_AND_SYSTEM_SPEC.md`](RESEARCH_AND_SYSTEM_SPEC.md); this document covers
product intent only and does not restate the spec.

Current implementation phase: **Phase 1 — Project Foundation**.

## Product overview

VSignal is a research-first trading-signal platform. It produces technical market
analysis for a fixed set of crypto instruments: a direction (BUY / SELL /
NO_TRADE), an entry, a stop loss, three take-profit levels, a signal-strength
value, a short technical explanation, an invalidation condition, and the market
data provenance behind the call. Every signal is stored and its outcome tracked.

VSignal is a software and research project, not a licensed advisory service.

## Problem statement

Retail "AI trading signal" products typically ask a large language model to look
at a price and invent a BUY or SELL. The output cannot be reproduced, its
historical performance is not measured honestly (losses are filtered out), and
advertised win rates are marketing rather than evidence. There is no separation
between authoritative market data, deterministic calculation, and model opinion.

## Product objective

Produce **reproducible, testable market analysis** instead of an opaque
LLM-generated trading guess. A signal must be reconstructable from its data
snapshot, feature values, strategy version, and risk-engine version. Performance
must be measured out-of-sample with costs applied and losses included before any
performance claim is made.

## Target user

Initial users are the project team and technical collaborators doing signal
research and evaluation. A future retail/product audience is possible but no
customer persona is assumed or validated yet.

## Core workflows

All four workflows are **planned, not implemented**. Phase 1 ships only a
placeholder web page and a health endpoint.

- **Analisa Sendiri** — user picks market, symbol, and trading style; the backend
  fetches recent market data, computes features, evaluates the signal, and
  returns the analysis. (planned)
- **Analisa Chart** — user uploads a chart screenshot plus symbol/timeframe;
  vision extracts visible structure while the backend still fetches authoritative
  prices independently. (planned)
- **Signal Harian** — a scheduled scanner evaluates a watchlist around candle
  close and publishes qualifying signals. (planned)
- **Riwayat** — honest signal history with filters for active / target hit /
  stop hit / expired / invalidated. (planned)

## MVP scope

Frozen MVP direction (see spec §3, §36):

- Crypto only
- Symbols: BTCUSDT, ETHUSDT, BNBUSDT, SOLUSDT
- Timeframes: M15, H1, H4
- Market data: Binance public endpoints
- Signal types: BUY / SELL / NO_TRADE
- Deterministic trend-following baseline first
- Structure + ATR risk engine, targets at 2R / 3R / 4R
- Backtesting before any predictive ML

## Out of scope

Per spec §3.2: Forex, gold/silver, IDX equities, US equities, copy trading,
broker execution, exchange trading permissions, wallet/fund custody, leverage
recommendations, social sentiment, whale tracking, liquidation feeds, news
analysis, Telegram integration, payments/subscriptions, multi-tenant enterprise
features, reinforcement learning, LSTM/Transformer forecasting, microservice
infrastructure, Kubernetes, Redis/Kafka (unless a measured need appears).

## Functional requirements (future, high level)

Not implemented in Phase 1. Intended capabilities:

1. Fetch and validate authoritative Binance market data (closed candles only).
2. Compute the baseline feature set deterministically with warm-up handling.
3. Evaluate the versioned rule-based score into BUY / SELL / NO_TRADE.
4. Compute entry, stop, and 2R/3R/4R targets with invariant validation.
5. Persist every signal and append immutable lifecycle events.
6. Track outcomes with a triple-barrier method and conservative ambiguous-candle
   handling.
7. Backtest historically with configurable fees/slippage/spread and chronological
   splits.
8. Report performance with the full metric set (not win rate alone).
9. Optionally attach an LLM explanation that cannot alter numeric fields, via the
   Gemini API (`gemini-3.7-flash` where available/appropriate). The LLM is used
   for explanation, later chart-image interpretation, and an optional
   research-only zero-shot prediction benchmark — never as the authoritative
   predictive model or a source of calibrated confidence. OpenAI is a possible
   future alternative only.
10. Optionally analyze chart screenshots without treating pixels as price.

## Non-functional requirements

- **Reproducibility** — same inputs and versions produce the same output.
- **Auditability** — every signal traces to data, features, and versions.
- **Data freshness** — no signal is issued if market-data recency cannot be
  verified.
- **Reliability** — provider failures fail safely with bounded timeout/retry.
- **Security** — secrets stay server-side; `.env` never committed.
- **Testability** — deterministic unit tests around every calculation.
- **Deterministic numerical calculations** — indicators, risk levels, timestamps,
  and outcome classification are computed in code, never by an LLM.
- **Honest performance reporting** — losses, expiries, and cost assumptions are
  always included.

## Success criteria

From spec §35, the research version succeeds if it can:

1. fetch and validate authoritative market data,
2. reproduce features deterministically,
3. generate BUY / SELL / NO_TRADE without LLM dependence,
4. calculate valid SL and 2R/3R/4R targets,
5. persist every signal,
6. track every outcome,
7. backtest without obvious leakage,
8. report realistic performance after configured costs,
9. compare deterministic vs ML performance,
10. expose calibrated confidence only when justified,
11. explain signals through an optional structured LLM layer,
12. analyze chart screenshots without treating image pixels as live prices.

A visually attractive frontend is not proof any of these are met.

## Product risks

- **Misleading performance claims** — advertising a win rate without method,
  period, costs, and losses.
- **Lookahead bias** — future candle information leaking into signal generation
  or training.
- **Market-data licensing** — redistribution rights must be verified before
  public display.
- **Stale data** — acting on outdated candles.
- **LLM hallucination** — the explanation layer inventing or overwriting numbers.
- **Model overfitting** — a complex model that does not survive out-of-sample.
- **Survivorship / selection bias** — evaluating only instruments or periods that
  happen to look good.

## Phase status

Current implementation phase: **Phase 1 — Project Foundation**.
Phase 2 and later remain locked until Phase 1 passes external review.
