import { z } from "zod";
import { decimalString, isoDateOrDatetimeString, isoDatetimeString } from "./common";

export const chartReviewStatusSchema = z.enum([
  "AVAILABLE",
  "UNAVAILABLE",
  "TIMEOUT",
  "INVALID_RESPONSE",
  "PROVIDER_ERROR",
]);
export type ChartReviewStatus = z.infer<typeof chartReviewStatusSchema>;

export const aiProviderFailureCodeSchema = z.enum([
  "RATE_LIMITED",
  "TIMEOUT",
  "AUTH_CONFIG",
  "TRANSIENT",
  "PROVIDER_ERROR",
]);

export const reconciliationClassificationSchema = z.enum([
  "MATCH",
  "SYMBOL_MISMATCH",
  "TIMEFRAME_MISMATCH",
  "STALE_CHART",
  "UNREADABLE_CHART",
  "MISSING_CONTEXT",
  "DATA_CONFLICT",
]);
export type ReconciliationClassification = z.infer<typeof reconciliationClassificationSchema>;

/** The accepted A2A fixed, sanitized `failure_detail` literal set. */
export const chartFailureDetailSchema = z.enum([
  "provider produced no response",
  "chart vision provider error",
  "invalid chart vision response",
  "chart vision response violates content policy",
]);

function imageObservation<T extends z.ZodTypeAny>(value: T) {
  return z
    .object({
      value,
      source: z.literal("IMAGE_EXTRACTION"),
      authoritative: z.literal(false),
    })
    .strict();
}

/* --- chart-reading-schema-v0.2 (A2C) structured interpretation ---------
 *
 * Mirrors the engine's additive v0.2 blocks. Every block is
 * `.optional()`: a Chart Review artifact stored before A2C simply has no
 * such key, and it must stay readable and replayable -- the same reason
 * `failure_code` below is optional. The engine is the validator of
 * provider output; these schemas only decide what this app will render,
 * and a shape that does not match is rejected rather than coerced
 * (`.strict()` throughout, as in v0.1).
 *
 * No likelihood field is modelled here, because none exists in the
 * contract: there is nothing to render a probability from.
 */

export const trendDirectionSchema = z.enum(["UPTREND", "DOWNTREND", "RANGE", "UNCLEAR"]);
export const swingLabelSchema = z.enum([
  "HIGHER_HIGH",
  "HIGHER_LOW",
  "LOWER_HIGH",
  "LOWER_LOW",
]);
export const structurePhaseSchema = z.enum([
  "BREAKOUT",
  "BREAKDOWN",
  "CONSOLIDATION",
  "NOT_VISIBLE",
]);
export const momentumStateSchema = z.enum([
  "EXPANDING",
  "CONTRACTING",
  "NEUTRAL",
  "NOT_VISIBLE",
]);
export const levelKindSchema = z.enum(["SUPPORT", "RESISTANCE"]);
export const levelInteractionSchema = z.enum(["RETEST", "REJECTION", "BREAK"]);
export const scenarioBiasSchema = z.enum(["BULLISH", "BEARISH"]);

export type TrendDirection = z.infer<typeof trendDirectionSchema>;
export type StructurePhase = z.infer<typeof structurePhaseSchema>;
export type MomentumState = z.infer<typeof momentumStateSchema>;
export type LevelKind = z.infer<typeof levelKindSchema>;
export type LevelInteraction = z.infer<typeof levelInteractionSchema>;
export type ScenarioBias = z.infer<typeof scenarioBiasSchema>;

/** Mirrors `MarketStructureReading`. */
export const marketStructureReadingSchema = z
  .object({
    trend_direction: trendDirectionSchema.nullable(),
    swing_sequence: z.array(swingLabelSchema),
    phase: structurePhaseSchema.nullable(),
    momentum: momentumStateSchema.nullable(),
    evidence: z.array(z.string()),
  })
  .strict();
export type MarketStructureReading = z.infer<typeof marketStructureReadingSchema>;

/** Mirrors `LevelZoneReading`. `upper` absent means a single drawn line. */
export const levelZoneReadingSchema = z
  .object({
    kind: levelKindSchema,
    lower: decimalString,
    upper: decimalString.nullable(),
    evidence: z.array(z.string()),
    interactions: z.array(levelInteractionSchema),
    invalidation: z.string().nullable(),
  })
  .strict();
export type LevelZoneReading = z.infer<typeof levelZoneReadingSchema>;

