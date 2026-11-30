import { NextResponse } from "next/server";
import { readBoundedJsonBody } from "../../../../../lib/server/historyBody";
import {
  crossAssetAnalysisRequestSchema,
  crossAssetAnalysisSchema,
} from "../../../../../lib/contracts/crossAssetAnalysis";
import {
  ANALYSIS_V3_BFF_TIMEOUT_MS,
  BffError,
  callEngine,
  EXPLANATION_SNAPSHOT_HEADER_NAME,
  sanitizedEngineErrorBody,
} from "../../../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

function json(body: unknown, status: number, snapshot: string | null = null): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: {
      "Cache-Control": "no-store",
      ...(snapshot ? { [EXPLANATION_SNAPSHOT_HEADER_NAME]: snapshot } : {}),
    },
  });
}

export async function POST(request: Request): Promise<NextResponse> {
  let raw: unknown;
  try {
    raw = await readBoundedJsonBody(request, 16 * 1024);
  } catch (cause) {
    // Bounded before zod validates anything (residual zod 3 memory advisory).
    if (cause instanceof Error && "httpStatus" in cause && cause.httpStatus === 413) {
      return json({ detail: { code: "INVALID_CROSS_ASSET_REQUEST", message: "request too large" } }, 413);
    }
    return json({ detail: { code: "INVALID_CROSS_ASSET_REQUEST", message: "malformed request" } }, 400);
  }
  const body = crossAssetAnalysisRequestSchema.safeParse(raw);
  if (!body.success) {
    return json({ detail: { code: "INVALID_CROSS_ASSET_REQUEST", message: "invalid request" } }, 400);
  }
  try {
    const upstream = await callEngine("/api/v1/cross-assets/analysis/deterministic", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(body.data),
      timeoutMs: ANALYSIS_V3_BFF_TIMEOUT_MS,
    });
    if (upstream.httpStatus < 200 || upstream.httpStatus >= 300) {
      return json({ detail: sanitizedEngineErrorBody(upstream.json) }, upstream.httpStatus);
    }
    const parsed = crossAssetAnalysisSchema.safeParse(upstream.json);
    if (!parsed.success) {
      return json({ detail: { code: "ENGINE_UPSTREAM_ERROR", message: "engine returned an unexpected shape" } }, 502);
    }
    return json(parsed.data, 200, upstream.explanationSnapshotHeader);
  } catch (error) {
    if (error instanceof BffError) {
      return json({ detail: { code: error.code, message: error.message } }, error.httpStatus);
    }
    return json({ detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } }, 502);
  }
}
