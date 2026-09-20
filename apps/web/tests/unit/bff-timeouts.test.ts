import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET as analysisGET } from "../../app/api/analysis/[symbol]/route";
import { POST as explanationPOST } from "../../app/api/explanations/[symbol]/route";
import { POST as chartReviewPOST } from "../../app/api/chart-review/[symbol]/route";
import {
  ANALYSIS_BFF_TIMEOUT_MS,
  CHART_REVIEW_BFF_TIMEOUT_MS,
  EXPLANATION_BFF_TIMEOUT_MS,
} from "../../lib/server/engineFetch";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildExplanationDegradedFixture } from "../fixtures/explanation";
import { buildChartReviewUnavailableFixture } from "../fixtures/chartReview";

/**
 * D96 (Finding 1): the BFF must be a transport safety ceiling *outside*
 * the accepted backend's own bounded orchestration window, never a
 * competing timeout that fires first. These tests use fake timers and a
 * mocked `fetch` that only resolves once its own delay timer fires (and
 * that observes the real `AbortSignal` `callEngine` passes it), so a
 * regression back to one shared, too-short ceiling would make these
 * tests abort/fail exactly the way a real premature BFF timeout would.
 * No test actually sleeps for tens of seconds.
 */

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

/** A fetch mock that resolves with `body` after `delayMs`, honoring the
 * real AbortSignal `callEngine` supplies -- rejecting with a genuine
 * `AbortError` if aborted before the delay elapses. */
function delayedFetchMock(delayMs: number, body: unknown, status = 200) {
  return vi.fn((_url: string, init?: RequestInit) => {
    return new Promise<Response>((resolve, reject) => {
      const timer = setTimeout(() => resolve(jsonResponse(body, status)), delayMs);
      init?.signal?.addEventListener("abort", () => {
        clearTimeout(timer);
        // Node's native fetch/undici raises a DOMException named
        // "AbortError" that *is* `instanceof Error` -- jsdom's own
        // DOMException (this suite's test environment) is not, so a
        // plain Error with the matching `.name` mirrors real runtime
        // behavior more faithfully than jsdom's DOMException would.
        const abortError = new Error("Aborted");
        abortError.name = "AbortError";
        reject(abortError);
      });
    });
  });
}

beforeEach(() => {
  vi.useFakeTimers();
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("per-route BFF timeout ceilings (D96)", () => {
  it("freezes the three route-specific ceilings at the agreed values", () => {
    expect(ANALYSIS_BFF_TIMEOUT_MS).toBe(30_000);
    expect(EXPLANATION_BFF_TIMEOUT_MS).toBe(60_000);
    expect(CHART_REVIEW_BFF_TIMEOUT_MS).toBe(45_000);
  });

  it("A. Analysis survives a delay within its own 30s ceiling", async () => {
    const fetchMock = delayedFetchMock(25_000, buildAnalysisFixture());
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = analysisGET(
      new Request("http://localhost/api/analysis/BTCUSDT?timeframe=H1"),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    await vi.advanceTimersByTimeAsync(25_000);
    const response = await responsePromise;

    expect(response.status).toBe(200);
  });

  it("G. Analysis aborts past its own 30s ceiling with a sanitized 504", async () => {
    const fetchMock = delayedFetchMock(35_000, buildAnalysisFixture());
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = analysisGET(
      new Request("http://localhost/api/analysis/BTCUSDT?timeframe=H1"),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    await vi.advanceTimersByTimeAsync(35_000);
    const response = await responsePromise;

    expect(response.status).toBe(504);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });

  it("B/C. Explanation survives a >20s delay and a backend TIMEOUT status reaches the browser as HTTP 200 with deterministic analysis intact", async () => {
    const degraded = buildExplanationDegradedFixture("TIMEOUT", "TIMEOUT");
    const fetchMock = delayedFetchMock(25_000, degraded);
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = explanationPOST(
      new Request("http://localhost/api/explanations/BTCUSDT?timeframe=H1", { method: "POST" }),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    await vi.advanceTimersByTimeAsync(25_000);
    const response = await responsePromise;

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.ai_explanation.status).toBe("TIMEOUT");
    expect(body.analysis).toBeTruthy();
    expect(body.analysis.market_overview.symbol).toBe("BTCUSDT");
  });

  it("E. Explanation aborts past its own 60s ceiling with a sanitized 504", async () => {
    const fetchMock = delayedFetchMock(65_000, buildExplanationDegradedFixture("TIMEOUT", "TIMEOUT"));
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = explanationPOST(
      new Request("http://localhost/api/explanations/BTCUSDT?timeframe=H1", { method: "POST" }),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    await vi.advanceTimersByTimeAsync(65_000);
    const response = await responsePromise;

    expect(response.status).toBe(504);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_TIMEOUT");
    const text = JSON.stringify(body);
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });

  it("D. Chart Review survives a >20s delay and a backend TIMEOUT status reaches the browser as HTTP 200 with the authoritative snapshot intact", async () => {
    const degraded = { ...buildChartReviewUnavailableFixture(), status: "TIMEOUT" as const };
    const fetchMock = delayedFetchMock(25_000, degraded);
    vi.stubGlobal("fetch", fetchMock);

    const pngBytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2, 3, 4]);
    const responsePromise = chartReviewPOST(
      new Request("http://localhost/api/chart-review/BTCUSDT?timeframe=H1", {
        method: "POST",
        headers: { "content-type": "image/png" },
        body: pngBytes as unknown as BodyInit,
      }),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    await vi.advanceTimersByTimeAsync(25_000);
    const response = await responsePromise;

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.status).toBe("TIMEOUT");
    expect(body.authoritative_market_snapshot).toBeTruthy();
    expect(body.authoritative_market_snapshot.symbol).toBe("BTCUSDT");
  });

  it("F. Chart Review aborts past its own 45s ceiling with a sanitized 504", async () => {
    const fetchMock = delayedFetchMock(50_000, buildChartReviewUnavailableFixture());
    vi.stubGlobal("fetch", fetchMock);

    const pngBytes = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2, 3, 4]);
    const responsePromise = chartReviewPOST(
      new Request("http://localhost/api/chart-review/BTCUSDT?timeframe=H1", {
        method: "POST",
        headers: { "content-type": "image/png" },
        body: pngBytes as unknown as BodyInit,
      }),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    await vi.advanceTimersByTimeAsync(50_000);
    const response = await responsePromise;

    expect(response.status).toBe(504);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });
});
