/**
 * A2C -- the rendered Chart Review hierarchy.
 *
 * What is asserted, in order of importance: the seven accepted sections
 * appear in the accepted order; a section with no data does not render
 * at all (rather than rendering an empty card or a claim of absence);
 * interpretation still renders when verification fails closed; and no
 * probability, win rate or trade instruction reaches the page.
 */

import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { ChartReviewResultView } from "../../components/chart-review/ChartReviewResultView";
import {
  buildChartReviewInterpretationFixture,
  buildChartReviewMatchFixture,
  buildChartReviewMissingTimestampFixture,
} from "../fixtures/chartReview";

afterEach(cleanup);

const SECTION_ORDER = [
  "Visual Analysis Summary",
  "Market Structure",
  "Support & Resistance",
  "Visible Indicators",
  "Bullish / Bearish Scenarios",
  "Verified Reconciliation",
  "Advanced Evidence & Limitations",
];

describe("section hierarchy", () => {
  it("renders the seven accepted sections in the accepted order", () => {
    render(<ChartReviewResultView result={buildChartReviewInterpretationFixture()} />);
    const headings = screen
      .getAllByRole("heading", { level: 2 })
      .map((node) => node.textContent?.trim());
    const summary = screen.getByText("Advanced Evidence & Limitations");
    expect(summary).toBeTruthy();
    expect(headings).toEqual(SECTION_ORDER.slice(0, 6));
  });

  it("omits interpretation sections entirely for a v0.1 reading", () => {
    render(<ChartReviewResultView result={buildChartReviewMatchFixture()} />);
    expect(screen.queryByRole("heading", { name: "Market Structure" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Support & Resistance" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Visible Indicators" })).toBeNull();
    expect(screen.queryByRole("heading", { name: "Bullish / Bearish Scenarios" })).toBeNull();
    // Absence is stated once, honestly, without inventing a finding.
    expect(
      screen.getByText(/returned no structured interpretation/i),
    ).toBeTruthy();
  });
});

describe("grounded rendering", () => {
  it("shows structure, swings, zone bounds and interactions", () => {
    render(<ChartReviewResultView result={buildChartReviewInterpretationFixture()} />);
    // Twice: the v0.1 free-text `trend_structure` in the summary, and the
    // v0.2 structured trend label in Market Structure. Both are the
    // provider's words; neither is derived from the other.
    expect(screen.getAllByText("Uptrend")).toHaveLength(2);
    expect(screen.getByText("Breaking Out")).toBeTruthy();
    expect(screen.getByText("Expanding")).toBeTruthy();
    expect(screen.getByText("Higher Low")).toBeTruthy();
    expect(screen.getByText("Higher High")).toBeTruthy();
    expect(screen.getByText("Support")).toBeTruthy();
    expect(screen.getByText("Retested")).toBeTruthy();
    expect(screen.getByText(/two rising swing lows/i)).toBeTruthy();
    // The evidence is labelled as the AI's own statement, and the page
    // says plainly that VSignal does not check whether it is correct.
    expect(screen.getByText("What The AI Says It Saw")).toBeTruthy();
    expect(screen.getByText(/checks that\s+it gave a reason, not that the reason is correct/i)).toBeTruthy();
  });

  it("labels an unreadable indicator value Not Visible instead of inferring one", () => {
    render(<ChartReviewResultView result={buildChartReviewInterpretationFixture()} />);
    expect(screen.getByText("MACD")).toBeTruthy();
    expect(screen.getByText("Not Visible")).toBeTruthy();
  });

  it("frames scenarios as conditional, with trigger and invalidation", () => {
    render(<ChartReviewResultView result={buildChartReviewInterpretationFixture()} />);
    expect(screen.getByText(/conditional descriptions for study, not trade signals/i)).toBeTruthy();
    expect(screen.getByText("If Price Rises")).toBeTruthy();
    expect(screen.getByText("If Price Falls")).toBeTruthy();
    expect(screen.getAllByText("Would Activate If")).toHaveLength(2);
    expect(screen.getAllByText("Would Be Invalidated If")).toHaveLength(2);
  });
});

describe("fail-closed verification", () => {
  it("renders interpretation while reconciliation stays Not Verified", () => {
    const missing = buildChartReviewMissingTimestampFixture();
    const interpreted = buildChartReviewInterpretationFixture();
    const result = {
      ...missing,
      ai_chart_reading: {
        ...missing.ai_chart_reading!,
        reading: {
          ...missing.ai_chart_reading!.reading,
          market_structure: interpreted.ai_chart_reading!.reading.market_structure,
        },
      },
    };
    render(<ChartReviewResultView result={result} />);
    expect(screen.getByRole("heading", { name: "Market Structure" })).toBeTruthy();
    expect(screen.getByText("Not Verified")).toBeTruthy();
    expect(screen.getByText(/not verified against\s+market data/i)).toBeTruthy();
  });
});

describe("no likelihood, no recommendation", () => {
  it("renders no probability, win rate, or execution instruction", () => {
    const { container } = render(
      <ChartReviewResultView result={buildChartReviewInterpretationFixture()} />,
    );
    const text = container.textContent ?? "";
    for (const banned of [
      /\bwin rate\b/i,
      /\bprobability\b/i,
      /\bconfidence\b/i,
      /\bexpectancy\b/i,
      /\d+\s*%\s*(chance|probability)/i,
      /\bplace (a|the) (buy|sell|order|trade)\b/i,
      /\bentry price\b/i,
      /\bstop loss\b/i,
      /\btake profit\b/i,
    ]) {
      expect(text).not.toMatch(banned);
    }
  });

  it("keeps Technical Bias identified as the only decision source", () => {
    render(<ChartReviewResultView result={buildChartReviewInterpretationFixture()} />);
    expect(screen.getByText("Technical Bias (Decides)")).toBeTruthy();
  });
});
