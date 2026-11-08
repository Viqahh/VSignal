/**
 * Human-readable names for the deterministic rules and indicators the
 * engine already publishes.
 *
 * This file is a VOCABULARY, not an analysis layer. Every entry restates
 * what a rule means when it fires; none of it computes, estimates or
 * supplies an indicator value. The only numbers shown next to these
 * labels are the signed scores the accepted contract already carries.
 *
 * `detail` describes the condition the rule tests. A rule only appears in
 * `contributions` when it fired, so stating its condition is a
 * restatement of an accepted fact -- never an inferred measurement.
 */

type RuleCopy = { label: string; detail: string };

export const RULE_LABEL: Record<string, RuleCopy> = {
  // Trend / moving averages
  TREND_EMA20_ABOVE_EMA50: {
    label: "Short-term trend above medium-term",
    detail: "The 20-period EMA is above the 50-period EMA.",
  },
  TREND_EMA20_BELOW_EMA50: {
    label: "Short-term trend below medium-term",
    detail: "The 20-period EMA is below the 50-period EMA.",
  },
  TREND_FULL_BULL: {
    label: "Full bullish trend stack",
    detail: "The moving averages are stacked in bullish order.",
  },
  TREND_FULL_BEAR: {
    label: "Full bearish trend stack",
    detail: "The moving averages are stacked in bearish order.",
  },
  EMA_SLOPE_BULL: {
    label: "Rising trend slope",
    detail: "The moving-average slope is rising.",
  },
  EMA_SLOPE_BEAR: {
    label: "Falling trend slope",
    detail: "The moving-average slope is falling.",
  },
  PRICE_ABOVE_EMA20: {
    label: "Price above the 20-period EMA",
    detail: "Price is trading above its 20-period moving average.",
  },
  PRICE_BELOW_EMA20: {
    label: "Price below the 20-period EMA",
    detail: "Price is trading below its 20-period moving average.",
  },
  PRICE_ABOVE_EMA50: {
    label: "Price above the 50-period EMA",
    detail: "Price is trading above its 50-period moving average.",
  },
  PRICE_BELOW_EMA50: {
    label: "Price below the 50-period EMA",
    detail: "Price is trading below its 50-period moving average.",
  },
  PRICE_ABOVE_EMA100: {
    label: "Price above the 100-period EMA",
    detail: "Price is trading above its 100-period moving average.",
  },
  PRICE_BELOW_EMA100: {
    label: "Price below the 100-period EMA",
    detail: "Price is trading below its 100-period moving average.",
  },

  // Momentum / RSI
  RSI_BULL_ZONE: {
    label: "RSI in the bullish zone",
    detail: "RSI (14) sits in the range the rules treat as bullish.",
  },
  RSI_BEAR_ZONE: {
    label: "RSI in the bearish zone",
    detail: "RSI (14) sits in the range the rules treat as bearish.",
  },
  RSI_OVERBOUGHT: {
    label: "RSI overbought",
    detail: "RSI (14) is in overbought territory, which argues for caution.",
  },
  RSI_OVERSOLD: {
    label: "RSI oversold",
    detail: "RSI (14) is in oversold territory, which argues for caution.",
  },
  RSI_LONG_EXTREME_PENALTY: {
    label: "RSI extreme against a long",
    detail: "RSI (14) is extended far enough to penalise a long setup.",
  },
  RSI_SHORT_EXTREME_PENALTY: {
    label: "RSI extreme against a short",
    detail: "RSI (14) is extended far enough to penalise a short setup.",
  },

  // Trend strength
  ADX_BULL_CONFIRM: {
    label: "Trend strength confirms the upside",
    detail: "ADX (14) is strong enough to confirm a trending move up.",
  },
  ADX_BEAR_CONFIRM: {
    label: "Trend strength confirms the downside",
    detail: "ADX (14) is strong enough to confirm a trending move down.",
  },
  ADX_BREAKOUT_CONFIRM: {
    label: "Trend strength confirms the breakout",
    detail: "ADX (14) supports the upside breakout.",
  },
  ADX_BREAKDOWN_CONFIRM: {
    label: "Trend strength confirms the breakdown",
    detail: "ADX (14) supports the downside breakdown.",
  },
  DI_BULLISH: {
    label: "Directional index bullish",
    detail: "+DI is above −DI.",
  },
  DI_BEARISH: {
    label: "Directional index bearish",
    detail: "−DI is above +DI.",
  },
  DI_BREAKOUT_CONFIRM: {
    label: "Directional index confirms the breakout",
    detail: "The directional index supports the upside breakout.",
  },
  DI_BREAKDOWN_CONFIRM: {
    label: "Directional index confirms the breakdown",
    detail: "The directional index supports the downside breakdown.",
  },

  // Structure / range
  BREAKOUT_HIGH20: {
    label: "20-bar high breakout",
    detail: "Price broke above the highest point of the last 20 bars.",
  },
  BREAKDOWN_LOW20: {
    label: "20-bar low breakdown",
    detail: "Price broke below the lowest point of the last 20 bars.",
  },
  BB_ABOVE_MIDLINE: {
    label: "Above the Bollinger midline",
    detail: "Price is above the 20-period Bollinger midline.",
  },
  BB_BELOW_MIDLINE: {
    label: "Below the Bollinger midline",
    detail: "Price is below the 20-period Bollinger midline.",
  },
  BB_HIGH_EXTREME: {
    label: "At the upper Bollinger extreme",
    detail: "Price is stretched to the upper Bollinger band.",
  },
  BB_LOW_EXTREME: {
    label: "At the lower Bollinger extreme",
    detail: "Price is stretched to the lower Bollinger band.",
  },

  // Recent returns
  RETURN_3_POSITIVE: {
    label: "Positive 3-bar return",
    detail: "The last three bars closed net positive.",
  },
  RETURN_3_NEGATIVE: {
    label: "Negative 3-bar return",
    detail: "The last three bars closed net negative.",
  },
  RETURN_12_POSITIVE: {
    label: "Positive 12-bar return",
    detail: "The last twelve bars closed net positive.",
  },
  RETURN_12_NEGATIVE: {
    label: "Negative 12-bar return",
    detail: "The last twelve bars closed net negative.",
  },
  RETURN_24H_POSITIVE: {
    label: "Positive 24-hour return",
    detail: "The equivalent 24-hour change is positive.",
  },
  RETURN_24H_NEGATIVE: {
    label: "Negative 24-hour return",
    detail: "The equivalent 24-hour change is negative.",
  },

  // Volume
  VOLUME_BREAKOUT_CONFIRM: {
    label: "Volume confirms the breakout",
    detail: "Traded volume supports the upside breakout.",
  },
  VOLUME_BREAKDOWN_CONFIRM: {
    label: "Volume confirms the breakdown",
    detail: "Traded volume supports the downside breakdown.",
  },
};

const TOKEN_LABEL: Record<string, string> = {
  EMA: "EMA",
  RSI: "RSI",
  ADX: "ADX",
  DI: "DI",
  BB: "Bollinger",
  MA20: "MA20",
  MA50: "MA50",
  BULL: "bullish",
  BEAR: "bearish",
  CONFIRM: "confirmation",
};

/**
 * A readable name for a rule this vocabulary does not know.
 *
 * The strategy set is allowed to grow, and an unknown rule must still
 * render as something a reader can parse -- never a blank row and never a
 * guessed meaning. Only the IDENTIFIER is reworded; no detail sentence is
 * invented, so an unknown rule shows its name and its score and nothing
 * more.
 */
export function humanizeRuleId(ruleId: string): string {
  const words = ruleId
    .split("_")
    .filter(Boolean)
    .map((token, index) => {
      const known = TOKEN_LABEL[token];
      if (known) return known;
      const lower = token.toLowerCase();
      return index === 0 ? lower.charAt(0).toUpperCase() + lower.slice(1) : lower;
    });
  const text = words.join(" ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

export function ruleCopy(ruleId: string): RuleCopy {
  return RULE_LABEL[ruleId] ?? { label: humanizeRuleId(ruleId), detail: "" };
}
