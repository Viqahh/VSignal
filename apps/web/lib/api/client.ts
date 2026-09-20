import { decisionSupportAnalysisSchema, type DecisionSupportAnalysis } from "../contracts/analysis";
import { explanationHttpResponseSchema, type ExplanationHttpResponse } from "../contracts/explanation";
import { chartReviewResultSchema, type ChartReviewResult } from "../contracts/chartReview";
import { engineErrorSchema } from "../contracts/common";
import type { Symbol, Timeframe } from "../product/constants";

export class ApiError extends Error {
  readonly code: string;

  constructor(code: string, message: string) {
    super(message);
    this.code = code;
  }
}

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

export async function fetchAnalysis(
  symbol: Symbol,
  timeframe: Timeframe,
  signal: AbortSignal,
): Promise<DecisionSupportAnalysis> {
  const response = await fetch(
    `/api/analysis/${symbol}?timeframe=${timeframe}`,
    { method: "GET", signal, cache: "no-store" },
  );
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = decisionSupportAnalysisSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

export async function fetchExplanation(
  symbol: Symbol,
  timeframe: Timeframe,
  signal: AbortSignal,
): Promise<ExplanationHttpResponse> {
  const response = await fetch(
    `/api/explanations/${symbol}?timeframe=${timeframe}`,
    { method: "POST", signal, cache: "no-store" },
  );
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = explanationHttpResponseSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}

export async function postChartReview(
  symbol: Symbol,
  timeframe: Timeframe,
  file: File,
  signal: AbortSignal,
): Promise<ChartReviewResult> {
  const response = await fetch(`/api/chart-review/${symbol}?timeframe=${timeframe}`, {
    method: "POST",
    signal,
    cache: "no-store",
    headers: { "content-type": file.type },
    body: file,
  });
  if (!response.ok) throw await parseErrorBody(response);
  const json = await response.json();
  const parsed = chartReviewResultSchema.safeParse(json);
  if (!parsed.success) throw new ApiError("ENGINE_UPSTREAM_ERROR", "unexpected response shape");
  return parsed.data;
}
