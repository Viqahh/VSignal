import type { ChartReviewResult } from "../../lib/contracts/chartReview";

const SNAPSHOT = {
  symbol: "BTCUSDT",
  timeframe: "H1",
  latest_closed_candle_open_time: "2026-09-20T06:00:00Z",
  latest_close: "80380.01000000",
  market_data_provider: "BINANCE",
  market_data_as_of: "2026-09-20T07:00:05Z",
  feature_version: "features-v0.1",
  strategy_version: "trend-baseline-v0.1",
  technical_bias: "BUY",
  atr14: 320.5,
};

const PROVENANCE = {
  context_version: "chart-review-context-v0.1",
  contract_version: "chart-review-v0.1",
  prompt_version: "chart-review-prompt-v0.1",
  schema_version: "chart-reading-schema-v0.1",
  reconciliation_version: "chart-reconciliation-v0.1",
  symbol: "BTCUSDT",
  timeframe: "H1",
  analysis_open_time: "2026-09-20T06:00:00Z",
  market_data_as_of: "2026-09-20T07:00:05Z",
  image_digest: "abc123def456",
};

export function buildChartReviewMatchFixture(): ChartReviewResult {
  return {
    status: "AVAILABLE",
    provenance: PROVENANCE,
    authoritative_market_snapshot: SNAPSHOT,
    classification: "MATCH",
    warnings: [],
    ai_chart_reading: {
      reading: {
        readable: true,
        visible_symbol: { value: "BTCUSDT", source: "IMAGE_EXTRACTION", authoritative: false },
        visible_timeframe: { value: "H1", source: "IMAGE_EXTRACTION", authoritative: false },
        visible_timestamp: {
          value: "2026-09-20T06:00:00Z",
          source: "IMAGE_EXTRACTION",
          authoritative: false,
        },
        visible_current_price: {
          value: "80380.01000000",
          source: "IMAGE_EXTRACTION",
          authoritative: false,
        },
        visible_price_levels: [],
        trend_structure: { value: "Uptrend", source: "IMAGE_EXTRACTION", authoritative: false },
        support_candidates: [],
        resistance_candidates: [],
        visible_indicators: [],
        annotations: [],
        limitations: [],
        // A v0.1-shaped reading: parsing a stored pre-A2C artifact
        // through `chartReadingSchema` yields exactly these empty
        // collections, so the fixture matches the post-parse type.
        // `tests/unit/chartReviewInterpretation.test.ts` pins the raw
        // key-absent JSON separately.
        market_structure: null,
        level_zones: [],
        indicator_readings: [],
        conditional_scenarios: [],
      },
      provider: "GEMINI",
      model: "gemini-3.8-flash",
      image_digest: "abc123def456",
      schema_version: "chart-reading-schema-v0.1",
      prompt_version: "chart-review-prompt-v0.1",
    },
    failure_detail: null,
  };
}

export function buildChartReviewSymbolMismatchFixture(): ChartReviewResult {
  const match = buildChartReviewMatchFixture();
  return {
    ...match,
    classification: "SYMBOL_MISMATCH",
    // The engine's own stable warning code, which is what the BFF
    // actually forwards -- not a prose paraphrase of it.
    warnings: ["CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET"],
    ai_chart_reading: {
      ...match.ai_chart_reading!,
      reading: {
        ...match.ai_chart_reading!.reading,
        visible_symbol: { value: "ETHUSDT", source: "IMAGE_EXTRACTION", authoritative: false },
      },
    },
  };
}

/**
 * The reported Chart Review outcome: the AI returned a readable chart
 * reading, but no usable UTC timestamp with it, so reconciliation cannot
 * run at all. `visible_timestamp` is `null` -- which says only that no
 * usable value came back, not what the screenshot contained -- and the
 * engine names the absent element alongside the generic
 * incomplete-context warning.
 */
export function buildChartReviewMissingTimestampFixture(): ChartReviewResult {
  const match = buildChartReviewMatchFixture();
  return {
    ...match,
    classification: "MISSING_CONTEXT",
    warnings: ["CHART_CONTEXT_INCOMPLETE", "CHART_TIMESTAMP_NOT_VISIBLE"],
    ai_chart_reading: {
      ...match.ai_chart_reading!,
      reading: {
        ...match.ai_chart_reading!.reading,
        visible_timestamp: null,
      },
    },
  };
}

/**
 * D96 (Finding 2): every accepted `ChartReading` image-derived field
 * populated non-empty, so a test can prove the UI renders the complete
 * accepted extraction surface -- not just the subset that happened to be
 * wired up before the external review.
 */
export function buildChartReviewFullExtractionFixture(): ChartReviewResult {
  const match = buildChartReviewMatchFixture();
  return {
    ...match,
    ai_chart_reading: {
      ...match.ai_chart_reading!,
      reading: {
        ...match.ai_chart_reading!.reading,
        visible_price_levels: [
          { value: "81000.00000000", source: "IMAGE_EXTRACTION", authoritative: false },
          { value: "79500.00000000", source: "IMAGE_EXTRACTION", authoritative: false },
        ],
        support_candidates: [
          { value: "79200.00000000", source: "IMAGE_EXTRACTION", authoritative: false },
        ],
        resistance_candidates: [
          { value: "80900.00000000", source: "IMAGE_EXTRACTION", authoritative: false },
        ],
        visible_indicators: [
          { value: "RSI(14) = 58", source: "IMAGE_EXTRACTION", authoritative: false },
          { value: "EMA(20) crossing above EMA(50)", source: "IMAGE_EXTRACTION", authoritative: false },
        ],
        annotations: [
          { value: "An upward trend line is visible from the start of the session", source: "IMAGE_EXTRACTION", authoritative: false },
        ],
        limitations: ["Some price labels are obscured by the cursor in the screenshot."],
      },
    },
  };
}

