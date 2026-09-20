import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import HistoryPage from "../../app/history/page";
import * as apiClient from "../../lib/api/client";
import type { HistoryEntrySummary } from "../../lib/contracts/history";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return { ...actual, listHistory: vi.fn() };
});

const listHistoryMock = vi.mocked(apiClient.listHistory);

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function summary(overrides: Partial<HistoryEntrySummary> = {}): HistoryEntrySummary {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    artifact_type: "ANALYSIS",
    symbol: "BTCUSDT",
    timeframe: "H1",
    technical_bias: "BUY",
    market_data_as_of: "2026-09-20T07:00:05Z",
    saved_at: "2026-09-20T07:05:00Z",
    artifact_status: null,
    risk_status: "UNAVAILABLE_NO_REFERENCE_ENTRY",
    reconciliation_classification: null,
    feature_version: "features-v0.1",
    strategy_version: "trend-baseline-v0.1",
    risk_version: "risk-v0.1",
    ...overrides,
  };
}

describe("History list page", () => {
  it("shows the empty state with no fake sample data", async () => {
    listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
    render(<HistoryPage />);
    await waitFor(() => expect(screen.getByText("Belum ada analisis yang disimpan.")).toBeInTheDocument());
  });

  it("renders a populated list", async () => {
    listHistoryMock.mockResolvedValueOnce({ items: [summary()], next_cursor: null });
    render(<HistoryPage />);
    await waitFor(() => expect(screen.getByText("Analisis")).toBeInTheDocument());
    expect(screen.getByText(/BTCUSDT · H1 · BUY/)).toBeInTheDocument();
  });

  it("shows the anonymous browser-scoped session notice, not an account claim", () => {
    listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
    render(<HistoryPage />);
    expect(screen.getByText(/Riwayat ini tersimpan untuk browser ini/)).toBeInTheDocument();
    expect(screen.queryByText(/Riwayat akun/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Akun saya/)).not.toBeInTheDocument();
  });

  it("shows a safe unavailable message on error, not a raw diagnostic", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>("../../lib/api/client");
    listHistoryMock.mockRejectedValueOnce(new ApiError("HISTORY_UNAVAILABLE", "raw detail"));
    render(<HistoryPage />);
    await waitFor(() => expect(screen.getByText("Riwayat sedang tidak tersedia.")).toBeInTheDocument());
    expect(screen.queryByText("raw detail")).not.toBeInTheDocument();
  });

  it("changing a filter resets the list and re-fetches from the start", async () => {
    listHistoryMock.mockResolvedValueOnce({ items: [summary()], next_cursor: null });
    render(<HistoryPage />);
    await waitFor(() => expect(screen.getByText("Analisis")).toBeInTheDocument());

    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ id: "22222222-2222-2222-2222-222222222222", symbol: "ETHUSDT" })],
      next_cursor: null,
    });
    await userEvent.selectOptions(screen.getByLabelText("Symbol"), "ETHUSDT");

    await waitFor(() =>
      expect(screen.getByText(/ETHUSDT/, { selector: "span" })).toBeInTheDocument(),
    );
    const lastCall = listHistoryMock.mock.calls[listHistoryMock.mock.calls.length - 1][0];
    expect(lastCall.symbol).toBe("ETHUSDT");
    expect(lastCall.cursor).toBeUndefined();
  });

  it("Muat lebih banyak fetches the next page using the returned cursor", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary()],
      next_cursor: "opaque-cursor",
    });
    render(<HistoryPage />);
    await waitFor(() => expect(screen.getByRole("button", { name: "Muat lebih banyak" })).toBeInTheDocument());

    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ id: "33333333-3333-3333-3333-333333333333" })],
      next_cursor: null,
    });
    await userEvent.click(screen.getByRole("button", { name: "Muat lebih banyak" }));

    await waitFor(() =>
      expect(listHistoryMock).toHaveBeenLastCalledWith(
        expect.objectContaining({ cursor: "opaque-cursor" }),
      ),
    );
    expect(screen.queryByRole("button", { name: "Muat lebih banyak" })).not.toBeInTheDocument();
  });

  it("never renders a delete/archive/clear action", async () => {
    listHistoryMock.mockResolvedValueOnce({ items: [summary()], next_cursor: null });
    render(<HistoryPage />);
    await waitFor(() => expect(screen.getByText("Analisis")).toBeInTheDocument());
    expect(screen.queryByRole("button", { name: /hapus/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /delete/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /arsipkan/i })).not.toBeInTheDocument();
  });
});
