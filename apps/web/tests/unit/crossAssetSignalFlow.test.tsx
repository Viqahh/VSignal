import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  selectMarket,
  selectTimeframe,
  selectedTimeframe,
  timeframeDisabled,
  timeframeLabels,
} from "../support/controls";
import SignalAiPage from "../../app/signal-ai/page";
import * as apiClient from "../../lib/api/client";
import {
  buildCrossAssetAnalysisFixture,
  buildSilverReferenceAnalysisFixture,
} from "../fixtures/crossAssetAnalysis";
import { crossAssetAnalysisSchema } from "../../lib/contracts/crossAssetAnalysis";
import { CrossAssetResultView } from "../../components/signal-ai/CrossAssetResultView";

const cryptoAnalysisMock = vi.hoisted(() => vi.fn());
const crossAnalysisApiMock = vi.hoisted(() => vi.fn());
const crossCaptureState = vi.hoisted(() => ({ current: null as string | null }));
const crossSnapshotExplanationMock = vi.hoisted(() => vi.fn());

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return {
    ...actual,
    fetchCrossAssetCatalog: vi.fn(),
    fetchCrossAssetAnalysis: vi.fn(),
    fetchCrossAssetDeterministicAnalysis: vi.fn(async (...args: unknown[]) => {
      const result = await crossAnalysisApiMock(...args);
      crossCaptureState.current = result.captureToken;
      return { data: result.data, explanationToken: "test-explanation-token" };
    }),
    fetchCrossAssetSnapshotExplanation: crossSnapshotExplanationMock,
    fetchAnalysisV3Snapshot: vi.fn(async (...args: unknown[]) => ({
      data: await cryptoAnalysisMock(...args),
      captureToken: null,
      explanationToken: "test-explanation-token",
    })),
    fetchAnalysisV3SnapshotExplanation: vi.fn(async (artifact: unknown) => ({
      data: {
        analysis: artifact,
        ai_explanation: {
          status: "UNAVAILABLE",
          reason_code: "PROVIDER_UNAVAILABLE",
          provenance: null,
          sections: null,
          provider: null,
          model: null,
          latency_ms: null,
          token_usage: null,
        },
      },
      captureToken: null,
    })),
    fetchExplanationV3: vi.fn(async (...args: unknown[]) => ({
      data: {
        analysis: await cryptoAnalysisMock(...args),
        ai_explanation: {
          status: "UNAVAILABLE",
          reason_code: "PROVIDER_UNAVAILABLE",
          provenance: null,
          sections: null,
          provider: null,
          model: null,
          latency_ms: null,
          token_usage: null,
        },
      },
      captureToken: null,
    })),
    saveHistoryEntry: vi.fn(),
  };
});

const catalogMock = vi.mocked(apiClient.fetchCrossAssetCatalog);
const crossAnalysisMock = crossAnalysisApiMock;
const saveHistoryEntryMock = vi.mocked(apiClient.saveHistoryEntry);

