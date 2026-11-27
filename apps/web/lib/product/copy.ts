/**
 * Centralized user-copy mapping layer. Backend machine codes are never
 * rendered verbatim to the user -- every stable code maps here to safe,
 * honest English copy. An unknown/future code falls back to a
 * readable, non-crashing rendering rather than breaking the UI.
 */

import type { DirectionValue } from "../contracts/analysis";
import type { ExplanationStatus, ExplanationReasonCode } from "../contracts/explanation";
import type {
  ChartReviewResult,
  ChartReviewStatus,
  LevelInteraction,
  LevelKind,
  MomentumState,
  ReconciliationClassification,
  ScenarioBias,
  StructurePhase,
  TrendDirection,
} from "../contracts/chartReview";

export function readableCode(code: string): string {
  return code
    .toLowerCase()
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

export const DIRECTION_LABEL: Record<DirectionValue, string> = {
  BUY: "BUY",
  SELL: "SELL",
  NO_TRADE: "NO_TRADE",
};

/** Backend `quality_notes` / `SignalDecision.quality_reasons` stable codes. */
const QUALITY_NOTE_COPY: Record<string, string> = {
  FEATURES_NOT_READY: "There is not enough history to calculate the indicators.",
  SCORE_BELOW_BUY_SELL_THRESHOLD: "The technical score has not crossed the BUY/SELL threshold.",
  RSI_EXTREME_REDUCED_CANDIDATE: "RSI is at an extreme level, reducing the candidate signal.",
};

export function qualityNoteCopy(code: string): string {
  // A NEWS decision carries its stable NEWS reason codes (e.g.
  // NO_FRESH_RELEVANT_NEWS) in `quality_reasons`, so fall back to the NEWS
  // copy map before the generic readable-code rendering -- a backend machine
  // code must never reach the user verbatim.
  return QUALITY_NOTE_COPY[code] ?? NEWS_STATE_COPY[code] ?? readableCode(code);
}

/** Backend `risk_reasons` stable codes (`services/engine/app/risk/models.py`). */
const RISK_REASON_COPY: Record<string, string> = {
  SIGNAL_NOT_DIRECTIONAL: "The technical signal is NO_TRADE, so no risk plan was produced.",
  ATR_TOO_SMALL: "Volatility (ATR) is too low to calculate a meaningful stop.",
  STOP_TOO_WIDE: "The calculated stop distance exceeds the permitted maximum.",
};

export function riskReasonCopy(code: string): string {
  return RISK_REASON_COPY[code] ?? readableCode(code);
}

export const EXPLANATION_REASON_COPY: Record<ExplanationReasonCode, { title: string; body: string }> = {
  PROVIDER_UNAVAILABLE: {
    title: "AI Explanation is currently unavailable.",
    body: "The deterministic analysis remains available.",
  },
  CONTEXT_UNAVAILABLE: {
    title: "AI Explanation is unavailable for this snapshot.",
    body: "The deterministic analysis remains available.",
  },
  TIMEOUT: {
    title: "AI Explanation took too long.",
    body: "Try again if needed.",
  },
  INVALID_RESPONSE: {
    title: "The AI response did not pass format validation.",
    body: "Try again if needed.",
  },
  GROUNDING_FAILURE: {
    title: "The AI response was not grounded in the analysis data.",
    body: "Try again if needed.",
  },
  PROVIDER_ERROR: {
    title: "The AI provider is currently unavailable.",
    body: "Try again if needed.",
  },
  RATE_LIMITED: {
    title: "The AI service has reached its usage limit.",
    body: "Try again later.",
  },
  TRANSIENT: {
    title: "The AI service is slow or temporarily unavailable.",
    body: "Try again later.",
  },
  AUTH_CONFIG: {
    title: "The AI service is unavailable because of provider configuration.",
    body: "The deterministic analysis remains available.",
  },
};

export function explanationStatusHeadline(status: ExplanationStatus): string {
  if (status === "AVAILABLE") return "AI Explanation is available.";
  return "AI Explanation is currently unavailable.";
}

export const RECONCILIATION_COPY: Record<ReconciliationClassification, string> = {
  MATCH: "No conflict was detected by the available checks.",
  SYMBOL_MISMATCH:
    "The chart symbol appears different from the selected symbol. Check the chart and try again.",
  TIMEFRAME_MISMATCH: "The chart timeframe appears different from the selected timeframe.",
  STALE_CHART: "This chart appears older than the latest market data.",
  UNREADABLE_CHART: "AI could not read this chart clearly. Upload a clearer image.",
  MISSING_CONTEXT:
    "The AI reading does not contain enough information for reconciliation. The warnings below say what was missing.",
  DATA_CONFLICT: "The chart reading conflicts with the current authoritative market data.",
};

/**
 * Chart Review reconciliation warnings -> safe English copy.
 *
 * These are rendered to end users. Before this map they were printed as
 * the raw engine code, so the reported outcome read literally
 * "CHART_CONTEXT_INCOMPLETE" -- which says neither what was missing nor
 * what to do about it. The missing-element codes come from
 * `app/chart_review/reconciliation.py`; `readableCode()` keeps an
 * unrecognised future code legible rather than hiding it.
 *
 * Each one describes **what the AI returned**, never what the screenshot
 * contained. An absent field is only evidence that no usable value came
 * back: the AI may have missed a value that was on the chart, or the
 * chart may not have supported one. The uploaded image is not retained,
 * so the UI is in no position to tell the user which happened, and it
 * does not pretend to.
 *
 * The timestamp wording still names the timezone label, because that is
 * the actionable part: a chart time can only be reconciled once it can
 * be read as UTC, and the engine never guesses an offset.
 */
const CHART_WARNING_COPY: Record<string, string> = {
  CHART_CONTEXT_INCOMPLETE:
    "The AI read the chart, but did not return everything needed to compare it against market data.",
  CHART_SYMBOL_NOT_VISIBLE:
    "The AI did not return a symbol for this chart. Try again with the symbol label clearly in frame.",
  CHART_TIMEFRAME_NOT_VISIBLE:
    "The AI did not return a timeframe for this chart. Try again with the timeframe selector clearly in frame.",
  CHART_TIMESTAMP_NOT_VISIBLE:
    "The AI did not return a timestamp it could read as UTC. It may have missed one that was on the chart, or the chart's timezone may have been unclear -- the time is never guessed. Try again with the time axis and the chart's timezone label clearly in frame.",
  CHART_PRICE_CONTEXT_NOT_VISIBLE:
    "The AI did not return a price for this chart. Try again with the price axis and the current-price marker clearly in frame.",
  CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET:
    "The symbol on the chart differs from the market you selected.",
  CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME:
    "The timeframe on the chart differs from the timeframe you selected.",
  CHART_APPEARS_STALE: "The chart appears older than the latest market data.",
  CHART_READING_UNAVAILABLE: "The chart could not be read clearly enough to review.",
  CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA:
    "The price on the chart conflicts with the current authoritative market data.",
  CHART_PRICE_COMPARISON_UNAVAILABLE:
    "The chart price could not be checked against authoritative data, so price consistency was not verified.",
};

export function chartWarningCopy(code: string): string {
  return CHART_WARNING_COPY[code] ?? readableCode(code);
}

export const CHART_STATUS_COPY: Record<Exclude<ChartReviewStatus, "AVAILABLE">, string> = {
  UNAVAILABLE: "AI Chart Review is unavailable. Authoritative market data remains visible.",
  TIMEOUT: "AI Chart Review took too long. Try again.",
  INVALID_RESPONSE: "The AI response did not pass format validation.",
  PROVIDER_ERROR: "The AI Chart Review provider is currently unavailable.",
};

export function chartStatusCopy(result: ChartReviewResult): string {
  if (result.status === "AVAILABLE") return "AI chart interpretation is available.";
  if (result.failure_code === "RATE_LIMITED") {
    return "The AI service has reached its usage limit. Try again later.";
  }
  if (result.failure_code === "TIMEOUT" || result.failure_code === "TRANSIENT") {
    return "The AI service is slow or temporarily unavailable.";
  }
  if (result.failure_code === "AUTH_CONFIG") {
    return "The AI service is unavailable because of provider configuration.";
  }
  return CHART_STATUS_COPY[result.status];
}

/** Stable backend/BFF error codes -> safe English UI copy (§23). */
const ANALYSIS_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_SYMBOL: "This market is not supported.",
  UNSUPPORTED_TIMEFRAME: "This timeframe is not supported.",
  MARKET_DATA_INVALID: "Market data is currently unavailable. Try again.",
  MARKET_DATA_UNAVAILABLE: "Market data is currently unavailable. Try again.",
  MARKET_DATA_STALE: "Market data is currently unavailable. Try again.",
  PROVIDER_RATE_LIMITED: "Market data is currently unavailable. Try again.",
  EMPTY_MARKET_DATA: "Market data is currently unavailable. Try again.",
  INSUFFICIENT_FEATURE_HISTORY: "There is not enough data to calculate this analysis.",
  INVALID_MARKET_DATA: "Market data is currently unavailable. Try again.",
  ENGINE_UPSTREAM_TIMEOUT: "The request took too long. Try again.",
  ENGINE_UPSTREAM_ERROR: "Analysis could not be loaded.",
};

