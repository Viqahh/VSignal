import { z } from "zod";
import { decimalString, isoDatetimeString } from "./common";

/**
 * Mirrors `services/engine/app/market_data/models.py::Candle` exactly.
 * Every price/volume field is `decimalString` -- never parsed to number
 * as the canonical value.
 */
export const candleSchema = z
  .object({
    provider: z.literal("BINANCE"),
    market: z.literal("CRYPTO"),
    symbol: z.string(),
    timeframe: z.string(),
    open_time: isoDatetimeString,
    close_time: isoDatetimeString,
    open: decimalString,
    high: decimalString,
    low: decimalString,
    close: decimalString,
    volume: decimalString,
    quote_volume: decimalString,
    trade_count: z.number().int(),
    is_closed: z.boolean(),
    fetched_at: isoDatetimeString,
  })
  .strict();
export type Candle = z.infer<typeof candleSchema>;

/** Mirrors `services/engine/app/features/models.py::FeatureRow` exactly. */
export const featureRowSchema = z
  .object({
    feature_version: z.string(),
    symbol: z.string(),
    timeframe: z.string(),
    open_time: isoDatetimeString,
    ema20: z.number().nullable(),
    ema50: z.number().nullable(),
    ema100: z.number().nullable(),
    ema20_slope: z.number().nullable(),
    ema50_slope: z.number().nullable(),
    close_vs_ema20: z.number().nullable(),
    close_vs_ema50: z.number().nullable(),
    close_vs_ema100: z.number().nullable(),
    rsi14: z.number().nullable(),
    atr14: z.number().nullable(),
    atr14_pct: z.number().nullable(),
    bb_middle20: z.number().nullable(),
    bb_upper20_2: z.number().nullable(),
    bb_lower20_2: z.number().nullable(),
    bb_position20: z.number().nullable(),
    bb_width20: z.number().nullable(),
    return_volatility20: z.number().nullable(),
    adx14: z.number().nullable(),
    plus_di14: z.number().nullable(),
    minus_di14: z.number().nullable(),
    structure_high20: z.number().nullable(),
    structure_low20: z.number().nullable(),
    distance_to_structure_high20: z.number().nullable(),
    distance_to_structure_low20: z.number().nullable(),
    breakout_high20: z.boolean(),
    breakdown_low20: z.boolean(),
    volume_change_1: z.number().nullable(),
    volume_zscore20: z.number().nullable(),
    return_1: z.number().nullable(),
    return_3: z.number().nullable(),
    return_12: z.number().nullable(),
    return_24h_equivalent: z.number().nullable(),
    is_ready: z.boolean(),
  })
  .strict();
export type FeatureRow = z.infer<typeof featureRowSchema>;

export const directionSchema = z.enum(["BUY", "SELL", "NO_TRADE"]);
export type DirectionValue = z.infer<typeof directionSchema>;

/** Mirrors `services/engine/app/signals/models.py::Contribution`. */
export const contributionSchema = z
  .object({
    rule_id: z.string(),
    score: z.number().int(),
  })
  .strict();
export type Contribution = z.infer<typeof contributionSchema>;

/** Mirrors `services/engine/app/risk/models.py::Target`. */
export const targetSchema = z
  .object({
    level: z.number().int(),
    price: decimalString,
    rr: z.number().int(),
  })
  .strict();
export type Target = z.infer<typeof targetSchema>;

/** Mirrors `services/engine/app/risk/models.py::RiskDecision` exactly. */
export const riskDecisionSchema = z
  .object({
    risk_version: z.string(),
    strategy_version: z.string(),
    feature_version: z.string(),
    symbol: z.string(),
    timeframe: z.string(),
    analysis_open_time: isoDatetimeString,
    style: z.string(),
    candidate_direction: directionSchema,
    direction: directionSchema,
    analysis_price: decimalString,
    entry: decimalString.nullable(),
    atr14: decimalString.nullable(),
    structure_reference: decimalString.nullable(),
    structure_stop: decimalString.nullable(),
    minimum_stop: decimalString.nullable(),
    risk_distance: decimalString.nullable(),
    max_allowed_risk_distance: decimalString.nullable(),
    stop: decimalString.nullable(),
    targets: z.array(targetSchema),
    horizon_bars: z.number().int().nullable(),
    expires_at: isoDatetimeString.nullable(),
    signal_strength: z.number().int().nullable(),
    confidence: z.null(),
    risk_reasons: z.array(z.string()),
  })
  .strict();
export type RiskDecision = z.infer<typeof riskDecisionSchema>;

/** Mirrors `services/engine/app/analysis/models.py::RiskScenario`. */
export const riskScenarioSchema = z
  .object({
    status: z.enum(["AVAILABLE", "UNAVAILABLE_NO_REFERENCE_ENTRY"]),
    analysis_price: decimalString,
    reference_entry: decimalString.nullable(),
    entry_source: z.string().nullable(),
    entry_as_of: isoDatetimeString.nullable(),
    decision: riskDecisionSchema.nullable(),
  })
  .strict();
export type RiskScenario = z.infer<typeof riskScenarioSchema>;

/** Mirrors `services/engine/app/analysis/models.py::MarketOverview`. */
export const marketOverviewSchema = z
  .object({
    symbol: z.string(),
    timeframe: z.string(),
    latest_closed_candle: candleSchema,
    features: featureRowSchema,
    market_data_as_of: isoDatetimeString,
    market_data_provider: z.string(),
  })
  .strict();
export type MarketOverview = z.infer<typeof marketOverviewSchema>;

/** Mirrors `services/engine/app/analysis/models.py::TechnicalAnalysis`. */
export const technicalAnalysisSchema = z
  .object({
    technical_bias: directionSchema,
    technical_score: z.number().int().nullable(),
    signal_strength: z.number().int().nullable(),
    contributions: z.array(contributionSchema),
    quality_notes: z.array(z.string()),
  })
  .strict();
export type TechnicalAnalysis = z.infer<typeof technicalAnalysisSchema>;

/** Mirrors `services/engine/app/analysis/models.py::AnalysisVersions`. */
export const analysisVersionsSchema = z
  .object({
    contract_version: z.string(),
    feature_version: z.string(),
    strategy_version: z.string(),
    risk_version: z.string(),
  })
  .strict();

/** Mirrors `services/engine/app/analysis/models.py::DecisionSupportAnalysis`. */
export const decisionSupportAnalysisSchema = z
  .object({
    contract_version: z.string(),
    market_overview: marketOverviewSchema,
    technical_analysis: technicalAnalysisSchema,
    risk_scenario: riskScenarioSchema,
    versions: analysisVersionsSchema,
  })
  .strict();
export type DecisionSupportAnalysis = z.infer<typeof decisionSupportAnalysisSchema>;
