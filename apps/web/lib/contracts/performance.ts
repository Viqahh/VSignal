/**
 * A12C: the browser-side mirror of the A12B performance response
 * contracts (`services/engine/app/performance/contracts.py`).
 *
 * Validated on the server before anything is rendered, for the same
 * reason every other engine contract is: a payload that does not match
 * the accepted shape is treated as unavailable evidence, never rendered
 * partially and never patched up with a default. Nothing here computes a
 * metric -- a rate the engine suppressed has no value to compute from,
 * and inventing one in the browser is exactly what §A.6 forbids.
 */

import { z } from "zod";

/** Mirrors `rates.SuppressionReason`. */
export const suppressionReasonSchema = z.enum([
  "ZERO_DENOMINATOR",
  "BELOW_MIN_RESOLVED",
  "BELOW_MIN_SETTLED",
  "BELOW_MIN_CANDIDATES",
]);

/**
 * One published rate.
 *
 * `value` is the engine's own decimal string, never a number: it is
 * displayed, never recomputed. The refinement restates the engine's
 * `validate_rate` invariant -- a payload carrying a numeric `value`
 * alongside `suppressed: true` is rejected here as well as there, so a
 * suppressed metric can never reach a card with a renderable number.
 */
export const ratePayloadSchema = z
  .object({
    value: z.string().nullable(),
    numerator: z.number().int().nonnegative(),
    denominator: z.number().int().nonnegative(),
    sample_size: z.number().int().nonnegative(),
    suppressed: z.boolean(),
    suppression_reason: suppressionReasonSchema.nullable(),
    min_required: z.number().int().nonnegative().nullable(),
  })
  .refine(
    (rate) =>
      rate.suppressed === (rate.value === null) &&
      rate.suppressed === (rate.suppression_reason !== null) &&
      rate.sample_size === rate.denominator &&
      rate.numerator <= rate.denominator,
    { message: "inconsistent rate payload" },
  );

export type RatePayload = z.infer<typeof ratePayloadSchema>;

const countsSchema = z.record(z.string(), z.number().int());

export const historicalWarningSchema = z.enum([
  "LOW_SAMPLE",
  "INSUFFICIENT_RESOLUTION",
  "COVERAGE_FUNNEL_NOTE",
  "BY_DESIGN_ZERO_ELIGIBLE",
]);

export type HistoricalWarning = z.infer<typeof historicalWarningSchema>;

/**
 * Historical metric groups are partially published by design: a dimension
 * whose candidate denominator mixes asset families carries no Signal
 * Coverage at all, and an accepted NEWS cell carries coverage without
 * target metrics. Absent is therefore a real state, not a missing field
 * to be filled with a zero.
 */
export const historicalMetricsSchema = z.object({
  signal_coverage: ratePayloadSchema.optional(),
  tp_vs_sl: ratePayloadSchema.optional(),
  resolution_rate: ratePayloadSchema.optional(),
  expired_rate: ratePayloadSchema.optional(),
  ambiguous_rate: ratePayloadSchema.optional(),
});

export type HistoricalMetrics = z.infer<typeof historicalMetricsSchema>;

export const historicalAnalyticsResponseSchema = z.object({
  evidence_class: z.literal("HISTORICAL_SIMULATED"),
  population: z.string(),
  dimension: z.string(),
  asset_class: z.string().nullable(),
  window: z.object({ start: z.string(), end: z.string() }),
  provenance: z.object({
    report_hash: z.string(),
    report_file_sha256: z.string(),
    dataset_version: z.string(),
    aggregation_contract_version: z.string(),
    outcome_policy_version: z.string(),
  }),
  metrics: historicalMetricsSchema.nullable(),
  context_counts: countsSchema.nullable(),
  candidate_counts: countsSchema.nullable(),
  target_counts: countsSchema.nullable(),
  breakdowns: z.array(
    z.object({
      key: z.string(),
      metrics: historicalMetricsSchema,
      candidate_counts: countsSchema.nullable().optional(),
      target_counts: countsSchema.nullable(),
      warnings: z.array(historicalWarningSchema),
    }),
  ),
  warnings: z.array(historicalWarningSchema),
});

export type HistoricalAnalyticsResponse = z.infer<
  typeof historicalAnalyticsResponseSchema
>;

export const forwardMetricsSchema = z.object({
  signal_coverage: ratePayloadSchema.nullable().optional(),
  trackable_surface_coverage: ratePayloadSchema.nullable().optional(),
  tp_vs_sl: ratePayloadSchema,
  resolution_rate: ratePayloadSchema,
  expired_rate: ratePayloadSchema,
  ambiguous_rate: ratePayloadSchema,
});

export type ForwardMetrics = z.infer<typeof forwardMetricsSchema>;

export const forwardCountsSchema = z.object({
  open: z.number().int(),
  tp_hit: z.number().int(),
  sl_hit: z.number().int(),
  expired: z.number().int(),
  ambiguous: z.number().int(),
  insufficient_data: z.number().int(),
  resolved: z.number().int(),
  settled: z.number().int(),
  signals_with_no_terminal_target: z.number().int(),
});