export function analysisErrorCopy(code: string | undefined): string {
  if (!code) return "Analysis could not be loaded.";
  return ANALYSIS_ERROR_COPY[code] ?? "Analysis could not be loaded.";
}

/** Chart-upload stable codes -> safe English UI copy. */
const CHART_UPLOAD_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_IMAGE_MEDIA_TYPE: "Unsupported image format. Use PNG, JPG, or WEBP.",
  IMAGE_TOO_LARGE: "The image exceeds the 8 MB limit.",
  EMPTY_IMAGE: "The image file is empty.",
  INVALID_IMAGE_CONTENT: "The file content does not match the selected image format.",
  INVALID_CONTENT_LENGTH: "The request is invalid. Upload the image again.",
  CROSS_ASSET_ANALYSIS_UNAVAILABLE:
    "Verified OHLC is unavailable for this market and timeframe.",
  CROSS_ASSET_PROVIDER_NOT_AVAILABLE:
    "The market-data provider is not configured for Chart Review.",
  CROSS_ASSET_STALE_DATA:
    "The latest market data is too old for review. Try again after it updates.",
  CROSS_ASSET_DATA_UNAVAILABLE:
    "Market data is currently unavailable. Try again later.",
  CROSS_ASSET_RATE_LIMITED:
    "The provider request limit has been reached. Try again later.",
  CROSS_ASSET_INSUFFICIENT_HISTORY:
    "There is not enough OHLC history for Chart Review.",
  ENGINE_UPSTREAM_ERROR: "The chart could not be processed.",
  ENGINE_UPSTREAM_TIMEOUT: "The request took too long. Try again.",
};

