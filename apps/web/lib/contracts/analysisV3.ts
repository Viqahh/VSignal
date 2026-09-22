import { z } from "zod";
import { decimalString, isoDatetimeString } from "./common";
import {
  candleSchema,
  contributionSchema,
  directionSchema,
  featureRowSchema,
  targetSchema,
} from "./analysis";

/**
 * Mirrors the accepted engine `app.multi_strategy.analysis
 * .DecisionSupportAnalysisV3` (`decision-support-analysis-v0.3`) exactly.
 *
 * Every object is `.strict()`: an unexpected field is a validation
 * failure, never silently dropped, and nothing is ever cast from unknown
 * JSON. The v3 artifact is deliberately kept separate from the accepted
 * v1 `decisionSupportAnalysisSchema` -- v3 has no `technical_analysis`
 * field (its product surface is `strategy_analysis`) and carries
 * strategy-family identity/routing that the v1 schema cannot express.
 * A v3 artifact must never be forced through the v1 schema.
 */

export const strategyFamilySchema = z.enum([
  "AUTO",
  "TREND_FOLLOWING",
  "MEAN_REVERSION",
  "BREAKOUT",
  "NEWS",
  "SYSTEMATIC_QUANT",
]);
export type StrategyFamilyValue = z.infer<typeof strategyFamilySchema>;

/** `selected_strategy_family` is never `AUTO` (accepted A9A/A9B invariant). */
export const selectedStrategyFamilySchema = z.enum([
  "TREND_FOLLOWING",
  "MEAN_REVERSION",
  "BREAKOUT",
  "NEWS",
  "SYSTEMATIC_QUANT",
]);

export const tradingStyleSchema = z.enum(["SCALPING", "DAY_TRADE", "SWING", "POSITION"]);
export type TradingStyleValue = z.infer<typeof tradingStyleSchema>;

/**
 * Mirrors `app.multi_strategy.models.StrategyDecision`.
 *
 * `strategy_score`/`max_abs_strategy_score`/`signal_strength` are
 * genuinely nullable: `NEWS` is scoreless by accepted contract, and a
 * technical family can legitimately report a null score. A null must
 * never be rendered (or defaulted) as `0`.
 */
export const strategyDecisionSchema = z
  .object({
    strategy_family: selectedStrategyFamilySchema,
    strategy_version: z.string(),
    feature_version: z.string(),
    symbol: z.string(),
    timeframe: z.string(),
    analysis_open_time: isoDatetimeString,
    direction: directionSchema,
    strategy_score: z.number().int().nullable(),
    max_abs_strategy_score: z.number().int().nullable(),
    signal_strength: z.number().int().nullable(),
    confidence: z.null(),
    contributions: z.array(contributionSchema),
    quality_reasons: z.array(z.string()),
  })
  .strict();
export type StrategyDecision = z.infer<typeof strategyDecisionSchema>;

export const newsRoutingStatusSchema = z.enum(["AVAILABLE", "UNAVAILABLE"]);

export const autoSelectionReasonSchema = z.enum([
  "NEWS_ELIGIBLE",
  "BREAKOUT_REGIME",
  "TREND_FOLLOWING_REGIME",
  "MEAN_REVERSION_REGIME",
  "SYSTEMATIC_QUANT_FALLBACK",
]);
export type AutoSelectionReason = z.infer<typeof autoSelectionReasonSchema>;

/** Mirrors `app.multi_strategy.models.RoutingAudit`. */
export const routingAuditSchema = z
  .object({
    router_version: z.string(),
    selection_reason: autoSelectionReasonSchema,
    news_status: newsRoutingStatusSchema,
    news_degradation_reason: z.string().nullable(),
  })
  .strict();
export type RoutingAudit = z.infer<typeof routingAuditSchema>;

/**
 * Mirrors `app.multi_strategy.news.NewsEvent`. Carries no article body,
 * no summary, and deliberately no provider sentiment -- provider
 * sentiment is never the trade direction.
 */
export const newsEventSchema = z
  .object({
    event_id: z.string(),
    symbol: z.string(),
    provider: z.string(),
    source: z.string(),
    title: z.string(),
    url: z.string(),
    published_at: isoDatetimeString,
    fetched_at: isoDatetimeString,
  })
  .strict();
export type NewsEvent = z.infer<typeof newsEventSchema>;

