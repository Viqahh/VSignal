import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET as analysisGET } from "../../app/api/analysis/[symbol]/route";
import { POST as explanationPOST } from "../../app/api/explanations/[symbol]/route";
import { POST as chartReviewPOST } from "../../app/api/chart-review/[symbol]/route";
import { POST as explanationV3POST } from "../../app/api/v3/explanations/[symbol]/route";
import {
  ANALYSIS_BFF_TIMEOUT_MS,
  ANALYSIS_V3_BFF_TIMEOUT_MS,
  CHART_REVIEW_BFF_TIMEOUT_MS,
  EXPLANATION_BFF_TIMEOUT_MS,
} from "../../lib/server/engineFetch";
import { buildAnalysisFixture } from "../fixtures/analysis";
import { buildExplanationDegradedFixture } from "../fixtures/explanation";
import { buildChartReviewUnavailableFixture } from "../fixtures/chartReview";
import { buildAnalysisV3Fixture } from "../fixtures/analysisV3";

/**
 * D96 (Finding 1): the BFF must be a transport safety ceiling *outside*
 * the accepted backend's own bounded orchestration window, never a
 * competing timeout that fires first. These tests use fake timers and a
 * mocked `fetch` that only resolves once its own delay timer fires (and
 * that observes the real `AbortSignal` `callEngine` passes it), so a
 * regression back to one shared, too-short ceiling would make these
 * tests abort/fail exactly the way a real premature BFF timeout would.
 * No test actually sleeps for tens of seconds.
 *
 * D97: `delayedFetchMock` above only ever stalls `fetch()` itself
 * settling (headers/status). It does NOT exercise the separate gap D97
 * closes -- a `fetch()` that resolves quickly with headers, whose BODY
 * then stalls past the route's ceiling. `stalledBodyFetchMock` below
 * covers that case: it proves the safety-ceiling timer stays active
 * through `response.text()`, not just through `fetch()` resolving.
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

/**
 * D97: a fetch mock whose `fetch()` call settles (near-)immediately with
 * a `Response`-like object -- headers/status available right away -- but
 * whose BODY does not become readable until `bodyDelayMs` later. This is
 * exactly the gap D97 closes: under the pre-D97 shape (`clearTimeout`
 * right after `fetch()` resolves, before `response.text()` runs), the
 * safety-ceiling timer would already be cleared by the time the body
 * stalls, so a stalled body could hang past the route's ceiling with no
 * abort ever firing. Here the response body is a `ReadableStream` whose
 * single chunk is enqueued only after `bodyDelayMs`, and whose stream is
 * explicitly errored (mirroring real fetch/undici body-abort behavior)
 * when the supplied `AbortSignal` fires -- so `response.text()` itself
 * observes the abort, exactly as a real stalled upstream body would.
 */
function stalledBodyFetchMock(bodyDelayMs: number, body: unknown, status = 200) {
  const payload = new TextEncoder().encode(JSON.stringify(body));
  return vi.fn((_url: string, init?: RequestInit) => {
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        const timer = setTimeout(() => {
          controller.enqueue(payload);
          controller.close();
        }, bodyDelayMs);
        init?.signal?.addEventListener("abort", () => {
          clearTimeout(timer);
          const abortError = new Error("Aborted");
          abortError.name = "AbortError";
          controller.error(abortError);
        });
      },
    });
    const response = new Response(stream, {
      status,
      headers: { "content-type": "application/json" },
    });
    // Headers/status are available immediately -- only the body stalls.
    return Promise.resolve(response);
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
    expect(CHART_REVIEW_BFF_TIMEOUT_MS).toBe(60_000);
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

  it("F. Chart Review aborts past its own 60s ceiling with a sanitized 504", async () => {
    const fetchMock = delayedFetchMock(65_000, buildChartReviewUnavailableFixture());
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
    await vi.advanceTimersByTimeAsync(65_000);
    const response = await responsePromise;

    expect(response.status).toBe(504);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });
});

