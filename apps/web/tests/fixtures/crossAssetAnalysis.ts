import type { CrossAssetAnalysis } from "../../lib/contracts/crossAssetAnalysis";

export function buildCrossAssetAnalysisFixture(
  overrides: Partial<CrossAssetAnalysis> = {},
): CrossAssetAnalysis {
  return {
    contract_version: "cross-asset-analysis-v0.1",
    feature_version: "cross-asset-features-v0.1",
    risk_version: "cross-asset-risk-v0.1",
    instrument: "EURUSD",
    asset_class: "FOREX",
    timeframe: "M15",
    data_shape: "OHLC",
    direction: "BUY",
    signal_strength: 83,
    confidence: null,
    strategy_requested: "AUTO",
    strategy_used: "SYSTEMATIC_QUANT",
    style: "DAY_TRADE",
    market_state: "TRENDING_UP",
    indicators: [
      {
        indicator: "MA20_RELATION",
        value: "0.012",
        bias: "BULLISH",
        score: 2,
        description: "Price versus 20-observation mean",
      },
      {
        indicator: "MOMENTUM10",
        value: "0.018",
        bias: "BULLISH",
        score: 2,
        description: "Ten-observation momentum",
      },
      {
        indicator: "RSI14",
        value: "58",
        bias: "BULLISH",
        score: 1,
        description: "RSI-style confluence",
      },
    ],
    entry: "1.125",
    stop_loss: "1.12",
    take_profit: "1.134",
    generated_at: "2026-09-23T12:00:00Z",
    latest_observation: "2026-09-23T11:30:00Z",
    provider: "TWELVE_DATA",
    data_semantics: "Real closed OHLC bars; volume is not used.",
    capability_provenance: {
      provider: "TWELVE_DATA",
      instrument: "EURUSD",
      data_kind: "INTRADAY_CANDLES",
      timeframe: "M15",
      scope: "CONTROLLED_PREFLIGHT",
      verified_in: "D163A1",
    },
    explanation: {
      status: "DETERMINISTIC_FALLBACK",
      summary: "BUY was produced by deterministic trend rules.",
      points: ["closed OHLC bars", "Price versus 20-observation mean"],
    },
    ...overrides,
  };
}

/** A cTrader US100 analysis -- the exact shape production returned as 502. */
export function buildCtraderAnalysisFixture(
  overrides: Partial<CrossAssetAnalysis> = {},
): CrossAssetAnalysis {
  return buildCrossAssetAnalysisFixture({
    instrument: "US100",
    asset_class: "INDEX",
    timeframe: "M15",
    provider: "CTRADER",
    capability_provenance: {
      provider: "CTRADER",
      instrument: "US100",
      data_kind: "INTRADAY_CANDLES",
      timeframe: "M15",
      scope: "CONTROLLED_PREFLIGHT",
      verified_in: "CTRADER_LIVE_RECOVERY",
    },
    entry: "24500",
    stop_loss: "24400",
    take_profit: "24700",
    ...overrides,
  });
}

export function buildSilverReferenceAnalysisFixture(
  overrides: Partial<CrossAssetAnalysis> = {},
): CrossAssetAnalysis {
  return buildCrossAssetAnalysisFixture({
    instrument: "XAGUSD",
    asset_class: "METAL",
    timeframe: null,
    data_shape: "DAILY_REFERENCE",
    style: "SWING",
    latest_observation: "2026-09-23",
    provider: "ALPHA_VANTAGE",
    data_semantics: "Daily benchmark/reference series; no OHLC, ATR, wick or breakout semantics.",
    capability_provenance: {
      provider: "ALPHA_VANTAGE",
      instrument: "XAGUSD",
      data_kind: "DAILY_REFERENCE",
      timeframe: null,
      scope: "CONTROLLED_PREFLIGHT",
      verified_in: "D163D",
    },
    ...overrides,
  });
}
