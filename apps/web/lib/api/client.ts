import { decisionSupportAnalysisSchema, type DecisionSupportAnalysis } from "../contracts/analysis";
import {
  decisionSupportAnalysisV3Schema,
  type DecisionSupportAnalysisV3,
} from "../contracts/analysisV3";
import {
  explanationHttpResponseSchema,
  explanationV3HttpResponseSchema,
  type ExplanationHttpResponse,
  type ExplanationV3HttpResponse,
} from "../contracts/explanation";
import { chartReviewResultSchema, type ChartReviewResult } from "../contracts/chartReview";
import { engineErrorSchema } from "../contracts/common";
import {
  crossAssetCatalogSchema,
  type CrossAssetCatalog,
} from "../contracts/crossAssets";
import {
  crossAssetAnalysisSchema,
  type CrossAssetAnalysis,
} from "../contracts/crossAssetAnalysis";
import {
  historyEntryDetailSchema,
  historyListResponseSchema,
  historyNoteRevisionSchema,
  type HistoryArtifactType,
  type HistoryEntryDetail,
  type HistoryListResponse,
  type HistoryNoteRevision,
  type HistoryTimeframe,
} from "../contracts/history";
import type { Symbol, Timeframe } from "../product/constants";
import type {
  StrategyFamily,
  TradingStyle,
  V3Timeframe,
} from "../product/v3Constants";
import { dailyScannerResultSchema, type DailyScannerResult, type ScannerTimeframe } from "../contracts/scanner";

export class ApiError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

/** The `X-VSignal-History-Capture` header value, when the BFF forwarded
 * one -- `null` when saving to History is currently unavailable for this
 * result (missing/malformed engine signing configuration). */
export type CaptureToken = string | null;
export type ExplanationSnapshotToken = string | null;

async function parseErrorBody(response: Response): Promise<ApiError> {
  let json: unknown;
  try {
    json = await response.json();
  } catch {
    return new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response");
  }
  const parsed = engineErrorSchema.safeParse(json);
  if (parsed.success) {
    return new ApiError(parsed.data.detail.code, parsed.data.detail.message);
  }
  return new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response");
}

function readCaptureToken(response: Response): CaptureToken {
  return response.headers.get("X-VSignal-History-Capture");
}

function readExplanationSnapshotToken(response: Response): ExplanationSnapshotToken {
  return response.headers.get("X-VSignal-Explanation-Snapshot");
}

export async function fetchAnalysis(
  symbol: Symbol,
  timeframe: Timeframe,
  signal: AbortSignal,
): Promise<{
  data: DecisionSupportAnalysis;
  captureToken: CaptureToken;
  explanationToken?: ExplanationSnapshotToken;
}> {
  const response = await fetch(
    `/api/analysis/${symbol}?timeframe=${timeframe}`,
    { method: "GET", signal, cache: "no-store" },
  );
  if (!response.ok) throw await parseErrorBody(response);
  const captureToken = readCaptureToken(response);
  const explanationToken = readExplanationSnapshotToken(response);
  const json = await response.json();
  const parsed = decisionSupportAnalysisSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return { data: parsed.data, captureToken, explanationToken };
}

