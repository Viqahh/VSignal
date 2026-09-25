import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { selectTimeframe } from "../support/controls";
import ScannerPage from "../../app/scanner/page";
import * as apiClient from "../../lib/api/client";
import type {
  DailyScannerResult,
  ScannerItem,
  ScannerTimeframe,
} from "../../lib/contracts/scanner";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>(
    "../../lib/api/client",
  );
  return { ...actual, runScanner: vi.fn() };
});

const runScannerMock = vi.mocked(apiClient.runScanner);

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function item(overrides: Partial<ScannerItem> = {}): ScannerItem {
  return {
    symbol: "BTCUSDT",
    asset_class: "CRYPTO",
    timeframe: "H1",
    status: "AVAILABLE",
    market_data_as_of: "2026-09-20T07:00:05Z",
    market_data_provider: "BINANCE",
    latest_observation: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_open_time: "2026-09-20T06:00:00Z",
    latest_closed_candle_close_time: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_close: "65000.5",
    technical_bias: "NO_TRADE",
    final_decision: null,
    technical_score: 0,
    signal_strength: 0,
    rsi14: 50.0,
    adx14: 15.0,
    breakout_high20: false,
    breakdown_low20: false,
    quality_notes: [],
    matched_conditions: [],
    qualifies: false,
    feature_version: "features-v0.1",
    strategy_version: "trend-baseline-v0.1",
    unavailable_reason: null,
    ...overrides,
  };
}

function result(
  items: ScannerItem[],
  overrides: Partial<DailyScannerResult> = {},
): DailyScannerResult {
  const available = items.filter((i) => i.status === "AVAILABLE").length;
  return {
    contract_version: "daily-scanner-v0.2",
    scanner_version: "daily-scanner-v0.2",
    timeframe: "H1",
    scan_reference_time: "2026-09-20T07:00:00Z",
    universe: ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"],
    total_markets: 4,
    available_markets: available,
    unavailable_markets: items.length - available,
    qualifying_markets: items.filter(
      (i) => i.status === "AVAILABLE" && i.qualifies,
    ).length,
    items,
    ...overrides,
  };
}

function withTimeframe(
  items: ScannerItem[],
  timeframe: ScannerTimeframe,
): ScannerItem[] {
  return items.map((i) => ({ ...i, timeframe }));
}

const FOUR_MARKETS = [
  item({
    symbol: "BTCUSDT",
    technical_bias: "BUY",
    matched_conditions: ["TECHNICAL_BIAS_BUY", "BREAKOUT_HIGH20"],
    breakout_high20: true,
    qualifies: true,
  }),
  item({
    symbol: "ETHUSDT",
    technical_bias: "SELL",
    matched_conditions: ["TECHNICAL_BIAS_SELL"],
    qualifies: true,
  }),
  item({
    symbol: "BNBUSDT",
    technical_bias: "NO_TRADE",
    matched_conditions: [],
    qualifies: false,
  }),
  item({
    symbol: "SOLUSDT",
    technical_bias: "NO_TRADE",
    breakout_high20: true,
    matched_conditions: ["BREAKOUT_HIGH20"],
    qualifies: true,
  }),
];

/** A market's record row. Each row carries its symbol as a test id, so a
 *  test scopes to one market the same way a reader's eye does. */
function marketRow(symbol: string): HTMLElement {
  return screen.getByTestId(`scanner-row-${symbol}`);
}

/** The value in one labelled cell of a market's row. */
function cellText(symbol: string, label: string): string {
  const cell = marketRow(symbol).querySelector(`[data-label="${label}"]`);
  if (!cell) throw new Error(`no "${label}" cell for ${symbol}`);
  return cell.textContent ?? "";
}

