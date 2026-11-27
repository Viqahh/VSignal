import { test, expect } from "@playwright/test";
import { CAPABILITY_PROVIDERS } from "../../lib/contracts/crossAssets";
import {
  expectSelectedTimeframe,
  marketTrigger,
  openMarketList,
  expectTimeframeLocked,
  selectMarket,
  selectTimeframe,
  timeframeLabels,
} from "./support/controls";

/**
 * A9C (D128) supervisor Signal AI demo E2E. Every engine call is stubbed
 * at the BFF boundary -- no live Binance/Alpha Vantage/Gemini request is
 * ever made by this suite.
 */

const CANDLE = {
  provider: "BINANCE",
  market: "CRYPTO",
  symbol: "BTCUSDT",
  timeframe: "H1",
  open_time: "2026-09-21T14:00:00Z",
  close_time: "2026-09-21T14:59:59.999Z",
  open: "80100.00000000",
  high: "80500.00000000",
  low: "80000.00000000",
  close: "80380.01000000",
  volume: "125.50000000",
  quote_volume: "10093500.00000000",
  trade_count: 4210,
  is_closed: true,
  fetched_at: "2026-09-21T15:00:05Z",
};

const FEATURES = {
  feature_version: "features-v0.2",
  symbol: "BTCUSDT",
  timeframe: "H1",
  open_time: "2026-09-21T14:00:00Z",
  ema20: 80200.5,
  ema50: 79800.25,
  ema100: 79000.1,
  ema20_slope: 0.002,
  ema50_slope: 0.0015,
  close_vs_ema20: 0.0022,
  close_vs_ema50: 0.0072,
  close_vs_ema100: 0.0175,
  rsi14: 58.4,
  atr14: 320.5,
  atr14_pct: 0.004,
  bb_middle20: 80100,
  bb_upper20_2: 80900,
  bb_lower20_2: 79300,
  bb_position20: 0.62,
  bb_width20: 0.02,
  return_volatility20: 0.012,
  adx14: 24.1,
  plus_di14: 28.4,
  minus_di14: 15.2,
  structure_high20: 80900,
  structure_low20: 79200,
  distance_to_structure_high20: 519.99,
  distance_to_structure_low20: 1180.01,
  breakout_high20: false,
  breakdown_low20: false,
  volume_change_1: 0.05,
  volume_zscore20: 0.8,
  return_1: 0.001,
  return_3: 0.003,
  return_12: 0.012,
  return_24h_equivalent: 0.024,
  is_ready: true,
};

const MARKET_OVERVIEW = {
  symbol: "BTCUSDT",
  timeframe: "H1",
  latest_closed_candle: CANDLE,
  features: FEATURES,
  market_data_as_of: "2026-09-21T15:00:05Z",
  market_data_provider: "BINANCE",
};

const RISK_DECISION = {
  risk_version: "risk-v0.3",
  strategy_family: "TREND_FOLLOWING",
  strategy_version: "trend-following-v0.1",
  feature_version: "features-v0.2",
  symbol: "BTCUSDT",
  timeframe: "H1",
  analysis_open_time: "2026-09-21T14:00:00Z",
  trading_style: "DAY_TRADE",
  candidate_direction: "BUY",
  direction: "BUY",
  analysis_price: "80380.01000000",
  entry: "80400.00000000",
  atr14: "320.50000000",
  structure_reference: "79200.00000000",
  structure_stop: "79150.00000000",
  minimum_stop: "79920.00000000",
  risk_distance: "1250.00000000",
  max_allowed_risk_distance: "1602.50000000",
  stop: "79150.00000000",
  targets: [
    { level: 1, price: "82900.00000000", rr: 2 },
    { level: 2, price: "84150.00000000", rr: 3 },
    { level: 3, price: "85400.00000000", rr: 4 },
  ],
  holding_horizon_seconds: 43200,
  expires_at: "2026-09-22T03:00:00Z",
  signal_strength: 75,
  confidence: null,
  risk_reasons: [],
};

