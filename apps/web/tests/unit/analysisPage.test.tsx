import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import Home from "../../app/page";
import * as apiClient from "../../lib/api/client";
import {
  buildAnalysisFixture,
  buildAnalysisNoTradeFixture,
  buildAnalysisUnavailableFixture,
} from "../fixtures/analysis";
import {
  buildExplanationAvailableFixture,
  buildExplanationDegradedFixture,
} from "../fixtures/explanation";
import { CROSS_ASSET_CATALOG_FIXTURE } from "../fixtures/crossAssetCatalog";
import { buildCrossAssetAnalysisFixture } from "../fixtures/crossAssetAnalysis";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>(
    "../../lib/api/client",
  );
  return {
    ...actual,
    fetchAnalysis: vi.fn(),
    fetchExplanation: vi.fn(),
    fetchCrossAssetCatalog: vi.fn(),
    fetchCrossAssetAnalysis: vi.fn(),
    saveHistoryEntry: vi.fn(),
  };
});

const fetchAnalysisMock = vi.mocked(apiClient.fetchAnalysis);
const fetchExplanationMock = vi.mocked(apiClient.fetchExplanation);
const saveHistoryEntryMock = vi.mocked(apiClient.saveHistoryEntry);
const fetchCatalogMock = vi.mocked(apiClient.fetchCrossAssetCatalog);
const fetchCrossAssetAnalysisMock = vi.mocked(apiClient.fetchCrossAssetAnalysis);

beforeEach(() => {
  fetchCatalogMock.mockResolvedValue(CROSS_ASSET_CATALOG_FIXTURE);
});

