import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ChartReviewPage from "../../app/chart-review/page";
import { chartWarningCopy } from "../../lib/product/copy";
import * as apiClient from "../../lib/api/client";
import {
  buildChartReviewFullExtractionFixture,
  buildChartReviewMatchFixture,
  buildChartReviewMissingTimestampFixture,
  buildChartReviewPriceLevelsOnlyFixture,
  buildChartReviewStaleFixture,
  buildChartReviewSymbolMismatchFixture,
  buildChartReviewUnavailableFixture,
} from "../fixtures/chartReview";
import { CROSS_ASSET_CATALOG_FIXTURE } from "../fixtures/crossAssetCatalog";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return {
    ...actual,
    fetchCrossAssetCatalog: vi.fn(),
    postChartReview: vi.fn(),
    saveHistoryEntry: vi.fn(),
  };
});

const fetchCatalogMock = vi.mocked(apiClient.fetchCrossAssetCatalog);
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

function expandedCatalog() {
  const everyTimeframe = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];
  return {
    ...CROSS_ASSET_CATALOG_FIXTURE,
    instruments: CROSS_ASSET_CATALOG_FIXTURE.instruments.map((entry) => {
      if (!["XAGUSD", "NDX"].includes(entry.instrument)) return entry;
      return {
        ...entry,
        data_status: "PROVIDER_CONFIGURED" as const,
        provider: "MASSIVE",
        verified_capabilities: everyTimeframe.map((timeframe) => ({
          provider: "MASSIVE" as const,
          instrument: entry.instrument,
          data_kind: timeframe === "D1" ? "D1_CANDLES" as const : "INTRADAY_CANDLES" as const,
          timeframe,
          scope: "CONTROLLED_PREFLIGHT" as const,
          verified_in: "D163F1",
        })),
      };
    }),
  };
}

beforeEach(() => {
  fetchCatalogMock.mockResolvedValue(expandedCatalog());
});

