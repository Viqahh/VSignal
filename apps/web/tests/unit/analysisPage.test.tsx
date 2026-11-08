import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Home from "../../app/page";
import SignalAiPage from "../../app/signal-ai/page";
import * as apiClient from "../../lib/api/client";
import { CROSS_ASSET_CATALOG_FIXTURE } from "../fixtures/crossAssetCatalog";
import {
  buildAnalysisV3Fixture, buildAutoRoutedV3Fixture,
  buildNewsNoFreshEventV3Fixture, buildNewsV3Fixture,
  buildNoTradeNoEntryV3Fixture,
} from "../fixtures/analysisV3";
import { buildCrossAssetAnalysisFixture, buildSilverReferenceAnalysisFixture } from "../fixtures/crossAssetAnalysis";
import {
  selectedTimeframe, selectMarket, selectTimeframe, timeframeLabels,
} from "../support/controls";

const cryptoResult = vi.hoisted(() => vi.fn());
const crossResult = vi.hoisted(() => vi.fn());
const snapshotExplanation = vi.hoisted(() => vi.fn());
const saveHistory = vi.hoisted(() => vi.fn());

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return {
    ...actual,
    fetchAnalysis: vi.fn(() => { throw new Error("legacy v1 analysis must not be requested"); }),
    fetchCrossAssetCatalog: vi.fn(async () => CROSS_ASSET_CATALOG_FIXTURE),
    fetchAnalysisV3Snapshot: vi.fn(async (...args: unknown[]) => ({
      data: await cryptoResult(...args), captureToken: "capture", explanationToken: "explain",
    })),
    fetchAnalysisV3SnapshotExplanation: snapshotExplanation,
    fetchCrossAssetDeterministicAnalysis: vi.fn(async (...args: unknown[]) => ({
      data: await crossResult(...args), explanationToken: "explain",
    })),
    fetchCrossAssetSnapshotExplanation: vi.fn(async (artifact: unknown) => ({
      data: artifact, captureToken: "capture",
    })),
    saveHistoryEntry: saveHistory,
  };
});

beforeEach(() => {
  cryptoResult.mockResolvedValue(buildAutoRoutedV3Fixture());
  crossResult.mockResolvedValue(buildCrossAssetAnalysisFixture());
  snapshotExplanation.mockImplementation(async (artifact: unknown) => ({
    data: { analysis: artifact, ai_explanation: null }, captureToken: "capture",
  }));
  saveHistory.mockResolvedValue({ id: "saved" });
});
afterEach(() => { cleanup(); vi.clearAllMocks(); });

async function runAnalysis(label = "Run Analysis") {
  await userEvent.click(screen.getByRole("button", { name: label }));
  await screen.findByTestId("signal-direction");
}

