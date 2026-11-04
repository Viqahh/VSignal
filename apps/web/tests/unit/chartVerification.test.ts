import { describe, expect, it } from "vitest";
import { chartVerificationStatus, visibleChartWarnings } from "../../lib/product/copy";
import { chartReviewResultSchema } from "../../lib/contracts/chartReview";
import {
  buildChartReviewMatchFixture,
  buildChartReviewMissingTimestampFixture,
} from "../fixtures/chartReview";

describe("chartVerificationStatus", () => {
  it("verifies only a MATCH whose checks all ran", () => {
    const status = chartVerificationStatus("MATCH", [], true);
    expect(status.verified).toBe(true);
    expect(status.label).toBe("Verified");
  });

  it("never calls a MATCH verified when the chart showed no current price", () => {
    // The accepted A2A behaviour: a reading carrying only support and
    // resistance levels yields MATCH with NO warning at all, because
    // `reconcile()` refuses to manufacture one. On warnings alone this is
    // indistinguishable from a fully checked chart, so a price-unevaluated
    // chart would have been declared fully verified.
    const status = chartVerificationStatus("MATCH", [], false);
    expect(status.verified).toBe(false);
    expect(status.label).toBe("Partially Verified");
    expect(status.detail).toMatch(/no current price/);
    expect(status.detail).toMatch(/no price comparison was made/);
  });

  it("qualifies every successful label as resting on an AI-reported time", () => {
    // The timestamp is the AI's reading, not an attested chart timezone;
    // a success label must not imply the source was proven.
    for (const priceCompared of [true, false]) {
      const { detail } = chartVerificationStatus("MATCH", [], priceCompared);
      expect(detail).toMatch(/AI-reported UTC time/);
      expect(detail).toMatch(/not an independently attested chart timezone/);
    }
  });

  it("never calls a MATCH verified when the price comparison was skipped", () => {
    // The A2A contract is explicit that `CHART_PRICE_COMPARISON_UNAVAILABLE`
    // means a check did not run. Rendering that as a full verification
    // would overstate the evidence.
    const status = chartVerificationStatus("MATCH", ["CHART_PRICE_COMPARISON_UNAVAILABLE"], true);
    expect(status.verified).toBe(false);
    expect(status.label).toBe("Partially Verified");
  });

  it.each([
    "MISSING_CONTEXT",
    "SYMBOL_MISMATCH",
    "TIMEFRAME_MISMATCH",
    "STALE_CHART",
    "DATA_CONFLICT",
    "UNREADABLE_CHART",
  ] as const)("reports %s as not verified", (classification) => {
    const status = chartVerificationStatus(classification, [], true);
    expect(status.verified).toBe(false);
    expect(status.label).toBe("Not Verified");
  });

  it("says a missing timestamp verified nothing either way", () => {
    // UAT Case A: the visual analysis is still useful, so the copy must
    // not read as a failed upload.
    const { detail } = chartVerificationStatus(
      "MISSING_CONTEXT",
      ["CHART_CONTEXT_INCOMPLETE", "CHART_TIMESTAMP_NOT_VISIBLE"],
      false,
    );
    expect(detail).toMatch(/nothing could be verified either way/);
    expect(detail).toMatch(/visual analysis above still stands/);
  });

  it("presents a genuinely old chart as old, not as an upload failure", () => {
    // UAT Case B: a valid XAUUSD chart of an earlier period.
    const { detail } = chartVerificationStatus("STALE_CHART", ["CHART_APPEARS_STALE"], true);
    expect(detail).toMatch(/valid view of an earlier period/);
    expect(detail).toMatch(/not an upload problem/);
    expect(detail).not.toMatch(/unreadable|clearer image|try again/i);
  });

  it("never states a trading decision", () => {
    const classifications = [
      "MATCH",
      "MISSING_CONTEXT",
      "SYMBOL_MISMATCH",
      "TIMEFRAME_MISMATCH",
      "STALE_CHART",
      "DATA_CONFLICT",
      "UNREADABLE_CHART",
    ] as const;
    for (const classification of classifications) {
      const { label, detail } = chartVerificationStatus(classification, [], true);
      expect(`${label} ${detail}`).not.toMatch(/\b(buy|sell|long|short|entry|take profit)\b/i);
    }
  });
});

describe("visibleChartWarnings", () => {
  it("drops the one warning the classification already states", () => {
    expect(
      visibleChartWarnings("STALE_CHART", ["CHART_APPEARS_STALE"]),
    ).toEqual([]);
  });

  it("keeps every other warning, in engine order", () => {
    expect(
      visibleChartWarnings("STALE_CHART", [
        "CHART_APPEARS_STALE",
        "CHART_PRICE_COMPARISON_UNAVAILABLE",
      ]),
    ).toEqual(["CHART_PRICE_COMPARISON_UNAVAILABLE"]);
  });

  it("drops the generic lead-in only when a specific element is named", () => {
    expect(
      visibleChartWarnings("MISSING_CONTEXT", [
        "CHART_CONTEXT_INCOMPLETE",
        "CHART_TIMESTAMP_NOT_VISIBLE",
      ]),
    ).toEqual(["CHART_TIMESTAMP_NOT_VISIBLE"]);
  });

  it("keeps a legacy artifact's generic warning when it stands alone", () => {
    // A5 History replays persisted results through this same UI. An
    // artifact captured before the per-element codes existed carries only
    // the generic code; suppressing it would leave an empty explanation.
    expect(visibleChartWarnings("MISSING_CONTEXT", ["CHART_CONTEXT_INCOMPLETE"])).toEqual([
      "CHART_CONTEXT_INCOMPLETE",
    ]);
  });

  it("keeps an unrecognised future warning", () => {
    expect(visibleChartWarnings("MATCH", ["CHART_SOMETHING_NEW"])).toEqual([
      "CHART_SOMETHING_NEW",
    ]);
  });

  it("handles a result with no classification", () => {
    expect(visibleChartWarnings(null, ["CHART_APPEARS_STALE"])).toEqual(["CHART_APPEARS_STALE"]);
  });
});

describe("historical compatibility", () => {
  it("still parses an artifact stamped with the previous reconciliation version", () => {
    // The fixtures deliberately carry `chart-reconciliation-v0.1`: a
    // persisted A5 artifact from before the display-alias extension must
    // keep replaying.
    for (const fixture of [
      buildChartReviewMatchFixture(),
      buildChartReviewMissingTimestampFixture(),
    ]) {
      expect(fixture.provenance.reconciliation_version).toBe("chart-reconciliation-v0.1");
      expect(() => chartReviewResultSchema.parse(fixture)).not.toThrow();
    }
  });
});
