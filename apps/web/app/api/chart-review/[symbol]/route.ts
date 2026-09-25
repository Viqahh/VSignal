import { NextResponse } from "next/server";
import { chartReviewResultSchema } from "../../../../lib/contracts/chartReview";
import { CROSS_ASSET_INSTRUMENTS } from "../../../../lib/contracts/crossAssets";
import { isSupportedSymbol } from "../../../../lib/product/constants";
import { isV3Timeframe } from "../../../../lib/product/v3Constants";
import {
  matchesDeclaredSignature,
  normalizeMimeType,
} from "../../../../lib/product/chartImageValidation";
import { isAllowedChartImageMimeType } from "../../../../lib/product/constants";
import {
  BffError,
  CHART_REVIEW_BFF_TIMEOUT_MS,
  HISTORY_CAPTURE_HEADER_NAME,
  callEngine,
  sanitizedEngineErrorBody,
} from "../../../../lib/server/engineFetch";
import { readBoundedBody } from "../../../../lib/server/boundedBody";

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
 * Same-origin BFF for `POST /api/v1/chart-review/{symbol}`. The request
 * body is raw image bytes (no `multipart/form-data`); only `timeframe`,
 * the raw body, and the canonical (normalized) `Content-Type` are ever
 * forwarded. Symbol/timeframe are validated before any byte is read. The
 * body is bounded-streamed (`readBoundedBody`) -- never fully
 * materialized before enforcing the 8 MiB limit -- and MIME/byte-
 * signature consistency is checked before the request is ever forwarded
 * upstream, mirroring the accepted engine's own hardening (defense in
 * depth, not a replacement for it).
 */
export async function POST(
  request: Request,
  { params }: { params: Promise<{ symbol: string }> },
): Promise<NextResponse> {
  const { symbol: rawSymbol } = await params;
  const symbol = rawSymbol.toUpperCase();
  const timeframe = new URL(request.url).searchParams.get("timeframe")?.toUpperCase() ?? "";

  if (
    !isSupportedSymbol(symbol) &&
    !(CROSS_ASSET_INSTRUMENTS as readonly string[]).includes(symbol)
  ) {
    return noStoreJson(
      { detail: { code: "UNSUPPORTED_SYMBOL", message: "unsupported symbol" } },
      400,
    );
  }
  if (!isV3Timeframe(timeframe)) {
    return noStoreJson(
      { detail: { code: "UNSUPPORTED_TIMEFRAME", message: "unsupported timeframe" } },
      400,
    );
  }

  const mimeType = normalizeMimeType(request.headers.get("content-type"));
  if (!mimeType || !isAllowedChartImageMimeType(mimeType)) {
    return noStoreJson(
      {
        detail: {
          code: "UNSUPPORTED_IMAGE_MEDIA_TYPE",
          message: "unsupported image media type",
        },
      },
      415,
    );
  }

  let body: Uint8Array;
  try {
    body = await readBoundedBody(request);
  } catch (error) {
    if (error instanceof BffError) {
      return noStoreJson({ detail: { code: error.code, message: error.message } }, error.httpStatus);
    }
    return noStoreJson(
      { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } },
      502,
    );
  }

  if (!matchesDeclaredSignature(mimeType, body)) {
    return noStoreJson(
      {
        detail: {
          code: "INVALID_IMAGE_CONTENT",
          message: "declared image media type does not match image content",
        },
      },
      422,
    );
  }

  try {
    const { httpStatus, json, captureHeader } = await callEngine(
      `/api/v1/chart-review/${encodeURIComponent(symbol)}?timeframe=${encodeURIComponent(timeframe)}`,
      {
        method: "POST",
        body: body as unknown as BodyInit,
        headers: { "content-type": mimeType },
        timeoutMs: CHART_REVIEW_BFF_TIMEOUT_MS,
      },
    );

    if (httpStatus < 200 || httpStatus >= 300) {
      return noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    }

    const parsed = chartReviewResultSchema.safeParse(json);
    if (!parsed.success) {
      return noStoreJson(
        { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "engine returned an unexpected shape" } },
        502,
      );
    }

    return noStoreJson(
      parsed.data,
      200,
      captureHeader ? { [HISTORY_CAPTURE_HEADER_NAME]: captureHeader } : undefined,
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