describe("Analysis canonical decisions", () => {
  it("uses the same AUTO/H1/DAY_TRADE v3 request and decisions as Signal AI", async () => {
    render(<Home />);
    await runAnalysis();
    const quick = {
      technical: screen.getByTestId("signal-direction").textContent,
      final: screen.getByTestId("risk-direction").textContent,
      score: screen.getByText(/BUY ≥ \+4/).textContent,
      candle: screen.getByText(/Last Closed Candle/).parentElement?.textContent,
    };
    expect(vi.mocked(apiClient.fetchAnalysis)).not.toHaveBeenCalled();
    expect(vi.mocked(apiClient.fetchAnalysisV3Snapshot)).toHaveBeenCalledWith(
      { symbol: "BTCUSDT", timeframe: "H1", tradingStyle: "DAY_TRADE", strategyFamily: "AUTO" },
      expect.any(AbortSignal),
    );
    cleanup();
    render(<SignalAiPage />);
    await runAnalysis("Run Signal Analysis");
    expect(screen.getByTestId("signal-direction").textContent).toBe(quick.technical);
    expect(screen.getByTestId("risk-direction").textContent).toBe(quick.final);
    expect(screen.getByText(/BUY ≥ \+4/).textContent).toBe(quick.score);
    expect(screen.getByText(/Last Closed Candle/).parentElement?.textContent).toBe(quick.candle);
    expect(vi.mocked(apiClient.fetchAnalysisV3Snapshot).mock.calls[1][0]).toEqual(
      vi.mocked(apiClient.fetchAnalysisV3Snapshot).mock.calls[0][0],
    );
  });

  it.each([
    ["BUY", buildAnalysisV3Fixture()],
    ["NO_TRADE", buildNoTradeNoEntryV3Fixture()],
  ])("preserves the %s technical and risk outcome", async (_label, fixture) => {
    cryptoResult.mockResolvedValue(fixture);
    render(<Home />);
    await runAnalysis();
    expect(screen.getByTestId("signal-direction")).toHaveTextContent(fixture.strategy_analysis.decision!.direction);
    if (fixture.risk_scenario.decision) expect(screen.getByTestId("risk-direction")).toHaveTextContent(fixture.risk_scenario.decision.direction);
    else expect(screen.getByTestId("risk-unavailable")).toBeInTheDocument();
    if (!fixture.risk_scenario.decision || fixture.risk_scenario.decision.direction === "NO_TRADE") {
      expect(screen.getByTestId("risk-levels-unavailable")).toHaveTextContent("—");
      expect(screen.queryByTestId("risk-primary-metrics")).not.toBeInTheDocument();
    } else expect(screen.getByTestId("risk-primary-metrics")).toBeInTheDocument();
  });

  it("shows a risk veto while keeping the bullish technical bias", async () => {
    const fixture = buildAnalysisV3Fixture();
    cryptoResult.mockResolvedValue({ ...fixture, risk_scenario: {
      ...fixture.risk_scenario, decision: {
        ...fixture.risk_scenario.decision!, direction: "NO_TRADE", targets: [],
        risk_reasons: ["STOP_TOO_WIDE"],
      },
    } });
    render(<Home />);
    await runAnalysis();
    expect(screen.getByTestId("signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByTestId("risk-direction")).toHaveTextContent("NO_TRADE");
    expect(screen.getByTestId("risk-reasons")).toHaveTextContent("stop distance exceeds");
  });

  it("labels a manual Signal AI strategy as an alternative", async () => {
    cryptoResult.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await userEvent.selectOptions(screen.getByLabelText("Strategy"), "TREND_FOLLOWING");
    await runAnalysis("Run Signal Analysis");
    expect(screen.getByText(/Alternative strategy result/)).toHaveTextContent("Trend Following");
  });

  it("keeps NEWS scoreless and distinguishes strength from a final verdict", async () => {
    cryptoResult.mockResolvedValue(buildNewsV3Fixture());
    render(<Home />);
    await runAnalysis();
    expect(screen.getByText(/NEWS has no technical score/)).toBeInTheDocument();
    expect(screen.getByText(/NEWS strategy does not use a score/)).toBeInTheDocument();
    expect(screen.getByTestId("signal-strength-disclosure")).toHaveTextContent("not a win probability");
    expect(screen.getByTestId("decision-reason")).toBeInTheDocument();
  });

  it("renders forex OHLC and silver daily reference without invented ATR", async () => {
    render(<Home />);
    await selectMarket("EUR/USD");
    await userEvent.click(screen.getByRole("button", { name: "Run Analysis" }));
    await screen.findByTestId("cross-asset-analysis-result");
    expect(screen.getByTestId("cross-score-threshold")).toHaveTextContent("BUY ≥ +3");
    expect(screen.getByTestId("cross-risk-levels")).toHaveTextContent("1.125");
    cleanup();
    crossResult.mockResolvedValue(buildSilverReferenceAnalysisFixture());
    render(<Home />);
    await selectMarket("Silver (XAG/USD)");
    await userEvent.click(screen.getByRole("button", { name: "Run Analysis" }));
    await screen.findByTestId("cross-asset-analysis-result");
    expect(screen.getByTestId("cross-score-threshold")).toHaveTextContent("Reference-series score");
    expect(screen.getByTestId("cross-data-observation")).toHaveTextContent("2026-09-23");
    expect(screen.queryByText("ATR (14)")).not.toBeInTheDocument();
  });

  it("keeps explanation and History capture on the v3 artifact", async () => {
    render(<Home />);
    await runAnalysis();
    await waitFor(() => expect(snapshotExplanation).toHaveBeenCalled());
    await userEvent.click(screen.getByRole("button", { name: /Save to History/i }));
    await waitFor(() => expect(saveHistory).toHaveBeenCalledWith(expect.objectContaining({
      artifactType: "ANALYSIS_V3", artifact: buildAutoRoutedV3Fixture(), captureToken: "capture",
    })));
  });

  it("shows loading and a retryable error without stale decisions", async () => {
    cryptoResult.mockRejectedValueOnce(new Error("offline"));
    render(<Home />);
    await userEvent.click(screen.getByRole("button", { name: "Run Analysis" }));
    expect(await screen.findByText(/Analysis could not be loaded/)).toBeInTheDocument();
    expect(screen.queryByTestId("risk-direction")).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Try Again/i }));
    expect(await screen.findByTestId("risk-direction")).toBeInTheDocument();
  });
});

