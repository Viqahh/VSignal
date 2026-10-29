import { test, expect } from "@playwright/test";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildAutoRoutedV3Fixture } from "../fixtures/analysisV3";
import { stubV3Analysis, v3ExplanationResponse, V3_EXPLANATION_TOKEN } from "./support/analysisV3";
import { buildChartReviewMatchFixture } from "../fixtures/chartReview";

const EXPLANATION_CAPTURE_TOKEN =
  "v1.EXPLANATION." + "b".repeat(64) + ".fake-e2e-mac";
const CHART_CAPTURE_TOKEN =
  "v1.CHART_REVIEW." + "c".repeat(64) + ".fake-e2e-mac";
const HISTORY_ID = "11111111-1111-1111-1111-111111111111";
const V3_CAPTURE_TOKEN = "v1.ANALYSIS_V3." + "e".repeat(64) + ".fake-e2e-mac";

test.describe("A5 History / Journal", () => {
  test("Scenario 1: Analysis save then appears in History", async ({
    page,
  }) => {
    await stubV3Analysis(page, buildAutoRoutedV3Fixture(), {
      captureToken: V3_CAPTURE_TOKEN,
    });
    await page.route("**/api/history", async (route) => {
      if (route.request().method() === "POST") {
        await route.fulfill({
          json: {
            id: HISTORY_ID,
            artifact_type: "ANALYSIS_V3",
            symbol: "BTCUSDT",
            timeframe: "H1",
            saved_at: "2026-09-20T07:05:00Z",
            artifact: buildAutoRoutedV3Fixture(),
            latest_note: null,
          },
        });
        return;
      }
      await route.fulfill({
        json: {
          items: [
            {
              id: HISTORY_ID,
              artifact_type: "ANALYSIS_V3",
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
            },
          ],
          next_cursor: null,
        },
      });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Run Analysis" }).click();
    await expect(page.getByText("Market Overview")).toBeVisible();

    await page.getByRole("button", { name: "Save to History" }).click();
    await expect(
      page.getByRole("button", { name: "Saved to History" }),
    ).toBeVisible();

    await page.getByRole("link", { name: "History" }).click();
    await expect(page.getByRole("listitem").first()).toContainText("BTCUSDT");
  });

  test("Scenario 2: saving from Analysis stores the deterministic v3 snapshot, not the explanation response", async ({
    page,
  }) => {
    /*
      D210: `/` now runs the canonical v3 workflow, which keeps the
      deterministic analysis as the savable artifact and keeps its own
      capture token even when the later explanation round trip returns
      one of its own. The legacy v1 `EXPLANATION` artifact this scenario
      used to produce is no longer reachable from any page -- its BFF,
      contract and History renderer are unchanged and still covered --
      so what is asserted here is the rule that replaced it.
    */
    const analysis = buildAutoRoutedV3Fixture();
    let postedBody: Record<string, unknown> | null = null;
    let postedCaptureToken: string | undefined;

    await page.route("**/api/v3/analysis/**", async (route) => {
      await route.fulfill({
        json: analysis,
        headers: {
          "X-VSignal-History-Capture": V3_CAPTURE_TOKEN,
          "X-VSignal-Explanation-Snapshot": V3_EXPLANATION_TOKEN,
        },
      });
    });
    await page.route("**/api/snapshot-explanations/analysis-v3", async (route) => {
      await route.fulfill({
        json: v3ExplanationResponse(analysis),
        headers: { "X-VSignal-History-Capture": EXPLANATION_CAPTURE_TOKEN },
      });
    });
    await page.route("**/api/history", async (route) => {
      if (route.request().method() !== "POST") return route.fallback();
      postedBody = route.request().postDataJSON();
      postedCaptureToken =
        route.request().headers()["x-vsignal-history-capture"];
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "ANALYSIS_V3",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: analysis,
          latest_note: null,
        },
      });
    });
    await page.route(`**/api/history/${HISTORY_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "ANALYSIS_V3",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: analysis,
          latest_note: null,
        },
      });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Run Analysis" }).click();
    await expect(page.getByText("Market Overview")).toBeVisible();

    await page.getByRole("button", { name: "Save to History" }).click();
    await expect(
      page.getByRole("button", { name: "Saved to History" }),
    ).toBeVisible();

    expect(postedBody).toEqual({
      artifact_type: "ANALYSIS_V3",
      artifact: analysis,
    });
    expect(postedCaptureToken).toBe(V3_CAPTURE_TOKEN);

    await page.goto(`/history/${HISTORY_ID}`);
    await expect(
      page.getByText("Saved Snapshot", { exact: true }),
    ).toBeVisible();
    await expect(page.getByText("80,380.01")).toBeVisible();
  });

  test("Scenario 3: Chart Review save -- history detail shows stored authoritative snapshot + non-authoritative extraction, no re-upload", async ({
    page,
  }) => {
    const PNG_SIGNATURE = Buffer.from([
      0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a,
    ]);
    const FAKE_PNG = Buffer.concat([PNG_SIGNATURE, Buffer.alloc(64)]);
    const chartResult = buildChartReviewMatchFixture();
    let historyPostCount = 0;

    await page.route("**/api/chart-review/BTCUSDT**", async (route) => {
      await route.fulfill({
        json: chartResult,
        headers: { "X-VSignal-History-Capture": CHART_CAPTURE_TOKEN },
      });
    });
    await page.route(`**/api/history/${HISTORY_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "CHART_REVIEW",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: chartResult,
          latest_note: null,
        },
      });
    });
    await page.route("**/api/history", async (route) => {
      if (route.request().method() !== "POST") return route.fallback();
      historyPostCount += 1;
      const contentType = route.request().headers()["content-type"] ?? "";
      expect(contentType).toContain("application/json");
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "CHART_REVIEW",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: chartResult,
          latest_note: null,
        },
      });
    });

    await page.goto("/chart-review");
    await page.setInputFiles("#chart-file-input", {
      name: "chart.png",
      mimeType: "image/png",
      buffer: FAKE_PNG,
    });
    await page.getByRole("button", { name: "Review Chart with AI" }).click();
    await expect(
      page.getByText("Authoritative Market Data"),
    ).toBeVisible();

    await page.getByRole("button", { name: "Save to History" }).click();
    await expect(
      page.getByRole("button", { name: "Saved to History" }),
    ).toBeVisible();
    expect(historyPostCount).toBe(1);

    await page.goto(`/history/${HISTORY_ID}`);
    await expect(
      page.getByText("Authoritative Market Data"),
    ).toBeVisible();
    await expect(
      page.getByText("From Image · Non-Authoritative"),
    ).toBeVisible();
  });

  test("Scenario 4: Journal note -- add a note on historical detail and see it stored", async ({
    page,
  }) => {
    await page.route(`**/api/history/${HISTORY_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "ANALYSIS",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: buildAnalysisFixture(),
          latest_note: null,
        },
      });
    });
    await page.route(`**/api/history/${HISTORY_ID}/notes`, async (route) => {
      await route.fulfill({
        json: {
          revision: 1,
          note_text: "E2E test note",
          created_at: "2026-09-20T07:06:00Z",
        },
      });
    });

    await page.goto(`/history/${HISTORY_ID}`);
    await expect(page.getByText("Market Overview")).toBeVisible();

    await page.getByLabel(/Note \(optional/).fill("E2E test note");
    await page.getByRole("button", { name: "Save Note" }).click();

    await expect(page.getByText(/Revision 1/)).toBeVisible();
  });

  test("Scenario 6: historical detail network safety -- opening /history/[id] never calls live Analysis/Explanation/Chart Review endpoints", async ({
    page,
  }) => {
    const forbiddenCalls: string[] = [];
    await page.route("**/api/analysis/**", (route) => {
      forbiddenCalls.push(route.request().url());
      return route.abort();
    });
    await page.route("**/api/v3/analysis/**", (route) => {
      forbiddenCalls.push(route.request().url());
      return route.abort();
    });
    await page.route("**/api/explanations/**", (route) => {
      forbiddenCalls.push(route.request().url());
      return route.abort();
    });
    await page.route("**/api/chart-review/**", (route) => {
      forbiddenCalls.push(route.request().url());
      return route.abort();
    });
    await page.route(`**/api/history/${HISTORY_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "ANALYSIS",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: buildAnalysisFixture(),
          latest_note: null,
        },
      });
    });

    await page.goto(`/history/${HISTORY_ID}`);
    await expect(page.getByText("Market Overview")).toBeVisible();
    await expect(page.getByText("Historical Snapshot")).toBeVisible();

    expect(forbiddenCalls).toEqual([]);
  });
});
