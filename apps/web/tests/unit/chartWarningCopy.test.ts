/**
 * Chart Review warnings are rendered to end users, so every code the
 * engine can emit needs English copy. They used to be printed raw: the
 * reported outcome literally showed "CHART_CONTEXT_INCOMPLETE", which
 * names no missing element and suggests no next step.
 *
 * The code list is read from the engine's own reconciliation module, so
 * a new warning cannot reach the UI as a bare identifier unnoticed.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { RECONCILIATION_COPY, chartWarningCopy } from "../../lib/product/copy";

/** Every `CHART_*` warning constant the engine declares. */
function engineWarningCodes(): string[] {
  const source = readFileSync(
    join(__dirname, "../../../../services/engine/app/chart_review/reconciliation.py"),
    "utf8",
  );
  const codes = [...source.matchAll(/^(CHART_[A-Z0-9_]+) = "\1"$/gm)].map((match) => match[1]);
  if (codes.length === 0) throw new Error("parsed no warning codes from the engine source");
  return codes;
}

describe("chart review warning copy", () => {
  it("has copy for every warning the engine can emit", () => {
    const uncovered = engineWarningCodes().filter((code) => chartWarningCopy(code) === code);
    expect(uncovered).toEqual([]);
  });

  it("explains the reported missing-timestamp case actionably", () => {
    const copy = chartWarningCopy("CHART_TIMESTAMP_NOT_VISIBLE");
    expect(copy).not.toBe("CHART_TIMESTAMP_NOT_VISIBLE");
    // It must say what to include and why the time is not inferred,
    // since that is the whole reason the outcome is unreconcilable.
    expect(copy).toMatch(/timezone/i);
    expect(copy).toMatch(/time axis/i);
    expect(copy).toMatch(/never guessed/i);
  });

  it("never claims the screenshot lacked what the AI did not return", () => {
    /**
     * An absent field proves only that no usable value came back. The
     * upload is not retained, so the UI cannot know whether the AI
     * missed a value that was on the chart -- and must not imply it does.
     * The timestamp copy has to name both possibilities outright.
     */
    const missingElementCodes = [
      "CHART_CONTEXT_INCOMPLETE",
      "CHART_SYMBOL_NOT_VISIBLE",
      "CHART_TIMEFRAME_NOT_VISIBLE",
      "CHART_TIMESTAMP_NOT_VISIBLE",
      "CHART_PRICE_CONTEXT_NOT_VISIBLE",
    ];
    for (const code of missingElementCodes) {
      const copy = chartWarningCopy(code);
      // No assertion about what the image did or did not contain.
      expect(copy).not.toMatch(/\b(was|were) (not )?readable on the chart\b/i);
      expect(copy).not.toMatch(/the (screenshot|chart) did not (show|contain)/i);
      expect(copy).not.toMatch(/\bno (symbol|timeframe|timestamp|price)\b/i);
      // It is about what came back, and it says what to do next.
      expect(copy).toMatch(/\bAI\b/);
    }

    const timestamp = chartWarningCopy("CHART_TIMESTAMP_NOT_VISIBLE");
    expect(timestamp).toMatch(/may have missed/i);
    expect(timestamp).toMatch(/may have been unclear/i);
  });

  it("still covers a persisted artifact that carries only the generic warning", () => {
    /**
     * Backward compatibility: A5 History artifacts signed before the
     * per-field warnings existed replay through this same map.
     */
    const copy = chartWarningCopy("CHART_CONTEXT_INCOMPLETE");
    expect(copy).not.toBe("CHART_CONTEXT_INCOMPLETE");
    expect(copy).not.toBe("Chart Context Incomplete");
  });

  it("never renders a raw engine code, even for an unknown future one", () => {
    expect(chartWarningCopy("CHART_SOMETHING_NEW")).toBe("Chart Something New");
  });

  it("points the user at the warnings from the MISSING_CONTEXT summary", () => {
    expect(RECONCILIATION_COPY.MISSING_CONTEXT).toMatch(/warnings below/i);
  });
});