describe("Scanner page", () => {
  it("offers exactly the seven canonical scanner timeframes", () => {
    render(<ScannerPage />);
    expect(
      screen.getAllByRole("radio").map((option) => option.textContent),
    ).toEqual(["M1", "M5", "M15", "M30", "H1", "H4", "D1"]);
  });

  it("does not scan on initial mount", () => {
    render(<ScannerPage />);
    expect(runScannerMock).not.toHaveBeenCalled();
  });

  it("manual button triggers exactly one scanner request", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(runScannerMock).toHaveBeenCalledTimes(1));
    expect(runScannerMock).toHaveBeenCalledWith("H1", expect.anything());
  });

  it("shows loading state while scanning", async () => {
    let resolvePromise: (value: DailyScannerResult) => void = () => {};
    runScannerMock.mockReturnValueOnce(
      new Promise((resolve) => {
        resolvePromise = resolve;
      }),
    );
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    expect(screen.getAllByText("Memindai pasar...").length).toBeGreaterThan(0);
    resolvePromise(result(FOUR_MARKETS));
    await waitFor(() =>
      expect(screen.getAllByText(/Memenuhi kondisi/).length).toBeGreaterThan(0),
    );
  });

  it("renders all four canonical cards after success", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(marketRow("BTCUSDT")).toBeInTheDocument());
    for (const symbol of ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]) {
      expect(marketRow(symbol)).toHaveTextContent(symbol);
      expect(marketRow(symbol)).toHaveTextContent("H1");
    }
  });

  it("renders summary counts correctly", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() =>
      expect(screen.getByText("4 pasar")).toBeInTheDocument(),
    );
    const summarySection = screen.getByText("4 pasar").closest("section")!;
    expect(summarySection).toHaveTextContent("3"); // qualifying markets
  });

  it("shows BUY/SELL/NO_TRADE badges with correct semantics", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    const { container } = render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() =>
      expect(container.querySelectorAll(".vs-badge").length).toBe(4),
    );
    const badgeTexts = Array.from(container.querySelectorAll(".vs-badge")).map(
      (el) => el.textContent,
    );
    expect(badgeTexts).toEqual(["BUY", "SELL", "NO_TRADE", "NO_TRADE"]);
  });

  it("renders matched condition copy, never a ranking/confidence claim", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() =>
      expect(screen.getByText("Technical Bias: BUY")).toBeInTheDocument(),
    );
    expect(screen.getByText("Technical Bias: SELL")).toBeInTheDocument();
    expect(
      screen.getAllByText("Breakout struktur 20-bar terdeteksi").length,
    ).toBe(2);
    expect(screen.queryByText(/Confidence/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Win Probability/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Profitable Signal/i)).not.toBeInTheDocument();
  });

  it("shows the no-condition state for a qualifying-empty market", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() =>
      expect(
        screen.getByText(
          "Tidak ada kondisi scanner v0.1 yang terdeteksi pada snapshot ini.",
        ),
      ).toBeInTheDocument(),
    );
  });

  it("shows the unavailable-item state without removing the symbol", async () => {
    const mixed = [
      item({ symbol: "BTCUSDT" }),
      item({
        symbol: "ETHUSDT",
        status: "UNAVAILABLE",
        unavailable_reason: "MARKET_DATA_UNAVAILABLE",
        market_data_as_of: null,
        technical_bias: null,
      }),
      item({ symbol: "BNBUSDT" }),
      item({ symbol: "SOLUSDT" }),
    ];
    runScannerMock.mockResolvedValueOnce(result(mixed));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() =>
      expect(screen.getByText("ETHUSDT")).toBeInTheDocument(),
    );
    expect(
      screen.getByText("Data pasar belum tersedia untuk snapshot scanner ini."),
    ).toBeInTheDocument();
  });

  it("shows a page-level error and allows manual retry", async () => {
    const { ApiError } = await vi.importActual<typeof apiClient>(
      "../../lib/api/client",
    );
    runScannerMock.mockRejectedValueOnce(
      new ApiError("ENGINE_UPSTREAM_ERROR", "boom"),
    );
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() =>
      expect(
        screen.getByText("Scanner sedang tidak tersedia. Coba lagi."),
      ).toBeInTheDocument(),
    );

    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    await userEvent.click(screen.getByRole("button", { name: "Coba Lagi" }));
    await waitFor(() => expect(marketRow("BTCUSDT")).toBeInTheDocument());
  });

  it("changing timeframe clears the old result and requires a new manual scan", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(marketRow("BTCUSDT")).toBeInTheDocument());

    await selectTimeframe("H4");
    expect(screen.queryByTestId("scanner-row-BTCUSDT")).not.toBeInTheDocument();
    expect(runScannerMock).toHaveBeenCalledTimes(1);

    runScannerMock.mockResolvedValueOnce(
      result(withTimeframe(FOUR_MARKETS, "H4"), { timeframe: "H4" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(runScannerMock).toHaveBeenCalledTimes(2));
    expect(runScannerMock).toHaveBeenLastCalledWith("H4", expect.anything());
  });

  it("a stale request cannot overwrite a newer request's result", async () => {
    let resolveH1: (value: DailyScannerResult) => void = () => {};
    const h1Promise = new Promise<DailyScannerResult>((resolve) => {
      resolveH1 = resolve;
    });
    runScannerMock.mockReturnValueOnce(h1Promise);
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );

    await selectTimeframe("H4");
    runScannerMock.mockResolvedValueOnce(
      result(withTimeframe(FOUR_MARKETS, "H4"), { timeframe: "H4" }),
    );
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(marketRow("BTCUSDT")).toHaveTextContent("H4"));

    resolveH1(result(FOUR_MARKETS, { timeframe: "H1" }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    // The newer H4 result stands; the late H1 response never replaces it.
    expect(marketRow("BTCUSDT")).toHaveTextContent("H4");
    expect(marketRow("BTCUSDT")).not.toHaveTextContent("H1");
  });

  it("D104 Finding 2: breakout=true renders 'Breakout 20-bar: Terdeteksi', breakout=false renders 'Tidak terdeteksi'", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(marketRow("BTCUSDT")).toBeInTheDocument());

    // The column exists and is labelled, and each market states its own value.
    expect(
      screen.getByRole("columnheader", { name: "Breakout 20-bar" }),
    ).toBeInTheDocument();
    expect(cellText("BTCUSDT", "Breakout 20-bar")).toBe("Terdeteksi");
    expect(cellText("ETHUSDT", "Breakout 20-bar")).toBe("Tidak terdeteksi");
  });

  it("D104 Finding 2: breakdown=true renders 'Breakdown 20-bar: Terdeteksi', breakdown=false renders 'Tidak terdeteksi'", async () => {
    const withBreakdown = [
      item({
        symbol: "BTCUSDT",
        technical_bias: "SELL",
        breakdown_low20: true,
        matched_conditions: ["TECHNICAL_BIAS_SELL", "BREAKDOWN_LOW20"],
        qualifies: true,
      }),
      item({
        symbol: "ETHUSDT",
        technical_bias: "NO_TRADE",
        breakdown_low20: false,
        matched_conditions: [],
        qualifies: false,
      }),
      item({
        symbol: "BNBUSDT",
        technical_bias: "NO_TRADE",
        matched_conditions: [],
        qualifies: false,
      }),
      item({
        symbol: "SOLUSDT",
        technical_bias: "NO_TRADE",
        matched_conditions: [],
        qualifies: false,
      }),
    ];
    runScannerMock.mockResolvedValueOnce(result(withBreakdown));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(marketRow("BTCUSDT")).toBeInTheDocument());

    expect(
      screen.getByRole("columnheader", { name: "Breakdown 20-bar" }),
    ).toBeInTheDocument();
    expect(cellText("BTCUSDT", "Breakdown 20-bar")).toBe("Terdeteksi");
    expect(cellText("ETHUSDT", "Breakdown 20-bar")).toBe("Tidak terdeteksi");
  });

  it("D104 Finding 2: breakout/breakdown state renders for a NO_TRADE market too", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(marketRow("BNBUSDT")).toBeInTheDocument());

    // A NO_TRADE market still reports both trigger states explicitly.
    expect(cellText("BNBUSDT", "Breakout 20-bar")).toBe("Tidak terdeteksi");
    expect(cellText("BNBUSDT", "Breakdown 20-bar")).toBe("Tidak terdeteksi");
  });

  it("D104 Finding 2: no recommendation/ranking wording is introduced by breakout/breakdown display", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() => expect(marketRow("BTCUSDT")).toBeInTheDocument());

    expect(screen.queryByText(/Strong Buy/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Strong Sell/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/bullish/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/bearish/i)).not.toBeInTheDocument();
    // "bukan ... rekomendasi keuntungan" is the required negative
    // disclosure -- only an affirmative recommendation is forbidden.
    expect(screen.queryByText(/^Rekomendasi:/)).not.toBeInTheDocument();
  });

  it("disclosure is always visible with results", async () => {
    runScannerMock.mockResolvedValueOnce(result(FOUR_MARKETS));
    render(<ScannerPage />);
    await userEvent.click(
      screen.getByRole("button", { name: "Jalankan Scanner" }),
    );
    await waitFor(() =>
      expect(
        screen.getByText(
          "Daftar ini menampilkan kondisi pasar yang memenuhi kriteria teknikal tertentu, bukan sinyal yang tervalidasi atau rekomendasi keuntungan.",
        ),
      ).toBeInTheDocument(),
    );
  });
});