export function buildChartReviewUnavailableFixture(): ChartReviewResult {
  return {
    status: "UNAVAILABLE",
    provenance: PROVENANCE,
    authoritative_market_snapshot: SNAPSHOT,
    classification: null,
    warnings: [],
    ai_chart_reading: null,
    failure_detail: null,
  };
}

/**
 * UAT Case B: a readable XAUUSD/H1 chart whose visible time is genuinely
 * older than the authoritative candle. With the display-alias extension
 * the symbol now resolves, so `STALE_CHART` is the classification rather
 * than being masked by `SYMBOL_MISMATCH`.
 */
export function buildChartReviewStaleFixture(): ChartReviewResult {
  const match = buildChartReviewMatchFixture();
  return {
    ...match,
    classification: "STALE_CHART",
    warnings: ["CHART_APPEARS_STALE"],
    ai_chart_reading: {
      ...match.ai_chart_reading!,
      reading: {
        ...match.ai_chart_reading!.reading,
        visible_symbol: {
          value: "Gold Spot / U.S. Dollar",
          source: "IMAGE_EXTRACTION",
          authoritative: false,
        },
      },
    },
  };
}

/**
 * The accepted A2A shape that proves a `MATCH` is not always a full
 * verification: the reading carries no `visible_current_price`, only
 * support/resistance levels, so `reconcile()` returns `MATCH` with **no
 * warning at all** rather than manufacturing one (engine
 * `test_support_resistance_alone_never_causes_conflict`).
 *
 * On classification and warnings alone this is indistinguishable from a
 * chart whose price was compared and agreed.
 */
export function buildChartReviewPriceLevelsOnlyFixture(): ChartReviewResult {
  const match = buildChartReviewMatchFixture();
  return {
    ...match,
    classification: "MATCH",
    warnings: [],
    ai_chart_reading: {
      ...match.ai_chart_reading!,
      reading: {
        ...match.ai_chart_reading!.reading,
        visible_current_price: null,
        support_candidates: [
          { value: "79000.00000000", source: "IMAGE_EXTRACTION", authoritative: false },
        ],
        resistance_candidates: [
          { value: "82000.00000000", source: "IMAGE_EXTRACTION", authoritative: false },
        ],
      },
    },
  };
}

/**
 * A2C: the same MATCH result carrying a full `chart-reading-schema-v0.2`
 * interpretation -- every block populated, so a UI test can assert each
 * section renders and that nothing numeric/predictive appears.
 */
export function buildChartReviewInterpretationFixture(): ChartReviewResult {
  const match = buildChartReviewMatchFixture();
  const reading = match.ai_chart_reading!.reading;
  return {
    ...match,
    provenance: {
      ...PROVENANCE,
      contract_version: "chart-review-v0.2",
      prompt_version: "chart-review-prompt-v0.2",
      schema_version: "chart-reading-schema-v0.2",
    },
    ai_chart_reading: {
      ...match.ai_chart_reading!,
      schema_version: "chart-reading-schema-v0.2",
      prompt_version: "chart-review-prompt-v0.2",
      reading: {
        ...reading,
        market_structure: {
          value: {
            trend_direction: "UPTREND",
            swing_sequence: ["HIGHER_LOW", "HIGHER_HIGH"],
            phase: "BREAKOUT",
            momentum: "EXPANDING",
            evidence: ["two rising swing lows left of centre"],
          },
          source: "IMAGE_EXTRACTION",
          authoritative: false,
        },
        level_zones: [
          {
            value: {
              kind: "SUPPORT",
              lower: "79800.00000000",
              upper: "80010.00000000",
              evidence: ["horizontal line drawn across two prior lows"],
              interactions: ["RETEST"],
              invalidation: "a candle close below the zone",
            },
            source: "IMAGE_EXTRACTION",
            authoritative: false,
          },
        ],
        indicator_readings: [
          {
            value: { name: "RSI(14)", reading: "58", interpretation: "above the midline" },
            source: "IMAGE_EXTRACTION",
            authoritative: false,
          },
          {
            value: { name: "MACD", reading: null, interpretation: null },
            source: "IMAGE_EXTRACTION",
            authoritative: false,
          },
        ],
        conditional_scenarios: [
          {
            value: {
              bias: "BULLISH",
              evidence: ["price holding above the drawn support"],
              trigger: "a break above the marked swing high",
              confirmation: "a close above it on the next candle",
              invalidation: "a close back under the support zone",
            },
            source: "IMAGE_EXTRACTION",
            authoritative: false,
          },
          {
            value: {
              bias: "BEARISH",
              evidence: ["the support zone has already been retested twice"],
              trigger: "a close below the support zone",
              confirmation: null,
              invalidation: "a reclaim of the zone from below",
            },
            source: "IMAGE_EXTRACTION",
            authoritative: false,
          },
        ],
      },
    },
  };
}
