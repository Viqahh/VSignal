import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ChartReviewPage from "../../app/chart-review/page";
import * as apiClient from "../../lib/api/client";
import {
  buildChartReviewMatchFixture,
  buildChartReviewSymbolMismatchFixture,
  buildChartReviewUnavailableFixture,
} from "../fixtures/chartReview";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return { ...actual, postChartReview: vi.fn() };
});

const postChartReviewMock = vi.mocked(apiClient.postChartReview);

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
    postChartReviewMock.mockResolvedValueOnce(buildChartReviewMatchFixture());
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
    postChartReviewMock.mockResolvedValueOnce(buildChartReviewSymbolMismatchFixture());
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
    postChartReviewMock.mockResolvedValueOnce(buildChartReviewSymbolMismatchFixture());
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Pilih File Chart") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart dengan AI/ }));

    await waitFor(() =>
      expect(screen.getByText("chart symbol differs from the selected market")).toBeInTheDocument(),
    );
  });

  it("keeps the authoritative snapshot visible when AI is UNAVAILABLE", async () => {
    postChartReviewMock.mockResolvedValueOnce(buildChartReviewUnavailableFixture());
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
});
