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
  /*
    The exact rule ids and per-rule scores `trend-baseline-v0.2`
    (`app/trading_modes/signal.py`) emits, summing to the
    `strategy_score: 6` above. Two earlier shapes were wrong here: a lone
    `EMA_STACK_BULL`, which is not a rule the engine emits at all, and
    then a mix of rules belonging to other strategy families at scores
    that family never assigns. Both made the evidence card reviewable
    only against an artifact the engine cannot build.
  */
  contributions: [
    { rule_id: "TREND_FULL_BULL", score: 3 },
    { rule_id: "EMA_SLOPE_BULL", score: 1 },
    { rule_id: "RSI_BULL_ZONE", score: 1 },
    { rule_id: "ADX_BULL_CONFIRM", score: 1 },
    { rule_id: "BREAKOUT_HIGH20", score: 1 },
    { rule_id: "RSI_LONG_EXTREME_PENALTY", score: -1 },
  ],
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
        // BREAKOUT's own rule scores, summing to the `strategy_score: 4`
        // above -- a single +2 rule cannot produce a total of 4.
        contributions: [
          { rule_id: "BREAKOUT_HIGH20", score: 3 },
          { rule_id: "VOLUME_BREAKOUT_CONFIRM", score: 1 },
        ],
      },
      unavailable_reason: null,
      /*
        A successful news check that found nothing is routing-AVAILABLE
        with NO degradation reason: `_available_evaluation` in
        `app/multi_strategy/news.py` always reports
        `status=AVAILABLE, degradation_reason=None`, and
        `NO_FRESH_RELEVANT_NEWS` is a quality reason on the NEWS
        *decision*, never a routing degradation. The old
        `UNAVAILABLE` + `NO_FRESH_RELEVANT_NEWS` pair conflated a healthy
        provider with a broken one, and the UI copy was then written
        around that impossible pair. NEWS simply was not eligible for AUTO
        (`eligible_for_auto` is false on a NO_TRADE news decision), which
        the selection reason already records.
      */
      routing_audit: {
        router_version: "auto-router-v0.1",
        selection_reason: "BREAKOUT_REGIME",
        news_status: "AVAILABLE",
        news_degradation_reason: null,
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
/**
 * AUTO routed to a TECHNICAL family while the NEWS evaluation had found
 * an event it could not confirm.
 *
 * `evaluate_news` ran, measured a reaction, and returned NO_TRADE with
 * `NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION`; NEWS was therefore not
 * eligible for AUTO and the router picked BREAKOUT, whose own decision is
 * BUY. The artifact carries the BREAKOUT decision and the NEWS evidence
 * side by side -- and the BREAKOUT direction says nothing whatever about
 * the news event. Reading it as one produced "Event confirmed" for an
 * event the news engine had explicitly left unconfirmed.
 */
export function buildAutoTechnicalWithUnconfirmedNewsV3Fixture(): DecisionSupportAnalysisV3 {
  const auto = buildAutoRoutedV3Fixture();
  const news = buildNewsV3Fixture();
  return {
    ...auto,
    strategy_analysis: {
      ...auto.strategy_analysis,
      // The selected decision is BREAKOUT's, and it is directional.
      news_evidence: news.strategy_analysis.news_evidence,
    },
  };
}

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
      /*
        Derived by running the real `evaluate_news()`
        (`app/multi_strategy/news.py`) over this fixture's own market
        data, not written by hand. The previous values were two
        chronological impossibilities at once:

        - `published_at` 15:08 was AFTER the analysis candle's close
          (14:59:59.999), which takes the `published_at >=
          analysis_candle.close_time` branch -- NO_TRADE with
          `NEWS_AWAITING_POST_PUBLICATION_CANDLE` and a null anchor, never
          an actionable SELL.
        - the anchor close_time equalled the analysis candle's own close.
          `_find_reaction_anchor` takes the latest closed candle with
          `close_time <= published_at`, so the anchor is always a candle
          that closed BEFORE the event, never the candle being analysed.

        The chronology now runs: anchor closes 13:59:59.999 at 80700 ->
        event publishes 14:12 -> the analysis candle closes 14:59:59.999
        at 80380.01. `news_reaction_return` is the engine's own
        `analysis_candle.close / anchor.close - 1`, and it clears the
        `0.5 * atr14_pct` reaction threshold on the short side, which is
        what makes SELL a direction the engine can actually return.
      */
      news_evidence: {
        event: {
          /*
            Deliberately self-evidently synthetic. An invented headline
            attributed to a real outlet at a real-looking URL turns every
            review screenshot into something that can be mistaken for
            reporting -- the same failure the product's own rule against
            inventing headlines exists to prevent. `event_id` is the
            engine's `compute_event_id(symbol, url, published_at)` for
            exactly these values.
          */
          event_id: "8fa12377c6c81d18203d9845b167f65a36d2cb7f6b019c97b5d3a3a589168278",
          symbol: "BTCUSDT",
          provider: "ALPHA_VANTAGE_NEWS_SENTIMENT",
          source: "Example Newswire (fixture)",
          title: "FIXTURE: sample market-moving headline (not a real article)",
          url: "https://example.test/fixture/news/btc-sample-event",
          published_at: "2026-09-21T14:12:00Z",
          fetched_at: "2026-09-21T15:00:05Z",
        },
        reaction_anchor_close_time: "2026-09-21T13:59:59.999Z",
        reaction_anchor_close: "80700.00000000",
        news_reaction_return: "-0.00396518",
      },
    },
    /*
      The risk scenario MUST agree with the strategy direction.
      `app/multi_strategy/risk.py` sets `RiskDecisionV3.direction` to
      either `strategy_decision.direction` or `NO_TRADE` -- a BUY risk
      plan under a SELL strategy decision is unreachable in production.
      Overriding `strategy_analysis` alone used to leave this fixture
      inheriting the base BUY plan, producing an artifact the engine
      cannot emit. The geometry below mirrors the base BUY plan around
      the entry: stop ABOVE entry, targets BELOW it, same 1250 R.
    */
    risk_scenario: {
      status: "AVAILABLE",
      analysis_price: "80380.01000000",
      reference_entry: "80400.00000000",
      entry_source: "BINANCE_SPOT_LAST_TRADE",
      entry_as_of: "2026-09-21T15:00:00Z",
      decision: {
        ...RISK_DECISION,
        strategy_family: "NEWS",
        strategy_version: "news-event-response-v0.1",
        candidate_direction: "SELL",
        direction: "SELL",
        structure_reference: "81600.00000000",
        structure_stop: "81650.00000000",
        minimum_stop: "80880.00000000",
        stop: "81650.00000000",
        targets: [
          { level: 1, price: "77900.00000000", rr: 2 },
          { level: 2, price: "76650.00000000", rr: 3 },
          { level: 3, price: "75400.00000000", rr: 4 },
        ],
        signal_strength: null,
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
        /*
          A sub-threshold trend set that really sums to 1. Inheriting the
          base contributions left a breakdown totalling 6 beside a
          declared score of 1, so the card explained a signal the
          decision never had.
        */
        contributions: [
          { rule_id: "TREND_EMA20_ABOVE_EMA50", score: 1 },
          { rule_id: "PRICE_ABOVE_EMA100", score: 1 },
          { rule_id: "RSI_LONG_EXTREME_PENALTY", score: -1 },
        ],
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
    /*
      A NO_TRADE strategy direction takes `risk.py`'s
      `_no_trade(reason=SIGNAL_NOT_DIRECTIONAL)` path, which nulls every
      level and empties `targets`. Inheriting the base BUY plan here
      produced an artifact with a NO_TRADE decision and a full set of
      BUY levels -- another shape the engine cannot emit.
    */
    risk_scenario: {
      status: "AVAILABLE",
      analysis_price: "80380.01000000",
      reference_entry: "80400.00000000",
      entry_source: "BINANCE_SPOT_LAST_TRADE",
      entry_as_of: "2026-09-21T15:00:00Z",
      decision: {
        ...RISK_DECISION,
        strategy_family: "NEWS",
        strategy_version: "news-event-response-v0.1",
        candidate_direction: "NO_TRADE",
        direction: "NO_TRADE",
        entry: null,
        atr14: null,
        structure_reference: null,
        structure_stop: null,
        minimum_stop: null,
        risk_distance: null,
        max_allowed_risk_distance: null,
        stop: null,
        targets: [],
        holding_horizon_seconds: null,
        expires_at: null,
        signal_strength: null,
        risk_reasons: ["SIGNAL_NOT_DIRECTIONAL"],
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