/** Mirrors `IndicatorReading`. */
export const indicatorReadingSchema = z
  .object({
    name: z.string(),
    reading: z.string().nullable(),
    interpretation: z.string().nullable(),
  })
  .strict();
export type IndicatorReading = z.infer<typeof indicatorReadingSchema>;

/** Mirrors `ConditionalScenarioReading` -- conditional, never a signal. */
export const conditionalScenarioReadingSchema = z
  .object({
    bias: scenarioBiasSchema,
    evidence: z.array(z.string()),
    trigger: z.string(),
    confirmation: z.string().nullable(),
    invalidation: z.string(),
  })
  .strict();
export type ConditionalScenarioReading = z.infer<typeof conditionalScenarioReadingSchema>;

/** Mirrors `services/engine/app/chart_review/models.py::ChartReading`. */
export const chartReadingSchema = z
  .object({
    readable: z.boolean(),
    visible_symbol: imageObservation(z.string()).nullable(),
    visible_timeframe: imageObservation(z.string()).nullable(),
    visible_timestamp: imageObservation(isoDatetimeString).nullable(),
    visible_current_price: imageObservation(decimalString).nullable(),
    visible_price_levels: z.array(imageObservation(decimalString)),
    trend_structure: imageObservation(z.string()).nullable(),
    support_candidates: z.array(imageObservation(decimalString)),
    resistance_candidates: z.array(imageObservation(decimalString)),
    visible_indicators: z.array(imageObservation(z.string())),
    annotations: z.array(imageObservation(z.string())),
    limitations: z.array(z.string()),
    // v0.2 interpretation. Optional so a pre-A2C stored artifact still
    // parses; defaulted so every consumer can read them unconditionally.
    market_structure: imageObservation(marketStructureReadingSchema).nullable().optional(),
    level_zones: z.array(imageObservation(levelZoneReadingSchema)).optional().default([]),
    indicator_readings: z.array(imageObservation(indicatorReadingSchema)).optional().default([]),
    conditional_scenarios: z
      .array(imageObservation(conditionalScenarioReadingSchema))
      .optional()
      .default([]),
  })
  .strict();
export type ChartReading = z.infer<typeof chartReadingSchema>;

/** Mirrors `services/engine/app/chart_review/models.py::AiChartReading`. */
export const aiChartReadingSchema = z
  .object({
    reading: chartReadingSchema,
    provider: z.string(),
    model: z.string(),
    image_digest: z.string(),
    schema_version: z.string(),
    prompt_version: z.string(),
  })
  .strict();

/** Mirrors `AuthoritativeMarketSnapshot` -- never contains an image-derived value. */
export const authoritativeMarketSnapshotSchema = z
  .object({
    symbol: z.string(),
    timeframe: z.string(),
    latest_closed_candle_open_time: isoDateOrDatetimeString,
    latest_close: decimalString,
    market_data_provider: z.string(),
    market_data_as_of: isoDatetimeString,
    feature_version: z.string(),
    strategy_version: z.string(),
    technical_bias: z.string(),
    atr14: z.number().nullable(),
  })
  .strict();
export type AuthoritativeMarketSnapshot = z.infer<typeof authoritativeMarketSnapshotSchema>;

/** Mirrors `ChartReviewProvenance`. */
export const chartReviewProvenanceSchema = z
  .object({
    context_version: z.string(),
    contract_version: z.string(),
    prompt_version: z.string(),
    schema_version: z.string(),
    reconciliation_version: z.string(),
    symbol: z.string(),
    timeframe: z.string(),
    analysis_open_time: isoDateOrDatetimeString,
    market_data_as_of: isoDatetimeString,
    image_digest: z.string(),
  })
  .strict();

/** Mirrors `services/engine/app/chart_review/models.py::ChartReviewResult`. */
export const chartReviewResultSchema = z
  .object({
    status: chartReviewStatusSchema,
    provenance: chartReviewProvenanceSchema,
    authoritative_market_snapshot: authoritativeMarketSnapshotSchema,
    classification: reconciliationClassificationSchema.nullable(),
    warnings: z.array(z.string()),
    ai_chart_reading: aiChartReadingSchema.nullable(),
    failure_detail: chartFailureDetailSchema.nullable(),
    // Optional keeps previously signed History artifacts readable.
    failure_code: aiProviderFailureCodeSchema.nullable().optional(),
  })
  .strict();
export type ChartReviewResult = z.infer<typeof chartReviewResultSchema>;
