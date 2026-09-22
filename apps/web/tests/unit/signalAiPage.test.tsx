import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import SignalAiPage from "../../app/signal-ai/page";
import * as apiClient from "../../lib/api/client";
import { ApiError } from "../../lib/api/client";
import {
  STRATEGY_FAMILIES,
  STRATEGY_FAMILY_LABEL,
  SUPPORTED_SYMBOLS,
  SYMBOL_DISPLAY_LABEL,
  TRADING_STYLES,
  TRADING_STYLE_LABEL,
  V3_TIMEFRAMES,
} from "../../lib/product/v3Constants";
import { SIGNAL_AI_DISCLOSURE } from "../../lib/product/disclosures";
import {
  buildAnalysisV3Fixture,
  buildAutoRoutedV3Fixture,
  buildNewsUnavailableV3Fixture,
  buildNewsNoFreshEventV3Fixture,
  buildNewsV3Fixture,
  buildNoTradeNoEntryV3Fixture,
} from "../fixtures/analysisV3";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return { ...actual, fetchAnalysisV3: vi.fn() };
});

const fetchAnalysisV3Mock = vi.mocked(apiClient.fetchAnalysisV3);

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function optionValues(select: HTMLSelectElement): string[] {
  return [...select.querySelectorAll("option")].map((option) => option.value);
}

function selectFor(label: string): HTMLSelectElement {
  return screen.getByLabelText(label) as HTMLSelectElement;
}

async function analyze() {
  await userEvent.click(screen.getByRole("button", { name: /Analisis Signal/i }));
}

describe("/signal-ai selection universe", () => {
  it("offers all four accepted symbols", () => {
    render(<SignalAiPage />);
    expect(optionValues(selectFor("Simbol"))).toEqual([...SUPPORTED_SYMBOLS]);
    for (const symbol of SUPPORTED_SYMBOLS) {
      expect(screen.getByText(SYMBOL_DISPLAY_LABEL[symbol])).toBeInTheDocument();
    }
  });

  it("offers all seven accepted timeframes", () => {
    render(<SignalAiPage />);
    expect(optionValues(selectFor("Timeframe"))).toEqual([...V3_TIMEFRAMES]);
  });

  it("offers all four accepted trading styles", () => {
    render(<SignalAiPage />);
    expect(optionValues(selectFor("Trading Style"))).toEqual([...TRADING_STYLES]);
    for (const style of TRADING_STYLES) {
      expect(screen.getByText(TRADING_STYLE_LABEL[style])).toBeInTheDocument();
    }
  });

  it("offers all six accepted strategy families", () => {
    render(<SignalAiPage />);
    expect(optionValues(selectFor("Strategy"))).toEqual([...STRATEGY_FAMILIES]);
    for (const family of STRATEGY_FAMILIES) {
      expect(screen.getByText(STRATEGY_FAMILY_LABEL[family])).toBeInTheDocument();
    }
  });

  it("sends the exact selected values to the API client", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);

    await userEvent.selectOptions(selectFor("Simbol"), "SOLUSDT");
    await userEvent.selectOptions(selectFor("Timeframe"), "M5");
    await userEvent.selectOptions(selectFor("Trading Style"), "SCALPING");
    await userEvent.selectOptions(selectFor("Strategy"), "MEAN_REVERSION");
    await analyze();

    await waitFor(() => expect(fetchAnalysisV3Mock).toHaveBeenCalledTimes(1));
    expect(fetchAnalysisV3Mock.mock.calls[0][0]).toEqual({
      symbol: "SOLUSDT",
      timeframe: "M5",
      tradingStyle: "SCALPING",
      strategyFamily: "MEAN_REVERSION",
    });
  });
});

