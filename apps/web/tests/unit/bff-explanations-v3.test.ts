import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { POST } from "../../app/api/v3/explanations/[symbol]/route";
import { buildAnalysisV3Fixture } from "../fixtures/analysisV3";

const QUERY = "timeframe=H1&trading_style=DAY_TRADE&strategy_family=TREND_FOLLOWING";

function body() {
  return {
    analysis: buildAnalysisV3Fixture(),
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

function call(url: string, symbol = "BTCUSDT") {
  return POST(new Request(url, { method: "POST" }), {
    params: Promise.resolve({ symbol }),
  });
}

describe("POST /api/v3/explanations/[symbol]", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => vi.unstubAllGlobals());

  it("forwards only canonical inputs and the validated capture token", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify(body()), {
        status: 200,
        headers: {
          "content-type": "application/json",
          "X-VSignal-History-Capture": "signed-v3-token",
        },
      }),
    );

    const response = await call(`http://localhost/api/v3/explanations/BTCUSDT?${QUERY}`);

    expect(response.status).toBe(200);
    expect(response.headers.get("X-VSignal-History-Capture")).toBe("signed-v3-token");
    const upstream = new URL(fetchMock.mock.calls[0][0] as string);
    expect(upstream.pathname).toBe("/api/v3/explanations/BTCUSDT");
    expect([...upstream.searchParams.keys()].sort()).toEqual([
      "strategy_family",
      "timeframe",
      "trading_style",
    ]);
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("POST");
  });

  it("rejects invalid selection input before an engine request", async () => {
    const response = await call(
      "http://localhost/api/v3/explanations/BTCUSDT?timeframe=H8&trading_style=DAY_TRADE&strategy_family=AUTO",
    );
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects malformed engine output with a sanitized 502", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ analysis: {} }), {
        status: 200,
        headers: { "content-type": "application/json" },
      }),
    );
    const response = await call(`http://localhost/api/v3/explanations/BTCUSDT?${QUERY}`);
    expect(response.status).toBe(502);
    expect((await response.json()).detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });
});
