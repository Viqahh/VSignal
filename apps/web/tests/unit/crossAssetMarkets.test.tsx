import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import SignalAiPage from "../../app/signal-ai/page";
import * as apiClient from "../../lib/api/client";
import {
  capabilityEvidenceSchema,
  crossAssetCatalogSchema,
  type CrossAssetCatalog,
} from "../../lib/contracts/crossAssets";
import { CROSS_ASSET_CALIBRATION_NOTICE } from "../../lib/product/crossAssetCopy";
import { SUPPORTED_SYMBOLS } from "../../lib/product/constants";
import { compatibleTimeframes, crossAssetOption } from "../../lib/product/markets";

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return {
    ...actual,
    fetchAnalysisV3: vi.fn(),
    fetchCrossAssetCatalog: vi.fn(),
  };
});

const fetchAnalysisV3Mock = vi.mocked(apiClient.fetchAnalysisV3);
const fetchCatalogMock = vi.mocked(apiClient.fetchCrossAssetCatalog);

const TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];

function evidence(
  instrument: string,
  data_kind: "INTRADAY_CANDLES" | "D1_CANDLES" | "SPOT_QUOTE" | "DAILY_REFERENCE",
  timeframe: string | null,
  provider: "TWELVE_DATA" | "ALPHA_VANTAGE" | "FMP" | "MASSIVE" = "ALPHA_VANTAGE",
) {
  return {
    provider,
    instrument,
    data_kind,
    timeframe,
    scope: "CONTROLLED_PREFLIGHT" as const,
    verified_in: "D159",
  };
}

function entry(
  instrument: string,
  display_name: string,
  asset_class: "FOREX" | "METAL" | "ENERGY" | "INDEX",
  data_status: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE",
  provider: string | null,
  verified_capabilities: CrossAssetCatalog["instruments"][number]["verified_capabilities"] = [],
) {
  return {
    instrument,
    display_name,
    asset_class,
    quote_currency: asset_class === "INDEX" ? null : "USD",
    denominated_in: "USD",
    supported_timeframes: TIMEFRAMES,
    volume_semantics:
      asset_class === "FOREX" || asset_class === "METAL"
        ? ("NO_EXCHANGE_VOLUME" as const)
        : ("UNKNOWN" as const),
    data_status,
    provider,
    provider_note: null,
    verified_capabilities,
    market_available: true,
  };
}

