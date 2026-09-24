import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import SignalAiPage from "../../app/signal-ai/page";
import * as apiClient from "../../lib/api/client";
import {
  buildCrossAssetAnalysisFixture,
  buildSilverReferenceAnalysisFixture,
} from "../fixtures/crossAssetAnalysis";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return {
    ...actual,
    fetchCrossAssetCatalog: vi.fn(),
    fetchCrossAssetAnalysis: vi.fn(),
    fetchAnalysisV3: vi.fn(),
    saveHistoryEntry: vi.fn(),
  };
});

const catalogMock = vi.mocked(apiClient.fetchCrossAssetCatalog);
const crossAnalysisMock = vi.mocked(apiClient.fetchCrossAssetAnalysis);
const cryptoAnalysisMock = vi.mocked(apiClient.fetchAnalysisV3);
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
      display_name: "Nasdaq 100",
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

beforeEach(() => catalogMock.mockResolvedValue(catalog));
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("D163B cross-asset Signal AI flow", () => {
  it("enforces compatibility and renders a supported result", async () => {
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildCrossAssetAnalysisFixture(),
      captureToken: null,
    });
    render(<SignalAiPage />);
    const market = await screen.findByLabelText("Pasar");
    await userEvent.selectOptions(market, "CROSS_ASSET:EURUSD");

    expect(screen.getByLabelText("Timeframe")).toHaveValue("M15");
    expect(screen.getByLabelText("Timeframe")).toBeDisabled();
    expect(screen.queryByRole("option", { name: "News" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Analisis Signal/i }));
    await waitFor(() => expect(crossAnalysisMock).toHaveBeenCalledTimes(1));
    expect(cryptoAnalysisMock).not.toHaveBeenCalled();
    expect(await screen.findByTestId("cross-asset-analysis-result")).toBeInTheDocument();
    expect(screen.getByTestId("cross-signal-direction")).toHaveTextContent("BUY");
    expect(screen.getByTestId("cross-strength-disclosure")).toHaveTextContent(
      "bukan probabilitas",
    );
  });

  it("keeps an unsupported official market visible and disables Analyze", async () => {
    render(<SignalAiPage />);
    const market = await screen.findByLabelText("Pasar");
    await userEvent.selectOptions(market, "CROSS_ASSET:NDX");
    expect(screen.getByTestId("cross-asset-notice")).toHaveTextContent(
      "Belum ada kapabilitas terverifikasi",
    );
    expect(screen.getByRole("button", { name: /Analisis Signal/i })).toBeDisabled();
    expect(crossAnalysisMock).not.toHaveBeenCalled();
  });

  it("uses only reference-safe controls for Silver", async () => {
    crossAnalysisMock.mockResolvedValueOnce({
      data: buildSilverReferenceAnalysisFixture(),
      captureToken: null,
    });
    render(<SignalAiPage />);
    const market = await screen.findByLabelText("Pasar");
    await userEvent.selectOptions(market, "CROSS_ASSET:XAGUSD");

    expect(screen.getByLabelText("Timeframe")).toHaveValue("DAILY_REFERENCE");
    expect(screen.getByLabelText("Trading Style")).toHaveValue("SWING");
    expect(screen.queryByRole("option", { name: "Breakout" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "News" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Analisis Signal/i }));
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
    const market = await screen.findByLabelText("Pasar");
    await userEvent.selectOptions(market, "CROSS_ASSET:XAGUSD");
    await userEvent.click(screen.getByRole("button", { name: /Analisis Signal/i }));
    await userEvent.click(
      await screen.findByRole("button", { name: "Simpan ke Riwayat" }),
    );

    await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));
    const call = saveHistoryEntryMock.mock.calls[0][0];
    expect(call.artifactType).toBe("CROSS_ASSET_ANALYSIS");
    expect(call.artifact).toEqual(analysis);
    expect(call.captureToken).toBe("test-cross-asset-capture");
  });

  it("uses the shared safe stale-data copy on Signal AI", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>("../../lib/api/client");
    crossAnalysisMock.mockRejectedValueOnce(
      new ApiError("CROSS_ASSET_STALE_DATA", "raw upstream detail"),
    );
    render(<SignalAiPage />);
    const market = await screen.findByLabelText("Pasar");
    await userEvent.selectOptions(market, "CROSS_ASSET:EURUSD");
    await userEvent.click(screen.getByRole("button", { name: /Analisis Signal/i }));
    expect(await screen.findByText(/sudah terlalu lama/)).toBeInTheDocument();
    expect(screen.queryByText(/raw upstream detail/)).not.toBeInTheDocument();
  });
});
