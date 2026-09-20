import { decisionSupportAnalysisSchema, type DecisionSupportAnalysis } from "../contracts/analysis";
import { explanationHttpResponseSchema, type ExplanationHttpResponse } from "../contracts/explanation";
import { chartReviewResultSchema, type ChartReviewResult } from "../contracts/chartReview";
import { engineErrorSchema } from "../contracts/common";
import {
  historyEntryDetailSchema,
  historyListResponseSchema,
  historyNoteRevisionSchema,
  type HistoryArtifactType,
  type HistoryEntryDetail,
  type HistoryListResponse,
  type HistoryNoteRevision,
} from "../contracts/history";
import type { Symbol, Timeframe } from "../product/constants";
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

export async function fetchAnalysis(
  symbol: Symbol,
  timeframe: Timeframe,
  signal: AbortSignal,
): Promise<{ data: DecisionSupportAnalysis; captureToken: CaptureToken }> {
  const response = await fetch(
    `/api/analysis/${symbol}?timeframe=${timeframe}`,
    { method: "GET", signal, cache: "no-store" },
  );
  if (!response.ok) throw await parseErrorBody(response);
  const captureToken = readCaptureToken(response);
  const json = await response.json();
  const parsed = decisionSupportAnalysisSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return { data: parsed.data, captureToken };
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
  symbol: Symbol,
  timeframe: Timeframe,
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
  symbol?: Symbol;
  timeframe?: Timeframe;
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
 * Runs one on-demand scan of the fixed four-market canonical universe at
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