const CATALOG: CrossAssetCatalog = {
  count: 12,
  supported_timeframes: TIMEFRAMES,
  instruments: [
    entry("EURUSD", "EUR/USD", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA"),
    entry("GBPUSD", "GBP/USD", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA"),
    entry("USDJPY", "USD/JPY", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA"),
    entry("AUDUSD", "AUD/USD", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA"),
    entry("XAUUSD", "Gold (XAU/USD)", "METAL", "PROVIDER_CONFIGURED", "TWELVE_DATA"),
    entry("XAGUSD", "Silver (XAG/USD)", "METAL", "PROVIDER_CONFIGURED", "TWELVE_DATA",
      [evidence("XAGUSD", "DAILY_REFERENCE", null)]),
    entry("WTIUSD", "WTI Crude Oil", "ENERGY", "PROVIDER_NOT_AVAILABLE", null,
      [evidence("WTIUSD", "DAILY_REFERENCE", null)]),
    entry("BRENTUSD", "Brent Crude Oil", "ENERGY", "PROVIDER_NOT_AVAILABLE", null,
      [evidence("BRENTUSD", "DAILY_REFERENCE", null)]),
    entry("SPX", "S&P 500", "INDEX", "PROVIDER_NOT_AVAILABLE", null),
    entry("NDX", "Nasdaq 100", "INDEX", "PROVIDER_NOT_AVAILABLE", null),
    entry("DJI", "Dow Jones Industrial Average", "INDEX", "PROVIDER_NOT_AVAILABLE", null),
    entry("DAX40", "DAX 40", "INDEX", "PROVIDER_NOT_AVAILABLE", null),
  ],
};

beforeEach(() => {
  fetchCatalogMock.mockResolvedValue(CATALOG);
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function marketSelect(): HTMLSelectElement {
  return screen.getByLabelText("Pasar") as HTMLSelectElement;
}

function groupLabels(select: HTMLSelectElement): string[] {
  return [...select.querySelectorAll("optgroup")].map(
    (group) => group.getAttribute("label") ?? "",
  );
}

async function renderLoaded() {
  render(<SignalAiPage />);
  await waitFor(() => expect(groupLabels(marketSelect()).length).toBe(5));
}

describe("D156 supervisor market universe", () => {
  it("exposes every exact Massive PASS timeframe and no extra option", () => {
    const capabilities = TIMEFRAMES.map((timeframe) =>
      evidence(
        "NDX",
        timeframe === "D1" ? "D1_CANDLES" : "INTRADAY_CANDLES",
        timeframe,
        "MASSIVE",
      ),
    );
    const option = crossAssetOption(
      entry("NDX", "Nasdaq 100", "INDEX", "PROVIDER_CONFIGURED", "MASSIVE", capabilities),
    );

    expect(compatibleTimeframes(option)).toEqual(TIMEFRAMES);
  });

  it("shows all five market groups", async () => {
    await renderLoaded();
    expect(groupLabels(marketSelect())).toEqual([
      "Crypto",
      "Forex",
      "Logam",
      "Energi",
      "Indeks Saham",
    ]);
  });

  it("lists every requested supervisor market", async () => {
    await renderLoaded();
    const select = marketSelect();
    const labels = [...select.querySelectorAll("option")].map((o) => o.textContent);
    for (const expected of [
      "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT",
      "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD",
      "Gold (XAU/USD)", "Silver (XAG/USD)",
      "WTI Crude Oil", "Brent Crude Oil",
      "S&P 500", "Nasdaq 100", "Dow Jones Industrial Average", "DAX 40",
    ]) {
      expect(labels).toContain(expected);
    }
    expect(labels).toHaveLength(16);
  });

  it("never labels a cross-asset market 'coming soon'", async () => {
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:SPX");
    const page = document.body.textContent ?? "";
    for (const forbidden of ["coming soon", "Coming soon", "Segera hadir", "segera hadir"]) {
      expect(page).not.toContain(forbidden);
    }
  });

  // -- 13. cross-asset selection must NOT call crypto analysis --------------

  it("does not call the crypto v3 analysis for a cross-asset instrument", async () => {
    await renderLoaded();

    for (const instrument of ["EURUSD", "XAUUSD", "WTIUSD", "SPX", "DAX40"]) {
      await userEvent.selectOptions(marketSelect(), `CROSS_ASSET:${instrument}`);
      await userEvent.click(
        screen.getByRole("button", { name: /Analisis Signal/i }),
      );
      expect(fetchAnalysisV3Mock).not.toHaveBeenCalled();
    }
  });

  it("shows the calibration notice instead of a signal", async () => {
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:XAUUSD");

    const notice = screen.getByTestId("cross-asset-notice");
    for (const line of CROSS_ASSET_CALIBRATION_NOTICE.split("\n")) {
      expect(notice.textContent).toContain(line);
    }
    // no signal, price, or performance surface for a cross-asset
    expect(screen.queryByTestId("signal-ai-loading")).not.toBeInTheDocument();

    // Scoped to the cross-asset surface: the accepted page-level
    // disclosure legitimately mentions win rate in order to DISCLAIM it,
    // so asserting over the whole document would test the wrong thing.
    const shown = notice.textContent ?? "";
    for (const forbidden of ["Win Rate", "win rate", "Akurasi", "Signal Coverage",
                             "Take Profit", "Stop Loss", "BUY", "SELL"]) {
      expect(shown).not.toContain(forbidden);
    }
  });

  it("distinguishes a configured provider from an unavailable one", async () => {
    await renderLoaded();

    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:EURUSD");
    expect(screen.getByTestId("cross-asset-data-status")).toHaveTextContent(
      "Penyedia data sudah dikonfigurasi",
    );
    // D157: configuration is not connectivity -- no "terhubung" claim.
    expect(document.body.textContent ?? "").not.toContain("terhubung");

    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:SPX");
    const status = screen.getByTestId("cross-asset-data-status");
    // D160: this line is about the *production provider mapping*, stated
    // separately from verified capability evidence.
    expect(status).toHaveTextContent("Provider produksi belum ditetapkan");
    expect(status.getAttribute("data-status")).toBe("PROVIDER_NOT_AVAILABLE");
  });

  it("fabricates no price for an unavailable instrument", async () => {
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:BRENTUSD");
    const notice = screen.getByTestId("cross-asset-notice");
    // nothing that could be read as a quoted level
    expect(notice.textContent).not.toMatch(/\d+[.,]\d{2,}/);
  });

  it("still analyzes crypto normally", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(
      (await import("../fixtures/analysisV3")).buildAnalysisV3Fixture(),
    );
    await renderLoaded();

    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:SPX");
    expect(screen.getByTestId("cross-asset-notice")).toBeInTheDocument();

    await userEvent.selectOptions(marketSelect(), "CRYPTO:ETHUSDT");
    expect(screen.queryByTestId("cross-asset-notice")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Analisis Signal/i }));
    await waitFor(() => expect(fetchAnalysisV3Mock).toHaveBeenCalledTimes(1));
    expect(fetchAnalysisV3Mock.mock.calls[0][0].symbol).toBe("ETHUSDT");
  });

  it("degrades to crypto-only when the catalog cannot be loaded", async () => {
    fetchCatalogMock.mockRejectedValue(new Error("offline"));
    render(<SignalAiPage />);

    await waitFor(() => expect(fetchCatalogMock).toHaveBeenCalled());
    const labels = [...marketSelect().querySelectorAll("option")].map(
      (o) => o.getAttribute("value"),
    );
    // no invented instrument list; the accepted crypto universe is intact
    expect(labels).toEqual(SUPPORTED_SYMBOLS.map((s) => `CRYPTO:${s}`));
  });

  // -- 14. mobile + desktop selector behaviour ------------------------------

  it("uses one native grouped control on both mobile and desktop", async () => {
    await renderLoaded();
    const select = marketSelect();

    // A native <select> with <optgroup> is the same element at every
    // viewport: the platform supplies the mobile picker, so there is no
    // second mobile-only control that could drift from this one.
    expect(select.tagName).toBe("SELECT");
    expect(select.multiple).toBe(false);
    expect(document.querySelectorAll('[id="v3-symbol-select"]')).toHaveLength(1);
    expect(screen.getAllByLabelText("Pasar")).toHaveLength(1);

    for (const group of select.querySelectorAll("optgroup")) {
      expect(group.getAttribute("label")).toBeTruthy();
      expect(within(group as unknown as HTMLElement).queryAllByRole("option").length)
        .toBeGreaterThan(0);
    }
  });

  it("keeps the selection working via the keyboard", async () => {
    await renderLoaded();
    const select = marketSelect();
    select.focus();
    expect(document.activeElement).toBe(select);
    await userEvent.selectOptions(select, "CROSS_ASSET:DAX40");
    expect(select.value).toBe("CROSS_ASSET:DAX40");
  });
});

describe("D160 capability wording", () => {
  it("exposes Silver as verified daily reference without an M15 claim", async () => {
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:XAGUSD");
    expect(screen.getByTestId("cross-asset-capability")).toHaveTextContent(
      "Harga referensi harian terverifikasi",
    );
    expect(screen.getByLabelText("Timeframe")).toHaveValue("DAILY_REFERENCE");
    expect(screen.getByTestId("cross-asset-capability")).not.toHaveTextContent("M15");
  });

  it("distinguishes a mapped provider whose runtime is inactive", async () => {
    fetchCatalogMock.mockResolvedValueOnce({
      ...CATALOG,
      instruments: CATALOG.instruments.map((item) =>
        item.instrument === "XAGUSD"
          ? { ...item, data_status: "PROVIDER_NOT_AVAILABLE" as const }
          : item,
      ),
    });
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:XAGUSD");
    expect(screen.getByTestId("cross-asset-data-status")).toHaveTextContent(
      "Provider sudah dipetakan, runtime belum aktif",
    );
  });

  it("does not contradict the production provider mapping", async () => {
    await renderLoaded();

    // WTI: no frozen production provider, but a verified daily reference
    // series. Both facts are stated, separately, without contradiction.
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:WTIUSD");
    expect(screen.getByTestId("cross-asset-data-status")).toHaveTextContent(
      "Provider produksi belum ditetapkan",
    );
    expect(screen.getByTestId("cross-asset-capability")).toHaveTextContent(
      "Harga referensi harian terverifikasi",
    );
    // the old contradictory phrasing is gone
    const notice = screen.getByTestId("cross-asset-notice");
    expect(notice.textContent).not.toContain("Provider belum tersedia");
  });

  it("states no verified capability when there genuinely is none", async () => {
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:SPX");
    expect(screen.getByTestId("cross-asset-capability")).toHaveTextContent(
      "Belum ada kapabilitas terverifikasi",
    );
  });

  it("names the probed timeframe rather than claiming intraday", async () => {
    fetchCatalogMock.mockResolvedValue({
      ...CATALOG,
      instruments: [
        ...CATALOG.instruments.filter((i) => i.instrument !== "EURUSD"),
        entry("EURUSD", "EUR/USD", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA", [
          evidence("EURUSD", "INTRADAY_CANDLES", "M15", "TWELVE_DATA"),
        ]),
      ],
    });
    render(<SignalAiPage />);
    await waitFor(() => expect(groupLabels(marketSelect()).length).toBe(5));

    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:EURUSD");
    const capability = screen.getByTestId("cross-asset-capability");
    expect(capability).toHaveTextContent("Data M15 terverifikasi");
    // one M15 probe must not be worded as blanket intraday support
    expect(capability.textContent).not.toContain("Data intraday tersedia");
    // word-boundary, since "Data M1" is a prefix of "Data M15"
    for (const other of ["M1", "M5", "M30", "H1", "H4", "D1"]) {
      expect(capability.textContent).not.toMatch(
        new RegExp(`Data ${other}\\b`),
      );
    }
  });

  it("never shows a price, signal or performance figure", async () => {
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:BRENTUSD");
    const notice = screen.getByTestId("cross-asset-notice");
    expect(notice.textContent).not.toMatch(/\d+[.,]\d{2,}/);
    for (const forbidden of ["BUY", "SELL", "Win Rate", "win rate",
                             "Akurasi", "Signal Coverage"]) {
      expect(notice.textContent).not.toContain(forbidden);
    }
  });

  it("does not call any provider or candle endpoint while rendering", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:WTIUSD");

    for (const call of fetchSpy.mock.calls) {
      const url = String(call[0]);
      expect(url).not.toContain("/candles");
      expect(url).not.toContain("twelvedata");
      expect(url).not.toContain("alphavantage");
      expect(url).not.toContain("financialmodelingprep");
    }
    fetchSpy.mockRestore();
  });
});

describe("D161 evidence contract at the BFF boundary", () => {
  const valid = {
    provider: "ALPHA_VANTAGE",
    instrument: "WTIUSD",
    data_kind: "DAILY_REFERENCE",
    timeframe: null,
    scope: "CONTROLLED_PREFLIGHT",
    verified_in: "D159",
  };

  it("accepts a well-formed record", () => {
    expect(capabilityEvidenceSchema.safeParse(valid).success).toBe(true);
    expect(
      capabilityEvidenceSchema.safeParse({
        ...valid,
        provider: "TWELVE_DATA",
        instrument: "EURUSD",
        data_kind: "INTRADAY_CANDLES",
        timeframe: "M15",
      }).success,
    ).toBe(true);
  });

  it.each([
    ["unknown provider", { provider: "YAHOO" }],
    ["blank verified_in", { verified_in: "  " }],
    ["wrong scope", { scope: "ASSUMED" }],
    ["UNAVAILABLE stored as evidence", { data_kind: "UNAVAILABLE" }],
    [
      "intraday without a timeframe",
      { data_kind: "INTRADAY_CANDLES", timeframe: null },
    ],
    [
      "intraday claiming D1",
      { data_kind: "INTRADAY_CANDLES", timeframe: "D1" },
    ],
    [
      "intraday with a non-canonical timeframe",
      { data_kind: "INTRADAY_CANDLES", timeframe: "W1" },
    ],
    ["D1 candles without D1", { data_kind: "D1_CANDLES", timeframe: "M15" }],
    ["daily reference with a timeframe", { timeframe: "M15" }],
    [
      "spot quote with a timeframe",
      { data_kind: "SPOT_QUOTE", timeframe: "H1" },
    ],
  ])("rejects %s", (_label, override) => {
    expect(
      capabilityEvidenceSchema.safeParse({ ...valid, ...override }).success,
    ).toBe(false);
  });

  it("drops a whole catalog carrying malformed evidence", () => {
    const poisoned = {
      ...CATALOG,
      instruments: CATALOG.instruments.map((instrument) =>
        instrument.instrument === "WTIUSD"
          ? {
              ...instrument,
              // an M15 probe cannot be evidence of daily reference data
              verified_capabilities: [{ ...valid, timeframe: "M15" }],
            }
          : instrument,
      ),
    };
    expect(crossAssetCatalogSchema.safeParse(poisoned).success).toBe(false);
  });

  it("rejects evidence filed under a different parent instrument", () => {
    const poisoned = {
      ...CATALOG,
      instruments: CATALOG.instruments.map((instrument) =>
        instrument.instrument === "WTIUSD"
          ? {
              ...instrument,
              verified_capabilities: [
                { ...valid, instrument: "BRENTUSD" },
              ],
            }
          : instrument,
      ),
    };

    const parsed = crossAssetCatalogSchema.safeParse(poisoned);
    expect(parsed.success).toBe(false);
    if (!parsed.success) {
      expect(parsed.error.issues).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            path: [
              "instruments",
              6,
              "verified_capabilities",
              0,
              "instrument",
            ],
          }),
        ]),
      );
    }
  });

  it("never renders a capability the contract would reject", async () => {
    // The BFF parses before the page ever sees the payload, so a bad
    // record cannot become a rendered claim.
    await renderLoaded();
    await userEvent.selectOptions(marketSelect(), "CROSS_ASSET:WTIUSD");
    const capability = screen.getByTestId("cross-asset-capability");
    expect(capability).toHaveTextContent("Harga referensi harian terverifikasi");
    expect(capability.textContent).not.toMatch(/M1|M5|M15|M30|H1|H4|D1/);
  });
});
