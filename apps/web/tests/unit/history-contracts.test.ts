import { describe, expect, it } from "vitest";
import {
  historyEntryDetailSchema,
  historyEntrySummarySchema,
  historyListResponseSchema,
  historyNoteRevisionSchema,
} from "../../lib/contracts/history";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildExplanationAvailableFixture } from "../fixtures/explanation";
import { buildChartReviewMatchFixture } from "../fixtures/chartReview";

const SUMMARY_FIXTURE = {
  id: "11111111-1111-1111-1111-111111111111",
  artifact_type: "ANALYSIS" as const,
  symbol: "BTCUSDT",
  timeframe: "H1",
  technical_bias: "BUY",
  market_data_as_of: "2026-09-20T07:00:05Z",
  saved_at: "2026-09-20T07:05:00Z",
  artifact_status: null,
  risk_status: "UNAVAILABLE_NO_REFERENCE_ENTRY",
  reconciliation_classification: null,
  feature_version: "features-v0.1",
  strategy_version: "trend-baseline-v0.1",
  risk_version: "risk-v0.1",
};

describe("historyEntrySummarySchema", () => {
  it("parses a valid summary", () => {
    expect(historyEntrySummarySchema.safeParse(SUMMARY_FIXTURE).success).toBe(true);
  });

  it("rejects an unexpected extra field (strict)", () => {
    const broken = { ...SUMMARY_FIXTURE, owner_key: "should-not-be-here" };
    expect(historyEntrySummarySchema.safeParse(broken).success).toBe(false);
  });

  it("rejects a missing required field", () => {
    const broken: Partial<typeof SUMMARY_FIXTURE> = { ...SUMMARY_FIXTURE };
    delete broken.symbol;
    expect(historyEntrySummarySchema.safeParse(broken).success).toBe(false);
  });
});

describe("historyListResponseSchema", () => {
  it("parses an empty list with a null cursor", () => {
    const result = historyListResponseSchema.safeParse({ items: [], next_cursor: null });
    expect(result.success).toBe(true);
  });

  it("parses a populated list with a cursor string", () => {
    const result = historyListResponseSchema.safeParse({
      items: [SUMMARY_FIXTURE],
      next_cursor: "opaque-cursor-value",
    });
    expect(result.success).toBe(true);
  });

  it("rejects a malformed item in the list", () => {
    const result = historyListResponseSchema.safeParse({
      items: [{ ...SUMMARY_FIXTURE, artifact_type: "NOT_A_TYPE" }],
      next_cursor: null,
    });
    expect(result.success).toBe(false);
  });
});

describe("historyEntryDetailSchema — artifact discriminated union", () => {
  it("parses an ANALYSIS entry against the exact accepted Analysis contract", () => {
    const result = historyEntryDetailSchema.safeParse({
      id: "11111111-1111-1111-1111-111111111111",
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildAnalysisFixture(),
      latest_note: null,
    });
    expect(result.success).toBe(true);
    if (result.success && result.data.artifact_type === "ANALYSIS") {
      const artifact = result.data.artifact as import("../../lib/contracts/analysis").DecisionSupportAnalysis;
      expect(artifact.market_overview.symbol).toBe("BTCUSDT");
    }
  });

  it("parses an EXPLANATION entry against the exact accepted Explanation contract", () => {
    const result = historyEntryDetailSchema.safeParse({
      id: "11111111-1111-1111-1111-111111111112",
      artifact_type: "EXPLANATION",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildExplanationAvailableFixture(),
      latest_note: null,
    });
    expect(result.success).toBe(true);
  });

  it("parses a CHART_REVIEW entry against the exact accepted Chart Review contract", () => {
    const result = historyEntryDetailSchema.safeParse({
      id: "11111111-1111-1111-1111-111111111113",
      artifact_type: "CHART_REVIEW",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildChartReviewMatchFixture(),
      latest_note: null,
    });
    expect(result.success).toBe(true);
  });

  it("rejects an ANALYSIS artifact_type paired with an EXPLANATION-shaped artifact", () => {
    const result = historyEntryDetailSchema.safeParse({
      id: "11111111-1111-1111-1111-111111111114",
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildExplanationAvailableFixture(),
      latest_note: null,
    });
    expect(result.success).toBe(false);
  });

  it("parses with a non-null latest_note", () => {
    const result = historyEntryDetailSchema.safeParse({
      id: "11111111-1111-1111-1111-111111111115",
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildAnalysisFixture(),
      latest_note: { revision: 2, note_text: "hello", created_at: "2026-09-20T07:06:00Z" },
    });
    expect(result.success).toBe(true);
  });

  it("rejects an unexpected extra top-level field (strict)", () => {
    const result = historyEntryDetailSchema.safeParse({
      id: "11111111-1111-1111-1111-111111111116",
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildAnalysisFixture(),
      latest_note: null,
      owner_key: "should-not-be-here",
    });
    expect(result.success).toBe(false);
  });
});

describe("historyNoteRevisionSchema", () => {
  it("parses a valid revision", () => {
    const result = historyNoteRevisionSchema.safeParse({
      revision: 1,
      note_text: "a plain-text note",
      created_at: "2026-09-20T07:06:00Z",
    });
    expect(result.success).toBe(true);
  });

  it("rejects revision 0 (must be >= 1)", () => {
    const result = historyNoteRevisionSchema.safeParse({
      revision: 0,
      note_text: "x",
      created_at: "2026-09-20T07:06:00Z",
    });
    expect(result.success).toBe(false);
  });
});