/**
 * D210: the Analysis page now renders the canonical v3 / cross-asset
 * artifact in `quick` mode. These are the behaviours that only exist
 * because both surfaces share one workflow, so they cannot be checked
 * on `/signal-ai` alone.
 */
describe("Analysis presentation discipline", () => {
  it("keeps the mandatory disclosure visible before and alongside a result", async () => {
    render(<Home />);
    expect(screen.getByTestId("analysis-disclosure")).toHaveTextContent(
      "not profit guarantees or win probabilities",
    );
    await runAnalysis();
    expect(screen.getByTestId("analysis-disclosure")).toBeInTheDocument();
  });

  it("states the decision and its evidence summary without the diagnostics", async () => {
    render(<Home />);
    await runAnalysis();

    // Present: the decision itself, and the shortest honest account of
    // what produced it.
    expect(screen.getByText("Market Bias")).toBeInTheDocument();
    expect(screen.getByTestId("signal-direction")).toBeInTheDocument();
    expect(screen.getByTestId("risk-direction")).toBeInTheDocument();
    // The rule is named in plain language, with the contract's own
    // signed score beside it. The raw identifier stays in Advanced.
    const why = screen.getByTestId("why-signal");
    expect(within(why).getByText("20-bar high breakout")).toBeInTheDocument();
    expect(
      within(screen.getByTestId("why-signal-supporting")).getByText("+3"),
    ).toBeInTheDocument();
    expect(within(why).getByTestId("why-signal-advanced")).toHaveTextContent(
      "BREAKOUT_HIGH20",
    );

    // Absent: routing audit and version metadata.
    expect(screen.queryByTestId("auto-selected-line")).not.toBeInTheDocument();
    expect(screen.queryByText("Analysis Details")).not.toBeInTheDocument();
  });

  it("keeps the same diagnostics available on Signal AI", async () => {
    render(<SignalAiPage />);
    await runAnalysis("Run Signal Analysis");

    expect(screen.getByTestId("why-signal")).toBeInTheDocument();
    expect(screen.getByTestId("auto-selected-line")).toBeInTheDocument();
    expect(screen.getByText("Analysis Details")).toBeInTheDocument();
  });

  it("holds Entry, SL and TP at an em dash when the risk plan is rejected", async () => {
    const fixture = buildAnalysisV3Fixture();
    cryptoResult.mockResolvedValue({
      ...fixture,
      risk_scenario: {
        ...fixture.risk_scenario,
        decision: {
          ...fixture.risk_scenario.decision!,
          direction: "NO_TRADE",
          targets: [],
          risk_reasons: ["STOP_TOO_WIDE"],
        },
      },
    });
    render(<Home />);
    await runAnalysis();

    const levels = screen.getByTestId("risk-levels-unavailable");
    expect(levels).toHaveTextContent("Entry");
    expect(levels).toHaveTextContent("Stop Loss (SL)");
    expect(levels).toHaveTextContent("Take Profit (TP)");
    expect(levels.textContent).not.toMatch(/\d/);
    // The diagnostic numbers stay on the detailed surface only, so the
    // quick page can never read as two different sets of levels.
    expect(screen.queryByTestId("risk-diagnostic-values")).not.toBeInTheDocument();
  });
});

