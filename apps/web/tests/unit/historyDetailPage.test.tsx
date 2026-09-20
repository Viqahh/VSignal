import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import HistoryDetailPage from "../../app/history/[id]/page";
import * as apiClient from "../../lib/api/client";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildChartReviewMatchFixture } from "../fixtures/chartReview";

const ENTRY_ID = "11111111-1111-1111-1111-111111111111";

vi.mock("next/navigation", () => ({
  useParams: () => ({ id: ENTRY_ID }),
}));

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return { ...actual, getHistoryDetail: vi.fn(), saveHistoryNote: vi.fn() };
});

const getHistoryDetailMock = vi.mocked(apiClient.getHistoryDetail);
const saveHistoryNoteMock = vi.mocked(apiClient.saveHistoryNote);

const fetchSpy = vi.fn();

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  fetchSpy.mockClear();
});

describe("History detail page", () => {
  it("renders the stored ANALYSIS snapshot exactly, never calling /api/analysis", async () => {
    vi.stubGlobal("fetch", fetchSpy);
    const storedAnalysis = buildAnalysisFixture({
      risk_scenario: {
        ...buildAnalysisFixture().risk_scenario,
        reference_entry: "12345.00000000",
      },
      market_overview: {
        ...buildAnalysisFixture().market_overview,
        market_data_as_of: "2020-01-01T00:00:00Z",
      },
    });
    getHistoryDetailMock.mockResolvedValueOnce({
      id: ENTRY_ID,
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: storedAnalysis,
      latest_note: null,
    } as never);

    render(<HistoryDetailPage />);

    await waitFor(() => expect(screen.getByText("Market Overview")).toBeInTheDocument());
    expect(screen.getByText("Snapshot Historis")).toBeInTheDocument();
    expect(screen.getByText("12,345")).toBeInTheDocument();
    expect(screen.getByText(/1 Jan 2020/)).toBeInTheDocument();

    const calledPaths = fetchSpy.mock.calls.map((call) => String(call[0]));
    expect(calledPaths.every((path) => !path.includes("/api/analysis"))).toBe(true);
    expect(calledPaths.every((path) => !path.includes("/api/explanations"))).toBe(true);
    expect(calledPaths.every((path) => !path.includes("/api/chart-review"))).toBe(true);
    vi.unstubAllGlobals();
  });

  it("renders a stored CHART_REVIEW artifact with the authoritative-first hierarchy, no retry button", async () => {
    getHistoryDetailMock.mockResolvedValueOnce({
      id: ENTRY_ID,
      artifact_type: "CHART_REVIEW",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildChartReviewMatchFixture(),
      latest_note: null,
    } as never);

    render(<HistoryDetailPage />);

    await waitFor(() => expect(screen.getByText("Data Pasar Backend (Otoritatif)")).toBeInTheDocument());
    expect(screen.getByText("Dari gambar · non-authoritative")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Coba Lagi" })).not.toBeInTheDocument();
  });

  it("shows a not-found message for a nonexistent entry", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>("../../lib/api/client");
    getHistoryDetailMock.mockRejectedValueOnce(new ApiError("HISTORY_NOT_FOUND", "raw"));

    render(<HistoryDetailPage />);

    await waitFor(() => expect(screen.getByText("Riwayat tidak ditemukan.")).toBeInTheDocument());
  });

  it("saves a journal note and shows the new revision", async () => {
    getHistoryDetailMock.mockResolvedValueOnce({
      id: ENTRY_ID,
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildAnalysisFixture(),
      latest_note: null,
    } as never);
    saveHistoryNoteMock.mockResolvedValueOnce({
      revision: 1,
      note_text: "catatan pertama",
      created_at: "2026-09-20T07:06:00Z",
    });

    render(<HistoryDetailPage />);
    await waitFor(() => expect(screen.getByLabelText(/Catatan \(opsional/)).toBeInTheDocument());

    await userEvent.type(screen.getByLabelText(/Catatan \(opsional/), "catatan pertama");
    await userEvent.click(screen.getByRole("button", { name: "Simpan Catatan" }));

    await waitFor(() => expect(screen.getByText(/Revisi 1/)).toBeInTheDocument());
    expect(saveHistoryNoteMock).toHaveBeenCalledWith(
      expect.objectContaining({ id: ENTRY_ID, expectedRevision: 0, noteText: "catatan pertama" }),
    );
  });

  it("shows a conflict message on a stale revision, never silently overwriting", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>("../../lib/api/client");
    getHistoryDetailMock.mockResolvedValueOnce({
      id: ENTRY_ID,
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildAnalysisFixture(),
      latest_note: { revision: 1, note_text: "existing", created_at: "2026-09-20T07:06:00Z" },
    } as never);
    saveHistoryNoteMock.mockRejectedValueOnce(new ApiError("HISTORY_NOTE_CONFLICT", "raw"));

    render(<HistoryDetailPage />);
    await waitFor(() => expect(screen.getByLabelText(/Catatan \(opsional/)).toBeInTheDocument());

    await userEvent.clear(screen.getByLabelText(/Catatan \(opsional/));
    await userEvent.type(screen.getByLabelText(/Catatan \(opsional/), "conflicting edit");
    await userEvent.click(screen.getByRole("button", { name: "Simpan Catatan" }));

    await waitFor(() =>
      expect(screen.getByText(/Catatan ini berubah sejak terakhir dimuat/)).toBeInTheDocument(),
    );
  });

  it("renders a <script> note as plain escaped text, never executes it", async () => {
    const payload = "<script>alert(1)</script>";
    getHistoryDetailMock.mockResolvedValueOnce({
      id: ENTRY_ID,
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildAnalysisFixture(),
      latest_note: { revision: 1, note_text: payload, created_at: "2026-09-20T07:06:00Z" },
    } as never);

    render(<HistoryDetailPage />);

    await waitFor(() => expect(screen.getByLabelText(/Catatan \(opsional/)).toBeInTheDocument());
    const textarea = screen.getByLabelText(/Catatan \(opsional/) as HTMLTextAreaElement;
    expect(textarea.value).toBe(payload);
    expect(document.querySelector("script")).toBeNull();
  });

  it("never renders a delete/archive action on the detail page", async () => {
    getHistoryDetailMock.mockResolvedValueOnce({
      id: ENTRY_ID,
      artifact_type: "ANALYSIS",
      symbol: "BTCUSDT",
      timeframe: "H1",
      saved_at: "2026-09-20T07:05:00Z",
      artifact: buildAnalysisFixture(),
      latest_note: null,
    } as never);

    render(<HistoryDetailPage />);
    await waitFor(() => expect(screen.getByText("Market Overview")).toBeInTheDocument());
    expect(screen.queryByRole("button", { name: /hapus/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /delete/i })).not.toBeInTheDocument();
  });
});
