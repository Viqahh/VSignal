import { NextResponse } from "next/server";
import { readBoundedJsonBody } from "../../../../lib/server/historyBody";
import {
  crossAssetAnalysisRequestSchema,
  crossAssetAnalysisSchema,
} from "../../../../lib/contracts/crossAssetAnalysis";
import {
  ANALYSIS_V3_BFF_TIMEOUT_MS,
  BffError,
  callEngine,
  HISTORY_CAPTURE_HEADER_NAME,
  sanitizedEngineErrorBody,
} from "../../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

function noStoreJson(
  body: unknown,
  status: number,
  captureHeader: string | null = null,
): NextResponse {
  const headers: Record<string, string> = { "Cache-Control": "no-store" };
  if (captureHeader !== null) headers[HISTORY_CAPTURE_HEADER_NAME] = captureHeader;
  return NextResponse.json(body, { status, headers });
}

export async function POST(request: Request): Promise<NextResponse> {
  let raw: unknown;
  try {
    raw = await readBoundedJsonBody(request, 16 * 1024);
  } catch (cause) {
    // Bounded before zod validates anything (residual zod 3 memory advisory).
    if (cause instanceof Error && "httpStatus" in cause && cause.httpStatus === 413) {
      return noStoreJson({ detail: { code: "INVALID_CROSS_ASSET_REQUEST", message: "request too large" } }, 413);
    }
    return noStoreJson({ detail: { code: "INVALID_CROSS_ASSET_REQUEST", message: "malformed request" } }, 400);
  }
  const body = crossAssetAnalysisRequestSchema.safeParse(raw);
  if (!body.success) {
    return noStoreJson(
      { detail: { code: "INVALID_CROSS_ASSET_REQUEST", message: "invalid request" } },
      400,
    );
  }

  try {
    const upstream = await callEngine("/api/v1/cross-assets/analysis", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body.data),
      timeoutMs: ANALYSIS_V3_BFF_TIMEOUT_MS,
    });
    if (upstream.httpStatus < 200 || upstream.httpStatus >= 300) {
      return noStoreJson(
        { detail: sanitizedEngineErrorBody(upstream.json) },
        upstream.httpStatus,
      );
    }
    const parsed = crossAssetAnalysisSchema.safeParse(upstream.json);
    if (!parsed.success) {
      return noStoreJson(
        {
          detail: {
            code: "ENGINE_UPSTREAM_ERROR",
            message: "engine returned an unexpected shape",
          },
        },
        502,
      );
    }
    return noStoreJson(parsed.data, 200, upstream.captureHeader);
  } catch (error) {
    if (error instanceof BffError) {
      return noStoreJson(
        { detail: { code: error.code, message: error.message } },
        error.httpStatus,
      );
    }
    return noStoreJson(
      { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } },
      502,
    );
  }
}
