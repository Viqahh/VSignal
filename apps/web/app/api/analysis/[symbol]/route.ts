import { NextResponse } from "next/server";
import { decisionSupportAnalysisSchema } from "../../../../lib/contracts/analysis";
import { isSupportedSymbol, isSupportedTimeframe } from "../../../../lib/product/constants";
import {
  ANALYSIS_BFF_TIMEOUT_MS,
  BffError,
  callEngine,
  EXPLANATION_SNAPSHOT_HEADER_NAME,
  HISTORY_CAPTURE_HEADER_NAME,
  sanitizedEngineErrorBody,
} from "../../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

function noStoreJson(
  body: unknown,
  status: number,
  extraHeaders?: Record<string, string>,
): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: { "Cache-Control": "no-store", ...extraHeaders },
  });
}

/**
 * Same-origin BFF for `GET /api/v1/analysis/{symbol}`. Forwards only the
 * canonical `symbol` (from the route segment) and `timeframe` (from the
 * query string) -- no other client-supplied query parameter, header, or
 * body ever reaches the engine. This is the one validation/sanitization
 * boundary between the browser and the engine; the browser never learns
 * the engine's base URL.
 */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ symbol: string }> },
): Promise<NextResponse> {
  const { symbol: rawSymbol } = await params;
  const symbol = rawSymbol.toUpperCase();
  const timeframe = new URL(request.url).searchParams.get("timeframe")?.toUpperCase() ?? "";

  if (!isSupportedSymbol(symbol)) {
    return noStoreJson(
      { detail: { code: "UNSUPPORTED_SYMBOL", message: "unsupported symbol" } },
      400,
    );
  }
  if (!isSupportedTimeframe(timeframe)) {
    return noStoreJson(
      { detail: { code: "UNSUPPORTED_TIMEFRAME", message: "unsupported timeframe" } },
      400,
    );
  }

  try {
    const { httpStatus, json, captureHeader, explanationSnapshotHeader } = await callEngine(
      `/api/v1/analysis/${encodeURIComponent(symbol)}?timeframe=${encodeURIComponent(timeframe)}`,
      { method: "GET", timeoutMs: ANALYSIS_BFF_TIMEOUT_MS },
    );

    if (httpStatus < 200 || httpStatus >= 300) {
      return noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    }

    const parsed = decisionSupportAnalysisSchema.safeParse(json);
    if (!parsed.success) {
      return noStoreJson(
        { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "engine returned an unexpected shape" } },
        502,
      );
    }

    // A5 (D99): forward the one validated capture-token header, if the
    // engine emitted one, so the browser can offer "Save to History"
    // for this exact snapshot. Never fabricated when absent.
    return noStoreJson(
      parsed.data,
      200,
      {
        ...(captureHeader ? { [HISTORY_CAPTURE_HEADER_NAME]: captureHeader } : {}),
        ...(explanationSnapshotHeader
          ? { [EXPLANATION_SNAPSHOT_HEADER_NAME]: explanationSnapshotHeader }
          : {}),
      },
    );
  } catch (error) {
    if (error instanceof BffError) {
      return noStoreJson({ detail: { code: error.code, message: error.message } }, error.httpStatus);
    }
    return noStoreJson(
      { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } },
      502,
    );
  }
}
