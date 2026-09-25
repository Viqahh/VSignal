import { z } from "zod";
import { isoDatetimeString } from "./common";
import { decisionSupportAnalysisSchema } from "./analysis";
import { decisionSupportAnalysisV3Schema } from "./analysisV3";

export const explanationStatusSchema = z.enum([
  "AVAILABLE",
  "UNAVAILABLE",
  "TIMEOUT",
  "INVALID_RESPONSE",
  "GROUNDING_FAILURE",
  "PROVIDER_ERROR",
]);
export type ExplanationStatus = z.infer<typeof explanationStatusSchema>;

export const explanationReasonCodeSchema = z.enum([
  "PROVIDER_UNAVAILABLE",
  "CONTEXT_UNAVAILABLE",
  "TIMEOUT",
  "INVALID_RESPONSE",
  "GROUNDING_FAILURE",
  "PROVIDER_ERROR",
  "RATE_LIMITED",
  "TRANSIENT",
  "AUTH_CONFIG",
]);
export type ExplanationReasonCode = z.infer<typeof explanationReasonCodeSchema>;

const riskContextStatusSchema = z.enum([
  "AVAILABLE",
  "UNAVAILABLE_NO_REFERENCE_ENTRY",
  "NOT_APPLICABLE",
  "UNAVAILABLE_STRATEGY",
]);

/** Mirrors `services/engine/app/explanations/models.py::ExplanationProvenance`. */
export const explanationProvenanceSchema = z
  .object({
    context_version: z.string(),
    contract_version: z.string(),
    prompt_version: z.string(),
    schema_version: z.string(),
    symbol: z.string(),
    timeframe: z.string(),
    analysis_open_time: isoDatetimeString,
    market_data_as_of: isoDatetimeString,
    market_data_provider: z.string(),
    technical_bias: z.string(),
    strategy_version: z.string(),
    feature_version: z.string(),
    risk_version: z.string().nullable(),
    risk_status: riskContextStatusSchema,
  })
  .strict();
export type ExplanationProvenance = z.infer<typeof explanationProvenanceSchema>;

const evidenceItemSchema = z
  .object({
    statement: z.string(),
    fact_refs: z.array(z.string()).min(1),
  })
  .strict();

/**
 * Mirrors `services/engine/app/explanations/models.py::ProviderExplanationOutput`.
 * `limitations` defaults to `()` engine-side, so it always serializes as an
 * array (possibly empty), never omitted.
 */
export const providerExplanationOutputSchema = z
  .object({
    market_context: z.string(),
    why_technical_bias_exists: z.string(),
    supporting_evidence: z.array(evidenceItemSchema),
    contradicting_evidence: z.array(evidenceItemSchema).min(1),
    risk_invalidation: z.string(),
    what_would_change_interpretation: z.string(),
    limitations: z.array(z.string()),
  })
  .strict();
export type ProviderExplanationOutput = z.infer<typeof providerExplanationOutputSchema>;

/**
 * Mirrors `services/engine/app/api/ai_models.py::PublicExplanationResult`
 * exactly -- there is deliberately NO `failure_detail` field on this
 * schema, mirroring the accepted public model's own allowlist (not the
 * internal `ExplanationResult`, which the frontend never receives).
 */
export const publicExplanationResultSchema = z
  .object({
    status: explanationStatusSchema,
    reason_code: explanationReasonCodeSchema.nullable(),
    provenance: explanationProvenanceSchema.nullable(),
    sections: providerExplanationOutputSchema.nullable(),
    provider: z.string().nullable(),
    model: z.string().nullable(),
    latency_ms: z.number().nullable(),
    token_usage: z.number().int().nullable(),
  })
  .strict();
export type PublicExplanationResult = z.infer<typeof publicExplanationResultSchema>;

/** Mirrors `services/engine/app/api/ai_models.py::ExplanationHttpResponse`. */
export const explanationHttpResponseSchema = z
  .object({
    analysis: decisionSupportAnalysisSchema,
    ai_explanation: publicExplanationResultSchema,
  })
  .strict();
export type ExplanationHttpResponse = z.infer<typeof explanationHttpResponseSchema>;

export const explanationV3HttpResponseSchema = z
  .object({
    analysis: decisionSupportAnalysisV3Schema,
    ai_explanation: publicExplanationResultSchema,
  })
  .strict();
export type ExplanationV3HttpResponse = z.infer<typeof explanationV3HttpResponseSchema>;
