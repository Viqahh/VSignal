import { test, expect } from "@playwright/test";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildExplanationAvailableFixture } from "../fixtures/explanation";
import { buildChartReviewMatchFixture } from "../fixtures/chartReview";

const CAPTURE_TOKEN = "v1.ANALYSIS." + "a".repeat(64) + ".fake-e2e-mac";
const EXPLANATION_CAPTURE_TOKEN =
  "v1.EXPLANATION." + "b".repeat(64) + ".fake-e2e-mac";
const CHART_CAPTURE_TOKEN =
  "v1.CHART_REVIEW." + "c".repeat(64) + ".fake-e2e-mac";
const HISTORY_ID = "11111111-1111-1111-1111-111111111111";

test.describe("A5 History / Journal", () => {
  test("Scenario 1: Analysis save then appears in Riwayat", async ({
    page,
  }) => {
    await page.route("**/api/analysis/BTCUSDT**", async (route) => {
      await route.fulfill({
        json: buildAnalysisFixture(),
        headers: { "X-VSignal-History-Capture": CAPTURE_TOKEN },
      });
    });
    await page.route("**/api/history", async (route) => {
      if (route.request().method() === "POST") {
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
        return;
      }
      await route.fulfill({
        json: {
          items: [
            {
              id: HISTORY_ID,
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
            },
          ],
          next_cursor: null,
        },
      });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();
    await expect(page.getByText("Market Overview")).toBeVisible();

    await page.getByRole("button", { name: "Simpan ke Riwayat" }).click();
    await expect(
      page.getByRole("button", { name: "Tersimpan di Riwayat" }),
    ).toBeVisible();

    await page.getByRole("link", { name: "Riwayat" }).click();
    await expect(page.getByRole("listitem").first()).toContainText("BTCUSDT");
  });

  test("Scenario 2: Explanation exact pairing -- historical detail shows the explained snapshot, not the initial one", async ({
    page,
  }) => {
    const initialAnalysis = buildAnalysisFixture();
    const explainedResponse = buildExplanationAvailableFixture({
      analysisEntry: "88888.00000000",
    });

    await page.route("**/api/analysis/BTCUSDT**", async (route) => {
      await route.fulfill({
        json: initialAnalysis,
        headers: { "X-VSignal-History-Capture": CAPTURE_TOKEN },
      });
    });
    await page.route("**/api/explanations/BTCUSDT**", async (route) => {
      await route.fulfill({
        json: explainedResponse,
        headers: { "X-VSignal-History-Capture": EXPLANATION_CAPTURE_TOKEN },
      });
    });
    await page.route("**/api/history", async (route) => {
      if (route.request().method() !== "POST") return route.fallback();
      const body = route.request().postDataJSON();
      expect(body.artifact_type).toBe("EXPLANATION");
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "EXPLANATION",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: explainedResponse,
          latest_note: null,
        },
      });
    });
    await page.route(`**/api/history/${HISTORY_ID}`, async (route) => {
      await route.fulfill({
        json: {
          id: HISTORY_ID,
          artifact_type: "EXPLANATION",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-09-20T07:05:00Z",
          artifact: explainedResponse,
          latest_note: null,
        },
      });
    });

    await page.goto("/");
    await page.getByRole("button", { name: "Analisis Sekarang" }).click();
    await page.getByRole("button", { name: "Jelaskan dengan AI" }).click();
    await expect(page.getByText("88,888")).toBeVisible();

    await page.getByRole("button", { name: "Simpan ke Riwayat" }).click();
    await expect(
      page.getByRole("button", { name: "Tersimpan di Riwayat" }),
    ).toBeVisible();

    await page.goto(`/history/${HISTORY_ID}`);
    await expect(page.getByText("Snapshot Historis")).toBeVisible();
    await expect(page.getByText("88,888")).toBeVisible();
    await expect(page.getByText("AI Explanation (Historis)")).toBeVisible();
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
    await page.getByRole("button", { name: "Review Chart dengan AI" }).click();
    await expect(
      page.getByText("Data Pasar Backend (Otoritatif)"),
    ).toBeVisible();

    await page.getByRole("button", { name: "Simpan ke Riwayat" }).click();
    await expect(
      page.getByRole("button", { name: "Tersimpan di Riwayat" }),
    ).toBeVisible();
    expect(historyPostCount).toBe(1);

    await page.goto(`/history/${HISTORY_ID}`);
    await expect(
      page.getByText("Data Pasar Backend (Otoritatif)"),
    ).toBeVisible();
    await expect(
      page.getByText("Dari gambar · non-authoritative"),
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
          note_text: "Catatan pengujian E2E",
          created_at: "2026-09-20T07:06:00Z",
        },
      });
    });

    await page.goto(`/history/${HISTORY_ID}`);
    await expect(page.getByText("Market Overview")).toBeVisible();

    await page.getByLabel(/Catatan \(opsional/).fill("Catatan pengujian E2E");
    await page.getByRole("button", { name: "Simpan Catatan" }).click();

    await expect(page.getByText(/Revisi 1/)).toBeVisible();
  });

  test("Scenario 6: historical detail network safety -- opening /history/[id] never calls live Analysis/Explanation/Chart Review endpoints", async ({
    page,
  }) => {
    const forbiddenCalls: string[] = [];
    await page.route("**/api/analysis/**", (route) => {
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
    await expect(page.getByText("Snapshot Historis")).toBeVisible();

    expect(forbiddenCalls).toEqual([]);
  });
});