export function chartUploadErrorCopy(code: string | undefined): string {
  if (!code) return "The chart could not be processed.";
  return CHART_UPLOAD_ERROR_COPY[code] ?? "The chart could not be processed.";
}

/** A6 frozen v0.1 scanner condition -> safe English UI copy. Never an
 * affirmative/ranking claim ("Strong Buy"/"Best Opportunity"). */
export const SCANNER_CONDITION_COPY: Record<string, string> = {
  TECHNICAL_BIAS_BUY: "Technical Bias: BUY",
  TECHNICAL_BIAS_SELL: "Technical Bias: SELL",
  BREAKOUT_HIGH20: "20-bar structure breakout detected",
  BREAKDOWN_LOW20: "20-bar structure breakdown detected",
};

export function scannerConditionCopy(code: string): string {
  return SCANNER_CONDITION_COPY[code] ?? readableCode(code);
}

/** A6 scanner item `unavailable_reason` -> safe English UI copy. */
const SCANNER_UNAVAILABLE_REASON_COPY: Record<string, string> = {
  MARKET_DATA_UNAVAILABLE: "Market data is unavailable for this scanner snapshot.",
  INSUFFICIENT_HISTORY: "There is not enough history for this scanner snapshot.",
  INVALID_MARKET_DATA: "Market data is unavailable for this scanner snapshot.",
  SCANNER_ITEM_ERROR: "Market data is unavailable for this scanner snapshot.",
};

