import { engineErrorSchema } from "../contracts/common";

// Deliberately no "server-only" package dependency (not in the A4
// allowed-dependency list) -- this module is only ever imported from
// Next.js Route Handlers under app/api/, never from a Client Component.
// See tests/unit/boundaries.test.ts for the structural guard.

/**
 * Server-only VSIGNAL_ENGINE_BASE_URL resolution. Deliberately read at
 * request time (inside a function), never at module top level / build
 * time, so `next build` never requires a live engine and never bakes a
 * URL into a client bundle. Never prefixed with NEXT_PUBLIC_ -- this
 * value must never reach the browser.
 */
function resolveEngineBaseUrl(): string {
  const configured = process.env.VSIGNAL_ENGINE_BASE_URL;
  if (configured && configured.trim().length > 0) {
    return configured.replace(/\/+$/, "");
  }
  // Documented local-development-only default. Production must configure
  // VSIGNAL_ENGINE_BASE_URL explicitly -- this is not a silent production
  // fallback pretending the engine exists; a real request against this
  // default in a production environment with no engine listening simply
  // fails and is reported as ENGINE_UPSTREAM_ERROR/502, exactly like any
  // other unreachable upstream.
  return "http://127.0.0.1:8000";
}

/** A frontend-only safety ceiling -- NOT a provider availability/latency
 * SLO. A7 owns formal SLOs; this exists only so one hung upstream request
 * cannot hang a BFF route handler indefinitely. */
const BFF_UPSTREAM_TIMEOUT_MS = 20_000;

export type BffErrorCode =
  | "UNSUPPORTED_SYMBOL"
  | "UNSUPPORTED_TIMEFRAME"
  | "ENGINE_UPSTREAM_ERROR"
  | "ENGINE_UPSTREAM_TIMEOUT"
  | "INVALID_CONTENT_LENGTH"
  | "IMAGE_TOO_LARGE"
  | "EMPTY_IMAGE"
  | "UNSUPPORTED_IMAGE_MEDIA_TYPE"
  | "INVALID_IMAGE_CONTENT";

export class BffError extends Error {
  readonly code: BffErrorCode;
  readonly httpStatus: number;

  constructor(code: BffErrorCode, httpStatus: number, message: string) {
    super(message);
    this.code = code;
    this.httpStatus = httpStatus;
  }
}

export interface EngineFetchResult {
  httpStatus: number;
  json: unknown;
}

/**
 * Calls the engine over HTTP, always `cache: "no-store"` (trading/
 * analysis data must never be served from an accidental Next cache), and
 * always sanitizes failure modes before they could ever reach a browser:
 * a non-JSON/malformed upstream body becomes `ENGINE_UPSTREAM_ERROR`; a
 * network failure or non-2xx status the engine's own stable
 * `{"detail":{"code","message"}}` shape doesn't explain becomes a
 * sanitized 502; a request exceeding the safety-ceiling timeout becomes a
 * sanitized 504. The engine URL, any traceback, and any raw
 * provider/Gemini/Binance content are never included in a thrown
 * `BffError`.
 */
export async function callEngine(
  path: string,
  init: { method: "GET" | "POST"; body?: BodyInit; headers?: Record<string, string> },
): Promise<EngineFetchResult> {
  const baseUrl = resolveEngineBaseUrl();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), BFF_UPSTREAM_TIMEOUT_MS);

  let response: Response;
  try {
    response = await fetch(`${baseUrl}${path}`, {
      method: init.method,
      body: init.body,
      headers: init.headers,
      cache: "no-store",
      signal: controller.signal,
    });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw new BffError(
        "ENGINE_UPSTREAM_TIMEOUT",
        504,
        "engine request exceeded the frontend safety timeout",
      );
    }
    throw new BffError("ENGINE_UPSTREAM_ERROR", 502, "engine request failed");
  } finally {
    clearTimeout(timeout);
  }

  const raw = await response.text();
  let json: unknown = undefined;
  if (raw.length > 0) {
    try {
      json = JSON.parse(raw);
    } catch {
      throw new BffError("ENGINE_UPSTREAM_ERROR", 502, "engine returned a malformed response");
    }
  }

  return { httpStatus: response.status, json };
}

/**
 * Given a non-2xx engine response, extract the accepted stable error
 * shape if present, otherwise fall back to a sanitized generic error.
 * Never forwards an unexpected body shape verbatim.
 */
export function sanitizedEngineErrorBody(json: unknown): { code: string; message: string } {
  const parsed = engineErrorSchema.safeParse(json);
  if (parsed.success) {
    return parsed.data.detail;
  }
  return { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected upstream error occurred" };
}
