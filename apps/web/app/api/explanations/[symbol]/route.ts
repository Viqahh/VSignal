import { NextResponse } from "next/server";
import { explanationHttpResponseSchema } from "../../../../lib/contracts/explanation";
import { isSupportedSymbol, isSupportedTimeframe } from "../../../../lib/product/constants";
import {
  BffError,
  EXPLANATION_BFF_TIMEOUT_MS,
  HISTORY_CAPTURE_HEADER_NAME,
  callEngine,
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
 * Same-origin BFF for `POST /api/v1/explanations/{symbol}`. There is no
 * authoritative request body -- any JSON body or extra query parameter
 * the browser sends (current_price, reference_entry, technical_bias,
 * signal_strength, confidence, provider, risk_version, style, ...) is
 * never read or forwarded. Only the canonical `symbol`/`timeframe`
 * selection is forwarded to the engine, which independently recomputes
 * the deterministic analysis server-side.
 */
export async function POST(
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
    const { httpStatus, json, captureHeader } = await callEngine(
      `/api/v1/explanations/${encodeURIComponent(symbol)}?timeframe=${encodeURIComponent(timeframe)}`,
      { method: "POST", timeoutMs: EXPLANATION_BFF_TIMEOUT_MS },
    );

    if (httpStatus < 200 || httpStatus >= 300) {
      return noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    }

    const parsed = explanationHttpResponseSchema.safeParse(json);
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