export function scannerUnavailableReasonCopy(code: string | null): string {
  if (!code) return "Market data is unavailable for this scanner snapshot.";
  return SCANNER_UNAVAILABLE_REASON_COPY[code] ?? "Market data is unavailable for this scanner snapshot.";
}

/** Stable backend/BFF error codes for the scanner endpoint -> safe copy. */
const SCANNER_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_TIMEFRAME: "This timeframe is not supported.",
  ENGINE_UPSTREAM_TIMEOUT: "The request took too long. Try again.",
  ENGINE_UPSTREAM_ERROR: "Scanner is currently unavailable. Try again.",
};

export function scannerErrorCopy(code: string | undefined): string {
  if (!code) return "Scanner is currently unavailable. Try again.";
  return SCANNER_ERROR_COPY[code] ?? "Scanner is currently unavailable. Try again.";
}

// --------------------------------------------------------------------------- #
// A9C (D128) v3 multi-strategy Signal AI demo
// --------------------------------------------------------------------------- #

/** Accepted `AutoSelectionReason` codes -> safe English copy. Describes
 * only *why this family was routed*, never an expected outcome. */
const AUTO_SELECTION_REASON_COPY: Record<string, string> = {
  NEWS_ELIGIBLE:
    "A recent relevant news event has a confirmed market reaction.",
  BREAKOUT_REGIME: "Market conditions show breakout characteristics.",
  TREND_FOLLOWING_REGIME: "Market conditions show trend-following characteristics.",
  MEAN_REVERSION_REGIME: "Market conditions show mean-reversion characteristics.",
  SYSTEMATIC_QUANT_FALLBACK:
    "No specific regime matched, so the systematic quant rules were selected.",
};

export function autoSelectionReasonCopy(code: string): string {
  return AUTO_SELECTION_REASON_COPY[code] ?? readableCode(code);
}

/** Accepted NEWS unavailable/degradation codes (`app.multi_strategy.news`)
 * -> safe English copy. A degradation is an honest unavailable
 * state, never a silent fallback presented as a result. */
const NEWS_STATE_COPY: Record<string, string> = {
  NO_FRESH_RELEVANT_NEWS: "No sufficiently recent relevant news was found for this symbol.",
  NEWS_AWAITING_POST_PUBLICATION_CANDLE:
    "News was found, but no post-publication candle is available to confirm the market reaction.",
  INSUFFICIENT_NEWS_REACTION_HISTORY:
    "There is not enough candle history to calculate the post-news market reaction.",
  NEWS_WITHOUT_MARKET_REACTION_CONFIRMATION:
    "News was found, but the market reaction does not confirm a direction.",
  NEWS_PROVIDER_NOT_CONFIGURED: "The news provider is not configured on the server.",
  NEWS_PROVIDER_RATE_LIMITED: "The news provider is currently rate-limited.",
  NEWS_PROVIDER_UNAVAILABLE: "The news provider is currently unavailable.",
  NEWS_PROVIDER_INVALID_RESPONSE: "The news provider response could not be processed.",
};

export function newsStateCopy(code: string): string {
  return NEWS_STATE_COPY[code] ?? readableCode(code);
}

/** Accepted `RiskScenarioStatusV3` -> safe English copy. */
const RISK_SCENARIO_V3_STATUS_COPY: Record<string, string> = {
  UNAVAILABLE_NO_REFERENCE_ENTRY:
    "No risk scenario was produced because an authoritative reference entry is unavailable. Candle close is never used as a substitute.",
  UNAVAILABLE_STRATEGY:
    "No risk scenario was produced because strategy analysis is unavailable for this request.",
};

