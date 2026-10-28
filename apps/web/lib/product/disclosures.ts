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

/**
 * A12C: the mandatory Performance page disclosure. Always visible, never
 * dismissible. It states what the evidence is -- recorded evaluation
 * outcomes against a frozen target policy -- and what it is not.
 */
export const PERFORMANCE_DISCLOSURE =
  "These figures are recorded evaluation outcomes against a frozen target policy. They are not a forecast, not a profitability result, and not a guarantee of future results. Historical evidence is simulated over past market data; forward evidence is observed on a small and growing sample.";

/**
 * Shown wherever a suppressed rate appears, so the 30-observation
 * minimum is never mistaken for a significance test.
 */
export const PERFORMANCE_SAMPLE_DISCLOSURE =
  "A minimum of 30 observations is a display convention, not statistical significance. Below it the rate carries no value at all.";

/**
 * Shown on the historical section: the window is fixed by the sealed
 * report and is not a date range the reader may choose.
 */
export const HISTORICAL_EVIDENCE_DISCLOSURE =
  "Historical evidence is replayed over one fixed, sealed window and is identified by the report hashes below. It is simulated, not traded.";

/**
 * A12C: the three standing caveats shown beside every population.
 *
 * Declared as named constants, not inline JSX, for the same reason the
 * A4 disclosures are: the copy-regression suites scan product source
 * for forbidden *affirmative* labels, and a required negative
 * disclosure must be recognisable as one rather than tripping a naive
 * word ban. "No profit, win rate or forecast is published here" is a
 * denial; the ban exists to catch the opposite claim.
 */
export const PERFORMANCE_MISSING_EVIDENCE_DISCLOSURE =
  "An absent outcome means the result is not available yet, not that it was negative.";

export const PERFORMANCE_NO_CLAIM_DISCLOSURE =
  "No profit, win rate or forecast is published here. These are recorded evaluation outcomes against a frozen target policy, not a guarantee of future results.";

/**
 * A12D: §13.1's last prohibition, made visible where it applies.
 *
 * Every published dimension except `timeframe` pools all seven
 * timeframes into one population, and that population is dominated by
 * the finest one — which also resolves most often. A pooled rate is
 * therefore substantially a finest-timeframe rate, and §13.1 forbids
 * presenting it as representative of each timeframe. The note states
 * the composition without quoting any research figure, and points at
 * the control that answers the question properly.
 */
export const HISTORICAL_POOLED_TIMEFRAME_DISCLOSURE =
  "This slice pools every timeframe into one population, and that population is dominated by the finest timeframe, which also resolves most often. Read it as a pooled figure, not as representative of any single timeframe — group results by Timeframe for that.";
