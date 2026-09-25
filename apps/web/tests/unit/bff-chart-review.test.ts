import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { POST } from "../../app/api/chart-review/[symbol]/route";
import { readBoundedBody } from "../../lib/server/boundedBody";
import { BffError } from "../../lib/server/engineFetch";
import { buildChartReviewMatchFixture } from "../fixtures/chartReview";

const PNG_SIGNATURE = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);

function pngBytes(extra = 32): Uint8Array {
  const body = new Uint8Array(PNG_SIGNATURE.length + extra);
  body.set(PNG_SIGNATURE, 0);
  return body;
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function fakeStreamRequest(options: {
  chunks: Uint8Array[];
  contentLength?: string | null;
}): Request {
  const headers = new Map<string, string>();
  if (options.contentLength !== null && options.contentLength !== undefined) {
    headers.set("content-length", options.contentLength);
  }
  let index = 0;
  const stream = new ReadableStream<Uint8Array>({
    pull(controller) {
      if (index < options.chunks.length) {
        controller.enqueue(options.chunks[index]);
        index += 1;
      } else {
        controller.close();
      }
    },
  });
  return {
    headers: { get: (key: string) => headers.get(key.toLowerCase()) ?? null },
    body: stream,
  } as unknown as Request;
}

describe("POST /api/chart-review/[symbol]", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("validates symbol before reading the body", async () => {
    const request = new Request("http://localhost/api/chart-review/DOGEUSDT?timeframe=H1", {
      method: "POST",
      headers: { "content-type": "image/png" },
      body: pngBytes() as unknown as BodyInit,
    });
    const response = await POST(request, { params: Promise.resolve({ symbol: "DOGEUSDT" }) });
    expect(response.status).toBe(400);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("accepts a valid PNG and forwards it byte-identically", async () => {
    fetchMock.mockResolvedValueOnce(jsonResponse(buildChartReviewMatchFixture()));
    const body = pngBytes();
    const request = new Request("http://localhost/api/chart-review/BTCUSDT?timeframe=H1", {
      method: "POST",
      headers: { "content-type": "image/png" },
      body: body as unknown as BodyInit,
    });
    const response = await POST(request, { params: Promise.resolve({ symbol: "BTCUSDT" }) });
    expect(response.status).toBe(200);
    const [, options] = fetchMock.mock.calls[0] as [string, RequestInit];
    const forwarded = options.body as Uint8Array;
    expect(Array.from(forwarded)).toEqual(Array.from(body));
    expect((options.headers as Record<string, string>)["content-type"]).toBe("image/png");
  });

  it("accepts genuine date-keyed D1 authoritative context", async () => {
    const fixture = buildChartReviewMatchFixture();
    fixture.authoritative_market_snapshot.latest_closed_candle_open_time = "2026-09-20";
    fixture.provenance.analysis_open_time = "2026-09-20";
    fetchMock.mockResolvedValueOnce(jsonResponse(fixture));
    const request = new Request("http://localhost/api/chart-review/SPX?timeframe=D1", {
      method: "POST",
      headers: { "content-type": "image/png" },
      body: pngBytes() as unknown as BodyInit,
    });

    const response = await POST(request, { params: Promise.resolve({ symbol: "SPX" }) });
    expect(response.status).toBe(200);
  });

  it("rejects an unsupported media type before reading the body", async () => {
    const request = new Request("http://localhost/api/chart-review/BTCUSDT?timeframe=H1", {
      method: "POST",
      headers: { "content-type": "application/pdf" },
      body: pngBytes() as unknown as BodyInit,
    });
    const response = await POST(request, { params: Promise.resolve({ symbol: "BTCUSDT" }) });
    expect(response.status).toBe(415);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects a zero-byte body", async () => {
    const request = new Request("http://localhost/api/chart-review/BTCUSDT?timeframe=H1", {
      method: "POST",
      headers: { "content-type": "image/png" },
      body: new Uint8Array(0) as unknown as BodyInit,
    });
    const response = await POST(request, { params: Promise.resolve({ symbol: "BTCUSDT" }) });
    expect(response.status).toBe(422);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects a MIME/signature mismatch before forwarding upstream", async () => {
    const jpegSignature = new Uint8Array([0xff, 0xd8, 0xff, 0, 0, 0]);
    const request = new Request("http://localhost/api/chart-review/BTCUSDT?timeframe=H1", {
      method: "POST",
      headers: { "content-type": "image/png" },
      body: jpegSignature as unknown as BodyInit,
    });
    const response = await POST(request, { params: Promise.resolve({ symbol: "BTCUSDT" }) });
    expect(response.status).toBe(422);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("never leaks the engine URL on an upstream network failure", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("fetch failed"));
    const request = new Request("http://localhost/api/chart-review/BTCUSDT?timeframe=H1", {
      method: "POST",
      headers: { "content-type": "image/png" },
      body: pngBytes() as unknown as BodyInit,
    });
    const response = await POST(request, { params: Promise.resolve({ symbol: "BTCUSDT" }) });
    expect(response.status).toBe(502);
    const text = await response.text();
    expect(text).not.toContain("127.0.0.1");
  });
});

describe("readBoundedBody", () => {
  it("rejects a body exceeding maxBytes via the streaming counter alone (no Content-Length)", async () => {
    const chunk = new Uint8Array(10);
    const request = fakeStreamRequest({ chunks: [chunk, chunk, chunk] });
    await expect(readBoundedBody(request, 15)).rejects.toBeInstanceOf(BffError);
  });

  it("rejects when a lying Content-Length understates the real oversized body", async () => {
    const chunk = new Uint8Array(10);
    const request = fakeStreamRequest({ chunks: [chunk, chunk, chunk], contentLength: "5" });
    await expect(readBoundedBody(request, 15)).rejects.toBeInstanceOf(BffError);
  });

  it("rejects Content-Length greater than maxBytes before ever reading the body", async () => {
    const getReader = vi.fn();
    const request = {
      headers: { get: (key: string) => (key.toLowerCase() === "content-length" ? "999999999" : null) },
      body: { getReader },
    } as unknown as Request;
    await expect(readBoundedBody(request, 100)).rejects.toBeInstanceOf(BffError);
    expect(getReader).not.toHaveBeenCalled();
  });

  it("rejects a malformed Content-Length header", async () => {
    const request = fakeStreamRequest({ chunks: [new Uint8Array(4)], contentLength: "not-a-number" });
    await expect(readBoundedBody(request, 100)).rejects.toBeInstanceOf(BffError);
  });

  it("accepts a body exactly at maxBytes", async () => {
    const chunk = new Uint8Array(10);
    const request = fakeStreamRequest({ chunks: [chunk] });
    const result = await readBoundedBody(request, 10);
    expect(result.byteLength).toBe(10);
  });
});