function trendFollowingResult() {
  return {
    contract_version: "decision-support-analysis-v0.3",
    trading_style: "DAY_TRADE",
    requested_strategy_family: "TREND_FOLLOWING",
    selected_strategy_family: "TREND_FOLLOWING",
    market_overview: MARKET_OVERVIEW,
    strategy_analysis: {
      status: "AVAILABLE",
      decision: {
        strategy_family: "TREND_FOLLOWING",
        strategy_version: "trend-following-v0.1",
        feature_version: "features-v0.2",
        symbol: "BTCUSDT",
        timeframe: "H1",
        analysis_open_time: "2026-09-21T14:00:00Z",
        direction: "BUY",
        strategy_score: 6,
        max_abs_strategy_score: 8,
        signal_strength: 75,
        confidence: null,
        contributions: [{ rule_id: "EMA_STACK_BULL", score: 3 }],
        quality_reasons: [],
      },
      unavailable_reason: null,
      routing_audit: null,
      news_evidence: null,
    },
    risk_scenario: {
      status: "AVAILABLE",
      analysis_price: "80380.01000000",
      reference_entry: "80400.00000000",
      entry_source: "BINANCE_SPOT_LAST_TRADE",
      entry_as_of: "2026-09-21T15:00:10Z",
      decision: RISK_DECISION,
    },
    versions: {
      contract_version: "decision-support-analysis-v0.3",
      feature_version: "features-v0.2",
      strategy_version: "trend-following-v0.1",
      risk_version: "risk-v0.3",
      router_version: null,
    },
  };
}

function autoRoutedResult() {
  const base = trendFollowingResult();
  return {
    ...base,
    requested_strategy_family: "AUTO",
    selected_strategy_family: "BREAKOUT",
    strategy_analysis: {
      ...base.strategy_analysis,
      decision: {
        ...base.strategy_analysis.decision,
        strategy_family: "BREAKOUT",
        strategy_version: "breakout-v0.1",
        strategy_score: 4,
        max_abs_strategy_score: 6,
        signal_strength: 66,
        contributions: [{ rule_id: "BREAKOUT_HIGH20", score: 2 }],
      },
      routing_audit: {
        router_version: "auto-router-v0.1",
        selection_reason: "BREAKOUT_REGIME",
        news_status: "UNAVAILABLE",
        news_degradation_reason: "NO_FRESH_RELEVANT_NEWS",
      },
    },
    versions: {
      ...base.versions,
      strategy_version: "breakout-v0.1",
      router_version: "auto-router-v0.1",
    },
  };
}

function newsScorelessResult() {
  const base = trendFollowingResult();
  return {
    ...base,
    requested_strategy_family: "NEWS",
    selected_strategy_family: "NEWS",
    strategy_analysis: {
      ...base.strategy_analysis,
      decision: {
        ...base.strategy_analysis.decision,
        strategy_family: "NEWS",
        strategy_version: "news-event-response-v0.1",
        direction: "SELL",
        strategy_score: null,
        max_abs_strategy_score: null,
        signal_strength: null,
        contributions: [],
      },
      news_evidence: {
        event: {
          event_id:
            "066d9890a4dd664d0344d3dd098246e86427dabefa9695173fcece9645739df2",
          symbol: "BTCUSDT",
          provider: "ALPHA_VANTAGE_NEWS_SENTIMENT",
          source: "Cointelegraph",
          title: "Example market report",
          url: "https://example.test/article",
          published_at: "2026-09-21T15:08:17Z",
          fetched_at: "2026-09-21T15:57:19Z",
        },
        reaction_anchor_close_time: "2026-09-21T14:59:59.999Z",
        reaction_anchor_close: "80380.01000000",
        news_reaction_return: "-0.00420000",
      },
    },
    versions: {
      ...base.versions,
      strategy_version: "news-event-response-v0.1",
    },
  };
}

function noTradeNoEntryResult() {
  const base = trendFollowingResult();
  return {
    ...base,
    strategy_analysis: {
      ...base.strategy_analysis,
      decision: {
        ...base.strategy_analysis.decision,
        direction: "NO_TRADE",
        strategy_score: 1,
        signal_strength: 12,
        quality_reasons: ["SCORE_BELOW_BUY_SELL_THRESHOLD"],
      },
    },
    risk_scenario: {
      status: "UNAVAILABLE_NO_REFERENCE_ENTRY",
      analysis_price: "80380.01000000",
      reference_entry: null,
      entry_source: null,
      entry_as_of: null,
      decision: null,
    },
  };
}