describe("end-to-end BFF transport deadline covers response-body consumption (D97)", () => {
  it("Explanation: headers return quickly but the body stalls past the 60s ceiling -> sanitized 504", async () => {
    const fetchMock = stalledBodyFetchMock(65_000, buildExplanationDegradedFixture("TIMEOUT", "TIMEOUT"));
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

  it("Chart Review: headers return quickly but the body stalls past the 60s ceiling -> sanitized 504", async () => {
    const fetchMock = stalledBodyFetchMock(65_000, buildChartReviewUnavailableFixture());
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
    await vi.advanceTimersByTimeAsync(65_000);
    const response = await responsePromise;

    expect(response.status).toBe(504);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });

  it("Analysis: headers return quickly and the body completes within the 30s ceiling -> HTTP 200", async () => {
    const fetchMock = stalledBodyFetchMock(25_000, buildAnalysisFixture());
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = analysisGET(
      new Request("http://localhost/api/analysis/BTCUSDT?timeframe=H1"),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    await vi.advanceTimersByTimeAsync(25_000);
    const response = await responsePromise;

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.market_overview.symbol).toBe("BTCUSDT");
  });

  it("Analysis: headers return quickly but the body stalls past the 30s ceiling -> sanitized 504", async () => {
    const fetchMock = stalledBodyFetchMock(35_000, buildAnalysisFixture());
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
});


/**
 * The v3 explanation boundary waits on AI generation, so its ceiling must
 * be the explanation one, not the no-AI v3 analysis one. It had
 * `ANALYSIS_V3_BFF_TIMEOUT_MS` (45s) while the engine's AI window alone is
 * 32s on top of a v3 deterministic build that may spend up to 10s each on
 * Binance klines, the reference quote and one Alpha Vantage acquisition --
 * so a slow leg plus a provider timeout fired the sanitized 504 first and
 * masked the graceful degradation these ceilings exist to let through.
 */
function v3ExplanationBody(reasonCode: string) {
  return {
    analysis: buildAnalysisV3Fixture(),
    ai_explanation: {
      status: "TIMEOUT",
      reason_code: reasonCode,
      provenance: null,
      sections: null,
      provider: null,
      model: null,
      latency_ms: null,
      token_usage: null,
    },
  };
}

const V3_EXPLANATION_QUERY =
  "timeframe=H1&trading_style=DAY_TRADE&strategy_family=TREND_FOLLOWING";

function callExplanationV3() {
  return explanationV3POST(
    new Request(`http://localhost/api/v3/explanations/BTCUSDT?${V3_EXPLANATION_QUERY}`, {
      method: "POST",
    }),
    { params: Promise.resolve({ symbol: "BTCUSDT" }) },
  );
}

describe("v3 explanation ceiling is the explanation one, not the v3 analysis one", () => {
  it("is strictly above the no-AI v3 analysis ceiling", () => {
    expect(EXPLANATION_BFF_TIMEOUT_MS).toBeGreaterThan(ANALYSIS_V3_BFF_TIMEOUT_MS);
  });

  it("a graceful AI TIMEOUT arriving after the old 45s ceiling still reaches the browser", async () => {
    const fetchMock = delayedFetchMock(50_000, v3ExplanationBody("TIMEOUT"));
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = callExplanationV3();
    await vi.advanceTimersByTimeAsync(50_000);
    const response = await responsePromise;

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.ai_explanation.status).toBe("TIMEOUT");
    expect(body.ai_explanation.reason_code).toBe("TIMEOUT");
    expect(body.analysis).toBeTruthy();
  });

  it("still aborts past its own 60s ceiling with a sanitized 504", async () => {
    const fetchMock = delayedFetchMock(65_000, v3ExplanationBody("TIMEOUT"));
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = callExplanationV3();
    await vi.advanceTimersByTimeAsync(65_000);
    const response = await responsePromise;

    expect(response.status).toBe(504);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });

  it("covers a stalled response body too, like the other AI boundaries (D97)", async () => {
    const fetchMock = stalledBodyFetchMock(50_000, v3ExplanationBody("TIMEOUT"));
    vi.stubGlobal("fetch", fetchMock);

    const responsePromise = callExplanationV3();
    await vi.advanceTimersByTimeAsync(50_000);
    const response = await responsePromise;

    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.analysis).toBeTruthy();
  });
});
