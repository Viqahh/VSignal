import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import {
  VALUE_TO_LABEL,
  marketGroupLabels,
  marketOptionLabels,
  marketTrigger,
  selectMarket,
  selectedTimeframe,
} from "../support/controls";
import SignalAiPage from "../../app/signal-ai/page";
import * as apiClient from "../../lib/api/client";
import {
  CAPABILITY_PROVIDERS,
  capabilityEvidenceSchema,
  crossAssetCatalogSchema,
  type CrossAssetCatalog,
} from "../../lib/contracts/crossAssets";
import {
  CROSS_ASSET_CALIBRATION_NOTICE,
  crossAssetProviderLabel,
} from "../../lib/product/crossAssetCopy";
import { SUPPORTED_SYMBOLS } from "../../lib/product/constants";
import { compatibleTimeframes, crossAssetOption } from "../../lib/product/markets";

const fetchAnalysisV3Mock = vi.hoisted(() => vi.fn());

vi.mock("../../lib/api/client", async () => {
  const actual = await vi.importActual<typeof apiClient>("../../lib/api/client");
  return {
    ...actual,
    fetchAnalysisV3Snapshot: vi.fn(async (...args: unknown[]) => ({
      data: await fetchAnalysisV3Mock(...args),
      captureToken: null,
      explanationToken: "test-explanation-token",
    })),
    fetchAnalysisV3SnapshotExplanation: vi.fn(async (artifact: unknown) => ({
      data: {
        analysis: artifact,
        ai_explanation: {
          status: "UNAVAILABLE",
          reason_code: "PROVIDER_UNAVAILABLE",
          provenance: null,
          sections: null,
          provider: null,
          model: null,
          latency_ms: null,
          token_usage: null,
        },
      },
      captureToken: null,
    })),
    fetchExplanationV3: vi.fn(async (...args: unknown[]) => ({
      data: {
        analysis: await fetchAnalysisV3Mock(...args),
        ai_explanation: {
          status: "UNAVAILABLE",
          reason_code: "PROVIDER_UNAVAILABLE",
          provenance: null,
          sections: null,
          provider: null,
          model: null,
          latency_ms: null,
          token_usage: null,
        },
      },
      captureToken: null,
    })),
    fetchCrossAssetCatalog: vi.fn(),
  };
});

const fetchCatalogMock = vi.mocked(apiClient.fetchCrossAssetCatalog);

const TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];