const catalog = {
  count: 3,
  supported_timeframes: ["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
  instruments: [
    {
      instrument: "EURUSD",
      display_name: "EUR/USD",
      asset_class: "FOREX" as const,
      quote_currency: "USD",
      denominated_in: "USD",
      supported_timeframes: ["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
      volume_semantics: "NO_EXCHANGE_VOLUME" as const,
      data_status: "PROVIDER_CONFIGURED" as const,
      provider: "TWELVE_DATA",
      provider_note: null,
      verified_capabilities: [
        {
          provider: "TWELVE_DATA" as const,
          instrument: "EURUSD",
          data_kind: "INTRADAY_CANDLES" as const,
          timeframe: "M15",
          scope: "CONTROLLED_PREFLIGHT" as const,
          verified_in: "D163A1",
        },
      ],
      market_available: true,
    },
    {
      instrument: "XAGUSD",
      display_name: "Silver (XAG/USD)",
      asset_class: "METAL" as const,
      quote_currency: "USD",
      denominated_in: "USD",
      supported_timeframes: ["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
      volume_semantics: "NO_EXCHANGE_VOLUME" as const,
      data_status: "PROVIDER_CONFIGURED" as const,
      provider: "TWELVE_DATA",
      provider_note: null,
      verified_capabilities: [
        {
          provider: "ALPHA_VANTAGE" as const,
          instrument: "XAGUSD",
          data_kind: "DAILY_REFERENCE" as const,
          timeframe: null,
          scope: "CONTROLLED_PREFLIGHT" as const,
          verified_in: "D163D",
        },
      ],
      market_available: true,
    },
    {
      instrument: "NDX",
      display_name: "Nasdaq 100 (NDX cash index)",
      asset_class: "INDEX" as const,
      quote_currency: null,
      denominated_in: "USD",
      supported_timeframes: ["M1", "M5", "M15", "M30", "H1", "H4", "D1"],
      volume_semantics: "UNKNOWN" as const,
      data_status: "PROVIDER_NOT_AVAILABLE" as const,
      provider: null,
      provider_note: null,
      verified_capabilities: [],
      market_available: true,
    },
  ],
};

beforeEach(() => {
  catalogMock.mockResolvedValue(catalog);
  crossSnapshotExplanationMock.mockImplementation(async (artifact: unknown) => ({
    data: artifact,
    captureToken: crossCaptureState.current,
  }));
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("D163B cross-asset Signal AI flow", () => {
  it("explains when the catalog is unavailable instead of silently showing only crypto", async () => {
    catalogMock.mockRejectedValueOnce(new Error("upstream unavailable"));
    render(<SignalAiPage />);
    expect(screen.getByText("Loading other markets")).toBeInTheDocument();
    expect(await screen.findByText("Other markets unavailable")).toBeInTheDocument();
    expect(screen.getByText(/Reload this page to retry/)).toBeInTheDocument();
  });

  it("shows XAUUSD provenance, strategy, score threshold and reference risk levels", () => {
    const analysis = buildCrossAssetAnalysisFixture({
      instrument: "XAUUSD",
      asset_class: "METAL",
      timeframe: "H1",
      entry: "2650",
      stop_loss: "2640",
      take_profit: "2670",
      latest_observation: "2026-09-23T11:00:00Z",
      capability_provenance: {
        provider: "TWELVE_DATA",
        instrument: "XAUUSD",
        data_kind: "INTRADAY_CANDLES",
        timeframe: "H1",
        scope: "CONTROLLED_PREFLIGHT",
        verified_in: "D163F",
      },
    });
    render(<CrossAssetResultView analysis={analysis} mode="quick" />);

    expect(screen.getAllByText("Twelve Data").length).toBeGreaterThan(0);
    expect(screen.getByText(/Last Closed Bar \(Open Time, UTC\)/)).toBeInTheDocument();
    expect(screen.getByText("Requested Strategy")).toBeInTheDocument();
    expect(screen.getByText("Selected Strategy")).toBeInTheDocument();
    expect(screen.getByTestId("cross-score-threshold")).toHaveTextContent("Score +5 · BUY ≥ +3 · SELL ≤ −3");
    expect(screen.getByTestId("cross-market-bias")).toHaveTextContent("BULLISH");
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByTestId("cross-final-direction")).toHaveTextContent("BUY");
    expect(screen.getByTestId("cross-signal-strength")).toHaveTextContent("83 / 100");
    expect(screen.getByTestId("cross-risk-levels")).toHaveTextContent("2,650");
  });

  it("keeps a strong SELL separate from final risk-qualified levels", () => {
    const analysis = buildCrossAssetAnalysisFixture({
      direction: "SELL",
      indicators: [
        { indicator: "MA20_RELATION", value: "-0.01", bias: "BEARISH", score: -2, description: "Below MA20" },
        { indicator: "MOMENTUM10", value: "-0.02", bias: "BEARISH", score: -2, description: "Falling" },
        { indicator: "RSI14", value: "42", bias: "BEARISH", score: -1, description: "RSI confluence" },
      ],
      stop_loss: "1.13",
      take_profit: "1.11",
    });
    render(<CrossAssetResultView analysis={analysis} />);

    expect(screen.getByTestId("cross-market-bias")).toHaveTextContent("BEARISH");
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("SELL");
    expect(screen.getByTestId("cross-final-direction")).toHaveTextContent("SELL");
    expect(screen.getByTestId("cross-risk-levels")).toHaveTextContent("1.13");
    expect(screen.getByTestId("cross-risk-levels")).toHaveTextContent("1.11");
  });

  it("separates technical bias from a NO_TRADE risk veto and leaves levels unavailable", () => {
    const analysis = buildCrossAssetAnalysisFixture({
      direction: "NO_TRADE",
      signal_strength: 0,
      entry: null,
      stop_loss: null,
      take_profit: null,
    });
    render(<CrossAssetResultView analysis={analysis} />);

    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByTestId("cross-market-bias")).toHaveTextContent("BULLISH");
    expect(screen.getByTestId("cross-final-direction")).toHaveTextContent("NO_TRADE");
    expect(screen.getByTestId("cross-signal-strength")).toHaveTextContent("0 / 100");
    expect(screen.getByText(/Final Signal Strength/)).toBeInTheDocument();
    expect(screen.getByText(/valid risk levels could not be created/)).toBeInTheDocument();
    expect(screen.getByText(/not an executable order/)).toBeInTheDocument();
    expect(screen.getByTestId("cross-risk-levels-unavailable")).toHaveTextContent("—");
    expect(screen.queryByTestId("cross-risk-levels")).not.toBeInTheDocument();
    expect(screen.getByText(/bullish market bias \(score 5\) and a BUY technical direction\. Final decision: NO_TRADE/)).toBeInTheDocument();
    expect(screen.queryByText(/NO_TRADE technical direction/)).not.toBeInTheDocument();
  });

  it("keeps a strong SELL risk veto distinct from its bearish technical direction", () => {
    const analysis = buildCrossAssetAnalysisFixture({
      direction: "NO_TRADE",
      signal_strength: 0,
      indicators: [{ indicator: "RSI14", value: "70", bias: "BEARISH", score: -3, description: "RSI reversal" }],
      entry: null,
      stop_loss: null,
      take_profit: null,
    });
    render(<CrossAssetResultView analysis={analysis} />);

    expect(screen.getByTestId("cross-market-bias")).toHaveTextContent("BEARISH");
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("SELL");
    expect(screen.getByTestId("cross-final-direction")).toHaveTextContent("NO_TRADE");
    expect(screen.getByTestId("cross-signal-strength")).toHaveTextContent("0 / 100");
    expect(screen.getByText(/bearish market bias \(score -3\) and a SELL technical direction\. Final decision: NO_TRADE/)).toBeInTheDocument();
  });

  it("explains a below-threshold NO_TRADE without inventing levels", () => {
    const analysis = buildCrossAssetAnalysisFixture({
      direction: "NO_TRADE",
      signal_strength: 33,
      indicators: [{
        indicator: "MA20_RELATION",
        value: "0.012",
        bias: "BULLISH",
        score: 2,
        description: "Price versus 20-observation mean",
      }],
      entry: null,
      stop_loss: null,
      take_profit: null,
    });
    render(<CrossAssetResultView analysis={analysis} mode="quick" />);

    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("NO_TRADE");
    expect(screen.getByTestId("cross-market-bias")).toHaveTextContent("BULLISH");
    expect(screen.getByText(/Score 2 does not meet the BUY/)).toBeInTheDocument();
    expect(screen.getByTestId("cross-risk-levels-unavailable")).toHaveTextContent("—");
  });

  it("shows weak bearish and zero-score bias without turning either into a trade", () => {
    const base = {
      direction: "NO_TRADE" as const,
      entry: null,
      stop_loss: null,
      take_profit: null,
    };
    const { rerender } = render(<CrossAssetResultView analysis={buildCrossAssetAnalysisFixture({
      ...base,
      signal_strength: 33,
      indicators: [{ indicator: "MA20_RELATION", value: "-0.01", bias: "BEARISH", score: -2, description: "Below MA20" }],
    })} />);
    expect(screen.getByTestId("cross-market-bias")).toHaveTextContent("BEARISH");
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("NO_TRADE");
    expect(screen.getByTestId("cross-final-direction")).toHaveTextContent("NO_TRADE");

    rerender(<CrossAssetResultView analysis={buildCrossAssetAnalysisFixture({
      ...base,
      signal_strength: 0,
      indicators: [{ indicator: "MA20_RELATION", value: "0", bias: "NEUTRAL", score: 0, description: "At MA20" }],
    })} />);
    expect(screen.getByTestId("cross-market-bias")).toHaveTextContent("NEUTRAL");
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("NO_TRADE");
  });

  it("offers only verified cross-asset timeframes and sends the selected one", async () => {
    catalogMock.mockResolvedValueOnce({
      ...catalog,
      instruments: catalog.instruments.map((entry) =>
        entry.instrument === "EURUSD"
          ? {
              ...entry,
              verified_capabilities: [
                ...entry.verified_capabilities,
                {
                  provider: "TWELVE_DATA" as const,
                  instrument: "EURUSD",
                  data_kind: "INTRADAY_CANDLES" as const,
                  timeframe: "H1",
                  scope: "CONTROLLED_PREFLIGHT" as const,
                  verified_in: "D163F",
                },
              ],
            }
          : entry,
      ),
    });
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildCrossAssetAnalysisFixture({ timeframe: "H1", style: "SWING" }),
      captureToken: null,
    });
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:EURUSD");

    expect(timeframeDisabled()).toBe(false);
    expect(timeframeLabels()).toEqual(["M15", "H1"]);
    await selectTimeframe("H1");
    expect([...screen.getByLabelText("Trading Style").querySelectorAll("option")].map(
      (option) => option.value,
    )).toEqual(["DAY_TRADE", "SWING"]);
    await userEvent.selectOptions(screen.getByLabelText("Trading Style"), "SWING");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));

    await waitFor(() => expect(crossAnalysisMock).toHaveBeenCalledTimes(1));
    expect(crossAnalysisMock.mock.calls[0][0]).toMatchObject({
      instrument: "EURUSD",
      timeframe: "H1",
      style: "SWING",
    });
  });

  it("enforces compatibility and renders a supported result", async () => {
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildCrossAssetAnalysisFixture(),
      captureToken: null,
    });
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:EURUSD");

    expect(selectedTimeframe()).toBe("M15");
    expect(timeframeDisabled()).toBe(true);
    expect(screen.queryByRole("option", { name: "News" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await waitFor(() => expect(crossAnalysisMock).toHaveBeenCalledTimes(1));
    expect(cryptoAnalysisMock).not.toHaveBeenCalled();
    expect(await screen.findByTestId("cross-asset-analysis-result")).toBeInTheDocument();
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByTestId("cross-strength-disclosure")).toHaveTextContent(
      "not a probability",
    );
    expect(screen.getByText("Market Overview")).toBeInTheDocument();
    expect(screen.getByText("Technical Signal")).toBeInTheDocument();
    expect(screen.getByText("Final Trade Decision & Risk")).toBeInTheDocument();
    expect(screen.getByText("Why This Signal?")).toBeInTheDocument();
    // Cross-asset has no news integration, so no News card is rendered
    // at all -- an empty one would imply a check that never happened.
    expect(screen.queryByText("News Context")).not.toBeInTheDocument();
    expect(screen.getByText("AI Explanation")).toBeInTheDocument();
    expect(screen.getByText("Analysis Details")).toBeInTheDocument();
    expect(screen.queryByText("Market lintas aset")).not.toBeInTheDocument();
    expect(
      screen.queryByText(/News context is not available for this market/),
    ).not.toBeInTheDocument();
  });

  it("renders cross-asset deterministic output before its AI explanation resolves", async () => {
    const artifact = buildCrossAssetAnalysisFixture();
    let resolveExplanation!: (value: unknown) => void;
    crossAnalysisMock.mockResolvedValueOnce({ data: artifact, captureToken: null });
    crossSnapshotExplanationMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolveExplanation = resolve;
      }),
    );
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:EURUSD");

    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));

    expect(await screen.findByTestId("cross-signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByText("Generating AI Explanation...")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save to History" })).toBeDisabled();
    await act(async () => {
      resolveExplanation({ data: artifact, captureToken: "signed-final-artifact" });
    });
    await waitFor(() =>
      expect(screen.queryByText("Generating AI Explanation...")).not.toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: "Save to History" })).toBeEnabled();
  });

  it("formats indicator precision and explains deterministic fallback without raw status", async () => {
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildCrossAssetAnalysisFixture({
        indicators: [{
          indicator: "MA20_RELATION",
          value: "0.000411967213300461546",
          bias: "BULLISH",
          score: 2,
          description: "Price versus 20-observation mean",
        }],
      }),
      captureToken: null,
    });
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:EURUSD");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));

    expect(await screen.findByText(/0\.0004 · Bullish · score 2/)).toBeInTheDocument();
    expect(screen.queryByText(/0\.000411967213300461546/)).not.toBeInTheDocument();
    expect(screen.getByText(/AI-generated explanation was not accepted.*summary comes directly/i)).toBeInTheDocument();
    expect(screen.queryByText("DETERMINISTIC_FALLBACK")).not.toBeInTheDocument();
    expect(screen.getByText("Market Context")).toBeInTheDocument();
    expect(screen.getByText("Why This Signal Appeared")).toBeInTheDocument();
    expect(screen.getByText("Supporting Evidence")).toBeInTheDocument();
    expect(screen.getByText("Trade Plan / Risk")).toBeInTheDocument();
    expect(screen.getByText("Limitations")).toBeInTheDocument();
  });

  it("renders generated cross-asset explanations with the shared structured hierarchy", async () => {
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildCrossAssetAnalysisFixture({
        explanation: {
          status: "GENERATED",
          summary: "The deterministic direction is BUY.",
          points: ["Legacy compatibility point."],
          sections: {
            market_context: "EURUSD is trending up on verified M15 data.",
            why_technical_bias_exists: "The deterministic direction is BUY.",
            supporting_evidence: [
              { statement: "The indicator bias is bullish.", fact_refs: ["indicator_0_bias"] },
            ],
            contradicting_evidence: [
              { statement: "No supplied contradiction changes the direction.", fact_refs: ["direction"] },
            ],
            risk_invalidation: "Use only the authoritative stop loss.",
            what_would_change_interpretation: "A different deterministic direction would change it.",
            limitations: ["This explains only supplied technical facts."],
          },
        },
      }),
      captureToken: null,
    });
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:EURUSD");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));

    const result = await screen.findByTestId("cross-asset-analysis-result");
    const labels = [
      "Market Context",
      "Why This Signal Appeared",
      "Supporting Evidence",
      "Contradicting Evidence",
      "Trade Plan / Risk",
      "What Would Change This Interpretation",
      "Limitations",
    ];
    for (const label of labels) expect(screen.getByText(label)).toBeInTheDocument();
    const positions = labels.map((label) => result.textContent?.indexOf(label) ?? -1);
    expect(positions).toEqual([...positions].sort((left, right) => left - right));
    expect(screen.getByText("EURUSD is trending up on verified M15 data.")).toBeInTheDocument();
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByTestId("cross-signal-strength")).toHaveTextContent("83 / 100");
    expect(screen.getByTestId("cross-risk-levels")).toHaveTextContent("1.125");
    expect(screen.getByText(/AI · Non-authoritative/i)).toBeInTheDocument();
  });

  it("parses and renders legacy cross-asset artifacts without structured sections", async () => {
    const legacy = buildCrossAssetAnalysisFixture();
    const parsed = crossAssetAnalysisSchema.parse(legacy);
    expect(parsed.explanation.sections).toBeUndefined();
    crossAnalysisMock.mockResolvedValueOnce({ data: parsed, captureToken: null });
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:EURUSD");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));

    expect(await screen.findByText("Why This Signal Appeared")).toBeInTheDocument();
    expect(screen.getByText("Supporting Evidence")).toBeInTheDocument();
    expect(screen.getByText(/Price relative to the 20-period moving average/)).toBeInTheDocument();
  });

  it("keeps daily-reference output free of candle-only semantics", async () => {
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildSilverReferenceAnalysisFixture(),
      captureToken: null,
    });
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAGUSD");
    expect(timeframeDisabled()).toBe(true);
    expect(screen.getByTestId("fixed-timeframe-note")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));

    const result = await screen.findByTestId("cross-asset-analysis-result");
    expect(result).toHaveTextContent("Daily reference");
    expect(result.textContent).not.toMatch(/OHLC|ATR|wick|candle|candlestick|breakout/i);
  });

  it("keeps an unsupported official market visible and disables Analyze", async () => {
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:NDX");
    expect(screen.getByTestId("cross-asset-notice")).toHaveTextContent(
      "No verified capability",
    );
    expect(screen.getByRole("button", { name: /Run Signal Analysis/i })).toBeDisabled();
    expect(crossAnalysisMock).not.toHaveBeenCalled();
  });

  it("uses only reference-safe controls for Silver", async () => {
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildSilverReferenceAnalysisFixture(),
      captureToken: null,
    });
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAGUSD");

    expect(selectedTimeframe()).toBe("Daily reference");
    expect(screen.getByLabelText("Trading Style")).toHaveValue("SWING");
    expect(screen.queryByRole("option", { name: "Breakout" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "News" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await waitFor(() => expect(crossAnalysisMock).toHaveBeenCalledTimes(1));
    expect(crossAnalysisMock.mock.calls[0][0]).toMatchObject({
      instrument: "XAGUSD",
      timeframe: null,
      style: "SWING",
      strategy: "AUTO",
    });
  });

  it("saves the exact signed cross-asset artifact to Signal History", async () => {
    const analysis = buildSilverReferenceAnalysisFixture();
    crossAnalysisMock.mockResolvedValueOnce({
      data: analysis,
      captureToken: "test-cross-asset-capture",
    });
    saveHistoryEntryMock.mockResolvedValueOnce({} as never);
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAGUSD");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await userEvent.click(
      await screen.findByRole("button", { name: "Save to History" }),
    );

    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));
    const call = saveHistoryEntryMock.mock.calls[0][0];
    expect(call.artifactType).toBe("CROSS_ASSET_ANALYSIS");
    expect(call.artifact).toEqual(analysis);
    expect(call.captureToken).toBe("test-cross-asset-capture");
  });

  it("retries the same Signal AI artifact with the same idempotency key", async () => {
    const analysis = buildSilverReferenceAnalysisFixture();
    crossAnalysisMock.mockResolvedValueOnce({
      data: analysis,
      captureToken: "signal-retry-capture",
    });
    saveHistoryEntryMock
      .mockRejectedValueOnce(new Error("save failed"))
      .mockResolvedValueOnce({} as never);
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAGUSD");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await userEvent.click(await screen.findByRole("button", { name: "Try Again" }));

    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));
    expect(saveHistoryEntryMock.mock.calls[1][0]).toEqual(
      saveHistoryEntryMock.mock.calls[0][0],
    );
  });

  it("uses a new Signal AI idempotency key for a new signed artifact", async () => {
    const first = buildSilverReferenceAnalysisFixture();
    const second = buildSilverReferenceAnalysisFixture({ latest_observation: "2026-09-24" });
    crossAnalysisMock
      .mockResolvedValueOnce({ data: first, captureToken: "signal-first-capture" })
      .mockResolvedValueOnce({ data: second, captureToken: "signal-second-capture" });
    saveHistoryEntryMock.mockResolvedValue({} as never);
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAGUSD");

    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));

    expect(saveHistoryEntryMock.mock.calls[1][0].idempotencyKey).not.toBe(
      saveHistoryEntryMock.mock.calls[0][0].idempotencyKey,
    );
    expect(saveHistoryEntryMock.mock.calls[1][0]).toMatchObject({
      artifact: second,
      captureToken: "signal-second-capture",
    });
  });

  it("ignores a stale Signal AI save completion after analysis replacement", async () => {
    let resolveOldSave!: (value: never) => void;
    const oldSave = new Promise<never>((resolve) => { resolveOldSave = resolve; });
    crossAnalysisMock
      .mockResolvedValueOnce({
        data: buildSilverReferenceAnalysisFixture(),
        captureToken: "signal-old-capture",
      })
      .mockResolvedValueOnce({
        data: buildSilverReferenceAnalysisFixture({ latest_observation: "2026-09-24" }),
        captureToken: "signal-new-capture",
      });
    saveHistoryEntryMock
      .mockReturnValueOnce(oldSave)
      .mockResolvedValueOnce({} as never);
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:XAGUSD");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));

    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await screen.findByRole("button", { name: "Save to History" });
    await act(async () => {
      resolveOldSave({} as never);
      await oldSave;
    });
    await userEvent.click(screen.getByRole("button", { name: "Save to History" }));
    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));
    expect(saveHistoryEntryMock.mock.calls[1][0].captureToken).toBe("signal-new-capture");
  });

  it("uses the shared safe stale-data copy on Signal AI", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>("../../lib/api/client");
    crossAnalysisMock.mockRejectedValueOnce(
      new ApiError("CROSS_ASSET_STALE_DATA", "raw upstream detail"),
    );
    render(<SignalAiPage />);
    await selectMarket("CROSS_ASSET:EURUSD");
    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    expect(await screen.findByText(/too old/)).toBeInTheDocument();
    expect(screen.queryByText(/raw upstream detail/)).not.toBeInTheDocument();
  });
});
