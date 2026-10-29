import { test, expect } from "@playwright/test";
import {
  selectMarket,
} from "./support/controls";
import { buildAutoRoutedV3Fixture } from "../fixtures/analysisV3";
import { stubV3Analysis, v3ExplanationResponse } from "./support/analysisV3";
import { CROSS_ASSET_CATALOG_FIXTURE } from "../fixtures/crossAssetCatalog";
import {
  buildSilverReferenceAnalysisFixture,
} from "../fixtures/crossAssetAnalysis";

const EXPLANATION_TOKEN = `es1.ANALYSIS.9999999999.${"a".repeat(64)}.fake-e2e-mac`;

function snapshotHeaders(type = "ANALYSIS") {
  return {
    "X-VSignal-Explanation-Snapshot": EXPLANATION_TOKEN.replace("ANALYSIS", type),
  };
}

test.describe("Analysis workbench", () => {
  test("desktop Analysis success shows unified market, technical, risk, and evidence hierarchy", async ({
    page,
  }) => {
    await stubV3Analysis(page, buildAutoRoutedV3Fixture());

    await page.goto("/");
    await page.getByRole("button", { name: "Run Analysis" }).click();

    await expect(page.getByText("Market Overview")).toBeVisible();
    await expect(page.getByText("BUY", { exact: true }).first()).toBeVisible();
    await expect(page.getByText("Trade Decision & Risk")).toBeVisible();
    await expect(page.getByText("Technical Evidence")).toBeVisible();
    // The mandatory disclosure is page furniture, not part of a result.
    await expect(page.getByTestId("analysis-disclosure")).toBeVisible();
  });

  test("Analysis is the concise view of the same canonical decision", async ({
    page,
  }) => {
    await stubV3Analysis(page, buildAutoRoutedV3Fixture());

    await page.goto("/");
    await page.getByRole("button", { name: "Run Analysis" }).click();

    // The decision and the short account of what produced it.
    await expect(page.getByTestId("signal-direction")).toBeVisible();
    await expect(page.getByTestId("risk-direction")).toBeVisible();
    await expect(page.getByTestId("rule-evidence")).toBeVisible();

    // The diagnostics belong to /signal-ai.
    await expect(page.getByTestId("auto-selected-line")).toHaveCount(0);
    await expect(page.getByText("Analysis Details")).toHaveCount(0);
  });

  test("AI unavailable keeps deterministic analysis visible with safe copy", async ({ page }) => {
    await stubV3Analysis(page, buildAutoRoutedV3Fixture());

    await page.goto("/");
    await page.getByRole("button", { name: "Run Analysis" }).click();
    await expect(page.getByText("Market Overview")).toBeVisible();

    await expect(page.getByText("AI Explanation is currently unavailable.")).toBeVisible();
    await expect(page.getByText("Market Overview")).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Technical Signal" }),
    ).toBeVisible();
  });

  test("Explanation response cannot replace the displayed deterministic snapshot", async ({ page }) => {
    const analysis = buildAutoRoutedV3Fixture();
    const tampered = {
      ...analysis,
      market_overview: {
        ...analysis.market_overview,
        latest_closed_candle: {
          ...analysis.market_overview.latest_closed_candle,
          close: "77777.00000000",
        },
      },
    };
    await stubV3Analysis(page, analysis, {
      explanation: v3ExplanationResponse(tampered),
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Run Analysis" }).click();
    await expect(page.getByText("80,380.01")).toBeVisible();

    // The explanation round trip may not edit the displayed artifact.
    await expect(page.getByText("77,777")).toHaveCount(0);
    await expect(page.getByText(/Analysis was updated to match/)).toHaveCount(0);
  });

  test("cross-asset Quick Analysis uses AUTO and the compatible default style", async ({
    page,
  }) => {
    await page.route("**/api/cross-assets", async (route) => {
      await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
    });
    let requestBody: Record<string, unknown> | null = null;
    await page.route("**/api/cross-assets/analysis/deterministic", async (route) => {
      requestBody = route.request().postDataJSON();
      await route.fulfill({
        json: buildSilverReferenceAnalysisFixture(),
        headers: snapshotHeaders("CROSS_ASSET_ANALYSIS"),
      });
    });
    await page.route("**/api/snapshot-explanations/cross-asset", async (route) => {
      await route.fulfill({ json: buildSilverReferenceAnalysisFixture() });
    });
    await page.goto("/");
    await selectMarket(page, "CROSS_ASSET:XAGUSD");
    await page.getByRole("button", { name: "Run Analysis" }).click();
    await expect(page.getByTestId("cross-asset-analysis-result")).toBeVisible();
    expect(requestBody).toEqual({
      instrument: "XAGUSD",
      timeframe: null,
      style: "SWING",
      strategy: "AUTO",
    });
    await expect(page.getByText("Strategy diminta")).toHaveCount(0);
  });

  test("unsupported cross-asset remains visible and cannot be analyzed", async ({ page }) => {
    await page.route("**/api/cross-assets", async (route) => {
      await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
    });
    await page.goto("/");
    await selectMarket(page, "CROSS_ASSET:NDX");
    await expect(page.getByText(/Verified analysis data is unavailable/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Run Analysis" })).toBeDisabled();
  });

  test("cross-asset stale response renders only sanitized safe copy", async ({ page }) => {
    await page.route("**/api/cross-assets", async (route) => {
      await route.fulfill({ json: CROSS_ASSET_CATALOG_FIXTURE });
    });
    await page.route("**/api/cross-assets/analysis/deterministic", async (route) => {
      await route.fulfill({
        status: 503,
        json: {
          detail: {
            code: "CROSS_ASSET_STALE_DATA",
            message: "raw provider secret detail",
          },
        },
      });
    });
    await page.goto("/");
    await selectMarket(page, "CROSS_ASSET:EURUSD");
    await page.getByRole("button", { name: "Run Analysis" }).click();
    await expect(page.getByText(/too old/)).toBeVisible();
    await expect(page.getByText(/raw provider secret detail/)).toHaveCount(0);
  });
});