export function riskScenarioV3StatusCopy(code: string): string {
  return RISK_SCENARIO_V3_STATUS_COPY[code] ?? readableCode(code);
}

/** v3 BFF/engine error codes -> safe English copy. */
const ANALYSIS_V3_ERROR_COPY: Record<string, string> = {
  UNSUPPORTED_SYMBOL: "This symbol is not supported.",
  UNSUPPORTED_TIMEFRAME: "This timeframe is not supported.",
  UNSUPPORTED_TRADING_STYLE: "This trading style is not supported.",
  UNSUPPORTED_STRATEGY_FAMILY: "This strategy is not supported.",
  EMPTY_MARKET_DATA: "Market data is currently unavailable. Try again later.",
  INSUFFICIENT_FEATURE_HISTORY:
    "There is not enough market history for this timeframe. Try another timeframe.",
  INVALID_MARKET_DATA: "The provider returned invalid market data.",
  MISALIGNED_ANALYSIS_INPUT: "Analysis could not be loaded.",
  ENGINE_UPSTREAM_TIMEOUT: "The request took too long. Try again.",
  ENGINE_UPSTREAM_ERROR: "Analysis could not be loaded.",
};

export function analysisV3ErrorCopy(code: string | undefined): string {
  if (!code) return "Analysis could not be loaded.";
  return ANALYSIS_V3_ERROR_COPY[code] ?? "Analysis could not be loaded.";
}

/** Dedicated cross-asset failures, shared by Quick Analysis and Signal AI. */
const CROSS_ASSET_ERROR_COPY: Record<string, string> = {
  CROSS_ASSET_ANALYSIS_UNAVAILABLE:
    "Verified analysis data is unavailable for this instrument.",
  CROSS_ASSET_STALE_DATA:
    "The latest market data is too old for analysis. Try again after it updates.",
  CROSS_ASSET_INSUFFICIENT_HISTORY:
    "There is not enough history to calculate this analysis.",
  CROSS_ASSET_PROVIDER_NOT_AVAILABLE:
    "The provider is mapped, but the production runtime is not active.",
  CROSS_ASSET_DATA_UNAVAILABLE:
    "Provider data is currently unavailable. Try again later.",
  CROSS_ASSET_RATE_LIMITED:
    "The provider is rate-limiting requests. Try again later.",
  CROSS_ASSET_ENTITLEMENT_UNAVAILABLE:
    "This data is unavailable under the current provider access.",
  CROSS_ASSET_DATA_INVALID: "Provider data did not pass validation.",
  CROSS_ASSET_INVALID_HISTORY: "Market data did not pass analysis validation.",
  ENGINE_UPSTREAM_TIMEOUT: "The request took too long. Try again.",
  ENGINE_UPSTREAM_ERROR: "Analysis could not be loaded.",
};

export function crossAssetErrorCopy(code: string | undefined): string {
  if (!code) return "Analysis could not be loaded.";
  return CROSS_ASSET_ERROR_COPY[code] ?? "Analysis could not be loaded.";
}

/**
 * A12C: why a Performance slice is not displayable.
 *
 * Each code reads as what it is. "Not enough observations yet" and
 * "the evidence could not be read" are different facts, and neither is
 * ever presented as a result of zero.
 */
const PERFORMANCE_ERROR_COPY: Record<string, string> = {
  POPULATION_BELOW_DISCLOSURE_FLOOR:
    "This slice holds too few observations to report. Counts are withheld as well as rates, because a small enough population would describe individual signals.",
  FORWARD_EVIDENCE_UNAVAILABLE:
    "Forward evidence could not be read. Nothing is shown rather than a partial figure.",
  HISTORICAL_EVIDENCE_UNAVAILABLE:
    "The sealed historical report is not available to this deployment, or did not match its recorded hashes. Nothing is shown rather than a reconstruction.",
  INVALID_PERFORMANCE_FILTER:
    "This combination is not a published slice of the evidence.",
  ANALYTICS_NOT_ENABLED:
    "Performance analytics are not enabled on this engine. The endpoints stay unmounted until access and publication are approved.",
  EVIDENCE_CONTRACT_MISMATCH:
    "The response did not match the accepted evidence contract, so it was discarded.",
  ENGINE_UPSTREAM_TIMEOUT: "The request took too long. Try again.",
  ENGINE_UPSTREAM_ERROR: "Performance evidence could not be loaded.",
};

