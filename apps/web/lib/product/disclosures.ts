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
  "Victory AI is a decision-support system. Signals and Signal Strength are not profit guarantees or win probabilities. Historical accuracy and win-rate evaluation remain separate from live analysis.";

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
 * A12D: §13.1's last prohibition, made visible without overclaiming.
 *
 * **Corrected at D206.** The first wording asserted that every
 * non-timeframe slice pools *all seven* timeframes and is *dominated by
 * the finest*. Neither is universally true of a published row. The
 * accepted A10 evidence admits different timeframe sets per instrument
 * — SPX and DJI are `D1` only, the forex cells exclude `H4`, and the
 * XAUUSD cells exclude `H4` and `D1` — and §13.1's finest-timeframe
 * dominance is a statement about the **global candidate population**,
 * not about every subgroup a reader might select. Applied to a
 * `D1`-only instrument the old note was simply false.
 *
 * It also implied that switching `Group Results By` to `Timeframe`
 * would show the selected row's timeframes. It does not: that control
 * **replaces** the breakdown dimension and reports the target
 * population's own timeframe rows. It never intersects the two, and no
 * such intersection is published.
 *
 * So the note now says what is true of every published row: a row may
 * combine timeframes, which ones and in what proportion varies by
 * instrument and strategy, and a pooled figure is not a per-timeframe
 * figure. It quotes no research figure, computes no share, and makes no
 * claim about any particular row's composition — which the response
 * does not carry and this page must not infer.
 */
export const HISTORICAL_POOLED_TIMEFRAME_DISCLOSURE =
  "Results in this breakdown may combine observations from different timeframes, and which timeframes are available — and how heavily each is represented — varies by instrument and strategy. Do not read a pooled result as a per-timeframe result. Group results by Timeframe to see the target population's own timeframe breakdown; that replaces this breakdown rather than filtering the row selected here.";

/**
 * A12E: the public UI-preview label.
 *
 * Non-dismissible, and the first thing on the page. It states that the
 * values are absent because nothing was loaded — not because a query
 * came back empty — so an em dash can never be read as a measured
 * result of zero.
 *
 * **A12F.** The controls now work, so the notice says what they do.
 * A12E made them inert on the reasoning that a live-looking control
 * would imply the absent values had been queried; the honest answer to
 * that concern is to say what operating them does, not to leave a dead
 * control. The page cannot fetch evidence in this mode, so no
 * selection can imply a query it is incapable of making.
 */
export const PERFORMANCE_SHOWCASE_NOTICE =
  "Interactive UI Preview — No analytics data loaded. The controls work and change the interface only: selecting an evidence class, a target or a breakdown re-renders this page in that shape without loading anything. No analytics request is made, and every value stays absent — which is not the same as a result of zero.";
