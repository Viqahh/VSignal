import { describe, expect, it } from "vitest";
import { decisionSupportAnalysisSchema } from "../../lib/contracts/analysis";
import { explanationHttpResponseSchema } from "../../lib/contracts/explanation";
import { chartReviewResultSchema } from "../../lib/contracts/chartReview";
import { engineErrorSchema } from "../../lib/contracts/common";
import { buildAnalysisFixture, buildAnalysisUnavailableFixture } from "../fixtures/analysis";
import { buildExplanationAvailableFixture } from "../fixtures/explanation";
import { buildChartReviewMatchFixture } from "../fixtures/chartReview";

describe("decisionSupportAnalysisSchema", () => {
  it("parses a valid fixture", () => {
    const result = decisionSupportAnalysisSchema.safeParse(buildAnalysisFixture());
    expect(result.success).toBe(true);
  });

  it("parses the UNAVAILABLE_NO_REFERENCE_ENTRY fixture", () => {
    const result = decisionSupportAnalysisSchema.safeParse(buildAnalysisUnavailableFixture());
    expect(result.success).toBe(true);
  });

  it("keeps every Decimal-valued field as a string, never a number", () => {
    const fixture = buildAnalysisFixture();
    const parsed = decisionSupportAnalysisSchema.parse(fixture);
    expect(typeof parsed.market_overview.latest_closed_candle.close).toBe("string");
    expect(typeof parsed.risk_scenario.reference_entry).toBe("string");
    expect(typeof parsed.risk_scenario.decision?.stop).toBe("string");
  });

  it("rejects a response missing a required field", () => {
    const fixture = buildAnalysisFixture();
    const broken = { ...fixture, market_overview: undefined };
    const result = decisionSupportAnalysisSchema.safeParse(broken);
    expect(result.success).toBe(false);
  });

  it("rejects a response with an unexpected extra field (strict schema)", () => {
    const fixture = buildAnalysisFixture();
    const broken = { ...fixture, unexpected_new_field: "sk-should-not-parse" };
    const result = decisionSupportAnalysisSchema.safeParse(broken);
    expect(result.success).toBe(false);
  });

  it("rejects a Decimal field sent as a number instead of a string", () => {
    const fixture = buildAnalysisFixture();
    const broken = {
      ...fixture,
      market_overview: {
        ...fixture.market_overview,
        latest_closed_candle: { ...fixture.market_overview.latest_closed_candle, close: 80380.01 },
      },
    };
    const result = decisionSupportAnalysisSchema.safeParse(broken);
    expect(result.success).toBe(false);
  });
});

describe("explanationHttpResponseSchema", () => {
  it("parses a valid AVAILABLE fixture", () => {
    const result = explanationHttpResponseSchema.safeParse(buildExplanationAvailableFixture());
    expect(result.success).toBe(true);
  });

  it("rejects a payload carrying an internal failure_detail field", () => {
    const fixture = buildExplanationAvailableFixture();
    const broken = {
      ...fixture,
      ai_explanation: { ...fixture.ai_explanation, failure_detail: "sk-leak-001" },
    };
    const result = explanationHttpResponseSchema.safeParse(broken);
    expect(result.success).toBe(false);
  });
});

describe("chartReviewResultSchema", () => {
  it("parses a valid MATCH fixture", () => {
    const result = chartReviewResultSchema.safeParse(buildChartReviewMatchFixture());
    expect(result.success).toBe(true);
  });

  it("rejects an unknown failure_detail value", () => {
    const fixture = buildChartReviewMatchFixture();
    const broken = { ...fixture, failure_detail: "sk-arbitrary-detail" };
    const result = chartReviewResultSchema.safeParse(broken);
    expect(result.success).toBe(false);
  });
});

describe("engineErrorSchema", () => {
  it("parses the stable engine error shape", () => {
    const result = engineErrorSchema.safeParse({
      detail: { code: "UNSUPPORTED_SYMBOL", message: "unsupported symbol" },
    });
    expect(result.success).toBe(true);
  });

  it("rejects a malformed error body", () => {
    const result = engineErrorSchema.safeParse({ error: "not the accepted shape" });
    expect(result.success).toBe(false);
  });
});