export function performanceErrorCopy(code: string | undefined): string {
  if (!code) return "Performance evidence could not be loaded.";
  return PERFORMANCE_ERROR_COPY[code] ?? "Performance evidence could not be loaded.";
}

/** Why a rate carries no value. Never rendered as a number or a bar. */
const SUPPRESSION_COPY: Record<string, string> = {
  ZERO_DENOMINATOR: "No observations in this denominator yet",
  BELOW_MIN_RESOLVED: "Insufficient evidence — resolved outcomes below the display minimum",
  BELOW_MIN_SETTLED: "Insufficient evidence — settled outcomes below the display minimum",
  BELOW_MIN_CANDIDATES: "Insufficient evidence — candidates below the display minimum",
};

export function suppressionCopy(code: string | null | undefined): string {
  if (!code) return "Insufficient evidence";
  return SUPPRESSION_COPY[code] ?? "Insufficient evidence";
}

/** A12C: the published A10 display warnings, stated in words. */
const PERFORMANCE_WARNING_COPY: Record<string, string> = {
  LOW_SAMPLE:
    "Fewer than 10,000 resolved outcomes in this slice. A conservative display threshold, not a statement about significance.",
  INSUFFICIENT_RESOLUTION:
    "Under 90% of settled targets reached a target or a stop, so the ratio below rests on a narrower base than the sample suggests.",
  COVERAGE_FUNNEL_NOTE:
    "Signal Coverage counts candidate opportunities that reached an evaluable outcome. It is a funnel measurement, not a hit rate.",
  BY_DESIGN_ZERO_ELIGIBLE:
    "This strategy family produced no eligible outcomes in the historical window by design, not through failure.",
  FORWARD_RATE_SUPPRESSED:
    "At least one rate in this slice is below its display minimum and carries no value.",
};

export function performanceWarningCopy(code: string): string {
  return PERFORMANCE_WARNING_COPY[code] ?? readableCode(code);
}

/**
 * The same warnings as short cell labels, for the breakdown table where
 * each row carries its own. The full sentence stays available as the
 * cell's title, so the short form never has to carry the meaning alone.
 */
const PERFORMANCE_WARNING_LABEL: Record<string, string> = {
  LOW_SAMPLE: "Low sample",
  INSUFFICIENT_RESOLUTION: "Low resolution",
  COVERAGE_FUNNEL_NOTE: "Funnel measure",
  BY_DESIGN_ZERO_ELIGIBLE: "Zero by design",
  FORWARD_RATE_SUPPRESSED: "Rate withheld",
};

export function performanceWarningLabel(code: string): string {
  return PERFORMANCE_WARNING_LABEL[code] ?? readableCode(code);
}

/** A11's opportunity dispositions, in the accepted order. */
export const DISPOSITION_LABEL: Record<string, string> = {
  TRACKED_SIGNAL: "Tracked signal",
  NO_TRADE: "No trade",
  ANALYSIS_UNAVAILABLE: "Analysis unavailable",
  SURFACE_NOT_TRACKABLE: "Surface not trackable",
  PLAN_ALREADY_EXPIRED: "Plan already expired",
};

/**
 * A12C: the dimensions whose published keys are a closed vocabulary of
 * SNAKE_CASE words, and so can be shown as words.
 *
 * Everything else keeps its key verbatim: an instrument symbol
 * (`BTCUSDT`), a canonical timeframe (`M15`) and a year are identifiers,
 * not phrases, and "Btcusdt" would be both wrong and unsearchable.
 */