function evidence(
  instrument: string,
  data_kind: "INTRADAY_CANDLES" | "D1_CANDLES" | "SPOT_QUOTE" | "DAILY_REFERENCE",
  timeframe: string | null,
  provider: (typeof CAPABILITY_PROVIDERS)[number] = "ALPHA_VANTAGE",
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
    entry("NDX", "Nasdaq 100 (NDX cash index)", "INDEX", "PROVIDER_NOT_AVAILABLE", null),
    entry(
      "US100",
      "Nasdaq 100 (US100)",
      "INDEX",
      "PROVIDER_CONFIGURED",
      "CTRADER",
      TIMEFRAMES.map((timeframe) =>
        evidence(
          "US100",
          timeframe === "D1" ? "D1_CANDLES" : "INTRADAY_CANDLES",
          timeframe,
          "CTRADER",
        ),
      ),
    ),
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

async function renderLoaded() {
  render(<SignalAiPage />);
  // The catalog arrives asynchronously; the cross-asset groups only exist
  // once it has. Waiting on the rendered groups keeps this behavioural.
  await waitFor(async () =>
    expect((await marketGroupLabels()).length).toBe(5),
  );
}

describe("D156 supervisor market universe", () => {
  it("exposes every exact PASS timeframe and no extra option", () => {
    const capabilities = TIMEFRAMES.map((timeframe) =>
      evidence(
        "US100",
        timeframe === "D1" ? "D1_CANDLES" : "INTRADAY_CANDLES",
        timeframe,
        "CTRADER",
      ),
    );
    const option = crossAssetOption(
      entry(
        "US100",
        "Nasdaq 100 (US100)",
        "INDEX",
        "PROVIDER_CONFIGURED",
        "CTRADER",
        capabilities,
      ),
    );

    expect(compatibleTimeframes(option)).toEqual(TIMEFRAMES);
  });

  it("keeps US100 and NDX as separate market identities", async () => {
    await renderLoaded();
    const labels = await marketOptionLabels();

    // Both are listed, and neither borrows the other's evidence.
    expect(labels).toContain("Nasdaq 100 (US100)");
    expect(labels).toContain("Nasdaq 100 (NDX cash index)");

    const us100 = crossAssetOption(
      entry(
        "US100",
        "Nasdaq 100 (US100)",
        "INDEX",
        "PROVIDER_CONFIGURED",
        "CTRADER",
        TIMEFRAMES.map((timeframe) =>
          evidence(
            "US100",
            timeframe === "D1" ? "D1_CANDLES" : "INTRADAY_CANDLES",
            timeframe,
            "CTRADER",
          ),
        ),
      ),
    );
    const ndx = crossAssetOption(
      entry("NDX", "Nasdaq 100 (NDX cash index)", "INDEX", "PROVIDER_NOT_AVAILABLE", null, []),
    );

    expect(us100.analyzable).toBe(true);
    expect(compatibleTimeframes(us100)).toEqual(TIMEFRAMES);
    // The official index offers nothing, rather than quietly offering
    // the broker product's feed under its name.
    expect(ndx.analyzable).toBe(false);
    expect(ndx.provider).toBeNull();
    expect(compatibleTimeframes(ndx)).toEqual([]);
  });

  it("offers configured MT5 reference cells for live verification, excluding D1", () => {
    const option = crossAssetOption(
      entry("XAUUSD", "Gold", "METAL", "PROVIDER_CONFIGURED", "MT5_REFERENCE"),
    );
    expect(option.analyzable).toBe(true);
    expect(option.capabilities).toEqual([]);
    expect(compatibleTimeframes(option)).toEqual(TIMEFRAMES.slice(0, -1));
  });

  it("names the broker behind a provider id", () => {
    // "CTRADER" alone would leave the supervisor guessing whose price
    // they are reading, which is the whole point of the US100 identity.
    expect(crossAssetProviderLabel("CTRADER")).toBe("FP Markets cTrader");
    expect(crossAssetProviderLabel("TWELVE_DATA")).toBe("Twelve Data");
    expect(crossAssetProviderLabel(null)).toBe("Not assigned");
    expect(crossAssetProviderLabel("SOMETHING_NEW")).toBe("SOMETHING_NEW");
  });

  it("shows all five market groups", async () => {
    await renderLoaded();
    expect(await marketGroupLabels()).toEqual([
      "Crypto",
      "Forex",
      "Metals",
      "Energy",
      "Equity Indices",
    ]);
  });

  it("lists every requested supervisor market", async () => {
    await renderLoaded();
    const labels = await marketOptionLabels();
    for (const expected of [
      "BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT",
      "EUR/USD", "GBP/USD", "USD/JPY", "AUD/USD",
      "Gold (XAU/USD)", "Silver (XAG/USD)",
      "WTI Crude Oil", "Brent Crude Oil",
      "S&P 500", "Dow Jones Industrial Average", "DAX 40",
      // Two Nasdaq-100 identities, listed separately and named apart: the
      // official cash index and FP Markets' own CFD.
      "Nasdaq 100 (NDX cash index)", "Nasdaq 100 (US100)",
    ]) {
      expect(labels).toContain(expected);
    }
    expect(labels).toHaveLength(17);
  });

  it("never labels a cross-asset market 'coming soon'", async () => {
    await renderLoaded();
    await selectMarket("CROSS_ASSET:SPX");
    const page = document.body.textContent ?? "";
    for (const forbidden of ["coming soon", "Coming soon", "Segera hadir", "segera hadir"]) {
      expect(page).not.toContain(forbidden);
    }
  });

  // -- 13. cross-asset selection must NOT call crypto analysis --------------

  it("does not call the crypto v3 analysis for a cross-asset instrument", async () => {
    await renderLoaded();

    for (const instrument of ["EURUSD", "XAUUSD", "WTIUSD", "SPX", "DAX40"]) {
      await selectMarket(`CROSS_ASSET:${instrument}`);
      await userEvent.click(
        screen.getByRole("button", { name: /Run Signal Analysis/i }),
      );
      expect(fetchAnalysisV3Mock).not.toHaveBeenCalled();
    }
  });

  it("shows the calibration notice instead of a signal", async () => {
    await renderLoaded();
    await selectMarket("CROSS_ASSET:XAUUSD");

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

    await selectMarket("CROSS_ASSET:EURUSD");
    expect(screen.getByTestId("cross-asset-data-status")).toHaveTextContent(
      "Data provider configured",
    );
    // D157: configuration is not connectivity -- no "connected" claim.
    expect(document.body.textContent ?? "").not.toContain("connected");

    await selectMarket("CROSS_ASSET:SPX");
    const status = screen.getByTestId("cross-asset-data-status");
    // D160: this line is about the *production provider mapping*, stated
    // separately from verified capability evidence.
    expect(status).toHaveTextContent("Production provider not assigned");
    expect(status.getAttribute("data-status")).toBe("PROVIDER_NOT_AVAILABLE");
  });

  it("fabricates no price for an unavailable instrument", async () => {
    await renderLoaded();
    await selectMarket("CROSS_ASSET:BRENTUSD");
    const notice = screen.getByTestId("cross-asset-notice");
    // nothing that could be read as a quoted level
    expect(notice.textContent).not.toMatch(/\d+[.,]\d{2,}/);
  });

  it("still analyzes crypto normally", async () => {
    fetchAnalysisV3Mock.mockResolvedValue(
      (await import("../fixtures/analysisV3")).buildAnalysisV3Fixture(),
    );
    await renderLoaded();

    await selectMarket("CROSS_ASSET:SPX");
    expect(screen.getByTestId("cross-asset-notice")).toBeInTheDocument();

    await selectMarket("CRYPTO:ETHUSDT");
    expect(screen.queryByTestId("cross-asset-notice")).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Run Signal Analysis/i }));
    await waitFor(() => expect(fetchAnalysisV3Mock).toHaveBeenCalledTimes(1));
    expect(fetchAnalysisV3Mock.mock.calls[0][0].symbol).toBe("ETHUSDT");
  });

  it("degrades to crypto-only when the catalog cannot be loaded", async () => {
    fetchCatalogMock.mockRejectedValue(new Error("offline"));
    render(<SignalAiPage />);

    await waitFor(() => expect(fetchCatalogMock).toHaveBeenCalled());
    // no invented instrument list; the accepted crypto universe is intact
    expect(await marketOptionLabels()).toEqual(
      SUPPORTED_SYMBOLS.map((symbol) => VALUE_TO_LABEL[`CRYPTO:${symbol}`]),
    );
  });

  // -- 14. mobile + desktop selector behaviour ------------------------------

  it("uses one grouped control on both mobile and desktop", async () => {
    await renderLoaded();

    // One control at every viewport: there is no second mobile-only
    // selector that could drift from this one.
    expect(screen.getAllByRole("combobox", { name: "Market" })).toHaveLength(1);
    expect(document.querySelectorAll('[id="v3-symbol-select"]')).toHaveLength(1);

    const groups = await marketGroupLabels();
    expect(groups.every((label) => label.length > 0)).toBe(true);
    expect((await marketOptionLabels()).length).toBeGreaterThan(groups.length);
  });

  it("keeps the selection working via the keyboard", async () => {
    await renderLoaded();
    const trigger = marketTrigger();
    trigger.focus();
    expect(document.activeElement).toBe(trigger);

    // Opened, filtered and committed entirely from the keyboard.
    await userEvent.keyboard("{ArrowDown}");
    expect(trigger).toHaveAttribute("aria-expanded", "true");

    await userEvent.type(screen.getByLabelText("Search markets"), "DAX");
    await userEvent.keyboard("{Enter}");

    expect(trigger).toHaveTextContent("DAX 40");
    expect(trigger).toHaveAttribute("aria-expanded", "false");
    // Focus returns to the trigger, never stranded on a removed element.
    expect(document.activeElement).toBe(trigger);
  });
});

