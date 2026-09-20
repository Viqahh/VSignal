import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { POST } from "../../app/api/explanations/[symbol]/route";
import { buildExplanationAvailableFixture } from "../fixtures/explanation";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

describe("POST /api/explanations/[symbol]", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("never reads or forwards a client-supplied JSON body", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildExplanationAvailableFixture()));
    const request = new Request("http://localhost/api/explanations/BTCUSDT?timeframe=H1", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ current_price: 1, technical_bias: "BUY", risk_version: "fake" }),
    });
    await POST(request, { params: Promise.resolve({ symbol: "BTCUSDT" }) });
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(options.body).toBeUndefined();
  });

  it("forwards only symbol/timeframe as a POST with no body", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildExplanationAvailableFixture()));
    await POST(new Request("http://localhost/api/explanations/BTCUSDT?timeframe=H1", { method: "POST" }), {
      params: Promise.resolve({ symbol: "BTCUSDT" }),
    });
    const [url, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toContain("/api/v1/explanations/BTCUSDT?timeframe=H1");
    expect(options.method).toBe("POST");
    expect(options.cache).toBe("no-store");
  });

  it("responds with Cache-Control: no-store", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildExplanationAvailableFixture()));
    const response = await POST(
      new Request("http://localhost/api/explanations/BTCUSDT?timeframe=H1", { method: "POST" }),
      { params: Promise.resolve({ symbol: "BTCUSDT" }) },
    );
    expect(response.headers.get("cache-control")).toBe("no-store");
  });

  it("validates symbol before any upstream call", async () => {
    const response = await POST(
      new Request("http://localhost/api/explanations/DOGEUSDT?timeframe=H1", { method: "POST" }),
      { params: Promise.resolve({ symbol: "DOGEUSDT" }) },
    );
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
