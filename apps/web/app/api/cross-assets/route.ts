import { NextResponse } from "next/server";
import { crossAssetCatalogSchema } from "../../../lib/contracts/crossAssets";
import {
  BffError,
  callEngine,
  sanitizedEngineErrorBody,
} from "../../../lib/server/engineFetch";

export const dynamic = "force-dynamic";

/** The catalog is small and provider-free; 15s matches the History BFF. */
const CROSS_ASSET_BFF_TIMEOUT_MS = 15_000;

/**
 * Same-origin BFF for the D156 boundary `GET /api/v1/cross-assets`.
 *
 * Read-only and parameterless: nothing client-supplied reaches the
 * engine, so there is no input to validate and nothing to forward. The
 * browser never learns the engine base URL, and upstream errors are
 * sanitized before reaching it.
 */
export async function GET(): Promise<NextResponse> {
  const noStore = (body: unknown, status: number) =>
    NextResponse.json(body, { status, headers: { "Cache-Control": "no-store" } });

  try {
    const { httpStatus, json } = await callEngine("/api/v1/cross-assets", {
      method: "GET",
      timeoutMs: CROSS_ASSET_BFF_TIMEOUT_MS,
    });

    if (httpStatus < 200 || httpStatus >= 300) {
      return noStore({ detail: sanitizedEngineErrorBody(json) }, httpStatus);
    }

    const parsed = crossAssetCatalogSchema.safeParse(json);
    if (!parsed.success) {
      return noStore(
        {
          detail: {
            code: "ENGINE_UPSTREAM_ERROR",
            message: "engine returned an unexpected shape",
          },
        },
        502,
      );
    }
    return noStore(parsed.data, 200);
  } catch (error) {
    if (error instanceof BffError) {
      return noStore(
        { detail: { code: error.code, message: error.message } },
        error.httpStatus,
      );
    }
    return noStore(
      { detail: { code: "ENGINE_UPSTREAM_ERROR", message: "an unexpected error occurred" } },
      502,
    );
  }
}