/** Mirrors `app.multi_strategy.news.NewsEvidence`. */
export const newsEvidenceSchema = z
  .object({
    event: newsEventSchema,
    reaction_anchor_close_time: isoDatetimeString.nullable(),
    reaction_anchor_close: decimalString.nullable(),
    news_reaction_return: decimalString.nullable(),
  })
  .strict();
export type NewsEvidence = z.infer<typeof newsEvidenceSchema>;

export const strategyAnalysisStatusSchema = z.enum(["AVAILABLE", "UNAVAILABLE"]);

/** Mirrors `app.multi_strategy.analysis.StrategyAnalysisV3`. */
export const strategyAnalysisV3Schema = z
  .object({
    status: strategyAnalysisStatusSchema,
    decision: strategyDecisionSchema.nullable(),
    unavailable_reason: z.string().nullable(),
    routing_audit: routingAuditSchema.nullable(),
    news_evidence: newsEvidenceSchema.nullable(),
  })
  .strict();
export type StrategyAnalysisV3 = z.infer<typeof strategyAnalysisV3Schema>;

/** Mirrors `app.multi_strategy.risk.RiskDecisionV3`. */
export const riskDecisionV3Schema = z
  .object({
    risk_version: z.string(),
    strategy_family: selectedStrategyFamilySchema,
    strategy_version: z.string(),
    feature_version: z.string(),
    symbol: z.string(),
    timeframe: z.string(),
    analysis_open_time: isoDatetimeString,
    trading_style: tradingStyleSchema,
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
    holding_horizon_seconds: z.number().int().nullable(),
    expires_at: isoDatetimeString.nullable(),
    signal_strength: z.number().int().nullable(),
    confidence: z.null(),
    risk_reasons: z.array(z.string()),
  })
  .strict();
export type RiskDecisionV3 = z.infer<typeof riskDecisionV3Schema>;

export const riskScenarioStatusV3Schema = z.enum([
  "AVAILABLE",
  "UNAVAILABLE_NO_REFERENCE_ENTRY",
  "UNAVAILABLE_STRATEGY",
]);
export type RiskScenarioStatusV3 = z.infer<typeof riskScenarioStatusV3Schema>;

/** Mirrors `app.multi_strategy.analysis.RiskScenarioV3`. */
export const riskScenarioV3Schema = z
  .object({
    status: riskScenarioStatusV3Schema,
    analysis_price: decimalString,
    reference_entry: decimalString.nullable(),
    entry_source: z.string().nullable(),
    entry_as_of: isoDatetimeString.nullable(),
    decision: riskDecisionV3Schema.nullable(),
  })
  .strict();
export type RiskScenarioV3 = z.infer<typeof riskScenarioV3Schema>;

/** Mirrors `app.multi_strategy.analysis.AnalysisVersionsV3`. */
export const analysisVersionsV3Schema = z
  .object({
    contract_version: z.string(),
    feature_version: z.string(),
    strategy_version: z.string(),
    risk_version: z.string(),
    router_version: z.string().nullable(),
  })
  .strict();
export type AnalysisVersionsV3 = z.infer<typeof analysisVersionsV3Schema>;

/**
 * Mirrors `app.analysis.models.MarketOverview`, reused unmodified by v3.
 * Re-derived here (rather than imported from the v1 module) only so the
 * v3 contract reads as one self-contained mirror; the field set is
 * identical by construction and guarded by `tests/unit/contracts-v3.test.ts`.
 */
export const marketOverviewV3Schema = z
  .object({
    symbol: z.string(),
    timeframe: z.string(),
    latest_closed_candle: candleSchema,
    features: featureRowSchema,
    market_data_as_of: isoDatetimeString,
    market_data_provider: z.string(),
  })
  .strict();

/** Mirrors `app.multi_strategy.analysis.DecisionSupportAnalysisV3`. */
export const decisionSupportAnalysisV3Schema = z
  .object({
    contract_version: z.string(),
    trading_style: tradingStyleSchema,
    requested_strategy_family: strategyFamilySchema,
    selected_strategy_family: selectedStrategyFamilySchema,
    market_overview: marketOverviewV3Schema,
    strategy_analysis: strategyAnalysisV3Schema,
    risk_scenario: riskScenarioV3Schema,
    versions: analysisVersionsV3Schema,
  })
  .strict();
export type DecisionSupportAnalysisV3 = z.infer<typeof decisionSupportAnalysisV3Schema>;