const HUMANIZED_DIMENSIONS = new Set([
  "requested_strategy",
  "selected_strategy",
  "requested_strategy_family",
  "selected_strategy_family",
  "trading_style",
  "direction",
  "asset_class",
  "asset_family",
  "disposition",
  "lifecycle_state",
  "surface",
]);

/**
 * A published breakdown key, as a label.
 *
 * **Display only.** The exact backend key is what travels in every
 * request and every saved selection; this is the same label/value
 * separation `TP1` already has over the stored `"1"`. Where the label
 * replaces the key on screen, the key stays available on the element.
 */
export function breakdownKeyLabel(
  dimension: string | null | undefined,
  key: string,
): string {
  if (!dimension || !HUMANIZED_DIMENSIONS.has(dimension)) return key;
  return readableCode(key);
}

/**
 * The one warning each classification's own copy already states.
 *
 * `RECONCILIATION_COPY.STALE_CHART` and `CHART_APPEARS_STALE` say the
 * same thing in the same box; printing both is the redundant-warning
 * noise reported in UAT. Every *other* warning is always shown, so a
 * finding the classification does not mention -- a stale chart that also
 * lost the price comparison, say -- is never hidden.
 */
const CLASSIFICATION_STATES_WARNING: Partial<Record<ReconciliationClassification, string>> = {
  SYMBOL_MISMATCH: "CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET",
  TIMEFRAME_MISMATCH: "CHART_TIMEFRAME_DIFFERS_FROM_SELECTED_TIMEFRAME",
  STALE_CHART: "CHART_APPEARS_STALE",
  DATA_CONFLICT: "CHART_PRICE_CONFLICTS_WITH_AUTHORITATIVE_DATA",
  UNREADABLE_CHART: "CHART_READING_UNAVAILABLE",
};

/** Codes naming a specific element the reading lacked. */
const MISSING_ELEMENT_WARNINGS = [
  "CHART_SYMBOL_NOT_VISIBLE",
  "CHART_TIMEFRAME_NOT_VISIBLE",
  "CHART_TIMESTAMP_NOT_VISIBLE",
  "CHART_PRICE_CONTEXT_NOT_VISIBLE",
];

/**
 * The warnings worth showing, in engine order.
 *
 * Drops only duplicates of what is already on screen. `CHART_CONTEXT_INCOMPLETE`
 * is the generic lead-in: it is dropped when a specific element warning
 * accompanies it, but kept when it stands alone, so a persisted A5
 * artifact from before the per-element codes existed still explains
 * itself.
 */
export function visibleChartWarnings(
  classification: ReconciliationClassification | null,
  warnings: readonly string[],
): string[] {
  const stated = classification ? CLASSIFICATION_STATES_WARNING[classification] : undefined;
  const hasSpecific = warnings.some((warning) => MISSING_ELEMENT_WARNINGS.includes(warning));
  return warnings.filter(
    (warning) =>
      warning !== stated && !(warning === "CHART_CONTEXT_INCOMPLETE" && hasSpecific),
  );
}

/**
 * Whether the deterministic checks actually verified this chart.
 *
 * Separate from the classification because two different things matter to
 * a reader: what the checks concluded, and whether the result may be
 * relied on as verification.
 *
 * A `MATCH` is only a full verification when the current-price comparison
 * actually ran. Two distinct cases leave it unrun, and the accepted A2A
 * behaviour reports them differently:
 *
 * - `CHART_PRICE_COMPARISON_UNAVAILABLE` -- a comparison was applicable
 *   but no aligned reference candle existed;
 * - **no warning at all** -- the reading carried no `visible_current_price`,
 *   only support/resistance or other price levels, so `reconcile()`
 *   deliberately manufactures no warning (engine
 *   `test_support_resistance_alone_never_causes_conflict`).
 *
 * The second case is why `priceCompared` is a separate input: on warnings
 * alone that chart is indistinguishable from a fully checked one, and
 * labelling it "Verified" would claim a comparison that never happened.
 *
 * Nothing here is a trading decision. The authoritative Technical Bias
 * remains the only decision source; this label describes evidence only.
 */