describe("Analysis and Signal AI cross-asset parity", () => {
  const gold = () =>
    buildCrossAssetAnalysisFixture({ instrument: "XAUUSD", asset_class: "METAL" });

  /** Every value both surfaces must agree on for the same artifact. */
  function crossAssetDecision() {
    return {
      bias: screen.getByTestId("cross-market-bias").textContent,
      technical: screen.getByTestId("cross-signal-direction").textContent,
      final: screen.getByTestId("cross-final-direction").textContent,
      levels: screen.getByTestId("cross-risk-levels").textContent,
      score: screen.getByTestId("cross-score-threshold").textContent,
      observation: screen.getByTestId("cross-data-observation").textContent,
      reason: screen.getByTestId("cross-decision-reason").textContent,
    };
  }

  it("sends one identical Gold request and renders one identical decision", async () => {
    crossResult.mockResolvedValue(gold());

    render(<Home />);
    await selectMarket("CROSS_ASSET:XAUUSD");
    await userEvent.click(screen.getByRole("button", { name: "Run Analysis" }));
    await screen.findByTestId("cross-asset-analysis-result");
    const quick = crossAssetDecision();

    cleanup();
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAUUSD");
    await userEvent.click(
      screen.getByRole("button", { name: "Run Signal Analysis" }),
    );
    await screen.findByTestId("cross-asset-analysis-result");

    expect(crossAssetDecision()).toEqual(quick);
    const calls = vi.mocked(apiClient.fetchCrossAssetDeterministicAnalysis).mock
      .calls;
    expect(calls[0][0]).toEqual({
      instrument: "XAUUSD",
      timeframe: "M15",
      style: "DAY_TRADE",
      strategy: "AUTO",
    });
    expect(calls[1][0]).toEqual(calls[0][0]);
  });

  it("agrees on a daily-reference decision and never claims a candle", async () => {
    crossResult.mockResolvedValue(buildSilverReferenceAnalysisFixture());

    render(<Home />);
    await selectMarket("CROSS_ASSET:XAGUSD");
    await userEvent.click(screen.getByRole("button", { name: "Run Analysis" }));
    await screen.findByTestId("cross-asset-analysis-result");
    const quick = crossAssetDecision();
    expect(screen.getByText(/Latest Reference Date/)).toBeInTheDocument();

    cleanup();
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAGUSD");
    await userEvent.click(
      screen.getByRole("button", { name: "Run Signal Analysis" }),
    );
    await screen.findByTestId("cross-asset-analysis-result");

    expect(crossAssetDecision()).toEqual(quick);
    const calls = vi.mocked(apiClient.fetchCrossAssetDeterministicAnalysis).mock
      .calls;
    expect(calls[0][0]).toEqual({
      instrument: "XAGUSD",
      timeframe: null,
      style: "SWING",
      strategy: "AUTO",
    });
    expect(calls[1][0]).toEqual(calls[0][0]);
  });

  it("keeps the selected interval when the next market also verifies it", async () => {
    crossResult.mockResolvedValue(
      buildCrossAssetAnalysisFixture({ instrument: "US100", asset_class: "INDEX" }),
    );
    render(<Home />);

    // US100 verifies all seven intervals, so the H1 default survives the
    // market change and the trading style follows that interval.
    await selectMarket("CROSS_ASSET:US100");
    expect(selectedTimeframe()).toMatch(/^H1/);
    await userEvent.click(screen.getByRole("button", { name: "Run Analysis" }));
    await screen.findByTestId("cross-asset-analysis-result");
    expect(
      vi.mocked(apiClient.fetchCrossAssetDeterministicAnalysis).mock.calls[0][0],
    ).toEqual({
      instrument: "US100",
      timeframe: "H1",
      style: "DAY_TRADE",
      strategy: "AUTO",
    });

    // Gold verifies M15 only, so the interval must fall back to it and
    // the derived style must be recomputed for M15, not left on H1's.
    await selectMarket("CROSS_ASSET:XAUUSD");
    expect(selectedTimeframe()).toMatch(/^M15/);
  });
});

/**
 * D211: independent review of the quick-mode presentation. Each test
 * here pins one finding, and all three are presentation claims about an
 * unchanged artifact -- no score is recomputed anywhere.
 */