function withCapture<T>(data: T): { data: T; captureToken: string } {
  return { data, captureToken: "test-capture-token" };
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("Analysis page", () => {
  it("makes no request before Analyze is pressed", () => {
    render(<Home />);
    expect(fetchAnalysisMock).not.toHaveBeenCalled();
  });

  it("renders Market Overview / Technical Analysis / Risk sections on success", async () => {
    fetchAnalysisMock.mockResolvedValueOnce(
      withCapture(buildAnalysisFixture()),
    );
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );

    await waitFor(() =>
      expect(screen.getByText("Market Overview")).toBeInTheDocument(),
    );
    expect(screen.getByText("Technical Analysis")).toBeInTheDocument();
    expect(screen.getByText("Trade Decision & Risk")).toBeInTheDocument();
    expect(screen.getByText("Technical Evidence")).toBeInTheDocument();
    expect(screen.getByText("Data & Analysis Details")).toBeInTheDocument();
  });

  it("shows the mandatory Technical Analysis disclosure", async () => {
    fetchAnalysisMock.mockResolvedValueOnce(
      withCapture(buildAnalysisFixture()),
    );
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );
    await waitFor(() =>
      expect(
        screen.getByText(/Analisis teknikal ini dihitung secara deterministik/),
      ).toBeInTheDocument(),
    );
  });

  it("never renders the word 'Confidence' for Signal Strength", async () => {
    fetchAnalysisMock.mockResolvedValueOnce(
      withCapture(buildAnalysisFixture()),
    );
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );
    await waitFor(() =>
      expect(screen.getByText("72 / 100")).toBeInTheDocument(),
    );
    expect(screen.queryByText(/Confidence/i)).not.toBeInTheDocument();
  });

  it("does not invent an entry/stop/targets when risk is UNAVAILABLE_NO_REFERENCE_ENTRY", async () => {
    fetchAnalysisMock.mockResolvedValueOnce(
      withCapture(buildAnalysisUnavailableFixture()),
    );
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );

    await waitFor(() =>
      expect(
        screen.getByText(/Skenario risiko belum tersedia/),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByText("Reference Entry")).not.toBeInTheDocument();
    expect(screen.queryByText("Stop")).not.toBeInTheDocument();
  });

  it("keeps risk AVAILABLE + direction NO_TRADE as an available evaluation, not an error", async () => {
    fetchAnalysisMock.mockResolvedValueOnce(
      withCapture(buildAnalysisNoTradeFixture()),
    );
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );

    // An available evaluation whose final direction is NO_TRADE is a real
    // result, not an error and not an unavailable scenario.
    await waitFor(() =>
      expect(screen.getByTestId("risk-scenario-available")).toBeInTheDocument(),
    );
    expect(screen.getByText(/Arah final adalah NO_TRADE/i)).toBeInTheDocument();
    expect(
      screen.queryByText(/Skenario risiko belum tersedia/),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByTestId("risk-no-reference-entry"),
    ).not.toBeInTheDocument();
  });

  it("maps a known Quality Notes code to Indonesian copy", async () => {
    fetchAnalysisMock.mockResolvedValueOnce(
      withCapture(
        buildAnalysisFixture({
          technical_analysis: {
            ...buildAnalysisFixture().technical_analysis,
            quality_notes: ["RSI_EXTREME_REDUCED_CANDIDATE"],
          },
        }),
      ),
    );
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );
    await waitFor(() =>
      expect(
        screen.getByText(/RSI berada pada level ekstrem/),
      ).toBeInTheDocument(),
    );
  });

  it("renders — for a null EMA value rather than fabricating one", async () => {
    const fixture = buildAnalysisFixture();
    fixture.market_overview.features.ema20 = null;
    fetchAnalysisMock.mockResolvedValueOnce(withCapture(fixture));
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );
    await waitFor(() => expect(screen.getByText("EMA20")).toBeInTheDocument());
    const emaLabel = screen.getByText("EMA20");
    expect(emaLabel.parentElement?.textContent).toContain("—");
  });

  it("maps a stable error code to safe Indonesian copy and offers Coba Lagi", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>(
      "../../lib/api/client",
    );
    fetchAnalysisMock.mockRejectedValueOnce(
      new ApiError("INSUFFICIENT_FEATURE_HISTORY", "raw"),
    );
    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );
    await waitFor(() =>
      expect(
        screen.getByText(
          "Data belum cukup untuk menghitung analisis saat ini.",
        ),
      ).toBeInTheDocument(),
    );
    expect(
      screen.getByRole("button", { name: "Coba Lagi" }),
    ).toBeInTheDocument();
  });

  it("discards a stale in-flight analysis request when the symbol changes", async () => {
    let resolveFirst: (
      value: ReturnType<
        typeof withCapture<ReturnType<typeof buildAnalysisFixture>>
      >,
    ) => void = () => {};
    const firstPromise = new Promise<
      ReturnType<typeof withCapture<ReturnType<typeof buildAnalysisFixture>>>
    >((resolve) => {
      resolveFirst = resolve;
    });
    fetchAnalysisMock.mockReturnValueOnce(firstPromise);
    fetchAnalysisMock.mockResolvedValueOnce(
      withCapture(
        buildAnalysisFixture({
          market_overview: {
            ...buildAnalysisFixture().market_overview,
            symbol: "ETHUSDT",
          },
        }),
      ),
    );

    render(<Home />);
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );

    await userEvent.selectOptions(screen.getByLabelText("Pasar"), "CRYPTO:ETHUSDT");
    await userEvent.click(
      screen.getByRole("button", { name: "Analisis Sekarang" }),
    );

    // The first (BTC) request now resolves late -- it must never overwrite
    // the ETH view already requested.
    resolveFirst(withCapture(buildAnalysisFixture()));

    // Scoped to the result card: the symbol select carries both labels too.
    await waitFor(() => {
      const overview = screen
        .getByRole("heading", { name: "Market Overview" })
        .closest("section")!;
      expect(overview).toHaveTextContent("ETHUSDT");
      expect(overview).not.toHaveTextContent("BTCUSDT");
    });
  });

  describe("AI Explanation", () => {
    it("makes no explanation request automatically after analysis succeeds", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        expect(screen.getByText("AI Explanation")).toBeInTheDocument(),
      );
      expect(fetchExplanationMock).not.toHaveBeenCalled();
    });

    it("renders AVAILABLE sections on manual trigger", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      fetchExplanationMock.mockResolvedValueOnce(
        withCapture(buildExplanationAvailableFixture()),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );

      await waitFor(() =>
        expect(screen.getByText("Konteks Pasar")).toBeInTheDocument(),
      );
    });

    it("shows provider-unavailable copy while keeping the deterministic result visible", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      fetchExplanationMock.mockResolvedValueOnce(
        withCapture(
          buildExplanationDegradedFixture(
            "UNAVAILABLE",
            "PROVIDER_UNAVAILABLE",
          ),
        ),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );

      await waitFor(() =>
        expect(
          screen.getByText("Penjelasan AI sedang tidak tersedia."),
        ).toBeInTheDocument(),
      );
      expect(screen.getByText("Market Overview")).toBeInTheDocument();
      expect(screen.getByText("Technical Analysis")).toBeInTheDocument();
    });

    it("shows grounding-failure copy", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      fetchExplanationMock.mockResolvedValueOnce(
        withCapture(
          buildExplanationDegradedFixture(
            "GROUNDING_FAILURE",
            "GROUNDING_FAILURE",
          ),
        ),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );

      await waitFor(() =>
        expect(
          screen.getByText(
            "Respons AI tidak lolos validasi terhadap data analisis.",
          ),
        ).toBeInTheDocument(),
      );
    });

    it("replaces the displayed analysis with the Explanation response's own analysis", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      fetchExplanationMock.mockResolvedValueOnce(
        withCapture(
          buildExplanationAvailableFixture({ analysisEntry: "99999.00000000" }),
        ),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );

      await waitFor(() =>
        expect(screen.getByText("99,999")).toBeInTheDocument(),
      );
      expect(
        screen.getByText(/Analisis diperbarui agar sesuai dengan snapshot/),
      ).toBeInTheDocument();
    });

    it("never renders failure_detail because it is not part of the public schema", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      fetchExplanationMock.mockResolvedValueOnce(
        withCapture(
          buildExplanationDegradedFixture("PROVIDER_ERROR", "PROVIDER_ERROR"),
        ),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );

      await waitFor(() =>
        expect(
          screen.getByText("Provider AI sedang mengalami gangguan."),
        ).toBeInTheDocument(),
      );
      expect(screen.queryByText(/failure_detail/i)).not.toBeInTheDocument();
    });
  });

  describe("cross-asset quick mode", () => {
    it("enables a verified multi-timeframe selector and derives Quick style", async () => {
      fetchCatalogMock.mockResolvedValueOnce({
        ...CROSS_ASSET_CATALOG_FIXTURE,
        instruments: CROSS_ASSET_CATALOG_FIXTURE.instruments.map((entry) =>
          entry.instrument === "EURUSD"
            ? {
                ...entry,
                verified_capabilities: [
                  ...entry.verified_capabilities,
                  {
                    provider: "TWELVE_DATA" as const,
                    instrument: "EURUSD" as const,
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
      fetchCrossAssetAnalysisMock.mockResolvedValueOnce({
        data: buildCrossAssetAnalysisFixture({ timeframe: "H1", style: "DAY_TRADE" }),
        captureToken: null,
      });
      render(<Home />);
      await userEvent.selectOptions(await screen.findByLabelText("Pasar"), "CROSS_ASSET:EURUSD");
      const timeframe = screen.getByLabelText("Timeframe");
      expect(timeframe).toBeEnabled();
      await userEvent.selectOptions(timeframe, "H1");
      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));

      await waitFor(() => expect(fetchCrossAssetAnalysisMock).toHaveBeenCalledTimes(1));
      expect(fetchCrossAssetAnalysisMock.mock.calls[0][0]).toMatchObject({
        timeframe: "H1",
        style: "DAY_TRADE",
        strategy: "AUTO",
      });
    });

    it("shows the same five grouped market categories", async () => {
      render(<Home />);
      const select = screen.getByLabelText("Pasar");
      await waitFor(() => expect(select.querySelectorAll("optgroup")).toHaveLength(5));
      expect([...select.querySelectorAll("optgroup")].map((group) => group.label)).toEqual([
        "Crypto",
        "Forex",
        "Logam",
        "Energi",
        "Indeks Saham",
      ]);
    });

    it.each(["CROSS_ASSET:EURUSD", "CROSS_ASSET:XAUUSD"])(
      "sends M15 + DAY_TRADE + AUTO for %s",
      async (market) => {
        fetchCrossAssetAnalysisMock.mockResolvedValueOnce({
          data: buildCrossAssetAnalysisFixture({
            instrument: market.endsWith("XAUUSD") ? "XAUUSD" : "EURUSD",
            asset_class: market.endsWith("XAUUSD") ? "METAL" : "FOREX",
          }),
          captureToken: null,
        });
        render(<Home />);
        await userEvent.selectOptions(await screen.findByLabelText("Pasar"), market);
        expect(screen.getByLabelText("Timeframe")).toBeDisabled();
        expect(screen.getByRole("option", { name: "M15 — Day Trade" })).toBeInTheDocument();
        expect(screen.getByTestId("fixed-timeframe-note")).toHaveTextContent("interval data yang telah terverifikasi");
        const capabilityNotice = screen.getByTestId("cross-asset-notice");
        expect(capabilityNotice).not.toHaveTextContent("live belum diverifikasi");
        expect(capabilityNotice).not.toHaveTextContent("sinyal beli/jual belum diterbitkan");
        expect(capabilityNotice).not.toHaveTextContent("kalibrasi strategi");
        await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
        await waitFor(() => expect(fetchCrossAssetAnalysisMock).toHaveBeenCalledTimes(1));
        expect(fetchCrossAssetAnalysisMock.mock.calls[0][0]).toMatchObject({
          timeframe: "M15",
          style: "DAY_TRADE",
          strategy: "AUTO",
        });
        expect(await screen.findByTestId("cross-asset-analysis-result")).toBeInTheDocument();
        expect(screen.getByText("Day Trade")).toBeInTheDocument();
        expect(screen.queryByText("Market lintas aset")).not.toBeInTheDocument();
        expect(screen.queryByText("Strategy diminta")).not.toBeInTheDocument();
      },
    );

    it.each([
      ["CROSS_ASSET:SPX", "D1", "D1"],
      ["CROSS_ASSET:WTIUSD", "DAILY_REFERENCE", null],
      ["CROSS_ASSET:XAGUSD", "DAILY_REFERENCE", null],
    ] as const)("derives SWING + AUTO for %s", async (market, selected, sent) => {
      fetchCrossAssetAnalysisMock.mockResolvedValueOnce({
        data: buildCrossAssetAnalysisFixture(),
        captureToken: null,
      });
      render(<Home />);
      await userEvent.selectOptions(await screen.findByLabelText("Pasar"), market);
      expect(screen.getByLabelText("Timeframe")).toHaveValue(selected);
      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      await waitFor(() => expect(fetchCrossAssetAnalysisMock).toHaveBeenCalledTimes(1));
      expect(fetchCrossAssetAnalysisMock.mock.calls[0][0]).toMatchObject({
        timeframe: sent,
        style: "SWING",
        strategy: "AUTO",
      });
    });

    it.each(["NDX", "DAX40"])(
      "keeps unsupported %s visible and disables Analyze",
      async (instrument) => {
        render(<Home />);
        await userEvent.selectOptions(
          await screen.findByLabelText("Pasar"),
          `CROSS_ASSET:${instrument}`,
        );
        expect(screen.getByRole("button", { name: "Analisis Sekarang" })).toBeDisabled();
        expect(screen.getByText(/Data analisis terverifikasi belum tersedia/)).toBeInTheDocument();
        expect(fetchCrossAssetAnalysisMock).not.toHaveBeenCalled();
      },
    );

    it("uses safe stale-data copy", async () => {
      const { ApiError } = await vi.importActual<typeof apiClient>("../../lib/api/client");
      fetchCrossAssetAnalysisMock.mockRejectedValueOnce(
        new ApiError("CROSS_ASSET_STALE_DATA", "raw provider detail"),
      );
      render(<Home />);
      await userEvent.selectOptions(
        await screen.findByLabelText("Pasar"),
        "CROSS_ASSET:EURUSD",
      );
      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      expect(await screen.findByText(/sudah terlalu lama/)).toBeInTheDocument();
      expect(screen.queryByText(/raw provider detail/)).not.toBeInTheDocument();
    });

    it("saves the exact signed quick-mode artifact", async () => {
      const artifact = buildCrossAssetAnalysisFixture();
      fetchCrossAssetAnalysisMock.mockResolvedValueOnce({
        data: artifact,
        captureToken: "quick-cross-capture",
      });
      saveHistoryEntryMock.mockResolvedValueOnce({} as never);
      render(<Home />);
      await userEvent.selectOptions(
        await screen.findByLabelText("Pasar"),
        "CROSS_ASSET:EURUSD",
      );
      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      await userEvent.click(await screen.findByRole("button", { name: "Simpan ke Riwayat" }));
      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));
      expect(saveHistoryEntryMock.mock.calls[0][0]).toMatchObject({
        artifactType: "CROSS_ASSET_ANALYSIS",
        artifact,
        captureToken: "quick-cross-capture",
      });
    });

    it("retries the same quick-mode artifact with the same idempotency key", async () => {
      const artifact = buildCrossAssetAnalysisFixture();
      fetchCrossAssetAnalysisMock.mockResolvedValueOnce({
        data: artifact,
        captureToken: "quick-retry-capture",
      });
      saveHistoryEntryMock
        .mockRejectedValueOnce(new Error("save failed"))
        .mockResolvedValueOnce({} as never);
      render(<Home />);
      await userEvent.selectOptions(await screen.findByLabelText("Pasar"), "CROSS_ASSET:EURUSD");
      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      await userEvent.click(await screen.findByRole("button", { name: "Simpan ke Riwayat" }));
      await userEvent.click(await screen.findByRole("button", { name: "Coba Lagi" }));

      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));
      expect(saveHistoryEntryMock.mock.calls[1][0]).toEqual(
        saveHistoryEntryMock.mock.calls[0][0],
      );
    });

    it("uses a new quick-mode idempotency key for a new signed artifact", async () => {
      const first = buildCrossAssetAnalysisFixture();
      const second = buildCrossAssetAnalysisFixture({ latest_observation: "2026-09-23T11:45:00Z" });
      fetchCrossAssetAnalysisMock
        .mockResolvedValueOnce({ data: first, captureToken: "quick-first-capture" })
        .mockResolvedValueOnce({ data: second, captureToken: "quick-second-capture" });
      saveHistoryEntryMock.mockResolvedValue({} as never);
      render(<Home />);
      await userEvent.selectOptions(await screen.findByLabelText("Pasar"), "CROSS_ASSET:EURUSD");

      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      await userEvent.click(await screen.findByRole("button", { name: "Simpan ke Riwayat" }));
      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));
      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      await userEvent.click(await screen.findByRole("button", { name: "Simpan ke Riwayat" }));
      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));

      expect(saveHistoryEntryMock.mock.calls[1][0].idempotencyKey).not.toBe(
        saveHistoryEntryMock.mock.calls[0][0].idempotencyKey,
      );
      expect(saveHistoryEntryMock.mock.calls[1][0]).toMatchObject({
        artifact: second,
        captureToken: "quick-second-capture",
      });
    });

    it("ignores a stale quick-mode save completion after analysis replacement", async () => {
      let resolveOldSave!: (value: never) => void;
      const oldSave = new Promise<never>((resolve) => { resolveOldSave = resolve; });
      fetchCrossAssetAnalysisMock
        .mockResolvedValueOnce({
          data: buildCrossAssetAnalysisFixture(),
          captureToken: "quick-old-capture",
        })
        .mockResolvedValueOnce({
          data: buildCrossAssetAnalysisFixture({ latest_observation: "2026-09-23T11:45:00Z" }),
          captureToken: "quick-new-capture",
        });
      saveHistoryEntryMock
        .mockReturnValueOnce(oldSave)
        .mockResolvedValueOnce({} as never);
      render(<Home />);
      await userEvent.selectOptions(await screen.findByLabelText("Pasar"), "CROSS_ASSET:EURUSD");
      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      await userEvent.click(await screen.findByRole("button", { name: "Simpan ke Riwayat" }));
      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));

      await userEvent.click(screen.getByRole("button", { name: "Analisis Sekarang" }));
      await screen.findByRole("button", { name: "Simpan ke Riwayat" });
      await act(async () => {
        resolveOldSave({} as never);
        await oldSave;
      });
      await userEvent.click(screen.getByRole("button", { name: "Simpan ke Riwayat" }));
      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2));
      expect(saveHistoryEntryMock.mock.calls[1][0].captureToken).toBe("quick-new-capture");
    });
  });

  describe("A5 History save", () => {
    it("does not auto-save -- only a manual click saves", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        expect(
          screen.getByRole("button", { name: "Simpan ke Riwayat" }),
        ).toBeInTheDocument(),
      );
      expect(saveHistoryEntryMock).not.toHaveBeenCalled();
    });

    it("saves the exact Analysis artifact with its capture token on click", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      saveHistoryEntryMock.mockResolvedValueOnce({
        id: "11111111-1111-1111-1111-111111111111",
        artifact_type: "ANALYSIS",
        symbol: "BTCUSDT",
        timeframe: "H1",
        saved_at: "2026-09-20T07:05:00Z",
        artifact: buildAnalysisFixture(),
        latest_note: null,
      } as never);
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await userEvent.click(
        await screen.findByRole("button", { name: "Simpan ke Riwayat" }),
      );

      await waitFor(() =>
        expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1),
      );
      const call = saveHistoryEntryMock.mock.calls[0][0];
      expect(call.artifactType).toBe("ANALYSIS");
      expect(call.captureToken).toBe("test-capture-token");
      await waitFor(() =>
        expect(
          screen.getByRole("button", { name: "Tersimpan di Riwayat" }),
        ).toBeInTheDocument(),
      );
    });

    it("disables save and shows unavailable copy when no capture token is present", async () => {
      fetchAnalysisMock.mockResolvedValueOnce({
        data: buildAnalysisFixture(),
        captureToken: null,
      });
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        expect(
          screen.getByText("Penyimpanan riwayat sedang tidak tersedia."),
        ).toBeInTheDocument(),
      );
      expect(
        screen.getByRole("button", { name: "Simpan ke Riwayat" }),
      ).toBeDisabled();
    });

    it("clears the savable artifact/token when the selection changes", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await screen.findByRole("button", { name: "Simpan ke Riwayat" });

      await userEvent.selectOptions(screen.getByLabelText("Pasar"), "CRYPTO:ETHUSDT");

      await waitFor(() =>
        expect(
          screen.getByText(/Pilih pasar dan timeframe/),
        ).toBeInTheDocument(),
      );
      expect(
        screen.queryByRole("button", { name: "Simpan ke Riwayat" }),
      ).not.toBeInTheDocument();
    });

    it("the Explanation capture token replaces the Analysis capture token for saving", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      fetchExplanationMock.mockResolvedValueOnce(
        withCapture(buildExplanationAvailableFixture()),
      );
      saveHistoryEntryMock.mockResolvedValueOnce({
        id: "22222222-2222-2222-2222-222222222222",
        artifact_type: "EXPLANATION",
        symbol: "BTCUSDT",
        timeframe: "H1",
        saved_at: "2026-09-20T07:05:00Z",
        artifact: buildExplanationAvailableFixture(),
        latest_note: null,
      } as never);
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await waitFor(() =>
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Jelaskan dengan AI" }),
      );

      await userEvent.click(
        await screen.findByRole("button", { name: "Simpan ke Riwayat" }),
      );
      await waitFor(() =>
        expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1),
      );
      expect(saveHistoryEntryMock.mock.calls[0][0].artifactType).toBe(
        "EXPLANATION",
      );
    });

    it("a new idempotency key is used for a new Analysis result, not reused from a prior one", async () => {
      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      saveHistoryEntryMock.mockResolvedValue({
        id: "33333333-3333-3333-3333-333333333333",
        artifact_type: "ANALYSIS",
        symbol: "BTCUSDT",
        timeframe: "H1",
        saved_at: "2026-09-20T07:05:00Z",
        artifact: buildAnalysisFixture(),
        latest_note: null,
      } as never);
      render(<Home />);
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await userEvent.click(
        await screen.findByRole("button", { name: "Simpan ke Riwayat" }),
      );
      await waitFor(() =>
        expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1),
      );
      const firstKey = saveHistoryEntryMock.mock.calls[0][0].idempotencyKey;

      fetchAnalysisMock.mockResolvedValueOnce(
        withCapture(buildAnalysisFixture()),
      );
      await userEvent.click(
        screen.getByRole("button", { name: "Analisis Sekarang" }),
      );
      await userEvent.click(
        await screen.findByRole("button", { name: "Simpan ke Riwayat" }),
      );
      await waitFor(() =>
        expect(saveHistoryEntryMock).toHaveBeenCalledTimes(2),
      );
      const secondKey = saveHistoryEntryMock.mock.calls[1][0].idempotencyKey;

      expect(secondKey).not.toBe(firstKey);
    });
  });
});
