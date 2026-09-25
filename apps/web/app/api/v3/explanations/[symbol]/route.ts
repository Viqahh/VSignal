import { NextResponse } from "next/server";
import { explanationV3HttpResponseSchema } from "../../../../../lib/contracts/explanation";
import { isSupportedSymbol } from "../../../../../lib/product/constants";
import {
  isStrategyFamily,
  isTradingStyle,
  isV3Timeframe,
} from "../../../../../lib/product/v3Constants";
import {
  ANALYSIS_V3_BFF_TIMEOUT_MS,
  BffError,
  callEngine,
  sanitizedEngineErrorBody,
} from "../../../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

function json(body: unknown, status: number, captureToken?: string): NextResponse {
  const headers: Record<string, string> = { "Cache-Control": "no-store" };
  if (captureToken) headers["X-VSignal-History-Capture"] = captureToken;
  return NextResponse.json(body, { status, headers });
}

export async function POST(
  request: Request,
  { params }: { params: Promise<{ symbol: string }> },
): Promise<NextResponse> {
  const { symbol: rawSymbol } = await params;
  const symbol = rawSymbol.toUpperCase();
  const search = new URL(request.url).searchParams;
  const timeframe = search.get("timeframe")?.toUpperCase() ?? "";
  const tradingStyle = search.get("trading_style")?.toUpperCase() ?? "";
  const strategyFamily = search.get("strategy_family")?.toUpperCase() ?? "";
  if (
    !isSupportedSymbol(symbol) ||
    !isV3Timeframe(timeframe) ||
    !isTradingStyle(tradingStyle) ||
    !isStrategyFamily(strategyFamily)
  ) {
    return json(
      { detail: { code: "INVALID_ANALYSIS_REQUEST", message: "invalid request" } },
      400,
    );
  }
  const query = new URLSearchParams({
    timeframe,
    trading_style: tradingStyle,
    strategy_family: strategyFamily,
  });
  try {
    const upstream = await callEngine(
      `/api/v3/explanations/${encodeURIComponent(symbol)}?${query.toString()}`,
      { method: "POST", timeoutMs: ANALYSIS_V3_BFF_TIMEOUT_MS },
    );
    if (upstream.httpStatus < 200 || upstream.httpStatus >= 300) {
      return json({ detail: sanitizedEngineErrorBody(upstream.json) }, upstream.httpStatus);
    }
    const parsed = explanationV3HttpResponseSchema.safeParse(upstream.json);
    if (!parsed.success) {
      return json(
        {
          detail: {
            code: "ENGINE_UPSTREAM_ERROR",
            message: "engine returned an unexpected shape",
          },
        },
        502,
      );
    }
    return json(
      parsed.data,
      200,
      upstream.captureHeader ?? undefined,
    );
  } catch (error) {
    if (error instanceof BffError) {
      return json(
        { detail: { code: error.code, message: error.message } },
        error.httpStatus,
      );
    }
    return json(
      {
        detail: {
          code: "ENGINE_UPSTREAM_ERROR",
          message: "an unexpected error occurred",
        },
      },
      502,
    );
  }
}