export type ForwardCounts = z.infer<typeof forwardCountsSchema>;

export const forwardAnalyticsResponseSchema = z.object({
  evidence_class: z.literal("FORWARD_OBSERVED"),
  population: z.object({
    family: z.enum(["CRYPTO", "CROSS_ASSET"]),
    target_level: z.enum(["1", "2", "3", "PRIMARY"]),
    target_label: z.enum(["TP1", "TP2", "TP3", "PRIMARY"]),
  }),
  window: z.object({
    start: z.string(),
    end: z.string(),
    reference_time: z.string(),
  }),
  provenance: z.object({
    forward_outcome_policy_version: z.string(),
    forward_opportunity_identity_version: z.string(),
    providers: z.array(z.string()),
  }),
  metrics: forwardMetricsSchema,
  context_counts: forwardCountsSchema,
  disposition_counts: z.record(z.string(), z.number().int()),
  warnings: z.array(z.literal("FORWARD_RATE_SUPPRESSED")),
  breakdown_by: z.string().nullable(),
  breakdowns: z.array(
    z.object({
      key: z.string(),
      candidate_count: z.number().int(),
      tracked_count: z.number().int(),
      metrics: forwardMetricsSchema,
      context_counts: forwardCountsSchema,
    }),
  ),
  omitted_breakdown_rows: z.number().int(),
});

export type ForwardAnalyticsResponse = z.infer<
  typeof forwardAnalyticsResponseSchema
>;

/** The two evidence populations. There is deliberately no combined option. */
export const EVIDENCE_CLASSES = ["historical", "forward"] as const;
export type EvidenceClassId = (typeof EVIDENCE_CLASSES)[number];

export function isEvidenceClassId(value: unknown): value is EvidenceClassId {
  return EVIDENCE_CLASSES.includes(value as EvidenceClassId);
}

/**
 * The four target populations, each addressing both evidence classes.
 *
 * The stored crypto target levels stay `"1"`/`"2"`/`"3"` exactly as A11
 * sealed them -- `TP1`/`TP2`/`TP3` is a display label applied here, never
 * a renamed stored value. Cross-asset carries one target and keeps the
 * name `PRIMARY` in both places.
 */
export const PERFORMANCE_TARGETS = [
  {
    id: "CRYPTO_TP1",
    label: "Crypto TP1",
    family: "CRYPTO",
    level: "1",
    historicalPopulation: "risk-v0.3/TP1",
  },
  {
    id: "CRYPTO_TP2",
    label: "Crypto TP2",
    family: "CRYPTO",
    level: "2",
    historicalPopulation: "risk-v0.3/TP2",
  },
  {
    id: "CRYPTO_TP3",
    label: "Crypto TP3",
    family: "CRYPTO",
    level: "3",
    historicalPopulation: "risk-v0.3/TP3",
  },
  {
    id: "CROSS_ASSET_PRIMARY",
    label: "Cross-Asset PRIMARY",
    family: "CROSS_ASSET",
    level: "PRIMARY",
    historicalPopulation: "CROSS_ASSET_PRIMARY_TARGET/PRIMARY",
  },
] as const;

export type PerformanceTarget = (typeof PERFORMANCE_TARGETS)[number];
export type PerformanceTargetId = PerformanceTarget["id"];

export function resolveTarget(value: unknown): PerformanceTarget {
  return (
    PERFORMANCE_TARGETS.find((target) => target.id === value) ??
    PERFORMANCE_TARGETS[0]
  );
}

/**
 * The published A10 breakdown dimensions, in the order they are offered.
 *
 * These select which already-published slice of the sealed report is
 * displayed; they are not a filter intersection, and the engine refuses
 * anything outside its own allowlist.
 */
export const HISTORICAL_DIMENSIONS = [
  { id: "asset_class", label: "Asset class" },
  { id: "instrument", label: "Instrument" },
  { id: "timeframe", label: "Timeframe" },
  { id: "trading_style", label: "Trading style" },
  { id: "requested_strategy", label: "Requested strategy" },
  { id: "selected_strategy", label: "Selected strategy" },
  { id: "direction", label: "Direction" },
  { id: "year", label: "Year" },
] as const;

export type HistoricalDimensionId = (typeof HISTORICAL_DIMENSIONS)[number]["id"];

export function resolveHistoricalDimension(
  value: unknown,
): HistoricalDimensionId {
  const match = HISTORICAL_DIMENSIONS.find(
    (dimension) => dimension.id === value,
  );
  return match ? match.id : "asset_class";
}

/**
 * Signal Coverage is a property of a candidate population, and a
 * `direction` slice has no candidate denominator of its own -- the
 * engine therefore publishes none for it. Stated here as well so the
 * page can say *why* the card is absent instead of leaving a hole.
 */
export function coverageIsDefinedFor(dimension: string): boolean {
  return dimension !== "direction";
}
