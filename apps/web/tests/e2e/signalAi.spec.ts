import { test, expect } from "@playwright/test";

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

test.describe("A9C supervisor Signal AI demo", () => {
  test("Scenario 1: the page exposes the full accepted A9 selection universe", async ({
    page,
  }) => {
    await page.goto("/signal-ai");

    await expect(
      page.getByRole("heading", { name: "Signal AI", level: 1 }),
    ).toBeVisible();

    await expect(page.getByLabel("Simbol").locator("option")).toHaveText([
      "BTC/USDT",
      "ETH/USDT",
      "BNB/USDT",
      "SOL/USDT",
    ]);
    await expect(page.getByLabel("Timeframe").locator("option")).toHaveText([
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

    await expect(page.getByTestId("signal-ai-disclosure")).toContainText(
      "VSignal adalah decision-support system.",
    );
  });

  test("Scenario 2: TREND_FOLLOWING request forwards exact query inputs and renders BUY + risk", async ({
    page,
  }) => {
    const requestedUrls: string[] = [];
    await page.route("**/api/v3/analysis/**", async (route) => {
      requestedUrls.push(route.request().url());
      await route.fulfill({ json: trendFollowingResult() });
    });

    await page.goto("/signal-ai");
    await page.getByLabel("Strategy").selectOption("TREND_FOLLOWING");
    await page.getByRole("button", { name: "Analisis Signal" }).click();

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
    await expect(risk).toContainText("Kedaluwarsa");

    // Exactly one Take Profit is shown, and it is the contract's level-1
    // target. TP2/TP3 stay in the payload and out of the interface.
    await expect(risk.getByTestId("risk-target-value")).toContainText("82,900");
    for (const label of ["TP1", "TP2", "TP3"]) {
      await expect(risk.getByText(label, { exact: true })).toHaveCount(0);
    }
    await expect(page.getByText("84,150")).toHaveCount(0);
    await expect(page.getByText("85,400")).toHaveCount(0);

    await expect(page.getByTestId("signal-strength-disclosure")).toContainText(
      "Signal Strength bukan probabilitas kemenangan.",
    );
  });

  test("Scenario 3: AUTO shows requested vs selected and the selection reason", async ({
    page,
  }) => {
    await page.route("**/api/v3/analysis/**", async (route) => {
      await route.fulfill({ json: autoRoutedResult() });
    });

    await page.goto("/signal-ai");
    await page.getByRole("button", { name: "Analisis Signal" }).click();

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
    await page.route("**/api/v3/analysis/**", async (route) => {
      await route.fulfill({ json: newsScorelessResult() });
    });

    await page.goto("/signal-ai");
    await page.getByLabel("Strategy").selectOption("NEWS");
    await page.getByRole("button", { name: "Analisis Signal" }).click();

    await expect(page.getByTestId("signal-direction")).toHaveText("SELL");
    await expect(
      page.getByTestId("signal-strength-not-applicable"),
    ).toContainText("tidak memakai skor");
    await expect(page.getByTestId("signal-strength")).toHaveCount(0);
    await expect(page.getByText("0 / 100")).toHaveCount(0);
    await expect(page.getByText("sentimen penyedia berita")).toBeVisible();
  });

  test("Scenario 5: NO_TRADE stays NO_TRADE and unavailable risk shows its real reason", async ({
    page,
  }) => {
    await page.route("**/api/v3/analysis/**", async (route) => {
      await route.fulfill({ json: noTradeNoEntryResult() });
    });

    await page.goto("/signal-ai");
    await page.getByRole("button", { name: "Analisis Signal" }).click();

    await expect(page.getByTestId("signal-direction")).toHaveText("NO_TRADE");
    await expect(page.getByText("HOLD", { exact: true })).toHaveCount(0);
    await expect(page.getByTestId("risk-unavailable")).toContainText(
      "harga entry acuan yang otoritatif belum tersedia",
    );
    await expect(page.getByTestId("risk-available")).toHaveCount(0);
  });

  test("Scenario 6: changing a selection invalidates the displayed result", async ({
    page,
  }) => {
    await page.route("**/api/v3/analysis/**", async (route) => {
      await route.fulfill({ json: trendFollowingResult() });
    });

    await page.goto("/signal-ai");
    await page.getByRole("button", { name: "Analisis Signal" }).click();
    await expect(page.getByTestId("signal-direction")).toBeVisible();

    await page.getByLabel("Timeframe").selectOption("H4");
    await expect(page.getByTestId("signal-direction")).toHaveCount(0);
  });

  test("Scenario 7: the accepted legacy pages still work", async ({ page }) => {
    await page.goto("/");
    await expect(
      page.getByRole("heading", { name: "Analisis", level: 1 }),
    ).toBeVisible();
    await page.goto("/scanner");
    await expect(
      page.getByRole("button", { name: "Jalankan Scanner" }),
    ).toBeVisible();
    await page.goto("/chart-review");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.goto("/history");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });

  test("Scenario 8: usable on a mobile viewport", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.route("**/api/v3/analysis/**", async (route) => {
      await route.fulfill({ json: trendFollowingResult() });
    });

    await page.goto("/signal-ai");
    await expect(page.getByLabel("Strategy")).toBeVisible();
    await page.getByRole("button", { name: "Analisis Signal" }).click();
    await expect(page.getByTestId("signal-direction")).toBeVisible();

    // No horizontal overflow on a phone-width viewport.
    const overflow = await page.evaluate(
      () =>
        document.documentElement.scrollWidth -
        document.documentElement.clientWidth,
    );
    expect(overflow).toBeLessThanOrEqual(1);
  });
});
