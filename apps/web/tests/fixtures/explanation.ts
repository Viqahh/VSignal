import type { ExplanationHttpResponse } from "../../lib/contracts/explanation";
import { buildAnalysisFixture } from "./analysis";

const PROVENANCE = {
  context_version: "analysis-context-v0.1",
  contract_version: "ai-explanation-v0.1",
  prompt_version: "decision-support-explanation-v0.1",
  schema_version: "ai-explanation-schema-v0.1",
  symbol: "BTCUSDT",
  timeframe: "H1",
  analysis_open_time: "2026-09-20T06:00:00Z",
  market_data_as_of: "2026-09-20T07:00:05Z",
  market_data_provider: "BINANCE",
  technical_bias: "BUY",
  strategy_version: "trend-baseline-v0.1",
  feature_version: "features-v0.1",
  risk_version: "risk-v0.1",
  risk_status: "AVAILABLE" as const,
};

export function buildExplanationAvailableFixture(
  overrides: { analysisEntry?: string } = {},
): ExplanationHttpResponse {
  const analysis = buildAnalysisFixture(
    overrides.analysisEntry
      ? {
          risk_scenario: {
            ...buildAnalysisFixture().risk_scenario,
            reference_entry: overrides.analysisEntry,
          },
        }
      : {},
  );

  return {
    analysis,
    ai_explanation: {
      status: "AVAILABLE",
      reason_code: null,
      provenance: PROVENANCE,
      sections: {
        market_context: "The market is in a short-term uptrend on the H1 timeframe.",
        why_technical_bias_exists: "The BUY technical bias is supported by the EMA structure and strong ADX.",
        supporting_evidence: [
          { statement: "EMA20 is above EMA50 and EMA100.", fact_refs: ["technical.bias"] },
        ],
        contradicting_evidence: [
          { statement: "No significant contradicting evidence is present.", fact_refs: ["technical.bias"] },
        ],
        risk_invalidation: "A close below the structure level would invalidate this scenario.",
        what_would_change_interpretation: "A reversal in the trend structure would change this interpretation.",
        limitations: ["This explanation only covers the available facts."],
      },
      provider: "GEMINI",
      model: "gemini-3.8-flash",
      latency_ms: 4213.5,
      token_usage: 812,
    },
  };
}

export function buildExplanationDegradedFixture(
  status: "UNAVAILABLE" | "TIMEOUT" | "INVALID_RESPONSE" | "GROUNDING_FAILURE" | "PROVIDER_ERROR",
  reasonCode:
    | "PROVIDER_UNAVAILABLE"
    | "TIMEOUT"
    | "INVALID_RESPONSE"
    | "GROUNDING_FAILURE"
    | "PROVIDER_ERROR",
): ExplanationHttpResponse {
  return {
    analysis: buildAnalysisFixture(),
    ai_explanation: {
      status,
      reason_code: reasonCode,
      provenance: PROVENANCE,
      sections: null,
      provider: null,
      model: null,
      latency_ms: null,
      token_usage: null,
    },
  };
}

export function buildExplanationContextUnavailableFixture(): ExplanationHttpResponse {
  return {
    analysis: buildAnalysisFixture(),
    ai_explanation: {
      status: "UNAVAILABLE",
      reason_code: "CONTEXT_UNAVAILABLE",
      provenance: null,
      sections: null,
      provider: null,
      model: null,
      latency_ms: null,
      token_usage: null,
    },
  };
}