export function chartVerificationStatus(
  classification: ReconciliationClassification | null,
  warnings: readonly string[],
  /** Whether the reading supplied a `visible_current_price` to compare. */
  priceCompared: boolean,
): { label: string; verified: boolean; detail: string } {
  if (classification === "MATCH") {
    // Every successful label is qualified: the chart time came from the
    // AI reading, and Victory AI cannot attest the chart's timezone.
    const basis =
      "These checks used the AI-reported UTC time, not an independently attested chart timezone.";
    if (!priceCompared) {
      return {
        label: "Partially Verified",
        verified: false,
        detail: `The symbol, timeframe and chart time matched the authoritative data. The chart showed no current price, so no price comparison was made. ${basis}`,
      };
    }
    if (warnings.includes("CHART_PRICE_COMPARISON_UNAVAILABLE")) {
      return {
        label: "Partially Verified",
        verified: false,
        detail: `The symbol, timeframe and chart time all matched the authoritative data. The price could not be compared, so this is not a full verification. ${basis}`,
      };
    }
    return {
      label: "Verified",
      verified: true,
      detail: `Every check that could be run found no conflict with the authoritative data. ${basis}`,
    };
  }

  const detail =
    classification === "MISSING_CONTEXT"
      ? "The AI reading was missing evidence these checks need, so nothing could be verified either way. The visual analysis above still stands on its own."
      : classification === "STALE_CHART"
        ? "The chart reads as a valid view of an earlier period, so it cannot be compared against the current candle. This is not an upload problem."
        : classification === "UNREADABLE_CHART"
          ? "The AI could not read the chart, so there was nothing to verify."
          : "These checks found a conflict rather than confirming a match. See the details below.";
  return { label: "Not Verified", verified: false, detail };
}

/* ---------------------------------------------------------------------
 * A2C: display copy for `chart-reading-schema-v0.2` interpretation
 * enums.
 *
 * Exhaustive `Record`s over the contract's own enums rather than string
 * prettifiers, for the same reason `RECONCILIATION_COPY` above is: the
 * compiler then refuses to build if the engine adds a member and the UI
 * has no wording for it, instead of shipping a raw `LOWER_HIGH` to a
 * user. The wording stays descriptive -- "Breaking Out", never "Buy
 * Setup" -- because these labels describe a screenshot, not a decision.
 * ------------------------------------------------------------------ */
export const TREND_DIRECTION_COPY: Record<TrendDirection, string> = {
  UPTREND: "Uptrend",
  DOWNTREND: "Downtrend",
  RANGE: "Ranging",
  UNCLEAR: "Unclear",
};

export const SWING_LABEL_COPY: Record<
  "HIGHER_HIGH" | "HIGHER_LOW" | "LOWER_HIGH" | "LOWER_LOW",
  string
> = {
  HIGHER_HIGH: "Higher High",
  HIGHER_LOW: "Higher Low",
  LOWER_HIGH: "Lower High",
  LOWER_LOW: "Lower Low",
};

export const STRUCTURE_PHASE_COPY: Record<StructurePhase, string> = {
  BREAKOUT: "Breaking Out",
  BREAKDOWN: "Breaking Down",
  CONSOLIDATION: "Consolidating",
  NOT_VISIBLE: "Not Visible",
};

export const MOMENTUM_COPY: Record<MomentumState, string> = {
  EXPANDING: "Expanding",
  CONTRACTING: "Contracting",
  NEUTRAL: "Neutral",
  NOT_VISIBLE: "Not Visible",
};

export const LEVEL_KIND_COPY: Record<LevelKind, string> = {
  SUPPORT: "Support",
  RESISTANCE: "Resistance",
};

export const LEVEL_INTERACTION_COPY: Record<LevelInteraction, string> = {
  RETEST: "Retested",
  REJECTION: "Rejected",
  BREAK: "Broken",
};

export const SCENARIO_BIAS_COPY: Record<ScenarioBias, string> = {
  BULLISH: "If Price Rises",
  BEARISH: "If Price Falls",
};
