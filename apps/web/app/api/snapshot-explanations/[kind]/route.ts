import { NextResponse } from "next/server";
import { MAX_HISTORY_ARTIFACT_BYTES, readBoundedJsonBody } from "../../../../lib/server/historyBody";
import { decisionSupportAnalysisSchema } from "../../../../lib/contracts/analysis";
import { decisionSupportAnalysisV3Schema } from "../../../../lib/contracts/analysisV3";
import { crossAssetAnalysisSchema } from "../../../../lib/contracts/crossAssetAnalysis";
import {
  explanationHttpResponseSchema,
  explanationV3HttpResponseSchema,
} from "../../../../lib/contracts/explanation";
import {
  BffError,
  callEngine,
  EXPLANATION_BFF_TIMEOUT_MS,
  EXPLANATION_SNAPSHOT_HEADER_NAME,
  HISTORY_CAPTURE_HEADER_NAME,
  sanitizedEngineErrorBody,
} from "../../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

const paths = {
  analysis: "/api/v1/snapshot-explanations/analysis",
  "analysis-v3": "/api/v1/snapshot-explanations/analysis-v3",
  "cross-asset": "/api/v1/snapshot-explanations/cross-asset",
} as const;

function json(body: unknown, status: number, capture: string | null = null): NextResponse {
  return NextResponse.json(body, {
    status,
    headers: {
      "Cache-Control": "no-store",
      ...(capture ? { [HISTORY_CAPTURE_HEADER_NAME]: capture } : {}),
    },
  });
}

export async function POST(
  request: Request,
  { params }: { params: Promise<{ kind: string }> },
): Promise<NextResponse> {
  const { kind } = await params;
  if (!(kind in paths)) {
    return json({ detail: { code: "INVALID_EXPLANATION_SNAPSHOT", message: "invalid snapshot type" } }, 400);
  }
  const snapshot = request.headers.get(EXPLANATION_SNAPSHOT_HEADER_NAME);
  if (!snapshot || snapshot.length > 512 || !/^[A-Za-z0-9._-]+$/.test(snapshot)) {
    return json({ detail: { code: "INVALID_EXPLANATION_SNAPSHOT", message: "invalid snapshot" } }, 400);
  }
  let raw: unknown;
  try {
    raw = await readBoundedJsonBody(request, MAX_HISTORY_ARTIFACT_BYTES);
  } catch (cause) {
    // Bounded before zod validates anything (residual zod 3 memory advisory).
    if (cause instanceof Error && "httpStatus" in cause && cause.httpStatus === 413) {
      return json({ detail: { code: "INVALID_EXPLANATION_SNAPSHOT", message: "artifact too large" } }, 413);
    }
    return json({ detail: { code: "INVALID_EXPLANATION_SNAPSHOT", message: "invalid artifact" } }, 400);
  }
  const requestSchema = kind === "analysis"
    ? decisionSupportAnalysisSchema
    : kind === "analysis-v3"
      ? decisionSupportAnalysisV3Schema
      : crossAssetAnalysisSchema;
  const artifact = requestSchema.safeParse(raw);
  if (!artifact.success) {
    return json({ detail: { code: "INVALID_EXPLANATION_SNAPSHOT", message: "invalid artifact" } }, 400);
  }
  try {
    const upstream = await callEngine(paths[kind as keyof typeof paths], {
      method: "POST",
      headers: {
        "content-type": "application/json",
        [EXPLANATION_SNAPSHOT_HEADER_NAME]: snapshot,
      },
      body: JSON.stringify(artifact.data),
      timeoutMs: EXPLANATION_BFF_TIMEOUT_MS,
    });
    if (upstream.httpStatus < 200 || upstream.httpStatus >= 300) {
      return json({ detail: sanitizedEngineErrorBody(upstream.json) }, upstream.httpStatus);
    }
    const responseSchema = kind === "analysis"
      ? explanationHttpResponseSchema
      : kind === "analysis-v3"
        ? explanationV3HttpResponseSchema
        : crossAssetAnalysisSchema;
    const parsed = responseSchema.safeParse(upstream.json);
    if (!parsed.success) {
      return json({ detail: { code: "ENGINE_UPSTREAM_ERROR", message: "engine returned an unexpected shape" } }, 502);
    }
    return json(parsed.data, 200, upstream.captureHeader);
  } catch (error) {
    if (error instanceof BffError) {
      return json({ detail: { code: error.code, message: error.message } }, error.httpStatus);
    }
    return json({ detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } }, 502);
  }
}
