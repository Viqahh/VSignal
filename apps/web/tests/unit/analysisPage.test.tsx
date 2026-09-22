import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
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

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>(
    "../../lib/api/client",
  );
  return {
    ...actual,
    fetchAnalysis: vi.fn(),
    fetchExplanation: vi.fn(),
    saveHistoryEntry: vi.fn(),
  };
});

const fetchAnalysisMock = vi.mocked(apiClient.fetchAnalysis);
const fetchExplanationMock = vi.mocked(apiClient.fetchExplanation);
const saveHistoryEntryMock = vi.mocked(apiClient.saveHistoryEntry);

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
    expect(screen.getByText("System Risk Scenario")).toBeInTheDocument();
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

    await userEvent.selectOptions(screen.getByLabelText("Simbol"), "ETHUSDT");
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

      await userEvent.selectOptions(screen.getByLabelText("Simbol"), "ETHUSDT");

      await waitFor(() =>
        expect(
          screen.getByText(/Pilih simbol dan timeframe/),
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
