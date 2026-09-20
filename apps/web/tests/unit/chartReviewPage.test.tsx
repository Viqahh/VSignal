import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ChartReviewPage from "../../app/chart-review/page";
import * as apiClient from "../../lib/api/client";
import {
  buildChartReviewFullExtractionFixture,
  buildChartReviewMatchFixture,
  buildChartReviewSymbolMismatchFixture,
  buildChartReviewUnavailableFixture,
} from "../fixtures/chartReview";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return { ...actual, postChartReview: vi.fn(), saveHistoryEntry: vi.fn() };
});

const postChartReviewMock = vi.mocked(apiClient.postChartReview);
const saveHistoryEntryMock = vi.mocked(apiClient.saveHistoryEntry);

function withCapture<T>(data: T): { data: T; captureToken: string } {
  return { data, captureToken: "test-capture-token" };
}

const createObjectURLSpy = vi.fn(() => "blob:mock-url");
const revokeObjectURLSpy = vi.fn();
vi.stubGlobal("URL", { ...URL, createObjectURL: createObjectURLSpy, revokeObjectURL: revokeObjectURLSpy });

function pngFile(name = "chart.png", size = 1024): File {
  return new File([new Uint8Array(size)], name, { type: "image/png" });
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("Chart Review page", () => {
  it("rejects an unsupported file type client-side without calling the BFF", async () => {
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    const file = new File(["x"], "doc.pdf", { type: "application/pdf" });
    // `userEvent.upload` enforces the input's own `accept` attribute (as
    // a real browser file picker would), so a mismatched file never
    // reaches our change handler that way. A renamed file or a
    // drag-and-drop is not filtered by `accept` -- simulate that path
    // directly to exercise our own client-side MIME validation.
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    fireEvent.change(input);

    expect(screen.getByText(/Format gambar tidak didukung/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Review Chart dengan AI/ })).toBeDisabled();
  });

  it("rejects an oversized file client-side", async () => {
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    const file = pngFile("big.png", 9 * 1024 * 1024);
    await userEvent.upload(input, file);
    expect(screen.getByText(/Ukuran gambar melebihi batas maksimum/)).toBeInTheDocument();
  });

  it("creates and revokes an object URL for the preview lifecycle", async () => {
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    expect(createObjectURLSpy).toHaveBeenCalledTimes(1);

    await userEvent.upload(input, pngFile("chart2.png"));
    expect(revokeObjectURLSpy).toHaveBeenCalledWith("blob:mock-url");
  });

  it("shows MATCH classification without claiming full verification", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

    await waitFor(() =>
      expect(
        screen.getByText("Tidak ada konflik yang terdeteksi pada pemeriksaan yang tersedia."),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByText(/Terverifikasi sepenuhnya/)).not.toBeInTheDocument();
  });

  it("renders the authoritative snapshot before the AI extraction, and marks extraction non-authoritative", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewSymbolMismatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

    await waitFor(() => expect(screen.getByText("Data Pasar Backend (Otoritatif)")).toBeInTheDocument());
    expect(screen.getByText("Dari gambar · non-authoritative")).toBeInTheDocument();
    expect(
      screen.getByText(/Simbol pada chart tampak berbeda dari simbol yang dipilih/),
    ).toBeInTheDocument();
  });

  it("always surfaces non-empty warnings", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewSymbolMismatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

    await waitFor(() =>
      expect(screen.getByText("chart symbol differs from the selected market")).toBeInTheDocument(),
    );
  });

  it("keeps the authoritative snapshot visible when AI is UNAVAILABLE", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewUnavailableFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

    await waitFor(() =>
      expect(
        screen.getByText("AI Chart Review sedang tidak tersedia. Data pasar backend tetap ditampilkan."),
      ).toBeInTheDocument(),
    );
    expect(screen.getByText("Data Pasar Backend (Otoritatif)")).toBeInTheDocument();
  });

  it("D96 Finding 2: renders every non-empty accepted ChartReading extraction field", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewFullExtractionFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

    await waitFor(() => expect(screen.getByText("Level Harga Terlihat")).toBeInTheDocument());
    expect(screen.getByText("81,000, 79,500")).toBeInTheDocument();

    expect(screen.getByText("Kandidat Support")).toBeInTheDocument();
    expect(screen.getByText("79,200")).toBeInTheDocument();

    expect(screen.getByText("Kandidat Resistance")).toBeInTheDocument();
    expect(screen.getByText("80,900")).toBeInTheDocument();

    expect(screen.getByText("Indikator Terlihat")).toBeInTheDocument();
    expect(screen.getByText("RSI(14) = 58, EMA(20) crossing above EMA(50)")).toBeInTheDocument();

    expect(screen.getByText("Anotasi")).toBeInTheDocument();
    expect(screen.getByText("Garis tren naik tergambar sejak awal sesi")).toBeInTheDocument();

    expect(screen.getByText("Keterbatasan")).toBeInTheDocument();
    expect(screen.getByText("Dari gambar · non-authoritative")).toBeInTheDocument();

    // The extracted support/resistance values must never leak into the
    // authoritative snapshot section -- only the backend's own
    // authoritative fields (symbol/timeframe/close/bias/as-of) appear
    // there, none of which are these extracted decimal candidates.
    const authoritativeSection = screen
      .getByText("Data Pasar Backend (Otoritatif)")
      .closest("section");
    expect(authoritativeSection).not.toBeNull();
    expect(authoritativeSection).not.toHaveTextContent("79,200");
    expect(authoritativeSection).not.toHaveTextContent("80,900");
  });

  it("D96 Finding 2: never fabricates rows for empty extraction arrays", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

    await waitFor(() => expect(screen.getByText("Dari gambar · non-authoritative")).toBeInTheDocument());
    expect(screen.queryByText("Level Harga Terlihat")).not.toBeInTheDocument();
    expect(screen.queryByText("Kandidat Support")).not.toBeInTheDocument();
    expect(screen.queryByText("Kandidat Resistance")).not.toBeInTheDocument();
    expect(screen.queryByText("Indikator Terlihat")).not.toBeInTheDocument();
    expect(screen.queryByText("Anotasi")).not.toBeInTheDocument();
  });

  describe("A5 History save", () => {
    it("saves exactly the CHART_REVIEW result and capture token, never the file itself", async () => {
      postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
      saveHistoryEntryMock.mockResolvedValueOnce({
        id: "44444444-4444-4444-4444-444444444444",
        artifact_type: "CHART_REVIEW",
        symbol: "BTCUSDT",
        timeframe: "H1",
        saved_at: "2026-09-20T07:05:00Z",
        artifact: buildChartReviewMatchFixture(),
        latest_note: null,
      } as never);
      render(<ChartReviewPage />);
      const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
      await userEvent.upload(input, pngFile());
      await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

      await userEvent.click(await screen.findByRole("button", { name: "Simpan ke Riwayat" }));
      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));
      const call = saveHistoryEntryMock.mock.calls[0][0];
      expect(call.artifactType).toBe("CHART_REVIEW");
      expect(call.captureToken).toBe("test-capture-token");
      expect(call.artifact).not.toBeInstanceOf(File);
    });

    it("disables save when no capture token is present", async () => {
      postChartReviewMock.mockResolvedValueOnce({
        data: buildChartReviewMatchFixture(),
        captureToken: null,
      });
      render(<ChartReviewPage />);
      const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
      await userEvent.upload(input, pngFile());
      await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

      await waitFor(() =>
        expect(screen.getByText("Penyimpanan riwayat sedang tidak tersedia.")).toBeInTheDocument(),
      );
      expect(screen.getByRole("button", { name: "Simpan ke Riwayat" })).toBeDisabled();
    });

    it("changing the selected file clears the previous savable capture token", async () => {
      postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
      render(<ChartReviewPage />);
      const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
      await userEvent.upload(input, pngFile());
      await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));
      await screen.findByRole("button", { name: "Simpan ke Riwayat" });

      await userEvent.upload(input, pngFile("chart2.png"));
      expect(screen.queryByRole("button", { name: "Simpan ke Riwayat" })).not.toBeInTheDocument();
    });
  });
});