describe("/signal-ai loading and race safety", () => {
  it("shows a loading state and disables the CTA while running", async () => {
    let resolve!: (value: ReturnType<typeof buildAnalysisV3Fixture>) => void;
    fetchAnalysisV3Mock.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    render(<SignalAiPage />);
    await analyze();

    expect(screen.getByTestId("signal-ai-loading")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Menganalisis/i })).toBeDisabled();

    resolve(buildAnalysisV3Fixture());
    await waitFor(() => expect(screen.getByTestId("signal-direction")).toBeInTheDocument());
  });

  it("a stale in-flight response can never overwrite a newer selection", async () => {
    let resolveFirst!: (value: ReturnType<typeof buildAnalysisV3Fixture>) => void;
    fetchAnalysisV3Mock.mockReturnValueOnce(
      new Promise((r) => {
        resolveFirst = r;
      }),
    );
    render(<SignalAiPage />);
    await analyze();
    expect(screen.getByTestId("signal-ai-loading")).toBeInTheDocument();

    // Change the selection while the first request is still in flight.
    await userEvent.selectOptions(selectFor("Strategy"), "BREAKOUT");

    // The stale first response now resolves -- it must be discarded.
    resolveFirst(buildAnalysisV3Fixture());

    await waitFor(() => {
      expect(screen.queryByTestId("signal-ai-loading")).not.toBeInTheDocument();
    });
    expect(screen.queryByTestId("signal-direction")).not.toBeInTheDocument();
    expect(screen.getByText(/Pilih simbol, timeframe, trading style/i)).toBeInTheDocument();
  });

  it("clears a displayed result as soon as any selection changes", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() => expect(screen.getByTestId("signal-direction")).toBeInTheDocument());

    await userEvent.selectOptions(selectFor("Timeframe"), "H4");
    expect(screen.queryByTestId("signal-direction")).not.toBeInTheDocument();
  });
});

