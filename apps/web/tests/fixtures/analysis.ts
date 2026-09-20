import type { DecisionSupportAnalysis } from "../../lib/contracts/analysis";

const BASE_CANDLE = {
  provider: "BINANCE" as const,
  market: "CRYPTO" as const,
  symbol: "BTCUSDT",
  timeframe: "H1",
  open_time: "2026-09-20T06:00:00Z",
  close_time: "2026-09-20T06:59:59.999Z",
  open: "80100.00000000",
  high: "80500.00000000",
  low: "80000.00000000",
  close: "80380.01000000",
  volume: "125.50000000",
  quote_volume: "10093500.00000000",
  trade_count: 4210,
  is_closed: true,
  fetched_at: "2026-09-20T07:00:05Z",
};

const BASE_FEATURES = {
  feature_version: "features-v0.1",
  symbol: "BTCUSDT",
  timeframe: "H1",
  open_time: "2026-09-20T06:00:00Z",
  ema20: 80200.5,
  ema50: 79800.25,
  ema100: 79000.1,
  ema20_slope: 0.002,
  ema50_slope: 0.0015,
  close_vs_ema20: 0.0022,
  close_vs_ema50: 0.0072,
  close_vs_ema100: 0.0175,
  rsi14: 58.4,
  atr14: 320.5,
  atr14_pct: 0.004,
  bb_middle20: 80100,
  bb_upper20_2: 80900,
  bb_lower20_2: 79300,
  bb_position20: 0.62,
  bb_width20: 0.02,
  return_volatility20: 0.012,
  adx14: 24.1,
  plus_di14: 28.4,
  minus_di14: 15.2,
  structure_high20: 80900,
  structure_low20: 79200,
  distance_to_structure_high20: 519.99,
  distance_to_structure_low20: 1180.01,
  breakout_high20: false,
  breakdown_low20: false,
  volume_change_1: 0.05,
  volume_zscore20: 0.8,
  return_1: 0.001,
  return_3: 0.003,
  return_12: 0.012,
  return_24h_equivalent: 0.024,
  is_ready: true,
};

const VERSIONS = {
  contract_version: "decision-support-analysis-v0.1",
  feature_version: "features-v0.1",
  strategy_version: "trend-baseline-v0.1",
  risk_version: "risk-v0.1",
};

export function buildAnalysisFixture(
  overrides: Partial<DecisionSupportAnalysis> = {},
): DecisionSupportAnalysis {
  return {
    contract_version: "decision-support-analysis-v0.1",
    market_overview: {
      symbol: "BTCUSDT",
      timeframe: "H1",
      latest_closed_candle: BASE_CANDLE,
      features: BASE_FEATURES,
      market_data_as_of: "2026-09-20T07:00:05Z",
      market_data_provider: "BINANCE",
    },
    technical_analysis: {
      technical_bias: "BUY",
      technical_score: 6,
      signal_strength: 72,
      contributions: [
        { rule_id: "EMA_TREND_STACK", score: 3 },
        { rule_id: "ADX_TREND_STRENGTH", score: 2 },
        { rule_id: "RSI_MOMENTUM", score: 1 },
      ],
      quality_notes: [],
    },
    risk_scenario: {
      status: "AVAILABLE",
      analysis_price: "80380.01000000",
      reference_entry: "80390.50000000",
      entry_source: "BINANCE_SPOT_LAST_TRADE",
      entry_as_of: "2026-09-20T07:00:10Z",
      decision: {
        risk_version: "risk-v0.1",
        strategy_version: "trend-baseline-v0.1",
        feature_version: "features-v0.1",
        symbol: "BTCUSDT",
        timeframe: "H1",
        analysis_open_time: "2026-09-20T06:00:00Z",
        style: "DAY_TRADE",
        candidate_direction: "BUY",
        direction: "BUY",
        analysis_price: "80380.01000000",
        entry: "80390.50000000",
        atr14: "320.50000000",
        structure_reference: "79200.00000000",
        structure_stop: "79150.00000000",
        minimum_stop: "79900.00000000",
        risk_distance: "490.50000000",
        max_allowed_risk_distance: "961.50000000",
        stop: "79900.00000000",
        targets: [
          { level: 1, price: "81371.50000000", rr: 2 },
          { level: 2, price: "81862.00000000", rr: 3 },
          { level: 3, price: "82352.50000000", rr: 4 },
        ],
        horizon_bars: 12,
        expires_at: "2026-09-20T19:00:00Z",
        signal_strength: 72,
        confidence: null,
        risk_reasons: [],
      },
    },
    versions: VERSIONS,
    ...overrides,
  };
}

export function buildAnalysisUnavailableFixture(): DecisionSupportAnalysis {
  const base = buildAnalysisFixture();
  return {
    ...base,
    risk_scenario: {
      status: "UNAVAILABLE_NO_REFERENCE_ENTRY",
      analysis_price: "80380.01000000",
      reference_entry: null,
      entry_source: null,
      entry_as_of: null,
      decision: null,
    },
  };
}

export function buildAnalysisNoTradeFixture(): DecisionSupportAnalysis {
  const base = buildAnalysisFixture();
  return {
    ...base,
    risk_scenario: {
      ...base.risk_scenario,
      decision: {
        ...base.risk_scenario.decision!,
        direction: "NO_TRADE",
        entry: null,
        stop: null,
        targets: [],
        horizon_bars: null,
        expires_at: null,
        risk_reasons: ["STOP_TOO_WIDE"],
      },
    },
  };
}
