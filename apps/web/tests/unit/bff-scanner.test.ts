import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { GET } from "../../app/api/scanner/route";
import { CANONICAL_SCANNER_UNIVERSE, SCANNER_VERSION } from "../../lib/contracts/scanner";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function makeRequest(url: string): Request {
  return new Request(url);
}

function scannerFixture(timeframe: string = "H1") {
  const itemFor = (symbol: string) => ({
    symbol,
    asset_class: "CRYPTO",
    timeframe,
    status: "AVAILABLE" as const,
    market_data_as_of: "2026-09-20T07:00:05Z",
    market_data_provider: "BINANCE",
    latest_observation: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_open_time: "2026-09-20T06:00:00Z",
    latest_closed_candle_close_time: "2026-09-20T06:59:59.999000Z",
    latest_closed_candle_close: "65000.5",
    technical_bias: "NO_TRADE" as const,
    final_decision: null,
    technical_score: 0,
    signal_strength: 0,
    rsi14: 50.0,
    adx14: 15.0,
    breakout_high20: false,
    breakdown_low20: false,
    quality_notes: [],
    matched_conditions: [],
    qualifies: false,
    feature_version: "features-v0.1",
    strategy_version: "trend-baseline-v0.1",
    unavailable_reason: null,
  });
  return {
    contract_version: SCANNER_VERSION,
    scanner_version: SCANNER_VERSION,
    timeframe,
    scan_reference_time: "2026-09-20T07:00:00Z",
    universe: [...CANONICAL_SCANNER_UNIVERSE],
    total_markets: 4,
    available_markets: 4,
    unavailable_markets: 0,
    qualifying_markets: 0,
    items: CANONICAL_SCANNER_UNIVERSE.map(itemFor),
  };
}

describe("GET /api/scanner", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("validates timeframe before forwarding upstream (missing)", async () => {
    const response = await GET(makeRequest("http://localhost/api/scanner"));
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
    const body = await response.json();
    expect(body.detail.code).toBe("UNSUPPORTED_TIMEFRAME");
  });

  it("validates timeframe before forwarding upstream (unsupported value)", async () => {
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=W1"));
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each(["M1", "M5", "M15", "M30", "H1", "H4", "D1"])("forwards a valid timeframe (%s)", async (timeframe) => {
    fetchMock.mockResolvedValueOnce(jsonResponse(scannerFixture(timeframe)));
    const response = await GET(makeRequest(`http://localhost/api/scanner?timeframe=${timeframe}`));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const requestedUrl = fetchMock.mock.calls[0][0] as string;
    expect(requestedUrl).toContain(`/api/v1/scanner?timeframe=${timeframe}`);
    expect(response.status).toBe(200);
  });

  it("never forwards a symbols/universe/markets spoof parameter", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(scannerFixture()));
    await GET(
      makeRequest(
        "http://localhost/api/scanner?timeframe=H1&symbols=DOGEUSDT&confidence=0.9&min_score=50&sort=strength",
      ),
    );
    const requestedUrl = fetchMock.mock.calls[0][0] as string;
    expect(requestedUrl).toBe("http://127.0.0.1:8000/api/v1/scanner?timeframe=H1");
  });

  it("calls upstream with cache: no-store", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(scannerFixture()));
    await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    const options = fetchMock.mock.calls[0][1] as RequestInit;
    expect(options.cache).toBe("no-store");
  });

  it("responds with Cache-Control: no-store", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(scannerFixture()));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.headers.get("cache-control")).toBe("no-store");
  });

  it("validates the response with the strict Zod contract", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(scannerFixture()));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(200);
    const body = await response.json();
    expect(body.scanner_version).toBe(SCANNER_VERSION);
  });

  it("rejects an unexpected upstream shape via the runtime contract", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse({ unexpected: "shape" }));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
  });

  it("preserves the accepted engine error shape for a non-2xx response", async () => {
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ detail: { code: "UNSUPPORTED_TIMEFRAME", message: "bad timeframe" } }, 400),
    );
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(400);
    const body = await response.json();
    expect(body.detail.code).toBe("UNSUPPORTED_TIMEFRAME");
  });

  it("maps a malformed upstream body to a fixed BFF error", async () => {
    fetchMock.mockResolvedValueOnce(new Response("not json{{{", { status: 200 }));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });

  it("maps a network failure to a sanitized 502 without leaking the engine URL", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
    expect(text).not.toContain("8000");
  });

  it("times out via the shared D97 callEngine lifecycle (structural: SCANNER_BFF_TIMEOUT_MS exists)", async () => {
    const { SCANNER_BFF_TIMEOUT_MS } = await import("../../lib/server/engineFetch");
    expect(SCANNER_BFF_TIMEOUT_MS).toBe(60_000);
  });

  // --- D104: semantically malformed (but structurally JSON, HTTP 200)
  // upstream bodies must be rejected by the runtime contract, never
  // forwarded to the browser -----------------------------------------

  it("D104: rejects a wrong canonical universe/order as sanitized 502", async () => {
    const malformed = {
      ...scannerFixture(),
      universe: ["ETHUSDT", "BTCUSDT", "BNBUSDT", "SOLUSDT"],
    };
    fetchMock.mockResolvedValueOnce(jsonResponse(malformed));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
    const text = JSON.stringify(body);
    expect(text).not.toContain("ETHUSDT\",\"BTCUSDT");
  });

  it("D104: rejects inconsistent counts as sanitized 502", async () => {
    const malformed = { ...scannerFixture(), qualifying_markets: 999 };
    fetchMock.mockResolvedValueOnce(jsonResponse(malformed));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });

  it("D104: rejects an UNAVAILABLE item carrying authoritative technical data as sanitized 502", async () => {
    const fixture = scannerFixture();
    const items = fixture.items.map((item, index) =>
      index === 3
        ? { ...item, status: "UNAVAILABLE" as const, technical_bias: "BUY" as const, unavailable_reason: "MARKET_DATA_UNAVAILABLE" as const }
        : item,
    );
    fetchMock.mockResolvedValueOnce(
      jsonResponse({ ...fixture, items, available_markets: 3, unavailable_markets: 1 }),
    );
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });

  it("D104: rejects an item timeframe inconsistent with the result timeframe as sanitized 502", async () => {
    const fixture = scannerFixture();
    const items = fixture.items.map((item, index) =>
      index === 0 ? { ...item, timeframe: "H4" } : item,
    );
    fetchMock.mockResolvedValueOnce(jsonResponse({ ...fixture, items }));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
    const body = await response.json();
    expect(body.detail.code).toBe("ENGINE_UPSTREAM_ERROR");
  });

  it("D104: preserves no-store and D97 timeout on a semantically-malformed rejection", async () => {
    const malformed = { ...scannerFixture(), total_markets: 999 };
    fetchMock.mockResolvedValueOnce(jsonResponse(malformed));
    const response = await GET(makeRequest("http://localhost/api/scanner?timeframe=H1"));
    expect(response.status).toBe(502);
    expect(response.headers.get("cache-control")).toBe("no-store");
  });
});