function explanationResponse(analysis: unknown) {
  return {
    analysis,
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
  };
}

const V3_EXPLANATION_TOKEN =
  `es1.ANALYSIS_V3.9999999999.${"e".repeat(64)}.fake-e2e-mac`;
const CROSS_EXPLANATION_TOKEN =
  `es1.CROSS_ASSET_ANALYSIS.9999999999.${"f".repeat(64)}.fake-e2e-mac`;

async function stubCryptoAnalysis(
  page: import("@playwright/test").Page,
  analysis: unknown,
  requestedUrls?: string[],
) {
  await page.route("**/api/v3/analysis/**", async (route) => {
    requestedUrls?.push(route.request().url());
    await route.fulfill({
      json: analysis,
      headers: { "X-VSignal-Explanation-Snapshot": V3_EXPLANATION_TOKEN },
    });
  });
  await page.route("**/api/snapshot-explanations/analysis-v3", async (route) => {
    await route.fulfill({ json: explanationResponse(analysis) });
  });
}


/**
 * D156/D157: the server-owned cross-asset catalog. Stubbed at the BFF
 * boundary like every other engine call in this suite, so no engine and
 * no vendor is contacted.
 */
const CROSS_ASSET_TIMEFRAMES = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];

function crossAssetEntry(
  instrument: string,
  display_name: string,
  asset_class: "FOREX" | "METAL" | "ENERGY" | "INDEX",
  data_status: "PROVIDER_CONFIGURED" | "PROVIDER_NOT_AVAILABLE",
  provider: string | null,
  verified_capabilities: Array<{
    provider: (typeof CAPABILITY_PROVIDERS)[number];
    instrument: string;
    data_kind: "INTRADAY_CANDLES" | "D1_CANDLES" | "DAILY_REFERENCE";
    timeframe: string | null;
    scope: "CONTROLLED_PREFLIGHT";
    verified_in: string;
  }> = [],
) {
  return {
    instrument,
    display_name,
    asset_class,
    quote_currency: asset_class === "INDEX" ? null : "USD",
    denominated_in: asset_class === "INDEX" && instrument === "DAX40" ? "EUR" : "USD",
    supported_timeframes: CROSS_ASSET_TIMEFRAMES,
    volume_semantics:
      asset_class === "ENERGY" ? "UNKNOWN" : "NO_EXCHANGE_VOLUME",
    data_status,
    provider,
    provider_note: null,
    verified_capabilities,
    market_available: true,
  };
}

function capability(
  provider: (typeof CAPABILITY_PROVIDERS)[number],
  instrument: string,
  data_kind: "INTRADAY_CANDLES" | "D1_CANDLES" | "DAILY_REFERENCE",
  timeframe: string | null,
  verified_in: string,
) {
  return {
    provider,
    instrument,
    data_kind,
    timeframe,
    scope: "CONTROLLED_PREFLIGHT" as const,
    verified_in,
  };
}

function crossAssetAnalysisResult() {
  return {
    contract_version: "cross-asset-analysis-v0.1",
    feature_version: "cross-asset-features-v0.1",
    risk_version: "cross-asset-risk-v0.1",
    instrument: "EURUSD",
    asset_class: "FOREX",
    timeframe: "M15",
    data_shape: "OHLC",
    direction: "BUY",
    signal_strength: 100,
    confidence: null,
    strategy_requested: "AUTO",
    strategy_used: "TREND_FOLLOWING",
    style: "DAY_TRADE",
    market_state: "TRENDING_UP",
    indicators: [
      {
        indicator: "MA20_RELATION",
        value: "0.012",
        bias: "BULLISH",
        score: 2,
        description: "Price versus 20-observation mean",
      },
      {
        indicator: "MA50_RELATION",
        value: "0.01",
        bias: "BULLISH",
        score: 2,
        description: "Short versus long mean",
      },
      {
        indicator: "MA20_SLOPE",
        value: "0.002",
        bias: "BULLISH",
        score: 2,
        description: "20-observation mean slope",
      },
    ],
    entry: "1.125",
    stop_loss: "1.12",
    take_profit: "1.134",
    generated_at: "2026-09-23T12:00:00Z",
    latest_observation: "2026-09-23T11:30:00Z",
    provider: "TWELVE_DATA",
    data_semantics: "Real closed OHLC bars; volume is not used.",
    capability_provenance: capability(
      "TWELVE_DATA", "EURUSD", "INTRADAY_CANDLES", "M15", "D163A1",
    ),
    explanation: {
      status: "DETERMINISTIC_FALLBACK",
      summary: "BUY was produced by deterministic trend rules.",
      points: ["closed OHLC bars", "Price versus 20-observation mean"],
    },
  };
}

