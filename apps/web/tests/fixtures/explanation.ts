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

/**
 * An ACCEPTED, grounded v3 explanation — the shape the Explanation UI is
 * meant to render when a provider response passes every validator.
 *
 * Every number in this prose is present verbatim in the v3 fact catalog
 * built by `services/engine/app/explanations/v3.py` for
 * `buildAnalysisV3Fixture`, so it is what `validate_numeric_grounding`
 * would accept:
 *   3    -> technical.contribution.TREND_FULL_BULL
 *   1    -> technical.contribution.ADX_BULL_CONFIRM
 *   1    -> technical.contribution.EMA_SLOPE_BULL
 *   -1   -> technical.contribution.RSI_LONG_EXTREME_PENALTY
 *   6    -> technical.strategy_score
 *   75   -> technical.signal_strength
 *   80400 / 79150 / 82900 -> risk.entry / risk.stop / risk.target.1
 * Identifiers keep their digits as identifiers (EMA50, RSI14, H1), which
 * the grounding regex deliberately does not read as numbers.
 *
 * This is a FIXTURE. It is not a provider response and no live call was
 * made to produce it.
 */
export function buildV3ExplanationAvailableFixture() {
  return {
    status: "AVAILABLE" as const,
    reason_code: null,
    provenance: {
      ...PROVENANCE,
      context_version: "analysis-context-v0.4",
      strategy_version: "trend-following-v0.1",
      feature_version: "features-v0.2",
      risk_version: "risk-v0.3",
      analysis_open_time: "2026-09-21T14:00:00Z",
      market_data_as_of: "2026-09-21T15:00:05Z",
    },
    sections: {
      market_context:
        "BTCUSDT is trading on the H1 timeframe with the moving averages stacked in bullish order and price holding above EMA50. The supplied candle is closed and the market data is current as of the timestamp shown under Analysis Details.",
      why_technical_bias_exists:
        "The deterministic rules produced a BUY technical bias with a strategy score of 6. The largest single contribution is the full bullish trend stack at 3; four further rules add 1 each and an overbought penalty subtracts 1. The score is a rule total, not a measure of how likely the trade is to work.",
      supporting_evidence: [
        {
          statement:
            "The moving averages are stacked in bullish order, the heaviest contribution at 3.",
          fact_refs: ["technical.contribution.TREND_FULL_BULL"],
        },
        {
          statement: "ADX14 confirms a trending move, contributing 1.",
          fact_refs: ["technical.contribution.ADX_BULL_CONFIRM"],
        },
        {
          statement:
            "The EMA slope is still rising, adding a further 1.",
          fact_refs: ["technical.contribution.EMA_SLOPE_BULL"],
        },
      ],
      contradicting_evidence: [
        {
          statement:
            "RSI14 is extended enough to trigger the long-side penalty, subtracting 1 from the total, which argues for caution on a fresh long.",
          fact_refs: ["technical.contribution.RSI_LONG_EXTREME_PENALTY"],
        },
      ],
      risk_invalidation:
        "The scenario is invalidated at the supplied stop of 79150. The reference entry is 80400 and the first target is 82900; these are the risk engine's own levels and are not adjusted here.",
      what_would_change_interpretation:
        "A close back below EMA50, or a loss of trend-strength confirmation, would weaken the bullish case. No estimate is offered of how likely either is.",
      limitations: [
        "This explanation describes the deterministic result and cannot change the direction, the signal strength, or the risk levels.",
        "Signal strength of 75 is a rule-confluence score, not a win probability.",
      ],
    },
    provider: "GEMINI" as const,
    model: "gemini-3.8-flash",
    latency_ms: 3870.2,
    token_usage: 964,
  };
}
