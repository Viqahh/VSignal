import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import { GET as listGET, POST as savePOST } from "../../app/api/history/route";
import { GET as detailGET } from "../../app/api/history/[id]/route";
import { POST as notePOST } from "../../app/api/history/[id]/notes/route";
import { HISTORY_SESSION_COOKIE_NAME } from "../../lib/server/historySession";

// A genuinely valid BFF-generated-format cookie (32 raw bytes, canonical
// unpadded base64url) -- distinct from a malformed value like "abc123",
// which D100 Finding 7 requires the BFF to rotate rather than reuse.
const VALID_SESSION_COOKIE = "EzfhBXH43D-cj37Gx0N6_bt0f6u1hAGjtw17PE3R4i8";
import { buildAnalysisFixture } from "../fixtures/analysis";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "content-type": "application/json" },
  });
}

function req(url: string, init?: RequestInit & { cookie?: string }): NextRequest {
  const { cookie, ...rest } = init ?? {};
  const headers = new Headers(rest.headers);
  if (cookie) headers.set("cookie", cookie);
  return new NextRequest(url, { ...rest, headers } as ConstructorParameters<typeof NextRequest>[1]);
}

describe("A5 History BFF routes", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  describe("GET /api/history (list)", () => {
    it("generates and attaches a fresh HttpOnly session cookie when absent", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }));
      const response = await listGET(req("http://localhost/api/history"));
      expect(response.status).toBe(200);
      const setCookie = response.headers.get("set-cookie") ?? "";
      expect(setCookie).toContain(HISTORY_SESSION_COOKIE_NAME);
      expect(setCookie.toLowerCase()).toContain("httponly");
      expect(setCookie.toLowerCase()).toContain("samesite=lax");
      expect(setCookie).toContain("Path=/");
    });

    it("reuses an existing valid session cookie without setting a new one", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }));
      const response = await listGET(
        req("http://localhost/api/history", {
          cookie: `${HISTORY_SESSION_COOKIE_NAME}=${VALID_SESSION_COOKIE}`,
        }),
      );
      expect(response.status).toBe(200);
      expect(response.headers.get("set-cookie")).toBeNull();
      const forwardedHeaders = fetchMock.mock.calls[0][1]?.headers as Record<string, string>;
      expect(forwardedHeaders["X-VSignal-History-Session"]).toBe(VALID_SESSION_COOKIE);
    });

    it("the raw session value never appears in the JSON response body", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }));
      const response = await listGET(
        req("http://localhost/api/history", {
          cookie: `${HISTORY_SESSION_COOKIE_NAME}=${VALID_SESSION_COOKIE}`,
        }),
      );
      const text = await response.text();
      expect(text).not.toContain(VALID_SESSION_COOKIE);
    });

    it("D100 Finding 7: a malformed existing cookie is rotated, never reused/forwarded", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }));
      const response = await listGET(
        req("http://localhost/api/history", { cookie: `${HISTORY_SESSION_COOKIE_NAME}=abc123` }),
      );
      expect(response.status).toBe(200);
      const setCookie = response.headers.get("set-cookie") ?? "";
      expect(setCookie).toContain(HISTORY_SESSION_COOKIE_NAME);
      expect(setCookie.toLowerCase()).toContain("httponly");
      expect(setCookie.toLowerCase()).toContain("samesite=lax");
      expect(setCookie).not.toContain("abc123");
      const forwardedHeaders = fetchMock.mock.calls[0][1]?.headers as Record<string, string>;
      expect(forwardedHeaders["X-VSignal-History-Session"]).not.toBe("abc123");
      expect(forwardedHeaders["X-VSignal-History-Session"]).toBeTruthy();
    });

    it("only forwards allowlisted filter query parameters", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }));
      await listGET(
        req(
          "http://localhost/api/history?symbol=BTCUSDT&timeframe=H1&artifact_type=ANALYSIS&cursor=abc&limit=10&owner_key=x&evil=1",
        ),
      );
      const requestedUrl = fetchMock.mock.calls[0][0] as string;
      expect(requestedUrl).toContain("symbol=BTCUSDT");
      expect(requestedUrl).toContain("timeframe=H1");
      expect(requestedUrl).toContain("artifact_type=ANALYSIS");
      expect(requestedUrl).toContain("cursor=abc");
      expect(requestedUrl).toContain("limit=10");
      expect(requestedUrl).not.toContain("owner_key");
      expect(requestedUrl).not.toContain("evil");
    });

    it("sets Cache-Control: no-store", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }));
      const response = await listGET(req("http://localhost/api/history"));
      expect(response.headers.get("Cache-Control")).toBe("no-store");
    });

    it("sanitizes an engine error without leaking upstream diagnostics", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ detail: { code: "HISTORY_UNAVAILABLE", message: "unavailable" } }, 503),
      );
      const response = await listGET(req("http://localhost/api/history"));
      expect(response.status).toBe(503);
      const body = await response.json();
      expect(body.detail.code).toBe("HISTORY_UNAVAILABLE");
    });

    it("rejects an invalid cursor upstream response mapping safely (malformed shape -> 502)", async () => {
      fetchMock.mockResolvedValueOnce(jsonResponse({ not: "the expected shape" }));
      const response = await listGET(req("http://localhost/api/history"));
      expect(response.status).toBe(502);
    });
  });

  describe("POST /api/history (save)", () => {
    it("forwards the capture token and idempotency key headers", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({
          id: "11111111-1111-1111-1111-111111111111",
          artifact_type: "ANALYSIS",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-01-01T00:00:00Z",
          artifact: buildAnalysisFixture(),
          latest_note: null,
        }),
      );
      const response = await savePOST(
        req("http://localhost/api/history", {
          method: "POST",
          headers: {
            "X-VSignal-History-Capture": "v1.ANALYSIS.abc.def",
            "Idempotency-Key": "22222222-2222-2222-2222-222222222222",
          },
          body: JSON.stringify({ artifact_type: "ANALYSIS", artifact: buildAnalysisFixture() }),
        }),
      );
      expect(response.status).toBe(200);
      const forwardedHeaders = fetchMock.mock.calls[0][1]?.headers as Record<string, string>;
      expect(forwardedHeaders["X-VSignal-History-Capture"]).toBe("v1.ANALYSIS.abc.def");
      expect(forwardedHeaders["Idempotency-Key"]).toBe("22222222-2222-2222-2222-222222222222");
    });

    it("rejects a body over the 1 MiB bound before forwarding upstream", async () => {
      const hugeArtifact = { padding: "x".repeat(2 * 1024 * 1024) };
      const response = await savePOST(
        req("http://localhost/api/history", {
          method: "POST",
          headers: { "Idempotency-Key": "33333333-3333-3333-3333-333333333333" },
          body: JSON.stringify({ artifact_type: "ANALYSIS", artifact: hugeArtifact }),
        }),
      );
      expect(response.status).toBe(413);
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("always attaches Cache-Control: no-store even on error", async () => {
      const response = await savePOST(
        req("http://localhost/api/history", {
          method: "POST",
          headers: { "Idempotency-Key": "33333333-3333-3333-3333-333333333333" },
          body: "not json",
        }),
      );
      expect(response.headers.get("Cache-Control")).toBe("no-store");
    });

    it("D100 Finding 6: missing Idempotency-Key is rejected before any engine fetch", async () => {
      const response = await savePOST(
        req("http://localhost/api/history", {
          method: "POST",
          body: JSON.stringify({ artifact_type: "ANALYSIS", artifact: buildAnalysisFixture() }),
        }),
      );
      expect(response.status).toBe(400);
      expect(fetchMock).not.toHaveBeenCalled();
      const body = await response.json();
      expect(body.detail.code).toBe("INVALID_HISTORY_ARTIFACT");
      expect(response.headers.get("Cache-Control")).toBe("no-store");
    });

    it("D100 Finding 6: a malformed (non-UUID) Idempotency-Key is rejected before any engine fetch", async () => {
      const response = await savePOST(
        req("http://localhost/api/history", {
          method: "POST",
          headers: { "Idempotency-Key": "not-a-uuid" },
          body: JSON.stringify({ artifact_type: "ANALYSIS", artifact: buildAnalysisFixture() }),
        }),
      );
      expect(response.status).toBe(400);
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("D100 Finding 1: a 503 HISTORY_UNAVAILABLE from the engine (e.g. missing signing key) passes through unchanged", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse(
          { detail: { code: "HISTORY_UNAVAILABLE", message: "history capture verification is unavailable" } },
          503,
        ),
      );
      const response = await savePOST(
        req("http://localhost/api/history", {
          method: "POST",
          headers: {
            "X-VSignal-History-Capture": "v1.ANALYSIS.abc.def",
            "Idempotency-Key": "22222222-2222-2222-2222-222222222222",
          },
          body: JSON.stringify({ artifact_type: "ANALYSIS", artifact: buildAnalysisFixture() }),
        }),
      );
      expect(response.status).toBe(503);
      const body = await response.json();
      expect(body.detail.code).toBe("HISTORY_UNAVAILABLE");
    });
  });

  describe("GET /api/history/[id] (detail)", () => {
    it("forwards the session header and validates the response shape", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({
          id: "11111111-1111-1111-1111-111111111111",
          artifact_type: "ANALYSIS",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-01-01T00:00:00Z",
          artifact: buildAnalysisFixture(),
          latest_note: null,
        }),
      );
      const response = await detailGET(
        req("http://localhost/api/history/11111111-1111-1111-1111-111111111111", {
          cookie: `${HISTORY_SESSION_COOKIE_NAME}=${VALID_SESSION_COOKIE}`,
        }),
        { params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }) },
      );
      expect(response.status).toBe(200);
      const forwardedHeaders = fetchMock.mock.calls[0][1]?.headers as Record<string, string>;
      expect(forwardedHeaders["X-VSignal-History-Session"]).toBe(VALID_SESSION_COOKIE);
    });

    it("maps a 404 from the engine straight through", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ detail: { code: "HISTORY_NOT_FOUND", message: "not found" } }, 404),
      );
      const response = await detailGET(
        req("http://localhost/api/history/00000000-0000-0000-0000-000000000000"),
        { params: Promise.resolve({ id: "00000000-0000-0000-0000-000000000000" }) },
      );
      expect(response.status).toBe(404);
    });

    it("D101 Finding B: a non-UUID id is rejected as 404 HISTORY_NOT_FOUND before any engine fetch", async () => {
      const response = await detailGET(req("http://localhost/api/history/not-a-uuid"), {
        params: Promise.resolve({ id: "not-a-uuid" }),
      });
      expect(response.status).toBe(404);
      expect(fetchMock).not.toHaveBeenCalled();
      const body = await response.json();
      expect(body.detail.code).toBe("HISTORY_NOT_FOUND");
      expect(response.headers.get("Cache-Control")).toBe("no-store");
    });

    it("D101 Finding B: a malformed/encoded-junk id is rejected as 404 before any engine fetch", async () => {
      const junk = "11111111-1111-1111-1111-11111111111Z%20../../etc";
      const response = await detailGET(req(`http://localhost/api/history/${encodeURIComponent(junk)}`), {
        params: Promise.resolve({ id: junk }),
      });
      expect(response.status).toBe(404);
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("D101 Finding B: a valid canonical UUID (mixed case) still forwards normally", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({
          id: "11111111-1111-1111-1111-111111111111",
          artifact_type: "ANALYSIS",
          symbol: "BTCUSDT",
          timeframe: "H1",
          saved_at: "2026-01-01T00:00:00Z",
          artifact: buildAnalysisFixture(),
          latest_note: null,
        }),
      );
      const mixedCaseId = "11111111-1111-1111-1111-111111111111".toUpperCase();
      const response = await detailGET(req(`http://localhost/api/history/${mixedCaseId}`), {
        params: Promise.resolve({ id: mixedCaseId }),
      });
      expect(response.status).toBe(200);
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });
  });

  describe("POST /api/history/[id]/notes", () => {
    it("bounds the note body well under 1 MiB (16 KiB ceiling)", async () => {
      const hugeNote = { expected_revision: 0, note_text: "x".repeat(20 * 1024) };
      const response = await notePOST(
        req("http://localhost/api/history/11111111-1111-1111-1111-111111111111/notes", {
          method: "POST",
          headers: { "Idempotency-Key": "44444444-4444-4444-4444-444444444444" },
          body: JSON.stringify(hugeNote),
        }),
        { params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }) },
      );
      expect(response.status).toBe(413);
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("forwards a well-formed note request", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ revision: 1, note_text: "hello", created_at: "2026-01-01T00:00:00Z" }),
      );
      const response = await notePOST(
        req("http://localhost/api/history/11111111-1111-1111-1111-111111111111/notes", {
          method: "POST",
          headers: { "Idempotency-Key": "55555555-5555-5555-5555-555555555555" },
          body: JSON.stringify({ expected_revision: 0, note_text: "hello" }),
        }),
        { params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }) },
      );
      expect(response.status).toBe(200);
    });

    it("D100 Finding 6: missing note Idempotency-Key is rejected before any engine fetch", async () => {
      const response = await notePOST(
        req("http://localhost/api/history/11111111-1111-1111-1111-111111111111/notes", {
          method: "POST",
          body: JSON.stringify({ expected_revision: 0, note_text: "hello" }),
        }),
        { params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }) },
      );
      expect(response.status).toBe(400);
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("D100 Finding 6: a malformed note Idempotency-Key is rejected before any engine fetch", async () => {
      const response = await notePOST(
        req("http://localhost/api/history/11111111-1111-1111-1111-111111111111/notes", {
          method: "POST",
          headers: { "Idempotency-Key": "not-a-uuid" },
          body: JSON.stringify({ expected_revision: 0, note_text: "hello" }),
        }),
        { params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }) },
      );
      expect(response.status).toBe(400);
      expect(fetchMock).not.toHaveBeenCalled();
    });

    it("D101 Finding B: a non-UUID history id is rejected as 404 HISTORY_NOT_FOUND before any engine fetch, even with an otherwise-valid Idempotency-Key/body", async () => {
      const response = await notePOST(
        req("http://localhost/api/history/not-a-uuid/notes", {
          method: "POST",
          headers: { "Idempotency-Key": "66666666-6666-6666-6666-666666666666" },
          body: JSON.stringify({ expected_revision: 0, note_text: "hello" }),
        }),
        { params: Promise.resolve({ id: "not-a-uuid" }) },
      );
      expect(response.status).toBe(404);
      expect(fetchMock).not.toHaveBeenCalled();
      const body = await response.json();
      expect(body.detail.code).toBe("HISTORY_NOT_FOUND");
      expect(response.headers.get("Cache-Control")).toBe("no-store");
    });

    it("D101 Finding B: a valid canonical UUID history id still forwards a note save normally", async () => {
      fetchMock.mockResolvedValueOnce(
        jsonResponse({ revision: 1, note_text: "hello", created_at: "2026-01-01T00:00:00Z" }),
      );
      const response = await notePOST(
        req("http://localhost/api/history/11111111-1111-1111-1111-111111111111/notes", {
          method: "POST",
          headers: { "Idempotency-Key": "77777777-7777-7777-7777-777777777777" },
          body: JSON.stringify({ expected_revision: 0, note_text: "hello" }),
        }),
        { params: Promise.resolve({ id: "11111111-1111-1111-1111-111111111111" }) },
      );
      expect(response.status).toBe(200);
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });
  });
});
