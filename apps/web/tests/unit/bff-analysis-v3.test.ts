import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET } from "../../app/api/v3/analysis/[symbol]/route";
import { buildAnalysisV3Fixture } from "../fixtures/analysisV3";
import {
  STRATEGY_FAMILIES,
  TRADING_STYLES,
  V3_TIMEFRAMES,
} from "../../lib/product/v3Constants";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const VALID_QUERY = "timeframe=H1&trading_style=DAY_TRADE&strategy_family=TREND_FOLLOWING";

function call(url: string, symbol = "BTCUSDT") {
  return GET(new Request(url), { params: Promise.resolve({ symbol }) });
}

describe("GET /api/v3/analysis/[symbol]", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("forwards exactly the four canonical query inputs upstream", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisV3Fixture()));
    const response = await call(`http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}`);

    expect(response.status).toBe(200);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const requestedUrl = fetchMock.mock.calls[0][0] as string;
    const url = new URL(requestedUrl);
    expect(url.pathname).toBe("/api/v3/analysis/BTCUSDT");
    expect([...url.searchParams.keys()].sort()).toEqual([
      "strategy_family",
      "timeframe",
      "trading_style",
    ]);
    expect(url.searchParams.get("timeframe")).toBe("H1");
    expect(url.searchParams.get("trading_style")).toBe("DAY_TRADE");
    expect(url.searchParams.get("strategy_family")).toBe("TREND_FOLLOWING");
  });

  it("never forwards a spoofed authoritative query parameter", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisV3Fixture()));
    await call(
      `http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}` +
        "&current_price=1&signal_strength=99&direction=BUY&event_id=x&risk_version=risk-v9",
    );
    const requestedUrl = fetchMock.mock.calls[0][0] as string;
    for (const forbidden of [
      "current_price",
      "signal_strength",
      "direction",
      "event_id",
      "risk_version",
    ]) {
      expect(requestedUrl).not.toContain(forbidden);
    }
  });

  it("calls upstream with cache: no-store", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisV3Fixture()));
    await call(`http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}`);
    const options = fetchMock.mock.calls[0][1] as RequestInit;
    expect(options.cache).toBe("no-store");
  });

  it("rejects an unsupported symbol before any engine fetch", async () => {
    const response = await call(
      `http://localhost/api/v3/analysis/DOGEUSDT?${VALID_QUERY}`,
      "DOGEUSDT",
    );
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
    expect((await response.json()).detail.code).toBe("UNSUPPORTED_SYMBOL");
  });

  it("rejects an unsupported timeframe before any engine fetch", async () => {
    const response = await call(
      "http://localhost/api/v3/analysis/BTCUSDT?timeframe=H8&trading_style=DAY_TRADE&strategy_family=AUTO",
    );
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
    expect((await response.json()).detail.code).toBe("UNSUPPORTED_TIMEFRAME");
  });

  it("rejects an unsupported trading style before any engine fetch", async () => {
    const response = await call(
      "http://localhost/api/v3/analysis/BTCUSDT?timeframe=H1&trading_style=HODL&strategy_family=AUTO",
    );
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
    expect((await response.json()).detail.code).toBe("UNSUPPORTED_TRADING_STYLE");
  });

  it("rejects an unsupported strategy family before any engine fetch", async () => {
    const response = await call(
      "http://localhost/api/v3/analysis/BTCUSDT?timeframe=H1&trading_style=DAY_TRADE&strategy_family=MARTINGALE",
    );
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
    expect((await response.json()).detail.code).toBe("UNSUPPORTED_STRATEGY_FAMILY");
  });

  it("rejects a request with missing selection parameters before any engine fetch", async () => {
    const response = await call("http://localhost/api/v3/analysis/BTCUSDT?timeframe=H1");
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("accepts every timeframe / trading style / strategy family in the accepted universe", async () => {
    for (const timeframe of V3_TIMEFRAMES) {
      fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisV3Fixture()));
      const response = await call(
        `http://localhost/api/v3/analysis/BTCUSDT?timeframe=${timeframe}&trading_style=SWING&strategy_family=AUTO`,
      );
      expect(response.status, `timeframe ${timeframe}`).toBe(200);
    }
    for (const style of TRADING_STYLES) {
      fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisV3Fixture()));
      const response = await call(
        `http://localhost/api/v3/analysis/BTCUSDT?timeframe=H1&trading_style=${style}&strategy_family=AUTO`,
      );
      expect(response.status, `style ${style}`).toBe(200);
    }
    for (const family of STRATEGY_FAMILIES) {
      fetchMock.mockResolvedValueOnce(jsonResponse(buildAnalysisV3Fixture()));
      const response = await call(
        `http://localhost/api/v3/analysis/BTCUSDT?timeframe=H1&trading_style=DAY_TRADE&strategy_family=${family}`,
      );
      expect(response.status, `family ${family}`).toBe(200);
    }
  });

  it("rejects a malformed engine response as a sanitized 502", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ contract_version: "decision-support-analysis-v0.3" }));
    const response = await call(`http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}`);
    expect(response.status).toBe(502);
    expect((await response.json()).detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });

  it("rejects an engine response carrying an unexpected extra field", async () => {
    const body = { ...buildAnalysisV3Fixture(), injected_field: "nope" };
    fetchMock.mockResolvedValueOnce(jsonResponse(body));
    const response = await call(`http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}`);
    expect(response.status).toBe(502);
  });

  it("rejects an engine response whose selected_strategy_family is AUTO", async () => {
    const body = { ...buildAnalysisV3Fixture(), selected_strategy_family: "AUTO" };
    fetchMock.mockResolvedValueOnce(jsonResponse(body));
    const response = await call(`http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}`);
    expect(response.status).toBe(502);
  });

  it("forwards a sanitized upstream error shape and status", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: { code: "INSUFFICIENT_FEATURE_HISTORY", message: "not enough" } }, 503),
    );
    const response = await call(`http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}`);
    expect(response.status).toBe(503);
    expect((await response.json()).detail.code).toBe("INSUFFICIENT_FEATURE_HISTORY");
  });

  it("never leaks the engine base URL to the browser on failure", async () => {
    fetchMock.mockRejectedValueOnce(new Error("connect ECONNREFUSED 127.0.0.1:8000"));
    const response = await call(`http://localhost/api/v3/analysis/BTCUSDT?${VALID_QUERY}`);
    expect(response.status).toBe(502);
    expect(JSON.stringify(await response.json())).not.toContain("127.0.0.1");
  });
});