describe("Chart Review page", () => {
  it("derives eligible markets and exact timeframes from OHLC capabilities", async () => {
    render(<ChartReviewPage />);
    const market = screen.getByRole("combobox", { name: "Market" });
    await waitFor(() => expect(fetchCatalogMock).toHaveBeenCalledTimes(1));
    await userEvent.click(market);

    expect(await screen.findByRole("option", { name: "Silver (XAG/USD)" })).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "S&P 500" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "WTI Crude Oil" })).not.toBeInTheDocument();
    expect(screen.queryByRole("option", { name: "DAX 40" })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("option", { name: "S&P 500" }));
    expect(screen.getByRole("radio", { name: "D1" })).toBeChecked();
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    expect(screen.getByText(/Fixed interval/)).toBeInTheDocument();
  });

  it("sends a selected cross-asset timeframe unchanged", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
    render(<ChartReviewPage />);
    const market = screen.getByRole("combobox", { name: "Market" });
    await userEvent.click(market);
    await userEvent.click(await screen.findByRole("option", { name: "Silver (XAG/USD)" }));
    await userEvent.click(screen.getByRole("radio", { name: "H1" }));
    await userEvent.upload(screen.getByLabelText("Choose Chart File"), pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() => expect(postChartReviewMock).toHaveBeenCalledTimes(1));
    expect(postChartReviewMock.mock.calls[0].slice(0, 2)).toEqual(["XAGUSD", "H1"]);
  });

  it("rejects an unsupported file type client-side without calling the BFF", async () => {
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    const file = new File(["x"], "doc.pdf", { type: "application/pdf" });
    // `userEvent.upload` enforces the input's own `accept` attribute (as
    // a real browser file picker would), so a mismatched file never
    // reaches our change handler that way. A renamed file or a
    // drag-and-drop is not filtered by `accept` -- simulate that path
    // directly to exercise our own client-side MIME validation.
    Object.defineProperty(input, "files", { value: [file], configurable: true });
    fireEvent.change(input);

    expect(screen.getByText(/Unsupported image format/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Review Chart with AI/ })).toBeDisabled();
  });

  it("rejects an oversized file client-side", async () => {
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    const file = pngFile("big.png", 9 * 1024 * 1024);
    await userEvent.upload(input, file);
    expect(screen.getByText(/image exceeds the 8 MB limit/i)).toBeInTheDocument();
  });

  it("creates and revokes an object URL for the preview lifecycle", async () => {
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    expect(createObjectURLSpy).toHaveBeenCalledTimes(1);

    await userEvent.upload(input, pngFile("chart2.png"));
    expect(revokeObjectURLSpy).toHaveBeenCalledWith("blob:mock-url");
  });

  it("shows MATCH classification without claiming full verification", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(
        screen.getByText("No conflict was detected by the available checks."),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByText(/Terverifikasi sepenuhnya/)).not.toBeInTheDocument();
  });

  it("leads with the summary carrying authoritative data, and marks extraction non-authoritative", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewSymbolMismatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    // A2C: the authoritative data is no longer a separate leading table.
    // Technical Bias -- the only decision source on this page -- is the
    // first value in the summary, and the rest of the snapshot moved into
    // Advanced Evidence beside its provenance.
    await waitFor(() => expect(screen.getByText("Visual Analysis Summary")).toBeInTheDocument());
    expect(screen.getByText("Technical Bias (Decides)")).toBeInTheDocument();
    expect(screen.getByText("Market Data Source")).toBeInTheDocument();
    expect(screen.getByText("From Image · Non-Authoritative")).toBeInTheDocument();
    expect(
      screen.getByText(/chart symbol appears different from the selected symbol/),
    ).toBeInTheDocument();
  });

  it("states a finding once instead of twice", async () => {
    // `SYMBOL_MISMATCH`'s own copy already says the symbol differs, so
    // repeating `CHART_SYMBOL_DIFFERS_FROM_SELECTED_MARKET` underneath it
    // was the duplicate-warning noise reported in UAT. The finding must
    // still reach the user -- exactly once.
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewSymbolMismatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(
        screen.getByText(/chart symbol appears different from the selected symbol/),
      ).toBeInTheDocument(),
    );
    expect(
      screen.queryByText("The symbol on the chart differs from the market you selected."),
    ).not.toBeInTheDocument();
    // Exact: A2C's unverified explainer sentence also contains the
    // phrase, and the assertion is about the status label itself.
    expect(screen.getByText("Not Verified")).toBeInTheDocument();
  });

  it("keeps a warning the classification does not already state", async () => {
    const fixture = buildChartReviewSymbolMismatchFixture();
    postChartReviewMock.mockResolvedValueOnce(
      withCapture({
        ...fixture,
        warnings: [...fixture.warnings, "CHART_PRICE_COMPARISON_UNAVAILABLE"],
      }),
    );
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(screen.getByText(chartWarningCopy("CHART_PRICE_COMPARISON_UNAVAILABLE"))).toBeInTheDocument(),
    );
  });

  it("keeps the visual analysis useful when verification is unavailable", async () => {
    // UAT Case A: BTCUSDT/H1 extracted fine but returned no UTC-readable
    // timestamp. The visual observations must still be presented, and the
    // outcome must not read as a failed upload.
    postChartReviewMock.mockResolvedValueOnce(
      withCapture(buildChartReviewMissingTimestampFixture()),
    );
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(screen.getByText("Visual Analysis Summary")).toBeInTheDocument(),
    );
    expect(screen.getByText("Verified Reconciliation")).toBeInTheDocument();
    expect(screen.getByText(/nothing could be verified either way/)).toBeInTheDocument();
    expect(screen.getByText("From Image \u00b7 Non-Authoritative")).toBeInTheDocument();
  });

  it("presents a genuinely old chart as old, not as an upload failure", async () => {
    // UAT Case B.
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewStaleFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(screen.getByText(/valid view of an earlier period/)).toBeInTheDocument(),
    );
    // The chart's own symbol string is shown as observed, and is not
    // reported as a mismatch.
    expect(screen.getByText("Gold Spot / U.S. Dollar")).toBeInTheDocument();
    expect(
      screen.queryByText(/chart symbol appears different from the selected symbol/),
    ).not.toBeInTheDocument();
  });

  it("never claims a chart with no visible price was fully verified", async () => {
    // Engine-shaped: price null, price levels present, MATCH, no warnings.
    postChartReviewMock.mockResolvedValueOnce(
      withCapture(buildChartReviewPriceLevelsOnlyFixture()),
    );
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() => expect(screen.getByText("Partially Verified")).toBeInTheDocument());
    expect(screen.queryByText("Verified", { exact: true })).not.toBeInTheDocument();
    expect(screen.getByText(/no price comparison was made/)).toBeInTheDocument();
    expect(screen.getByText(/not an independently attested chart timezone/)).toBeInTheDocument();
  });

  it("explains an unreadable chart timestamp instead of printing the engine code", async () => {
    postChartReviewMock.mockResolvedValueOnce(
      withCapture(buildChartReviewMissingTimestampFixture()),
    );
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(
        screen.getByText(/The AI did not return a timestamp it could read as UTC/),
      ).toBeInTheDocument(),
    );
    // It must not tell the user the screenshot lacked a timestamp -- the
    // null only proves no usable value came back, and the upload is not
    // retained, so both possibilities are named.
    expect(screen.getByText(/may have missed one that was on the chart/)).toBeInTheDocument();
    // The raw codes must not reach the user anywhere on the page.
    expect(screen.queryByText(/CHART_CONTEXT_INCOMPLETE/)).not.toBeInTheDocument();
    expect(screen.queryByText(/CHART_TIMESTAMP_NOT_VISIBLE/)).not.toBeInTheDocument();
    // The authoritative snapshot is unaffected by an unreconcilable reading.
    expect(screen.getByText("Technical Bias (Decides)")).toBeInTheDocument();
    expect(screen.getByText("Market Data Source")).toBeInTheDocument();
  });

  it("renders a result carrying only the legacy generic warning", async () => {
    /**
     * Backward compatibility: a result signed before the per-field
     * warnings existed -- an A5 History artifact, or an engine that has
     * not shipped them yet -- carries `CHART_CONTEXT_INCOMPLETE` alone.
     * It must still render as readable copy, not as a bare code.
     */
    const legacy = buildChartReviewMissingTimestampFixture();
    postChartReviewMock.mockResolvedValueOnce(
      withCapture({ ...legacy, warnings: ["CHART_CONTEXT_INCOMPLETE"] }),
    );
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(
        screen.getByText(/The AI read the chart, but did not return everything needed/),
      ).toBeInTheDocument(),
    );
    expect(screen.queryByText(/CHART_CONTEXT_INCOMPLETE/)).not.toBeInTheDocument();
  });

  it("keeps the authoritative snapshot visible when AI is UNAVAILABLE", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewUnavailableFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() =>
      expect(
        screen.getByText("AI Chart Review is unavailable. Authoritative market data remains visible."),
      ).toBeInTheDocument(),
    );
    expect(screen.getByText("Visual Analysis Summary")).toBeInTheDocument();
    expect(screen.getByText("Technical Bias (Decides)")).toBeInTheDocument();
    expect(screen.getByText("Market Data Source")).toBeInTheDocument();
  });

  it("D96 Finding 2: renders every non-empty accepted ChartReading extraction field", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewFullExtractionFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    // A2C relabelled and relocated these, but every v0.1 extraction
    // field must still reach the user: the flat support/resistance
    // candidate lists render in Support & Resistance (the accepted
    // fallback when the provider returned no evidenced zone), and the
    // remaining literal extractions in Advanced Evidence.
    await waitFor(() =>
      expect(screen.getByText("Other Visible Price Levels")).toBeInTheDocument(),
    );
    expect(screen.getByText("81,000, 79,500")).toBeInTheDocument();

    expect(screen.getByText("Support Levels Read")).toBeInTheDocument();
    expect(screen.getByText("79,200")).toBeInTheDocument();

    expect(screen.getByText("Resistance Levels Read")).toBeInTheDocument();
    expect(screen.getByText("80,900")).toBeInTheDocument();

    expect(screen.getByText("Indicator Labels Read")).toBeInTheDocument();
    expect(screen.getByText("RSI(14) = 58, EMA(20) crossing above EMA(50)")).toBeInTheDocument();

    expect(screen.getByText("Annotations On The Chart")).toBeInTheDocument();
    expect(screen.getByText("An upward trend line is visible from the start of the session")).toBeInTheDocument();

    expect(screen.getByText("Reading Limitations")).toBeInTheDocument();
    expect(screen.getByText("From Image · Non-Authoritative")).toBeInTheDocument();

    // The extracted support/resistance values must never leak into the
    // section carrying the authoritative snapshot -- only the backend's
    // own authoritative fields appear there, none of which are these
    // extracted decimal candidates.
    const authoritativeSection = screen
      .getByText("Technical Bias (Decides)")
      .closest("section");
    expect(authoritativeSection).not.toBeNull();
    expect(authoritativeSection).not.toHaveTextContent("79,200");
    expect(authoritativeSection).not.toHaveTextContent("80,900");
  });

  it("D96 Finding 2: never fabricates rows for empty extraction arrays", async () => {
    postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
    render(<ChartReviewPage />);
    const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
    await userEvent.upload(input, pngFile());
    await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

    await waitFor(() => expect(screen.getByText("From Image · Non-Authoritative")).toBeInTheDocument());
    expect(screen.queryByText("Other Visible Price Levels")).not.toBeInTheDocument();
    expect(screen.queryByText("Support Levels Read")).not.toBeInTheDocument();
    expect(screen.queryByText("Resistance Levels Read")).not.toBeInTheDocument();
    expect(screen.queryByText("Indicator Labels Read")).not.toBeInTheDocument();
    expect(screen.queryByText("Annotations On The Chart")).not.toBeInTheDocument();
    // A2C: an absent interpretation section is absent, not an empty card.
    expect(screen.queryByRole("heading", { name: "Support & Resistance" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Visible Indicators" })).not.toBeInTheDocument();
  });

  describe("A5 History save", () => {
    it("saves exactly the CHART_REVIEW result and capture token, never the file itself", async () => {
      const fallbackResult = buildChartReviewMatchFixture();
      fallbackResult.ai_chart_reading = {
        ...fallbackResult.ai_chart_reading!,
        model: "gemini-3.5-flash-lite",
      };
      postChartReviewMock.mockResolvedValueOnce(withCapture(fallbackResult));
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
      const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
      await userEvent.upload(input, pngFile());
      await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

      await userEvent.click(await screen.findByRole("button", { name: "Save to History" }));
      await waitFor(() => expect(saveHistoryEntryMock).toHaveBeenCalledTimes(1));
      const call = saveHistoryEntryMock.mock.calls[0][0];
      expect(call.artifactType).toBe("CHART_REVIEW");
      expect(call.captureToken).toBe("test-capture-token");
      expect(call.artifact).not.toBeInstanceOf(File);
      expect(
        (call.artifact as { ai_chart_reading: { model: string } }).ai_chart_reading.model,
      ).toBe("gemini-3.5-flash-lite");
    });

    it("disables save when no capture token is present", async () => {
      postChartReviewMock.mockResolvedValueOnce({
        data: buildChartReviewMatchFixture(),
        captureToken: null,
      });
      render(<ChartReviewPage />);
      const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
      await userEvent.upload(input, pngFile());
      await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));

      await waitFor(() =>
        expect(screen.getByText("History saving is currently unavailable.")).toBeInTheDocument(),
      );
      expect(screen.getByRole("button", { name: "Save to History" })).toBeDisabled();
    });

    it("changing the selected file clears the previous savable capture token", async () => {
      postChartReviewMock.mockResolvedValueOnce(withCapture(buildChartReviewMatchFixture()));
      render(<ChartReviewPage />);
      const input = screen.getByLabelText("Choose Chart File") as HTMLInputElement;
      await userEvent.upload(input, pngFile());
      await userEvent.click(screen.getByRole("button", { name: /Review Chart with AI/ }));
      await screen.findByRole("button", { name: "Save to History" });

      await userEvent.upload(input, pngFile("chart2.png"));
      expect(screen.queryByRole("button", { name: "Save to History" })).not.toBeInTheDocument();
    });
  });
});