describe("D160 capability wording", () => {
  it("exposes Silver as verified daily reference without an M15 claim", async () => {
    await renderLoaded();
    await selectMarket("CROSS_ASSET:XAGUSD");
    expect(screen.getByTestId("cross-asset-capability")).toHaveTextContent(
      "Verified daily reference price",
    );
    expect(selectedTimeframe()).toBe("Daily reference");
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
    await selectMarket("CROSS_ASSET:XAGUSD");
    expect(screen.getByTestId("cross-asset-data-status")).toHaveTextContent(
      "Provider mapped; runtime not active",
    );
  });

  it("does not contradict the production provider mapping", async () => {
    await renderLoaded();

    // WTI: no frozen production provider, but a verified daily reference
    // series. Both facts are stated, separately, without contradiction.
    await selectMarket("CROSS_ASSET:WTIUSD");
    expect(screen.getByTestId("cross-asset-data-status")).toHaveTextContent(
      "Production provider not assigned",
    );
    expect(screen.getByTestId("cross-asset-capability")).toHaveTextContent(
      "Verified daily reference price",
    );
    // the old contradictory phrasing is gone
    const notice = screen.getByTestId("cross-asset-notice");
    expect(notice.textContent).not.toContain("Provider unavailable");
  });

  it("states no verified capability when there genuinely is none", async () => {
    await renderLoaded();
    await selectMarket("CROSS_ASSET:SPX");
    expect(screen.getByTestId("cross-asset-capability")).toHaveTextContent(
      "No verified capability",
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
    await waitFor(async () => expect((await marketGroupLabels()).length).toBe(5));

    await selectMarket("CROSS_ASSET:EURUSD");
    const capability = screen.getByTestId("cross-asset-capability");
    expect(capability).toHaveTextContent("Verified M15 data");
    // one M15 probe must not be worded as blanket intraday support
    expect(capability.textContent).not.toContain("Intraday data available");
    // word-boundary, since "M1 data" can overlap nearby labels.
    for (const other of ["M1", "M5", "M30", "H1", "H4", "D1"]) {
      expect(capability.textContent).not.toMatch(
        new RegExp(`Verified ${other} data\\b`),
      );
    }
  });

  it("never shows a price, signal or performance figure", async () => {
    await renderLoaded();
    await selectMarket("CROSS_ASSET:BRENTUSD");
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
    await selectMarket("CROSS_ASSET:WTIUSD");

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

  it("keeps broker capture distinct from vendor preflight", () => {
    expect(capabilityEvidenceSchema.safeParse({ ...valid, provider: "MT5_BROKER",
      scope: "AUTHORIZED_BROKER_CAPTURE" }).success).toBe(true);
    expect(capabilityEvidenceSchema.safeParse({ ...valid, provider: "MT5_BROKER" }).success).toBe(false);
    expect(capabilityEvidenceSchema.safeParse({ ...valid,
      scope: "AUTHORIZED_BROKER_CAPTURE" }).success).toBe(false);
    expect(capabilityEvidenceSchema.safeParse({ ...valid, provider: "MT5_REFERENCE",
      scope: "RUNTIME_OBSERVATION" }).success).toBe(true);
    expect(capabilityEvidenceSchema.safeParse({ ...valid, provider: "MT5_REFERENCE" }).success).toBe(false);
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
    await selectMarket("CROSS_ASSET:WTIUSD");
    const capability = screen.getByTestId("cross-asset-capability");
    expect(capability).toHaveTextContent("Verified daily reference price");
    expect(capability.textContent).not.toMatch(/M1|M5|M15|M30|H1|H4|D1/);
  });
});