describe("/signal-ai result rendering", () => {
  it("renders BUY prominently for a directional technical result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() => expect(screen.getByTestId("signal-direction")).toHaveTextContent("BUY"));
    expect(screen.getByTestId("signal-strength")).toHaveTextContent("75 / 100");
  });

  it("renders SELL for a directional NEWS result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() => expect(screen.getByTestId("signal-direction")).toHaveTextContent("SELL"));
  });

  it("renders NO_TRADE as NO_TRADE and never as HOLD", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNoTradeNoEntryV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() =>
      expect(screen.getByTestId("signal-direction")).toHaveTextContent("NO_TRADE"),
    );
    expect(screen.queryByText(/\bHOLD\b/)).not.toBeInTheDocument();
  });

  it("shows requested vs selected strategy and the AUTO selection line", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAutoRoutedV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() => expect(screen.getByTestId("auto-selected-line")).toBeInTheDocument());
    expect(screen.getByTestId("requested-family")).toHaveTextContent("Auto");
    expect(screen.getByTestId("selected-family")).toHaveTextContent("Breakout");
    expect(screen.getByTestId("auto-selected-line")).toHaveTextContent("Auto selected: Breakout");
    expect(screen.getByText("auto-router-v0.1")).toBeInTheDocument();
    expect(screen.getByText(/karakteristik breakout/i)).toBeInTheDocument();
    expect(screen.getByTestId("news-status")).toHaveTextContent("UNAVAILABLE");
  });

  it("never renders a fabricated 0 for a scoreless NEWS result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(screen.getByTestId("signal-strength-not-applicable")).toBeInTheDocument(),
    );
    expect(screen.queryByTestId("signal-strength")).not.toBeInTheDocument();
    expect(screen.getByTestId("signal-strength-not-applicable")).toHaveTextContent(
      /tidak memakai skor/i,
    );
    expect(screen.queryByText("0 / 100")).not.toBeInTheDocument();
    expect(screen.queryByText(/Skor strategi/i)).not.toBeInTheDocument();
  });

  it("renders the available risk scenario entry/stop/TP1-3/expiry", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const risk = await screen.findByTestId("risk-available");
    expect(within(risk).getByText("Entry (acuan otoritatif)")).toBeInTheDocument();
    expect(within(risk).getByText("Stop Loss")).toBeInTheDocument();
    for (const level of ["TP1", "TP2", "TP3"]) {
      expect(within(risk).getByText(level)).toBeInTheDocument();
    }
    expect(within(risk).getByText("Kedaluwarsa")).toBeInTheDocument();
    expect(within(risk).getByText("79,150")).toBeInTheDocument();
  });

  it("renders the actual unavailable risk state, never a fabricated entry", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNoTradeNoEntryV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const notice = await screen.findByTestId("risk-unavailable");
    expect(notice).toHaveTextContent(/harga entry acuan yang otoritatif belum tersedia/i);
    expect(notice).toHaveTextContent(/tidak pernah dipakai sebagai pengganti/i);
    expect(screen.queryByTestId("risk-available")).not.toBeInTheDocument();
  });

  it("renders a degraded NEWS request as unavailable with its stable reason", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsUnavailableV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    const unavailable = await screen.findByTestId("strategy-unavailable");
    expect(unavailable).toHaveTextContent(/Penyedia berita belum dikonfigurasi/i);
    expect(screen.getByTestId("risk-unavailable")).toHaveTextContent(
      /analisis strategi untuk permintaan ini tidak tersedia/i,
    );
    expect(screen.queryByTestId("signal-direction")).not.toBeInTheDocument();
  });

  it("reports a configured provider as AVAILABLE when no fresh event exists", async () => {
    // Regression (D128 production verification): provider status must be
    // derived from strategy_analysis.status, not from the presence of
    // news_evidence -- a healthy provider with no fresh relevant news
    // returns AVAILABLE with no evidence, and was previously mislabeled
    // UNAVAILABLE, wrongly implying the NEWS provider was down.
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsNoFreshEventV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() => expect(screen.getByTestId("news-status")).toBeInTheDocument());
    expect(screen.getByTestId("news-status")).toHaveTextContent("AVAILABLE");
    expect(screen.getByTestId("signal-direction")).toHaveTextContent("NO_TRADE");
    expect(screen.getByTestId("signal-strength-not-applicable")).toBeInTheDocument();
    // The stable NEWS reason code is rendered as Indonesian copy, never
    // as a raw backend machine code.
    expect(screen.getByText(/Tidak ada berita relevan yang cukup baru/i)).toBeInTheDocument();
    expect(screen.queryByText(/No Fresh Relevant News/i)).not.toBeInTheDocument();
  });

  it("still reports a genuinely unconfigured provider as UNAVAILABLE", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsUnavailableV3Fixture());
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() => expect(screen.getByTestId("news-status")).toBeInTheDocument());
    expect(screen.getByTestId("news-status")).toHaveTextContent("UNAVAILABLE");
  });

  it("never presents provider sentiment as the trade direction", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildNewsV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() => expect(screen.getByTestId("signal-direction")).toBeInTheDocument());

    expect(screen.getByText(/bukan dari\s+sentimen penyedia berita/i)).toBeInTheDocument();
    expect(screen.queryByText(/sentiment_score/i)).not.toBeInTheDocument();
  });

  it("renders a sanitized error with a retry affordance", async () => {
    fetchAnalysisV3Mock.mockRejectedValue(
      new ApiError("INSUFFICIENT_FEATURE_HISTORY", "not enough"),
    );
    render(<SignalAiPage />);
    await analyze();

    await waitFor(() =>
      expect(screen.getByText(/Riwayat data pasar belum cukup/i)).toBeInTheDocument(),
    );
    expect(screen.getByRole("button", { name: /Coba lagi/i })).toBeInTheDocument();
  });
});

describe("/signal-ai mandatory disclosure", () => {
  it("shows the mandatory disclosure before any analysis is run", () => {
    render(<SignalAiPage />);
    expect(screen.getByTestId("signal-ai-disclosure")).toHaveTextContent(SIGNAL_AI_DISCLOSURE);
  });

  it("keeps the disclosure visible alongside a result", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(buildAnalysisV3Fixture());
    render(<SignalAiPage />);
    await analyze();
    await waitFor(() => expect(screen.getByTestId("signal-direction")).toBeInTheDocument());

    expect(screen.getByTestId("signal-ai-disclosure")).toHaveTextContent(SIGNAL_AI_DISCLOSURE);
    expect(screen.getByTestId("signal-strength-disclosure")).toHaveTextContent(
      "Signal Strength bukan probabilitas kemenangan.",
    );
  });
});
