import { NextResponse } from "next/server";
import { decisionSupportAnalysisV3Schema } from "../../../../../lib/contracts/analysisV3";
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
  EXPLANATION_SNAPSHOT_HEADER_NAME,
  HISTORY_CAPTURE_HEADER_NAME,
  sanitizedEngineErrorBody,
} from "../../../../../lib/server/engineFetch";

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
 * Same-origin BFF for the accepted A9C boundary
 * `GET /api/v3/analysis/{symbol}?timeframe=&trading_style=&strategy_family=`.
 *
 * Forwards only the four canonical inputs -- `symbol` (route segment),
 * `timeframe`, `trading_style`, `strategy_family` -- each validated
 * against the accepted engine domain *before* any upstream fetch. No
 * other client-supplied query parameter, header, or body ever reaches the
 * engine: no candle, price, indicator, score, strength, direction, risk
 * level, NEWS event/URL/sentiment, provider, timestamp, or version can be
 * submitted and trusted. The browser never learns the engine base URL:
 * it is resolved server-side inside `callEngine()` from the server-only
 * environment variable that `lib/server/engineFetch.ts` owns (never a
 * `NEXT_PUBLIC_` form), and upstream errors are sanitized before
 * reaching the browser.
 *
 * No History capture header is forwarded here: the v3 artifact's
 * compatibility with the accepted A5 v1 History contract has not been
 * proven, and a v3 artifact must never be forced through a v1 schema.
 */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ symbol: string }> },
): Promise<NextResponse> {
  const { symbol: rawSymbol } = await params;
  const symbol = rawSymbol.toUpperCase();
  const search = new URL(request.url).searchParams;
  const timeframe = search.get("timeframe")?.toUpperCase() ?? "";
  const tradingStyle = search.get("trading_style")?.toUpperCase() ?? "";
  const strategyFamily = search.get("strategy_family")?.toUpperCase() ?? "";

  if (!isSupportedSymbol(symbol)) {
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
  if (!isTradingStyle(tradingStyle)) {
    return noStoreJson(
      { detail: { code: "UNSUPPORTED_TRADING_STYLE", message: "unsupported trading style" } },
      400,
    );
  }
  if (!isStrategyFamily(strategyFamily)) {
    return noStoreJson(
      {
        detail: {
          code: "UNSUPPORTED_STRATEGY_FAMILY",
          message: "unsupported strategy family",
        },
      },
      400,
    );
  }

  const query = new URLSearchParams({
    timeframe,
    trading_style: tradingStyle,
    strategy_family: strategyFamily,
  });

  try {
    const { httpStatus, json, captureHeader, explanationSnapshotHeader } = await callEngine(
      `/api/v3/analysis/${encodeURIComponent(symbol)}?${query.toString()}`,
      { method: "GET", timeoutMs: ANALYSIS_V3_BFF_TIMEOUT_MS },
    );

    if (httpStatus < 200 || httpStatus >= 300) {
      return noStoreJson({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    }

    const parsed = decisionSupportAnalysisV3Schema.safeParse(json);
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

    return noStoreJson(parsed.data, 200, {
      ...(captureHeader ? { [HISTORY_CAPTURE_HEADER_NAME]: captureHeader } : {}),
      ...(explanationSnapshotHeader
        ? { [EXPLANATION_SNAPSHOT_HEADER_NAME]: explanationSnapshotHeader }
        : {}),
    });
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
