/**
 * A2C -- web contract behaviour for `chart-reading-schema-v0.2`.
 *
 * The runtime half of the compatibility promise: a Chart Review artifact
 * stored before A2C has no interpretation keys at all, and it must still
 * parse and replay. The typed fixtures cover the post-parse shape; this
 * file covers the raw JSON that is actually on disk.
 */

import { describe, expect, it } from "vitest";
import {
  chartReadingSchema,
  chartReviewResultSchema,
  conditionalScenarioReadingSchema,
  levelZoneReadingSchema,
  marketStructureReadingSchema,
} from "../../lib/contracts/chartReview";
import {
  buildChartReviewInterpretationFixture,
  buildChartReviewMatchFixture,
} from "../fixtures/chartReview";

/** The literal v0.1 wire shape -- no interpretation keys present. */
const V0_1_READING = {
  readable: true,
  visible_symbol: { value: "BTCUSDT", source: "IMAGE_EXTRACTION", authoritative: false },
  visible_timeframe: { value: "H1", source: "IMAGE_EXTRACTION", authoritative: false },
  visible_timestamp: null,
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
};

describe("v0.1 compatibility", () => {
  it("parses a stored v0.1 reading with no interpretation keys", () => {
    const reading = chartReadingSchema.parse(V0_1_READING);
    expect(reading.market_structure ?? null).toBeNull();
    expect(reading.level_zones).toEqual([]);
    expect(reading.indicator_readings).toEqual([]);
    expect(reading.conditional_scenarios).toEqual([]);
  });

  it("replays a whole v0.1 ChartReviewResult artifact", () => {
    const stored = JSON.parse(JSON.stringify(buildChartReviewMatchFixture()));
    delete stored.ai_chart_reading.reading.market_structure;
    delete stored.ai_chart_reading.reading.level_zones;
    delete stored.ai_chart_reading.reading.indicator_readings;
    delete stored.ai_chart_reading.reading.conditional_scenarios;

    const result = chartReviewResultSchema.parse(stored);
    expect(result.classification).toBe("MATCH");
    expect(result.ai_chart_reading?.reading.level_zones).toEqual([]);
  });
});

describe("v0.2 interpretation", () => {
  it("parses a full interpretation artifact", () => {
    const result = chartReviewResultSchema.parse(
      JSON.parse(JSON.stringify(buildChartReviewInterpretationFixture())),
    );
    const reading = result.ai_chart_reading!.reading;
    expect(reading.market_structure?.value.trend_direction).toBe("UPTREND");
    expect(reading.level_zones).toHaveLength(1);
    expect(reading.conditional_scenarios.map((s) => s.value.bias)).toEqual([
      "BULLISH",
      "BEARISH",
    ]);
  });

  it("keeps every interpretation block non-authoritative", () => {
    const reading = buildChartReviewInterpretationFixture().ai_chart_reading!.reading;
    const blocks = [
      reading.market_structure!,
      ...reading.level_zones,
      ...reading.indicator_readings,
      ...reading.conditional_scenarios,
    ];
    for (const block of blocks) {
      expect(block.source).toBe("IMAGE_EXTRACTION");
      expect(block.authoritative).toBe(false);
    }
  });

  it("rejects an interpretation block claiming to be authoritative", () => {
    const stored = JSON.parse(JSON.stringify(buildChartReviewInterpretationFixture()));
    stored.ai_chart_reading.reading.market_structure.authoritative = true;
    expect(() => chartReviewResultSchema.parse(stored)).toThrow();
  });

  it("rejects a smuggled likelihood field on any block", () => {
    expect(() =>
      marketStructureReadingSchema.parse({
        trend_direction: "UPTREND",
        swing_sequence: [],
        phase: null,
        momentum: null,
        evidence: ["x"],
        confidence: 0.9,
      }),
    ).toThrow();
    expect(() =>
      levelZoneReadingSchema.parse({
        kind: "SUPPORT",
        lower: "1.0",
        upper: null,
        evidence: ["x"],
        interactions: [],
        invalidation: null,
        probability: 0.5,
      }),
    ).toThrow();
    expect(() =>
      conditionalScenarioReadingSchema.parse({
        bias: "BULLISH",
        evidence: ["x"],
        trigger: "t",
        confirmation: null,
        invalidation: "i",
        win_rate: "60%",
      }),
    ).toThrow();
  });

  it("rejects an unknown enum member rather than rendering it raw", () => {
    expect(() =>
      marketStructureReadingSchema.parse({
        trend_direction: "STRONG_BUY",
        swing_sequence: [],
        phase: null,
        momentum: null,
        evidence: ["x"],
      }),
    ).toThrow();
  });
});