describe("Analysis quick-mode evidence claims", () => {
  it("never leaves a scoreless NEWS result with an empty evidence card", async () => {
    cryptoResult.mockResolvedValue(buildNewsV3Fixture());
    render(<Home />);
    await runAnalysis();

    const note = screen.getByTestId("why-signal-empty");
    expect(note).toHaveTextContent("Not applicable");
    expect(note).toHaveTextContent("no technical rule contributions");
    // The card states what it has, and claims no score for a strategy
    // the contract gives none.
    expect(
      screen.queryByTestId("why-signal-supporting"),
    ).not.toBeInTheDocument();
    expect(note.textContent).not.toMatch(/score|threshold/i);
  });

  it("claims no news event when the contract recorded none", async () => {
    // AVAILABLE + NO_FRESH_RELEVANT_NEWS with `news_evidence: null` is
    // an accepted NEWS outcome: the provider fetch succeeded and no
    // fresh relevant event existed. The card must not then point the
    // reader at an event that is not there.
    cryptoResult.mockResolvedValue(buildNewsNoFreshEventV3Fixture());
    render(<Home />);
    await runAnalysis();

    const note = screen.getByTestId("why-signal-empty");
    expect(note).toHaveTextContent("no news event evidence was recorded");
    expect(note.textContent).not.toMatch(/shown under News Context/);
    expect(note.textContent).not.toMatch(/score|threshold/i);
  });

  it("explains an actionable NEWS decision without implying a score threshold", async () => {
    cryptoResult.mockResolvedValue(buildNewsV3Fixture());
    render(<Home />);
    await runAnalysis();

    const reason = screen.getByTestId("decision-reason");
    expect(reason).toHaveTextContent(
      "The NEWS strategy produced a direction and the risk plan is valid.",
    );
    expect(reason.textContent).not.toMatch(/threshold/i);
  });

  it("names the heaviest rule contributions, not the first three listed", async () => {
    const fixture = buildAnalysisV3Fixture();
    cryptoResult.mockResolvedValue({
      ...fixture,
      strategy_analysis: {
        ...fixture.strategy_analysis,
        decision: {
          ...fixture.strategy_analysis.decision!,
          contributions: [
            { rule_id: "EMA_STACK_BULL", score: 1 },
            { rule_id: "RSI_OVERBOUGHT", score: -5 },
            { rule_id: "BREAKOUT_HIGH20", score: 2 },
            { rule_id: "ADX_TREND", score: 4 },
          ],
        },
      },
    });
    render(<Home />);
    await runAnalysis();

    // Split by the sign of the contract's own score, and ranked by
    // magnitude inside each group. No score is recomputed or summed.
    const supporting = screen.getByTestId("why-signal-supporting");
    const opposing = screen.getByTestId("why-signal-opposing");

    expect(opposing).toHaveTextContent("-5");
    expect(opposing).toHaveTextContent("RSI overbought");
    // The sole negative rule is not mixed into the supporting group.
    expect(supporting.textContent).not.toContain("-5");

    // Magnitude order within the supporting group: +4 before +2 before +1.
    const scores = Array.from(
      supporting.querySelectorAll(".vs-why__score"),
    ).map((node) => node.textContent);
    expect(scores).toEqual(["+4", "+2", "+1"]);

    // Every contribution is now shown, not just the heaviest three, and
    // an unmapped rule id still renders a readable name.
    expect(supporting).toHaveTextContent("EMA stack bullish");
  });
});

/**
 * D213: the interval label must name the trading style the request
 * actually carries. This page sends no style of its own -- the shared
 * workflow derives it from the interval -- so a label naming a
 * different style is a claim the request contradicts.
 */
describe("Analysis quick-mode interval labels", () => {
  it("names the derived style for every crypto interval", async () => {
    render(<Home />);
    // M15 is the case that was wrong: the legacy v1 label called it
    // Scalping, because the v1 endpoint took no style at all.
    expect(timeframeLabels()).toEqual([
      "M1 — Scalping",
      "M5 — Scalping",
      "M15 — Day Trade",
      "M30 — Day Trade",
      "H1 — Day Trade",
      "H4 — Swing",
      "D1 — Swing",
    ]);
  });

  it("sends the style its M15 label names", async () => {
    render(<Home />);
    await selectTimeframe("M15");
    expect(selectedTimeframe()).toBe("M15 — Day Trade");
    await runAnalysis();

    expect(vi.mocked(apiClient.fetchAnalysisV3Snapshot)).toHaveBeenCalledWith(
      {
        symbol: "BTCUSDT",
        timeframe: "M15",
        tradingStyle: "DAY_TRADE",
        strategyFamily: "AUTO",
      },
      expect.any(AbortSignal),
    );
  });

  it("keeps the daily-reference option free of an interval style claim", async () => {
    render(<Home />);
    await selectMarket("CROSS_ASSET:XAGUSD");
    expect(timeframeLabels()).toEqual(["Daily reference"]);
  });
});
