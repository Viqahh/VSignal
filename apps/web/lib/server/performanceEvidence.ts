/**
 * A12C: server-side reads of the two gated A12B analytics endpoints.
 *
 * **Why there is no `app/api/performance/**` route.** Every other engine
 * surface in this app is proxied by a same-origin BFF route because the
 * browser needs to call it. Forward analytics must *not* become
 * browser-callable: a public JSON proxy would be a reachable endpoint
 * serving sealed forward evidence, which is precisely the exposure the
 * A12A review (§B.0) refused to authorize. So the Performance page is a
 * server component, these functions run only on the server, and the
 * browser never addresses the engine's analytics routes at all -- there
 * is no endpoint for it to address.
 *
 * Selector changes therefore travel as query parameters on the page's own
 * URL and are answered by a server render, not by a client fetch.
 *
 * Nothing here retries, caches or aggregates. A failure becomes one
 * typed code; no engine URL, exception text or partial payload reaches
 * the response.
 */

import {
  forwardAnalyticsResponseSchema,
  historicalAnalyticsResponseSchema,
  type ForwardAnalyticsResponse,
  type HistoricalAnalyticsResponse,
} from "../contracts/performance";
import {
  BffError,
  PERFORMANCE_BFF_TIMEOUT_MS,
  callEngine,
  sanitizedEngineErrorBody,
} from "./engineFetch";

/**
 * Why a slice is not displayable. Each value maps to one piece of copy
 * and one treatment; there is no generic "something went wrong" that
 * could be read as "no evidence".
 */
export type PerformanceFailureCode =
  /** The engine's own stable analytics codes. */
  | "HISTORICAL_EVIDENCE_UNAVAILABLE"
  | "FORWARD_EVIDENCE_UNAVAILABLE"
  | "POPULATION_BELOW_DISCLOSURE_FLOOR"
  | "INVALID_PERFORMANCE_FILTER"
  /** The engine answered, but its analytics router is not mounted. */
  | "ANALYTICS_NOT_ENABLED"
  /** The engine answered with a body that is not the accepted contract. */
  | "EVIDENCE_CONTRACT_MISMATCH"
  | "ENGINE_UPSTREAM_ERROR"
  | "ENGINE_UPSTREAM_TIMEOUT";

export type EvidenceResult<T> =
  | { ok: true; data: T }
  | { ok: false; code: PerformanceFailureCode };

const ENGINE_ANALYTICS_CODES = new Set<PerformanceFailureCode>([
  "HISTORICAL_EVIDENCE_UNAVAILABLE",
  "FORWARD_EVIDENCE_UNAVAILABLE",
  "POPULATION_BELOW_DISCLOSURE_FLOOR",
  "INVALID_PERFORMANCE_FILTER",
]);

function failureFor(httpStatus: number, json: unknown): PerformanceFailureCode {
  const { code } = sanitizedEngineErrorBody(json);
  if (ENGINE_ANALYTICS_CODES.has(code as PerformanceFailureCode)) {
    return code as PerformanceFailureCode;
  }
  // A 404 from an engine that is otherwise healthy means the analytics
  // router was never mounted -- the engine's own default-off gate. That
  // is a configuration state, not a failure, and reads very differently
  // to an operator than "evidence unavailable".
  return httpStatus === 404 ? "ANALYTICS_NOT_ENABLED" : "ENGINE_UPSTREAM_ERROR";
}

async function read<T>(
  path: string,
  parse: (json: unknown) => { success: true; data: T } | { success: false },
): Promise<EvidenceResult<T>> {
  let httpStatus: number;
  let json: unknown;
  try {
    ({ httpStatus, json } = await callEngine(path, {
      method: "GET",
      timeoutMs: PERFORMANCE_BFF_TIMEOUT_MS,
    }));
  } catch (error) {
    return {
      ok: false,
      code:
        error instanceof BffError && error.code === "ENGINE_UPSTREAM_TIMEOUT"
          ? "ENGINE_UPSTREAM_TIMEOUT"
          : "ENGINE_UPSTREAM_ERROR",
    };
  }
  if (httpStatus < 200 || httpStatus >= 300) {
    return { ok: false, code: failureFor(httpStatus, json) };
  }
  const parsed = parse(json);
  // A payload that does not match the accepted contract is unavailable
  // evidence. It is never rendered field-by-field for whatever happens
  // to be present.
  if (!parsed.success) return { ok: false, code: "EVIDENCE_CONTRACT_MISMATCH" };
  return { ok: true, data: parsed.data };
}

export async function loadHistoricalEvidence(options: {
  population: string;
  dimension: string;
  key?: string | null;
}): Promise<EvidenceResult<HistoricalAnalyticsResponse>> {
  const query = new URLSearchParams({
    population: options.population,
    dimension: options.dimension,
  });
  if (options.key) query.set("key", options.key);
  return read(`/api/v1/performance/historical?${query.toString()}`, (json) =>
    historicalAnalyticsResponseSchema.safeParse(json),
  );
}

/**
 * The narrowing filters the forward endpoint accepts (`instrument`,
 * `timeframe`, strategy family, ...) are deliberately **not** parameters
 * here. They currently fail closed with `403` for disclosure safety, so
 * offering them would be offering controls that cannot work. `family`
 * and `level` select which target geometry is being reported, which is
 * not a narrowing of the population.
 */
export async function loadForwardEvidence(options: {
  family: string;
  level: string;
  breakdownBy?: string | null;
}): Promise<EvidenceResult<ForwardAnalyticsResponse>> {
  const query = new URLSearchParams({
    family: options.family,
    level: options.level,
  });
  if (options.breakdownBy) query.set("breakdown_by", options.breakdownBy);
  return read(`/api/v1/performance/forward?${query.toString()}`, (json) =>
    forwardAnalyticsResponseSchema.safeParse(json),
  );
}
