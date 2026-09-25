/**
 * Mandatory, non-optional safety disclosures. These are required product
 * copy, never a dismissible tooltip/settings/first-use modal -- see
 * docs/A4_PRODUCT_FRONTEND.md.
 */

export const TECHNICAL_ANALYSIS_DISCLOSURE =
  "This technical analysis is calculated deterministically from market data and indicators. It is not a guarantee of results or profit probability.";

export const AI_EXPLANATION_DISCLOSURE =
  "AI Explanation summarizes available data and analysis results. AI cannot change market values or risk levels, and does not provide guaranteed predictions.";

export const RISK_SCENARIO_DISCLOSURE =
  "This risk scenario is generated automatically by the risk-v0.1 rule engine and is not a validated profit target.";

export const CHART_REVIEW_DISCLOSURE =
  "Image-based chart interpretation may be limited. Authoritative backend market data remains the primary numeric source.";

/**
 * A9C (D128): the mandatory Signal AI demo disclosure. Always visible on
 * `/signal-ai`, never dismissible. It states explicitly that Signal
 * Strength is not a win probability and that historical accuracy/win-rate
 * evaluation is a separate, not-yet-delivered concern (A10+), so the
 * supervisor demo can never be read as a validated performance claim.
 */
export const SIGNAL_AI_DISCLOSURE =
  "VSignal is a decision-support system. Signals and Signal Strength are not profit guarantees or win probabilities. Historical accuracy and win-rate evaluation remain separate from live analysis.";

/**
 * A9C (D128): shown wherever Signal Strength itself is rendered, so the
 * number is never read as a probability even out of context.
 */
export const SIGNAL_STRENGTH_DISCLOSURE =
  "Signal Strength is not a win probability.";

export const SCANNER_DISCLOSURE =
  "This list shows markets that meet specific technical criteria. It is not a validated signal or profit recommendation.";
