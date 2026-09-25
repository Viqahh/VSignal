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
