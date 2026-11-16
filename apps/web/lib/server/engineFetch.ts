import { engineErrorSchema } from "../contracts/common";

// Deliberately no "server-only" package dependency (not in the A4
// allowed-dependency list) -- this module is only ever imported from
// Next.js Route Handlers under app/api/, never from a Client Component.
// See tests/unit/boundaries.test.ts for the structural guard.

/**
 * Frontend-only transport safety ceilings, one per route -- NOT provider
 * SLOs, NOT production latency guarantees, NOT retry budgets. A7 owns
 * formal SLO/load/quota/deployment timeout policy.
 *
 * These are deliberately *not* one shared value: the accepted backend
 * orchestration each route sits in front of has its own bounded
 * worst-case duration, and the BFF ceiling must sit safely outside that
 * window rather than competing with it and firing first (D96):
 *
 * - Analysis: no AI generation, bounded transport protection only.
 * - Explanation: D164 permits one primary + one fallback Gemini call
 *   inside a single service attempt, with a ~32s engine ceiling, plus
 *   authoritative analysis acquisition beforehand.
 * - Chart Review: D164 permits one primary + one fallback Gemini call
 *   inside a single service attempt, with a ~42s engine ceiling, plus
 *   authoritative analysis acquisition beforehand.
 *
 * If the BFF ceiling fired before the backend's own bounded window
 * elapsed, a legitimate backend `TIMEOUT`/`PROVIDER_ERROR` degradation
 * (HTTP 200, deterministic/authoritative data intact) could never reach
 * the browser -- the BFF would report a sanitized 504 first, destroying
 * the accepted graceful-degradation invariant that AI/provider failure
 * must never destroy deterministic/authoritative data.
 */
export const ANALYSIS_BFF_TIMEOUT_MS = 30_000;

/**
 * A9C (D128): the v3 multi-strategy analysis boundary. Like v1 analysis
 * it performs no AI generation, but a `NEWS`/`AUTO` request additionally
 * performs one server-side Alpha Vantage `NEWS_SENTIMENT` acquisition
 * before composing the snapshot, so the ceiling sits above the v1
 * analysis one. Still a frontend transport safety ceiling only -- not an
 * SLO, not a provider retry budget. It must stay generous enough that a
 * legitimate graceful NEWS degradation (HTTP 200 with a recorded
 * degradation reason) can reach the browser rather than being masked by
 * a sanitized 504 fired first by this timer.
 */
export const ANALYSIS_V3_BFF_TIMEOUT_MS = 45_000;

/**
 * The ceiling for a boundary that generates an AI explanation: the v1
 * explanation route, and the v3 explanation route, which does strictly
 * more than the v3 *analysis* route above -- it builds the same v3
 * deterministic snapshot (including, for NEWS/AUTO, one Alpha Vantage
 * acquisition) and then runs the bounded provider orchestration on top
 * of it. A route that waits on AI generation must never be given
 * `ANALYSIS_V3_BFF_TIMEOUT_MS`: the engine's own AI window alone is
 * 32s, so a slow deterministic leg plus a provider timeout exceeds 45s
 * and the sanitized 504 would fire first -- masking exactly the
 * graceful AI degradation (HTTP 200, deterministic data intact, reason
 * code recorded) that these ceilings exist to let through. Frontend
 * transport safety ceiling only; it adds no retry, no provider call and
 * no provider budget.
 */
export const EXPLANATION_BFF_TIMEOUT_MS = 60_000;
export const CHART_REVIEW_BFF_TIMEOUT_MS = 60_000;

/**
 * A5 (D99): the History BFF routes never call Binance/Gemini and never
 * wait on AI provider orchestration -- a short, finite transport ceiling
 * is sufficient. Frontend transport safety ceiling only, not a
 * production SLO; covers the complete fetch + response-body lifecycle
 * exactly like the three ceilings above (D97), via the same
 * `callEngine()` implementation -- no alternative fetch helper exists.
 */
export const HISTORY_BFF_TIMEOUT_MS = 15_000;

/**
 * A6: the scanner performs four sequential authoritative market-data
 * acquisitions server-side (one per canonical symbol, reusing the
 * accepted `AnalysisHttpService`) before responding -- no AI, no
 * `ReferenceQuote`. This is a frontend transport safety ceiling only,
 * not an SLO/latency guarantee/provider retry policy; it covers the
 * complete fetch + response-body lifecycle via the same `callEngine()`
 * implementation as every other route (D97) -- no alternative fetch
 * helper exists.
 */
