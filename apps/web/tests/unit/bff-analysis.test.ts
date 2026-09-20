import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET } from "../../app/api/analysis/[symbol]/route";
import { buildAnalysisFixture } from "../fixtures/analysis";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function makeRequest(url: string): Request {
  return new Request(url);
}

describe("GET /api/analysis/[symbol]", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("validates symbol before forwarding upstream", async () => {
    const response = await GET(makeRequest("http://localhost/api/analysis/DOGEUSDT?timeframe=H1"), {
      params: Promise.resolve({ symbol: "DOGEUSDT" }),
    });
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
    const body = await response.json();
    expect(body.detail.code).toBe("UNSUPPORTED_SYMBOL");
  });

  it("validates timeframe before forwarding upstream", async () => {
    const response = await GET(makeRequest("http://localhost/api/analysis/BTCUSDT?timeframe=M5"), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("forwards only symbol/timeframe and never a spoofed query parameter", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisFixture()));
    await GET(
      makeRequest(
        "http://localhost/api/analysis/BTCUSDT?timeframe=H1&current_price=1&technical_bias=BUY&style=SCALPING",
      ),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const requestedUrl = fetchMock.mock.calls[0][0] as string;
    expect(requestedUrl).toContain("/api/v1/analysis/BTCUSDT?timeframe=H1");
    expect(requestedUrl).not.toContain("current_price");
    expect(requestedUrl).not.toContain("technical_bias");
    expect(requestedUrl).not.toContain("style");
  });

  it("calls upstream with cache: no-store", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisFixture()));
    await GET(makeRequest("http://localhost/api/analysis/BTCUSDT?timeframe=H1"), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    const options = fetchMock.mock.calls[0][1] as RequestInit;
    expect(options.cache).toBe("no-store");
  });

  it("responds with Cache-Control: no-store", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisFixture()));
    const response = await GET(makeRequest("http://localhost/api/analysis/BTCUSDT?timeframe=H1"), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    expect(response.headers.get("cache-control")).toBe("no-store");
  });

  it("preserves the accepted engine error shape for a non-2xx response", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: { code: "INSUFFICIENT_FEATURE_HISTORY", message: "not enough history" } }, 503),
    );
    const response = await GET(makeRequest("http://localhost/api/analysis/BTCUSDT?timeframe=H1"), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    expect(response.status).toBe(503);
    const body = await response.json();
    expect(body.detail.code).toBe("INSUFFICIENT_FEATURE_HISTORY");
  });

  it("maps a malformed upstream body to a fixed BFF error", async () => {
    fetchMock.mockResolvedValueOnce(new Response("not json{{{", { status: 200 }));
    const response = await GET(makeRequest("http://localhost/api/analysis/BTCUSDT?timeframe=H1"), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    expect(response.status).toBe(502);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });

  it("maps a network failure to a sanitized 502 without leaking the engine URL", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    const response = await GET(makeRequest("http://localhost/api/analysis/BTCUSDT?timeframe=H1"), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    expect(response.status).toBe(502);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });

  it("rejects an unexpected upstream shape via the runtime contract", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ unexpected: "shape" }));
    const response = await GET(makeRequest("http://localhost/api/analysis/BTCUSDT?timeframe=H1"), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    expect(response.status).toBe(502);
  });
});
