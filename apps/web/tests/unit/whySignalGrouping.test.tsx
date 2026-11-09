import { afterEach, describe, expect, it } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { WhySignal, type EvidenceItem } from "../../components/analysis/WhySignal";

/**
 * Grouping must follow the DECISION, not the raw sign.
 *
 * On a SELL the decision is bearish, so a negative (bearish) contribution
 * is what argues FOR it. Grouping by sign alone told a short seller that
 * every bearish rule "argues against" their trade and that a long-side
 * penalty "supports this direction" -- precisely backwards.
 */
const ITEMS: EvidenceItem[] = [
  { id: "TREND_FULL_BEAR", score: -3, label: "Full bearish trend stack" },
  { id: "RSI_SHORT_EXTREME_PENALTY", score: 1, label: "RSI extreme against a short" },
  { id: "BB_ABOVE_MIDLINE", score: 0, label: "Price at the band midline" },
];

afterEach(cleanup);

function labelsIn(testId: string): string[] {
  return within(screen.getByTestId(testId))
    .getAllByRole("listitem")
    .map((node) => node.textContent ?? "");
}

describe("WhySignal groups evidence by agreement with the decision", () => {
  it("SELL: the bearish rule supports it and the long-side penalty opposes it", () => {
    render(<WhySignal items={ITEMS} outcome="SELL" emptyNote="none" />);

    expect(labelsIn("why-signal-supporting").join()).toContain(
      "Full bearish trend stack",
    );
    expect(labelsIn("why-signal-opposing").join()).toContain(
      "RSI extreme against a short",
    );
    expect(screen.getByRole("heading", { name: "Why This Signal?" })).toBeInTheDocument();
    expect(screen.getByText("Supports this direction")).toBeInTheDocument();
  });

  it("BUY: the same split, mirrored", () => {
    const items: EvidenceItem[] = [
      { id: "TREND_FULL_BULL", score: 3, label: "Full bullish trend stack" },
      { id: "RSI_LONG_EXTREME_PENALTY", score: -1, label: "RSI extreme against a long" },
    ];
    render(<WhySignal items={items} outcome="BUY" emptyNote="none" />);

    expect(labelsIn("why-signal-supporting").join()).toContain(
      "Full bullish trend stack",
    );
    expect(labelsIn("why-signal-opposing").join()).toContain(
      "RSI extreme against a long",
    );
  });

  it("NO_TRADE: nothing is supported, so grouping stays bullish/bearish", () => {
    render(<WhySignal items={ITEMS} outcome="NO_TRADE" emptyNote="none" />);

    expect(screen.getByRole("heading", { name: "Why No Trade?" })).toBeInTheDocument();
    expect(screen.getByText("Pointed bullish")).toBeInTheDocument();
    expect(screen.getByText("Pointed bearish")).toBeInTheDocument();
    expect(screen.queryByText("Supports this direction")).not.toBeInTheDocument();
    // The bullish group holds the positive score regardless of direction.
    expect(labelsIn("why-signal-supporting").join()).toContain(
      "RSI extreme against a short",
    );
    expect(labelsIn("why-signal-opposing").join()).toContain(
      "Full bearish trend stack",
    );
  });

  it("the signed scores themselves are never rewritten by the grouping", () => {
    render(<WhySignal items={ITEMS} outcome="SELL" emptyNote="none" />);
    expect(within(screen.getByTestId("why-signal-supporting")).getByText("-3"))
      .toBeInTheDocument();
    expect(within(screen.getByTestId("why-signal-opposing")).getByText("+1"))
      .toBeInTheDocument();
  });

  it("a zero-score rule is neutral under every outcome", () => {
    for (const outcome of ["BUY", "SELL", "NO_TRADE"] as const) {
      const { unmount } = render(
        <WhySignal items={ITEMS} outcome={outcome} emptyNote="none" />,
      );
      expect(labelsIn("why-signal-neutral").join()).toContain(
        "Price at the band midline",
      );
      unmount();
    }
  });
});
