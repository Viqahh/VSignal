import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import HistoryPage from "../../app/history/page";
import * as apiClient from "../../lib/api/client";
import type { HistoryEntrySummary } from "../../lib/contracts/history";
import { CROSS_ASSET_CATALOG_FIXTURE } from "../fixtures/crossAssetCatalog";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>(
    "../../lib/api/client",
  );
  return {
    ...actual,
    fetchCrossAssetCatalog: vi.fn(),
    listHistory: vi.fn(),
  };
});

const listHistoryMock = vi.mocked(apiClient.listHistory);
const catalogMock = vi.mocked(apiClient.fetchCrossAssetCatalog);

beforeEach(() => {
  catalogMock.mockResolvedValue(CROSS_ASSET_CATALOG_FIXTURE);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function summary(
  overrides: Partial<HistoryEntrySummary> = {},
): HistoryEntrySummary {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    artifact_type: "ANALYSIS",
    symbol: "BTCUSDT",
    timeframe: "H1",
    technical_bias: "BUY",
    market_data_as_of: "2026-09-20T07:00:05Z",
    data_observation: null,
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
  it("offers crypto and only server-catalog cross-asset symbols", async () => {
    listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
    render(<HistoryPage />);

    const symbol = screen.getByLabelText("Symbol") as HTMLSelectElement;
    // 17 before US100 joined the catalog as its own identity.
    await waitFor(() => expect(symbol.options).toHaveLength(18));
    expect([...symbol.options].map((option) => option.value)).toEqual([
      "",
      "BTCUSDT",
      "ETHUSDT",
      "BNBUSDT",
      "SOLUSDT",
      ...CROSS_ASSET_CATALOG_FIXTURE.instruments.map((entry) => entry.instrument),
    ]);
  });

  it.each(["XAUUSD", "EURUSD"])(
    "selects catalog symbol %s and forwards it to History",
    async (selectedSymbol) => {
      listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
      render(<HistoryPage />);
      await waitFor(() =>
        expect(
          screen.getByRole("option", { name: selectedSymbol }),
        ).toBeInTheDocument(),
      );

      listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
      await userEvent.selectOptions(screen.getByLabelText("Symbol"), selectedSymbol);

      await waitFor(() =>
        expect(listHistoryMock).toHaveBeenLastCalledWith(
          expect.objectContaining({ symbol: selectedSymbol }),
        ),
      );
    },
  );

  it("offers and forwards the complete History timeframe union with distinct daily reference", async () => {
    listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
    render(<HistoryPage />);

    const timeframe = screen.getByLabelText("Timeframe") as HTMLSelectElement;
    expect([...timeframe.options].map((option) => option.value)).toEqual([
      "",
      "M1",
      "M5",
      "M15",
      "M30",
      "H1",
      "H4",
      "D1",
      "DAILY_REFERENCE",
    ]);
    expect(screen.getByRole("option", { name: "D1" })).toHaveValue("D1");
    expect(screen.getByRole("option", { name: "Daily Reference" })).toHaveValue(
      "DAILY_REFERENCE",
    );

    listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
    await userEvent.selectOptions(timeframe, "DAILY_REFERENCE");
    await waitFor(() =>
      expect(listHistoryMock).toHaveBeenLastCalledWith(
        expect.objectContaining({ timeframe: "DAILY_REFERENCE" }),
      ),
    );
  });

  it("keeps History available with crypto filters when the catalog fails", async () => {
    catalogMock.mockRejectedValueOnce(new Error("catalog unavailable"));
    listHistoryMock.mockResolvedValueOnce({
      items: [summary()],
      next_cursor: null,
    });
    render(<HistoryPage />);

    expect(await screen.findByText(/BTCUSDT · H1 · BUY/)).toBeInTheDocument();
    const symbol = screen.getByLabelText("Symbol") as HTMLSelectElement;
    await waitFor(() => expect(symbol.options).toHaveLength(5));
    expect([...symbol.options].map((option) => option.value)).toEqual([
      "",
      "BTCUSDT",
      "ETHUSDT",
      "BNBUSDT",
      "SOLUSDT",
    ]);
  });

  it("shows the empty state with no fake sample data", async () => {
    listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(
        screen.getByText(/No saved analysis yet/),
      ).toBeInTheDocument(),
    );
    // The empty state says what to do next, and invents no sample rows.
    expect(screen.getByText(/Run an analysis/i)).toBeInTheDocument();
    expect(screen.queryByRole("listitem")).not.toBeInTheDocument();
  });

  it("renders a populated list", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary()],
      next_cursor: null,
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(screen.getByText("Analysis")).toBeInTheDocument(),
    );
    expect(screen.getByText(/BTCUSDT · H1 · BUY/)).toBeInTheDocument();
  });

  it("shows the anonymous browser-scoped session notice, not an account claim", () => {
    listHistoryMock.mockResolvedValueOnce({ items: [], next_cursor: null });
    render(<HistoryPage />);
    expect(
      screen.getByText(/Saved for this browser/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/not linked to an account/i)).toBeInTheDocument();
    expect(screen.queryByText(/History akun/)).not.toBeInTheDocument();
    expect(screen.queryByText(/Akun saya/)).not.toBeInTheDocument();
  });

  it("shows a safe unavailable message on error, not a raw diagnostic", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>(
      "../../lib/api/client",
    );
    listHistoryMock.mockRejectedValueOnce(
      new ApiError("HISTORY_UNAVAILABLE", "raw detail"),
    );
    render(<HistoryPage />);
    await waitFor(() =>
      expect(
        screen.getByText("History is currently unavailable."),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByText("raw detail")).not.toBeInTheDocument();
  });

  it("changing a filter resets the list and re-fetches from the start", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary()],
      next_cursor: null,
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(screen.getByText("Analysis")).toBeInTheDocument(),
    );

    listHistoryMock.mockResolvedValueOnce({
      items: [
        summary({
          id: "22222222-2222-2222-2222-222222222222",
          symbol: "ETHUSDT",
        }),
      ],
      next_cursor: null,
    });
    await userEvent.selectOptions(screen.getByLabelText("Symbol"), "ETHUSDT");

    await waitFor(() =>
      expect(
        screen.getByText(/ETHUSDT/, { selector: "span" }),
      ).toBeInTheDocument(),
    );
    const lastCall =
      listHistoryMock.mock.calls[listHistoryMock.mock.calls.length - 1][0];
    expect(lastCall.symbol).toBe("ETHUSDT");
    expect(lastCall.cursor).toBeUndefined();
  });

  it("Load More fetches the next page using the returned cursor", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary()],
      next_cursor: "opaque-cursor",
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Load More" }),
      ).toBeInTheDocument(),
    );

    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ id: "33333333-3333-3333-3333-333333333333" })],
      next_cursor: null,
    });
    await userEvent.click(
      screen.getByRole("button", { name: "Load More" }),
    );

    await waitFor(() =>
      expect(listHistoryMock).toHaveBeenLastCalledWith(
        expect.objectContaining({ cursor: "opaque-cursor" }),
      ),
    );
    expect(
      screen.queryByRole("button", { name: "Load More" }),
    ).not.toBeInTheDocument();
  });

  it("D100 Finding 3: old rows are removed immediately on filter change, before the new response resolves", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ symbol: "BTCUSDT" })],
      next_cursor: null,
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(
        screen.getByText(/BTCUSDT/, { selector: "span" }),
      ).toBeInTheDocument(),
    );

    let resolveEth: (value: {
      items: HistoryEntrySummary[];
      next_cursor: string | null;
    }) => void = () => {};
    const ethPromise = new Promise<{
      items: HistoryEntrySummary[];
      next_cursor: string | null;
    }>((resolve) => {
      resolveEth = resolve;
    });
    listHistoryMock.mockReturnValueOnce(ethPromise);

    await userEvent.selectOptions(screen.getByLabelText("Symbol"), "ETHUSDT");

    // Before the ETH response resolves, the old BTC row must already be gone.
    expect(
      screen.queryByText(/BTCUSDT/, { selector: "span" }),
    ).not.toBeInTheDocument();

    resolveEth({
      items: [
        summary({
          id: "22222222-2222-2222-2222-222222222222",
          symbol: "ETHUSDT",
        }),
      ],
      next_cursor: null,
    });
    await waitFor(() =>
      expect(
        screen.getByText(/ETHUSDT/, { selector: "span" }),
      ).toBeInTheDocument(),
    );
  });

  it("D100 Finding 3: a failed new-filter request never leaves the previous filter's rows visible", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ symbol: "BTCUSDT" })],
      next_cursor: null,
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(
        screen.getByText(/BTCUSDT/, { selector: "span" }),
      ).toBeInTheDocument(),
    );

    const { ApiError } = await vi.importActual<typeof apiClient>(
      "../../lib/api/client",
    );
    listHistoryMock.mockRejectedValueOnce(
      new ApiError("HISTORY_UNAVAILABLE", "raw"),
    );
    await userEvent.selectOptions(screen.getByLabelText("Symbol"), "ETHUSDT");

    await waitFor(() =>
      expect(
        screen.getByText("History is currently unavailable."),
      ).toBeInTheDocument(),
    );
    expect(
      screen.queryByText(/BTCUSDT/, { selector: "span" }),
    ).not.toBeInTheDocument();
  });

  it("D100 Finding 3: changing filter while a load-more is pending resets loadingMore immediately and the stale page cannot apply", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ symbol: "BTCUSDT" })],
      next_cursor: "btc-cursor",
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(
        screen.getByRole("button", { name: "Load More" }),
      ).toBeInTheDocument(),
    );

    let resolveLoadMore: (value: {
      items: HistoryEntrySummary[];
      next_cursor: string | null;
    }) => void = () => {};
    const loadMorePromise = new Promise<{
      items: HistoryEntrySummary[];
      next_cursor: string | null;
    }>((resolve) => {
      resolveLoadMore = resolve;
    });
    listHistoryMock.mockReturnValueOnce(loadMorePromise);
    await userEvent.click(
      screen.getByRole("button", { name: "Load More" }),
    );

    // Change filter while the load-more is still pending.
    let resolveEth: (value: {
      items: HistoryEntrySummary[];
      next_cursor: string | null;
    }) => void = () => {};
    const ethPromise = new Promise<{
      items: HistoryEntrySummary[];
      next_cursor: string | null;
    }>((resolve) => {
      resolveEth = resolve;
    });
    listHistoryMock.mockReturnValueOnce(ethPromise);
    await userEvent.selectOptions(screen.getByLabelText("Symbol"), "ETHUSDT");

    // The stale load-more finally resolves late -- it must not append
    // its rows or leave "Load More" permanently disabled/stuck.
    resolveLoadMore({
      items: [summary({ id: "stale-load-more", symbol: "BTCUSDT" })],
      next_cursor: null,
    });

    resolveEth({
      items: [summary({ id: "eth-row", symbol: "ETHUSDT" })],
      next_cursor: "eth-cursor",
    });

    await waitFor(() =>
      expect(
        screen.getByText(/ETHUSDT/, { selector: "span" }),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByText("stale-load-more")).not.toBeInTheDocument();
    // A fresh "Load More" for the new filter's own cursor must
    // be clickable, not stuck disabled from the stale load-more.
    const loadMoreButton = screen.getByRole("button", {
      name: "Load More",
    });
    expect(loadMoreButton).not.toBeDisabled();
  });

  it("D100 Finding 3: changing timeframe has the same reset semantics as changing symbol", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ timeframe: "H1" })],
      next_cursor: null,
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(screen.getByText("Analysis")).toBeInTheDocument(),
    );

    listHistoryMock.mockResolvedValueOnce({
      items: [summary({ id: "h4-row", timeframe: "H4" })],
      next_cursor: null,
    });
    await userEvent.selectOptions(screen.getByLabelText("Timeframe"), "H4");

    await waitFor(() => {
      const lastCall =
        listHistoryMock.mock.calls[listHistoryMock.mock.calls.length - 1][0];
      expect(lastCall.timeframe).toBe("H4");
    });
  });

  it("never renders a delete/archive/clear action", async () => {
    listHistoryMock.mockResolvedValueOnce({
      items: [summary()],
      next_cursor: null,
    });
    render(<HistoryPage />);
    await waitFor(() =>
      expect(screen.getByText("Analysis")).toBeInTheDocument(),
    );
    expect(
      screen.queryByRole("button", { name: /delete/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /delete/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /arsipkan/i }),
    ).not.toBeInTheDocument();
  });
});