const CROSS_ASSET_CATALOG = {
  count: 12,
  supported_timeframes: CROSS_ASSET_TIMEFRAMES,
  instruments: [
    crossAssetEntry("EURUSD", "EUR/USD", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA", [capability("TWELVE_DATA", "EURUSD", "INTRADAY_CANDLES", "M15", "D163A1")]),
    crossAssetEntry("GBPUSD", "GBP/USD", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA", [capability("TWELVE_DATA", "GBPUSD", "INTRADAY_CANDLES", "M15", "D163A1")]),
    crossAssetEntry("USDJPY", "USD/JPY", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA", [capability("TWELVE_DATA", "USDJPY", "INTRADAY_CANDLES", "M15", "D163A1")]),
    crossAssetEntry("AUDUSD", "AUD/USD", "FOREX", "PROVIDER_CONFIGURED", "TWELVE_DATA", [capability("TWELVE_DATA", "AUDUSD", "INTRADAY_CANDLES", "M15", "D163A1")]),
    crossAssetEntry("XAUUSD", "Gold (XAU/USD)", "METAL", "PROVIDER_CONFIGURED", "TWELVE_DATA", [capability("TWELVE_DATA", "XAUUSD", "INTRADAY_CANDLES", "M15", "D163A1")]),
    crossAssetEntry("XAGUSD", "Silver (XAG/USD)", "METAL", "PROVIDER_CONFIGURED", "TWELVE_DATA", [capability("ALPHA_VANTAGE", "XAGUSD", "DAILY_REFERENCE", null, "D163D")]),
    crossAssetEntry("WTIUSD", "WTI Crude Oil", "ENERGY", "PROVIDER_NOT_AVAILABLE", null, [capability("ALPHA_VANTAGE", "WTIUSD", "DAILY_REFERENCE", null, "D162")]),
    crossAssetEntry("BRENTUSD", "Brent Crude Oil", "ENERGY", "PROVIDER_NOT_AVAILABLE", null, [capability("ALPHA_VANTAGE", "BRENTUSD", "DAILY_REFERENCE", null, "D162")]),
    crossAssetEntry("SPX", "S&P 500", "INDEX", "PROVIDER_CONFIGURED", "FMP", [capability("FMP", "SPX", "D1_CANDLES", "D1", "D163A")]),
    crossAssetEntry("NDX", "Nasdaq 100", "INDEX", "PROVIDER_NOT_AVAILABLE", null),
    crossAssetEntry("DJI", "Dow Jones Industrial Average", "INDEX", "PROVIDER_CONFIGURED", "FMP", [capability("FMP", "DJI", "D1_CANDLES", "D1", "D163A")]),
    crossAssetEntry("DAX40", "DAX 40", "INDEX", "PROVIDER_NOT_AVAILABLE", null),
  ],
};

/** Serve the catalog and report whether the page asked for it. */
async function stubCrossAssetCatalog(page: import("@playwright/test").Page) {
  await page.route("**/api/cross-assets", async (route) => {
    await route.fulfill({ json: CROSS_ASSET_CATALOG });
  });
}

/** Option labels inside one <optgroup> of the grouped market selector. */
/**
 * Option labels inside one group of the D163G market combobox.
 *
 * The list is opened to read it and closed again afterwards: leaving it
 * open would cover the rest of the page and make the next click land on
 * the dropdown instead of the control the test meant to press.
 */
async function groupOptions(
  page: import("@playwright/test").Page,
  groupLabel: string,
): Promise<string[]> {
  await openMarketList(page);
  const labels = await page.evaluate((label) => {
    const groups = [...document.querySelectorAll('[role="listbox"] > li')];
    const group = groups.find(
      (candidate) => candidate.querySelector("p")?.textContent?.trim() === label,
    );
    return [...(group?.querySelectorAll('[role="option"]') ?? [])].map(
      (option) => option.textContent?.trim() ?? "",
    );
  }, groupLabel);
  await page.keyboard.press("Escape");
  await expect(marketTrigger(page)).toHaveAttribute("aria-expanded", "false");
  return labels;
}

test.describe("A9C supervisor Signal AI demo", () => {
  test("Scenario 1: the page exposes the full accepted A9 selection universe", async ({
    page,
  }) => {
    await stubCrossAssetCatalog(page);
    await page.goto("/signal-ai");

    await expect(
      page.getByRole("heading", { name: "Signal AI", level: 1 }),
    ).toBeVisible();

    // D156 replaced the crypto-only "Simbol" dropdown with the grouped
    // "Market" selector over the whole supervisor universe. The accepted A9
    // crypto universe inside it is unchanged -- still exactly four symbols,
    // in the accepted order.
    await expect(marketTrigger(page)).toBeVisible();
    await expect
      .poll(() => groupOptions(page, "Crypto"))
      .toEqual(["BTC/USDT", "ETH/USDT", "BNB/USDT", "SOL/USDT"]);
    expect(await timeframeLabels(page)).toEqual([
      "M1",
      "M5",
      "M15",
      "M30",
      "H1",
      "H4",
      "D1",
    ]);
    await expect(page.getByLabel("Trading Style").locator("option")).toHaveText(
      ["Scalping", "Day Trade", "Swing", "Position"],
    );
    await expect(page.getByLabel("Strategy").locator("option")).toHaveText([
      "Auto",
      "Trend Following",
      "Mean Reversion",
      "Breakout",
      "News",
      "Systematic Quant",
    ]);

    // D156 cross-asset groups, in the fixed supervisor order.
    expect(await groupOptions(page, "Forex")).toEqual([
      "EUR/USD",
      "GBP/USD",
      "USD/JPY",
      "AUD/USD",
    ]);
    expect(await groupOptions(page, "Metals")).toEqual([
      "Gold (XAU/USD)",
      "Silver (XAG/USD)",
    ]);
    expect(await groupOptions(page, "Energy")).toEqual([
      "WTI Crude Oil",
      "Brent Crude Oil",
    ]);
    expect(await groupOptions(page, "Equity Indices")).toEqual([
      "S&P 500",
      "Nasdaq 100",
      "Dow Jones Industrial Average",
      "DAX 40",
    ]);

    await expect(page.getByTestId("signal-ai-disclosure")).toContainText(
      "Victory AI is a decision-support system.",
    );
  });

  test("Scenario 2: TREND_FOLLOWING request forwards exact query inputs and renders BUY + risk", async ({
    page,
  }) => {
    const requestedUrls: string[] = [];
    await stubCryptoAnalysis(page, trendFollowingResult(), requestedUrls);

    await page.goto("/signal-ai");
    await page.getByLabel("Strategy").selectOption("TREND_FOLLOWING");
    await page.getByRole("button", { name: "Run Signal Analysis" }).click();

    await expect(page.getByTestId("signal-direction")).toHaveText("BUY");
    await expect(page.getByTestId("signal-strength")).toContainText("75 / 100");

    expect(requestedUrls).toHaveLength(1);
    const url = new URL(requestedUrls[0]);
    expect(url.pathname).toBe("/api/v3/analysis/BTCUSDT");
    expect(url.searchParams.get("timeframe")).toBe("H1");
    expect(url.searchParams.get("trading_style")).toBe("DAY_TRADE");
    expect(url.searchParams.get("strategy_family")).toBe("TREND_FOLLOWING");

    // D141: the three primary risk values a user acts on.
    const risk = page.getByTestId("risk-available");
    await expect(risk).toContainText("Entry");
    await expect(risk).toContainText("Stop Loss (SL)");
    await expect(risk).toContainText("Take Profit (TP)");
    await expect(risk).toContainText("Expires At");

    // Exactly one Take Profit is shown, and it is the contract's level-1
    // target. TP2/TP3 stay in the payload and out of the interface.
    await expect(risk.getByTestId("risk-target-value")).toContainText("82,900");
    for (const label of ["TP1", "TP2", "TP3"]) {
      await expect(risk.getByText(label, { exact: true })).toHaveCount(0);
    }
    await expect(page.getByText("84,150")).toHaveCount(0);
    await expect(page.getByText("85,400")).toHaveCount(0);

    await expect(page.getByTestId("signal-strength-disclosure")).toContainText(
      "Signal Strength is not a win probability.",
    );
  });

  test("Scenario 3: AUTO shows requested vs selected and the selection reason", async ({
    page,
  }) => {
    await stubCryptoAnalysis(page, autoRoutedResult());

    await page.goto("/signal-ai");
    await page.getByRole("button", { name: "Run Signal Analysis" }).click();

    await expect(page.getByTestId("requested-family")).toHaveText("Auto");
    await expect(page.getByTestId("selected-family")).toHaveText("Breakout");
    await expect(page.getByTestId("auto-selected-line")).toContainText(
      "Auto selected",
    );
    await expect(page.getByTestId("auto-selected-line")).toContainText(
      "Breakout",
    );
    await expect(page.getByText("auto-router-v0.1")).toBeVisible();
    await expect(page.getByTestId("news-status")).toHaveText("UNAVAILABLE");
  });

  test("Scenario 4: NEWS is scoreless -- never a fabricated zero", async ({
    page,
  }) => {
    await stubCryptoAnalysis(page, newsScorelessResult());

    await page.goto("/signal-ai");
    await page.getByLabel("Strategy").selectOption("NEWS");
    await page.getByRole("button", { name: "Run Signal Analysis" }).click();

    await expect(page.getByTestId("signal-direction")).toHaveText("SELL");
    await expect(
      page.getByTestId("signal-strength-not-applicable"),
    ).toContainText("does not use a score");
    await expect(page.getByTestId("signal-strength")).toHaveCount(0);
    await expect(page.getByText("0 / 100")).toHaveCount(0);
    await expect(page.getByText("provider sentiment")).toBeVisible();
  });

  test("Scenario 5: NO_TRADE stays NO_TRADE and unavailable risk shows its real reason", async ({
    page,
  }) => {
    await stubCryptoAnalysis(page, noTradeNoEntryResult());

    await page.goto("/signal-ai");
    await page.getByRole("button", { name: "Run Signal Analysis" }).click();

    await expect(page.getByTestId("signal-direction")).toHaveText("NO_TRADE");
    await expect(page.getByText("HOLD", { exact: true })).toHaveCount(0);
    await expect(page.getByTestId("risk-unavailable")).toContainText(
      "authoritative reference entry is unavailable",
    );
    await expect(page.getByTestId("risk-available")).toHaveCount(0);
  });

  test("Scenario 6: changing a selection invalidates the displayed result", async ({
    page,
  }) => {
    await stubCryptoAnalysis(page, trendFollowingResult());

    await page.goto("/signal-ai");
    await page.getByRole("button", { name: "Run Signal Analysis" }).click();
    await expect(page.getByTestId("signal-direction")).toBeVisible();

    await selectTimeframe(page, "H4");
    await expect(page.getByTestId("signal-direction")).toHaveCount(0);
  });

  test("Scenario 7: the accepted legacy pages still work", async ({ page }) => {
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Analysis", level: 1 }),
    ).toBeVisible();
    await page.goto("/scanner");
    await expect(
      page.getByRole("button", { name: "Run Scanner" }),
    ).toBeVisible();
    await page.goto("/chart-review");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.goto("/history");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });

  test("Scenario 8: usable on a mobile viewport", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await stubCrossAssetCatalog(page);
    await stubCryptoAnalysis(page, trendFollowingResult());

    await page.goto("/signal-ai");
    await expect(page.getByLabel("Strategy")).toBeVisible();
    // D156: the grouped market selector is one native control, so it is
    // the same element on mobile -- visible, single, and fully grouped.
    await expect(marketTrigger(page)).toBeVisible();
    await expect(page.locator("#v3-symbol-select")).toHaveCount(1);
    await expect
      .poll(() => groupOptions(page, "Equity Indices"))
      .toEqual([
        "S&P 500",
        "Nasdaq 100",
        "Dow Jones Industrial Average",
        "DAX 40",
      ]);
    await page.getByRole("button", { name: "Run Signal Analysis" }).click();
    await expect(page.getByTestId("signal-direction")).toBeVisible();

    // No horizontal overflow on a phone-width viewport.
    const overflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  });
  test("Scenario 9: crypto selection still reaches the accepted v3 flow", async ({
    page,
  }) => {
    await stubCrossAssetCatalog(page);
    const requestedUrls: string[] = [];
    await stubCryptoAnalysis(page, trendFollowingResult(), requestedUrls);

    await page.goto("/signal-ai");
    await expect
      .poll(() => groupOptions(page, "Forex"))
      .toHaveLength(4);

    // Pick a cross-asset first, then come back to crypto: the accepted
    // flow must not be damaged by having visited the new branch.
    await selectMarket(page, "CROSS_ASSET:SPX");
    await expect(page.getByTestId("cross-asset-notice")).toBeVisible();

    await selectMarket(page, "CRYPTO:ETHUSDT");
    await expect(page.getByTestId("cross-asset-notice")).toHaveCount(0);

    await page.getByRole("button", { name: "Run Signal Analysis" }).click();
    await expect(page.getByTestId("signal-direction")).toBeVisible();

    expect(requestedUrls).toHaveLength(1);
    expect(requestedUrls[0]).toContain("/api/v3/analysis/ETHUSDT");
  });

  test("Scenario 10: supported cross-asset analysis uses only its dedicated boundary", async ({
    page,
  }) => {
    await stubCrossAssetCatalog(page);
    const requestedUrls: string[] = [];
    await stubCryptoAnalysis(page, trendFollowingResult(), requestedUrls);
    const crossRequests: string[] = [];
    await page.route("**/api/cross-assets/analysis/deterministic", async (route) => {
      crossRequests.push(route.request().url());
      await route.fulfill({
        json: crossAssetAnalysisResult(),
        headers: { "X-VSignal-Explanation-Snapshot": CROSS_EXPLANATION_TOKEN },
      });
    });
    await page.route("**/api/snapshot-explanations/cross-asset", async (route) => {
      await route.fulfill({ json: crossAssetAnalysisResult() });
    });

    await page.goto("/signal-ai");
    await expect.poll(() => groupOptions(page, "Metals")).toHaveLength(2);

    await selectMarket(page, "CROSS_ASSET:EURUSD");
    await expectSelectedTimeframe(page, "M15");
    await expectTimeframeLocked(page);
    await page.getByRole("button", { name: "Run Signal Analysis" }).click();
    await expect(page.getByTestId("cross-asset-analysis-result")).toBeVisible();
    await expect(page.getByTestId("cross-signal-direction")).toHaveText("BUY");

    await selectMarket(page, "CROSS_ASSET:DAX40");
    await expect(page.getByRole("button", { name: "Run Signal Analysis" })).toBeDisabled();
    await expect(page.getByTestId("cross-asset-notice")).toContainText(
      "No verified capability",
    );

    expect(requestedUrls).toEqual([]);
    expect(crossRequests).toHaveLength(1);
  });

  test("Scenario 11: cross-asset calibration and status copy renders", async ({
    page,
  }) => {
    await stubCrossAssetCatalog(page);
    await page.goto("/signal-ai");
    await expect.poll(() => groupOptions(page, "Forex")).toHaveLength(4);

    // A configured, verified runtime capability remains distinct from a
    // connectivity claim (D157).
    await selectMarket(page, "CROSS_ASSET:XAUUSD");
    const notice = page.getByTestId("cross-asset-notice");
    await expect(notice).not.toContainText("analysis unavailable");
    await expect(page.getByTestId("cross-asset-data-status")).toHaveText(
      "Data provider configured",
    );

    // An unresolved *production* mapping states that plainly, with no
    // price -- and D160 keeps it separate from verified capability
    // evidence, so the two lines never contradict each other.
    await selectMarket(page, "CROSS_ASSET:BRENTUSD");
    await expect(page.getByTestId("cross-asset-data-status")).toHaveText(
      "Production provider not assigned",
    );
    await expect(page.getByTestId("cross-asset-capability")).toBeVisible();

    // Never "coming soon", never a connectivity claim, never a quoted level.
    const body = (await page.locator("body").innerText()).toLowerCase();
    expect(body).not.toContain("coming soon");
    expect(body).not.toContain("segera hadir");
    expect(body).not.toContain("connected");
    expect(await notice.innerText()).not.toMatch(/\d+[.,]\d{2,}/);
  });
});