export async function fetchAnalysisV3Snapshot(
  params: Parameters<typeof fetchAnalysisV3>[0],
  signal: AbortSignal,
): Promise<{
  data: DecisionSupportAnalysisV3;
  captureToken: CaptureToken;
  explanationToken: ExplanationSnapshotToken;
}> {
  const query = new URLSearchParams({
    timeframe: params.timeframe,
    trading_style: params.tradingStyle,
    strategy_family: params.strategyFamily,
  });
  const response = await fetch(`/api/v3/analysis/${params.symbol}?${query.toString()}`, {
    method: "GET",
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = decisionSupportAnalysisV3Schema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return {
    data: parsed.data,
    captureToken: readCaptureToken(response),
    explanationToken: readExplanationSnapshotToken(response),
  };
}

/**
 * A9C (D128): runs one accepted v3 multi-strategy analysis through the
 * same-origin BFF. All four inputs are canonical enum values from
 * `lib/product/v3Constants.ts`; the response is validated against the
 * strict v3 contract and never cast from unknown JSON.
 */
export async function fetchAnalysisV3(
  params: {
    symbol: Symbol;
    timeframe: V3Timeframe;
    tradingStyle: TradingStyle;
    strategyFamily: StrategyFamily;
  },
  signal: AbortSignal,
): Promise<DecisionSupportAnalysisV3> {
  const query = new URLSearchParams({
    timeframe: params.timeframe,
    trading_style: params.tradingStyle,
    strategy_family: params.strategyFamily,
  });
  const response = await fetch(`/api/v3/analysis/${params.symbol}?${query.toString()}`, {
    method: "GET",
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = decisionSupportAnalysisV3Schema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

export async function fetchExplanationV3(
  params: {
    symbol: Symbol;
    timeframe: V3Timeframe;
    tradingStyle: TradingStyle;
    strategyFamily: StrategyFamily;
  },
  signal: AbortSignal,
): Promise<{ data: ExplanationV3HttpResponse; captureToken: CaptureToken }> {
  const query = new URLSearchParams({
    timeframe: params.timeframe,
    trading_style: params.tradingStyle,
    strategy_family: params.strategyFamily,
  });
  const response = await fetch(`/api/v3/explanations/${params.symbol}?${query.toString()}`, {
    method: "POST",
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw await parseErrorBody(response);
  const captureToken = readCaptureToken(response);
  const json = await response.json();
  const parsed = explanationV3HttpResponseSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return { data: parsed.data, captureToken };
}

/**
 * The server-owned cross-asset catalog (D156).
 *
 * Read-only metadata: instruments, display names, asset classes, the
 * seven supported timeframes and each instrument's data status. It
 * carries no price, no signal and no vendor ticker, so a failure here can
 * never degrade into fabricated market data -- the caller shows the
 * cross-asset groups as unavailable instead.
 */
export async function fetchCrossAssetCatalog(
  signal: AbortSignal,
): Promise<CrossAssetCatalog> {
  const response = await fetch("/api/cross-assets", {
    method: "GET",
    signal,
    cache: "no-store",
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = crossAssetCatalogSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

export async function fetchCrossAssetAnalysis(
  params: {
    instrument: string;
    timeframe: V3Timeframe | null;
    style: TradingStyle;
    strategy: StrategyFamily;
  },
  signal: AbortSignal,
): Promise<{ data: CrossAssetAnalysis; captureToken: CaptureToken }> {
  const response = await fetch("/api/cross-assets/analysis", {
    method: "POST",
    signal,
    cache: "no-store",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!response.ok) throw await parseErrorBody(response);
  const captureToken = readCaptureToken(response);
  const json = await response.json();
  const parsed = crossAssetAnalysisSchema.safeParse(json);
  if (!parsed.success) {
    throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  }
  return { data: parsed.data, captureToken };
}

export async function fetchCrossAssetDeterministicAnalysis(
  params: Parameters<typeof fetchCrossAssetAnalysis>[0],
  signal: AbortSignal,
): Promise<{ data: CrossAssetAnalysis; explanationToken: ExplanationSnapshotToken }> {
  const response = await fetch("/api/cross-assets/analysis/deterministic", {
    method: "POST",
    signal,
    cache: "no-store",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = crossAssetAnalysisSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return { data: parsed.data, explanationToken: readExplanationSnapshotToken(response) };
}

async function postSnapshot<T>(
  kind: "analysis" | "analysis-v3" | "cross-asset",
  artifact: unknown,
  snapshotToken: string,
  schema: { safeParse(value: unknown): { success: boolean; data?: T } },
  signal: AbortSignal,
): Promise<{ data: T; captureToken: CaptureToken }> {
  const response = await fetch(`/api/snapshot-explanations/${kind}`, {
    method: "POST",
    signal,
    cache: "no-store",
    headers: {
      "content-type": "application/json",
      "X-VSignal-Explanation-Snapshot": snapshotToken,
    },
    body: JSON.stringify(artifact),
  });
  if (!response.ok) throw await parseErrorBody(response);
  const parsed = schema.safeParse(await response.json());
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return { data: parsed.data as T, captureToken: readCaptureToken(response) };
}

export function fetchAnalysisSnapshotExplanation(
  artifact: DecisionSupportAnalysis,
  token: string,
  signal: AbortSignal,
) {
  return postSnapshot("analysis", artifact, token, explanationHttpResponseSchema, signal);
}

export function fetchAnalysisV3SnapshotExplanation(
  artifact: DecisionSupportAnalysisV3,
  token: string,
  signal: AbortSignal,
) {
  return postSnapshot("analysis-v3", artifact, token, explanationV3HttpResponseSchema, signal);
}

export function fetchCrossAssetSnapshotExplanation(
  artifact: CrossAssetAnalysis,
  token: string,
  signal: AbortSignal,
) {
  return postSnapshot("cross-asset", artifact, token, crossAssetAnalysisSchema, signal);
}

export async function fetchExplanation(
  symbol: Symbol,
  timeframe: Timeframe,
  signal: AbortSignal,
): Promise<{ data: ExplanationHttpResponse; captureToken: CaptureToken }> {
  const response = await fetch(
    `/api/explanations/${symbol}?timeframe=${timeframe}`,
    { method: "POST", signal, cache: "no-store" },
  );
  if (!response.ok) throw await parseErrorBody(response);
  const captureToken = readCaptureToken(response);
  const json = await response.json();
  const parsed = explanationHttpResponseSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return { data: parsed.data, captureToken };
}

export async function postChartReview(
  symbol: string,
  timeframe: V3Timeframe,
  file: File,
  signal: AbortSignal,
): Promise<{ data: ChartReviewResult; captureToken: CaptureToken }> {
  const response = await fetch(`/api/chart-review/${symbol}?timeframe=${timeframe}`, {
    method: "POST",
    signal,
    cache: "no-store",
    headers: { "content-type": file.type },
    body: file,
  });
  if (!response.ok) throw await parseErrorBody(response);
  const captureToken = readCaptureToken(response);
  const json = await response.json();
  const parsed = chartReviewResultSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return { data: parsed.data, captureToken };
}

// --------------------------------------------------------------------------- #
// A5 History / Journal
// --------------------------------------------------------------------------- #

export async function saveHistoryEntry(params: {
  artifactType: HistoryArtifactType;
  artifact: unknown;
  captureToken: string;
  idempotencyKey: string;
  signal?: AbortSignal;
}): Promise<HistoryEntryDetail> {
  const response = await fetch("/api/history", {
    method: "POST",
    cache: "no-store",
    signal: params.signal,
    headers: {
      "content-type": "application/json",
      "X-VSignal-History-Capture": params.captureToken,
      "Idempotency-Key": params.idempotencyKey,
    },
    body: JSON.stringify({ artifact_type: params.artifactType, artifact: params.artifact }),
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = historyEntryDetailSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

export async function listHistory(params: {
  symbol?: string;
  timeframe?: HistoryTimeframe;
  artifactType?: HistoryArtifactType;
  cursor?: string;
  limit?: number;
  signal?: AbortSignal;
}): Promise<HistoryListResponse> {
  const qs = new URLSearchParams();
  if (params.symbol) qs.set("symbol", params.symbol);
  if (params.timeframe) qs.set("timeframe", params.timeframe);
  if (params.artifactType) qs.set("artifact_type", params.artifactType);
  if (params.cursor) qs.set("cursor", params.cursor);
  if (params.limit) qs.set("limit", String(params.limit));
  const query = qs.toString();

  const response = await fetch(`/api/history${query ? `?${query}` : ""}`, {
    method: "GET",
    cache: "no-store",
    signal: params.signal,
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = historyListResponseSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

export async function getHistoryDetail(
  id: string,
  signal?: AbortSignal,
): Promise<HistoryEntryDetail> {
  const response = await fetch(`/api/history/${encodeURIComponent(id)}`, {
    method: "GET",
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = historyEntryDetailSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

export async function saveHistoryNote(params: {
  id: string;
  expectedRevision: number;
  noteText: string;
  idempotencyKey: string;
  signal?: AbortSignal;
}): Promise<HistoryNoteRevision> {
  const response = await fetch(`/api/history/${encodeURIComponent(params.id)}/notes`, {
    method: "POST",
    cache: "no-store",
    signal: params.signal,
    headers: {
      "content-type": "application/json",
      "Idempotency-Key": params.idempotencyKey,
    },
    body: JSON.stringify({
      expected_revision: params.expectedRevision,
      note_text: params.noteText,
    }),
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = historyNoteRevisionSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

// --------------------------------------------------------------------------- #
// A6 Daily Market Scanner / Watchlist
// --------------------------------------------------------------------------- #

/**
 * Runs one on-demand scan of the server's capability-derived canonical universe at
 * `timeframe`. The browser controls only `timeframe` -- there is no
 * symbol/universe parameter. Never triggers a per-card drill-down
 * `/api/analysis` call; the scanner response is presented as-is.
 */
export async function runScanner(
  timeframe: ScannerTimeframe,
  signal?: AbortSignal,
): Promise<DailyScannerResult> {
  const response = await fetch(`/api/scanner?timeframe=${timeframe}`, {
    method: "GET",
    cache: "no-store",
    signal,
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = dailyScannerResultSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}
