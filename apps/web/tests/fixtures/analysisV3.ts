import type { DecisionSupportAnalysisV3 } from "../../lib/contracts/analysisV3";

/**
 * Deterministic v3 fixtures mirroring the accepted engine
 * `DecisionSupportAnalysisV3` JSON shape exactly (pydantic serializes
 * `Decimal` as a JSON *string*, `tuple` as a JSON array).
 */

const CANDLE = {
  provider: "BINANCE" as const,
  market: "CRYPTO" as const,
  symbol: "BTCUSDT",
  timeframe: "H1",
  open_time: "2026-09-21T14:00:00Z",
  close_time: "2026-09-21T14:59:59.999Z",
  open: "80100.00000000",
  high: "80500.00000000",
  low: "80000.00000000",
  close: "80380.01000000",
  volume: "125.50000000",
  quote_volume: "10093500.00000000",
  trade_count: 4210,
  is_closed: true,
  fetched_at: "2026-09-21T15:00:05Z",
};

const FEATURES = {
  feature_version: "features-v0.2",
  symbol: "BTCUSDT",
  timeframe: "H1",
  open_time: "2026-09-21T14:00:00Z",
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

const MARKET_OVERVIEW = {
  symbol: "BTCUSDT",
  timeframe: "H1",
  latest_closed_candle: CANDLE,
  features: FEATURES,
  market_data_as_of: "2026-09-21T15:00:05Z",
  market_data_provider: "BINANCE",
};

const TREND_DECISION = {
  strategy_family: "TREND_FOLLOWING" as const,
  strategy_version: "trend-following-v0.1",
  feature_version: "features-v0.2",
  symbol: "BTCUSDT",
  timeframe: "H1",
  analysis_open_time: "2026-09-21T14:00:00Z",
  direction: "BUY" as const,
  strategy_score: 6,
  max_abs_strategy_score: 8,
  signal_strength: 75,
  confidence: null,
  contributions: [{ rule_id: "EMA_STACK_BULL", score: 3 }],
  quality_reasons: [] as string[],
};

const RISK_DECISION = {
  risk_version: "risk-v0.3",
  strategy_family: "TREND_FOLLOWING" as const,
  strategy_version: "trend-following-v0.1",
  feature_version: "features-v0.2",
  symbol: "BTCUSDT",
  timeframe: "H1",
  analysis_open_time: "2026-09-21T14:00:00Z",
  trading_style: "DAY_TRADE" as const,
  candidate_direction: "BUY" as const,
  direction: "BUY" as const,
  analysis_price: "80380.01000000",
  entry: "80400.00000000",
  atr14: "320.50000000",
  structure_reference: "79200.00000000",
  structure_stop: "79150.00000000",
  minimum_stop: "79920.00000000",
  risk_distance: "1250.00000000",
  max_allowed_risk_distance: "1602.50000000",
  stop: "79150.00000000",
  targets: [
    { level: 1, price: "82900.00000000", rr: 2 },
    { level: 2, price: "84150.00000000", rr: 3 },
    { level: 3, price: "85400.00000000", rr: 4 },
  ],
  holding_horizon_seconds: 43200,
  expires_at: "2026-09-22T03:00:00Z",
  signal_strength: 75,
  confidence: null,
  risk_reasons: [] as string[],
};

/** A manual TREND_FOLLOWING request with an available risk scenario. */
export function buildAnalysisV3Fixture(
  overrides: Partial<DecisionSupportAnalysisV3> = {},
): DecisionSupportAnalysisV3 {
  return {
    contract_version: "decision-support-analysis-v0.3",
    trading_style: "DAY_TRADE",
    requested_strategy_family: "TREND_FOLLOWING",
    selected_strategy_family: "TREND_FOLLOWING",
    market_overview: MARKET_OVERVIEW,
    strategy_analysis: {
      status: "AVAILABLE",
      decision: TREND_DECISION,
      unavailable_reason: null,
      routing_audit: null,
      news_evidence: null,
    },
    risk_scenario: {
      status: "AVAILABLE",
      analysis_price: "80380.01000000",
      reference_entry: "80400.00000000",
      entry_source: "BINANCE_SPOT_LAST_TRADE",
      entry_as_of: "2026-09-21T15:00:10Z",
      decision: RISK_DECISION,
    },
    versions: {
      contract_version: "decision-support-analysis-v0.3",
      feature_version: "features-v0.2",
      strategy_version: "trend-following-v0.1",
      risk_version: "risk-v0.3",
      router_version: null,
    },
    ...overrides,
  };
}

/**
 * An `AUTO` request that routed to `BREAKOUT` -- requested != selected,
 * with a routing audit and a recorded NEWS degradation.
 */
export function buildAutoRoutedV3Fixture(): DecisionSupportAnalysisV3 {
  return buildAnalysisV3Fixture({
    requested_strategy_family: "AUTO",
    selected_strategy_family: "BREAKOUT",
    strategy_analysis: {
      status: "AVAILABLE",
      decision: {
        ...TREND_DECISION,
        strategy_family: "BREAKOUT",
        strategy_version: "breakout-v0.1",
        strategy_score: 4,
        max_abs_strategy_score: 6,
        signal_strength: 66,
        contributions: [{ rule_id: "BREAKOUT_HIGH20", score: 2 }],
      },
      unavailable_reason: null,
      routing_audit: {
        router_version: "auto-router-v0.1",
        selection_reason: "BREAKOUT_REGIME",
        news_status: "UNAVAILABLE",
        news_degradation_reason: "NO_FRESH_RELEVANT_NEWS",
      },
      news_evidence: null,
    },
    versions: {
      contract_version: "decision-support-analysis-v0.3",
      feature_version: "features-v0.2",
      strategy_version: "breakout-v0.1",
      risk_version: "risk-v0.3",
      router_version: "auto-router-v0.1",
    },
  });
}

/**
 * A manual `NEWS` request that produced a directional, *scoreless*
 * decision -- `strategy_score`/`max_abs_strategy_score`/`signal_strength`
 * are all `null` by accepted contract.
 */
export function buildNewsV3Fixture(): DecisionSupportAnalysisV3 {
  return buildAnalysisV3Fixture({
    requested_strategy_family: "NEWS",
    selected_strategy_family: "NEWS",
    strategy_analysis: {
      status: "AVAILABLE",
      decision: {
        ...TREND_DECISION,
        strategy_family: "NEWS",
        strategy_version: "news-event-response-v0.1",
        direction: "SELL",
        strategy_score: null,
        max_abs_strategy_score: null,
        signal_strength: null,
        contributions: [],
      },
      unavailable_reason: null,
      routing_audit: null,
      news_evidence: {
        event: {
          event_id: "066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2",
          symbol: "BTCUSDT",
          provider: "ALPHA_VANTAGE_NEWS_SENTIMENT",
          source: "Cointelegraph",
          title: "Example market report",
          url: "https://example.test/article",
          published_at: "2026-09-21T15:08:17Z",
          fetched_at: "2026-09-21T15:57:19Z",
        },
        reaction_anchor_close_time: "2026-09-21T14:59:59.999Z",
        reaction_anchor_close: "80380.01000000",
        news_reaction_return: "-0.00420000",
      },
    },
    versions: {
      contract_version: "decision-support-analysis-v0.3",
      feature_version: "features-v0.2",
      strategy_version: "news-event-response-v0.1",
      risk_version: "risk-v0.3",
      router_version: null,
    },
  });
}

/**
 * A manual `NEWS` request that degraded: the strategy analysis is
 * `UNAVAILABLE`, which by accepted contract forces
 * `risk_scenario.status = UNAVAILABLE_STRATEGY`.
 */
export function buildNewsUnavailableV3Fixture(): DecisionSupportAnalysisV3 {
  return buildAnalysisV3Fixture({
    requested_strategy_family: "NEWS",
    selected_strategy_family: "NEWS",
    strategy_analysis: {
      status: "UNAVAILABLE",
      decision: null,
      unavailable_reason: "NEWS_PROVIDER_NOT_CONFIGURED",
      routing_audit: null,
      news_evidence: null,
    },
    risk_scenario: {
      status: "UNAVAILABLE_STRATEGY",
      analysis_price: "80380.01000000",
      reference_entry: null,
      entry_source: null,
      entry_as_of: null,
      decision: null,
    },
    versions: {
      contract_version: "decision-support-analysis-v0.3",
      feature_version: "features-v0.2",
      strategy_version: "news-event-response-v0.1",
      risk_version: "risk-v0.3",
      router_version: null,
    },
  });
}

/** A NO_TRADE result with no authoritative reference entry available. */
export function buildNoTradeNoEntryV3Fixture(): DecisionSupportAnalysisV3 {
  return buildAnalysisV3Fixture({
    strategy_analysis: {
      status: "AVAILABLE",
      decision: {
        ...TREND_DECISION,
        direction: "NO_TRADE",
        strategy_score: 1,
        signal_strength: 12,
        quality_reasons: ["SCORE_BELOW_BUY_SELL_THRESHOLD"],
      },
      unavailable_reason: null,
      routing_audit: null,
      news_evidence: null,
    },
    risk_scenario: {
      status: "UNAVAILABLE_NO_REFERENCE_ENTRY",
      analysis_price: "80380.01000000",
      reference_entry: null,
      entry_source: null,
      entry_as_of: null,
      decision: null,
    },
  });
}

/**
 * The exact production case observed during D128 NEWS verification: a
 * manual `NEWS` request where the provider IS configured and the fetch
 * SUCCEEDED, but no fresh relevant event existed. The engine returns a
 * scoreless `NO_TRADE` decision with `NO_FRESH_RELEVANT_NEWS` and no
 * `news_evidence` -- the provider is healthy, not unavailable.
 */
export function buildNewsNoFreshEventV3Fixture(): DecisionSupportAnalysisV3 {
  return buildAnalysisV3Fixture({
    requested_strategy_family: "NEWS",
    selected_strategy_family: "NEWS",
    strategy_analysis: {
      status: "AVAILABLE",
      decision: {
        ...TREND_DECISION,
        strategy_family: "NEWS",
        strategy_version: "news-event-response-v0.1",
        direction: "NO_TRADE",
        strategy_score: null,
        max_abs_strategy_score: null,
        signal_strength: null,
        contributions: [],
        quality_reasons: ["NO_FRESH_RELEVANT_NEWS"],
      },
      unavailable_reason: null,
      routing_audit: null,
      news_evidence: null,
    },
    versions: {
      contract_version: "decision-support-analysis-v0.3",
      feature_version: "features-v0.2",
      strategy_version: "news-event-response-v0.1",
      risk_version: "risk-v0.3",
      router_version: null,
    },
  });
}