export const SCANNER_BFF_TIMEOUT_MS = 60_000;

/**
 * A12C: the gated Performance reads. Both engine endpoints are read-only
 * and call no provider, but neither is instant: the historical one
 * re-verifies a 7 MB sealed artifact against two SHA-256 digests on every
 * load, and the forward one replays each tracked signal's event stream
 * through the accepted resolver. A frontend transport safety ceiling
 * only, not an SLO.
 */
export const PERFORMANCE_BFF_TIMEOUT_MS = 20_000;

/**
 * The two artifact-signing headers the BFF may inspect/forward (A5,
 * D99, D165.2) -- never arbitrary FastAPI headers. Their values bind to
 * specific accepted public artifacts. `callEngine()` applies a cheap
 * structural sanity check (length + character set) before exposing
 * either header to a caller.
 */
export const HISTORY_CAPTURE_HEADER_NAME = "X-VSignal-History-Capture";
export const EXPLANATION_SNAPSHOT_HEADER_NAME = "X-VSignal-Explanation-Snapshot";
const MAX_FORWARDED_CAPTURE_HEADER_LENGTH = 512;
const CAPTURE_HEADER_SYNTAX = /^[A-Za-z0-9._-]+$/;

/**
 * Server-only VSIGNAL_ENGINE_BASE_URL resolution. Deliberately read at
 * request time (inside a function), never at module top level / build
 * time, so `next build` never requires a live engine and never bakes a
 * URL into a client bundle. Never prefixed with NEXT_PUBLIC_ -- this
 * value must never reach the browser.
 *
 * Fails closed in production (D96): the `http://127.0.0.1:8000` default
 * is a documented **local development/test convenience only** --
 * `NODE_ENV === "production"` with no configured
 * `VSIGNAL_ENGINE_BASE_URL` never silently pretends a local engine
 * exists. Instead this throws a `BffError` *before* any network access
 * is attempted, so a production deployment with missing configuration
 * performs zero upstream fetch calls rather than quietly trying (and
 * failing against) `localhost`.
 */
function resolveEngineBaseUrl(): string {
  const configured = process.env.VSIGNAL_ENGINE_BASE_URL;
  if (configured && configured.trim().length > 0) {
    return configured.trim().replace(/\/+$/, "");
  }
  if (process.env.NODE_ENV !== "production") {
    // Local development/test convenience only -- see module docstring.
    return "http://127.0.0.1:8000";
  }
  throw new BffError(
    "ENGINE_UPSTREAM_ERROR",
    503,
    "engine configuration is unavailable",
  );
}

/** Keep owner-local bearer tokens away from a misconfigured remote engine. */
export function localEngineOnly(): boolean {
  try {
    const url = new URL(resolveEngineBaseUrl());
    return url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname) &&
      !url.username && !url.password;
  } catch {
    return false;
  }
}

export type BffErrorCode =
  | "UNSUPPORTED_SYMBOL"
  | "UNSUPPORTED_TIMEFRAME"
  // A9C (D128) v3 selection inputs -- mirror the engine's own stable
  // codes from `app/api/analysis_v3.py`/`app.trading_modes.domain`.
  | "UNSUPPORTED_TRADING_STYLE"
  | "UNSUPPORTED_STRATEGY_FAMILY"
  | "INVALID_CROSS_ASSET_REQUEST"
  | "CROSS_ASSET_ANALYSIS_UNAVAILABLE"
  | "CROSS_ASSET_ANALYSIS_INCOMPATIBLE"
  | "CROSS_ASSET_INSUFFICIENT_HISTORY"
  | "CROSS_ASSET_INVALID_HISTORY"
  | "CROSS_ASSET_STALE_DATA"
  | "ENGINE_UPSTREAM_ERROR"
  | "ENGINE_UPSTREAM_TIMEOUT"
  | "INVALID_CONTENT_LENGTH"
  | "IMAGE_TOO_LARGE"
  | "EMPTY_IMAGE"
  | "UNSUPPORTED_IMAGE_MEDIA_TYPE"
  | "INVALID_IMAGE_CONTENT"
  // A5 (D99) History error codes -- mirror the engine's own stable
  // `app.history.errors` vocabulary exactly.
  | "HISTORY_UNAVAILABLE"
  | "INVALID_HISTORY_SESSION"
  | "INVALID_HISTORY_CAPTURE"
  | "INVALID_HISTORY_ARTIFACT"
  | "HISTORY_ARTIFACT_TOO_LARGE"
  | "HISTORY_NOT_FOUND"
  | "HISTORY_IDEMPOTENCY_CONFLICT"
  | "HISTORY_NOTE_CONFLICT"
  | "INVALID_HISTORY_CURSOR"
  | "HISTORY_DATA_INTEGRITY_ERROR";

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
  /**
   * The upstream `X-VSignal-History-Capture` response header, when
   * present and syntactically sane -- `null` otherwise (absent,
   * oversized, or containing an unexpected character). This is the
   * *only* upstream header ever surfaced through `EngineFetchResult`;
   * no route can accidentally forward an arbitrary FastAPI header to
   * the browser through this mechanism.
   */
  captureHeader: string | null;
  explanationSnapshotHeader: string | null;
}

function extractSafeTokenHeader(response: Response, name: string): string | null {
  const raw = response.headers.get(name);
  if (raw === null) return null;
  if (raw.length === 0 || raw.length > MAX_FORWARDED_CAPTURE_HEADER_LENGTH) return null;
  if (!CAPTURE_HEADER_SYNTAX.test(raw)) return null;
  return raw;
}

/**
 * Calls the engine over HTTP, always `cache: "no-store"` (trading/
 * analysis data must never be served from an accidental Next cache), and
 * always sanitizes failure modes before they could ever reach a browser:
 * a non-JSON/malformed upstream body becomes `ENGINE_UPSTREAM_ERROR`; a
 * network failure or non-2xx status the engine's own stable
 * `{"detail":{"code","message"}}` shape doesn't explain becomes a
 * sanitized 502; a request exceeding `timeoutMs` becomes a sanitized
 * 504. Missing production engine configuration is rejected by
 * `resolveEngineBaseUrl()` before this function ever constructs a
 * timer or issues a `fetch()` call. The engine URL, any traceback, and
 * any raw provider/Gemini/Binance content are never included in a
 * thrown `BffError`.
 *
 * `timeoutMs` is mandatory and route-specific -- see
 * `ANALYSIS_BFF_TIMEOUT_MS`/`EXPLANATION_BFF_TIMEOUT_MS`/
 * `CHART_REVIEW_BFF_TIMEOUT_MS` above. There is deliberately no shared
 * default, so a caller can never forget to pick the ceiling appropriate
 * to the accepted backend orchestration it is calling into.
 *
 * D97: the safety-ceiling timer covers the *entire* network operation --
 * request initiation, response headers, AND response body consumption --
 * not just `fetch()` settling. A server can return headers promptly and
 * then stall or slow-drip the body; if the timer were cleared as soon as
 * `fetch()` resolved (D96's shape), `response.text()` would run fully
 * outside the route's safety ceiling and could hang indefinitely. The
 * single `AbortSignal` passed to `fetch()` also governs the body-read
 * step (`response.text()` observes the same signal per the Fetch/Streams
 * spec), so the same abort that would cancel a stalled connection also
 * interrupts a stalled body read; the timer is only ever cleared once
 * both steps have settled.
 */
export async function callEngine(
  path: string,
  init: {
    method: "GET" | "POST";
    body?: BodyInit;
    headers?: Record<string, string>;
    timeoutMs: number;
  },
): Promise<EngineFetchResult> {
  const baseUrl = resolveEngineBaseUrl();
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), init.timeoutMs);

  let httpStatus: number;
  let raw: string;
  let captureHeader: string | null = null;
  let explanationSnapshotHeader: string | null = null;
  try {
    const response = await fetch(`${baseUrl}${path}`, {
      method: init.method,
      body: init.body,
      headers: init.headers,
      cache: "no-store",
      signal: controller.signal,
    });
    httpStatus = response.status;
    captureHeader = extractSafeTokenHeader(response, HISTORY_CAPTURE_HEADER_NAME);
    explanationSnapshotHeader = extractSafeTokenHeader(
      response,
      EXPLANATION_SNAPSHOT_HEADER_NAME,
    );
    raw = await response.text();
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

  let json: unknown = undefined;
  if (raw.length > 0) {
    try {
      json = JSON.parse(raw);
    } catch {
      throw new BffError("ENGINE_UPSTREAM_ERROR", 502, "engine returned a malformed response");
    }
  }

  return { httpStatus, json, captureHeader, explanationSnapshotHeader };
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
